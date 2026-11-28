"""The reply path never raises (lane X6, finding 6).

With a household card tapped and a visit word said first ("टीकाकरण हो गया": visit type child, origin
speech), a reply that says "नाम" used to come back as a card person with origin "button" and no
quote, which `_correction_of` copied as a spoken correction: a ValidationError, a 500 from the
route. A person taken from the card is no spoken name; a spoken one keeps its quote.
"""

import random
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from app.config import load_settings
from app.domain.beneficiaries import load_roster
from app.domain.confirm import AskCode, CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from app.domain.readback import reply_speech
from app.domain.schema import FIELD_NAMES, VisitRecord
from app.main import create_app
from fastapi.testclient import TestClient
from tests.support.clock import NOW

ROSTER = load_roster()
SEED = 20261128

# (first sentence, card): each makes the visit type a spoken one while the card names the person.
CRASH_ROWS = [
    ("टीकाकरण हो गया", "B01"),
    ("पोषण आहार दिया", "B04"),
    ("नवजात की जाँच", "B08"),
    ("एचबीएनसी विजिट", "B12"),
    ("एएनसी विजिट", "B01"),
    ("टीकाकरण हो गया बीपी 120/80", "B01"),
]
NAME_REPLIES = [
    "नहीं नाम गलत है",
    "नाम",
    "नहीं नाम",
    "नाम रेखा देवी",
    "नहीं नाम बदलो",
    "गलत नाम",
    "नाम सीता देवी",
    "नाम बदलना है",
]


def _settings(tmp_path: Path):
    return replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    app = create_app(_settings(tmp_path_factory.mktemp("g3c-x6")))
    with TestClient(app, raise_server_exceptions=False) as c:
        c.app.state.clock = lambda: NOW
        yield c


def _http_first(c: TestClient, text: str, card: str | None) -> dict[str, Any]:
    body: dict[str, Any] = {"text": text}
    if card is not None:
        body["beneficiary_id"] = card
    response = c.post("/api/extract", json=body)
    assert response.status_code == 200, response.text
    record: dict[str, Any] = response.json()["record"]
    return record


@pytest.mark.parametrize("first,card", CRASH_ROWS)
@pytest.mark.parametrize("say", NAME_REPLIES)
def test_a_name_reply_after_a_card_and_a_spoken_visit_word_is_not_a_500(
    client: TestClient, first: str, card: str, say: str
) -> None:
    record = _http_first(client, first, card)
    assert record["visit_type"]["origin"] == "speech"
    assert record["beneficiary"]["origin"] == "button"
    response = client.post(
        "/api/reply", json={"text": say, "record": record, "state": "awaiting-confirm"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["command"]["kind"] in ("patch", "ask")
    assert body["speak_text"] != ""
    assert body["record"]["beneficiary"]["origin"] in ("button", "correction")


def test_the_exact_failing_route_input_gets_a_question_and_keeps_the_card(
    client: TestClient,
) -> None:
    record = _http_first(client, "टीकाकरण हो गया", "B01")
    response = client.post(
        "/api/reply",
        json={"text": "नहीं नाम गलत है", "record": record, "state": "awaiting-confirm"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["command"]["kind"] == "ask"
    assert body["command"]["ask"] == AskCode.NEED_VALUE
    assert body["command"]["field"] == "beneficiary"
    assert body["record"]["beneficiary"] == record["beneficiary"]


def test_a_spoken_name_after_the_word_name_still_patches_with_its_quote() -> None:
    record = extract("टीकाकरण हो गया", NOW, None, ROSTER, None, "B01")
    command = interpret_reply("नाम रेखा देवी", record, allow_confirm=True, roster=ROSTER)
    assert command.kind is CommandKind.PATCH and set(command.patch) == {"beneficiary"}
    person = command.patch["beneficiary"]
    assert person.origin == "speech" and person.source_quote
    after = apply_command(record, command)
    assert after.beneficiary.origin == "correction"
    assert after.beneficiary.source_quote
    assert after.beneficiary.value is not None and after.beneficiary.value.name == "रेखा देवी"


def test_the_control_weight_reply_still_patches_with_a_card() -> None:
    record = extract("टीकाकरण हो गया", NOW, None, ROSTER, None, "B01")
    command = interpret_reply("नहीं वजन 60 किलो", record, allow_confirm=True, roster=ROSTER)
    assert command.kind is CommandKind.PATCH and set(command.patch) == {"weight_kg"}
    assert apply_command(record, command).weight_kg.origin == "correction"


# --- the randomised guard -----------------------------------------------------------------------

FIRSTS = [
    "",
    "टीकाकरण हो गया",
    "पोषण आहार दिया",
    "नवजात की जाँच",
    "एएनसी विजिट",
    "एचबीएनसी विजिट",
    "बच्चे की जाँच",
    "बीपी 150/100",
    "खून आ रहा है",
    "बुखार नहीं है",
]
VISIT_WORDS = ["", "टीकाकरण हो गया", "पोषण आहार दिया", "नवजात की जाँच", "एचबीएनसी विजिट"]
NAMES = ["", "सीता देवी", "रेखा देवी", "मीना कुमारी", "सीता", "कोई और"]
CUES = ["", "नहीं", "गलत", "नहीं नाम", "नाम", "नाम गलत है", "नहीं नाम बदलो", "वजन 60 किलो"]
TAILS = [
    "",
    "बीपी 120/80",
    "खून आ रहा है",
    "तापमान 101 डिग्री",
    "फॉलो अप कल",
    "पीएचसी रेफर किया",
    "नवजात",
    "नवजात बच्चा",
    "हीमोग्लोबिन 9",
    "हाँ सही है",
    "रुको",
]
CARDS = [None, "B01", "B04", "B08", "B12", "B16"]
RANDOM_REPLIES = 360


def _sentences() -> list[tuple[str, str | None, str]]:
    rng = random.Random(SEED)
    rows = []
    for _ in range(RANDOM_REPLIES):
        first = " ".join(p for p in (rng.choice(VISIT_WORDS), rng.choice(FIRSTS)) if p)
        reply = " ".join(p for p in (rng.choice(CUES), rng.choice(NAMES), rng.choice(TAILS)) if p)
        rows.append((first or "आज की विजिट", rng.choice(CARDS), reply or "नाम"))
    return rows


def _domain_reply(first: str, card: str | None, say: str) -> None:
    record = extract(first, NOW, None, ROSTER, None, card)
    for allow in (True, False):
        command = interpret_reply(say, record, allow_confirm=allow, roster=ROSTER)
        after = apply_command(record, command)
        reply_speech(command, after, NOW.date())
        VisitRecord.model_validate(after.model_dump(mode="json"))


def test_no_random_reply_raises_in_the_domain() -> None:
    rows = _sentences()
    assert len(rows) >= 300
    for first, card, say in rows:
        _domain_reply(first, card, say)


def test_no_random_reply_is_a_5xx_through_the_route(client: TestClient) -> None:
    rows = _sentences()
    assert len(rows) >= 300
    for first, card, say in rows:
        record = _http_first(client, first, card)
        for state in ("awaiting-confirm", "correcting"):
            response = client.post(
                "/api/reply", json={"text": say, "record": record, "state": state}
            )
            assert response.status_code < 500, (first, card, say, response.text)
            assert response.status_code == 200, (first, card, say, response.text)


@pytest.mark.parametrize("first", [f for f in FIRSTS if f] + VISIT_WORDS[1:])
@pytest.mark.parametrize("card", CARDS)
@pytest.mark.parametrize("say", NAME_REPLIES)
def test_every_name_reply_is_safe_for_every_card_and_first_sentence(
    first: str, card: str | None, say: str
) -> None:
    _domain_reply(first, card, say)


# --- (c) no record the extractor can produce makes the reply layer raise --------------------------


def test_every_field_the_extractor_can_make_survives_a_correction() -> None:
    """A patch built from any field of any extracted record applies without raising."""
    rng = random.Random(SEED + 1)
    from app.domain.confirm import Command

    for _ in range(120):
        first = " ".join(
            p for p in (rng.choice(VISIT_WORDS), rng.choice(FIRSTS), rng.choice(TAILS)) if p
        )
        record = extract(first or "आज", NOW, None, ROSTER, None, rng.choice(CARDS))
        heard = extract(rng.choice(TAILS) or "आज", NOW, None, ROSTER, None, rng.choice(CARDS))
        for name in FIELD_NAMES:
            fld = getattr(heard, name)
            if fld.value is None:
                continue
            command = Command(kind=CommandKind.PATCH, patch={name: fld}, text="x")
            after = apply_command(record, command)
            VisitRecord.model_validate(after.model_dump(mode="json"))
