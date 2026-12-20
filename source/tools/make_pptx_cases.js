// S-Imager 失敗事例と対策（現場の初心者向け）を作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_cases.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-Imager_失敗事例と対策.pptx"));
const { applyTheme } = require(process.argv[3]);

const FONT = "BIZ UDPゴシック";
const THEME = {
  name: "S-Imager",
  headFontFace: FONT,
  bodyFontFace: FONT,
  colors: {
    dk1: "1A2233", lt1: "FFFFFF", dk2: "0F1E3D", lt2: "EEF2F8",
    accent1: "1E5BD8", accent2: "E8A317", accent3: "1F9D55",
    accent4: "D64545", accent5: "6B4FD8", accent6: "6B7684",
    hlink: "1E5BD8", folHlink: "6B4FD8",
  },
};

const pres = new PptxGenJS();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = "保全の失敗事例と S-Imager";
const C = pres.SchemeColor;
const NAVY = C.text2, INK = C.text1, WHITE = C.background1, TINT = C.background2;
const BLUE = C.accent1, AMBER = C.accent2, GREEN = C.accent3, RED = C.accent4, PURPLE = C.accent5, MUTED = C.accent6;

const icons = {};
async function loadIcons(names) {
  for (const n of names) {
    for (const [key, color] of [[n, "#FFFFFF"], [n + ":navy", "#0F1E3D"], [n + ":amber", "#E8A317"]]) {
      const svg = RDS.renderToStaticMarkup(React.createElement(fa[n], { color, size: 256 }));
      const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
      icons[key] = "image/png;base64," + buf.toString("base64");
    }
  }
}

function iconCircle(s, name, x, y, d, fill, label) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: (label || name) + " の丸" });
  const k = d * 0.52;
  s.addImage({ data: icons[name], x: x + (d - k) / 2, y: y + (d - k) / 2, w: k, h: k, altText: label || name, objectName: (label || name) + " のアイコン" });
}

function card(s, x, y, w, h, fill, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || TINT }, line: { color: fill || TINT, width: 0 }, objectName: name || "カード" });
}

function text(s, t, o) {
  s.addText(t, Object.assign({ isTextBox: true, margin: 0, color: INK, fontSize: 14, valign: "top", fit: "none", lang: "ja-JP" }, o));
}

// BIZ UDPゴシックは「_」を描かないことがあるため、下線を含む英数字の並びだけ Arial にする
function runs(t, opt) {
  const out = [];
  let last = 0;
  for (const m of t.matchAll(/[!-~]*_[!-~]*/g)) {
    if (m.index > last) out.push({ text: t.slice(last, m.index), options: Object.assign({ lang: "ja-JP" }, opt) });
    out.push({ text: m[0], options: Object.assign({ lang: "en-US", fontFace: "Arial" }, opt) });
    last = m.index + m[0].length;
  }
  if (last < t.length) out.push({ text: t.slice(last), options: Object.assign({ lang: "ja-JP" }, opt) });
  return out;
}

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: NAVY },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.0, w: 8.6, h: 1.2, fontSize: 54, bold: true, color: WHITE, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.35, w: 8.8, h: 0.7, fontSize: 24, bold: true, color: AMBER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 28, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "保全の失敗事例と S-Imager", options: { x: 0.6, y: 7.0, w: 4, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

function arrowDown(s, x, y, name) {
  s.addImage({ data: icons["FaArrowDown:navy"], x, y, w: 0.3, h: 0.3, altText: "矢印", objectName: name });
}
function arrowRight(s, x, y, name, size) {
  const k = size || 0.35;
  s.addImage({ data: icons["FaArrowRight:navy"], x, y, w: k, h: k, altText: "矢印", objectName: name });
}
function pill(s, x, y, w, h, t, col, name, fontSize) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: col }, line: { color: col, width: 0 }, objectName: name });
  text(s, t, { x, y, w, h, fontSize: fontSize || 12, bold: true, color: WHITE, align: "center", valign: "middle" });
}
function caseHeader(s, n, ttl) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 1.4, w: 12.13, h: 0.75, rectRadius: 0.1, fill: { color: "FBE9E9" }, line: { color: "FBE9E9", width: 0 }, objectName: "失敗事例の帯" });
  pill(s, 0.8, 1.55, 1.5, 0.45, "失敗事例 " + n, RED, "事例番号", 13);
  text(s, ttl, { x: 2.5, y: 1.4, w: 10.0, h: 0.75, fontSize: 18, bold: true, color: RED, valign: "middle" });
}
function solveLabel(s, y) {
  pill(s, 0.6, y, 2.2, 0.45, "S-Imager では", GREEN, "対策の見出し", 13);
}

async function build() {
  await loadIcons([
    "FaLock", "FaMoon", "FaDesktop", "FaHdd", "FaKey", "FaMicrochip", "FaLifeRing", "FaUsb", "FaTools", "FaUserGraduate",
    "FaExclamationTriangle", "FaCheckCircle", "FaShieldAlt", "FaVolumeUp", "FaFileAlt", "FaBan", "FaCopy", "FaPowerOff",
    "FaArrowRight", "FaArrowDown", "FaQuestion", "FaComments", "FaDatabase", "FaPlug", "FaMap", "FaListUl", "FaRandom", "FaTerminal", "FaMousePointer",
  ]);

  // ---- 1 表紙
  pres.addSection({ title: "はじめに" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "はじめに" });
    s.addText("保全の失敗をなくす", { placeholder: "title", lang: "ja-JP" });
    s.addText("現場の初心者がつまずくところと、S-Imager", { placeholder: "body", lang: "ja-JP" });
    text(s, "現場で実際に起きた失敗事例から", { x: 0.8, y: 4.2, w: 8.8, h: 0.45, fontSize: 18, color: WHITE });
    text(s, "S-Imager v0.1.0　／　2026年12月", { x: 0.8, y: 4.75, w: 8.8, h: 0.4, fontSize: 14, color: TINT });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 2.1, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("現場で実際に起きた保全の失敗と、初心者には難しい作業を並べ、S-Imager でそれぞれどうなるかを説明します。");
  }

  // ---- 2 FTK Imager は基本
  {
    const s = content("はじめに", "FTK Imager は基本のツール。でも、現場の初心者には難しい");
    card(s, 0.6, 1.5, 5.2, 4.6, TINT, "FTK Imager の枠");
    iconCircle(s, "FaTools", 0.9, 1.8, 0.9, BLUE, "FTK Imager");
    text(s, "FTK Imager", { x: 2.0, y: 1.8, w: 3.6, h: 0.5, fontSize: 22, bold: true, color: NAVY });
    text(s, "保全の基本ツール", { x: 2.0, y: 2.3, w: 3.6, h: 0.4, fontSize: 15, color: BLUE, bold: true });
    s.addText([
      { text: "多くの現場で使われている定番", options: { bullet: true, breakLine: true } },
      { text: "取得元と保存先を選べば、イメージは作れる", options: { bullet: true, breakLine: true } },
      { text: "何をどう取るかの判断は、作業する人に任されている", options: { bullet: true } },
    ], { x: 0.9, y: 3.05, w: 4.7, h: 2.8, fontSize: 16, color: INK, valign: "top", margin: 0, isTextBox: true, lang: "ja-JP", paraSpaceAfter: 10, objectName: "FTK Imager の説明" });
    arrowRight(s, 6.05, 3.6, "矢印", 0.45);
    card(s, 6.75, 1.5, 5.98, 4.6, "FDF4E1", "現場で要る判断の枠");
    iconCircle(s, "FaUserGraduate", 7.05, 1.8, 0.9, AMBER, "初心者");
    text(s, "現場で必要な判断", { x: 8.15, y: 1.8, w: 4.4, h: 0.5, fontSize: 22, bold: true, color: NAVY });
    text(s, "知識がないと、気付けない", { x: 8.15, y: 2.3, w: 4.4, h: 0.4, fontSize: 15, color: AMBER, bold: true });
    const qs = ["BitLocker がかかっていないか", "保存先は証拠のディスクではないか", "ディスクは何台あるか", "メモリを先に取るべきか", "スリープで止まらないか", "媒体にエラーがあったらどうするか", "何を記録しておくべきか"];
    qs.forEach((q, i) => {
      const y = 3.0 + i * 0.42;
      s.addImage({ data: icons["FaQuestion:amber"], x: 7.1, y: y + 0.07, w: 0.22, h: 0.22, altText: "問い", objectName: "問い " + (i + 1) });
      text(s, q, { x: 7.5, y, w: 5.0, h: 0.38, fontSize: 15, valign: "middle" });
    });
    text(s, "判断を 1 つ間違えても、その場では気付きにくく、電源を切った後では取り直せません。", { x: 0.6, y: 6.35, w: 12.13, h: 0.45, fontSize: 16, bold: true, color: RED });
    s.addNotes("FTK Imager は保全の基本ツールで、イメージを作ること自体は難しくありません。難しいのは、現場で何をどう取るかの判断です。その判断は作業者の知識に任されています。");
  }

  // ---- 3 失敗事例
  pres.addSection({ title: "失敗事例" });
  {
    const s = content("失敗事例", "現場で起きた失敗事例");
    const items = [
      ["FaLock", PURPLE, "開くと「Unrecognized file system」", "イメージを作ったのに中身が読めない。原因は BitLocker だった。"],
      ["FaMoon", BLUE, "完了したと思ったら止まっていた", "保全が終わったと思ったら、途中で PC がスリープしていた。"],
      ["FaDesktop", RED, "保存先がデスクトップ", "保存先を対象 PC のデスクトップにして、証拠のディスクに書き込んでいた。"],
      ["FaHdd", AMBER, "2 本目のディスクを取り忘れ", "Disk 0 だけ取って、Disk 1 の保全を忘れていた。"],
    ];
    const w = 5.94, h = 2.3, gx = 0.25, gy = 0.3;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + (i % 2) * (w + gx), y = 1.5 + Math.floor(i / 2) * (h + gy);
      card(s, x, y, w, h, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.3, y + 0.3, 0.9, col, ttl);
      text(s, ttl, { x: x + 1.45, y: y + 0.3, w: w - 1.7, h: 0.9, fontSize: 19, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 1.45, y: y + 1.3, w: w - 1.7, h: 0.85, fontSize: 16 });
    });
    s.addNotes("実際に現場で起きた失敗です。どれも、その場では気付かず、後で分かったものです。");
  }

  // ---- 4 知識が要ること
  {
    const s = content("失敗事例", "知識がないと対応できないこと");
    const items = [
      ["FaKey", AMBER, "回復キーがなくても BitLocker", "回復キーが取れなくても暗号化されている場合がある。そのときはメモリから鍵を探す。"],
      ["FaMicrochip", PURPLE, "鍵はメモリの中にある", "WeChat などのデータベースの鍵も、メモリに入っている。電源を切ると消える。"],
      ["FaLifeRing", RED, "エラーで取れないディスク", "ddrescue などのコマンドを使えば取れるが、使い方の知識が要る。"],
      ["FaUsb", BLUE, "USB メモリのインスタンス ID", "どの機器だったかを示すインスタンス ID を、記録し忘れる。"],
    ];
    const w = 5.94, h = 2.3, gx = 0.25, gy = 0.3;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + (i % 2) * (w + gx), y = 1.5 + Math.floor(i / 2) * (h + gy);
      card(s, x, y, w, h, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.3, y + 0.3, 0.9, col, ttl);
      text(s, ttl, { x: x + 1.45, y: y + 0.3, w: w - 1.7, h: 0.9, fontSize: 19, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 1.45, y: y + 1.3, w: w - 1.7, h: 0.85, fontSize: 16 });
    });
    s.addNotes("こちらは失敗というより、知識がないとそもそも対応できないことです。どれも、条件ごとに手順を変える必要があり、初心者には判断が難しいところです。");
  }

  // ---- 5 BitLocker
  pres.addSection({ title: "S-Imager での対策" });
  {
    const s = content("S-Imager での対策", "BitLocker：判断の分かれ道をなくし、1 回で全部取る");
    caseHeader(s, 1, "開くと「Unrecognized file system」。原因は BitLocker だった");
    // 左：人が判断する分岐
    card(s, 0.6, 2.45, 6.0, 4.35, TINT, "人が判断する場合の枠");
    text(s, "人が判断すると、分かれ道が増える", { x: 0.85, y: 2.6, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    const q = (x, y, w, t, name) => {
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.55, rectRadius: 0.08, fill: { color: WHITE }, line: { color: AMBER, width: 1.5 }, objectName: name });
      text(s, t, { x: x + 0.1, y, w: w - 0.2, h: 0.55, fontSize: 13, align: "center", valign: "middle" });
    };
    q(1.6, 3.15, 4.0, "BitLocker がかかっている？", "分岐 1");
    arrowDown(s, 3.45, 3.75, "矢印 1");
    q(1.6, 4.1, 4.0, "回復キーは取れる？", "分岐 2");
    s.addShape(pres.shapes.LINE, { x: 2.2, y: 4.65, w: 0, h: 0.35, line: { color: NAVY, width: 1.5, endArrowType: "triangle" }, objectName: "線 はい" });
    s.addShape(pres.shapes.LINE, { x: 5.0, y: 4.65, w: 0, h: 0.35, line: { color: NAVY, width: 1.5, endArrowType: "triangle" }, objectName: "線 いいえ" });
    text(s, "取れる", { x: 2.3, y: 4.68, w: 0.9, h: 0.3, fontSize: 11, color: MUTED });
    text(s, "取れない", { x: 5.1, y: 4.68, w: 1.2, h: 0.3, fontSize: 11, color: MUTED });
    q(0.85, 5.05, 2.75, "キーを控えてディスクを取る", "分岐 3");
    q(3.75, 5.05, 2.65, "メモリから鍵を探す？", "分岐 4");
    q(1.6, 5.95, 4.0, "復号した状態でも取る？ 順番は？", "分岐 5");
    s.addShape(pres.shapes.LINE, { x: 2.2, y: 5.6, w: 0, h: 0.35, line: { color: NAVY, width: 1.5, endArrowType: "triangle" }, objectName: "線 3" });
    s.addShape(pres.shapes.LINE, { x: 5.0, y: 5.6, w: 0, h: 0.35, line: { color: NAVY, width: 1.5, endArrowType: "triangle" }, objectName: "線 4" });
    // 右：S-Imager
    card(s, 6.9, 2.45, 5.83, 4.35, "E8F5EE", "S-Imager の枠");
    text(s, "S-Imager は、どの場合も同じ 1 本道", { x: 7.15, y: 2.6, w: 5.4, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    const steps = [["メモリ", PURPLE, "鍵の入ったメモリを先に"], ["回復キー", AMBER, "あれば別ファイルに"], ["復号済み", GREEN, "鍵のないボリュームは中身を先に"], ["ディスク", BLUE, "暗号化のまま（鍵のない部分は既定で省く）"]];
    steps.forEach(([t, col, sub], i) => {
      const y = 3.15 + i * 0.85;
      pill(s, 7.15, y, 2.1, 0.55, (i + 1) + "　" + t, col, t + " の段", 14);
      text(s, sub, { x: 9.45, y, w: 3.15, h: 0.55, fontSize: 14, valign: "middle" });
      if (i < 3) arrowDown(s, 8.05, y + 0.57, "段の矢印 " + (i + 1));
    });
    s.addNotes("BitLocker がかかったディスクをそのまま取ると、暗号化されたままなので解析ツールでは読めません。回復キーが取れない場合もあり、その場合はメモリから鍵を探すことになります。こうした分かれ道を現場で判断させると混乱します。S-Imager は、メモリ、回復キーと鍵の照合、鍵を確かめられないボリュームの復号済み、ディスクを、どの場合も同じ順番で 1 回で取ります。");
  }

  // ---- 6 BitLocker の詳細
  {
    const s = content("S-Imager での対策", "BitLocker：気付けないものを、画面とログで知らせる");
    const items = [
      ["FaLock", PURPLE, "ディスク上の印で見つける", "各パーティションの先頭にある BitLocker の印を読み取り専用で確かめます。保護が一時停止中でも、暗号化されていれば見つけます。"],
      ["FaExclamationTriangle", RED, "開始前に注意を出す", "ロック中・回復パスワードなし・暗号化の途中・状態不明を、安全確認の表に注意として出します。"],
      ["FaKey", AMBER, "回復キーは読み取りのみ", "回復パスワードと外部キーを別ファイルに保存します。通常のログには書かず、BitLocker の設定も変えません。"],
      ["FaCheckCircle", GREEN, "回復キーがなくても中身を取る", "ロック解除中なら、鍵を確かめられないボリュームは Windows が復号した状態で先に取得します。暗号化のままの部分は既定で省きます。"],
    ];
    const w = 5.94, h = 2.25, gx = 0.25, gy = 0.3;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + (i % 2) * (w + gx), y = 1.5 + Math.floor(i / 2) * (h + gy);
      card(s, x, y, w, h, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.3, y + 0.3, 0.75, col, ttl);
      text(s, ttl, { x: x + 1.25, y: y + 0.3, w: w - 1.5, h: 0.75, fontSize: 19, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 0.3, y: y + 1.2, w: w - 0.6, h: 0.95, fontSize: 15 });
    });
    s.addNotes("回復キーが取れなくても BitLocker で暗号化されていることがあります。S-Imager はディスク上の印で暗号化を見つけ、開始前に注意を出します。回復キーがなくても、ロック解除中であれば復号済みの中身を取れます。");
  }

  // ---- 7 スリープ
  {
    const s = content("S-Imager での対策", "スリープ：取得中は PC を眠らせない");
    caseHeader(s, 2, "保全が完了したと思ったら、途中でスリープして止まっていた");
    const flow = [["取得開始", NAVY], ["取得中", BLUE], ["検証中", BLUE], ["完了", GREEN]];
    flow.forEach(([t, col], i) => {
      const x = 0.6 + i * 3.0;
      s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 2.55, w: 3.05, h: 0.75, fill: { color: col }, line: { color: WHITE, width: 1.5 }, objectName: t + " の段" });
      text(s, t, { x: x + (i === 0 ? 0.3 : 0.55), y: 2.55, w: 2.2, h: 0.75, fontSize: 18, bold: true, color: WHITE, valign: "middle" });
    });
    s.addShape(pres.shapes.LINE, { x: 3.8, y: 3.5, w: 5.9, h: 0, line: { color: BLUE, width: 2, beginArrowType: "triangle", endArrowType: "triangle" }, objectName: "スリープを止める範囲" });
    text(s, "この間は、設定に関係なくスリープを止める", { x: 3.8, y: 3.6, w: 5.9, h: 0.35, fontSize: 14, bold: true, color: BLUE, align: "center" });
    const items = [
      ["FaMoon", BLUE, "スリープを止める", "取得・検証の間は必ず止めます。既定では、S-Imager を起動している間ずっと止めます。"],
      ["FaVolumeUp", GREEN, "終わったら音で知らせる", "完了を音声で知らせるので、画面を見ていなくても分かります。"],
      ["FaFileAlt", RED, "未完成の名前で残す", "途中で止まると .partial のまま残り、INCOMPLETE.txt も出ます。"],
    ];
    const w = 3.88, g = 0.245;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 4.2, w, 2.0, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.25, 4.4, 0.6, col, ttl);
      text(s, ttl, { x: x + 1.0, y: 4.4, w: w - 1.15, h: 0.6, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 0.25, y: 5.15, w: w - 0.5, h: 0.95, fontSize: 14 });
    });
    text(s, "ノート PC のふたを閉じる・電源ボタンは止められません。AC 電源につなぎ、ふたは開けたままにします。", { x: 0.6, y: 6.4, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("取得中のスリープは、USB でつないだ保存先や取得元の切断になり、取得が止まります。S-Imager は取得と検証の間は必ずスリープを止め、終わったら音で知らせます。途中で止まった場合は完成した名前にしないので、完了したと見誤りません。");
  }

  // ---- 8 デスクトップ
  {
    const s = content("S-Imager での対策", "保存先：証拠のディスクへの保存は、開始できない");
    caseHeader(s, 3, "保存先を対象 PC のデスクトップにして、証拠のディスクに書き込んでいた");
    const chain = [["保存先", "デスクトップ", NAVY], ["ボリューム", "C:", NAVY], ["物理ディスク", "物理ディスク 0", RED]];
    chain.forEach(([lbl, val, col], i) => {
      const x = 0.6 + i * 2.95;
      card(s, x, 2.5, 2.55, 1.35, TINT, lbl + " の枠");
      text(s, lbl, { x: x + 0.2, y: 2.62, w: 2.15, h: 0.35, fontSize: 13, color: MUTED });
      text(s, val, { x: x + 0.2, y: 3.0, w: 2.15, h: 0.7, fontSize: 16, bold: true, color: col, valign: "middle" });
      if (i < 2) arrowRight(s, x + 2.6, 3.0, "たどる矢印 " + (i + 1), 0.3);
    });
    text(s, "＝", { x: 9.05, y: 2.85, w: 0.5, h: 0.6, fontSize: 30, bold: true, color: RED, align: "center", valign: "middle" });
    card(s, 9.6, 2.5, 3.13, 1.35, "FBE9E9", "取得元の枠");
    text(s, "取得元", { x: 9.8, y: 2.62, w: 2.7, h: 0.35, fontSize: 13, color: MUTED });
    text(s, "物理ディスク 0", { x: 9.8, y: 3.0, w: 2.7, h: 0.7, fontSize: 16, bold: true, color: RED, valign: "middle" });
    pill(s, 4.4, 4.1, 4.5, 0.55, "UNSAFE　→　取得を開始できない", RED, "判定", 15);
    const items = [
      ["FaShieldAlt", BLUE, "物理ディスクまでたどる", "保存先・作業フォルダ・ログ・TEMP を、ドライブ文字ではなく物理ディスクまでたどって照合します。"],
      ["FaBan", RED, "例外設定はない", "同じ物理ディスクなら、別のパーティションでも開始できません。判定できないときも開始できません。"],
    ];
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * 6.19;
      card(s, x, 4.9, 5.94, 1.85, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.25, 5.1, 0.6, col, ttl);
      text(s, ttl, { x: x + 1.0, y: 5.1, w: 4.7, h: 0.6, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 0.25, y: 5.8, w: 5.45, h: 0.85, fontSize: 14 });
    });
    s.addNotes("デスクトップは C: にあり、C: は取得元と同じ物理ディスク 0 です。S-Imager は保存先を物理ディスクまでたどって照合し、取得元と同じなら開始させません。取得していない別の内蔵ディスクへの保存は、取得元と別のディスクなので止めません。保存先は外付けのディスクにします。");
  }

  // ---- 9 2 本目
  {
    const s = content("S-Imager での対策", "2 本目のディスク：一覧に全部並ぶので気付ける");
    caseHeader(s, 4, "Disk 0 だけ取って、Disk 1 の保全を忘れていた");
    card(s, 0.6, 2.45, 7.2, 3.15, TINT, "取得元一覧の枠");
    text(s, "取得元の一覧（例）", { x: 0.85, y: 2.6, w: 6.7, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    const hdr = ["ディスク", "接続", "容量", "実行元", "BitLocker"];
    const cx = [0.85, 2.2, 3.15, 4.1, 5.35];
    const cw = [1.3, 0.9, 0.9, 1.2, 2.2];
    hdr.forEach((h, i) => text(s, h, { x: cx[i], y: 3.05, w: cw[i], h: 0.3, fontSize: 12, color: MUTED }));
    const rows = [["ディスク 0", "NVMe", "1 TB", "", "あり（ロック解除）"], ["ディスク 1", "SATA", "2 TB", "", "なし"], ["ディスク 2", "USB", "4 TB", "S-Imager", "なし"]];
    rows.forEach((r, k) => {
      const y = 3.35 + k * 0.52;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.75, y, w: 6.9, h: 0.44, rectRadius: 0.06, fill: { color: k === 1 ? "FDF4E1" : WHITE }, line: { color: k === 1 ? AMBER : "D5DCE8", width: k === 1 ? 1.5 : 0.75 }, objectName: "一覧の行 " + (k + 1) });
      r.forEach((v, i) => {
        if (i === 3 && v) {
          s.addShape(pres.shapes.RECTANGLE, { x: cx[i] - 0.08, y: y + 0.07, w: 1.05, h: 0.3, fill: { color: "FFD8A8" }, line: { color: "FFD8A8", width: 0 }, objectName: "実行元の印" });
        }
        text(s, v, { x: cx[i], y, w: cw[i], h: 0.44, fontSize: 13, bold: i === 0, valign: "middle", color: k === 1 && i === 0 ? AMBER : INK });
      });
    });
    text(s, "モデル・シリアル・容量・BitLocker も並び、S-Imager の USB には「実行元」の印が付くので、残りの内蔵ディスクを数えられます。", { x: 0.85, y: 4.98, w: 6.7, h: 0.5, fontSize: 13 });
    card(s, 8.1, 2.45, 4.63, 3.15, "E8F5EE", "S-One Imager の枠");
    iconCircle(s, "FaCopy", 8.35, 2.7, 0.75, GREEN, "S-One Imager");
    text(s, "全部を 1 回で取るなら", { x: 9.25, y: 2.7, w: 3.3, h: 0.35, fontSize: 13, color: GREEN, bold: true });
    text(s, "S-One Imager", { x: 9.25, y: 3.05, w: 3.3, h: 0.45, fontSize: 20, bold: true, color: NAVY });
    text(s, "S-Imager と同じエンジンで、内蔵ディスクを全部（外付け・仮想は除く）続けて取得します。操作はボタン 1 つです。", { x: 8.35, y: 3.75, w: 4.15, h: 1.6, fontSize: 14 });
    card(s, 0.6, 5.85, 12.13, 0.9, "FDF4E1", "注記の枠");
    iconCircle(s, "FaExclamationTriangle", 0.8, 6.02, 0.55, AMBER, "注記");
    text(s, "S-Imager の物理保全は 1 回で 1 台。取り忘れを自動で止める仕組みはないので、一覧で台数を確かめてから始めます。", { x: 1.55, y: 5.85, w: 11.0, h: 0.9, fontSize: 14, valign: "middle" });
    s.addNotes("S-Imager の物理保全は 1 回の取得で 1 台です。取り忘れを自動で止める仕組みはありませんが、取得元の一覧にすべての物理ディスクが、容量や BitLocker の有無と一緒に並ぶので、台数を確かめられます。内蔵ディスクを全部まとめて取るなら、同じエンジンを使う S-One Imager を使います。");
  }

  // ---- 10 メモリ
  {
    const s = content("S-Imager での対策", "メモリ：鍵が入っているので、ディスクより先に取る");
    const keys = [["FaKey", AMBER, "BitLocker の鍵", "ロック解除中のボリュームの鍵"], ["FaComments", GREEN, "WeChat などの鍵", "データベースを開くための鍵"], ["FaDatabase", BLUE, "稼働中の状態", "電源を切ると消えるもの全部"]];
    text(s, "メモリに入っているもの", { x: 0.6, y: 1.45, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    keys.forEach(([ic, col, ttl, sub], i) => {
      const y = 2.0 + i * 1.05;
      card(s, 0.6, y, 5.6, 0.9, TINT, ttl + " の枠");
      iconCircle(s, ic, 0.8, y + 0.15, 0.6, col, ttl);
      text(s, ttl, { x: 1.6, y: y + 0.08, w: 4.4, h: 0.4, fontSize: 17, bold: true, color: NAVY });
      text(s, sub, { x: 1.6, y: y + 0.48, w: 4.4, h: 0.35, fontSize: 14 });
    });
    text(s, "電源を切ると、どれも二度と取れません。", { x: 0.6, y: 5.2, w: 5.6, h: 0.4, fontSize: 15, bold: true, color: RED });
    arrowRight(s, 6.4, 3.3, "矢印", 0.4);
    card(s, 7.0, 1.45, 5.73, 4.2, "E8F5EE", "S-Imager の枠");
    iconCircle(s, "FaMicrochip", 7.25, 1.7, 0.75, PURPLE, "メモリ保全");
    text(s, "S-Imager では", { x: 8.2, y: 1.7, w: 4.3, h: 0.75, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    s.addText([
      { text: "物理保全の設定で「ディスクの取得の前にメモリも保全する」を選ぶと、ディスクより先に取ります", options: { bullet: true, breakLine: true } },
      { text: "「メモリ保全」タブだけでも取れます", options: { bullet: true, breakLine: true } },
      { text: "Windows 標準のドライバには触れず、行った操作は時刻つきでログに残します", options: { bullet: true } },
    ], { x: 7.3, y: 2.7, w: 5.2, h: 2.8, fontSize: 15, color: INK, valign: "top", margin: 0, isTextBox: true, lang: "ja-JP", paraSpaceAfter: 10, objectName: "メモリ保全の説明" });
    text(s, "S-Imager はメモリを保存するところまでです。鍵を探すのは、保存したメモリを解析ツールで調べる工程です。", { x: 0.6, y: 6.0, w: 12.13, h: 0.6, fontSize: 13, color: MUTED });
    s.addNotes("BitLocker の鍵や、WeChat などのデータベースの鍵はメモリの中にあります。S-Imager はディスクを取る前にメモリを取れます。鍵を探すのは、保存したメモリを解析ツールで調べる別の工程です。");
  }

  // ---- 11 エラーのあるディスク
  {
    const s = content("S-Imager での対策", "エラーのあるディスク：コマンドを知らなくても、画面で救出");
    card(s, 0.6, 1.5, 5.6, 2.3, TINT, "ddrescue の枠");
    iconCircle(s, "FaTerminal", 0.85, 1.75, 0.75, NAVY, "コマンド");
    text(s, "ddrescue などのコマンド", { x: 1.8, y: 1.75, w: 4.2, h: 0.75, fontSize: 18, bold: true, color: NAVY, valign: "middle" });
    text(s, "オプション・マップファイル・何回目の読み直しかを、自分で組み立てる必要がある", { x: 0.85, y: 2.65, w: 5.1, h: 1.0, fontSize: 15 });
    arrowRight(s, 6.4, 2.45, "矢印", 0.4);
    card(s, 7.0, 1.5, 5.73, 2.3, "E8F5EE", "レスキュー保全の枠");
    iconCircle(s, "FaMousePointer", 7.25, 1.75, 0.75, GREEN, "画面");
    text(s, "S-Imager のレスキュー保全", { x: 8.2, y: 1.75, w: 4.3, h: 0.75, fontSize: 18, bold: true, color: NAVY, valign: "middle" });
    text(s, "取得元を選んで開始するだけ。段階的な読み取りの順番は S-Imager が進めます", { x: 7.25, y: 2.65, w: 5.25, h: 1.0, fontSize: 15 });
    const steps = [["Copy", "読める所を先に"], ["Trim", "不良の端を詰める"], ["Scrape", "残りを細かく"], ["Retry", "読み直す"]];
    steps.forEach(([t, sub], i) => {
      const x = 0.6 + i * 3.0;
      s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 4.1, w: 3.05, h: 0.65, fill: { color: [BLUE, PURPLE, AMBER, RED][i] }, line: { color: WHITE, width: 1.5 }, objectName: t + " の段" });
      text(s, t, { x: x + (i === 0 ? 0.3 : 0.55), y: 4.1, w: 1.2, h: 0.65, fontSize: 17, bold: true, color: WHITE, valign: "middle" });
      text(s, sub, { x: x + (i === 0 ? 1.45 : 1.65), y: 4.1, w: 1.35, h: 0.65, fontSize: 12, color: WHITE, valign: "middle" });
    });
    const items = [["FaMap", "中断しても再開", "Rescue Map で同じ媒体を確かめて続きから"], ["FaPlug", "切断されても自動で再開", "SD カードの瞬断などで再接続を待つ"], ["FaListUl", "読めなかったファイルの一覧", "読めない範囲に当たるファイルをログと CSV に"]];
    items.forEach(([ic, ttl, body], i) => {
      const x = 0.6 + i * 4.125;
      iconCircle(s, ic, x, 5.05, 0.6, NAVY, ttl);
      text(s, ttl, { x: x + 0.75, y: 5.0, w: 3.1, h: 0.4, fontSize: 15, bold: true, color: NAVY });
      text(s, body, { x: x + 0.75, y: 5.42, w: 3.1, h: 0.8, fontSize: 13 });
    });
    text(s, "読めなかった箇所はゼロで埋め、位置・セクタ数・エラーを保全ログに記録します。", { x: 0.6, y: 6.35, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("エラーのあるディスクは、ddrescue のようなコマンドを使えば取れますが、使い方の知識が要ります。S-Imager のレスキュー保全は、同じ考え方の段階的な読み取りを画面から行えます。中断や切断からの再開、読めなかったファイルの一覧も出します。");
  }

  // ---- 12 インスタンス ID
  {
    const s = content("S-Imager での対策", "USB メモリ：インスタンス ID を自動で記録する");
    card(s, 0.6, 1.5, 5.6, 4.6, TINT, "記録の例の枠");
    text(s, "保全ログに残る項目（例）", { x: 0.85, y: 1.7, w: 5.1, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    const rows = [["USB 機器のインスタンス ID", "USB\\VID_xxxx&PID_xxxx\\<シリアル>"], ["VID・PID", "製造元と製品の番号"], ["USB シリアル", "機器が報告する番号"], ["機器の名前", "機器が報告する名前"], ["接続位置", "Port_#0013.Hub_#0001 など"]];
    rows.forEach(([k, v], i) => {
      const y = 2.25 + i * 0.72;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.8, y, w: 5.2, h: 0.62, rectRadius: 0.06, fill: { color: WHITE }, line: { color: "D5DCE8", width: 0.75 }, objectName: k + " の行" });
      text(s, k, { x: 0.95, y: y + 0.04, w: 4.9, h: 0.27, fontSize: 12, color: MUTED });
      text(s, runs(v), { x: 0.95, y: y + 0.3, w: 4.9, h: 0.3, fontSize: 14, bold: i === 0, color: i === 0 ? BLUE : INK });
    });
    const items = [
      ["FaUsb", BLUE, "選ぶだけで取れる", "取得元を選ぶと、ディスクから USB 機器までたどって探します。画面にも保全ログ（TXT・JSON）にも出ます。"],
      ["FaCheckCircle", GREEN, "シリアルが取れない機器でも", "USB 経由ではディスクのシリアルが 0 で埋まる機器があります。そのときの識別にも使えます。"],
      ["FaFileAlt", AMBER, "機器が番号を持たないとき", "Windows が接続位置から付けた値であることを、ログに明記します。"],
    ];
    items.forEach(([ic, col, ttl, body], i) => {
      const y = 1.5 + i * 1.6;
      card(s, 6.5, y, 6.23, 1.45, "E8F5EE", ttl + " のカード");
      iconCircle(s, ic, 6.7, y + 0.2, 0.6, col, ttl);
      text(s, ttl, { x: 7.5, y: y + 0.15, w: 5.0, h: 0.4, fontSize: 16, bold: true, color: NAVY });
      text(s, body, { x: 7.5, y: y + 0.55, w: 5.05, h: 0.85, fontSize: 13 });
    });
    text(s, "物理保全・レスキュー保全・論理保全のどれでも、取得元が USB なら記録します。", { x: 0.6, y: 6.35, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("USB メモリのインスタンス ID は、後でどの機器だったかを示すのに必要ですが、記録し忘れがちです。S-Imager は取得元を選ぶと自動で探し、画面と保全ログに残します。");
  }

  // ---- 13 まとめの表
  pres.addSection({ title: "まとめ" });
  {
    const s = content("まとめ", "失敗事例と S-Imager の対策");
    const head = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY }, fontSize: 14 } });
    const mark = (m) => ({ text: m, options: { bold: true, align: "center", fontSize: 16, color: m === "○" ? GREEN : AMBER } });
    const rows = [
      [head("失敗・難しいこと"), head("S-Imager でどうなるか"), head("")],
      ["Unrecognized file system（BitLocker）", "印で見つけて注意。メモリ → 回復キー → 復号済み → ディスクを 1 回で", mark("○")],
      ["回復キーがなくても BitLocker", "ロック解除中なら復号済みの中身を取る。鍵の入ったメモリも先に", mark("○")],
      ["スリープで止まっていた", "取得・検証の間はスリープを止める。止まったら .partial のまま", mark("○")],
      ["保存先がデスクトップ", "取得元と同じ物理ディスクへの保存は開始できない", mark("○")],
      ["2 本目のディスクの取り忘れ", "一覧に全部並ぶので気付ける。全部まとめては S-One Imager", mark("△")],
      ["メモリの中の鍵（WeChat など）", "ディスクの前にメモリを保存。鍵を探すのは解析の工程", mark("○")],
      ["エラーで取れないディスク", "レスキュー保全を画面で。中断・切断からも再開", mark("○")],
      ["USB メモリのインスタンス ID", "自動で探して保全ログに記録", mark("○")],
    ].map((r, i) => i === 0 ? r : r.map((c) => (typeof c === "string" ? { text: c, options: {} } : c)));
    s.addTable(rows, { x: 0.6, y: 1.45, w: 12.13, colW: [4.6, 6.73, 0.8], fontSize: 14, color: INK, rowH: 0.52, valign: "middle", lang: "ja-JP",
      border: { type: "solid", pt: 0.75, color: "D5DCE8" }, fill: { color: WHITE }, margin: [0.05, 0.12, 0.05, 0.12], objectName: "対策の表" });
    text(s, "○ 画面の中で防げる　△ 気付けるが、自動では止めない", { x: 0.6, y: 6.4, w: 12.13, h: 0.35, fontSize: 13, color: MUTED });
    s.addNotes("8 つのうち 7 つは、S-Imager の画面の中で防げます。2 本目の取り忘れは、一覧で気付けますが自動では止めないので、台数の確認が必要です。");
  }

  // ---- 14 締め
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "まとめ" });
    s.addText("知識を、画面に入れる", { placeholder: "title", lang: "ja-JP" });
    s.addText("初心者でも、現場で同じ保全ができるように", { placeholder: "body", lang: "ja-JP" });
    const rows = [
      ["FaPowerOff", AMBER, "電源を切る前に、メモリ・回復キー・ディスクを 1 回で取る"],
      ["FaShieldAlt", BLUE, "証拠のディスクへの保存は、開始前に止める"],
      ["FaLifeRing", RED, "壊れかけの媒体も、コマンドなしで救出する"],
    ];
    rows.forEach(([ic, col, t], i) => {
      const y = 4.35 + i * 0.75;
      iconCircle(s, ic, 0.8, y, 0.55, col, "まとめ " + (i + 1));
      text(s, t, { x: 1.6, y, w: 8.4, h: 0.55, fontSize: 20, color: WHITE, valign: "middle" });
    });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 2.1, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("現場で必要な判断と知識を、S-Imager の画面と手順に入れました。初心者でも、同じ順番で同じ保全ができることを目指しています。");
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT), { createFolders: false });
  const part = "ppt/theme/theme1.xml";
  const xml = (await zip.file(part).async("string"))
    .replace(/<a:ea typeface="[^"]*"\s*\/>/g, `<a:ea typeface="${FONT}"/>`)
    .replace(/<a:font script="Jpan" typeface="[^"]*"\s*\/>/g, `<a:font script="Jpan" typeface="${FONT}"/>`);
  zip.file(part, xml);
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(OUT);
}

build().catch((e) => { console.error(e); process.exit(1); });
