# BolDiary · बोल डायरी

She speaks the visit in Hindi. BolDiary turns it into a draft record that she reviews and corrects, highlights the danger-sign words she said, and reads the record back. Once its image is built, it runs with no internet and no keys on a local machine; the first build needs the internet. A hackathon prototype, not clinically validated, for demonstration, not for patient care.

## Run it

```sh
git clone https://github.com/sairam0424/boldiary
cd boldiary && docker compose up --build
```

Then open `http://localhost:3000`. No `.env` file and no key is needed: the first start shows the real main screen, and the speech models are already in the repository. `.env.example` lists every setting with its default; copy it to `.env` only to change one.

The first build needs the internet: it downloads the base image, a system package and the Python libraries. Once the image is built, it runs with no internet and no keys.

**Try it in about a minute.** With `docker compose up` running:

1. Open `http://localhost:3000`.
2. No microphone? Press the sample-voice button, `नमूना आवाज़ चलाइए` ("Play a sample voice"). It plays a recorded sample visit through the same speech pipeline as a live voice: the Hindi transcript appears, the draft record fills in, and the danger-sign words she said are highlighted in a red banner. It then reads the record back in Hindi. Press `सही है, सेव कीजिए` ("Correct, save") to save it.
3. With a microphone: use Chrome on `localhost` (the microphone needs `localhost` or HTTPS) and allow the microphone when asked. Tap the mic button, `बोलकर बताइए` ("Tell the visit by speaking"), and say this sample sentence:

   > लक्ष्मी देवी की आज एएनसी जाँच की, बीपी एक सौ पचास बटा सौ, तेज़ सिरदर्द है और धुंधला दिखता है, पीएचसी भेजा, फॉलो अप कल

   Listen to the Hindi read-back, then say `हाँ, सही है` to save the visit, or correct one field by voice, for example `नहीं, फॉलो अप परसों`.
4. All names and data are fictional. A saved visit stays in a SQLite file on this machine.

- The microphone works on `localhost` only (a browser rule). Without one, use the sample-voice button (`नमूना आवाज़ चलाइए`, "Play a sample voice") or type the visit.
- Needs a laptop or mini-PC with Docker. A phone needs HTTPS or `adb reverse tcp:3000 tcp:3000` (not tested here). Browser-only offline use is not built.
- Check the repository rules: `make check-repo`. Run the fast tests: `make test`. Run the extraction corpus: `make golden`.
- Evaluation: how the app was measured, with every number and its limits, is in [docs/EVAL.md](docs/EVAL.md). Reproduce it with `make eval`.

## What it does

- Live Hindi transcript: speech is streamed to the local Vosk model over a WebSocket and the words appear as she speaks (pre-recorded sample clips are streamed through the same path in the tests).
- A structured visit record where every spoken field keeps the words it came from (the golden corpus in `fixtures/golden/` checks this).
- A red banner that highlights words she said that match a reference list of NHM and WHO danger signs, for her to review. A sign said to be absent ("बुखार नहीं है") is meant not to raise it, but on held-out test sentences that deny a sign it was raised anyway in <!-- eval:nlu.heldout.absent_false_alarm -->6/81 (95% CI 3.4-15.2%)<!-- /eval --> (lower is better; the set and its limits are in [docs/EVAL.md](docs/EVAL.md)).
- It also reads the recogniser's other guesses for the same speech. A danger sign that only a lower-ranked guess contains is shown as a yellow check, never as red, and nothing the best guess gave is changed (the switch is `NBEST_ALTERNATIVES` in `app/voice/stt.py`; 0 turns it off). The same synthetic test speech, asked twice, across seven conditions: red-level signs that were said were flagged at any level in <!-- eval:nbest.red_any_top -->116/252 (95% CI 40.0-52.2%)<!-- /eval --> without the other guesses and in <!-- eval:nbest.red_any_alts -->151/252 (95% CI 53.8-65.8%)<!-- /eval --> with them; routine utterances with any flag: <!-- eval:nbest.routine_top -->105/448 (95% CI 19.8-27.6%)<!-- /eval --> and <!-- eval:nbest.routine_alts -->114/448 (95% CI 21.6-29.7%)<!-- /eval -->. Synthetic voice, not real people; the same utterances are in both columns, so the intervals overlap.
- A spoken read-back in Hindi, confirm by voice or by button, and a one-field voice correction (visit-flow tests).
- Saves the confirmed visit to SQLite on this machine with no keys. Offline proof, once the image is built: `make image` (needs the internet), then `sh scripts/prove_offline.sh` (runs the image with no network).

**हिंदी में:** आशा कार्यकर्ता बोलकर घर-दौरे का रिकॉर्ड बनाएँ (ASHA worker makes a home-visit record by speaking)। इमेज बनने के बाद बिना इंटरनेट, बिना API key (once the image is built: no internet, no API key); पहली बार बनाने के लिए इंटरनेट चाहिए (the first build needs the internet)। ख़तरे के संकेत (the danger-sign words she said, highlighted for her to review)।

**खोज शब्द:** आशा वर्कर, आशा डायरी, गृह भेंट, हिंदी वॉइस ऐप, गर्भवती महिला, बीपी, पीएचसी, एएनएम

## Safety

**What the banner is, and what it is not.**

- It highlights words she said that match a reference list of NHM and WHO danger signs, for her to review. It does not assess the patient and never diagnoses.
- The danger-sign list and the thresholds are marked `[assumption: needs clinician review]`.
- No banner is not proof of safety.
- It is a hackathon prototype, not clinically validated, for demonstration, not for patient care. All data is fictional. It has no affiliation with the NHM or the organisers.

## Privacy

- Microphone audio is never stored; there is no setting that keeps it.
- A record and its transcript are stored only after you confirm, in a SQLite file in the `boldiary-data` volume (mounted at `/data`).
- The spoken read-back is synthesised on the device and kept in memory only; it is never written to disk. Only the fixed prompts (for example the save confirmation) are cached as WAV files in `/data/tts-cache`.
- `docker compose down -v` deletes the volume, and with it both.
- No transcript text is written to the server logs, whatever `BOLDIARY_LOG_LEVEL` is set to, `DEBUG` included.
- There is no sign-in. The app is meant for one machine on a trusted network: `docker-compose.yml` publishes port 3000 on every network interface of the host, so anyone who can reach port 3000 can read the saved visits. To keep it to this one machine, change the `ports` line in `docker-compose.yml` to `"127.0.0.1:3000:3000"` (the microphone only works on `localhost` anyway).
- No analytics, no CDN, no calls out at run time. No claim is made about the DPDP Act 2023.

## Limits

- Speech recognition is the small Hindi Vosk model. Its authors publish word error rates for it on two public Hindi challenge sets (https://alphacephei.com/vosk/models); those are not our measurement and are not repeated here. Expect mistakes, which is why every record is read back and confirmed.
- Not yet tested with outside users: nobody other than the builder has used this build.
- After a voice correction, the Listen button still replays the original read-back sentence, with the old value.
- The recogniser gives slightly different results for the same speech on two identical runs, so a speech figure can move by a few utterances between runs.
- English medical words appear in Devanagari.
- One speaker at a time.
- The automated tests feed pre-recorded synthetic speech. They are not a real microphone, real accents or real noise.
- Measured on Hindi test sentences written by AI agents that had not seen the app's rules (the held-out set; red-level danger signs that were said, raised as red; each figure is K of N with its 95% interval): before the fixes <!-- eval:before.nlu.heldout.red_present_strict -->69/112 (95% CI 52.4-70.1%)<!-- /eval -->, now <!-- eval:nlu.heldout.red_present_strict -->103/112 (95% CI 85.4-95.7%)<!-- /eval -->. That set was used once before the fixes and its failures then guided them, so "now" is not text the app has never seen. Snapshot status: <!-- eval:status -->final<!-- /eval -->.
- A sealed set of test sentences, kept outside the repository and scored once on the final code, is the figure for text nobody tuned against: red-level signs that were said, raised as red: <!-- eval:nlu.sealed.red_present_strict -->119/151 (95% CI 71.6-84.6%)<!-- /eval -->; sign said to be absent, raised anyway (lower is better): <!-- eval:nlu.sealed.absent_false_alarm -->8/86 (95% CI 4.8-17.3%)<!-- /eval -->; routine sentence with any flag (lower is better): <!-- eval:nlu.sealed.normal_false_alarm -->4/40 (95% CI 4.0-23.1%)<!-- /eval -->. Roughly one red-level sign in five that was said is still not raised as red on unseen text, and the child family is the weakest. The same limits apply: fictional, AI-written, AI-labelled, typed rather than spoken.
- That test text is fictional, AI-written and AI-labelled, typed rather than spoken, with no native-speaker or clinician review yet; the counts are small and the intervals wide. It is not clinical validation, not field accuracy, and says nothing about real ASHA speech or real noise. Every table, the test conditions and the reproduction commands are in [docs/EVAL.md](docs/EVAL.md).

## Licences

The code of this repository is Apache-2.0 (see `LICENSE`). `models/piper/*` and `fixtures/audio/*` are not Apache-2.0 (CC BY-NC-SA 4.0, non-commercial). Details, sizes and checksums: `NOTICE` and `models/MODELS.md`.

| Component | Licence | Role |
|---|---|---|
| Vosk API | Apache-2.0 | Speech recognition library, installed from a pinned wheel |
| vosk-model-small-hi-0.22 | Apache-2.0 | Hindi speech model, in `models/vosk/` |
| piper-tts 1.8.0 | GPL-3.0-or-later | Speech synthesis, run as a separate child process; the app never imports it |
| Piper voice hi_IN-priyamvada-medium | CC BY-NC-SA 4.0 | Hindi voice, in `models/piper/`; the fixture clips are made with it |
| Noto Sans Devanagari | SIL OFL 1.1 | Font, in `app/static/fonts/` |
