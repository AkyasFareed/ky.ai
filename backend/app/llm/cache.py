"""DB-backed, serverless-safe caches for answers and query embeddings."""

import hashlib
import json
import logging
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.knowledge import Passage
from app.models.llm import LLMAnswerCacheEntry, LLMQueryEmbeddingCacheEntry
from app.models.source import Source

logger = logging.getLogger(__name__)

_WS_RE = re.compile(r"\s+")
_EDGE_PUNCT_RE = re.compile(r"^[\s\"'“”«»?？!.,;:؟،]+|[\s\"'“”«»?？!.,;:؟،]+$")


def normalize_question_for_cache(question: str) -> str:
    """Case/whitespace/edge-punctuation-insensitive normalization (Arabic preserved)."""
    text = unicodedata.normalize("NFKC", question).casefold()
    text = _WS_RE.sub(" ", text).strip()
    return _EDGE_PUNCT_RE.sub("", text)


def sha256_key(parts: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _safe_rollback(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        pass


def corpus_fingerprint(db: Session) -> str:
    """Cheap fingerprint of the knowledge corpus: changes whenever passages/sources change."""
    try:
        p_count, p_max = db.execute(
            select(func.count(Passage.id), func.max(Passage.updated_at))
        ).one()
        s_count, s_max = db.execute(select(func.count(Source.id), func.max(Source.updated_at))).one()
    except SQLAlchemyError as exc:
        logger.warning("Corpus fingerprint unavailable: %s", type(exc).__name__)
        _safe_rollback(db)
        return "unknown"
    return sha256_key({"p": [p_count, str(p_max)], "s": [s_count, str(s_max)]})[:32]


class AnswerCache:
    def __init__(self, db: Session, *, ttl_sec: int, enabled: bool = True) -> None:
        self._db = db
        self._ttl = ttl_sec
        self._enabled = enabled and ttl_sec > 0

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get(self, key: str) -> dict[str, Any] | None:
        if not self._enabled:
            return None
        try:
            row = self._db.scalar(
                select(LLMAnswerCacheEntry).where(LLMAnswerCacheEntry.cache_key == key)
            )
            if row is None or _aware(row.expires_at) <= datetime.now(UTC):
                return None
            row.hit_count = (row.hit_count or 0) + 1
            payload = dict(row.response_json)
            self._db.commit()
            return payload
        except SQLAlchemyError as exc:
            logger.warning("Answer cache read failed: %s", type(exc).__name__)
            _safe_rollback(self._db)
            return None

    def put(
        self,
        key: str,
        payload: dict[str, Any],
        *,
        answer_mode: str,
        model: str,
        prompt_version: str,
        fingerprint: str,
    ) -> None:
        if not self._enabled:
            return
        now = datetime.now(UTC)
        try:
            row = self._db.scalar(
                select(LLMAnswerCacheEntry).where(LLMAnswerCacheEntry.cache_key == key)
            )
            if row is None:
                row = LLMAnswerCacheEntry(cache_key=key, hit_count=0)
                self._db.add(row)
            row.answer_mode = answer_mode
            row.model = model[:128]
            row.prompt_version = prompt_version[:96]
            row.corpus_fingerprint = fingerprint[:64]
            row.response_json = payload
            row.created_at = now
            row.expires_at = now + timedelta(seconds=self._ttl)
            self._db.commit()
        except SQLAlchemyError as exc:
            logger.warning("Answer cache write failed: %s", type(exc).__name__)
            _safe_rollback(self._db)


class QueryEmbeddingCacheStore:
    def __init__(self, db: Session, *, ttl_sec: int) -> None:
        self._db = db
        self._ttl = ttl_sec

    @staticmethod
    def key(model_name: str, model_version: str, dims: int, task_type: str, text: str) -> str:
        return sha256_key(
            {"m": model_name, "v": model_version, "d": dims, "t": task_type, "q": text.strip()}
        )

    def get(self, key: str, dims: int) -> list[float] | None:
        try:
            row = self._db.scalar(
                select(LLMQueryEmbeddingCacheEntry).where(
                    LLMQueryEmbeddingCacheEntry.cache_key == key
                )
            )
            if row is None or _aware(row.expires_at) <= datetime.now(UTC):
                return None
            vector = [float(v) for v in row.vector]
            if len(vector) != dims:
                return None
            row.hit_count = (row.hit_count or 0) + 1
            self._db.commit()
            return vector
        except SQLAlchemyError as exc:
            logger.warning("Query embedding cache read failed: %s", type(exc).__name__)
            _safe_rollback(self._db)
            return None

    def put(
        self, key: str, vector: list[float], *, model_name: str, model_version: str, dims: int
    ) -> None:
        now = datetime.now(UTC)
        try:
            row = self._db.scalar(
                select(LLMQueryEmbeddingCacheEntry).where(
                    LLMQueryEmbeddingCacheEntry.cache_key == key
                )
            )
            if row is None:
                row = LLMQueryEmbeddingCacheEntry(cache_key=key, hit_count=0)
                self._db.add(row)
            row.model_name = model_name[:128]
            row.model_version = model_version[:64]
            row.dimensions = dims
            row.vector = [float(v) for v in vector]
            row.created_at = now
            row.expires_at = now + timedelta(seconds=self._ttl)
            self._db.commit()
        except SQLAlchemyError as exc:
            logger.warning("Query embedding cache write failed: %s", type(exc).__name__)
            _safe_rollback(self._db)
