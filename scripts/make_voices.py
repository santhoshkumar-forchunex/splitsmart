"""Speak the demo narration in other languages with Meta's open MMS-TTS models.

Writes <out>/<lang>/<key>.wav for every line in scripts/narration_translations.json
(Hindi, Tamil, Gujarati, Spanish, German). make_demo_video.py then plays these clips instead of
the Windows voice, with the English subtitles unchanged:

    python -m venv .venv-voices
    .venv-voices\\Scripts\\pip install --index-url https://download.pytorch.org/whl/cpu torch
    .venv-voices\\Scripts\\pip install transformers scipy uroman
    .venv-voices\\Scripts\\python scripts/make_voices.py .voices hi ta gu es de
    set SPLITSMART_VIDEO_LANG=hi & set SPLITSMART_VOICE_DIR=.voices
    .venv\\Scripts\\python scripts/make_demo_video.py

Models: facebook/mms-tts-{hin,tam,guj,spa,deu} (Meta "Massively Multilingual Speech", openly
published on Hugging Face, CC BY-NC 4.0: fine for this non-commercial demo). Downloaded once.
"""

import json
import sys
import wave
from pathlib import Path

import numpy as np
import torch
from transformers import VitsModel, VitsTokenizer

MODELS = {"hi": "hin", "ta": "tam", "gu": "guj", "es": "spa", "de": "deu"}
TEXTS = json.loads((Path(__file__).with_name("narration_translations.json")).read_text(encoding="utf-8"))


def main() -> None:
    out, langs = Path(sys.argv[1]), sys.argv[2:] or list(MODELS)
    romanizer = None
    for lang in langs:
        name = f"facebook/mms-tts-{MODELS[lang]}"
        tokenizer, model = VitsTokenizer.from_pretrained(name), VitsModel.from_pretrained(name)
        if getattr(tokenizer, "is_uroman", False) and romanizer is None:
            import uroman

            romanizer = uroman.Uroman()
        (out / lang).mkdir(parents=True, exist_ok=True)
        for key, text in TEXTS[lang].items():
            if getattr(tokenizer, "is_uroman", False):
                text = romanizer.romanize_string(text)
            torch.manual_seed(7)  # the same voice on every run
            with torch.no_grad():
                audio = model(**tokenizer(text, return_tensors="pt")).waveform[0].numpy()
            pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
            with wave.open(str(out / lang / f"{key}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(model.config.sampling_rate)
                w.writeframes(pcm.tobytes())
        print(f"{lang}: {len(TEXTS[lang])} lines ({name})")


if __name__ == "__main__":
    main()
