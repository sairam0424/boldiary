# BolDiary · बोल डायरी

She speaks the visit in Hindi. The record, the danger-sign alert and the spoken read-back follow. Runs with no internet and no keys on a local machine.

## Run it

```sh
git clone https://github.com/sairam0424/boldiary
cd boldiary && docker compose up --build
```

Then open `http://localhost:3000`. No `.env` file and no key is needed: the first start shows the real main screen, and the speech models are already in the repository. `.env.example` lists every setting with its default; copy it to `.env` only to change one.

- The microphone works on `localhost` only (a browser rule). Without one, use the sample-voice button (`नमूना आवाज़ चलाइए`, "Play a sample voice") or type the visit.
- Needs a laptop or mini-PC with Docker. A phone needs HTTPS or `adb reverse tcp:3000 tcp:3000` (not tested here). Browser-only offline use is not built.
- Check the repository rules: `make check-repo`. Run the fast tests: `make test`. Run the extraction corpus: `make golden`.

## What it does

- Live Hindi transcript: speech is streamed to the local Vosk model over a WebSocket and the words appear as she speaks (pre-recorded sample clips are streamed through the same path in the tests).
- A structured visit record where every spoken field keeps the words it came from (the golden corpus in `fixtures/golden/` checks this).
- A red banner for a danger sign; a sign that is said to be absent ("बुखार नहीं है") does not raise it (visit-flow and domain tests).
- A spoken read-back in Hindi, confirm by voice or by button, and a one-field voice correction (visit-flow tests).
- Saves the confirmed visit to SQLite on this machine with no keys. Offline proof: `make image`, then `sh scripts/prove_offline.sh`.

**हिंदी में:** आशा कार्यकर्ता बोलकर घर-दौरे का रिकॉर्ड बनाएँ (ASHA worker makes a home-visit record by speaking)। बिना इंटरनेट, बिना API key (no internet, no API key)। खतरे के संकेत की चेतावनी (danger-sign alert)।

**खोज शब्द:** आशा वर्कर, आशा डायरी, गृह भेंट, हिंदी वॉइस ऐप, गर्भवती महिला, बीपी, पीएचसी, एएनएम

## Safety

- It flags; it never diagnoses.
- The danger-sign list and the thresholds are marked `[assumption: needs clinician review]`.
- An absent banner is not proof of safety.
- It is a prototype with fictional data, not a medical device, and has no affiliation with the NHM or the organisers.

## Privacy

- Microphone audio is never stored; there is no setting that keeps it.
- A record and its transcript are stored only after you confirm, in a SQLite file in the `boldiary-data` volume (mounted at `/data`).
- The spoken read-back is synthesised on the device and kept in memory only; it is never written to disk. Only the fixed prompts (for example the save confirmation) are cached as WAV files in `/data/tts-cache`.
- `docker compose down -v` deletes the volume, and with it both.
- No analytics, no CDN, no calls out at run time. Compliance with the DPDP Act 2023 is not claimed.

## Limits

- Speech recognition is the small Hindi Vosk model. Its authors publish a word error rate of 20.89% on the IITM challenge set and 24.72% on the MUCS challenge set (https://alphacephei.com/vosk/models); expect mistakes, which is why every record is read back and confirmed.
<!-- G6: add the tested-with sentence from docs/user-testing/summary.md -->
- English medical words appear in Devanagari.
- One speaker at a time.
- The automated tests feed pre-recorded synthetic speech. They are not a real microphone, real accents or real noise.

## Licences

The code of this repository is Apache-2.0 (see `LICENSE`). `models/piper/*` and `fixtures/audio/*` are not Apache-2.0 (CC BY-NC-SA 4.0, non-commercial). Details, sizes and checksums: `NOTICE` and `models/MODELS.md`.

| Component | Licence | Role |
|---|---|---|
| Vosk API | Apache-2.0 | Speech recognition library, installed from a pinned wheel |
| vosk-model-small-hi-0.22 | Apache-2.0 | Hindi speech model, in `models/vosk/` |
| piper-tts 1.8.0 | GPL-3.0-or-later | Speech synthesis, run as a separate child process; the app never imports it |
| Piper voice hi_IN-priyamvada-medium | CC BY-NC-SA 4.0 | Hindi voice, in `models/piper/`; the fixture clips are made with it |
| Noto Sans Devanagari | SIL OFL 1.1 | Font, in `app/static/fonts/` |
