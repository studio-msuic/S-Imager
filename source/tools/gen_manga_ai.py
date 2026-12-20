"""第 2 話の落とし穴ページ（5 コマ）の絵を、ローカルの ComfyUI（SDXL）で絵柄ごとに作る。
絵柄ごとにまずデキ太の基準絵 ref.png を作り、人物の出るコマは IP-Adapter（顔＋全体）で基準絵に寄せて同じ人物にする。
ComfyUI を 127.0.0.1:8188 で起動しておくこと。出力: work/manga_ai/<絵柄>/ref.png, p<コマ>.png
実行: python tools/gen_manga_ai.py [絵柄の番号 ...]
"""
import json
import os
import shutil
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "work", "manga_ai")
COMFY = os.environ.get("COMFY_DIR", os.path.expanduser(r"~\comfyui\ComfyUI_windows_portable\ComfyUI"))
API = "http://127.0.0.1:8188"
CKPT = "sd_xl_base_1.0.safetensors"

MAN = "a young Japanese man with short black hair, wearing a navy suit, white shirt and red tie"
REF = f"character portrait of {MAN}, (solo:1.3), upper body, front view, facing the viewer, calm neutral expression, plain light gray background"
PANELS = [
    (1152, 896, f"(solo:1.2), {MAN}, sitting at an office desk, plugging a USB cable from an external hard drive into a laptop, determined expression, the man on the right side of the frame, office room with a window"),
    (1152, 896, f"(solo:1.2), {MAN}, sitting at a desk writing on a clipboard with a pen, focused, the man on the left side of the frame, a laptop on a separate table in the background"),
    (1152, 896, "an open laptop on an office desk, (the laptop display is switched off, dark black glossy screen:1.6), dim quiet room at dusk, a round wall clock, nobody around, no monitors"),
    (1152, 896, "close-up of a (small black portable external hard drive box:1.3) lying on a desk, (its USB cable unplugged and lying loose:1.3), a small electric spark at the cable end"),
    (1536, 640, f"(solo, only one person:1.4), {MAN}, (very shocked surprised expression, eyes wide open, mouth wide open:1.5), sweat drop, upper body, centered, dramatic radiating lines in the background"),
]
STYLES = [
    ("01_gekiga", "劇画", "gekiga style manga panel, heavy black ink, realistic proportions, dramatic shadows, crosshatching, black and white"),
    ("02_manga", "少年漫画", "modern japanese manga panel, clean line art, screentone shading, black and white"),
    ("03_anime", "アニメ塗り", "anime style illustration, cel shading, vibrant colors, clean lineart"),
    ("04_watercolor", "水彩", "watercolor illustration, soft color washes, light pencil lines, paper texture"),
    ("05_comic", "アメコミ", "american comic book art, bold ink outlines, halftone dots, vivid flat colors"),
    ("06_pencil", "鉛筆スケッチ", "graphite pencil sketch, hand drawn, rough strokes, shading on white paper"),
    ("07_realistic", "リアル寄り", "semi-realistic digital painting, cinematic lighting, detailed, natural colors"),
    ("08_picturebook", "絵本", "children's picture book illustration, crayon and colored pencil, warm colors, simple shapes"),
    ("09_3d", "3D CG", "3D cartoon render, stylized characters, soft studio lighting, smooth materials"),
    ("10_flat", "フラット", "flat vector illustration, minimal shapes, solid colors, no outlines, infographic style"),
]
HAS_MAN = {0, 1, 4}
# 画面が点いたままになった絵柄は種を変えた
SEED = {(k, 2): 2002 for k in ("01_gekiga", "02_manga", "03_anime", "05_comic", "08_picturebook")}
# 絵本のディスクが光ディスク入りの箱になったので種を変えた
SEED[("08_picturebook", 3)] = 4003
FACE_W = float(os.environ.get("FACE_W", "0.8"))
BODY_W = float(os.environ.get("BODY_W", "0.2"))
# 最初から寄せると構図と表情まで基準絵に引っ張られるので、4 割進んでから寄せる
START_AT = float(os.environ.get("START_AT", "0.4"))
W_TYPE = os.environ.get("W_TYPE", "linear")
# 驚くコマは表情が基準絵の落ち着いた顔に戻るので、さらに遅らせる
PANEL_START = {4: 0.55}
NEG = "text, letters, words, numbers, watermark, signature, logo, speech bubble, caption, blurry, lowres, deformed, extra fingers, bad hands, extra limbs, glasses, eyewear, crowd, multiple people, two people, glowing screen, bright display, wallpaper on screen, landscape on screen"


def workflow(w, h, pos, seed, prefix, ref=None, start_at=START_AT):
    model = ["4", 0]
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 30, "cfg": 6.5, "sampler_name": "dpmpp_2m", "scheduler": "karras",
                                                   "denoise": 1.0, "model": model, "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }
    if ref:
        ipa = {"weight_type": W_TYPE, "combine_embeds": "concat", "start_at": start_at, "end_at": 1.0, "embeds_scaling": "V only", "clip_vision": ["12", 0]}
        wf.update({
            "10": {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "ip-adapter-plus-face_sdxl_vit-h.safetensors"}},
            "11": {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}},
            "12": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"}},
            "13": {"class_type": "LoadImage", "inputs": {"image": ref}},
            "14": {"class_type": "PrepImageForClipVision", "inputs": {"image": ["13", 0], "interpolation": "LANCZOS", "crop_position": "top", "sharpening": 0.0}},
            "15": {"class_type": "PrepImageForClipVision", "inputs": {"image": ["13", 0], "interpolation": "LANCZOS", "crop_position": "pad", "sharpening": 0.0}},
            "16": {"class_type": "IPAdapterAdvanced", "inputs": {"model": ["4", 0], "ipadapter": ["10", 0], "image": ["14", 0], "weight": FACE_W, **ipa}},
            "17": {"class_type": "IPAdapterAdvanced", "inputs": {"model": ["16", 0], "ipadapter": ["11", 0], "image": ["15", 0], "weight": BODY_W, **ipa}},
        })
        wf["3"]["inputs"]["model"] = ["17", 0]
    return wf


def call(path, data=None):
    req = urllib.request.Request(API + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def generate(w, h, pos, seed, prefix, ref=None, start_at=START_AT):
    pid = call("/prompt", {"prompt": workflow(w, h, pos, seed, prefix, ref, start_at)})["prompt_id"]
    while True:
        time.sleep(2)
        hist = call("/history/" + pid)
        if pid in hist:
            st = hist[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st.get("messages"), ensure_ascii=False)[:500])
            for node in hist[pid]["outputs"].values():
                for im in node.get("images", []):
                    return os.path.join(COMFY, "output", im.get("subfolder", ""), im["filename"])


def wait_server(limit=300):
    end = time.time() + limit
    while True:
        try:
            call("/system_stats")
            return
        except OSError:
            if time.time() > end:
                raise
            time.sleep(3)


def main():
    wait_server()
    only = set(sys.argv[1:])
    for key, name, style in STYLES:
        if only and key[:2] not in only:
            continue
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        ref = os.path.join(d, "ref.png")
        if not os.path.exists(ref):
            shutil.copyfile(generate(896, 1152, f"{style}, {REF}", 500, f"manga_{key}_ref"), ref)
            print(f"{key} ref", flush=True)
        ref_name = f"manga_ref_{key}.png"
        shutil.copyfile(ref, os.path.join(COMFY, "input", ref_name))
        for i, (w, h, scene) in enumerate(PANELS):
            dst = os.path.join(d, f"p{i}.png")
            if os.path.exists(dst):
                continue
            t = time.time()
            src = generate(w, h, f"{style}, {scene}", SEED.get((key, i), 1000 + i), f"manga_{key}_p{i}", ref_name if i in HAS_MAN else None, PANEL_START.get(i, START_AT))
            shutil.copyfile(src, dst)
            print(f"{key} p{i} {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
