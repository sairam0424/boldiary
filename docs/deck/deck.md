## 1. BolDiary: speak the visit, check the record, save

BolDiary is an offline-first, voice-first web app. An ASHA community health worker in India speaks a home-visit report in Hindi and gets a draft record she reviews and corrects before she saves it. Name: बोल डायरी (Bol Diary, "speak, diary").

Built for the Scaler "India Runs on Voice" hackathon, Round 2, theme Healthcare access. Solo entrant. A hackathon prototype, not clinically validated, for demonstration, not for patient care. All patient names and visit data in the app and the tests are fictional.

Once the image is built it runs with `docker compose up` with no internet and no secret keys. Code: https://github.com/sairam0424/boldiary. This copy of the deck is the one on the branch feat/ux-r3, which has work done after the submission deadline. The repository link above leads to the submitted build, commit 7ac50e5, and some wording differs in this copy. The danger-sign list, the extraction rules and the speech code are the same in both, so the evaluation figures in this deck apply to both. Demo video (3 minutes or less): the YouTube link in the submission form.

Today it runs on a laptop or mini-PC with a browser, for example at a PHC or a supervisor's desk. The microphone needs localhost or HTTPS, so use on a phone needs a server with HTTPS; that is later work, not built and not yet dated.

## 2. Problem: record keeping

- ASHA workers (Accredited Social Health Activists) are women volunteers under India's National Health Mission.
- In Rajasthan, a 2026 study (Health Policy and Planning, doi 10.1093/heapol/czag015) describes visit data recorded first in paper registers and program formats, in parallel with digital systems; we have not checked other states. We do not quote how much of her week that takes, because we have not verified a figure at source.
- The ASHA this build is for speaks Hindi and mixes in English medical words (BP, PHC, ANM).
- Not known: whether a voice tool shortens that work. We will measure it in a pilot; today we claim nothing.

## 3. Solution: speak, see, hear it back, confirm, save

1. She speaks the visit in Hindi with English medical words mixed in.
2. A live transcript appears as she speaks.
3. The app fills a structured visit record (date, beneficiary, vitals such as BP, symptoms, follow-up date; final field list in the repo).
4. A red banner highlights words she said that match a keyword list the builder wrote, for her to review. The list is [assumption: needs clinician review]. The app does not assess the patient and never diagnoses; no banner is not proof of safety. It also reads the recogniser's other guesses: a sign that only a lower-ranked guess contains is shown as a yellow check, never as red, and that check can be for a sign she did not say. The banner also shows a fixed line, "tell the ANM or PHC at once" (for a yellow check, "ask the ANM once"), and a note that it is only a reminder, not a substitute for examination. It is a reminder, not an assessment.
5. The app reads the record back in spoken Hindi.
6. She confirms by voice, हाँ (haan, "yes") or सही है (sahi hai, "it is correct"), or by a button.
7. She corrects ONE field by voice, for example नहीं, follow-up परसों (nahin, follow-up parson, "no, follow-up the day after tomorrow").
8. She saves.

Sample report: बीपी एक सौ चालीस बटा नब्बे है (BP ek sau chalis bata nabbe hai, "BP is 140 over 90").

Sample sentence with danger-sign words: बहुत तेज बुखार और दौरे आ रहे हैं (bahut tej bukhar aur daure aa rahe hain, "very high fever and fits are happening").

No keys needed: speech recognition (Vosk) and speech synthesis (Piper) run inside the container, and there is no `.env` file and no `env_file` in `docker-compose.yml`. The screen shows "cloud key not set (not needed)"; no cloud speech feature is built yet.

Measured by the builder on a Mac (arm64) with the image built from commit 7ec284f. These are the builder's readings: they were printed, not gated, and the repository keeps no log of them. Docker printed an image size of 247,328,169 bytes (about 247 MB); that is the size Docker reports, not the disk space the image needs. The app process's resident memory (the rss_mb field of /healthz; it does not include the separate Piper speech-synthesis child process, so whole-container memory is higher) was 218.4 MB right after start, before any visit, and about 388 MB after a long evaluation run of several hundred utterances. `scripts/grader_sim.sh` prints a different, container-level memory figure from `docker stats`. The automated tests feed pre-generated synthetic Hindi speech, not a real microphone, real accents or real noise.

Not yet tested with outside users: nobody other than the builder has used this build, and the automated tests feed synthetic Hindi speech through the same recogniser, not a real microphone.

On the builder's first real-microphone tries (Chrome on localhost, own voice, one laptop microphone, several tries), the small offline Hindi model misheard blood-pressure words and dropped the later phrases of a long sentence. The app did not guess: on the two tries that were checked afterwards the BP row was amber and empty (the app took no blood pressure from those words, although the numbers were in the transcript on screen), and the red banner still appeared for the severe-headache words. The BP can be corrected by typing it in the correction box. This is one voice on one microphone, not a measurement and not a rate.

## 4. Who it is for: users and their day

| Person | What they do | What BolDiary gives them |
|---|---|---|
| ASHA (primary user) | Visits households and records each visit; in Rajasthan, first on paper registers and formats (slide 2) | One spoken report becomes one checked record |
| ANM (auxiliary nurse midwife) | Supervises ASHAs, reviews records | Structured, dated records |
| PHC staff, NGO or district team | Collect and report the data | Exportable records (planned, not built) |

Illustrative day (assumption, to be validated with ASHAs): she visits several homes, speaks 30 to 60 seconds after each, hears the read-back, corrects at most one field and saves. Patients never use the app. The tool does not assess the patient, never diagnoses and suggests no treatment; when it flags a danger sign it shows a fixed reminder to tell the ANM or PHC.

## 5. Addressable market (estimates, not forecasts)

| Layer | Count | Basis |
|---|---|---|
| All ASHAs in India, any language (rounded) | about 1,000,000 (10 lakh) | "Update on ASHA Programme" on the NHSRC site (file name "ASHA Update Jan 2018"), read at source on 29 Nov 2026: 9,39,978 ASHAs in position against a target of 10,22,265; the current count is not verified |
| Pilot | 20 ASHAs | our own target; no pilot exists today |

Placeholder price for arithmetic only: Rs 50 per active ASHA per month (assumption; the real price is set after the pilot).
- India ceiling, all languages: 1,000,000 x 50 x 12 = Rs 60,00,00,000 (Rs 60 crore) a year. It assumes every ASHA adopts it, which will not happen, and it counts ASHAs in states where this Hindi-only build cannot be used. The Hindi-speaking-state share is not estimated.
- Pilot: 20 x 50 x 12 = Rs 12,000 a year; pilots are free.
Cost to serve if an optional cloud speech path is added later (Sarvam list prices as read on 28 Nov 2026, excluding GST; prices can change): speech-to-text Rs 0.49 per minute; text-to-speech Rs 3.00 per 1,000 characters (Bulbul v3) or Rs 2.00 (Bulbul v4 Flash). One 60-second report plus a 200-character read-back (assumption) costs 0.49 + 0.60 = Rs 1.09, or 0.49 + 0.40 = Rs 0.89. Rs 100 of free credit covers about 91 to 112 visits. The default offline path has no per-call fee.

Not known: how many ASHAs work in Hindi, how many hold a smartphone, how many visits each records a day, whether states allow third-party tools, and whether buyers pay per ASHA or per district.

## 6. Third-party dependencies, cost and availability risk

Models are committed to the repository with SHA256SUMS, so a build does not depend on a model download host; the first build still needs Docker Hub, Debian apt and PyPI. Sources, sizes and licences are in `models/MODELS.md`. This table is not legal advice.

| Dependency | Role | Licence and cost | Risk and mitigation |
|---|---|---|---|
| Vosk small Hindi model vosk-model-small-hi-0.22 | Offline speech recognition | Apache-2.0, free; 44,458,845 bytes | Its authors publish word error rates on the IITM and MUCS challenge sets (https://alphacephei.com/vosk/models), not repeated here. Output is Devanagari only and English medical words appear in Devanagari. Mitigate with a medical word list, number and date normalisation, the confirm step, and a vendored, checksummed model file |
| piper-tts 1.8.0 | Offline Hindi read-back engine | GPL-3.0-or-later, free | Runs as a separate child process; the app never imports it. Our own code is Apache-2.0. NOTICE names the package and its licence and links the source (https://github.com/OHF-Voice/piper1-gpl). The full GPL-3.0 text is not a file of this repository; it is inside the installed package in the image (`piper_tts-1.8.0.dist-info/licenses/COPYING`). Not legal advice |
| Piper Hindi voice hi_IN-priyamvada-medium | Voice for read-back | The model card declares CC BY-NC-SA 4.0 (non-commercial, attribution, share-alike) but links a text corpus (AI4Bharat indicnlp_corpus), not speech, and does not say who recorded the audio. Treated as non-commercial | Prototype and demonstration only. pratham has the same CC BY-NC-SA 4.0 model card, so it is no licence fix; rohan's card points to the IIT Madras IndicTTS licence, which is unread, so rohan stays undetermined. Piper's commercial-use list names no Hindi voice (checked 28 Nov 2026). See slide 7 |
| Hind (main font) and Noto Sans Devanagari (fallback) | Hindi text in the page | SIL OFL 1.1, free | Both served from the repository, no external font host |
| Docker and Compose | Packaging and the judge's start path | Docker Engine is open source. Docker Desktop is free only for small businesses (fewer than 250 employees and under USD 10 million revenue), personal use, education and non-commercial open source; it needs a paid plan for larger organisations (250 or more staff or USD 10 million or more revenue) and for government entities (docs.docker.com/subscription/desktop-license; not legal advice) | Judge builds from a clean clone; the first build needs the internet (Docker Hub for the base image, Debian apt for libatomic1, PyPI for the Python libraries). The base image is pinned by digest and the Python dependencies are hash-locked; tests/unit/test_config_env.py checks both pins. scripts/grader_sim.sh does a cold build and start from a clean clone |
| Browser microphone rule | Audio capture | Free | getUserMedia needs a secure context: HTTPS, or localhost, 127.0.0.1, ::1 or *.localhost. A plain-http LAN address has no microphone. Run on the device itself or serve HTTPS. Without a microphone the app offers a synthetic sample visit |
| Sarvam speech services (optional, not built) | Possible higher-quality recognition and voice later | Rs 0.49 per minute; Rs 2.00 or 3.00 per 1,000 characters; Rs 100 free credit; excludes GST | No code path uses it today. It would need internet and a key and would be off by default; prices can change; audio would leave the device, so ask consent first |
| Public live link host | Optional bonus link until 2 Dec | Free tiers sleep or cannot run Docker | HTTPS is required for the microphone. A missing link never fails the build |

## 7. Voice licensing and the production swap path

| Option | What it is | Offline | Cost and status |
|---|---|---|---|
| Prototype (now) | Piper with the Hindi voice hi_IN-priyamvada-medium | Yes | Free; non-commercial demonstration only (CC BY-NC-SA 4.0) |
| Swap A | Sarvam Bulbul cloud voice | No (needs internet) | Rs 2.00 to 3.00 per 1,000 characters; pre-render fixed phrases to cut calls (assumption) |
| Swap B | Record a Hindi voice with written consent and a commercial licence, then fine-tune a Piper voice from a base on Piper's commercial-use list | Yes | Cost not estimated |
| Swap C | Identify who recorded the priyamvada training audio (the card names only the trainer, PravalX, and links a text corpus) and ask that party for a written commercial licence | Yes | Not yet asked; recording provenance unknown |

Rule: no real patient data and no paid deployment until the voice is swapped. Licence and source are in `models/MODELS.md`. The sample audio clips in the repository are synthesised with the same voice and are non-commercial too. All patient data in the app is fictional.

## 8. Competitive landscape

| Category | What it does | What BolDiary does differently |
|---|---|---|
| Question-and-answer assistants for health workers | Answers a worker's questions | Creates the record instead of answering questions |
| Record platforms | Form-based data capture | A voice front end that could feed such platforms. No integration or partnership exists |
| Doctor-facing voice scribes | A clinician speaks, the scribe drafts notes | Built for doctors. At least one advertises support for 15+ Indian languages on its own site (checked 29 Nov 2026), so language is not our difference; whether they work offline is not checked. BolDiary is for community workers, runs offline once built, and reads the record back for confirmation |
| Phone form-filling agents | Voice agents that fill a structured form with a beneficiary over a phone call | Talk to the citizen directly; BolDiary captures what the worker did |

Related published work: ASHABot (CHI 2025) is a WhatsApp question-answering bot with Hindi text and speech input and output, tested with ASHAs and ANMs in Salumbar district, Rajasthan; FormBharo (arXiv, August 2026) is a Hindi voice agent that fills a structured form over a phone call, piloted with ARMMAN. Both handle Hindi speech, so BolDiary does not claim to be the first voice or AI tool for ASHAs. Differences: offline by default, no key, spoken read-back with confirmation, danger-sign banner, one-field voice correction. Open source is not a difference: ASHABot is built on an open-source framework and FormBharo's authors release their benchmark. We have not benchmarked against any competitor.

In their papers, neither ASHABot nor FormBharo is described as combining speech recognised on the device, the health worker narrating her own visit, and a structured record. A feature missing from a paper is not proof that a tool lacks it, and we have not checked every tool, so this is not a claim about any other tool.

## 9. Go-to-market and launch plan

- Wedge: one NGO or one district health team in a Hindi-speaking state, not yet chosen. No partner or pilot exists today.
- Pilot design: 20 ASHAs for 4 weeks (target), supervised by their ANM, in shadow mode: BolDiary replaces no paper register, and she keeps her paper register as it is.
- Integration: first export CSV and JSON in the register's column order; then push to the platform in use only with written permission.
- Pricing: free open-source core to self-host. Paid, once the commercial voice is in use: hosting, support, training and integration for NGOs and districts; cloud speech passed through at list price plus a margin to be set. Pilot free.
- Channels: public GitHub repository, NGO and district health contacts, the Scaler finale if shortlisted, a short Hindi demo video.
- Approval path in a state health system: not yet researched.

## 10. 30-60-90 day plan and success measures

Days 1-30 (Round 3 on 13 Dec 2026 falls in this window; nothing below depends on it): five test sessions with new users in which the facilitator gives no hint; a clinician-reviewed danger-sign list; 100 consented recordings (target) to measure word error; outreach to 10 NGO or district teams (target, no commitments).

Days 31-60: pilot agreement; commercial voice chosen and swapped in; data-protection review with counsel; export mapping. Gate: no pilot recording starts until the commercial voice is in use (the slide 7 rule).

Days 61-90: 20-ASHA shadow pilot, started only once the commercial voice is in use; publish results, including failures.

| Measure | Target (assumption; no target has been measured yet) | How measured |
|---|---|---|
| Completion with no hint | 4 of 5 new users finish a visit with no hint from the facilitator | Observer notes |
| Median time from first word to save | Measured and published, no target | The facilitator's clock from "ready" to Saved in the user tests (docs/user-testing); a first-word-to-save timer in the app is planned, not built |
| Danger-sign words found, and false alarms, on test sentences a clinician has reviewed | No target before that review; reported as K of N with its interval | Test sets in fixtures/eval and docs/EVAL.md |
| Fields correct after one voice correction | 9 of 10 or more | Planned: a set of 10 spoken corrections; the fixture audio has seven clips in all, not a set of 10 corrections |
| Word error on real ASHA speech | Measured and published, no target | Consented recordings |
| Core flow with network disabled | Offline start-up, readiness, the main screen and the built-in speech self-test pass with the network off; a full offline walk-through (record, confirm, correct, save) is to be added | scripts/grader_sim.sh runs scripts/prove_offline.sh, which starts the image with no network |

## 11. Risks and honest limits

| Risk | Mitigation |
|---|---|
| Accuracy on real accents: the Vosk authors publish word error rates on public challenge sets (not our measurement, not repeated here), and our automated tests use synthetic speech | Confirm step, one-field correction, medical word list, button fallback, and the recogniser's other guesses are read too (a sign only they contain is a yellow check). Not yet tested with outside users. |
| Missed danger sign (false negative) | The banner is an aid, not a diagnosis, and no banner is not proof of safety. It never replaces the ASHA's judgment or referral protocol. The list is [assumption: needs clinician review]. The builder wrote the list and its phrases. Its file names NHM and WHO documents as sources, but it has not been checked against them line by line, and no clinician has checked it. |
| False alarms | The banner lists the matched words so she can see why it appeared; there is no dismiss control yet |
| No assessment and no treatment advice | The app drafts a record and reads it back. It does not assess the patient, never diagnoses and suggests no treatment. Its only instruction is a fixed reminder, shown with a danger flag, to tell the ANM or PHC at once (red) or ask the ANM once (yellow check); that wording needs clinician review. It never replaces her judgment or the referral protocol |
| Privacy: health data about named women and children | Stored in the container volume; no cloud by default; no analytics; microphone audio is never written to disk. Encryption at rest and a delete function are planned, not built |
| Data protection law | India's Digital Personal Data Protection Act 2023 is expected to apply; counsel must confirm before any pilot. We make no claim about it |
| Who owns the data | The health system and the beneficiaries' rights come first; BolDiary collects none by default. A written data-processing agreement is needed per deployment |
| Adoption: ASHAs are volunteers paid by incentives | Shadow mode; BolDiary replaces no paper register and no official reporting; whether it helps her is for the pilot to find out |
| Single builder and a prototype | A hackathon prototype, not clinically validated, for demonstration, not for patient care; scope stays narrow |

## 12. Evaluation: danger-sign words on test text, before and after

Snapshot status: <!-- eval:status -->final<!-- /eval -->. Every figure on this slide and the next is read from `docs/eval-snapshot.json` by `scripts/eval_docs.py`; none is typed into the page. Six figures are hand-entered counts from measurements run outside the repository, with no commit recorded: the private blood-pressure holdout and the recogniser's other guesses. All other figures come from result files tied to a commit. A rate is K of N with its 95% Wilson interval; the word error rate is a ratio with its interval.

BolDiary highlights words the worker said that match a keyword list the builder wrote. We measured how often it does so, and how often it highlights a sign that was denied or a routine sentence, on Hindi test sentences written by AI agents that had not seen the app's rules (the held-out set). Only sentences on which the author and two blind labellers agreed about the signs said were kept. The set was first scored before the fixes and its failures then guided them, so the "Now" column is not text the app has never seen.

| Held-out set | Before the fixes | Now |
|---|---|---|
| Red-level sign said, raised as red | <!-- eval:before.nlu.heldout.red_present_strict -->69/112 (95% CI 52.4-70.1%)<!-- /eval --> | <!-- eval:nlu.heldout.red_present_strict -->103/112 (95% CI 85.4-95.7%)<!-- /eval --> |
| Red-level sign said, raised at any level | <!-- eval:before.nlu.heldout.red_present_any -->72/112 (95% CI 55.1-72.6%)<!-- /eval --> | <!-- eval:nlu.heldout.red_present_any -->108/112 (95% CI 91.2-98.6%)<!-- /eval --> |
| Sign said to be absent, raised anyway (lower is better) | <!-- eval:before.nlu.heldout.absent_false_alarm -->14/81 (95% CI 10.6-26.9%)<!-- /eval --> | <!-- eval:nlu.heldout.absent_false_alarm -->6/81 (95% CI 3.4-15.2%)<!-- /eval --> |
| Routine sentence, a flag raised (lower is better) | <!-- eval:before.nlu.heldout.normal_false_alarm -->3/40 (95% CI 2.6-19.9%)<!-- /eval --> | <!-- eval:nlu.heldout.normal_false_alarm -->0/40 (95% CI 0.0-8.8%)<!-- /eval --> |

A sealed set, kept outside the repository, is meant to be scored once at the end and to give the figure for text nobody tuned against; it was scored at commit 6651def, after the last change to the extraction rules. Red-level sign said, raised as red: <!-- eval:nlu.sealed.red_present_strict -->119/151 (95% CI 71.6-84.6%)<!-- /eval -->. Routine sentence, a flag raised (lower is better): <!-- eval:nlu.sealed.normal_false_alarm -->4/40 (95% CI 4.0-23.1%)<!-- /eval -->.

In plain words: on the sealed text, red-level signs that were said were raised as red in <!-- eval:nlu.sealed.red_present_strict -->119/151 (95% CI 71.6-84.6%)<!-- /eval -->, so the others were not raised as red (some of them only as a yellow check). On the sealed text the child family is the lowest at its own level (the family rows in `docs/EVAL.md`), and the counts are small. The sealed sentences are typed, not spoken, and the repository does not record who wrote them. No clinician has checked the danger-sign list.

## 13. Evaluation: speech, and what the numbers do not show

Speech goes through the real path: the app's own synthetic voice (Piper) reads a script, Vosk hears it and the extractor reads the text. The voice is not a real speaker. The unit of each count below is the utterance; the word error rate counts reference units.

| Clean synthetic speech | Result |
|---|---|
| Word error rate (lower is better) | <!-- eval:speech.clean.wer -->0.151 (95% CI 0.123-0.180, 614 reference units)<!-- /eval --> |
| Utterances with every number word kept (of those that have a number word) | <!-- eval:speech.clean.number_words -->40/50 (95% CI 67.0-88.8%)<!-- /eval --> |
| Utterances with blood pressure read exactly (of those that have one) | <!-- eval:speech.clean.bp_exact -->37/39 (95% CI 83.1-98.6%)<!-- /eval --> |
| Utterances with every expected red-level sign raised as red (of those that expect one) | <!-- eval:speech.clean.red_recall -->28/36 (95% CI 61.9-88.3%)<!-- /eval --> |
| Blood pressure read exactly from the script text, no audio (ceiling) | <!-- eval:speech.text_only.bp_exact -->39/39 (95% CI 91.0-100.0%)<!-- /eval --> |
| Every expected red-level sign raised as red from the script text, no audio (ceiling) | <!-- eval:speech.text_only.red_recall -->36/36 (95% CI 90.4-100.0%)<!-- /eval --> |
| Blood pressure read exactly from silence (the check that must fail) | <!-- eval:speech.silence.bp_exact -->0/39 (95% CI 0.0-9.0%)<!-- /eval --> |
| Private blood-pressure speech holdout, before and after (hand-entered, not reproducible from the repository) | <!-- eval:bp_holdout.before -->39/60 (95% CI 52.4-75.8%)<!-- /eval --> then <!-- eval:bp_holdout.after -->54/60 (95% CI 79.9-95.3%)<!-- /eval --> |

The recogniser's other guesses, measured on the same synthetic sentences, each spoken in seven conditions (clean, phone line, three noise levels, two babble levels; the speech table in docs/EVAL.md says what each is, and how this run made them is not recorded), so N counts renderings, not independent utterances. Where a red-level sign was said, it was flagged at any level in <!-- eval:nbest.red_any_top -->116/252 (95% CI 40.0-52.2%)<!-- /eval --> without the other guesses and in <!-- eval:nbest.red_any_alts -->151/252 (95% CI 53.8-65.8%)<!-- /eval --> with them. They are never raised as red. Where no red-level sign was said, any flag was raised in <!-- eval:nbest.routine_top -->105/448 (95% CI 19.8-27.6%)<!-- /eval --> and <!-- eval:nbest.routine_alts -->114/448 (95% CI 21.6-29.7%)<!-- /eval -->; those sentences are not all routine (some, such as high blood pressure readings, are meant to raise a yellow check), so this is not a false-alarm rate. The intervals treat the renderings as independent, so they are too narrow. The same renderings are in both columns, so the columns are paired; no paired test was run, so read the difference as indicative only. The pooled figures mix clean speech with heavily degraded audio. These four counts are hand-entered, with no command in the repository that reproduces them.

The noise rows in `docs/EVAL.md` are for comparison and show losses; this deck makes no claim about noise. Speech results are not repeatable to the letter: on one test clip the recogniser gave different partial and final text on two identical runs, and the synthetic voice adds random noise to every take, so the audio itself changes between runs. No repeat run of the speech suite on one build is recorded, so how far a figure moves is not measured; read each speech count as a single run. Limits:

- Not clinical validation and not field accuracy.
- No real ASHA speech and no field noise: the speech tests use one synthetic voice, and the result files do not record which machine made them; the FLEURS rows in `docs/EVAL.md` are real read speech by native speakers, not ASHA speech and not field audio.
- Real microphone: only the builder's own voice on one laptop microphone, over several tries, in Chrome on localhost. The recogniser misheard the BP connector words and dropped the later phrases of a long sentence; the BP can be corrected by typing. Not a measurement and not a rate.
- The speech script is not unseen text: most of the script is the extractor's own golden test cases (all the red-level sentences are among them), and the 30 others are blood-pressure and weight sentences written for this test with the answer known in advance. The ceiling rows above show the extractor reading the same script as plain text, so the gap in the other rows is what the synthetic voice and the recogniser lose, not how well the app reads new speech.
- The development and held-out test text is fictional, AI-written and AI-labelled; the authorship of the validation and sealed sets is not recorded in the repository; no native-speaker or clinician review yet.
- The counts are small and the intervals wide.
- The danger-sign list is [assumption: needs clinician review].

## 14. Roadmap

- Built for this submission: offline Hindi dictation with live transcript, structured record, danger-sign banner, Hindi read-back, voice confirm and one-field correction, save, docker compose with no keys, and a second reading of the recogniser's other guesses. Checked against the repository on commit 1916083 (on a local branch that is not pushed, so CI has not run on it), on the builder's Mac: a build and `docker compose up`, the unit, golden and end-to-end tests, and the offline proof.
- An evaluation page rendered from data (docs/EVAL.md, slides 12 and 13) is covered by its own unit tests; its numbers come from `scripts/eval_docs.py`, not from that check.
- Known gap: after a voice correction the old read-back sentence is removed and the Listen button is hidden, and there is no second full read-back of the corrected record; she confirms from the card.
- If shortlisted for Round 3 (13 Dec 2026): sessions with real users; more visit types; word error measured on real recordings; encrypted storage; an optional cloud speech path behind a consent screen. Without Round 3, sessions with real users and word error on real recordings start in Days 1-30 (slide 10); more visit types, encrypted storage and the optional cloud speech path are planned but not yet dated.
- Next 6 months: commercial Hindi voice and export mapping (Days 31-60 on slide 10), the 20-ASHA pilot (Days 61-90), then a second language and platform integration (not yet dated).
- Later: supervisor view; offline sync.

## 15. About the builder

Sairam Ugge, solo entrant. Software engineer who builds open-source tooling for AI agents. Why this problem: ASHA workers carry much of India's community health work, and a 2026 study in Rajasthan (Health Policy and Planning, doi 10.1093/heapol/czag015) describes visit data recorded first in paper registers; she already speaks Hindi to the family, so speaking is the natural way to fill the record. I kept to one flow that works end to end. Built during the hackathon window. GitHub: sairam0424. Contact: GitHub sairam0424, issues on the repository.

One person, one repository: https://github.com/sairam0424/boldiary. Our own code is licensed Apache-2.0; the third-party parts and their licences are on slide 6.

## 16. Links and asks

Repository https://github.com/sairam0424/boldiary. Run: `docker compose up --build`, then open http://localhost:3000. Demo video: the YouTube link in the submission form. No live link: the app runs from the repository.

Where it stands today: a prototype, not for patient care. All patient names and visit data are fictional; the figures on slides 12 and 13 are counts measured on fictional test text and synthetic speech. Nobody but the builder has used it. The danger-sign list has not been checked by a clinician.

Asks: an introduction to an NGO or district health team that works with ASHAs; a clinician to review the danger-sign list; ASHA testers through an ethics-reviewed route with a host partner; a commercially licensed Hindi voice.
