"""第 3 話の 1・2 コマ目を「夜 8 時・本日 6 台目・疲れ気味」に描き直す。
元の絵の色を夜に寄せてから軽く描き直してなじませ、最後に顔だけを疲れた表情に描き直す。
ComfyUI を 127.0.0.1:8188 で起動しておくこと。出力: work/manga_usbfix/ep3/<コマ>_<種>.png
実行: python tools/gen_manga_ep3_night.py [--grade-only]
"""
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_manga_ai as g  # noqa: E402
import gen_manga_full as f  # noqa: E402

OUT = os.path.join(g.ROOT, "work", "manga_usbfix", "ep3")
SRC = os.path.join(g.ROOT, "work", "manga_full")
NIGHT = "(night time, pitch dark navy blue night sky outside the window:1.4), dim office lit by a warm desk lamp"
TIRED = "(exhausted tired face, droopy half-closed sleepy eyes, dark circles under the eyes, weary expression:1.45)"
# (元の絵, 顔の範囲, 場面, 種)
P = {
    "ep3_ext_hdd_start": ((630, 70, 880, 330), "sitting at an office desk typing on a keyboard in front of a desktop monitor, "
                          "a small black external hard drive connected with a cable on the desk", (3201, 3202, 3203)),
    "ep2a_1": ((440, 60, 680, 360), "sitting at a desk writing documents with a pen, an open notebook and stacks of papers, a desk lamp", (3211, 3212, 3213)),
}
NEG = f.NEG + ", daylight, blue sky, clouds, sunshine, bright window, smiling, energetic, determined, angry"


def grade(im: Image.Image) -> Image.Image:
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    lum = a.mean(axis=2)
    sky = (a[..., 2] > a[..., 0] + 25) & (lum > 150)
    sky = np.asarray(Image.fromarray((sky * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4))) / 255.0
    night = a * np.array([0.55, 0.60, 0.80])
    navy = np.array([22, 30, 62], np.float32)
    out = night * (1 - sky[..., None]) + navy * sky[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def wf(w, h, pos, seed, prefix, image, denoise, mask=None):
    d = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": g.CKPT}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "20": {"class_type": "LoadImage", "inputs": {"image": image}},
        "21": {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["4", 2]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 30, "cfg": 6.5, "sampler_name": "dpmpp_2m", "scheduler": "karras",
                                                   "denoise": denoise, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["21", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }
    if mask:
        d["22"] = {"class_type": "LoadImageMask", "inputs": {"image": mask, "channel": "red"}}
        d["23"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["21", 0], "mask": ["22", 0]}}
        d["3"]["inputs"]["latent_image"] = ["23", 0]
    return d


def run(d):
    orig = g.workflow
    g.workflow = lambda *a: d
    try:
        return g.generate(0, 0, "", 0, "")
    finally:
        g.workflow = orig


def main():
    os.makedirs(OUT, exist_ok=True)
    inp = os.path.join(g.COMFY, "input")
    for key, (face, scene, seeds) in P.items():
        im = Image.open(os.path.join(SRC, key + ".png")).convert("RGB")
        w, h = im.size
        graded = grade(im)
        graded.save(os.path.join(OUT, f"{key}_graded.png"))
        if "--grade-only" in sys.argv:
            continue
        g.wait_server()
        graded.save(os.path.join(inp, f"ep3n_{key}.png"))
        m = Image.new("RGB", (w, h), "black")
        ImageDraw.Draw(m).ellipse(face, fill="white")
        m.filter(ImageFilter.GaussianBlur(12)).save(os.path.join(inp, f"ep3n_{key}_mask.png"))
        for seed in seeds:
            dst = os.path.join(OUT, f"{key}_{seed}.png")
            if os.path.exists(dst):
                continue
            pos = f"{f.STYLE}, (solo:1.2), {f.MAN}, {scene}, {NIGHT}"
            step1 = run(wf(w, h, pos, seed, "ep3n1_" + key, f"ep3n_{key}.png", 0.40))
            shutil.copyfile(step1, os.path.join(inp, f"ep3n1_{key}.png"))
            step2 = run(wf(w, h, f"{pos}, {TIRED}", seed + 50, "ep3n2_" + key, f"ep3n1_{key}.png", 0.62, f"ep3n_{key}_mask.png"))
            shutil.copyfile(step2, dst)
            print(key, seed, flush=True)


if __name__ == "__main__":
    main()
