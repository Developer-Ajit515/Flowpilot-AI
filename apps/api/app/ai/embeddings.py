"""Embedding provider abstraction (OpenAI-compatible /embeddings)."""
from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from app.core.config import get_settings
from app.core.errors import AIUnavailableError


class Embedder(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        """Return (vectors, total_tokens)."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...


class OpenAICompatibleEmbedder(Embedder):
    def __init__(self, *, api_key: str, base_url: str, model: str, timeout: float = 30.0):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    @property
    def model_name(self) -> str:
        return self._model

    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        if not texts:
            return [], 0
        try:
            response = httpx.post(
                f"{self._base_url}/embeddings",
                json={"model": self._model, "input": texts},
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AIUnavailableError("Could not reach the embedding provider") from exc
        data = response.json()
        vectors = [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]
        tokens = (data.get("usage") or {}).get("total_tokens", 0)
        return vectors, tokens


class DisabledEmbedder(Embedder):
    @property
    def model_name(self) -> str:
        return "disabled"

    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        raise AIUnavailableError(
            "Embeddings are not configured. Set LLM_API_KEY to enable document search."
        )


_embedder_override: Embedder | None = None


def set_embedder_override(embedder: Embedder | None) -> None:
    global _embedder_override
    _embedder_override = embedder


def get_embedder() -> Embedder:
    if _embedder_override is not None:
        return _embedder_override
    settings = get_settings()
    if settings.llm_provider == "disabled" or not settings.llm_api_key:
        return DisabledEmbedder()
    return OpenAICompatibleEmbedder(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.embedding_model,
    )
