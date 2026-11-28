# BolDiary evaluation

**DRAFT: final numbers pending.**

Snapshot label: `2026-11-28`. Commits of the results: baseline `163b74cf`, offline `491adb27`.

## What BolDiary is, and what it is not

BolDiary turns an ASHA's spoken Hindi visit note into a draft record that she reviews and corrects.
It is a hackathon prototype, not clinically validated, for demonstration, not for patient care.
All data in it is fictional.

It highlights words she said that match a reference list of NHM and WHO danger signs and shows
them in a banner for her to review. The list is marked as needing clinician review. The app does
not assess the patient and never diagnoses. No banner is not proof of safety: a word she did not
say, or a word the speech engine misheard, gives no banner.

## How it is measured

Each test set has one role, and the role decides what its numbers can mean.

- DEV set: written for tuning. The rules were adjusted against it, so its numbers show the effect
  of tuning and say little about text the app has not seen.
- Held-out set: Hindi test sentences written by AI agents that were told the sign names and
  meanings from the public NHM and WHO lists but never saw the app, its trigger words or its
  rules, and labelled blind by other agents. It was scored once before any fix and is burned: its
  failures guided later work, so a later score on it is not unseen text.
- Validation set: meant to decide which changes are merged.
- Sealed set: kept outside the repository, meant to be scored once at the end by people who have
  not read it. Only its aggregate counts appear on this page.
- Golden cases: conformance tests written together with the rules. They carry no evidence about
  unseen speech.
- Number and date grid: generated from the same rules it checks, so it is a composition check only.
- Speech: the app's own synthetic voice (Piper) reads a script and the real speech path (Vosk, then
  the extractor) hears it. The voice is not a real speaker.
- FLEURS Hindi: read news-style speech by volunteers. It is not ASHA speech.
- Private blood-pressure holdout: sentences drawn from the number grid with a seed meant to be
  kept from the people who change the rules, spoken by the same synthetic voice through the real
  speech path. Only aggregate counts are kept.

Every rate is K of N with its 95% Wilson interval, never a bare percentage. A word or character
error rate is errors per reference unit over the whole corpus, with a seeded bootstrap interval
over utterances. Red and check levels are never pooled.

## Results

Each cell is K of N with its 95% Wilson interval, or a measure with its interval. `pending` means
the figure is not in the snapshot yet. A higher number is better unless the row says otherwise.

### Held-out set (burned by its first use)

Scored before the fixes (the baseline) and again now. Its first use burned the set, so Now is not a measurement on unseen text: it shows what the same sentences give after the fixes.

| Measure | Before | Now |
|---|---|---|
| red sign said: raised as red | 69/112 (95% CI 52.4-70.1%) | 88/112 (95% CI 70.1-85.2%) |
| red sign said: raised at any level | 72/112 (95% CI 55.1-72.6%) | 92/112 (95% CI 74.0-88.1%) |
| red sign said: raised only as check (lower is better) | 3/112 (95% CI 0.9-7.6%) | 4/112 (95% CI 1.4-8.8%) |
| maternal signs said: raised at their level | 41/56 (95% CI 60.4-83.0%) | 52/56 (95% CI 83.0-97.2%) |
| newborn signs said: raised at their level | 19/42 (95% CI 31.2-60.1%) | 19/42 (95% CI 31.2-60.1%) |
| child signs said: raised at their level | 10/19 (95% CI 31.7-72.7%) | 18/19 (95% CI 75.4-99.1%) |
| maternal signs said: raised at any level | 41/56 (95% CI 60.4-83.0%) | 54/56 (95% CI 87.9-99.0%) |
| newborn signs said: raised at any level | 21/42 (95% CI 35.5-64.5%) | 21/42 (95% CI 35.5-64.5%) |
| child signs said: raised at any level | 11/19 (95% CI 36.3-76.9%) | 18/19 (95% CI 75.4-99.1%) |
| check-level sign said: raised as check | 1/5 (95% CI 3.6-62.4%) | 1/5 (95% CI 3.6-62.4%) |
| check-level sign said: raised at any level | 1/5 (95% CI 3.6-62.4%) | 1/5 (95% CI 3.6-62.4%) |
| check-level sign said: raised only as red (lower is better) | 0/5 (95% CI 0.0-43.4%) | 0/5 (95% CI 0.0-43.4%) |
| sign said to be absent: raised anyway (lower is better) | 14/81 (95% CI 10.6-26.9%) | 14/81 (95% CI 10.6-26.9%) |
| routine sentence: a flag raised (lower is better) | 3/40 (95% CI 2.6-19.9%) | 2/40 (95% CI 1.4-16.5%) |
| a sign raised that the case does not list (lower is better) | 3/240 (95% CI 0.4-3.6%) | 3/240 (95% CI 0.4-3.6%) |
| past mention: raised as check, the designed outcome | 35/49 (95% CI 57.6-82.2%) | 40/49 (95% CI 68.6-90.0%) |
| hypothetical mention: raised as check, the designed outcome | 19/25 (95% CI 56.6-88.5%) | 21/25 (95% CI 65.3-93.6%) |
| past mention: raised as red, an over-alarm (lower is better) | 1/49 (95% CI 0.4-10.7%) | 1/49 (95% CI 0.4-10.7%) |
| hypothetical mention: raised as red, an over-alarm (lower is better) | 1/25 (95% CI 0.7-19.5%) | 1/25 (95% CI 0.7-19.5%) |
| past mention: nothing raised (lower is better) | 13/49 (95% CI 16.2-40.3%) | 8/49 (95% CI 8.5-29.0%) |
| hypothetical mention: nothing raised (lower is better) | 5/25 (95% CI 8.9-39.1%) | 3/25 (95% CI 4.2-30.0%) |

### DEV set (tuned on)

The rules were tuned against this set: read it as the effect of tuning, not as evidence about unseen text.

| Measure | Before | Now |
|---|---|---|
| red sign said: raised as red | 98/203 (95% CI 41.5-55.1%) | 150/203 (95% CI 67.4-79.5%) |
| red sign said: raised at any level | 103/203 (95% CI 43.9-57.5%) | 155/203 (95% CI 70.1-81.7%) |
| red sign said: raised only as check (lower is better) | 5/203 (95% CI 1.1-5.6%) | 5/203 (95% CI 1.1-5.6%) |
| maternal signs said: raised at their level | 49/100 (95% CI 39.4-58.7%) | 82/100 (95% CI 73.3-88.3%) |
| newborn signs said: raised at their level | 40/79 (95% CI 39.8-61.4%) | 40/79 (95% CI 39.8-61.4%) |
| child signs said: raised at their level | 14/33 (95% CI 27.2-59.2%) | 33/33 (95% CI 89.6-100.0%) |
| maternal signs said: raised at any level | 52/100 (95% CI 42.3-61.5%) | 85/100 (95% CI 76.7-90.7%) |
| newborn signs said: raised at any level | 42/79 (95% CI 42.3-63.8%) | 42/79 (95% CI 42.3-63.8%) |
| child signs said: raised at any level | 14/33 (95% CI 27.2-59.2%) | 33/33 (95% CI 89.6-100.0%) |
| check-level sign said: raised as check | 5/9 (95% CI 26.7-81.1%) | 5/9 (95% CI 26.7-81.1%) |
| check-level sign said: raised at any level | 5/9 (95% CI 26.7-81.1%) | 5/9 (95% CI 26.7-81.1%) |
| check-level sign said: raised only as red (lower is better) | 0/9 (95% CI 0.0-29.9%) | 0/9 (95% CI 0.0-29.9%) |
| sign said to be absent: raised anyway (lower is better) | 23/141 (95% CI 11.1-23.3%) | 23/141 (95% CI 11.1-23.3%) |
| routine sentence: a flag raised (lower is better) | 13/60 (95% CI 13.1-33.6%) | 7/60 (95% CI 5.8-22.2%) |
| a sign raised that the case does not list (lower is better) | 6/426 (95% CI 0.6-3.0%) | 6/426 (95% CI 0.6-3.0%) |
| past mention: raised as check, the designed outcome | 51/84 (95% CI 50.0-70.5%) | 65/84 (95% CI 67.4-85.0%) |
| hypothetical mention: raised as check, the designed outcome | 23/48 (95% CI 34.5-61.7%) | 29/48 (95% CI 46.3-73.0%) |
| past mention: raised as red, an over-alarm (lower is better) | 2/84 (95% CI 0.7-8.3%) | 2/84 (95% CI 0.7-8.3%) |
| hypothetical mention: raised as red, an over-alarm (lower is better) | 7/48 (95% CI 7.2-27.2%) | 14/48 (95% CI 18.2-43.2%) |
| past mention: nothing raised (lower is better) | 31/84 (95% CI 27.4-47.6%) | 17/84 (95% CI 13.0-30.0%) |
| hypothetical mention: nothing raised (lower is better) | 18/48 (95% CI 25.2-51.6%) | 5/48 (95% CI 4.5-22.2%) |

### Validation and sealed sets

Meant to be unseen at the time of scoring. Aggregate counts only: no sentence, no case id and no per-sign row is kept.

| Measure | Validation | Sealed |
|---|---|---|
| red sign said: raised as red | pending | pending |
| red sign said: raised at any level | pending | pending |
| red sign said: raised only as check (lower is better) | pending | pending |
| maternal signs said: raised at their level | pending | pending |
| newborn signs said: raised at their level | pending | pending |
| child signs said: raised at their level | pending | pending |
| maternal signs said: raised at any level | pending | pending |
| newborn signs said: raised at any level | pending | pending |
| child signs said: raised at any level | pending | pending |
| check-level sign said: raised as check | pending | pending |
| check-level sign said: raised at any level | pending | pending |
| check-level sign said: raised only as red (lower is better) | pending | pending |
| sign said to be absent: raised anyway (lower is better) | pending | pending |
| routine sentence: a flag raised (lower is better) | pending | pending |
| a sign raised that the case does not list (lower is better) | pending | pending |
| past mention: raised as check, the designed outcome | pending | pending |
| hypothetical mention: raised as check, the designed outcome | pending | pending |
| past mention: raised as red, an over-alarm (lower is better) | pending | pending |
| hypothetical mention: raised as red, an over-alarm (lower is better) | pending | pending |
| past mention: nothing raised (lower is better) | pending | pending |
| hypothetical mention: nothing raised (lower is better) | pending | pending |

### Numbers and dates, the grid

Exact: the grid's sentences read as expected. Control: look-alike sentences that must read as nothing. The grid is generated from the rules it checks, so passing says the pieces compose and says nothing about real speech.

| Family | Exact | Control (correctly nothing) |
|---|---|---|
| blood pressure | 39366/39366 (95% CI 100.0-100.0%) | 401/401 (95% CI 99.1-100.0%) |
| weight | 322/322 (95% CI 98.8-100.0%) | 140/140 (95% CI 97.3-100.0%) |
| haemoglobin | 50/50 (95% CI 92.9-100.0%) | 190/190 (95% CI 98.0-100.0%) |
| temperature | 50/50 (95% CI 92.9-100.0%) | 140/140 (95% CI 97.3-100.0%) |
| dates | 104/104 (95% CI 96.4-100.0%) | 168/168 (95% CI 97.8-100.0%) |
| age | 84/84 (95% CI 95.6-100.0%) | 170/170 (95% CI 97.8-100.0%) |

### Speech through the real path

The synthetic voice through the real speech path. The silence row is the floor (a harness that cannot fail is worthless); the text-only row is the ceiling (no audio). The noise, phone and babble rows are for comparison with each other and show losses.

| Condition | WER (lower is better) | number words kept | BP exact | red recall | red raised, no red sign (lower is better) |
|---|---|---|---|---|---|
| clean | pending | pending | pending | pending | pending |
| `noise20` | pending | pending | pending | pending | pending |
| `noise10` | pending | pending | pending | pending | pending |
| `noise5` | pending | pending | pending | pending | pending |
| phone line | pending | pending | pending | pending | pending |
| `babble10` | pending | pending | pending | pending | pending |
| `babble5` | pending | pending | pending | pending | pending |
| text only (ceiling) | pending | pending | pending | pending | pending |
| silence (floor, must fail) | pending | pending | pending | pending | pending |
| recorded clips | pending | pending | pending | pending | pending |

### Private blood-pressure speech holdout

Scored before and after the changes to blood-pressure and number-word reading.

| Measure | Before | After |
|---|---|---|
| blood pressure read exactly | pending | pending |

### FLEURS Hindi, read news-style speech

Read news-style speech, not ASHA speech and not field audio. Error rates, lower is better. The Vosk authors' published figures are for other test sets and are not comparable.

- pending

## What these numbers do not show

- No clinical validity: the danger-sign list and the test labels have had no clinician review.
- No field accuracy: nothing here says how the app does with a real ASHA in a real home.
- No real ASHA speech and no real noise: every audio row is one synthetic voice, and the noise is
  added by a program.
- The test text is AI-authored and AI-labelled, with no native-speaker or clinician review yet.
  Authors and labellers are the same model family, so shared blind spots are possible and
  agreement is not proof.
- The counts are small and the intervals wide: read the interval, not the point.
- The danger-sign sets are typed text, not speech; the speech rows use one synthetic voice; every
  number comes from one machine.

## How to reproduce

```sh
make eval                 # the nlu and numbers suites -> eval/results/latest.json
make eval-gate            # compare with eval/baseline.json
make stack-up             # the live stack, then:
make eval-full            # adds the speech suite
make eval-external-fetch  # FLEURS Hindi, once; then: make eval-external
sh scripts/py python scripts/eval_docs.py snapshot --offline eval/results/latest.json \
  --baseline eval/baseline.json --created LABEL --status final
make eval-docs            # render this page, refresh the marked numbers in README.md and the deck
sh scripts/build_deck.sh  # rebuild the deck PDF
```

A validation or sealed set is scored with `scripts/eval.py --suites nlu --nlu-set PATH --out FILE`
and passed to the snapshot as `--validation FILE` or `--sealed FILE`. Only its aggregate metrics are
kept: no sentence, no case id and no per-sign row.

## The claims policy

This page, the README and the deck follow one policy. `tests/unit/test_claims_policy.py` fails on a
forbidden phrase in any of them, and `tests/unit/test_eval_docs.py` fails when this page differs
from what the snapshot renders.

BolDiary says: it turns an ASHA's spoken visit note into a draft record she reviews and corrects;
it is a hackathon prototype, not clinically validated, for demonstration, not for patient care; it
highlights words she said that match a reference list of danger signs, for her to review; measured
facts, each as K of N with its interval, with the test conditions and the limits; design facts
(offline, no keys, read-back and confirm, frozen test sets, a statistical gate).

BolDiary does not say, anywhere: that it is accurate, sensitive, safe or validated for clinical use;
any figure for hours or minutes gained or for productivity; that people succeeded with no one to
help them or that low literacy is no barrier; that it copes with background noise (the noise rows
are for comparison and show losses); that it names, rates or acts on a medical condition (it
highlights words and the worker decides); any conclusion about its regulatory status; that it meets
a data-protection, ICMR or WHO requirement; that it is the first of its kind (ASHABot, CHI 2025, a
WhatsApp question-answering bot used with ASHAs in Rajasthan, and FormBharo, arXiv, August 2026, LLM
form filling with ARMMAN, exist); or any percentage without its K of N and its set.

