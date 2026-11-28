import json
import pathlib
import re

from playwright.sync_api import expect

from app.domain.normalize import fold, normalize

ROOT = pathlib.Path(__file__).resolve().parents[2]


def must_contain(clip_id):
    raw = json.loads((ROOT / "fixtures/audio/manifest.json").read_text(encoding="utf-8"))
    clips = raw["clips"] if isinstance(raw, dict) else raw
    return next(e for e in clips if e["id"] == clip_id)["must_contain"]


def test_real_wav_becomes_a_transcript_through_the_browser(open_app):
    page, external = open_app("danger_bp.wav")
    page.get_by_test_id("mic-button").click()
    expect(page.get_by_test_id("transcript")).to_have_text(re.compile(r"\S"), timeout=20_000)
    expect(page.get_by_test_id("status")).to_have_attribute(
        "data-state", re.compile(r"^(review|readback|awaiting-confirm)$"), timeout=40_000
    )
    text = fold(normalize(page.get_by_test_id("transcript").inner_text()))
    assert any(fold(w) in text for w in must_contain("danger_bp")), text
    assert external == []
