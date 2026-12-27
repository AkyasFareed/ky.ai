"""Unit tests for the Gemini client (mock transport), usage tracking, budget, caches, admin."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.llm_admin import get_llm_admin_client, reset_models_cache
from app.core.config import Settings
from app.db.session import create_session_factory
from app.llm.config import LLMSettings, price_env_key
from app.llm.gemini import GeminiClient, parse_retry_after
from app.llm.provider import (
    LLMBudgetExceededError,
    LLMInvalidOutputError,
    LLMNotConfiguredError,
    LLMRateLimitedError,
    LLMRequest,
    LLMResponse,
    LLMUnavailableError,
)
from app.llm.usage import TrackedLLM, UsageTracker, estimate_cost_usd
from app.models.llm import LLMUsageEvent
from app.retrieval.embeddings import CachingQueryEmbeddingProvider, EmbeddingSpec

SYNTHETIC_KEY = "synthetic-test-key-not-real"


@pytest.fixture(autouse=True)
def _isolate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    reset_models_cache()


def _settings(**kw) -> Settings:
    base = {
        "DATABASE_URL": "sqlite+pysqlite:///:memory:",
        "APP_ENV": "test",
        "GEMINI_API_KEY": SYNTHETIC_KEY,
        "GEMINI_ANSWER_MODEL": "gemini-test-flash",
        "GEMINI_ANSWER_MAX_RETRIES": 2,
    }
    base.update(kw)
    return Settings(**base)


def _llm_settings(**kw) -> LLMSettings:
    base = {"GEMINI_RETRY_BASE_DELAY_SEC": 0.5, "GEMINI_RETRY_MAX_DELAY_SEC": 4.0}
    base.update(kw)
    return LLMSettings(**base)


def _request(**kw) -> LLMRequest:
    base = {
        "purpose": "classify_question",
        "model": "gemini-test-lite",
        "prompt_id": "classify_question",
        "prompt_version": "1.0.0",
        "system_instruction": "SYS",
        "user_prompt": "<question>apa itu ijma</question>",
        "response_schema": {"type": "OBJECT", "properties": {"x": {"type": "STRING"}}},
        "timeout_sec": 5.0,
        "thinking_level": "low",
    }
    base.update(kw)
    return LLMRequest(**base)


def _ok_body(data: dict, *, thoughts: int = 3) -> dict:
    return {
        "candidates": [
            {"content": {"parts": [{"text": json.dumps(data)}]}, "finishReason": "STOP"}
        ],
        "usageMetadata": {
            "promptTokenCount": 10,
            "candidatesTokenCount": 5,
            "thoughtsTokenCount": thoughts,
        },
        "modelVersion": "gemini-test-lite-001",
    }


def _client(handler, sleeps: list[float] | None = None, **kw) -> GeminiClient:
    record = sleeps if sleeps is not None else []
    return GeminiClient(
        _settings(**kw.pop("settings", {})),
        _llm_settings(**kw),
        transport=httpx.MockTransport(handler),
        sleep=record.append,
    )


def test_payload_headers_and_usage_parsing() -> None:
    captured: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        captured.append(req)
        return httpx.Response(200, json=_ok_body({"x": "y"}))

    resp = _client(handler).generate_json(_request())
    req = captured[0]
    assert req.headers["x-goog-api-key"] == SYNTHETIC_KEY
    assert SYNTHETIC_KEY not in str(req.url)
    assert str(req.url).endswith("/models/gemini-test-lite:generateContent")
    body = json.loads(req.content)
    gc = body["generationConfig"]
    assert gc["responseMimeType"] == "application/json"
    assert gc["responseSchema"]["type"] == "OBJECT"
    assert gc["thinkingConfig"] == {"thinkingLevel": "low"}
    assert body["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert resp.data == {"x": "y"}
    assert (resp.input_tokens, resp.output_tokens, resp.thoughts_tokens) == (10, 8, 3)
    assert resp.model_version == "gemini-test-lite-001"


def test_429_retry_after_is_honoured_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json=_ok_body({"ok": True}))

    sleeps: list[float] = []
    resp = _client(handler, sleeps).generate_json(_request())
    assert resp.data == {"ok": True}
    assert sleeps == [2.0]


def test_retry_after_beyond_cap_gives_up_immediately() -> None:
    sleeps: list[float] = []
    client = _client(lambda _r: httpx.Response(429, headers={"Retry-After": "120"}), sleeps)
    with pytest.raises(LLMRateLimitedError):
        client.generate_json(_request())
    assert sleeps == []


def test_5xx_exponential_backoff_with_jitter_then_unavailable() -> None:
    sleeps: list[float] = []
    client = _client(lambda _r: httpx.Response(503), sleeps)
    with pytest.raises(LLMUnavailableError):
        client.generate_json(_request())
    assert len(sleeps) == 2  # 3 attempts
    assert 0.0 <= sleeps[0] <= 0.5 and 0.0 <= sleeps[1] <= 1.0


def test_timeout_and_connect_errors_are_retried() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("slow", request=req)
        if calls["n"] == 2:
            raise httpx.ConnectError("down", request=req)
        return httpx.Response(200, json=_ok_body({"ok": 1}))

    assert _client(handler).generate_json(_request()).data == {"ok": 1}


def test_non_retryable_errors() -> None:
    with pytest.raises(LLMNotConfiguredError):
        _client(lambda _r: httpx.Response(403)).generate_json(_request())
    calls = {"n": 0}

    def bad_request(_r):
        calls["n"] += 1
        return httpx.Response(400, json={"error": {"message": "bad"}})

    with pytest.raises(LLMUnavailableError):
        _client(bad_request).generate_json(_request())
    assert calls["n"] == 1
    with pytest.raises(LLMNotConfiguredError):
        GeminiClient(_settings(GEMINI_API_KEY=None), _llm_settings()).generate_json(_request())


@pytest.mark.parametrize(
    "body",
    [
        {"candidates": [{"content": {"parts": [{"text": "not json"}]}, "finishReason": "STOP"}]},
        {"candidates": [{"content": {"parts": [{"text": "[1,2]"}]}}]},
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"content": {"parts": [{"text": "{}"}]}, "finishReason": "SAFETY"}]},
    ],
)
def test_invalid_outputs(body) -> None:
    with pytest.raises(LLMInvalidOutputError):
        _client(lambda _r: httpx.Response(200, json=body)).generate_json(_request())


def test_thought_parts_are_ignored_and_fences_tolerated() -> None:
    body = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "thinking...", "thought": True},
                        {"text": '```json\n{"a": 1}\n```'},
                    ]
                },
                "finishReason": "STOP",
            }
        ]
    }
    resp = _client(lambda _r: httpx.Response(200, json=body)).generate_json(_request())
    assert resp.data == {"a": 1}
    assert resp.input_tokens is None and resp.output_tokens is None


def test_parse_retry_after_http_date() -> None:
    now = datetime(2026, 12, 27, 12, 0, 0, tzinfo=UTC)
    future = (now + timedelta(seconds=30)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    assert parse_retry_after(future, now=now) == pytest.approx(30.0)
    assert parse_retry_after("bogus") is None
    assert parse_retry_after(None) is None


def test_list_models_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["x-goog-api-key"] == SYNTHETIC_KEY
        if req.url.params.get("pageToken") == "p2":
            return httpx.Response(200, json={"models": [{"name": "models/b"}]})
        return httpx.Response(
            200,
            json={
                "models": [{"name": "models/a", "supportedGenerationMethods": ["generateContent"]}],
                "nextPageToken": "p2",
            },
        )

    names = [m["name"] for m in _client(handler).list_models()]
    assert names == ["models/a", "models/b"]


def test_price_env_key_and_cost(monkeypatch) -> None:
    assert price_env_key("models/gemini-3.5-flash", "INPUT") == "GEMINI_PRICE_GEMINI_3_5_FLASH_INPUT_PER_MTOK"
    cfg = LLMSettings()
    monkeypatch.delenv("GEMINI_PRICE_GEMINI_X_INPUT_PER_MTOK", raising=False)
    assert estimate_cost_usd(cfg, "gemini-x", 1000, 1000) is None
    monkeypatch.setenv("GEMINI_PRICE_GEMINI_X_INPUT_PER_MTOK", "2")
    assert estimate_cost_usd(cfg, "gemini-x", 1000, 1000) is None  # output price missing
    monkeypatch.setenv("GEMINI_PRICE_GEMINI_X_OUTPUT_PER_MTOK", "4")
    assert estimate_cost_usd(cfg, "gemini-x", 1_000_000, 500_000) == pytest.approx(4.0)


class _Inner:
    def __init__(self, exc=None) -> None:
        self.exc = exc
        self.n = 0

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        self.n += 1
        if self.exc:
            raise self.exc
        return LLMResponse(data={}, model=request.model, input_tokens=7, output_tokens=3, latency_ms=2.0)


def test_tracked_llm_records_rows_and_enforces_budget(test_engine) -> None:
    with create_session_factory(test_engine)() as db:
        tracker = UsageTracker(db, LLMSettings(LLM_DAILY_REQUEST_BUDGET=2))
        inner = _Inner()
        llm = TrackedLLM(inner, tracker)
        llm.generate_json(_request())
        failing = TrackedLLM(_Inner(LLMUnavailableError("x")), tracker)
        with pytest.raises(LLMUnavailableError):
            failing.generate_json(_request(purpose="general_explanation"))
        with pytest.raises(LLMBudgetExceededError):
            llm.generate_json(_request())
        assert inner.n == 1
        rows = db.query(LLMUsageEvent).all()
        assert sorted(r.status for r in rows) == ["ok", "unavailable"]
        ok = next(r for r in rows if r.status == "ok")
        assert (ok.input_tokens, ok.output_tokens, ok.prompt_version) == (7, 3, "classify_question@1.0.0")

        # Not-configured errors are not counted as Gemini calls
        quiet = TrackedLLM(_Inner(LLMNotConfiguredError("no key")), UsageTracker(db, LLMSettings()))
        with pytest.raises(LLMNotConfiguredError):
            quiet.generate_json(_request())
        assert db.query(LLMUsageEvent).count() == 2


def test_usage_summary_buckets_by_utc_day(test_engine) -> None:
    now = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    with create_session_factory(test_engine)() as db:
        for offset, cache_hit, status in ((0, False, "ok"), (0, True, "cache_hit"), (1, False, "unavailable"), (9, False, "ok")):
            db.add(
                LLMUsageEvent(
                    created_at=now - timedelta(days=offset), model="m", purpose="p",
                    status=status, cache_hit=cache_hit, input_tokens=5, output_tokens=2,
                )
            )
        db.commit()
        s = UsageTracker(db, LLMSettings(), clock=lambda: now).summary(days=7)
    assert s["today"] == {
        "requests": 1, "input_tokens": 5, "output_tokens": 2,
        "estimated_cost_usd": None, "cache_hits": 1, "errors": 0,
    }
    assert [d["date"] for d in s["last_7_days"]][-1] == "2026-12-27"
    assert s["last_7_days"][-2]["requests"] == 1
    assert sum(d["requests"] for d in s["last_7_days"]) == 2  # 9-day-old row excluded


def test_query_embedding_cache_hit_miss_and_document_passthrough(test_engine) -> None:
    class _Emb:
        def __init__(self) -> None:
            self.calls: list[str] = []

        @property
        def spec(self) -> EmbeddingSpec:
            return EmbeddingSpec("models/fake", "v1", 4)

        def embed_text(self, text: str, *, task_type: str) -> list[float]:
            self.calls.append(task_type)
            return [0.5, 0.5, 0.5, 0.5]

    with create_session_factory(test_engine)() as db:
        inner = _Emb()
        cached = CachingQueryEmbeddingProvider(inner, db, ttl_sec=60)
        assert cached.spec.dimensions == 4
        cached.embed_text("apa itu ijma", task_type="RETRIEVAL_QUERY")
        cached.embed_text("apa itu ijma", task_type="RETRIEVAL_QUERY")
        cached.embed_text("doc", task_type="RETRIEVAL_DOCUMENT")
        cached.embed_text("doc", task_type="RETRIEVAL_DOCUMENT")
        assert inner.calls == ["RETRIEVAL_QUERY", "RETRIEVAL_DOCUMENT", "RETRIEVAL_DOCUMENT"]
        assert (cached.cache_hits, cached.cache_misses) == (1, 1)

        disabled = CachingQueryEmbeddingProvider(inner, db, ttl_sec=60, enabled=False)
        disabled.embed_text("apa itu ijma", task_type="RETRIEVAL_QUERY")
        assert inner.calls.count("RETRIEVAL_QUERY") == 2


def test_admin_models_endpoint_reports_availability(client: TestClient, admin_headers) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "models/gemini-test-flash"}, {"name": "models/gemini-embedding-2"}]},
        )

    gem = GeminiClient(
        _settings(EMBEDDING_MODEL_NAME="models/gemini-embedding-2"),
        _llm_settings(),
        transport=httpx.MockTransport(handler),
    )
    client.app.dependency_overrides[get_llm_admin_client] = lambda: gem
    try:
        assert client.get("/api/v1/admin/llm/models").status_code in (401, 403)
        resp = client.get("/api/v1/admin/llm/models", headers=admin_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert set(body["configured"]) >= {"answer_model", "classifier_model", "embedding_model"}
        assert body["error"] is None
        assert body["available"]["embedding_model"] is True
        assert isinstance(body["available"]["classifier_model"], bool)
        assert datetime.fromisoformat(body["checked_at"])
    finally:
        client.app.dependency_overrides.pop(get_llm_admin_client, None)


def test_admin_models_endpoint_reports_error_without_secrets(client: TestClient, admin_headers) -> None:
    gem = GeminiClient(
        _settings(), _llm_settings(), transport=httpx.MockTransport(lambda _r: httpx.Response(503))
    )
    client.app.dependency_overrides[get_llm_admin_client] = lambda: gem
    try:
        body = client.get("/api/v1/admin/llm/models", headers=admin_headers).json()
        assert body["error"] and SYNTHETIC_KEY not in body["error"]
        assert all(v is False for v in body["available"].values())
    finally:
        client.app.dependency_overrides.pop(get_llm_admin_client, None)


def test_request_deadline_caps_timeout_and_skips_retries() -> None:
    import time as _time

    calls = {"n": 0}

    def handler(_r):
        calls["n"] += 1
        return httpx.Response(503)

    sleeps: list[float] = []
    client = _client(handler, sleeps)
    with pytest.raises(LLMUnavailableError):
        client.generate_json(_request(deadline=_time.monotonic() - 1))
    assert calls["n"] == 0
    # Deadline too close for a retry: one attempt, no sleep
    with pytest.raises(LLMUnavailableError):
        client.generate_json(_request(deadline=_time.monotonic() + 1.5))
    assert calls["n"] == 1 and sleeps == []
