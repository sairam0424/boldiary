from playwright.sync_api import expect

FIRST_PAINT = [
    "mic-button",
    "transcript",
    "status",
    "engine-status",
    "sample-button",
    "typed-input",
    "typed-submit",
    "saved-list",
]
STATES = (
    "booting",
    "idle",
    "listening",
    "thinking",
    "review",
    "readback",
    "awaiting-confirm",
    "correcting",
    "reconnecting",
    "saved",
    "error",
    "mic-blocked",
    "no-speech",
)


def test_first_paint_exposes_contract(open_app):
    page, _ = open_app()
    missing = [t for t in FIRST_PAINT if page.get_by_test_id(t).count() == 0]
    assert missing == [], f"UI contract missing data-testid: {missing}"
    mismatched = [
        t for t in FIRST_PAINT if page.locator(f"[data-testid='{t}']:not([id='{t}'])").count()
    ]
    assert mismatched == [], f"id differs from data-testid (C2): {mismatched}"
    expect(page.get_by_test_id("engine-status")).to_have_attribute(
        "data-ready", "true", timeout=30_000
    )
    assert page.get_by_test_id("status").get_attribute("data-state") in STATES
