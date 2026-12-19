#!/usr/bin/env python3
"""Voiceover for @galaxy.whatif with Kokoro (open source, runs on the server, free).

Usage:
  $SPACE_PY $SPACE_SCRIPTS/space_voice.py --text script.txt --out voice.wav [--voice af_heart] [--speed 0.95]

Writes:
  voice.wav            24 kHz mono voiceover
  voice.captions.json  [{"start": s, "end": s, "text": "3-4 words"}, ...] timed per sentence,
                       split evenly inside each sentence (good enough for burned-in captions)

Each sentence is generated on its own so sentence timings are exact; a short pause goes between them.
Lines starting with '#' and [S1]-style source tags are removed before speaking.
"""
import argparse, json, os, re, sys

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

MODELS = os.environ.get("KOKORO_DIR", "/opt/data/space-shared/models")


def clean(text: str) -> str:
    lines = [l for l in text.splitlines() if not l.strip().startswith("#")]
    t = " ".join(lines)
    t = re.sub(r"\[S\d+\]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def sentences(t: str):
    parts = re.split(r"(?<=[.!?…])\s+", t)
    return [p.strip() for p in parts if p.strip()]


def chunk_words(sent: str, start: float, end: float, n: int = 4):
    words = sent.split()
    groups = [words[i:i + n] for i in range(0, len(words), n)] or [[sent]]
    total = sum(len(" ".join(g)) for g in groups) or 1
    out, t = [], start
    for g in groups:
        txt = " ".join(g)
        d = (end - start) * len(txt) / total
        out.append({"start": round(t, 3), "end": round(t + d, 3), "text": txt})
        t += d
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True, help="text file with the script")
    ap.add_argument("--out", required=True, help="output .wav")
    ap.add_argument("--voice", default=os.environ.get("SPACE_VOICE", "af_heart"))
    ap.add_argument("--speed", type=float, default=float(os.environ.get("SPACE_VOICE_SPEED", "0.95")))
    ap.add_argument("--gap", type=float, default=0.18, help="pause between sentences, seconds")
    ap.add_argument("--words", type=int, help="words per caption (default from style/edit-style.json or 4)")
    a = ap.parse_args()

    if a.words is None:
        sf_ = os.path.join(os.environ.get("SPACE_SHARED", "/opt/data/space-shared"), "style", "edit-style.json")
        try:
            a.words = int(json.load(open(sf_)).get("caption_words", 4))
        except (OSError, ValueError):
            a.words = 4
    text = clean(open(a.text, encoding="utf-8").read())
    if not text:
        sys.exit("empty script")
    lang = "en-gb" if a.voice.startswith("b") else "en-us"
    k = Kokoro(os.path.join(MODELS, "kokoro-v1.0.int8.onnx"), os.path.join(MODELS, "voices-v1.0.bin"))

    audio, caps, t, sr = [], [], 0.0, 24000
    for s in sentences(text):
        samples, sr = k.create(s, voice=a.voice, speed=a.speed, lang=lang)
        dur = len(samples) / sr
        caps += chunk_words(s, t, t + dur, max(1, a.words))
        audio.append(samples)
        gap = np.zeros(int(a.gap * sr), dtype=samples.dtype)
        audio.append(gap)
        t += dur + a.gap

    wav = np.concatenate(audio)
    sf.write(a.out, wav, sr)
    cap_path = os.path.splitext(a.out)[0] + ".captions.json"
    json.dump(caps, open(cap_path, "w"), indent=1)
    print(json.dumps({"voice": a.out, "captions": cap_path, "seconds": round(len(wav) / sr, 2),
                      "voice_id": a.voice, "speed": a.speed}))


if __name__ == "__main__":
    main()
