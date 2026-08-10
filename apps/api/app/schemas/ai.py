import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: uuid.UUID | None = None


class Citation(BaseModel):
    document_id: uuid.UUID
    document_title: str
    chunk_id: uuid.UUID
    chunk_index: int
    snippet: str
    similarity: float


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    content: str
    tool_calls: list[dict] = []
    citations: list[Citation] = []
    pending_action_ids: list[uuid.UUID] = []


class RAGQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    top_k: int = Field(default=6, ge=1, le=20)


class RAGQueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    retrieved_chunks: int
    grounded: bool  # False when retrieval found nothing usable


class ConversationOut(ORMModel):
    id: uuid.UUID
    title: str
    kind: str
    created_at: datetime
    updated_at: datetime


class MessageOut(ORMModel):
    id: uuid.UUID
    role: str
    content: str
    meta: dict
    created_at: datetime


class AIActionOut(ORMModel):
    id: uuid.UUID
    action_type: str
    title: str
    description: str | None
    payload: dict
    status: str
    result: dict
    source: str
    created_at: datetime
    reviewed_at: datetime | None
    executed_at: datetime | None


class AIActionReview(BaseModel):
    decision: Literal["approve", "reject"]
    # Optional user edits to the proposed payload before execution.
    payload_override: dict | None = None


class EmailDraftRequest(BaseModel):
    client_message: str = Field(min_length=1, max_length=20000)
    client_id: uuid.UUID | None = None
    lead_id: uuid.UUID | None = None
    extra_context: str | None = Field(default=None, max_length=4000)


class EmailAnalysis(BaseModel):
    intent: str
    urgency: Literal["low", "medium", "high"]
    sentiment: Literal["positive", "neutral", "negative"]
    summary: str
    suggested_subject: str
    suggested_response: str
    tone: str
    next_action: str


class EmailDraftResponse(BaseModel):
    analysis: EmailAnalysis
    action_id: uuid.UUID  # pending AI action holding the draft


class MeetingAnalyzeRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    transcript: str = Field(min_length=20, max_length=200000)
    project_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None


class MeetingActionItem(BaseModel):
    title: str
    description: str | None = None
    owner: str | None = None
    due_date: str | None = None
    priority: Literal["low", "medium", "high"] = "medium"


class MeetingAnalysis(BaseModel):
    summary: str
    decisions: list[str]
    risks: list[str]
    action_items: list[MeetingActionItem]


class MeetingOut(ORMModel):
    id: uuid.UUID
    title: str
    project_id: uuid.UUID | None
    client_id: uuid.UUID | None
    analysis: dict
    analyzed_at: datetime | None
    created_at: datetime


class MeetingTaskOut(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    owner_hint: str | None
    due_date_hint: str | None
    priority: str
    status: str
    created_task_id: uuid.UUID | None


class AIUsageSummary(BaseModel):
    period: str
    total_requests: int
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float
    by_feature: list[dict]
