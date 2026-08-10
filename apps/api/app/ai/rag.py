"""Retrieval-Augmented Generation pipeline.

question -> query embedding -> org-scoped vector search -> metadata
filters -> context construction (with untrusted-content demarcation) ->
LLM -> grounded answer + citations.

If retrieval yields nothing above the similarity floor, the endpoint
answers honestly that the documents don't contain the information — the
model is never asked to guess.
"""
from __future__ import annotations

import time
import uuid

from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.ai.embeddings import get_embedder
from app.ai.guardrails import UNTRUSTED_CONTENT_RULES, wrap_untrusted
from app.ai.provider import ChatMessage, get_llm_provider
from app.ai.usage import record_usage
from app.ai.vectorstore import RetrievedChunk, search_chunks
from app.schemas.ai import Citation, RAGQueryResponse

SIMILARITY_FLOOR = 0.15  # below this, retrieval is considered irrelevant

NO_ANSWER_TEXT = "I couldn't find enough information in the connected documents to answer this."

RAG_SYSTEM_PROMPT = (
    "You are FlowPilot AI's document assistant. Answer the user's question using ONLY the "
    "retrieved document excerpts provided below. Rules:\n"
    "- Cite sources inline using [n] where n is the excerpt number.\n"
    "- If the excerpts do not contain the answer, reply exactly: "
    f"\"{NO_ANSWER_TEXT}\"\n"
    "- Never invent contract terms, amounts, dates, or names.\n\n" + UNTRUSTED_CONTENT_RULES
)


def retrieve(
    db: Session,
    *,
    membership: Membership,
    question: str,
    top_k: int = 6,
    document_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    feature: str = "rag",
) -> list[RetrievedChunk]:
    embedder = get_embedder()
    started = time.perf_counter()
    vectors, tokens = embedder.embed([question])
    record_usage(
        db,
        organization_id=membership.organization_id,
        user_id=membership.user.id,
        feature=feature,
        model=embedder.model_name,
        input_tokens=tokens,
        output_tokens=0,
        latency_ms=int((time.perf_counter() - started) * 1000),
        is_embedding=True,
    )
    chunks = search_chunks(
        db,
        organization_id=membership.organization_id,
        query_vector=vectors[0],
        top_k=top_k,
        document_id=document_id,
        client_id=client_id,
    )
    return [c for c in chunks if c.similarity >= SIMILARITY_FLOOR]


def _build_context(chunks: list[RetrievedChunk]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, start=1):
        excerpt = wrap_untrusted(chunk.content, label=f"excerpt {i} from '{chunk.document_title}'")
        parts.append(f"[{i}] {excerpt}")
    return "\n\n".join(parts)


def _citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    return [
        Citation(
            document_id=c.document_id,
            document_title=c.document_title,
            chunk_id=c.chunk_id,
            chunk_index=c.chunk_index,
            snippet=c.content[:280],
            similarity=c.similarity,
        )
        for c in chunks
    ]


def answer_question(
    db: Session,
    *,
    membership: Membership,
    question: str,
    top_k: int = 6,
    document_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
) -> RAGQueryResponse:
    chunks = retrieve(
        db,
        membership=membership,
        question=question,
        top_k=top_k,
        document_id=document_id,
        client_id=client_id,
    )
    if not chunks:
        return RAGQueryResponse(
            answer=NO_ANSWER_TEXT, citations=[], retrieved_chunks=0, grounded=False
        )

    provider = get_llm_provider()
    started = time.perf_counter()
    result = provider.chat(
        [
            ChatMessage(role="system", content=RAG_SYSTEM_PROMPT),
            ChatMessage(
                role="user",
                content=(
                    f"Retrieved excerpts:\n\n{_build_context(chunks)}\n\n"
                    f"Question: {question}"
                ),
            ),
        ],
        temperature=0.1,
        max_tokens=900,
    )
    record_usage(
        db,
        organization_id=membership.organization_id,
        user_id=membership.user.id,
        feature="rag",
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    answer = (result.content or "").strip() or NO_ANSWER_TEXT
    grounded = NO_ANSWER_TEXT not in answer
    return RAGQueryResponse(
        answer=answer,
        citations=_citations(chunks) if grounded else [],
        retrieved_chunks=len(chunks),
        grounded=grounded,
    )
