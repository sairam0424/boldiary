# Vendored models

The speech models are committed to this repository so that a single clone holds everything the
app needs. The Dockerfile never downloads: it only checks `SHA256SUMS` and unpacks these files.

| Path | Bytes | sha256 | Source | Licence |
|---|---|---|---|---|
| `vosk/vosk-model-small-hi-0.22.zip` | 44458845 | `7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48` | https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip | Apache-2.0 |
| `piper/hi_IN-priyamvada-medium.onnx` | 63516050 | `aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88` | https://huggingface.co/rhasspy/piper-voices/resolve/613b6e5ad36ddca4e70e171957291483dc244d9f/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx | CC BY-NC-SA 4.0 (dataset) |
| `piper/hi_IN-priyamvada-medium.onnx.json` | 4973 | `5efc0ccf7529f3528996d46e0fac1f969f681d44a8e55bfa6236ff8841b5d52d` | https://huggingface.co/rhasspy/piper-voices/resolve/613b6e5ad36ddca4e70e171957291483dc244d9f/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx.json | CC BY-NC-SA 4.0 (dataset) |

The sha256 of the voice `.onnx` is the pinned value. The zip (md5 `80f1265262c9a8a515f2707498e1b485`)
and the voice `.onnx.json` hashes were recorded at first download (trust on first download).

## Vosk Hindi small model

`vosk-model-small-hi-0.22`, from Alpha Cephei, is licensed under Apache-2.0.

## Piper Hindi voice

- Voice: `hi_IN-priyamvada-medium`, trained by PravalX (https://github.com/PravalX).
- Dataset licence: CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/). The voice
  is for non-commercial use only, needs attribution and is share-alike.
- Redistributed unmodified from rhasspy/piper-voices at commit
  `613b6e5ad36ddca4e70e171957291483dc244d9f`. Changes: none.

### MODEL_CARD

Copied from the same path in rhasspy/piper-voices, file `MODEL_CARD`:

```
# Model card for priyamvada (medium)

* Language: hi_IN (Hindi, India)
* Speakers: 1
* Quality: medium
* Samplerate: 22,050Hz

## Dataset

* License: http://creativecommons.org/licenses/by-nc-sa/4.0/

## Training

Dataset: https://github.com/AI4Bharat/indicnlp_corpus
Trained by: https://github.com/PravalX
```

The `Dataset` link in this card points to a text corpus (AI4Bharat IndicNLP), not to the speech
recordings the voice was trained on; the card does not name those. The card is reproduced unchanged.
BolDiary relies on the licence the card states (CC BY-NC-SA 4.0, non-commercial) for the voice.

## Swapping the voice

1. Replace the two files under `piper/` with the new voice (same pair: `.onnx` and `.onnx.json`).
2. Regenerate the sums: `cd models && shasum -a 256 vosk/*.zip piper/*.onnx piper/*.onnx.json > SHA256SUMS`.
3. Update `PIPER_VOICE` in `app/config.py` and the pinned name, size and sha256 in `tests/unit/test_models_vendored.py`.

## Python package licence

piper-tts 1.8.0 licence field: GPL-3.0-or-later
