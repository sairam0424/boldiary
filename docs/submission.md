# Submission pack (Round 2)

Paste these values into the form; do not retype them.

| Field | Value |
|---|---|
| This build is | An extension of my Round 1 idea |
| Project name | BolDiary |
| Theme | Healthcare access |
| State | The builder's own state (a dropdown in the form) |
| 1. Code on GitHub | https://github.com/sairam0424/boldiary |
| 2. YouTube demo | The public or unlisted YouTube link, 3 minutes or less |
| 3. Pitch deck (PDF) | `docs/deck/BolDiary-pitch-deck.pdf` (a file upload, text only, up to 10 MB) |
| 4. Live link (optional) | None: the app runs from the repository |

## Before Submit

- The repository is public, and `docker compose up` starts it with no secret keys and no `.env` file.
- The video plays when you are logged out of YouTube.
- The deck is the PDF above. It was rebuilt with `sh scripts/build_deck.sh` after the last change to `docs/deck/deck.md` and `docs/eval-snapshot.json`, and `sh scripts/check_deck.sh` exits 0 on it. The README, `docs/EVAL.md`, the eval snapshot, `deck.md` and the PDF are committed and pushed to `main`, so `git status` shows no change to them and the committed PDF is the file you upload. The deck names the commit its numbers were measured at, not the commit that contains it.
- The final commit, including the deck PDF and the eval snapshot, is on `main`: `git diff --exit-code HEAD -- docs/deck/BolDiary-pitch-deck.pdf` exits 0, and `git rev-parse HEAD` and `git ls-remote origin refs/heads/main` print the same SHA (the second command asks GitHub, not the local copy of `origin/main`).
- Keep the repository, the video and the deck unchanged until 2 December; do not push to `main` after Submit.

## YouTube description

BolDiary is a hackathon prototype for the Wispr Flow x Scaler "India Runs on Voice" Round 2. An ASHA worker speaks a home visit in Hindi. The app, running offline on a laptop, shows a draft record, highlights the words she said that match a reference list of danger signs, reads the record back, and lets her confirm or correct it by voice.

Hackathon prototype, not clinically validated, for demonstration, not for patient care. All names and data in this video are fictional and the visit is role-played by the builder. No affiliation with the NHM or the organisers.

Code and run instructions: https://github.com/sairam0424/boldiary
