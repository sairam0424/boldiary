from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.config import (
    CLASS_A_NAMES,
    CLASS_B_NAMES,
    ENV_NAMES,
    PIPER_VOICE,
    VOSK_MODEL,
    ConfigError,
    Settings,
    env_value,
    load_settings,
)


def test_defaults_match_the_interface():
    s = load_settings({})
    assert isinstance(s, Settings)
    assert s.sarvam_api_key == ""
    assert s.port == 3000
    assert s.data_dir == Path("data")
    assert s.model_dir == Path("models/unpacked")
    assert s.fixtures_dir == Path("fixtures")
    assert s.max_sessions == 4
    assert s.seed_demo is True
    assert s.log_level == "INFO"
    assert s.tts_engine == "piper"
    assert s.host == "0.0.0.0"
    assert s.vosk_model == VOSK_MODEL == "vosk-model-small-hi-0.22"
    assert s.piper_voice == PIPER_VOICE == "hi_IN-priyamvada-medium"
    assert env_value({}, "BOLDIARY_PORT", "3000") == "3000"
    assert env_value({"BOLDIARY_PORT": "  8080 "}, "BOLDIARY_PORT", "3000") == "8080"
    assert env_value({"BOLDIARY_PORT": "your_port"}, "BOLDIARY_PORT", "3000") == "3000"


@pytest.mark.parametrize("raw", ["", "  ", "your_sarvam_api_key", "replace_me", "ChangeMe"])
def test_placeholder_key_means_empty(raw):
    assert load_settings({"SARVAM_API_KEY": raw}).sarvam_api_key == ""


def test_real_looking_key_is_kept():
    assert load_settings({"SARVAM_API_KEY": "abc123"}).sarvam_api_key == "abc123"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BOLDIARY_TTS_ENGINE", "whisper"),
        ("BOLDIARY_PORT", "abc"),
        ("BOLDIARY_PORT", "70000"),
        ("BOLDIARY_MAX_SESSIONS", "0"),
        ("BOLDIARY_SEED_DEMO", "maybe"),
        ("BOLDIARY_LOG_LEVEL", "LOUD"),
    ],
)
def test_bad_values_raise_config_error_naming_the_variable(name, value):
    with pytest.raises(ConfigError, match=name):
        load_settings({name: value})


@pytest.mark.parametrize("raw", ["1", "true", "YES", "On"])
def test_seed_demo_truthy(raw):
    assert load_settings({"BOLDIARY_SEED_DEMO": raw}).seed_demo is True


@pytest.mark.parametrize("raw", ["0", "false", "No", "OFF"])
def test_seed_demo_falsy(raw):
    assert load_settings({"BOLDIARY_SEED_DEMO": raw}).seed_demo is False


def test_env_name_classes():
    assert len(ENV_NAMES) == 9
    assert len(CLASS_A_NAMES) == 5
    assert len(CLASS_B_NAMES) == 4
    assert set(CLASS_A_NAMES).isdisjoint(CLASS_B_NAMES)
    assert set(CLASS_A_NAMES) | set(CLASS_B_NAMES) == set(ENV_NAMES)


def test_settings_are_frozen():
    s = load_settings({})
    with pytest.raises(FrozenInstanceError):
        s.port = 1
