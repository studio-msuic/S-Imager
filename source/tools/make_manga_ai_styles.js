// 画像生成 AI（tools/gen_manga_ai.py）で作った絵をコマにはめ、セリフを載せて絵柄ごとに 1 枚ずつ並べる。
// 実行: NODE_PATH=<npm root -g> node tools/make_manga_ai_styles.js <出力.pptx>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const sharp = require("sharp");
const M = require("./make_manga.js");

const OUT = path.resolve(process.argv[2]);
const DIR = path.join(__dirname, "..", "work", "manga_ai");
const NAMES = { "01_gekiga": "劇画", "02_manga": "少年漫画", "03_anime": "アニメ塗り", "04_watercolor": "水彩", "05_comic": "アメコミ",
  "06_pencil": "鉛筆スケッチ", "07_realistic": "リアル寄り", "08_picturebook": "絵本", "09_3d": "3D CG", "10_flat": "フラット" };

async function build() {
  const deck = new PptxGenJS();
  deck.layout = "LAYOUT_WIDE";
  deck.theme = { headFontFace: "BIZ UDPゴシック", bodyFontFace: "BIZ UDPゴシック" };
  deck.title = "S-Imager 漫画 絵柄 10 案（画像生成）";
  const keys = Object.keys(NAMES).filter((k) => [0, 1, 2, 3, 4].every((i) => fs.existsSync(path.join(DIR, k, `p${i}.png`))));
  for (let n = 0; n < keys.length; n++) {
    const key = keys[n], pg = M.pages.ep2a();
    pg.img = [];
    for (let i = 0; i < 5; i++) {
      const r = pg.rects[i];
      const jpg = await sharp(path.join(DIR, key, `p${i}.png`)).resize(r.w * 2, r.h * 2, { fit: "cover" }).jpeg({ quality: 88 }).toBuffer();
      pg.img[i] = "data:image/jpeg;base64," + jpg.toString("base64");
    }
    // 生成した絵は人物が左寄りなので、吹き出しを右上へ
    Object.assign(pg.bub[0], { cx: 30 + 445, cy: 90 + 120, rx: 52, ry: 84, tx: 30 + 345, ty: 90 + 150 });
    Object.assign(pg.bub[1], { cx: 550 + 435, cy: 90 + 125, rx: 62, ry: 105, tx: 550 + 330, ty: 90 + 150 });
    const name = `案 ${n + 1} ${NAMES[key]}`;
    pg.badge = [name, "0F1E3D"];
    pg.notes = `${name}。ローカルの画像生成 AI（Stable Diffusion XL base 1.0、CreativeML Open RAIL++-M）で絵を作り、デキ太は絵柄ごとに作った基準絵に IP-Adapter（Apache-2.0）で寄せて同じ人物にしています。セリフ・ト書きは PowerPoint の文字で載せています。`;
    await M.addPage(pg, n + 1, deck);
  }
  await deck.writeFile({ fileName: OUT });
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT), { createFolders: false });
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(OUT, keys.length);
}

build().catch((e) => { console.error(e); process.exit(1); });
