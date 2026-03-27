"""
Unified config loader.

Loading order (later wins):
  1. YAML file (config.dev.yaml / config.prod.yaml / etc.)  – structural settings
  2. Environment variables / .env file                       – secrets & overrides

This means CI/CD pipelines only need to inject env vars; no .env file is required.
"""

import os
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)

# Mapping of env-var names → dotted YAML paths they override.
# Add new mappings here if you expose more settings via env vars.
ENV_TO_CONFIG: Dict[str, str] = {
    # Secrets (never store these in YAML)
    "OPENAI_API_KEY": "openai.api_key",
    "API_TOKEN":      "api.token",
    "ADMIN_TOKEN":    "api.admin_token",

    # NOTE: BASE_URL and SWAGGER_URL are intentionally NOT listed here.
    # They are defined per-environment in config.dev/staging/prod.yaml (api.base_url / api.swagger_url).
    # Use the --config CLI flag to select the right environment.
    # Only use the --base-url CLI flag if you need a one-off override.

    # Runtime overrides (handy in CI/CD to change without editing YAML)
    "OPENAI_MODEL":    "openai.model",
    "TEST_ENV":        "environment.name",
    "LOG_LEVEL":       "logging.level",
    "PYTEST_WORKERS":  "test_execution.max_workers",
    "TEST_TIMEOUT":    "test_execution.timeout_per_test",
    "REPORT_DIR":      "reporting.output_dir",
}


def _set_nested(cfg: Dict[str, Any], dotted_key: str, value: Any) -> None:
    """Set a value in a nested dict using a dotted key like 'openai.api_key'."""
    keys = dotted_key.split(".")
    node = cfg
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    node[keys[-1]] = value


def _coerce(value: str, existing: Any) -> Any:
    """Try to preserve the type already present in YAML (int, bool, float)."""
    if isinstance(existing, bool):
        return value.lower() in ("1", "true", "yes")
    if isinstance(existing, int):
        try:
            return int(value)
        except ValueError:
            return value
    if isinstance(existing, float):
        try:
            return float(value)
        except ValueError:
            return value
    return value


def _get_nested(cfg: Dict[str, Any], dotted_key: str) -> Any:
    """Retrieve a value by dotted key; returns None if missing."""
    keys = dotted_key.split(".")
    node = cfg
    for k in keys:
        if not isinstance(node, dict) or k not in node:
            return None
        node = node[k]
    return node


def load_config(config_path: str) -> Dict[str, Any]:
    """
    Load configuration from a YAML file and overlay with environment variables.

    Args:
        config_path: Path to the YAML config file (e.g. './configs/config.dev.yaml').

    Returns:
        Merged configuration dict.  Env-var values always win over YAML values.
    """
    cfg: Dict[str, Any] = {}

    # ── 1. Load YAML ──────────────────────────────────────────────────────────
    path = Path(config_path)
    if path.exists():
        with open(path, "r", encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh) or {}
        logger.debug("Loaded config from %s", path)
    else:
        logger.warning("Config file not found: %s — using env vars only", path)

    # ── 2. Overlay env vars ───────────────────────────────────────────────────
    overridden = []
    for env_var, dotted_key in ENV_TO_CONFIG.items():
        raw = os.getenv(env_var)
        if raw is not None:
            existing = _get_nested(cfg, dotted_key)
            value = _coerce(raw, existing)
            _set_nested(cfg, dotted_key, value)
            # Avoid logging secret values
            is_secret = any(s in env_var for s in ("KEY", "TOKEN", "SECRET", "PASSWORD"))
            display = "***" if is_secret else raw
            overridden.append(f"{env_var} → {dotted_key} = {display}")

    if overridden:
        logger.debug("Config overrides from environment:\n  %s", "\n  ".join(overridden))

    return cfg


def get_openai_api_key(cfg: Optional[Dict[str, Any]] = None) -> str:
    """
    Return the OpenAI API key.

    Checks (in order):
      1. cfg['openai']['api_key']  (already set by load_config from env)
      2. OPENAI_API_KEY env var    (fallback if called without a config)

    Raises ValueError if not found anywhere.
    """
    if cfg:
        key = _get_nested(cfg, "openai.api_key")
        if key:
            return key

    key = os.getenv("OPENAI_API_KEY")
    if key:
        return key

    raise ValueError(
        "OpenAI API key not found. "
        "Set OPENAI_API_KEY in your .env file (local) or as a CI/CD secret (pipeline)."
    )
