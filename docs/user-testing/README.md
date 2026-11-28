# BolDiary user tests

A small in-person test of the real app with Hindi speakers. All data is fictional. This kit holds the
protocol, the invite, the task card, the consent and the observation sheet. The written result
(`summary.md`) is added after the sessions.

Open decisions for the owner (marked in the text below): confirm the Hindi wording and the deletion
date of 31 December 2026 before the first session.

## Protocol

- Who: at least 6 invited so that 3 or more sessions happen. At least one person has no technical
  background. Ask whoever knows ASHA, ANM or Anganwadi work first.
- Where: one laptop running the stack at `http://localhost:3000` (a phone on a LAN address has no
  microphone over plain http).
- When: Sunday 29 Nov 2026, 11:00 to 13:00 and 15:00 to 17:00. Three sessions of about 20 minutes.
- Before each session: stack up and the page shows the main screen; the task card printed on paper;
  screen and voice recording started (no face).
- Order of a session:
  1. Read the consent aloud (below) and get the answers to (a) and (b) on the recording.
  2. Hand over the paper task card and say only the opening line (below).
  3. Watch silently. Do not explain, point or hint.
  4. At "Saved" or at 4 minutes, stop the clock and ask: "how easy was it, 1 to 5?" and for one quote.
  5. Fill one anonymised row of `observations.csv` straight away.
- Opening line (the only thing the facilitator says): `इस कार्ड के हिसाब से ऐप से विज़िट दर्ज कीजिए। बीच में कुछ बताया नहीं जाएगा।`
  Gloss: Record the visit in the app as the card says. Nothing will be explained along the way.
- Anonymity: no names, phone numbers or places in any file. Rows are identified by `P1`, `P2`, `P3`.
- Raw recordings and any signed or spoken consent record stay in `~/boldiary-user-tests/`, outside
  this repository. They are never shown or uploaded and are deleted on 31 December 2026.
- Every P0 or P1 problem found is reported at once; it gets a failing test first and then a fix.
  Anything still open at Sunday 19:00 goes into the README limits.

## Unaided rule

A session counts as unaided only when all of these hold:

- the status reaches Saved, the name is right, the danger banner was shown, and the follow-up date is
  today plus 2 days; and
- the facilitator said only the opening line.

Any hint at all means the session is aided. It is still logged (`unaided` = `no`). If there is no
save after 4 minutes the task is not completed; stop and log it with `seconds_to_saved` left empty.

## Observation sheet

`observations.csv` has one row per person and these columns:

| Column | Meaning |
|---|---|
| `id` | `P1`, `P2`, `P3` and so on |
| `knows_asha_work` | `yes` or `no` (knows ASHA, ANM or Anganwadi work first-hand) |
| `seconds_to_saved` | seconds from "ready" to Saved; empty if not completed |
| `unaided` | `yes` or `no`, by the rule above |
| `fields_wrong` | fields wrong on the first pass |
| `note` | one short note; no commas inside it |

## Invite text

Hindi (written for this kit; owner to confirm the wording):

> नमस्ते! मैंने आशा कार्यकर्ताओं के लिए एक ऐप बनाया है जिसमें वे हिंदी में बोलकर अपनी विज़िट दर्ज करती हैं। क्या लगभग 20 मिनट का समय निकल पाएगा? आपको बस उसे आज़माना है। यह ऐप की जाँच है, आपकी नहीं। सिर्फ़ काल्पनिक जानकारी बोलनी है, किसी असली मरीज़ की नहीं। आप जब चाहें, बीच में रुक सकते हैं। आपको जो समय ठीक लगे, बताइए।

English:

> Hello! I have built an app in which ASHA workers record a home visit by speaking in Hindi. Could you
> spare about 20 minutes to try it? This tests the app, not you. You only speak fictional information,
> never a real patient's. You may stop whenever you like. Tell me a time that suits you.

## Task card (print on paper)

Copied from the plan (Appendix H, section 5):

> आप आशा हैं। गीता देवी (काल्पनिक) के घर से लौटी हैं: 7 महीने की गर्भवती, बीपी 140/90, तेज़ सिरदर्द, आयरन की गोली दी, फॉलो-अप कल। (1) अपने शब्दों में बोलकर विज़िट दर्ज करें। (2) ऐप का पढ़कर सुनाना सुनें। (3) फॉलो-अप परसों करवाएँ। (4) सही हो तो सेव करें।

Gloss: You are an ASHA back from the home of Geeta Devi (fictional): 7 months pregnant, BP 140/90, severe
headache, iron tablet given, follow-up tomorrow. (1) Record the visit by speaking in your own words.
(2) Listen to the app reading it back. (3) Change the follow-up to the day after tomorrow. (4) Save if
it is correct.

## Consent (read aloud; record the answers)

Owner to confirm the Hindi wording and the deletion date of 31 December 2026 before use.

> यह ऐप की जाँच है, आपकी नहीं। सिर्फ़ काल्पनिक जानकारी बोलें। आपकी आवाज़ और स्क्रीन रिकॉर्ड होगी, चेहरा नहीं। (क) नोट्स और समय के आँकड़े इस्तेमाल हों? (ख) रिकॉर्डिंग सिर्फ़ मेरी समीक्षा के लिए है, कहीं दिखाई या अपलोड नहीं होगी, और 31 दिसंबर 2026 को मिटा दी जाएगी।

Gloss: This tests the app, not you. Speak fictional information only. Your voice and screen will be
recorded, not your face. (a) May the notes and timing figures be used? (b) The recording is only for my
own review, will not be shown or uploaded anywhere, and will be deleted on 31 December 2026.

## Reporting

The sentence in `summary.md` is written by hand after the sessions, with the real numbers only:
"Tested in person on one laptop with N Hindi speakers (who they were), fictional data. K of N saved a
record unaided; seconds to saved min-median-max; failures: list." If nobody was an ASHA, say so. Write
"under 90 seconds" only if the maximum is under 90.
