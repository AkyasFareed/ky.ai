"""Multilingual embedding provider abstraction, Gemini REST adapter, and upsert pipeline.

Uses lightweight `httpx` REST calls to the Gemini Embedding API (no PyTorch or
heavy local ML dependencies required). Answer generation is NOT implemented here.
"""

import hashlib
import logging
import math
import time
import uuid
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.knowledge import Passage
from app.models.retrieval import PassageEmbedding
from app.retrieval.eligibility import verified_translation_or_none

logger = logging.getLogger(__name__)

EmbeddingTaskType = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


class EmbeddingError(RuntimeError):
    """Raised when an embedding provider fails to generate a valid vector."""


@dataclass(frozen=True)
class EmbeddingSpec:
    """Identifies a specific embedding model, version, and vector dimension."""

    model_name: str
    model_version: str
    dimensions: int


class EmbeddingProvider(Protocol):
    """Protocol for pluggable multilingual embedding providers."""

    @property
    def spec(self) -> EmbeddingSpec:
        ...

    def embed_text(self, text: str, *, task_type: EmbeddingTaskType) -> list[float]:
        ...


def l2_normalize(vector: list[float]) -> list[float]:
    """L2-normalize a vector (recommended for MRL-truncated Gemini embeddings)."""
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector
    return [v / norm for v in vector]


class GeminiEmbeddingProvider:
    """Lightweight REST client for Google Gemini multilingual embeddings."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._spec = EmbeddingSpec(
            model_name=self._settings.EMBEDDING_MODEL_NAME,
            model_version=self._settings.EMBEDDING_MODEL_VERSION,
            dimensions=self._settings.EMBEDDING_DIMENSIONS,
        )

    @property
    def spec(self) -> EmbeddingSpec:
        return self._spec

    def is_configured(self) -> bool:
        key = self._settings.GEMINI_API_KEY
        return key is not None and bool(key.get_secret_value().strip())

    def embed_text(self, text: str, *, task_type: EmbeddingTaskType) -> list[float]:
        cleaned = text.strip()
        if not cleaned:
            raise EmbeddingError("Cannot embed empty text.")
        if not self.is_configured():
            raise EmbeddingError("GEMINI_API_KEY is not configured for semantic embeddings.")

        assert self._settings.GEMINI_API_KEY is not None
        api_key = self._settings.GEMINI_API_KEY.get_secret_value().strip()
        url = f"{self.BASE_URL}/{self._spec.model_name}:embedContent"
        payload = {
            "model": self._spec.model_name,
            "content": {"parts": [{"text": cleaned}]},
            "taskType": task_type,
            "outputDimensionality": self._spec.dimensions,
        }

        attempts = self._settings.EMBEDDING_MAX_RETRIES + 1
        last_error: Exception | None = None

        for attempt in range(1, attempts + 1):
            try:
                with httpx.Client(timeout=self._settings.EMBEDDING_TIMEOUT_SEC) as client:
                    resp = client.post(
                        url,
                        headers={"x-goog-api-key": api_key},
                        json=payload,
                    )
                    if resp.status_code == 429 or resp.status_code >= 500:
                        last_error = EmbeddingError(
                            f"Embedding API returned HTTP {resp.status_code}."
                        )
                        if attempt < attempts:
                            time.sleep(0.5 * attempt)
                            continue
                        raise last_error
                    resp.raise_for_status()
                    values = resp.json().get("embedding", {}).get("values")
                    if not isinstance(values, list) or len(values) != self._spec.dimensions:
                        raise EmbeddingError(
                            f"Unexpected embedding dimension: expected {self._spec.dimensions}, "
                            f"got {len(values) if isinstance(values, list) else type(values).__name__}."
                        )
                    return l2_normalize([float(v) for v in values])
            except EmbeddingError:
                raise
            except (httpx.HTTPError, OSError) as exc:
                last_error = EmbeddingError(f"Embedding request failed: {type(exc).__name__}.")
                logger.warning(
                    "Embedding provider error on attempt %s/%s: %s",
                    attempt,
                    attempts,
                    type(exc).__name__,
                )
                if attempt < attempts:
                    time.sleep(0.5 * attempt)
                    continue
                raise last_error from exc

        raise last_error or EmbeddingError("Embedding generation failed.")


def build_passage_embedding_input(passage: Passage) -> tuple[str, str, str]:
    """Build deterministic text to embed without modifying original_arabic_text.

    Includes verified Indonesian translation only when `translation_verification_status`
    is 'verified' so unverified translations never pollute semantic vectors.
    Returns `(text_to_embed, scope, combined_hash)`.
    """
    translation, trans_verified = verified_translation_or_none(passage)
    if trans_verified and translation:
        combined = f"{passage.original_arabic_text}\n\n{translation}"
        scope = "arabic_and_verified_id"
    else:
        combined = passage.original_arabic_text
        scope = "arabic_only"
    combined_hash = hashlib.sha256(f"{scope}|{combined}".encode()).hexdigest()
    return combined, scope, combined_hash


class EmbeddingPipelineService:
    """Generates, versions, and safely re-embeds passages without mixing models."""

    def __init__(self, db: Session, provider: EmbeddingProvider) -> None:
        self._db = db
        self._provider = provider

    def upsert_passage_embedding(
        self,
        passage: Passage,
        *,
        force: bool = False,
    ) -> tuple[PassageEmbedding, bool]:
        """Generate or refresh a passage's embedding for the active provider spec.

        Returns `(embedding_row, was_updated)`. Skips API call if an up-to-date
        embedding with matching `(model_name, model_version, content_hash)` exists.
        """
        spec = self._provider.spec
        text_to_embed, scope, combined_hash = build_passage_embedding_input(passage)

        existing = self._db.scalar(
            select(PassageEmbedding).where(
                PassageEmbedding.passage_id == passage.id,
                PassageEmbedding.model_name == spec.model_name,
                PassageEmbedding.model_version == spec.model_version,
            )
        )
        if (
            existing is not None
            and not force
            and existing.content_hash == combined_hash
            and existing.dimensions == spec.dimensions
        ):
            return existing, False

        vector = self._provider.embed_text(text_to_embed, task_type="RETRIEVAL_DOCUMENT")
        if len(vector) != spec.dimensions:
            raise EmbeddingError(
                f"Provider returned {len(vector)} dimensions; expected {spec.dimensions}."
            )

        if existing is not None:
            existing.dimensions = spec.dimensions
            existing.embedded_text_scope = scope
            existing.content_hash = combined_hash
            existing.embedding = vector
            self._db.flush()
            return existing, True

        row = PassageEmbedding(
            passage_id=passage.id,
            model_name=spec.model_name,
            model_version=spec.model_version,
            dimensions=spec.dimensions,
            embedded_text_scope=scope,
            content_hash=combined_hash,
            embedding=vector,
        )
        self._db.add(row)
        self._db.flush()
        return row, True

    def embed_passage_ids(
        self,
        passage_ids: list[uuid.UUID],
        *,
        force: bool = False,
    ) -> tuple[int, int]:
        """Batch-embed passages transactionally. Returns `(updated_count, skipped_count)`."""
        updated = 0
        skipped = 0
        for pid in passage_ids:
            passage = self._db.get(Passage, pid)
            if passage is None:
                continue
            _row, changed = self.upsert_passage_embedding(passage, force=force)
            if changed:
                updated += 1
            else:
                skipped += 1
        self._db.commit()
        return updated, skipped


class CachingQueryEmbeddingProvider:
    """EmbeddingProvider decorator adding a DB-backed cache for RETRIEVAL_QUERY vectors.

    Document embeddings (``RETRIEVAL_DOCUMENT``) always pass straight through.
    When a ``usage_tracker`` (``app.llm.usage.UsageTracker``) is supplied, every
    real (non-cached) query-embedding call is recorded and the daily Gemini
    request budget is enforced (exhaustion -> ``EmbeddingError``, so semantic
    retrieval degrades gracefully to lexical-only).
    """

    def __init__(
        self,
        inner: EmbeddingProvider,
        db: Session,
        *,
        ttl_sec: int = 30 * 86400,
        enabled: bool = True,
        usage_tracker: object | None = None,
    ) -> None:
        from app.llm.cache import QueryEmbeddingCacheStore

        self._inner = inner
        self._store = QueryEmbeddingCacheStore(db, ttl_sec=ttl_sec)
        self._enabled = enabled and ttl_sec > 0
        self._tracker = usage_tracker
        self.cache_hits = 0
        self.cache_misses = 0

    @property
    def spec(self) -> EmbeddingSpec:
        return self._inner.spec

    def embed_text(self, text: str, *, task_type: EmbeddingTaskType) -> list[float]:
        if task_type != "RETRIEVAL_QUERY":
            return self._inner.embed_text(text, task_type=task_type)
        spec = self._inner.spec
        key = self._store.key(
            spec.model_name, spec.model_version, spec.dimensions, task_type, text
        )
        if self._enabled:
            cached = self._store.get(key, spec.dimensions)
            if cached is not None:
                self.cache_hits += 1
                return cached
        self.cache_misses += 1
        tracker = self._tracker
        if tracker is not None and tracker.budget_exhausted():  # type: ignore[attr-defined]
            raise EmbeddingError("Daily Gemini request budget exhausted.")
        t0 = time.perf_counter()
        status = "ok"
        try:
            vector = self._inner.embed_text(text, task_type=task_type)
        except EmbeddingError:
            status = "unavailable"
            raise
        finally:
            if (
                tracker is not None
                and isinstance(self._inner, GeminiEmbeddingProvider)
                and self._inner.is_configured()
            ):
                tracker.record(  # type: ignore[attr-defined]
                    model=spec.model_name,
                    purpose="query_embedding",
                    status=status,
                    prompt_version=None,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )
        if self._enabled:
            self._store.put(
                key,
                vector,
                model_name=spec.model_name,
                model_version=spec.model_version,
                dims=spec.dimensions,
            )
        return vector
