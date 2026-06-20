"""Runtime configuration.

Secrets come from the environment (or a local ``.env``), never hard-coded. The
keys are optional so the agent can run fully mocked in tests with zero spend;
the live determination/eval path validates their presence at the call site.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Canonical model ids (env-canonical as of Jun 2026). The build artifact's dated
# Haiku id and "Opus 4.7" were stale; see ASSUMPTIONS.md.
SONNET_MODEL = "claude-sonnet-4-6"
HAIKU_MODEL = "claude-haiku-4-5-20251001"
OPUS_JUDGE_MODEL = "claude-opus-4-8"


class Settings(BaseSettings):
    """Process configuration, populated from environment variables / ``.env``."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- credentials (optional; required only on the live path) ---
    anthropic_api_key: str = ""
    voyage_api_key: str = ""

    # --- rulebook vector store ---
    qdrant_url: str | None = None
    qdrant_path: str | None = None
    qdrant_collection: str = "defi_rulebook"
    voyage_model: str = "voyage-3-large"
    voyage_dim: int = 256

    # --- tracing / screening ---
    trace_depth: int = 3

    # --- conformal abstention ---
    abstention_alpha: float = 0.05
    abstention_threshold: float = 0.5  # conservative default; overwritten by calibration
    conformal_path: str = "config/conformal.json"

    # --- approval gate ---
    slack_bot_token: str = ""
    slack_approval_channel: str = "#defi-compliance"
    approval_timeout_s: int = 3600

    # --- audit ---
    audit_log_path: str = "audit_log.jsonl"

    # --- synthetic data ---
    graph_seed: int = 42

    # --- models ---
    sonnet_model: str = SONNET_MODEL
    haiku_model: str = HAIKU_MODEL
    opus_model: str = OPUS_JUDGE_MODEL


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""
    return Settings()
