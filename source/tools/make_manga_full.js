// 漫画 全話を、画像生成 AI（tools/gen_manga_full.py）の絵で組む。セリフ・ト書き・画面の文字は PowerPoint の文字のまま。
// 実行: NODE_PATH=<npm root -g> node tools/make_manga_full.js <出力.pptx> color [present]
// present を付けると、失敗のページ（各話の 1 ページ目）を 1 コマ 1 枚のスライドにする（プレゼン用）
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const sharp = require("sharp");
const M = require("./make_manga.js");

const OUT = path.resolve(process.argv[2]);
const PRESENT = process.argv[4] === "present";
const SPLIT = new Set(["ep1a", "ep2a", "ep3a", "ep4a", "ep5a"]);
// 1 コマを大きく出すときは、絵を生成した大きさのまま使う
const RES = PRESENT ? 2.3 : 2;
const DIR = path.join(__dirname, "..", "work", "manga_full");
const ORDER = ["cover", "ep1a", "ep1b", "ep2a", "ep2b", "ep3a", "ep3b", "ep4a", "ep4b", "ep5a", "ep5b", "summary"];
// 同じ場面は同じ絵を使う
const SAME = { ep1b_0: "ep1a_0", ep2b_0: "ep2a_0", ep2b_1: "ep2a_1", ep3b_0: "ep3a_0", ep2a_4: "ep1a_4", ep3a_4: "ep1a_4", ep4a_4: "ep1a_4" };
const HOW = { ep1b: 4, ep2b: 4, ep3b: 4, ep4b: 4 };
// 人物が吹き出し・文字の側に寄った絵は左右反転して使う
const FLIP = new Set(["ep2a_4", "ep4a_4", "ep1a_3", "ep4a_2"]);

const cache = {};
async function pic(key, w, h, blur) {
  const k = `${key}_${w}_${h}_${blur || 0}`;
  if (!cache[k]) {
    let s = sharp(path.join(DIR, (SAME[key] || key) + ".png"));
    if (FLIP.has(key) || FLIP.has(SAME[key])) s = s.flop();
    s = s.resize(Math.round(w * RES), Math.round(h * RES), { fit: "cover" });
    if (blur) s = s.blur(blur).modulate({ brightness: 0.8 });
    cache[k] = "data:image/jpeg;base64," + (await s.jpeg({ quality: 88 }).toBuffer()).toString("base64");
  }
  return cache[k];
}
const has = (key) => fs.existsSync(path.join(DIR, (SAME[key] || key) + ".png"));

// 画面のアップ（コマの中の小さなコマ）。返り値は画面の位置（コマ内の座標）
function inset(pg, i, x, y, w, state, mon) {
  const p = pg.rects[i], h = Math.round(w * 0.62), X = p.x + x, Y = p.y + y;
  pg.over.push(`<rect x="${X}" y="${Y}" width="${w}" height="${h}" fill="#222" stroke="#fff" stroke-width="7"/><rect x="${X}" y="${Y}" width="${w}" height="${h}" fill="none" stroke="#000" stroke-width="3.5"/>` +
    M.screenArt(X + 8, Y + 8, w - 16, h - 16, state));
  return { x: x + 8, y: y + 8, w: w - 16, h: h - 16 };
}
// 物のアップ（白地の小さなコマ）
function closeup(pg, i, x, y, w, h, fn) {
  const p = pg.rects[i], X = p.x + x, Y = p.y + y;
  pg.over.push(`<rect x="${X}" y="${Y}" width="${w}" height="${h}" fill="#fff" stroke="#000" stroke-width="3.5"/>` + fn(X, Y));
}
// 一覧の行に文字を置く（screenArt の rows と同じ割り付け）
function rowText(pg, i, scr, row, text, size) {
  const rh = scr.h * 0.17, rx0 = scr.x + scr.w * 0.06, rw = scr.w * 0.88;
  const p = pg.rects[i];
  pg.txt.push({ x: p.x + rx0 + rw * 0.04 + rh * 0.9, y: p.y + scr.y + scr.h * (0.24 + row * 0.22), w: rw * 0.8, h: rh, text, size: size || 10, color: "1E5BD8", bold: true, name: "画面の文字" });
}
function moveBub(pg, n, i, o) {
  const p = pg.rects[i], b = pg.bub[n];
  for (const [k, v] of Object.entries(o)) b[k] = (k === "cx" || k === "tx" ? p.x : k === "cy" || k === "ty" ? p.y : 0) + v;
}
function moveSe(pg, i, text, x, y) {
  const p = pg.rects[i], e = pg.se.find((v) => v.text === text && v.x >= p.x && v.x < p.x + p.w && v.y >= p.y && v.y < p.y + p.h);
  Object.assign(e, { x: p.x + x, y: p.y + y });
}
// 知らせの枠（callout）と中の文字を下へ移す
function moveCallout(pg, n, i, name, x, y, w, h, col, tail) {
  const p = pg.rects[i];
  pg.over[n] = M.callout(p.x + x, p.y + y, w, h, col, p.x + tail);
  Object.assign(pg.txt.find((t) => t.name === name), { x: p.x + x, y: p.y + y });
}
function ep2Fix(pg) {
  moveBub(pg, 0, 0, { cx: 110, cy: 140, rx: 62, ry: 82, tx: 240, ty: 140 });
  moveBub(pg, 1, 1, { cx: 420, cy: 130, rx: 68, ry: 100, tx: 300, ty: 150 });
}
function ep3Fix(pg) {
  moveBub(pg, 0, 0, { cx: 200, cy: 140, rx: 60, ry: 92, tx: 330, ty: 130 });
}
const bg = (p, fill) => `<rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" fill="${fill}"/>`;

// ページごとの手直し（吹き出しの位置・画面のアップ）
const FIX = {
  cover(pg) {
    const p = pg.rects[0];
    pg.art[0] = bg(p, "#F3E8D6");
    pg.imgBox[0] = { x: 700, y: 0, w: p.w - 700, h: p.h };
    pg.over.push(`<rect x="${p.x + 50}" y="${p.y + 55}" width="880" height="235" rx="16" fill="#fff" opacity="0.85"/>`);
  },
  ep1a(pg) {
    moveBub(pg, 0, 0, { cx: 385, cy: 120, rx: 108, ry: 58, tx: 290, ty: 150 });
    inset(pg, 0, 20, 245, 190, "lock");
    inset(pg, 1, 300, 250, 180, "done");
    moveSe(pg, 1, "ピッ", 40, 320);
    moveBub(pg, 2, 3, { cx: 150, cy: 125, rx: 55, ry: 78, tx: 260, ty: 130 });
    inset(pg, 3, 20, 235, 200, "encrypted");
    inset(pg, 4, 25, 250, 190, "encrypted");
  },
  ep1b(pg) {
    moveCallout(pg, 0, 0, "知らせ", 20, 225, 310, 60, "#B26A00", 170);
    inset(pg, 3, 20, 60, 220, "readable");
  },
  ep2a(pg) {
    ep2Fix(pg);
    inset(pg, 4, 25, 250, 190, "stopped");
  },
  ep2b(pg) {
    ep2Fix(pg);
    inset(pg, 2, 20, 60, 220, "sprogress");
  },
  ep3a(pg) {
    ep3Fix(pg);
    moveBub(pg, 1, 1, { cx: 130, cy: 150, rx: 55, ry: 80, tx: 250, ty: 140 });
    pg.txt = pg.txt.filter((t) => t.name !== "画面の文字");
    rowText(pg, 0, inset(pg, 0, 20, 235, 210, "folder"), 1, "デスクトップ");
    inset(pg, 2, 25, 60, 240, "desktopfile");
    const r = pg.rects[2];
    pg.over.push(M.hdd(r.x + 345, r.y + 130, 120, 150, true) + `<text x="${r.x + 405}" y="${r.y + 230}" font-family="Arial" font-weight="bold" font-size="40" text-anchor="middle" fill="#fff">C:</text>` +
      M.arrowLine(r.x + 250, r.y + 130, r.x + 335, r.y + 180, M.RED, 6));
    inset(pg, 4, 25, 250, 190, "progress");
  },
  ep3b(pg) {
    ep3Fix(pg);
    moveCallout(pg, 0, 1, "止める表示", 20, 225, 300, 60, "#C62828", 165);
    moveSe(pg, 1, "ピタッ", 360, 300);
    moveBub(pg, 1, 2, { cx: 110, cy: 130, rx: 58, ry: 85, tx: 210, ty: 130 });
    pg.txt = pg.txt.filter((t) => t.name !== "画面の文字");
    rowText(pg, 0, inset(pg, 0, 20, 235, 210, "folder"), 1, "デスクトップ");
    rowText(pg, 2, inset(pg, 2, 20, 235, 210, "folder2"), 2, "外付けディスク");
  },
  ep4a(pg) {
    moveBub(pg, 0, 0, { cx: 440, cy: 120, rx: 52, ry: 84, tx: 340, ty: 150 });
    inset(pg, 0, 20, 60, 200, "list2");
    moveBub(pg, 2, 2, { cx: 250, cy: 120, rx: 55, ry: 88, tx: 370, ty: 140 });
    inset(pg, 2, 20, 235, 220, "drives");
    inset(pg, 4, 25, 250, 190, "list2");
  },
  ep4b(pg) {
    moveBub(pg, 0, 0, { cx: 430, cy: 110, rx: 58, ry: 84, tx: 330, ty: 150 });
    moveBub(pg, 1, 2, { cx: 430, cy: 110, rx: 55, ry: 84, tx: 330, ty: 150 });
    inset(pg, 0, 20, 60, 200, "list3");
  },
  ep5a(pg) {
    [0, 1, 2].forEach((i) => moveBub(pg, i, i, { cx: 190, cy: 125, rx: 160, ry: 60, tx: 420, ty: 150 }));
    inset(pg, 0, 20, 205, 230, "lock");
    closeup(pg, 1, 20, 205, 240, 150, (X, Y) => M.ram(X + 25, Y + 85, 190, false) + M.keyIcon(X + 120, Y + 45, 1.3, M.K.key, 1));
    closeup(pg, 2, 20, 205, 240, 150, (X, Y) => M.hdd(X + 45, Y + 15, 90, 120, false) + M.bolt(X + 170, Y + 30, 1.3));
    closeup(pg, 3, 20, 205, 240, 150, (X, Y) => M.usbStick(X + 25, Y + 50, 150));
  },
};

async function build() {
  const deck = new PptxGenJS();
  deck.layout = "LAYOUT_WIDE";
  deck.theme = { headFontFace: "BIZ UDPゴシック", bodyFontFace: "BIZ UDPゴシック" };
  deck.title = PRESENT ? "S-Imager 漫画 全 5 話（プレゼン用）" : "S-Imager 漫画 全 5 話";
  for (let n = 0; n < ORDER.length; n++) {
    const name = ORDER[n], pg = M.pages[name]();
    pg.img = [];
    pg.imgBox = [];
    for (let i = 0; i < pg.rects.length; i++) {
      const key = `${name}_${i}`, r = pg.rects[i];
      if (HOW[name] === i) {
        pg.art[i] = bg(r, M.GBG);
        pg.imgBox[i] = { x: 0, y: 0, w: 480, h: r.h };
        pg.img[i] = await pic(key, 480, r.h);
      } else if (name === "summary") {
        pg.art[i] = bg(r, "#FFFFFF") + [0, 1, 2, 3, 4].map((k) => `<rect x="${r.x + 520}" y="${r.y + 25 + k * 112}" width="990" height="96" rx="12" fill="#fff" stroke="#000" stroke-width="2.5"/>` +
          M.arrowLine(r.x + 1030, r.y + 73 + k * 112, r.x + 1075, r.y + 73 + k * 112, M.GREEN, 5)).join("");
        pg.imgBox[i] = { x: 0, y: 0, w: 500, h: r.h };
        pg.img[i] = await pic(key, 500, r.h);
      } else if (has(key)) {
        pg.img[i] = await pic(key, r.w, r.h);
      } else {
        // 画面だけのコマ: 机の絵をぼかして背景にし、その上に画面を描く
        const X = (v) => r.x + v, Y = (v) => r.y + v;
        const scr = name === "ep4b" ? M.laptop(X(40), Y(45), 420, "list3t") : M.laptop(X(110), Y(120), 280, "sprogress");
        pg.art[i] = `<image xlink:href="${await pic("ep2b_2", r.w, r.h, 6)}" x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" preserveAspectRatio="xMidYMid slice"/>` + scr;
      }
    }
    if (FIX[name]) FIX[name](pg);
    if (name === "cover") pg.notes += " 絵はローカルの画像生成 AI（Stable Diffusion XL base 1.0、CreativeML Open RAIL++-M）で作り、デキ太は基準絵に IP-Adapter（Apache-2.0）で寄せて同じ人物にしています。セリフ・ト書きは PowerPoint の文字です。";
    if (PRESENT && SPLIT.has(name)) for (let i = 0; i < pg.rects.length; i++) await M.addPage(pg, n + 1, deck, null, i);
    else await M.addPage(pg, n + 1, deck);
  }
  await deck.writeFile({ fileName: OUT });
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT), { createFolders: false });
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(OUT);
}

build().catch((e) => { console.error(e); process.exit(1); });
