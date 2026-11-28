"""The FLEURS external run's machine-readable export: one document, counts and rates only.

Suite `external`, set `fleurs-<config>-<split>` (for example `fleurs-hi_in-test`). Ids are
`external.<name>`:

- `wer`, `cer`: corpus word and character error rates over all scored clips, and `wer_no_digit`,
  `cer_no_digit`: the same over the scored clips whose reference holds no digit. They are value
  metrics (all edits over all reference units, the seeded bootstrap interval the run printed,
  reference words or characters as n, lower is better). A rate over no reference unit is left out,
  as the printout says n/a there.
- `clips_scored` (of the clips selected, higher is better), `clips_cut` (cut at the server's turn
  limit), `clips_failed` (refused or failed) and `clips_empty` (an empty hypothesis, of the scored
  clips): K of N rates, lower is better. A count over no clip is left out.

The document holds no transcript, no reference text and no clip id, only counts, the dataset name
and the pinned revision (in `note`). It has no `failures`: a cut or refused clip is counted, and
named only in the printout.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from scripts.evalkit import results, runinfo
from scripts.evalkit.external import Manifest
from scripts.evalkit.external_score import CUT, FAILED, SCORED, ClipRun, Rate, Row

SUITE = "external"
LOWER, HIGHER = "lower", "higher"
ROWS_READ = 2  # the first two rows of ``build_rows``: all scored clips, then the no-digit subset


def _error_metrics(suffix: str, scope: str, row: Row) -> list[dict[str, Any]]:
    pairs: tuple[tuple[str, str, Rate], ...] = (
        ("wer", "word error rate", row.wer),
        ("cer", "character error rate", row.cer),
    )
    return [
        results.value_metric(
            f"{SUITE}.{name}{suffix}",
            f"{label}, {scope}",
            rate.value,
            min(rate.low, rate.value),
            max(rate.high, rate.value),
            rate.units,
            LOWER,
        )
        for name, label, rate in pairs
        if rate.units > 0
    ]


def _count_metrics(runs: Sequence[ClipRun]) -> list[dict[str, Any]]:
    selected = len(runs)
    scored = [run for run in runs if run.status == SCORED]
    empty = sum(not run.heard.strip() for run in scored)
    cut = sum(run.status == CUT for run in runs)
    failed = sum(run.status == FAILED for run in runs)
    counts = (
        ("clips_scored", "clips scored of the clips selected", len(scored), selected, HIGHER),
        ("clips_cut", "clips cut at the turn limit", cut, selected, LOWER),
        ("clips_failed", "clips refused or failed", failed, selected, LOWER),
        ("clips_empty", "scored clips with an empty hypothesis", empty, len(scored), LOWER),
    )
    return [
        results.rate_metric(f"{SUITE}.{name}", label, hits, total, direction)
        for name, label, hits, total, direction in counts
        if total > 0
    ]


def external_document(
    manifest: Manifest,
    runs: Sequence[ClipRun],
    rows: Sequence[Row],
    *,
    seed: int,
    git_sha: str,
    created: str,
) -> dict[str, Any]:
    """The run document of one FLEURS run: its clips (``runs``) and its scored ``rows``.

    ``rows`` is the list ``external_score.build_rows`` returned: the intervals are the ones the
    run already computed, never computed again here.
    """
    if len(rows) < ROWS_READ:
        raise ValueError(f"rows: need the {ROWS_READ} first rows of build_rows, got {len(rows)}")
    everything, no_digit = rows[0], rows[1]
    metrics = [
        *_error_metrics("", "all scored clips", everything),
        *_error_metrics("_no_digit", "clips with no digit in the reference", no_digit),
        *_count_metrics(runs),
    ]
    return results.run_document(
        suite=SUITE,
        set_name=f"fleurs-{manifest.config}-{manifest.split}",
        git_sha=git_sha,
        created=created,
        metrics=metrics,
        failures=[],
        dataset=manifest.dataset,
        seed=seed,
        note=f"pinned revision {manifest.revision}",
    )


def run_document(
    manifest: Manifest,
    runs: Sequence[ClipRun],
    rows: Sequence[Row],
    *,
    seed: int,
    created: str = "",
) -> dict[str, Any]:
    """`external_document` stamped with the commit of this checkout."""
    return external_document(
        manifest, runs, rows, seed=seed, git_sha=runinfo.git_sha(), created=created
    )
