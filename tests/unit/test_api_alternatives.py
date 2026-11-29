"""`alternatives` on POST /api/extract and POST /api/reply (the N-best hypotheses of a voice turn).

An absent or empty list is today's exact behaviour; the limits are the ones of `text`; a sign only
an alternative heard comes back as a yellow check and never as a red one."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import MAX_ALTERNATIVES, MAX_TEXT_CHARS
from app.config import load_settings
from app.domain.dates import IST
from app.main import create_app

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
BLEEDING = "खून आ रहा है"
INVALID = {"error": {"code": "invalid_request"}}
CHECK_LEAD = "जाँचिए"
RED_LEAD = "ख़तरे का संकेत"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )
    with TestClient(create_app(settings)) as c:
        c.app.state.clock = lambda: NOW
        yield c


def extract(c: TestClient, **body: Any) -> dict[str, Any]:
    response = c.post("/api/extract", json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def reply(c: TestClient, record: dict[str, Any], text: str, **extra: Any) -> dict[str, Any]:
    body = {"text": text, "record": record, "state": "correcting", **extra}
    response = c.post("/api/reply", json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def post_raw(c: TestClient, path: str, body: dict[str, Any]) -> Any:
    """POST with json.dumps, which escapes a lone surrogate as \\ud800 so the request is ASCII."""
    return c.post(path, content=json.dumps(body), headers={"content-type": "application/json"})


def levels(record: dict[str, Any]) -> dict[str, str]:
    return {flag["code"]: flag["level"] for flag in record["danger_signs"]}


def test_the_limits_are_four_alternatives_of_two_thousand_characters() -> None:
    assert (MAX_ALTERNATIVES, MAX_TEXT_CHARS) == (4, 2000)


# --- /api/extract ------------------------------------------------------------------------------


def test_an_absent_null_or_empty_list_is_the_same_answer(client: TestClient) -> None:
    plain = extract(client, text=SITA, visit_type="antenatal")
    assert extract(client, text=SITA, visit_type="antenatal", alternatives=None) == plain
    assert extract(client, text=SITA, visit_type="antenatal", alternatives=[]) == plain


def test_an_alternative_sign_comes_back_as_a_yellow_check_and_never_red(
    client: TestClient,
) -> None:
    plain = extract(client, text=SITA, visit_type="antenatal")
    answer = extract(client, text=SITA, visit_type="antenatal", alternatives=[SITA, BLEEDING])
    assert levels(answer["record"]) == {"ANC_BLEEDING": "check"}
    assert answer["red"] == []
    assert answer["missing"] == plain["missing"]
    answer["record"]["danger_signs"] = []
    assert answer["record"] == plain["record"]  # nothing but the flags came from the alternative


def test_the_read_back_of_the_answer_speaks_the_check(client: TestClient) -> None:
    plain = extract(client, text=SITA, visit_type="antenatal")
    answer = extract(client, text=SITA, visit_type="antenatal", alternatives=[BLEEDING])
    assert answer["readback_hi"].startswith(f"{CHECK_LEAD}:")
    assert RED_LEAD not in answer["readback_hi"]
    assert plain["readback_hi"] != answer["readback_hi"]


def test_a_sign_the_top_text_has_keeps_its_level(client: TestClient) -> None:
    answer = extract(client, text=BLEEDING, visit_type="antenatal", alternatives=["खून आ रहा"])
    assert levels(answer["record"]) == {"ANC_BLEEDING": "red"}
    assert answer["red"] == ["ANC_BLEEDING"]


def test_the_alternatives_are_read_with_the_visit_type_of_the_request(client: TestClient) -> None:
    child = extract(client, text=SITA, visit_type="child", alternatives=[BLEEDING])
    assert child["record"]["danger_signs"] == []
    newborn = extract(client, text=SITA, visit_type="newborn", alternatives=[BLEEDING])
    assert levels(newborn["record"]) == {"PNC_HEAVY_BLEEDING": "check"}


def test_the_alternatives_are_read_with_the_household_card_of_the_request(
    client: TestClient,
) -> None:
    answer = extract(client, text=SITA, beneficiary_id="B04", alternatives=["बुखार है"])
    assert levels(answer["record"]) == {"NB_COLD_OR_FEVER": "check"}


def test_a_denial_in_an_alternative_adds_nothing(client: TestClient) -> None:
    answer = extract(client, text=SITA, visit_type="antenatal", alternatives=["बुखार नहीं है"])
    assert answer["record"]["danger_signs"] == []


# --- /api/reply --------------------------------------------------------------------------------


def test_a_reply_with_an_alternative_sign_returns_the_check_the_record_and_the_speech(
    client: TestClient,
) -> None:
    record = extract(client, text=SITA, visit_type="antenatal")["record"]
    plain = reply(client, record, "नहीं फॉलो अप परसों")
    answer = reply(
        client,
        record,
        "नहीं फॉलो अप परसों",
        alternatives=[f"नहीं फॉलो अप परसों {BLEEDING}", "नहीं फॉलो अप परसो"],
    )
    assert answer["changed"] == plain["changed"] == ["follow_up_date"]
    assert answer["record"]["follow_up_date"] == plain["record"]["follow_up_date"]
    assert levels(answer["record"]) == {"ANC_BLEEDING": "check"}
    assert [(f["code"], f["level"]) for f in answer["command"]["added_flags"]] == [
        ("ANC_BLEEDING", "check")
    ]
    assert answer["red"] == []
    assert f"{CHECK_LEAD}:" in answer["speak_text"] and RED_LEAD not in answer["speak_text"]


def test_a_reply_with_no_or_empty_alternatives_is_the_same_answer(client: TestClient) -> None:
    record = extract(client, text=SITA, visit_type="antenatal")["record"]
    plain = reply(client, record, "नहीं फॉलो अप परसों")
    assert reply(client, record, "नहीं फॉलो अप परसों", alternatives=[]) == plain
    assert reply(client, record, "नहीं फॉलो अप परसों", alternatives=None) == plain


def test_a_confirm_is_not_widened_by_an_alternative(client: TestClient) -> None:
    record = extract(client, text=SITA, visit_type="antenatal")["record"]
    plain = reply(client, record, "हाँ", state="awaiting-confirm")
    answer = reply(client, record, "हाँ", state="awaiting-confirm", alternatives=[BLEEDING])
    assert answer["command"]["kind"] == "confirm"
    assert answer == plain


# --- validation --------------------------------------------------------------------------------

BAD_LISTS = [
    pytest.param([SITA] * (MAX_ALTERNATIVES + 1), id="five"),
    pytest.param([""], id="empty-string"),
    pytest.param(["   "], id="blank-string"),
    pytest.param(["\n\t "], id="whitespace"),
    pytest.param(["\u00a0"], id="no-break-space"),
    pytest.param(["अ" * (MAX_TEXT_CHARS + 1)], id="too-long"),
    pytest.param([SITA, "x\ud800y"], id="lone-surrogate"),
    pytest.param([1], id="number"),
    pytest.param([None], id="null-item"),
    pytest.param(SITA, id="a-string"),
    pytest.param({"a": SITA}, id="an-object"),
]


@pytest.mark.parametrize("bad", BAD_LISTS)
def test_extract_refuses_bad_alternatives(client: TestClient, bad: Any) -> None:
    response = post_raw(client, "/api/extract", {"text": SITA, "alternatives": bad})
    assert response.status_code == 422
    assert response.json() == INVALID


@pytest.mark.parametrize("bad", BAD_LISTS)
def test_reply_refuses_bad_alternatives(client: TestClient, bad: Any) -> None:
    record = extract(client, text=SITA, visit_type="antenatal")["record"]
    body = {"text": "नहीं फॉलो अप परसों", "record": record, "state": "correcting"}
    response = post_raw(client, "/api/reply", {**body, "alternatives": bad})
    assert response.status_code == 422
    assert response.json() == INVALID


def test_the_limits_themselves_are_accepted(client: TestClient) -> None:
    longest = "अ" * MAX_TEXT_CHARS
    answer = extract(
        client, text=SITA, visit_type="antenatal", alternatives=[longest] * MAX_ALTERNATIVES
    )
    assert answer["record"]["danger_signs"] == []
    assert extract(client, text=SITA, alternatives=["क"])["record"]["danger_signs"] == []


def test_the_error_never_echoes_an_alternative(client: TestClient) -> None:
    private_words = "सीता का गुप्त शब्द"
    response = client.post(
        "/api/extract", json={"text": SITA, "alternatives": [private_words, "   "]}
    )
    assert response.status_code == 422
    assert private_words not in response.text
