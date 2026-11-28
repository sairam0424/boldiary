from datetime import datetime, timedelta

from playwright.sync_api import expect

from app.domain.dates import IST

SAMPLE = "/?pace=0"
NO_MEDIA = "Object.defineProperty(navigator, 'mediaDevices', {get: () => undefined});"


def today():
    return datetime.now(IST).date()


def state(page, name, ms=40_000):
    expect(page.get_by_test_id("status")).to_have_attribute("data-state", name, timeout=ms)


def snapshot(page):
    return {
        t.get_attribute("data-testid"): t.get_attribute("data-value")
        for t in page.locator("[data-testid^='record-']").all()
        if t.get_attribute("data-value") is not None
    }


def test_sample_visit_shows_danger_banner_and_record(open_app):
    page, external = open_app(path=SAMPLE)
    page.get_by_test_id("sample-button").click()
    expect(page.get_by_test_id("danger-banner")).to_be_visible(timeout=30_000)
    expect(page.get_by_test_id("record-bp")).to_have_attribute("data-value", "150/100")
    state(page, "awaiting-confirm")
    assert external == []


def test_voice_correction_changes_only_follow_up_date(open_app):
    page, _ = open_app(path=SAMPLE)
    page.get_by_test_id("sample-button").click()
    state(page, "awaiting-confirm")
    before = snapshot(page)
    assert before["record-follow_up_date"] == (today() + timedelta(days=1)).isoformat()
    page.get_by_test_id("sample-correct-button").click()
    expect(page.get_by_test_id("record-follow_up_date")).to_have_attribute(
        "data-value", (today() + timedelta(days=2)).isoformat(), timeout=30_000
    )
    after = snapshot(page)
    assert {k for k in after if after[k] != before.get(k)} == {"record-follow_up_date"}


def test_negated_fever_gives_no_banner(open_app):
    page, external = open_app("no_fever.wav")
    page.get_by_test_id("mic-button").click()
    state(page, "awaiting-confirm")
    expect(page.get_by_test_id("record-bp")).to_have_attribute("data-value", "120/80")
    expect(page.get_by_test_id("danger-banner")).not_to_be_visible()
    assert external == []


def test_sample_visit_works_without_a_microphone(open_app):
    page, external = open_app(path=SAMPLE, init=NO_MEDIA)
    expect(page.get_by_test_id("mic-button")).to_be_disabled()
    page.get_by_test_id("sample-button").click()
    state(page, "awaiting-confirm")
    expect(page.get_by_test_id("record-bp")).not_to_have_attribute("data-value", "")
    assert external == []
