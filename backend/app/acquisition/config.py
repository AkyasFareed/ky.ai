"""Acquisition-specific settings (kept out of app.core.config on purpose).

All values come from environment variables. Licence policy defaults to
"classical_public_domain" (owner decision); budgets are small and runs bounded.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LicensePolicy = Literal["manual", "classical_public_domain"]


class AcquisitionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    ACQUISITION_ENABLED: bool = True

    # --- Licensing --------------------------------------------------------------
    # Owner decision 2026-12-27 ("Klasik otomatis"): default "classical_public_domain".
    # "classical_public_domain": auto-approve only works whose author died on/before
    # ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI according to source-supplied metadata
    # (never LLM-inferred); unknown death year -> manual book queue.
    # "manual": no automatic licence approval; every book waits in the owner's queue.
    ACQUISITION_LICENSE_POLICY: LicensePolicy = "classical_public_domain"
    ACQUISITION_PD_MAX_DEATH_YEAR_HIJRI: int = Field(default=1350, ge=1, le=1500)
    # Shamela does not return a death-year field, but its catalog search accepts a
    # date_to filter that (verified live 2026-12-27) bounds the author's death year
    # (Hijri). When True, a book returned by Shamela under date_to <= the PD limit
    # counts as source-attested evidence of an upper bound. Never inferred by an LLM.
    ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER: bool = True

    # --- Public visibility ----------------------------------------------------------
    PUBLIC_AUTO_CHECKED_ENABLED: bool = True

    # --- Scheduling / runs --------------------------------------------------------
    ACQUISITION_CRON_SECRET: SecretStr | None = None
    ACQUISITION_RUN_TIME_BUDGET_SEC: float = Field(default=45.0, gt=0.0, le=55.0)
    ACQUISITION_DEFAULT_MAX_JOBS: int = Field(default=20, ge=1, le=100)
    ACQUISITION_LEASE_SEC: int = Field(default=120, ge=10, le=3600)
    ACQUISITION_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    ACQUISITION_BACKOFF_BASE_SEC: int = Field(default=60, ge=1)
    ACQUISITION_BACKOFF_MAX_SEC: int = Field(default=6 * 3600, ge=1)
    ACQUISITION_AUTO_SEED_SUBJECTS: bool = True
    ACQUISITION_REDISCOVER_AFTER_HOURS: int = Field(default=24 * 7, ge=1)

    # --- Budgets & rate limits (per connector, per UTC day) -----------------------
    ACQUISITION_DAILY_MCP_CALLS: int = Field(default=300, ge=0)
    ACQUISITION_DAILY_EMBEDDINGS: int = Field(default=500, ge=0)
    # Optional per-connector overrides, e.g. {"shamela": {"mcp_calls": 100}}
    ACQUISITION_BUDGET_OVERRIDES: dict[str, dict[str, int]] = Field(default_factory=dict)
    ACQUISITION_MIN_SECONDS_BETWEEN_CALLS: float = Field(default=1.0, ge=0.0, le=30.0)

    # --- Discovery & fetching ----------------------------------------------------------
    ACQUISITION_PAGES_PER_DISCOVERY: int = Field(default=10, ge=1, le=40)
    ACQUISITION_FETCH_BATCH_PAGES: int = Field(default=4, ge=1, le=4)
    # Shamela category ids used to scope fiqh subjects (16 = الفقه الشافعي).
    ACQUISITION_FIQH_CATEGORY_IDS: list[int] = Field(default_factory=lambda: [16])

    # --- Extraction integrity thresholds -------------------------------------------
    ACQUISITION_MIN_ARABIC_LETTERS: int = Field(default=80, ge=1)
    ACQUISITION_MIN_ARABIC_RATIO: float = Field(default=0.6, ge=0.0, le=1.0)

    # --- Coverage thresholds (public passages per subject) --------------------------
    ACQUISITION_COVERAGE_ENOUGH_MIN: int = Field(default=20, ge=1)

    ACQUISITION_EMBED_AFTER_IMPORT: bool = True

    # Connectors whose items are discovery seeds only: their text is never staged or
    # published; only a restricted title + canonical URL record is kept (owner decision).
    ACQUISITION_SEED_ONLY_CONNECTORS: list[str] = Field(default_factory=lambda: ["piss_ktb"])

    def budget_limit(self, connector: str, kind: str) -> int:
        override = self.ACQUISITION_BUDGET_OVERRIDES.get(connector, {})
        if kind in override:
            return int(override[kind])
        if kind == "embeddings":
            return self.ACQUISITION_DAILY_EMBEDDINGS
        return self.ACQUISITION_DAILY_MCP_CALLS


@lru_cache
def get_acquisition_settings() -> AcquisitionSettings:
    return AcquisitionSettings()
