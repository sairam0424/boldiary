PY := sh scripts/py

.PHONY: format lint types unit guard-tests

format: ; $(PY) ruff format .

lint: ; $(PY) ruff check . && $(PY) ruff format --check .

types: ; $(PY) mypy --strict app/config.py app/health.py && $(PY) mypy app

unit: ; $(PY) pytest $(wildcard tests/unit tests/meta)

guard-tests: ; sh scripts/guard_tests.sh

# T4
.PHONY: image
image: ; docker build --target runtime -t boldiary:local .
