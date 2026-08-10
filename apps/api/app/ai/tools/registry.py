"""AI tool registry.

Each tool declares:
- a JSON-schema parameter contract (validated before execution),
- a required Permission (checked against the caller's real membership —
  never decided by the LLM),
- whether it is read-only or must go through human approval.

Every execution is logged to ai_tool_calls. Tools never run raw SQL from
the model and never execute arbitrary code.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.permissions import Permission
from app.models.ai import AIToolCall
from app.ai.provider import ToolSpec


@dataclass
class ToolDefinition:
    name: str
    description: str
    params_model: type[BaseModel]
    permission: Permission
    handler: Callable  # (db, membership, params) -> dict
    side_effect: bool = False  # side-effectful tools create AIAction proposals

    def to_spec(self) -> ToolSpec:
        schema = self.params_model.model_json_schema()
        schema.pop("title", None)
        return ToolSpec(name=self.name, description=self.description, parameters=schema)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def specs_for(self, membership: Membership) -> list[ToolSpec]:
        """Only advertise tools the caller is actually allowed to use."""
        return [
            tool.to_spec()
            for tool in self._tools.values()
            if membership.has(tool.permission)
        ]

    def execute(
        self,
        db: Session,
        membership: Membership,
        *,
        name: str,
        arguments: dict,
        conversation_id: uuid.UUID | None = None,
    ) -> dict:
        """Validate, authorize, execute, and audit one tool call."""
        started = time.perf_counter()
        log = AIToolCall(
            organization_id=membership.organization_id,
            user_id=membership.user.id,
            conversation_id=conversation_id,
            tool_name=name,
            arguments=arguments,
            status="error",
        )
        tool = self._tools.get(name)
        try:
            if tool is None:
                log.result_summary = "Unknown tool"
                return {"error": f"Unknown tool: {name}"}
            if not membership.has(tool.permission):
                log.status = "denied"
                log.result_summary = f"Missing permission {tool.permission.value}"
                return {"error": f"You do not have permission to use {name}"}
            try:
                params = tool.params_model.model_validate(arguments or {})
            except ValidationError as exc:
                log.result_summary = "Invalid arguments"
                return {"error": f"Invalid arguments: {exc.errors()[:3]}"}
            result = tool.handler(db, membership, params)
            log.status = "ok"
            log.result_summary = str(result)[:500]
            return result
        except Exception as exc:  # tool bugs must not crash the agent loop
            log.result_summary = f"{type(exc).__name__}: {exc}"[:500]
            return {"error": "Tool execution failed"}
        finally:
            log.latency_ms = int((time.perf_counter() - started) * 1000)
            db.add(log)


registry = ToolRegistry()
