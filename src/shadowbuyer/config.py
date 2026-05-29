"""Application settings for the Booking audit system.

This module is intentionally limited to runtime configuration. It does not
perform network calls, create clients, or write evidence artifacts. Those
side effects belong to later pipeline layers.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _clean_env_string(value: str) -> str:
    """Normalize quoted environment values without changing their content."""

    return value.strip().strip("\"'")


class Settings(BaseSettings):
    """Environment-backed runtime settings.

    The evidence directory is the canonical root for all local artifacts:
    raw HTML, screenshots, manifests, reports, and append-only audit logs.
    Neo4j is configured here only for the asynchronous downstream lineage
    loader; it must not be placed on the synchronous capture path.
    """

    # Bright Data / Unlocker credentials.
    brightdata_api_key: str = Field(
        "",
        validation_alias=AliasChoices(
            "BRIGHTDATA_API_KEY",
            "BRD_API_KEY",
            "BRD_TOKEN",
        ),
        description="Bearer token for the Bright Data Unlocker API.",
    )
    brightdata_unlocker_endpoint: str = Field(
        "https://api.brightdata.com/request",
        validation_alias=AliasChoices(
            "BRIGHTDATA_UNLOCKER_ENDPOINT",
            "BRD_UNLOCKER_ENDPOINT",
        ),
        description="Bright Data Unlocker API endpoint.",
    )
    brightdata_superproxy_url: str = Field(
        "http://brd.superproxy.io:22225",
        validation_alias=AliasChoices(
            "BRIGHTDATA_SUPERPROXY_URL",
            "BRD_SUPERPROXY_URL",
        ),
        description="Bright Data SuperProxy URL for proxy-oriented paths.",
    )
    brightdata_host: str = Field(
        "brd.superproxy.io",
        validation_alias=AliasChoices("BRIGHTDATA_HOST", "BRD_HOST"),
    )
    brightdata_port: int = Field(
        22225,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("BRIGHTDATA_PORT", "BRD_PORT"),
    )
    brightdata_username: str = Field(
        "",
        validation_alias=AliasChoices(
            "BRIGHTDATA_USERNAME",
            "BRIGHTDATA_USER",
            "BRD_UNLOCKER_USER",
            "BRD_USER",
        ),
    )
    brightdata_password: str = Field(
        "",
        validation_alias=AliasChoices(
            "BRIGHTDATA_PASSWORD",
            "BRIGHTDATA_PASS",
            "BRD_UNLOCKER_PASS",
            "BRD_PASS",
        ),
    )
    brightdata_zone: str = Field(
        "unlocker",
        validation_alias=AliasChoices("BRIGHTDATA_ZONE", "BRD_ZONE"),
    )

    # Neo4j downstream lineage loader settings.
    neo4j_uri: str = Field("bolt://localhost:7687", alias="NEO4J_URI")
    neo4j_user: str = Field("neo4j", alias="NEO4J_USER")
    neo4j_password: str = Field("", alias="NEO4J_PASSWORD")
    neo4j_database: str = Field("neo4j", alias="NEO4J_DATABASE")

    # Concurrency and rate limiting. Defaults stay conservative; hackathon
    # country probes may fan out to four workers.
    worker_count: int = Field(3, ge=1, le=4, alias="WORKER_COUNT")
    max_concurrent_requests: int = Field(3, ge=1, alias="MAX_CONCURRENT_REQUESTS")
    requests_per_second: float = Field(1.0, gt=0, alias="REQUESTS_PER_SECOND")
    request_timeout_seconds: float = Field(45.0, gt=0, alias="REQUEST_TIMEOUT_SECONDS")
    retry_attempts: int = Field(2, ge=0, alias="RETRY_ATTEMPTS")
    retry_backoff_seconds: float = Field(1.5, ge=0, alias="RETRY_BACKOFF_SECONDS")

    # Route D renderer settings.
    renderer_backend: str = Field("playwright", alias="RENDERER_BACKEND")
    renderer_timeout_ms: int = Field(30_000, gt=0, alias="RENDERER_TIMEOUT_MS")

    # Experiment defaults.
    default_countries: str = Field("CN,US,DE", alias="DEFAULT_COUNTRIES")
    default_repetitions: int = Field(10, ge=1, alias="DEFAULT_REPETITIONS")
    sampling_window_seconds: int = Field(600, ge=1, alias="SAMPLING_WINDOW_SECONDS")
    dispatch_jitter_max_ms: int = Field(800, ge=0, alias="DISPATCH_JITTER_MAX_MS")

    # Statistical policy.
    stats_prefer_nonparametric: bool = Field(True, alias="STATS_PREFER_NONPARAMETRIC")
    stats_alpha: float = Field(0.05, gt=0, lt=1, alias="STATS_ALPHA")
    stats_normality_min_n: int = Field(8, ge=3, alias="STATS_NORMALITY_MIN_N")

    # LLM extraction settings. Extraction must consume stored evidence, not
    # ephemeral in-memory evidence that bypasses SHA-256 persistence.
    anthropic_api_key: str = Field("", alias="ANTHROPIC_API_KEY")
    openai_api_key: str = Field("", alias="OPENAI_API_KEY")
    llm_base_url: str = Field("https://lanyiapi.com", alias="LLM_BASE_URL")
    llm_model: str = Field("claude-sonnet-4-6", alias="LLM_MODEL")
    llm_temperature: float = Field(0.0, ge=0.0, le=2.0, alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(512, ge=1, alias="LLM_MAX_TOKENS")
    screenshot_ai_provider: str = Field("disabled", alias="SCREENSHOT_AI_PROVIDER")
    screenshot_ai_model: str = Field("", alias="SCREENSHOT_AI_MODEL")
    screenshot_ai_base_url: str = Field("", alias="SCREENSHOT_AI_BASE_URL")
    screenshot_ai_api_key: str = Field(
        "",
        validation_alias=AliasChoices("SCREENSHOT_AI_API_KEY", "VISION_API_KEY"),
        description=(
            "Optional visual reviewer API key. Never required for offline replay "
            "and never printed by readiness checks."
        ),
    )
    screenshot_ai_enabled: bool = Field(False, alias="SCREENSHOT_AI_ENABLED")

    # Evidence artifact paths.
    evidence_dir: Path = Field(
        Path("artifacts"),
        alias="EVIDENCE_DIR",
        description="Canonical evidence artifact root.",
    )
    artifacts_root: Path = Field(
        Path("artifacts"),
        alias="ARTIFACTS_ROOT",
        description="Compatibility alias for evidence_dir used by existing code.",
    )
    audit_log_path: Path = Field(
        Path("artifacts/audit-log/audit.jsonl"),
        alias="AUDIT_LOG_PATH",
        description="Append-only JSONL audit log path.",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
        extra="ignore",
    )

    @field_validator("*", mode="before")
    @classmethod
    def strip_env_strings(cls, value: object) -> object:
        """Trim shell quoting that often appears in copied .env secrets."""

        if isinstance(value, str):
            return _clean_env_string(value)
        return value


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return a cached Settings instance for application entry points."""

    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
