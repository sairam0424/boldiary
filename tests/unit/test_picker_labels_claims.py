"""The claims policy for the picker labels: the first place where manifest free text reaches the screen.

The About sheet's sample picker shows `label_hi` and `label_en` of the three story clips of
`fixtures/audio/manifest.json`, exactly as the manifest gives them. `test_ui_copy_claims.py` scans the
dictionary and `index.html`, but a label comes from the manifest, so nothing read it. This file reads it with
the SAME scan (`ui_violations` of that module: the shared RULES of `test_claims_policy.py` plus the English
"warning" rule) for every clip that `STORY_IDS` of `app/static/modules/sample-picker.js` names. The ids are
parsed from the source text, so a clip that the muted batch swaps into the constant is scanned at once.

The scan can fail: the same function runs over a synthetic manifest with deliberately bad labels and must flag
them, and over one whose story clip is missing, of another mode or without a label.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_ui_copy_claims import ui_violations

REPO = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((REPO / "fixtures/audio/manifest.json").read_text(encoding="utf-8"))
PICKER_SOURCE = (REPO / "app/static/modules/sample-picker.js").read_text(encoding="utf-8")
LABEL_FIELDS = ("label_hi", "label_en")
REPORT_MODE = "report"
MAX_SAMPLES = 3
STORY_CONSTANT = re.compile(r"export const STORY_IDS = Object\.freeze\(\[(.*?)\]\)", re.DOTALL)
LINE_COMMENT = re.compile(r"//[^\n]*")
STRING_LITERAL = re.compile(r'"([^"]+)"')


def story_ids(source: str) -> tuple[str, ...]:
    """The ids of the STORY_IDS constant, read from the source text of the picker module."""
    found = STORY_CONSTANT.search(source)
    assert found is not None, "STORY_IDS is not declared the way the picker declares it"
    return tuple(STRING_LITERAL.findall(LINE_COMMENT.sub("", found.group(1))))


def story_problems(clips: list[dict[str, Any]], ids: tuple[str, ...]) -> list[str]:
    """What keeps a story id from being offered: not listed, not a report clip, or a label missing."""
    by_id = {clip.get("id"): clip for clip in clips}
    problems: list[str] = []
    for story_id in ids:
        clip = by_id.get(story_id)
        if clip is None:
            problems.append(f"{story_id}: not in the manifest")
            continue
        if clip.get("mode") != REPORT_MODE:
            problems.append(f"{story_id}: mode is {clip.get('mode')!r}, not {REPORT_MODE!r}")
        for field in LABEL_FIELDS:
            label = clip.get(field)
            if not isinstance(label, str) or not label.strip():
                problems.append(f"{story_id}: no {field}")
    return problems


def label_violations(clips: list[dict[str, Any]], ids: tuple[str, ...]) -> dict[str, list[str]]:
    """The claims-policy rule names that each shown label of a story clip breaks (empty when clean)."""
    found: dict[str, list[str]] = {}
    for clip in clips:
        if clip.get("id") not in ids:
            continue
        for field in LABEL_FIELDS:
            names = [name for name, _ in ui_violations(str(clip.get(field, "")))]
            if names:
                found[f"{clip['id']}.{field}"] = names
    return found


STORY_IDS = story_ids(PICKER_SOURCE)
CLIPS = MANIFEST["clips"]


def clip(story_id: str, label_hi: str, label_en: str, mode: str = REPORT_MODE) -> dict[str, Any]:
    return {"id": story_id, "mode": mode, "label_hi": label_hi, "label_en": label_en}


# ---- the real picker over the real manifest ----


def test_the_story_ids_are_read_from_the_source_and_are_at_most_three() -> None:
    assert 1 <= len(STORY_IDS) <= MAX_SAMPLES, STORY_IDS
    assert len(set(STORY_IDS)) == len(STORY_IDS), STORY_IDS
    assert all(re.fullmatch(r"[a-z][a-z0-9_]*", story_id) for story_id in STORY_IDS), STORY_IDS


def test_every_story_id_is_a_report_clip_of_the_manifest_with_both_labels() -> None:
    assert story_problems(CLIPS, STORY_IDS) == []


def test_each_manifest_id_is_listed_once_so_the_first_listing_is_the_only_one() -> None:
    counts = Counter(entry["id"] for entry in CLIPS)
    assert {story_id: counts[story_id] for story_id in STORY_IDS} == dict.fromkeys(STORY_IDS, 1)


@pytest.mark.parametrize("story_id", STORY_IDS)
@pytest.mark.parametrize("field", LABEL_FIELDS)
def test_every_picker_label_passes_the_page_claims_scan(story_id: str, field: str) -> None:
    label = next(entry[field] for entry in CLIPS if entry["id"] == story_id)
    assert label.strip(), f"{story_id}.{field} is empty, the scan would pass it"
    assert ui_violations(label) == [], (story_id, field, label)


def test_the_picker_labels_as_a_whole_have_no_violation() -> None:
    assert label_violations(CLIPS, STORY_IDS) == {}


# ---- the scan itself can fail ----


def test_a_story_clip_with_a_claim_in_either_label_is_flagged() -> None:
    bad = [
        clip("screens", "नमूना: सामान्य जाँच", "Sample: helps screen women for anaemia"),
        clip("diagnoses", "नमूना: निदान", "Sample: a visit"),
        clip("warns", "नमूना: चेतावनी", "Sample: a visit"),
        clip("alerts", "नमूना: सामान्य जाँच", "Sample: an alert follows"),
        clip(
            "clean",
            "नमूना: सामान्य बीपी और फॉलो अप",
            "Sample: normal blood pressure with a follow-up",
        ),
    ]
    ids = tuple(entry["id"] for entry in bad)
    found = label_violations(bad, ids)
    assert set(found) == {
        "screens.label_en",
        "diagnoses.label_hi",
        "warns.label_hi",
        "alerts.label_en",
    }
    assert "screen" in found["screens.label_en"]
    assert "warning" in found["warns.label_hi"] or "hindi alert" in found["warns.label_hi"]
    assert "alert" in found["alerts.label_en"]


def test_the_scan_reads_only_the_clips_the_picker_offers() -> None:
    clips = [clip("offered", "नमूना: ठीक", "Sample: fine"), clip("other", "अलर्ट", "An alert")]
    assert label_violations(clips, ("offered",)) == {}
    assert set(label_violations(clips, ("offered", "other"))) == {
        "other.label_hi",
        "other.label_en",
    }


def test_a_missing_clip_a_wrong_mode_or_an_empty_label_is_a_problem() -> None:
    clips = [
        clip("a", "नमूना: क", "Sample: a"),
        clip("b", "नमूना: ख", "Sample: b", mode="chat"),
        clip("c", "नमूना: ग", "   "),
        {"id": "d", "mode": REPORT_MODE, "label_en": "Sample: d"},
    ]
    problems = story_problems(clips, ("a", "b", "c", "d", "e"))
    assert problems == [
        "b: mode is 'chat', not 'report'",
        "c: no label_en",
        "d: no label_hi",
        "e: not in the manifest",
    ]


def test_the_ids_are_read_from_the_constant_and_comments_inside_it_are_ignored() -> None:
    source = 'x();\nexport const STORY_IDS = Object.freeze([\n  "one", // "not_me"\n  "two",\n]);\n'
    assert story_ids(source) == ("one", "two")
    with pytest.raises(AssertionError):
        story_ids("export const OTHER = [];")
