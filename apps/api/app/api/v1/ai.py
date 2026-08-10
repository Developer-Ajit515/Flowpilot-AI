import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Membership, require_permission
from app.core.permissions import Permission
from app.db.base import utcnow
from app.db.session import get_db
from app.models.ai import AIUsage, Conversation, Message
from app.schemas.ai import (
    AIActionOut,
    AIActionReview,
    AIUsageSummary,
    ChatRequest,
    ChatResponse,
    ConversationOut,
    EmailDraftRequest,
    EmailDraftResponse,
    MessageOut,
    RAGQueryRequest,
    RAGQueryResponse,
)
from app.schemas.common import Page
from app.services import ai_action_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    data: ChatRequest,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.gateway import chat as gateway_chat

    return gateway_chat(db, membership, message=data.message, conversation_id=data.conversation_id)


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    conversations = db.scalars(
        select(Conversation)
        .where(
            Conversation.organization_id == membership.organization_id,
            Conversation.user_id == membership.user.id,
        )
        .order_by(Conversation.updated_at.desc())
        .limit(50)
    ).all()
    return [ConversationOut.model_validate(c) for c in conversations]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def conversation_messages(
    conversation_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == membership.organization_id,
            Conversation.user_id == membership.user.id,
        )
    )
    if conversation is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("Conversation not found")
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id, Message.role.in_(["user", "assistant"]))
        .order_by(Message.created_at)
        .limit(200)
    ).all()
    return [MessageOut.model_validate(m) for m in messages]


@router.post("/rag/query", response_model=RAGQueryResponse)
def rag_query(
    data: RAGQueryRequest,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.rag import answer_question

    return answer_question(
        db,
        membership=membership,
        question=data.question,
        top_k=data.top_k,
        document_id=data.document_id,
        client_id=data.client_id,
    )


@router.post("/email/draft", response_model=EmailDraftResponse)
def email_draft(
    data: EmailDraftRequest,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.email_assistant import analyze_and_draft

    analysis, action = analyze_and_draft(
        db,
        membership,
        client_message=data.client_message,
        client_id=data.client_id,
        lead_id=data.lead_id,
        extra_context=data.extra_context,
    )
    return EmailDraftResponse(analysis=analysis, action_id=action.id)


@router.get("/actions", response_model=Page[AIActionOut])
def list_actions(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    actions, total = ai_action_service.list_actions(
        db, membership, status=status, offset=(page - 1) * page_size, limit=page_size
    )
    return Page(
        items=[AIActionOut.model_validate(a) for a in actions],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/actions/{action_id}/review", response_model=AIActionOut)
def review_action(
    action_id: uuid.UUID,
    data: AIActionReview,
    membership: Membership = Depends(require_permission(Permission.AI_ACTIONS_APPROVE)),
    db: Session = Depends(get_db),
):
    action = ai_action_service.review_action(
        db,
        membership,
        action_id,
        decision=data.decision,
        payload_override=data.payload_override,
    )
    return AIActionOut.model_validate(action)


@router.get("/insights")
def ai_insights(
    narrate: bool = True,
    membership: Membership = Depends(require_permission(Permission.AI_USE)),
    db: Session = Depends(get_db),
):
    from app.ai.insights import generate_insights

    return generate_insights(
        db, membership.organization_id, membership.user.id, use_llm=narrate
    )


@router.get("/usage", response_model=AIUsageSummary)
def ai_usage(
    days: int = Query(default=30, ge=1, le=365),
    membership: Membership = Depends(require_permission(Permission.ANALYTICS_VIEW)),
    db: Session = Depends(get_db),
):
    cutoff = utcnow() - timedelta(days=days)
    rows = db.execute(
        select(
            AIUsage.feature,
            func.count(AIUsage.id),
            func.sum(AIUsage.input_tokens),
            func.sum(AIUsage.output_tokens),
            func.sum(AIUsage.estimated_cost_usd),
        )
        .where(AIUsage.organization_id == membership.organization_id, AIUsage.created_at >= cutoff)
        .group_by(AIUsage.feature)
    ).all()
    total_requests = sum(r[1] for r in rows)
    return AIUsageSummary(
        period=f"last_{days}_days",
        total_requests=total_requests,
        total_input_tokens=int(sum(r[2] or 0 for r in rows)),
        total_output_tokens=int(sum(r[3] or 0 for r in rows)),
        estimated_cost_usd=round(float(sum(r[4] or 0 for r in rows)), 4),
        by_feature=[
            {
                "feature": feature,
                "requests": int(count),
                "input_tokens": int(input_tokens or 0),
                "output_tokens": int(output_tokens or 0),
                "cost_usd": round(float(cost or 0), 4),
            }
            for feature, count, input_tokens, output_tokens, cost in rows
        ],
    )
