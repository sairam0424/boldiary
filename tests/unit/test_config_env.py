import re
from pathlib import Path

from app.config import CLASS_A_NAMES, ENV_NAMES, load_settings

ROOT = Path(__file__).resolve().parents[2]
NAME = re.compile(r"^#?\s*([A-Z][A-Z0-9_]*)=", re.M)
PAIR = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$", re.M)
COMPOSE_REF = re.compile(r"\$\{([A-Z][A-Z0-9_]*):-\}")
PINNED_BASE = re.compile(r"(?m)^ARG PY_IMAGE=python:3\.12\.\d+-slim-trixie@sha256:[0-9a-f]{64}$")
STAGE_SPLIT = re.compile(r"(?m)^FROM \S+ AS (\w+)$")
APP_CODE_RUN = re.compile(r"import (vosk|piper|onnxruntime|flask)|python -m|python -c")


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def dockerfile_stages() -> dict[str, str]:
    parts = STAGE_SPLIT.split(read("Dockerfile"))
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def run_instructions(stage: str) -> list[str]:
    """Return each RUN instruction of a stage with line continuations joined."""
    joined = re.sub(r"\\\n", " ", stage)
    return [line for line in joined.splitlines() if line.startswith("RUN ")]


def test_env_example_lists_every_variable():
    assert set(NAME.findall(read(".env.example"))) == set(ENV_NAMES)


def test_env_example_defaults_equal_built_in_defaults():
    pairs = dict(PAIR.findall(read(".env.example")))
    assert set(pairs) == set(CLASS_A_NAMES)
    assert load_settings(pairs) == load_settings({})


def test_compose_forwards_exactly_the_tunable_variables():
    assert set(COMPOSE_REF.findall(read("docker-compose.yml"))) == set(CLASS_A_NAMES)


def test_compose_has_the_required_and_no_forbidden_settings():
    compose = read("docker-compose.yml")
    for banned in (
        "env_file",
        "container_name",
        "privileged",
        "network_mode",
        "mem_limit",
        "version:",
    ):
        assert banned not in compose, banned
    for needed in (
        '"3000:3000"',
        "boldiary-data:/data",
        "image: boldiary:local",
        "read_only: true",
        "start_period: 90s",
        'test: ["CMD", "python", "-m", "app.healthcheck"]',
    ):
        assert needed in compose, needed


def test_dockerfile_stages_and_pins():
    text = read("Dockerfile")
    stages = dockerfile_stages()
    assert list(stages) == ["models", "base", "test", "runtime"]
    assert PINNED_BASE.search(text)
    assert "sha256sum -c SHA256SUMS" in stages["models"]
    assert "libatomic1" in stages["base"]
    assert "--require-hashes" in stages["base"]
    assert "USER 10001:10001" in stages["runtime"]
    assert "--interval=5s --timeout=5s --start-period=90s --retries=10" in stages["runtime"]
    assert "import vosk, onnxruntime, piper, flask" in stages["test"]
    for banned in ("priyamvada", "# syntax=", "<<"):
        assert banned not in text, banned


def test_inherited_stages_never_run_app_code():
    stages = dockerfile_stages()
    for name in ("base", "runtime"):
        for instruction in run_instructions(stages[name]):
            assert not APP_CODE_RUN.search(instruction), (name, instruction)
