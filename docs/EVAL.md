# BolDiary evaluation

Snapshot label: `2026-11-29`. Commits of the results: baseline `163b74cf`, external `7ec284fb`, offline `7ec284fb`, sealed `6651def5`, validation `7ec284fb`.

## What BolDiary is, and what it is not

BolDiary turns an ASHA's spoken Hindi visit note into a draft record that she reviews and corrects.
It is a hackathon prototype, not clinically validated, for demonstration, not for patient care.
All patient and visit data in it is fictional.

It highlights words she said that match a keyword list the builder wrote and shows them in a
banner for her to review. The builder wrote the list; its file names NHM and WHO documents as
sources, but it has not been checked against them line by line, and no clinician has checked it.
The list is marked as needing clinician review. The app does
not assess the patient and never diagnoses. No banner is not proof of safety: a sign she did not
mention, or one the speech engine did not catch in any of its hearings, may give no banner. A sign
found only in one of the engine's other hearings gives a yellow check, not a red banner, and that
check can be for a sign she did not say.

## How it is measured

Each test set has one role, and the role decides what its numbers can mean.

- DEV set: written for tuning, and filtered like the held-out set below (only sentences the
  labellers agreed on were kept). The rules were adjusted against it, so its numbers show the
  effect of tuning and say little about text the app has not seen.
- Held-out set: Hindi test sentences written by AI agents that were told the sign names and
  meanings from the public NHM and WHO lists but never saw the app, its trigger words or its
  rules. The labels are the author's. Two other agents each saw only the text and labelled it
  blind, and a sentence was kept only where the author's labels and both labellers' labels agreed
  on the signs that were present, past or hypothetical (an extra sign said to be absent did not
  count against it). Sentences where they disagreed were dropped, and the number dropped is not
  recorded in the set's file. Keeping only agreed sentences probably favours clear-cut wording; by
  how much was not measured. The set was first scored at the baseline, before the fixes that its
  failures then guided (the baseline commit is named at the top of this page), and is burned: a
  later score on it is not unseen text.
- Validation set: meant to decide which changes are merged. A set that is scored again and again
  to accept or reject changes is selected on, so its score is not a figure for unseen text.
- Sealed set: kept outside the repository. It is meant to be scored once, at the end, by the
  orchestrating agent and never read by an agent that made fixes; the repository holds only its
  pin (a hash and a case count), so how many times it was run cannot be checked here. Only its
  aggregate counts appear on this page. It was scored at commit `6651def5`. That is not the commit of the offline results (`7ec284fb`): the later commits changed only the speech path (`app/voice/stt.py` and its tests), not the text-only extraction this set measures.
- Golden cases: conformance tests written together with the rules. They carry no evidence about
  unseen speech.
- Number and date grid: generated from an independent Hindi number-word table and phrasing frames
  copied from golden cases, with each expected value known by construction. It checks composition
  and the pair and unit logic, not spellings a real recogniser produces, so it is a composition
  check only.
- Speech: the app's own synthetic voice (Piper) reads a script and the real speech path (Vosk, then
  the extractor) hears it. The voice is not a real speaker. Most of the script is golden cases, the
  extractor's own conformance tests, and every utterance behind the red recall column is one of
  them; the rest are authored blood-pressure and weight sentences with no red sign. The text-only
  row is the same script with no audio, so the gap in each audio row is speech loss on text the
  rules were written around, not evidence about unseen wording. Each speech cell is one run.
- FLEURS Hindi: read speech by native speakers of sentences from the FLoRes translation
  benchmark, which are taken from Wikipedia. These are real human recordings, made in quiet or
  noisy surroundings that the dataset keeps as they are. It is not ASHA speech.
- Private blood-pressure holdout: meant to be sentences drawn from the number grid with a seed
  kept from the people who change the rules, spoken by the same synthetic voice through the real
  speech path. Only two hand-entered aggregate counts exist, and the run is not reproducible from
  this repository.
- The recogniser's other guesses: two pairs of hand-entered counts from a speech run outside this
  repository, with no commit, script or result file recorded here.

Every rate is K of N with its 95% Wilson interval, never a bare percentage. A word or character
error rate is errors per reference unit over the whole corpus, with a seeded bootstrap interval
over utterances. Rows labelled red sign or check-level sign count only signs of that level, so red
and check results get separate rows. The family rows, the past, hypothetical and absent rows, and
the rows that say raised at any level combine red-level and check-level signs or outcomes. In the
held-out and DEV sets, which are in the repository, every check-level sign said is the single sign
NB_PUSTULES (skin pustules, count unknown), so the check-level rows are evidence about that one
sign.

## Results

Each cell is K of N with its 95% Wilson interval, or a measure with its interval. `pending` means
the figure is not in the snapshot yet. A higher number is better unless the row or the table's note
says otherwise.

In the danger-sign tables N counts sign mentions, and one sentence can hold more than one. The rows
"a sign raised that the case does not list" and "routine sentence: a flag raised" count cases
instead: each case is one sentence.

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

### Validation (merge gate) and sealed (final check) sets

Sealed: meant to be unseen at the time of scoring and scored once at the end, so it is meant as the figure for text nobody tuned against; the repository holds only its pin and cannot show that this held (how often it was run and who wrote and labelled it are not recorded), so read this column as the author's report. Validation: its aggregate scores decide which changes are merged, so it is scored again and again and is not a figure for unseen text; read it as a check on tuning. Aggregate counts only: no sentence, no case id and no per-sign row is kept for either.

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

Exact: the grid's sentences read as expected. Control: look-alike sentences that must read as nothing. The grid is built from an independent number-word table and golden-case phrasing frames, not from the app's numeral code, but it holds only the spellings that table lists, so passing says the pieces compose and says nothing about real speech.

| Family | Exact | Control (correctly nothing) |
|---|---|---|
| blood pressure | 39366/39366 (95% CI 100.0-100.0%) | 401/401 (95% CI 99.1-100.0%) |
| weight | 322/322 (95% CI 98.8-100.0%) | 140/140 (95% CI 97.3-100.0%) |
| haemoglobin | 50/50 (95% CI 92.9-100.0%) | 190/190 (95% CI 98.0-100.0%) |
| temperature | 50/50 (95% CI 92.9-100.0%) | 140/140 (95% CI 97.3-100.0%) |
| dates | 104/104 (95% CI 96.4-100.0%) | 168/168 (95% CI 97.8-100.0%) |
| age | 84/84 (95% CI 95.6-100.0%) | 170/170 (95% CI 97.8-100.0%) |

### Speech through the real path

The synthetic voice through the real speech path. The silence row is the floor (a harness that cannot fail is worthless); the text-only row is the ceiling (no audio). Most of the script is golden cases, the extractor's own conformance tests, and every utterance behind the red-sign column is one of them, so the gap between an audio row and the text-only row is speech loss on text the rules were written around, not evidence about unseen wording. Every column except WER counts utterances; WER counts reference words, with its interval bootstrapped over utterances. Number words kept counts utterances in which every number word was kept in order, and the red-sign column counts utterances in which every expected red-level sign was raised as red. Each cell is one run; the intervals count the utterances only, not run-to-run variation. Conditions: `noiseN` is computer-made white noise N dB below the speech level. `babbleN` is the same synthetic voice saying a different test sentence, N dB below: one voice over itself, not several people talking. Phone line is a band limit like a telephone's (low and high pitches cut, then sampled at a lower rate and brought back), with no phone codec, packet loss or line noise. The noise and babble rows are for comparison with each other and show losses; the phone-line row is not distinguishable from clean in this run (the intervals overlap in every column). The recorded-clips row is for real recordings of the builder's own voice (`scripts/record_fixture.sh`); they are kept out of git on purpose and none is in the repository, so that row stays pending.

| Condition | WER (lower is better) | utterances with every number word kept | BP exact | utterances with every expected red sign raised as red | red raised, no red sign (lower is better) |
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

Hand-entered counts from a private blood-pressure speech check run outside this repository. No commit, script, seed or result file is recorded here, so the two cells cannot be reproduced or checked from the repository: read them as the author's report, not as a measurement the repository backs. Which two builds Before and After are, and the voice and noise used, are not recorded here.

| Measure | Before | After |
|---|---|---|
| blood pressure read exactly | 39/60 (95% CI 52.4-75.8%) | 54/60 (95% CI 79.9-95.3%) |

### The recogniser's other guesses (hand-entered counts)

Hand-entered counts, like the table above: no commit, script or result file for them is recorded in this repository, so they cannot be reproduced from it. The same synthetic test sentences were spoken in seven conditions (clean, phone line, three noise levels, two babble levels; the speech table's note says what each is, and how this run made them is not recorded) and every rendering is counted, so N counts renderings, not independent utterances, and the intervals are too narrow. The same renderings are in both columns, so the columns are paired; no paired test was run, so read the difference as indicative only. A sign that only a lower-ranked guess contains is shown as a yellow check, never as red, so the rows count a flag of any level. The rows with no red-level sign are not all routine: some of those sentences, such as high blood pressure readings, are meant to raise a yellow check, so they are not a false-alarm rate. The pooled figures mix clean speech with heavily degraded audio, and this page makes no claim about noise.

| Measure | Without the other guesses | With the other guesses |
|---|---|---|
| red-level sign said: flagged at any level | 116/252 (95% CI 40.0-52.2%) | 151/252 (95% CI 53.8-65.8%) |
| no red-level sign said: any flag raised (neither higher nor lower is better: it mixes meant yellow checks with flags for signs not said) | 105/448 (95% CI 19.8-27.6%) | 114/448 (95% CI 21.6-29.7%) |

### FLEURS Hindi, read speech

Read speech by native speakers of sentences from the FLoRes translation benchmark (taken from Wikipedia), recorded in quiet or noisy surroundings that the dataset keeps as they are: real human voices, not ASHA speech and not field audio. `wer` and `cer` are word and character error rates over all scored clips. Digits in the reference count as written, so they can never match spoken number words and inflate those rates; `wer_no_digit` and `cer_no_digit` use only the scored clips whose reference has no digit, and are the cleaner figures. `clips_cut` counts clips the server stopped at its turn limit (they are left out of the main rates), `clips_failed` counts clips it refused or whose stream broke, and `clips_empty` counts scored clips with an empty hypothesis, which misses every reference word. For these three and for the error rates, lower is better. `clips_scored` is the share of the selected clips that were scored, and higher is better. The Vosk authors' published figures are for other test sets and are not comparable.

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
- No real ASHA speech and no field noise: the speech table uses one synthetic voice (Piper
  hi_IN-priyamvada-medium), and the noise in its noise rows is added by a program. The voice and
  the noise condition of the private blood-pressure holdout are not recorded in this repository, so
  nothing here says whether that audio was clean or noisy. The FLEURS Hindi rows are real
  recordings of native speakers reading sentences aloud, made in quiet or noisy surroundings the
  dataset does not control. They are not ASHA speech and not field audio.
- The development and held-out test text is AI-authored and AI-labelled (the provenance block of
  each file says so), and only sentences the labellers agreed on were kept, which probably favours
  clear-cut wording. Who wrote and labelled the validation and sealed sets is not recorded in the
  repository. No set has had native-speaker or clinician review yet. Authors and labellers of the
  development and held-out sets are the same model family, so shared blind spots are possible and
  agreement is not proof.
- Each speech cell is one run. On one test clip (followup_corrected) the recogniser gave different
  partial and final text on two identical runs, and the synthetic voice adds random noise to every
  take, so a figure can move between runs. The intervals count the utterances only and do not
  include that, and no repeat run of the speech suite on one build is recorded, so how far a
  figure moves is not measured.
- The validation set decided which changes were merged, so its score is not unseen. Only the
  sealed set is meant as a figure for text nobody tuned against, and its commit is given under
  How it is measured.
- The private blood-pressure holdout and the counts for the recogniser's other guesses are
  hand-entered: no commit, script or result file for them is in this repository.
- An alternative hearing can add a yellow check for a sign she did not say: the other hearings
  are guesses of the speech engine, and the extractor reads them like the best one.
- The counts are small and the intervals wide: read the interval, not the point. Each interval
  treats the counted items as independent: sign mentions or cases in the danger-sign tables (a
  sentence can hold more than one mention), renderings in the recogniser's-guesses table, and
  utterances in the speech counts. It does not include run-to-run variation.
- The danger-sign sets are typed text, not speech; the speech rows other than FLEURS use one
  synthetic voice; the result files do not record which machine or operating system produced
  them.

## How to reproduce

```sh
make eval                 # the nlu and numbers suites -> eval/results/latest.json
make eval-gate            # compare with eval/baseline.json
make stack-up             # the live stack, then:
make eval-full            # adds the speech suite
make eval-external-fetch  # FLEURS Hindi, once
make eval-external ARGS="--json eval/results/external.json"
sh scripts/py python scripts/eval_docs.py snapshot --offline eval/results/latest.json \
  --baseline eval/baseline.json --external eval/results/external.json \
  [--validation FILE] [--sealed FILE] [--note KEY=K/N ...] --created LABEL --status final
make eval-docs            # render this page, refresh the marked numbers in README.md and the deck
sh scripts/build_deck.sh  # rebuild the deck PDF
```

A validation or sealed set is scored with `scripts/eval.py --suites nlu --nlu-set PATH --out FILE`
and passed to the snapshot as `--validation FILE` or `--sealed FILE`. Only its aggregate metrics are
kept: no sentence, no case id and no per-sign row.

These steps rebuild the DEV, held-out, number-grid, speech and FLEURS rows. They cannot rebuild the
validation and sealed columns, the private blood-pressure holdout, the counts for the recogniser's
other guesses or the recorded-clips row from the repository alone. The validation file and the
sealed set are not in it (only the sealed set's pin is), the two hand-entered tables are typed in
with `--note KEY=K/N`, and the recorded clips are kept out of git, so that row stays pending.

## The claims policy

This page, the README and the deck follow one policy. `tests/unit/test_claims_policy.py` fails on a
forbidden phrase in any of them, and `tests/unit/test_eval_docs.py` fails when this page differs
from what the snapshot renders.

BolDiary says: it turns an ASHA's spoken visit note into a draft record she reviews and corrects;
it is a hackathon prototype, not clinically validated, for demonstration, not for patient care; it
highlights words she said that match a keyword list the builder wrote, for her to review; measured
facts, each as K of N with its interval, with the test conditions and the limits; design facts
(offline, no keys, read-back and confirm, frozen test sets, a statistical gate).

BolDiary does not say, anywhere: that it is accurate, sensitive, safe or validated for clinical use;
any figure for hours or minutes gained or for productivity; that people succeeded with no one to
help them or that low literacy is no barrier; that it copes with background noise (the noise rows
are for comparison and show losses); that it names, rates or acts on a medical condition (it
highlights words and the worker decides); any conclusion about its regulatory status; that it meets
a data-protection, ICMR or WHO requirement; that it is the first of its kind (ASHABot, CHI 2025, a
WhatsApp question-answering bot with Hindi text and speech used with ASHAs in Rajasthan, and
FormBharo, arXiv, August 2026, a Hindi voice agent that fills a structured form over a phone call,
piloted with ARMMAN, exist); or any percentage without its K of N and its set.

