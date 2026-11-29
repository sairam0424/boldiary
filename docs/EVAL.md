# BolDiary evaluation

Snapshot label: `2026-11-29`. Commits of the results: baseline `163b74cf`, external `7ec284fb`, offline `7ec284fb`, sealed `6651def5`, validation `7ec284fb`.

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
| red sign said: raised as red | 69/112 (95% CI 52.4-70.1%) | 103/112 (95% CI 85.4-95.7%) |
| red sign said: raised at any level | 72/112 (95% CI 55.1-72.6%) | 108/112 (95% CI 91.2-98.6%) |
| red sign said: raised only as check (lower is better) | 3/112 (95% CI 0.9-7.6%) | 5/112 (95% CI 1.9-10.0%) |
| maternal signs said: raised at their level | 41/56 (95% CI 60.4-83.0%) | 52/56 (95% CI 83.0-97.2%) |
| newborn signs said: raised at their level | 19/42 (95% CI 31.2-60.1%) | 38/42 (95% CI 77.9-96.2%) |
| child signs said: raised at their level | 10/19 (95% CI 31.7-72.7%) | 18/19 (95% CI 75.4-99.1%) |
| maternal signs said: raised at any level | 41/56 (95% CI 60.4-83.0%) | 55/56 (95% CI 90.6-99.7%) |
| newborn signs said: raised at any level | 21/42 (95% CI 35.5-64.5%) | 40/42 (95% CI 84.2-98.7%) |
| child signs said: raised at any level | 11/19 (95% CI 36.3-76.9%) | 18/19 (95% CI 75.4-99.1%) |
| check-level sign said: raised as check | 1/5 (95% CI 3.6-62.4%) | 5/5 (95% CI 56.6-100.0%) |
| check-level sign said: raised at any level | 1/5 (95% CI 3.6-62.4%) | 5/5 (95% CI 56.6-100.0%) |
| check-level sign said: raised only as red (lower is better) | 0/5 (95% CI 0.0-43.4%) | 0/5 (95% CI 0.0-43.4%) |
| sign said to be absent: raised anyway (lower is better) | 14/81 (95% CI 10.6-26.9%) | 6/81 (95% CI 3.4-15.2%) |
| routine sentence: a flag raised (lower is better) | 3/40 (95% CI 2.6-19.9%) | 0/40 (95% CI 0.0-8.8%) |
| a sign raised that the case does not list (lower is better) | 3/240 (95% CI 0.4-3.6%) | 3/240 (95% CI 0.4-3.6%) |
| past mention: raised as check, the designed outcome | 35/49 (95% CI 57.6-82.2%) | 47/49 (95% CI 86.3-98.9%) |
| hypothetical mention: raised as check, the designed outcome | 19/25 (95% CI 56.6-88.5%) | 25/25 (95% CI 86.7-100.0%) |
| past mention: raised as red, an over-alarm (lower is better) | 1/49 (95% CI 0.4-10.7%) | 1/49 (95% CI 0.4-10.7%) |
| hypothetical mention: raised as red, an over-alarm (lower is better) | 1/25 (95% CI 0.7-19.5%) | 0/25 (95% CI 0.0-13.3%) |
| past mention: nothing raised (lower is better) | 13/49 (95% CI 16.2-40.3%) | 1/49 (95% CI 0.4-10.7%) |
| hypothetical mention: nothing raised (lower is better) | 5/25 (95% CI 8.9-39.1%) | 0/25 (95% CI 0.0-13.3%) |

### DEV set (tuned on)

The rules were tuned against this set: read it as the effect of tuning, not as evidence about unseen text.

| Measure | Before | Now |
|---|---|---|
| red sign said: raised as red | 98/203 (95% CI 41.5-55.1%) | 183/203 (95% CI 85.3-93.5%) |
| red sign said: raised at any level | 103/203 (95% CI 43.9-57.5%) | 189/203 (95% CI 88.8-95.8%) |
| red sign said: raised only as check (lower is better) | 5/203 (95% CI 1.1-5.6%) | 6/203 (95% CI 1.4-6.3%) |
| maternal signs said: raised at their level | 49/100 (95% CI 39.4-58.7%) | 82/100 (95% CI 73.3-88.3%) |
| newborn signs said: raised at their level | 40/79 (95% CI 39.8-61.4%) | 77/79 (95% CI 91.2-99.3%) |
| child signs said: raised at their level | 14/33 (95% CI 27.2-59.2%) | 33/33 (95% CI 89.6-100.0%) |
| maternal signs said: raised at any level | 52/100 (95% CI 42.3-61.5%) | 87/100 (95% CI 79.0-92.2%) |
| newborn signs said: raised at any level | 42/79 (95% CI 42.3-63.8%) | 78/79 (95% CI 93.2-99.8%) |
| child signs said: raised at any level | 14/33 (95% CI 27.2-59.2%) | 33/33 (95% CI 89.6-100.0%) |
| check-level sign said: raised as check | 5/9 (95% CI 26.7-81.1%) | 9/9 (95% CI 70.1-100.0%) |
| check-level sign said: raised at any level | 5/9 (95% CI 26.7-81.1%) | 9/9 (95% CI 70.1-100.0%) |
| check-level sign said: raised only as red (lower is better) | 0/9 (95% CI 0.0-29.9%) | 0/9 (95% CI 0.0-29.9%) |
| sign said to be absent: raised anyway (lower is better) | 23/141 (95% CI 11.1-23.3%) | 10/141 (95% CI 3.9-12.6%) |
| routine sentence: a flag raised (lower is better) | 13/60 (95% CI 13.1-33.6%) | 1/60 (95% CI 0.3-8.9%) |
| a sign raised that the case does not list (lower is better) | 6/426 (95% CI 0.6-3.0%) | 5/426 (95% CI 0.5-2.7%) |
| past mention: raised as check, the designed outcome | 51/84 (95% CI 50.0-70.5%) | 75/84 (95% CI 80.9-94.3%) |
| hypothetical mention: raised as check, the designed outcome | 23/48 (95% CI 34.5-61.7%) | 47/48 (95% CI 89.1-99.6%) |
| past mention: raised as red, an over-alarm (lower is better) | 2/84 (95% CI 0.7-8.3%) | 2/84 (95% CI 0.7-8.3%) |
| hypothetical mention: raised as red, an over-alarm (lower is better) | 7/48 (95% CI 7.2-27.2%) | 1/48 (95% CI 0.4-10.9%) |
| past mention: nothing raised (lower is better) | 31/84 (95% CI 27.4-47.6%) | 7/84 (95% CI 4.1-16.2%) |
| hypothetical mention: nothing raised (lower is better) | 18/48 (95% CI 25.2-51.6%) | 0/48 (95% CI 0.0-7.4%) |

### Validation and sealed sets

Meant to be unseen at the time of scoring. Aggregate counts only: no sentence, no case id and no per-sign row is kept.

| Measure | Validation | Sealed |
|---|---|---|
| red sign said: raised as red | 110/154 (95% CI 63.8-78.0%) | 119/151 (95% CI 71.6-84.6%) |
| red sign said: raised at any level | 123/154 (95% CI 72.8-85.4%) | 126/151 (95% CI 76.7-88.5%) |
| red sign said: raised only as check (lower is better) | 13/154 (95% CI 5.0-13.9%) | 7/151 (95% CI 2.3-9.3%) |
| maternal signs said: raised at their level | 51/77 (95% CI 55.1-75.8%) | 58/71 (95% CI 71.2-89.0%) |
| newborn signs said: raised at their level | 46/59 (95% CI 65.9-86.6%) | 53/61 (95% CI 76.2-93.2%) |
| child signs said: raised at their level | 19/24 (95% CI 59.5-90.8%) | 15/26 (95% CI 38.9-74.5%) |
| maternal signs said: raised at any level | 58/77 (95% CI 64.6-83.6%) | 61/71 (95% CI 76.0-92.2%) |
| newborn signs said: raised at any level | 51/59 (95% CI 75.5-93.0%) | 55/61 (95% CI 80.2-95.4%) |
| child signs said: raised at any level | 20/24 (95% CI 64.1-93.3%) | 17/26 (95% CI 46.2-80.6%) |
| check-level sign said: raised as check | 6/6 (95% CI 61.0-100.0%) | 7/7 (95% CI 64.6-100.0%) |
| check-level sign said: raised at any level | 6/6 (95% CI 61.0-100.0%) | 7/7 (95% CI 64.6-100.0%) |
| check-level sign said: raised only as red (lower is better) | 0/6 (95% CI 0.0-39.0%) | 0/7 (95% CI 0.0-35.4%) |
| sign said to be absent: raised anyway (lower is better) | 9/85 (95% CI 5.7-18.9%) | 8/86 (95% CI 4.8-17.3%) |
| routine sentence: a flag raised (lower is better) | 3/40 (95% CI 2.6-19.9%) | 4/40 (95% CI 4.0-23.1%) |
| a sign raised that the case does not list (lower is better) | 9/284 (95% CI 1.7-5.9%) | 10/284 (95% CI 1.9-6.4%) |
| past mention: raised as check, the designed outcome | 42/53 (95% CI 66.5-88.0%) | 42/50 (95% CI 71.5-91.7%) |
| hypothetical mention: raised as check, the designed outcome | 22/25 (95% CI 70.0-95.8%) | 20/24 (95% CI 64.1-93.3%) |
| past mention: raised as red, an over-alarm (lower is better) | 0/53 (95% CI 0.0-6.8%) | 1/50 (95% CI 0.4-10.5%) |
| hypothetical mention: raised as red, an over-alarm (lower is better) | 0/25 (95% CI 0.0-13.3%) | 1/24 (95% CI 0.7-20.2%) |
| past mention: nothing raised (lower is better) | 11/53 (95% CI 12.0-33.5%) | 7/50 (95% CI 7.0-26.2%) |
| hypothetical mention: nothing raised (lower is better) | 3/25 (95% CI 4.2-30.0%) | 3/24 (95% CI 4.3-31.0%) |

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

The synthetic voice through the real speech path. The silence row is the floor (a harness that cannot fail is worthless); the text-only row is the ceiling (no audio). The noise, phone and babble rows are for comparison with each other and show losses. The recorded-clips row is for real recordings of the builder's own voice (`scripts/record_fixture.sh`); they are kept out of git on purpose and none is in the repository, so that row stays pending.

| Condition | WER (lower is better) | number words kept | BP exact | red recall | red raised, no red sign (lower is better) |
|---|---|---|---|---|---|
| clean | 0.151 (95% CI 0.123-0.180, 614 reference units) | 40/50 (95% CI 67.0-88.8%) | 37/39 (95% CI 83.1-98.6%) | 28/36 (95% CI 61.9-88.3%) | 1/64 (95% CI 0.3-8.3%) |
| `noise20` | 0.235 (95% CI 0.198-0.271, 614 reference units) | 38/50 (95% CI 62.6-85.7%) | 20/39 (95% CI 36.2-66.1%) | 24/36 (95% CI 50.3-79.8%) | 3/64 (95% CI 1.6-12.9%) |
| `noise10` | 0.373 (95% CI 0.331-0.414, 614 reference units) | 23/50 (95% CI 33.0-59.6%) | 7/39 (95% CI 9.0-32.7%) | 10/36 (95% CI 15.8-44.0%) | 4/64 (95% CI 2.5-15.0%) |
| `noise5` | 0.539 (95% CI 0.485-0.591, 614 reference units) | 10/50 (95% CI 11.2-33.0%) | 1/39 (95% CI 0.5-13.2%) | 5/36 (95% CI 6.1-28.7%) | 1/64 (95% CI 0.3-8.3%) |
| phone line | 0.156 (95% CI 0.125-0.184, 614 reference units) | 38/50 (95% CI 62.6-85.7%) | 35/39 (95% CI 76.4-95.9%) | 29/36 (95% CI 65.0-90.2%) | 1/64 (95% CI 0.3-8.3%) |
| `babble10` | 0.495 (95% CI 0.443-0.547, 614 reference units) | 15/50 (95% CI 19.1-43.8%) | 2/39 (95% CI 1.4-16.9%) | 10/36 (95% CI 15.8-44.0%) | 2/64 (95% CI 0.9-10.7%) |
| `babble5` | 0.751 (95% CI 0.705-0.796, 614 reference units) | 4/50 (95% CI 3.2-18.8%) | 0/39 (95% CI 0.0-9.0%) | 6/36 (95% CI 7.9-31.9%) | 4/64 (95% CI 2.5-15.0%) |
| text only (ceiling) | 0.000 (95% CI 0.000-0.000, 614 reference units) | 50/50 (95% CI 92.9-100.0%) | 39/39 (95% CI 91.0-100.0%) | 36/36 (95% CI 90.4-100.0%) | 0/64 (95% CI 0.0-5.7%) |
| silence (floor, must fail) | 1.000 (95% CI 1.000-1.000, 614 reference units) | 0/50 (95% CI 0.0-7.1%) | 0/39 (95% CI 0.0-9.0%) | 0/36 (95% CI 0.0-9.6%) | 0/64 (95% CI 0.0-5.7%) |
| recorded clips | pending | pending | pending | pending | pending |

### Private blood-pressure speech holdout

Scored before and after the changes to blood-pressure and number-word reading.

| Measure | Before | After |
|---|---|---|
| blood pressure read exactly | 39/60 (95% CI 52.4-75.8%) | 54/60 (95% CI 79.9-95.3%) |

### FLEURS Hindi, read news-style speech

Read news-style speech, not ASHA speech and not field audio. Error rates, lower is better. The Vosk authors' published figures are for other test sets and are not comparable.

- `external.cer`: 0.094 (95% CI 0.082-0.107, 51395 reference units)
- `external.cer_no_digit`: 0.079 (95% CI 0.068-0.094, 43174 reference units)
- `external.clips_cut`: 0/418 (95% CI 0.0-0.9%)
- `external.clips_empty`: 2/418 (95% CI 0.1-1.7%)
- `external.clips_failed`: 0/418 (95% CI 0.0-0.9%)
- `external.clips_scored`: 418/418 (95% CI 99.1-100.0%)
- `external.wer`: 0.187 (95% CI 0.172-0.203, 10324 reference units)
- `external.wer_no_digit`: 0.168 (95% CI 0.153-0.186, 8616 reference units)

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

