"""Runtime settings, read once from environment variables (canonical contract C7).

Nine variables exist and no more. A blank value, or a value that still looks like the
placeholder text from ``.env.example``, means "use the default", so a fresh clone starts
with no ``.env`` file and no secret key.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

VOSK_MODEL = "vosk-model-small-hi-0.22"
PIPER_VOICE = "hi_IN-priyamvada-medium"

# Compose forwards these five as ${VAR:-}; they are the tunable ones.
CLASS_A_NAMES: tuple[str, ...] = (
    "SARVAM_API_KEY",
    "BOLDIARY_MAX_SESSIONS",
    "BOLDIARY_SEED_DEMO",
    "BOLDIARY_LOG_LEVEL",
    "BOLDIARY_TTS_ENGINE",
)
# Image constants: set by the Dockerfile, not by compose.
CLASS_B_NAMES: tuple[str, ...] = (
    "BOLDIARY_PORT",
    "BOLDIARY_DATA_DIR",
    "BOLDIARY_MODEL_DIR",
    "BOLDIARY_FIXTURES_DIR",
)
ENV_NAMES: tuple[str, ...] = CLASS_A_NAMES + CLASS_B_NAMES

DEFAULT_PORT = 3000
DEFAULT_MAX_SESSIONS = 4
MIN_PORT = 1
MAX_PORT = 65535
MIN_SESSIONS = 1
MAX_SESSIONS_LIMIT = 64

PLACEHOLDER_PREFIXES = ("your_", "replace", "changeme")
TRUE_WORDS = frozenset({"1", "true", "yes", "on"})
FALSE_WORDS = frozenset({"0", "false", "no", "off"})
LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
TTS_ENGINES = frozenset({"piper", "off"})


class ConfigError(ValueError):
    """A setting has a value the app cannot use. The message names the variable."""


@dataclass(frozen=True, slots=True)
class Settings:
    sarvam_api_key: str
    port: int
    data_dir: Path
    model_dir: Path
    fixtures_dir: Path
    max_sessions: int
    seed_demo: bool
    log_level: str
    tts_engine: str
    host: str = "0.0.0.0"
    vosk_model: str = VOSK_MODEL
    piper_voice: str = PIPER_VOICE
    idle_s: float = 15.0  # constructor-only (contract C7): never read from the environment


def env_value(environ: Mapping[str, str], name: str, default: str) -> str:
    """Return the trimmed value of ``name``, or ``default`` if unset, blank or a placeholder."""
    raw = environ.get(name)
    if raw is None:
        return default
    value = raw.strip()
    if not value or value.lower().startswith(PLACEHOLDER_PREFIXES):
        return default
    return value


def _parse_int(name: str, value: str, low: int, high: int) -> int:
    try:
        number = int(value)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got {value!r}") from None
    if not low <= number <= high:
        raise ConfigError(f"{name} must be between {low} and {high}, got {number}")
    return number


def _parse_bool(name: str, value: str) -> bool:
    word = value.lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ConfigError(f"{name} must be one of 1, true, yes, on, 0, false, no, off, got {value!r}")


def _parse_choice(name: str, value: str, allowed: frozenset[str]) -> str:
    if value not in allowed:
        raise ConfigError(f"{name} must be one of {sorted(allowed)}, got {value!r}")
    return value


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Build ``Settings`` from ``environ`` (the process environment when omitted)."""
    env = os.environ if environ is None else environ
    return Settings(
        sarvam_api_key=env_value(env, "SARVAM_API_KEY", ""),
        port=_parse_int(
            "BOLDIARY_PORT", env_value(env, "BOLDIARY_PORT", str(DEFAULT_PORT)), MIN_PORT, MAX_PORT
        ),
        data_dir=Path(env_value(env, "BOLDIARY_DATA_DIR", "data")),
        model_dir=Path(env_value(env, "BOLDIARY_MODEL_DIR", "models/unpacked")),
        fixtures_dir=Path(env_value(env, "BOLDIARY_FIXTURES_DIR", "fixtures")),
        max_sessions=_parse_int(
            "BOLDIARY_MAX_SESSIONS",
            env_value(env, "BOLDIARY_MAX_SESSIONS", str(DEFAULT_MAX_SESSIONS)),
            MIN_SESSIONS,
            MAX_SESSIONS_LIMIT,
        ),
        seed_demo=_parse_bool("BOLDIARY_SEED_DEMO", env_value(env, "BOLDIARY_SEED_DEMO", "1")),
        log_level=_parse_choice(
            "BOLDIARY_LOG_LEVEL", env_value(env, "BOLDIARY_LOG_LEVEL", "INFO").upper(), LOG_LEVELS
        ),
        tts_engine=_parse_choice(
            "BOLDIARY_TTS_ENGINE",
            env_value(env, "BOLDIARY_TTS_ENGINE", "piper").lower(),
            TTS_ENGINES,
        ),
    )
