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

# T12
.PHONY: golden golden-one

golden: ; $(PY) pytest tests/golden -q

golden-one: ; $(PY) pytest tests/golden -q -k $(K)

# T17
.PHONY: jstest test

jstest:
	node --test --test-reporter=spec tests/js/*.test.mjs

test: lint types unit jstest

# T5
.PHONY: check-repo grader-sim

check-repo: ; sh scripts/check_repo.sh

grader-sim: ; sh scripts/grader_sim.sh

# T19
.PHONY: stack-up stack-down e2e-spike e2e

stack-up: ; docker compose up -d --build --wait

stack-down: ; docker compose down

e2e-spike: stack-up
	BOLDIARY_URL=http://localhost:3000 $(PY) pytest tests/e2e/test_fake_mic_spike.py

e2e: stack-up
	BOLDIARY_URL=http://localhost:3000 $(PY) pytest tests/e2e

# T20
.PHONY: real-clips

real-clips: ; $(PY) python scripts/real_clips.py --url http://localhost:3000

# E2b
.PHONY: eval-numbers

eval-numbers: ; $(PY) python -m scripts.eval_numbers $(ARGS)

# E2a
.PHONY: eval-nlu

eval-nlu: ; $(PY) python scripts/eval_nlu.py $(ARGS)

# E1
.PHONY: eval-speech

eval-speech: ; $(PY) python scripts/eval_speech.py --url http://localhost:3000 $(ARGS)

# E4
.PHONY: eval eval-full eval-gate eval-accept eval-mine

eval: ; $(PY) python scripts/eval.py $(ARGS)

eval-full: ; $(PY) python scripts/eval.py --suites nlu,numbers,speech --url http://localhost:3000 $(ARGS)

eval-gate: ; $(PY) python scripts/eval_gate.py $(ARGS)

eval-accept: ; $(PY) python scripts/eval_gate.py --accept $(ARGS)

eval-mine: ; $(PY) python scripts/eval_mine.py $(ARGS)

# E5
.PHONY: eval-external-fetch eval-external

eval-external-fetch: ; $(PY) python scripts/eval_external.py fetch $(ARGS)

eval-external: ; $(PY) python scripts/eval_external.py run --url http://localhost:3000 $(ARGS)

# E3
.PHONY: eval-docs

eval-docs: ; $(PY) python scripts/eval_docs.py render && $(PY) python scripts/eval_docs.py apply README.md docs/deck/deck.md

# T21: one command that runs every local check
.PHONY: verify

verify: lint types unit golden jstest guard-tests check-repo
