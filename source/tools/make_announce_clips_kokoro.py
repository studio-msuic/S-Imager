"""assets/announce/sentences.json の決まった文を Kokoro-82M（Apache-2.0）で WAV にする。

Kokoro は S-Imager の venv ではなく専用の環境で動かす:
    %USERPROFILE%\\kokoro-tts\\venv\\Scripts\\python.exe tools\\make_announce_clips_kokoro.py --compare
    %USERPROFILE%\\kokoro-tts\\venv\\Scripts\\python.exe tools\\make_announce_clips_kokoro.py --en af_heart --ja jf_alpha
"""
import argparse
import json
import os

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENTENCES = os.path.join(ROOT, "assets", "announce", "sentences.json")
MODELS = os.path.join(os.environ["USERPROFILE"], "kokoro-tts", "models")
KEYS = ("done", "warn", "fail", "cancel", "incomplete")
EN_COMPARE = ("af_heart", "af_bella", "af_nicole", "bf_emma")
JA_COMPARE = ("jf_alpha",)


def engine():
    from kokoro_onnx import Kokoro
    return Kokoro(os.path.join(MODELS, "kokoro-v1.0.onnx"), os.path.join(MODELS, "voices-v1.0.bin"))


def synth(k, text, voice, lang, speed):
    if lang == "ja":
        from misaki import ja
        phonemes, _ = ja.JAG2P()(text)
        samples, sr = k.create(phonemes, voice=voice, speed=speed, lang="j", is_phonemes=True)
    else:
        samples, sr = k.create(text, voice=voice, speed=speed, lang="en-us" if voice[0] == "a" else "en-gb")
    pad = np.zeros(int(sr * 0.15), dtype=samples.dtype)
    return np.concatenate([pad, samples, pad]), sr


def write(path, samples, sr):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, samples, sr, subtype="PCM_16")
    print(f"{os.path.relpath(path, ROOT)}  {len(samples) / sr:.2f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", action="store_true", help="「完了」の文を候補の声で work\\sample_announce\\compare_kokoro へ")
    ap.add_argument("--en", default="af_heart")
    ap.add_argument("--ja", default="jf_alpha")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--out", default=os.path.join(ROOT, "assets", "announce"))
    a = ap.parse_args()
    with open(SENTENCES, encoding="utf-8") as f:
        s = json.load(f)
    k = engine()
    if a.compare:
        out = os.path.join(ROOT, "work", "sample_announce", "compare_kokoro")
        for v in EN_COMPARE:
            write(os.path.join(out, f"en_{v}.wav"), *synth(k, s["en"]["done_name"].replace("{name}", "CASE001_HDD01.E01"), v, "en", a.speed))
        for v in JA_COMPARE:
            write(os.path.join(out, f"ja_{v}.wav"), *synth(k, s["ja"]["done"], v, "ja", a.speed))
            write(os.path.join(out, f"ja_{v}_warn.wav"), *synth(k, s["ja"]["warn"], v, "ja", a.speed))
        return
    for lang, voice in (("en", a.en), ("ja", a.ja)):
        for key in KEYS:
            write(os.path.join(a.out, f"{lang}_{key}.wav"), *synth(k, s[lang][key], voice, lang, a.speed))


if __name__ == "__main__":
    main()
