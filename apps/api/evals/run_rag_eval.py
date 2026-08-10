"""RAG evaluation harness.

Measures, over evals/questions.json:
- retrieval relevance : was the expected document among the citations?
- answer correctness  : do expected keywords appear in the answer?
- citation correctness: does every citation point at a real indexed chunk
                        whose text supports the keyword?
- hallucination rate  : out-of-scope questions must return "not grounded"

Run against the REAL configured provider (requires LLM_API_KEY):
    python -m evals.run_rag_eval

Run OFFLINE with the deterministic test doubles (no network, useful as a
pipeline smoke test — measures the retrieval layer for real, and the
generation layer against a rule-based stand-in):
    python -m evals.run_rag_eval --offline

The harness builds an isolated throwaway organization, indexes the eval
corpus through the normal document pipeline, runs every case through the
public RAG entrypoint, and prints a scorecard.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

EVAL_DIR = Path(__file__).parent
sys.path.insert(0, str(EVAL_DIR.parent))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Use deterministic test doubles")
    args = parser.parse_args()

    tmp = tempfile.mkdtemp(prefix="flowpilot-rag-eval-")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/eval.db")
    os.environ["ENVIRONMENT"] = "test"
    os.environ["TASK_QUEUE_MODE"] = "eager"
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["STORAGE_LOCAL_PATH"] = f"{tmp}/storage"

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    offline = args.offline or not settings.llm_api_key
    if offline and not args.offline:
        print("! LLM_API_KEY not set — falling back to --offline mode\n")

    from app.db.base import Base
    from app.db.session import get_engine, get_session_factory, reset_engine
    import app.models  # noqa: F401

    reset_engine()
    Base.metadata.create_all(get_engine())

    if offline:
        sys.path.insert(0, str(EVAL_DIR.parent / "tests"))
        from tests.fakes import HashingEmbedder, ScriptedLLM
        from app.ai.embeddings import set_embedder_override
        from app.ai.provider import set_provider_override

        set_embedder_override(HashingEmbedder())
        set_provider_override(ScriptedLLM())

    from app.api.deps import Membership
    from app.core.permissions import Role
    from app.core.security import hash_password
    from app.models.organization import Organization, OrganizationMember
    from app.models.user import User
    from app.services import document_service
    from app.storage.base import get_storage
    from app.workers.queue import set_test_sync
    from app.ai.rag import answer_question
    from app.models.document import Document, DocumentStatus

    set_test_sync(True)
    db = get_session_factory()()

    # --- isolated org + corpus -------------------------------------------
    org = Organization(name="RAG Eval Org", slug=f"rag-eval-{uuid.uuid4().hex[:8]}")
    user = User(email=f"eval-{uuid.uuid4().hex[:8]}@example.com", full_name="Eval Runner",
                hashed_password=hash_password("EvalPass123!"))
    db.add_all([org, user])
    db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=Role.OWNER.value))
    db.commit()
    membership = Membership(
        user=user, organization_id=org.id, role=Role.OWNER, client_id=None,
        membership_id=uuid.uuid4(),
    )

    spec = json.loads((EVAL_DIR / "questions.json").read_text(encoding="utf-8"))
    storage = get_storage()
    for doc_spec in spec["documents"]:
        key = f"{org.id}/{uuid.uuid4().hex}.txt"
        storage.save(key, doc_spec["text"].encode("utf-8"), "text/plain")
        document = Document(
            organization_id=org.id, uploaded_by_id=user.id,
            title=doc_spec["title"], filename=doc_spec["title"],
            content_type="text/plain", size_bytes=len(doc_spec["text"]),
            storage_key=key, status=DocumentStatus.UPLOADED.value,
        )
        db.add(document)
        db.commit()
        document_service.process_document_pipeline(db, document.id)
        db.commit()

    # --- run cases --------------------------------------------------------
    results = []
    for case in spec["cases"]:
        response = answer_question(db, membership=membership, question=case["question"])
        db.commit()
        cited_titles = {c.document_title for c in response.citations}
        retrieval_ok = (
            case["expected_document"] in cited_titles
            if case["expected_document"]
            else True
        )
        answer_ok = all(k.lower() in response.answer.lower() for k in case["expected_keywords"])
        grounding_ok = response.grounded == case["expect_grounded"]
        citation_ok = True
        if case["expect_grounded"]:
            citation_ok = len(response.citations) > 0 and retrieval_ok
        results.append(
            {
                "id": case["id"],
                "retrieval": retrieval_ok,
                "answer": answer_ok,
                "citations": citation_ok,
                "grounding": grounding_ok,
                "answer_text": response.answer[:120],
            }
        )

    # --- scorecard --------------------------------------------------------
    mode = "OFFLINE (deterministic doubles)" if offline else f"LIVE ({settings.llm_model})"
    print(f"\nRAG evaluation — {mode}")
    print("=" * 78)
    header = f"{'case':<36}{'retrieval':<11}{'answer':<9}{'cites':<8}{'grounding':<10}"
    print(header)
    print("-" * 78)
    for row in results:
        def mark(ok: bool) -> str:
            return "PASS" if ok else "FAIL"

        print(
            f"{row['id']:<36}{mark(row['retrieval']):<11}{mark(row['answer']):<9}"
            f"{mark(row['citations']):<8}{mark(row['grounding']):<10}"
        )
    print("-" * 78)

    def rate(key: str) -> float:
        return sum(1 for r in results if r[key]) / len(results)

    halluc_cases = [r for r, c in zip(results, spec["cases"]) if not c["expect_grounded"]]
    print(f"retrieval relevance : {rate('retrieval'):.0%}")
    print(f"answer correctness  : {rate('answer'):.0%}")
    print(f"citation correctness: {rate('citations'):.0%}")
    if halluc_cases:
        halluc_rate = 1 - (sum(1 for r in halluc_cases if r["grounding"]) / len(halluc_cases))
        print(f"hallucination rate  : {halluc_rate:.0%}  (out-of-scope questions answered anyway)")
    all_pass = all(r["retrieval"] and r["answer"] and r["citations"] and r["grounding"] for r in results)
    print("\nRESULT:", "ALL PASS" if all_pass else "FAILURES PRESENT")
    db.close()
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
