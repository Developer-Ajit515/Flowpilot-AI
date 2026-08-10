"""LLM provider abstraction.

The rest of the application talks to `LLMProvider` only — swapping model
vendors means adding a provider class, not touching business code.

Providers:
- OpenAICompatibleProvider: any OpenAI-compatible /chat/completions API
  (OpenAI, Azure OpenAI, Together, Groq, Ollama, vLLM, ...).
- DisabledProvider: raises AIUnavailableError with a clear message when
  no API key is configured. AI features degrade explicitly — they never
  fabricate output.
- Test provider lives in tests/ (deterministic, no network).
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import httpx

from app.core.config import get_settings
from app.core.errors import AIUnavailableError


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON Schema


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict


@dataclass
class ChatMessage:
    role: str  # system | user | assistant | tool
    content: str | None = None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    tool_call_id: str | None = None  # for role == tool

    def to_openai(self) -> dict:
        msg: dict = {"role": self.role}
        if self.content is not None:
            msg["content"] = self.content
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                }
                for tc in self.tool_calls
            ]
        if self.tool_call_id:
            msg["tool_call_id"] = self.tool_call_id
        return msg


@dataclass
class LLMResult:
    content: str | None
    tool_calls: list[ToolCallRequest]
    input_tokens: int
    output_tokens: int
    model: str
    finish_reason: str | None = None


class LLMProvider(ABC):
    @abstractmethod
    def chat(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1500,
        json_mode: bool = False,
    ) -> LLMResult:
        ...


class DisabledProvider(LLMProvider):
    def chat(self, messages, *, tools=None, temperature=0.2, max_tokens=1500, json_mode=False):
        raise AIUnavailableError(
            "AI is not configured. Set LLM_API_KEY (and optionally LLM_BASE_URL / LLM_MODEL) "
            "to enable AI features."
        )


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, *, api_key: str, base_url: str, model: str, timeout: float = 60.0):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1500,
        json_mode: bool = False,
    ) -> LLMResult:
        payload: dict = {
            "model": self._model,
            "messages": [m.to_openai() for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            response = httpx.post(
                f"{self._base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AIUnavailableError(
                f"LLM provider returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise AIUnavailableError("Could not reach the LLM provider") from exc

        data = response.json()
        choice = data["choices"][0]
        message = choice["message"]
        tool_calls = []
        for tc in message.get("tool_calls") or []:
            try:
                arguments = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            tool_calls.append(
                ToolCallRequest(id=tc["id"], name=tc["function"]["name"], arguments=arguments)
            )
        usage = data.get("usage") or {}
        return LLMResult(
            content=message.get("content"),
            tool_calls=tool_calls,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            model=data.get("model", self._model),
            finish_reason=choice.get("finish_reason"),
        )


_provider_override: LLMProvider | None = None


def set_provider_override(provider: LLMProvider | None) -> None:
    """Tests inject a deterministic provider here."""
    global _provider_override
    _provider_override = provider


def get_llm_provider() -> LLMProvider:
    if _provider_override is not None:
        return _provider_override
    settings = get_settings()
    if settings.llm_provider == "disabled" or not settings.llm_api_key:
        return DisabledProvider()
    return OpenAICompatibleProvider(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
    )
