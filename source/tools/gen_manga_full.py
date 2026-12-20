"""漫画 全話（表紙〜まとめの 12 ページ）の絵を、少年漫画カラーの絵柄でローカルの ComfyUI（SDXL）で作る。
デキ太の基準絵 ref.png を先に作り、人物の出るコマは IP-Adapter（顔＋全体）で基準絵に寄せる。
ComfyUI を 127.0.0.1:8188 で起動しておくこと。出力: work/manga_full/<ページ>_<コマ>.png
実行: python tools/gen_manga_full.py [ページ名 ...]
"""
import os
import shutil
import sys
import time

from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_manga_ai as g  # noqa: E402

OUT = os.path.join(g.ROOT, "work", "manga_full")
STYLE = "modern japanese shonen manga panel, full color, clean bold line art, cel shading, vivid colors"
MAN = "a young Japanese man with messy short black hair, dark brown eyes and a friendly face, wearing a (navy blue suit jacket:1.3), white shirt and (plain red necktie:1.15)"
REF = f"character portrait of {MAN}, (solo:1.3), upper body, front view, facing the viewer, calm neutral expression, plain light gray background"
NEG = "text, letters, words, numbers, watermark, signature, logo, speech bubble, caption, blurry, lowres, deformed, extra fingers, bad hands, extra limbs, glasses, eyewear, crowd, multiple people, two people, monochrome, grayscale, red eyes, vest, blue tie, green tie, striped tie, beige jacket, gray jacket, red jacket, open collar, shirt only, no jacket"
DARK = ", glowing screen, bright display, wallpaper on screen, landscape on screen, green screen, icons, windows on screen, screen content, monitor, two laptops"

S = (1152, 896)    # 小さいコマ 500x385
WIDE = (1536, 640)  # 横長のコマ 1020x385
Q = (1344, 704)    # 第 5 話の 4 分割 760x385

# 驚くコマは、案 2（白黒の少年漫画）の間抜けな驚き顔に色を付けて使う。紺のスーツになるよう下塗りしてから描き直させる
SHOCK = f"(vivid full color:1.3), (solo, only one person:1.4), {MAN}, (comical dumbfounded shocked face, white eyes with tiny pupils, jaw dropped, mouth wide open:1.5), sweat drops, gag manga reaction, upper body, centered, yellow and orange radiating lines background"
SHOCK_SRC = os.path.join(g.OUT, "02_manga", "p4.png")
SHOCK_DENOISE = {"ep1a_4": 0.66}  # ほかの話は元の驚き顔に近いまま少しだけ変える
# 表情が基準絵の落ち着いた顔に戻らないよう、寄せ始めを半分過ぎにする
START = 0.5
RELIEF = f"(solo:1.2), {MAN}, sitting at an office desk, (relieved happy smile, eyes closed:1.4), sighing with relief, a laptop and a small black external hard drive on the desk on the left side, the man on the right side of the frame"
HOW = f"(solo:1.2), {MAN}, upper body, (cheerful wide smile:1.4), (raising his index finger:1.2), explaining, standing next to an open laptop, the man on the left side of the frame, plain light green background"
DESK_R = "sitting at an office desk with an open laptop, the man on the right side of the frame"

# (幅, 高さ, 文章, 人物あり, 種, 寄せ始め, 否定に足す語)
P = {
    "cover_0": (1536, 832, f"(solo:1.2), {MAN}, (confident big grin:1.4), (thumbs up:1.3), standing on the right side of the frame behind an office desk with a laptop and a small black external hard drive, bright office, plain wall on the left side, empty space on the left", True),
    "ep1a_0": (*S, f"(solo:1.2), {MAN}, (determined expression:1.3), {DESK_R}, a small black external hard drive connected to the laptop, office room", True),
    "ep1a_1": (*S, f"(solo:1.2), {MAN}, (very happy wide open-mouth smile:1.4), (raising both fists in joy:1.3), {DESK_R}, office room", True),
    "ep1a_2": (*S, "a single open laptop on an office desk, (the laptop is turned off, pitch black blank screen:1.6), dim room, nobody around", False, 2012, None, DARK),
    "ep1a_3": (*S, f"(solo:1.2), {MAN}, (puzzled worried expression, frowning:1.4), sitting in front of a desktop computer monitor, the man on the right side of the frame, analysis lab room", True),
    "ep1a_4": (*WIDE, SHOCK, True, 1004, 0.0, ", brown suit"),
    "ep1b_3": (*S, f"(solo:1.2), {MAN}, (happy wide smile:1.4), sitting in front of a desktop computer monitor, the man on the right side of the frame, analysis lab room", True),
    "ep1b_4": (*S, HOW, True, 1210),
    "ep2a_0": (*S, f"(solo:1.2), {MAN}, sitting at an office desk, (plugging a USB cable from a small black external hard drive into an open laptop:1.3), (determined expression:1.3), the man on the right side of the frame, office room with a window", True, 1010),
    "ep2a_1": (*S, f"(solo:1.2), {MAN}, sitting at a desk writing on a clipboard with a pen, focused, the man on the left side of the frame, a laptop on a separate table in the background", True, 1001),
    "ep2a_2": (*S, "a single open laptop on an office desk, (the laptop display is switched off, dark black glossy screen:1.6), dim quiet room at dusk, a round wall clock, nobody around, no monitors", False, 2022, None, DARK),
    "ep2a_3": (*S, "close-up of a (small black portable external hard drive box:1.3) lying on a desk, (its USB cable unplugged and lying loose:1.3), a small electric spark at the cable end", False, 1003),
    "ep2a_4": (*WIDE, SHOCK, True, 1104, 0.0, ", brown suit"),
    "ep2b_2": (*S, "an open laptop on an office desk in a bright quiet room, the laptop screen is on with a simple blue window, a round wall clock on the wall, nobody around, daytime", False, 2102),
    "ep2b_4": (*S, HOW, True, 1204),
    "ep3a_0": (*S, f"(solo:1.2), {MAN}, (determined expression:1.3), {DESK_R}, using the touchpad, office room", True, 3010),
    "ep3a_1": (*S, f"(solo:1.2), {MAN}, (satisfied smile:1.4), sitting at an office desk, the man on the left side of the frame, an open laptop on the right side of the desk, office room", True, 3011),
    "ep3a_2": (*S, "an open laptop on an office desk, close-up, office room, nobody around", False),
    "ep3a_3": (*S, "extreme close-up of an opened hard disk drive, shiny silver magnetic platter, read write head arm, dramatic lighting", False),
    "ep3a_4": (*WIDE, SHOCK, True, 1304, 0.0, ", brown suit"),
    "ep3b_1": (*S, f"(solo:1.2), {MAN}, (puzzled confused expression, raising one eyebrow:1.4), {DESK_R}, office room", True, 3111),
    "ep3b_2": (*S, f"(solo:1.2), {MAN}, (determined expression:1.3), {DESK_R}, plugging a small black external hard drive into the laptop, office room", True, 3102),
    "ep3b_4": (*S, HOW, True, 1404),
    "ep4a_0": (*S, f"(solo:1.2), {MAN}, (determined expression:1.3), {DESK_R}, looking at the laptop, company office", True, 4010),
    "ep4a_1": (*S, f"(solo:1.2), {MAN}, (very happy wide open-mouth smile:1.4), (thumbs up:1.3), {DESK_R}, company office", True, 4001),
    "ep4a_2": (*S, f"(solo:1.2), {MAN}, (puzzled confused expression:1.4), (scratching his head:1.2), sitting in front of a desktop computer monitor, the man on the right side of the frame, analysis lab room", True, 4002),
    "ep4a_3": (*S, "an open desktop computer tower case with the side panel removed, two hard disk drives mounted inside, cables, under an office desk", False, 4003),
    "ep4a_4": (*WIDE, SHOCK, True, 1404, 0.0, ", brown suit"),
    "ep4b_0": (*S, f"(solo:1.2), {MAN}, (puzzled confused expression, frowning:1.4), leaning toward the laptop, {DESK_R}, company office", True, 4100),
    "ep4b_2": (*S, f"(solo:1.2), {MAN}, (determined expression:1.3), pointing at two small black external hard drives on the desk, sitting at an office desk, the man on the right side of the frame, company office", True, 4112),
    "ep4b_4": (*S, HOW, True, 1510),
    "ep5a_0": (*Q, f"(solo:1.2), {MAN}, (troubled worried expression:1.4), looking down, sitting at an office desk with an open laptop on the left side, the man on the right side of the frame, office room", True, 5000),
    "ep5a_1": (*Q, f"(solo:1.2), {MAN}, (puzzled confused expression:1.4), holding a green computer RAM memory module in his hand, sitting at an office desk, the man on the right side of the frame, office room", True, 5001),
    "ep5a_2": (*Q, f"(solo:1.2), {MAN}, (troubled worried expression:1.4), looking down at a small black external hard drive on the desk on the left side, the man on the right side of the frame, office room", True, 5002),
    "ep5a_3": (*Q, f"(solo:1.2), {MAN}, (puzzled confused expression:1.4), holding up a small USB flash drive, sitting at an office desk, the man on the right side of the frame, office room", True, 5003),
    "ep5b_0": (*Q, f"(solo:1.2), {MAN}, (happy confident smile:1.4), sitting at an office desk with an open laptop on the left side, the man on the right side of the frame, bright office, light green walls", True, 5110),
    "ep5b_1": (*Q, f"(solo:1.2), {MAN}, (happy wide smile:1.4), (thumbs up:1.3), sitting at an office desk with an open laptop on the left side, the man on the right side of the frame, bright office, light green walls", True, 5101),
    "ep5b_2": (*Q, f"(solo:1.2), {MAN}, (relieved smile:1.4), sitting at an office desk with an open laptop on the left side, the man on the right side of the frame, bright office, light green walls", True, 5112),
    "ep5b_3": (*Q, f"(solo:1.2), {MAN}, (cheerful wide smile:1.4), waving one hand, sitting at an office desk with an open laptop on the left side, the man on the right side of the frame, bright office, light green walls", True, 5113),
    "summary_0": (832, 1216, f"(solo:1.2), {MAN}, full body, standing in a bright office, (confident warm smile:1.4), hands on hips", True, 6010),
}
# 完了を声で知らせるコマは話ごとに少し変える
for k, seed in (("ep1b_2", 7001), ("ep2b_3", 7002), ("ep3b_3", 7003), ("ep4b_3", 7004)):
    P[k] = (*S, RELIEF, True, seed)


def img2img(name, denoise):
    orig = g.workflow

    def wf(*a):
        w = orig(*a)
        w["20"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        w["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["4", 2]}}
        w["3"]["inputs"]["latent_image"] = ["21", 0]
        w["3"]["inputs"]["denoise"] = denoise
        return w
    return orig, wf


def main():
    g.wait_server()
    only = set(sys.argv[1:])
    os.makedirs(OUT, exist_ok=True)
    ref = os.path.join(OUT, "ref.png")
    if not os.path.exists(ref):
        g.NEG = NEG
        shutil.copyfile(g.generate(896, 1152, f"{STYLE}, {REF}", 506, "manga_full_ref"), ref)
        print("ref", flush=True)
    shutil.copyfile(ref, os.path.join(g.COMFY, "input", "manga_ref_full.png"))
    ImageOps.colorize(Image.open(SHOCK_SRC).convert("L"), black="#0a1030", mid="#34477e", white="#ffe9d6",
                      blackpoint=0, midpoint=110, whitepoint=235).save(os.path.join(g.COMFY, "input", "manga_shock_tint.png"))
    for n, (key, v) in enumerate(P.items()):
        if only and key not in only and key.split("_")[0] not in only:
            continue
        dst = os.path.join(OUT, key + ".png")
        if os.path.exists(dst):
            continue
        w, h, scene, man = v[:4]
        seed = v[4] if len(v) > 4 and v[4] else 8000 + n
        start = v[5] if len(v) > 5 and v[5] is not None else START
        g.NEG = NEG + (v[6] if len(v) > 6 else "")
        t = time.time()
        orig, wf = img2img("manga_shock_tint.png", SHOCK_DENOISE.get(key, 0.58))
        if scene == SHOCK:
            g.workflow = wf
        try:
            src = g.generate(w, h, f"{STYLE}, {scene}", seed, "manga_full_" + key, "manga_ref_full.png" if man else None, start)
        finally:
            g.workflow = orig
        shutil.copyfile(src, dst)
        print(f"{key} {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
