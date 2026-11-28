import json
import subprocess
import time
import urllib.error
import urllib.request

import pytest
from playwright.sync_api import expect

TEXT = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)


def test_model_missing_container_stays_healthy_and_serves_the_main_screen(degraded_stack, open_app):
    url, name = degraded_stack
    healthy = False
    for _ in range(45):  # up to 90 s
        healthy = (
            subprocess.run(
                ["docker", "exec", name, "python", "-m", "app.healthcheck"], capture_output=True
            ).returncode
            == 0
        )
        if healthy:
            break
        time.sleep(2)
    assert healthy, "C8: an unavailable model must still count as healthy"
    with urllib.request.urlopen(url + "/") as r:
        assert r.status == 200 and 'data-boldiary="main"' in r.read().decode()
    with urllib.request.urlopen(url + "/healthz") as r:
        assert json.load(r)["stt"] == "unavailable"
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(url + "/readyz")
    assert e.value.code == 503
    req = urllib.request.Request(
        url + "/api/extract",
        json.dumps({"text": TEXT}).encode(),
        {"content-type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    assert data["red"] and data["readback_hi"]  # typed path works with no speech model
    page, _ = open_app(url=url)
    expect(page.locator("[data-boldiary='main']")).to_be_visible()
    expect(page.get_by_test_id("engine-status")).to_have_attribute(
        "data-ready", "false", timeout=30_000
    )
