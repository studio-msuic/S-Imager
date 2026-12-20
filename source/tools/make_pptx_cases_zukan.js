// 失敗事例と対策の別版「保全の落とし穴図鑑」を作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_cases_zukan.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-Imager_失敗事例と対策_図鑑版.pptx"));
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
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = "保全の落とし穴図鑑";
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

function pill(s, x, y, w, h, t, col, name, fontSize) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: col }, line: { color: col, width: 0 }, objectName: name });
  text(s, t, { x, y, w, h, fontSize: fontSize || 12, bold: true, color: WHITE, align: "center", valign: "middle" });
}

function stamp(s, x, y, w, h, t, col, fontSize) {
  s.addText(t, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x, y, w, h, rotate: -10, fill: { color: WHITE }, line: { color: col, width: 3 },
    color: col, bold: true, fontSize: fontSize || 22, align: "center", valign: "middle", margin: 0, fontFace: FONT, lang: "ja-JP", objectName: "スタンプ " + t });
}

function stars(n) {
  return "★".repeat(n) + "☆".repeat(5 - n);
}

function arrowDown(s, x, y, name) {
  s.addImage({ data: icons["FaArrowDown:navy"], x, y, w: 0.26, h: 0.26, altText: "矢印", objectName: name });
}
function arrowRight(s, x, y, name, size) {
  const k = size || 0.35;
  s.addImage({ data: icons["FaArrowRight:navy"], x, y, w: k, h: k, altText: "矢印", objectName: name });
}

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: NAVY },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.6, w: 8.8, h: 1.3, fontSize: 58, bold: true, color: WHITE, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.05, w: 9.0, h: 0.7, fontSize: 24, bold: true, color: AMBER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 28, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "保全の落とし穴図鑑（S-Imager）", options: { x: 0.6, y: 7.0, w: 4, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

// 左側の図鑑カード
function zukanCard(s, no, name, icon, col, rows, voice) {
  card(s, 0.6, 1.4, 5.0, 5.4, NAVY, "図鑑カード " + no);
  text(s, "No." + no, { x: 0.9, y: 1.6, w: 2.5, h: 0.4, fontSize: 16, bold: true, color: AMBER });
  iconCircle(s, icon, 4.35, 1.6, 0.95, col, name);
  text(s, name, { x: 0.9, y: 2.0, w: 3.4, h: 0.95, fontSize: 28, bold: true, color: WHITE, valign: "middle" });
  rows.forEach(([k, v], i) => {
    const y = 3.15 + i * 0.62;
    text(s, k, { x: 0.9, y, w: 1.1, h: 0.5, fontSize: 13, color: "AEB8CC", valign: "middle" });
    const isStar = k === "危険度";
    text(s, v, { x: 2.0, y, w: 3.4, h: 0.5, fontSize: isStar ? 20 : 15, bold: isStar, color: isStar ? AMBER : WHITE, valign: "middle" });
  });
  s.addText(voice, { shape: pres.shapes.ROUNDED_RECTANGULAR_CALLOUT, x: 0.9, y: 5.15, w: 4.4, h: 0.95, fill: { color: WHITE }, line: { color: WHITE, width: 0 },
    color: NAVY, bold: true, fontSize: 16, align: "center", valign: "middle", margin: 0.08, fontFace: FONT, lang: "ja-JP", objectName: "現場の声" });
}

function cure(s) {
  pill(s, 5.95, 1.45, 2.6, 0.5, "S-Imager の退治法", GREEN, "退治法の見出し", 14);
}

async function build() {
  await loadIcons([
    "FaLock", "FaMoon", "FaDesktop", "FaHdd", "FaKey", "FaMicrochip", "FaLifeRing", "FaUsb", "FaTools", "FaQuestion",
    "FaCheckCircle", "FaExclamationTriangle", "FaShieldAlt", "FaVolumeUp", "FaFileAlt", "FaBan", "FaCopy", "FaPowerOff",
    "FaArrowRight", "FaArrowDown", "FaComments", "FaMap", "FaPlug", "FaListUl", "FaTerminal", "FaMousePointer", "FaBookOpen", "FaUserGraduate",
  ]);

  // ---- 1 表紙
  pres.addSection({ title: "はじめに" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "はじめに" });
    s.addText("保全の落とし穴図鑑", { placeholder: "title", lang: "ja-JP" });
    s.addText("現場で本当にあった 4 つと、上級編 4 つ", { placeholder: "body", lang: "ja-JP" });
    text(s, "そして S-Imager の退治法", { x: 0.8, y: 3.9, w: 9.0, h: 0.45, fontSize: 18, color: WHITE });
    text(s, "S-Imager v0.1.0　／　2026年12月", { x: 0.8, y: 4.5, w: 9.0, h: 0.4, fontSize: 14, color: TINT });
    iconCircle(s, "FaBookOpen", 10.2, 1.9, 2.2, AMBER, "図鑑");
    s.addNotes("現場で実際にあった保全の落とし穴を図鑑にしました。やる気があっても、知らないとはまる穴です。危険度と、いつ発覚するかを見ながら、S-Imager でどう防ぐかを紹介します。");
  }

  // ---- 2 FTK Imager
  {
    const s = content("はじめに", "FTK Imager は悪くない。判断が全部、人まかせなだけ");
    card(s, 0.6, 1.45, 4.6, 4.7, TINT, "FTK Imager の枠");
    iconCircle(s, "FaTools", 0.9, 1.75, 0.9, BLUE, "FTK Imager");
    text(s, "FTK Imager", { x: 2.0, y: 1.75, w: 3.0, h: 0.5, fontSize: 22, bold: true, color: NAVY });
    text(s, "保全の定番ツール", { x: 2.0, y: 2.25, w: 3.0, h: 0.4, fontSize: 15, color: BLUE, bold: true });
    s.addText([
      { text: "取得元と保存先を選べば、", options: { bullet: true } },
      { text: "イメージは作れる", options: { softBreakBefore: true, breakLine: true } },
      { text: "何をどう取るかは、", options: { bullet: true } },
      { text: "作業する人が決める", options: { softBreakBefore: true } },
    ], { x: 0.9, y: 3.0, w: 4.1, h: 2.0, fontSize: 16, color: INK, valign: "top", margin: 0, isTextBox: true, lang: "ja-JP", paraSpaceAfter: 10, objectName: "FTK Imager の説明" });
    text(s, "現場の頭の中", { x: 5.6, y: 1.45, w: 4.0, h: 0.45, fontSize: 18, bold: true, color: AMBER });
    const qs = ["BitLocker、かかってる？", "保存先、証拠のディスクじゃない？", "ディスク、何台ある？", "メモリ、先に取るべき？", "スリープで止まらない？", "エラーが出たら、どうする？", "何を記録しておけばいい？"];
    qs.forEach((q, i) => {
      const x = 5.6 + (i % 2) * 0.9, y = 2.0 + i * 0.58;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 6.2, h: 0.48, rectRadius: 0.24, fill: { color: "FDF4E1" }, line: { color: AMBER, width: 1 }, objectName: "頭の中 " + (i + 1) });
      s.addImage({ data: icons["FaQuestion:amber"], x: x + 0.18, y: y + 0.12, w: 0.24, h: 0.24, altText: "問い", objectName: "問いの印 " + (i + 1) });
      text(s, q, { x: x + 0.55, y, w: 5.5, h: 0.48, fontSize: 15, valign: "middle" });
    });
    text(s, "1 つ間違えても、その場では気付きにくい。電源を切った後では取り直せない。", { x: 0.6, y: 6.35, w: 12.13, h: 0.45, fontSize: 17, bold: true, color: RED });
    s.addNotes("FTK Imager は保全の定番ツールで、イメージを作ること自体は難しくありません。難しいのは、現場で何をどう取るかの判断で、それが全部作業者の頭の中に任されています。その判断のすき間にあるのが、これから紹介する落とし穴です。");
  }

  // ---- 3 No.001 BitLocker
  pres.addSection({ title: "落とし穴図鑑" });
  {
    const s = content("落とし穴図鑑", "No.001　読めないイメージ");
    zukanCard(s, "001", "読めない\nイメージ", "FaLock", PURPLE,
      [["出現", "BitLocker の PC"], ["発覚", "持ち帰って解析ツールで開いたとき"], ["危険度", stars(5)]],
      "「Unrecognized file system」…？");
    cure(s);
    stamp(s, 10.95, 1.2, 1.75, 0.75, "封印", GREEN, 24);
    text(s, "分かれ道をなくして、どの場合も同じ 1 本道", { x: 5.95, y: 2.2, w: 6.78, h: 0.45, fontSize: 17, bold: true, color: NAVY });
    const steps = [["メモリ", PURPLE, "鍵が入っているので先に"], ["回復キー", AMBER, "あれば別ファイルに"], ["復号済み", GREEN, "鍵のないボリュームは中身を先に"], ["ディスク", BLUE, "暗号化のまま（鍵のない部分は既定で省く）"]];
    steps.forEach(([t, col, sub], i) => {
      const y = 2.85 + i * 0.75;
      pill(s, 5.95, y, 2.4, 0.5, (i + 1) + "　" + t, col, t + " の段", 15);
      text(s, sub, { x: 8.55, y, w: 4.1, h: 0.5, fontSize: 15, valign: "middle" });
      if (i < 3) arrowDown(s, 7.02, y + 0.5, "段の矢印 " + (i + 1));
    });
    card(s, 5.95, 5.95, 6.78, 0.85, "E8F5EE", "見つけ方の枠");
    text(s, "ディスク上の印で BitLocker を見つけ、\nロック中・回復パスワードなしなどは開始前に注意を出す。", { x: 6.15, y: 5.95, w: 6.4, h: 0.85, fontSize: 14, valign: "middle" });
    s.addNotes("BitLocker のディスクをそのまま取ると、暗号化されたままで解析ツールでは開けません。発覚するのは持ち帰ってからで、そのときには電源が切れていて鍵も取れません。S-Imager は、メモリ、回復キーと鍵の照合、鍵を確かめられないボリュームの復号済み、ディスクを、どの場合も同じ順番で 1 回で取ります。");
  }

  // ---- 4 No.002 スリープ
  {
    const s = content("落とし穴図鑑", "No.002　途中で眠る");
    zukanCard(s, "002", "途中で\n眠る", "FaMoon", BLUE,
      [["出現", "電源設定がそのままの PC"], ["発覚", "いざ見たとき"], ["危険度", stars(4)]],
      "完了…してない！？");
    cure(s);
    stamp(s, 10.95, 1.2, 1.75, 0.75, "封印", GREEN, 24);
    const flow = [["開始", NAVY], ["取得中", BLUE], ["検証中", BLUE], ["完了", GREEN]];
    flow.forEach(([t, col], i) => {
      const x = 5.95 + i * 1.68;
      s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 2.25, w: 1.75, h: 0.65, fill: { color: col }, line: { color: WHITE, width: 1.5 }, objectName: t + " の段" });
      text(s, t, { x: x + (i === 0 ? 0.15 : 0.4), y: 2.25, w: 1.1, h: 0.65, fontSize: 15, bold: true, color: WHITE, valign: "middle", align: "center" });
    });
    s.addShape(pres.shapes.LINE, { x: 7.7, y: 3.05, w: 3.35, h: 0, line: { color: BLUE, width: 2, beginArrowType: "triangle", endArrowType: "triangle" }, objectName: "眠らせない範囲" });
    text(s, "この間は、設定に関係なく眠らせない", { x: 7.2, y: 3.12, w: 4.4, h: 0.35, fontSize: 13, bold: true, color: BLUE, align: "center" });
    const items = [
      ["FaMoon", BLUE, "スリープを止める", "電源設定は変えずに、取得・検証の間は必ず"],
      ["FaVolumeUp", GREEN, "終わったら声で知らせる", "画面を見ていなくても分かる"],
      ["FaFileAlt", RED, "途中で止まったら .partial", "完成した名前にしない。INCOMPLETE.txt も出す"],
    ];
    items.forEach(([ic, col, ttl, body], i) => {
      const y = 3.7 + i * 0.85;
      iconCircle(s, ic, 5.95, y, 0.6, col, ttl);
      text(s, runs(ttl), { x: 6.75, y: y - 0.04, w: 6.0, h: 0.38, fontSize: 16, bold: true, color: NAVY });
      text(s, runs(body), { x: 6.75, y: y + 0.33, w: 6.0, h: 0.35, fontSize: 13 });
    });
    text(s, "ふたを閉じる・電源ボタンは止められない。AC 電源につなぎ、ふたは開けたままに。", { x: 5.95, y: 6.35, w: 6.78, h: 0.4, fontSize: 12.5, color: MUTED });
    s.addNotes("取得中にスリープすると、USB の保存先や取得元が切れて止まります。スリープは電源設定を変えれば防げますが、取得の前に変えるのを忘れがちです。終わったと思っていたら止まっていた、が一番怖いところです。S-Imager は PC の電源設定を変えずに、取得と検証の間は必ずスリープを止め、終わったら声で知らせ、途中で止まったものは完成した名前にしません。");
  }

  // ---- 5 クイズ
  {
    const s = content("落とし穴図鑑", "クイズ：保存先をデスクトップにすると、S-Imager は？");
    const opts = [
      ["A", BLUE, "注意を出して、\nそのまま続ける"],
      ["B", AMBER, "確認画面で「はい」を\n押せば続ける"],
      ["C", RED, "そもそも\n開始できない"],
    ];
    opts.forEach(([k, col, t], i) => {
      const x = 0.6 + i * 4.11;
      card(s, x, 1.6, 3.91, 3.9, TINT, "選択肢 " + k);
      s.addShape(pres.shapes.OVAL, { x: x + (3.91 - 1.3) / 2, y: 1.95, w: 1.3, h: 1.3, fill: { color: col }, line: { color: col, width: 0 }, objectName: "選択肢の丸 " + k });
      text(s, k, { x: x + (3.91 - 1.3) / 2, y: 1.95, w: 1.3, h: 1.3, fontSize: 48, bold: true, color: WHITE, align: "center", valign: "middle" });
      text(s, t, { x: x + 0.25, y: 3.6, w: 3.41, h: 1.5, fontSize: 21, bold: true, color: NAVY, align: "center", valign: "middle" });
    });
    iconCircle(s, "FaDesktop", 0.6, 5.85, 0.75, NAVY, "デスクトップ");
    text(s, "ヒント：デスクトップはどのディスクにある？　答えは次のページ。", { x: 1.55, y: 5.85, w: 11.1, h: 0.75, fontSize: 18, bold: true, color: MUTED, valign: "middle" });
    s.addNotes("ここでクイズです。保存先を対象の PC のデスクトップにしてしまったら、S-Imager はどうするでしょう。A、B、C のどれだと思いますか。");
  }

  // ---- 6 No.003 デスクトップ
  {
    const s = content("落とし穴図鑑", "No.003　足元に保存（クイズの答えは C）");
    zukanCard(s, "003", "足元に保存", "FaDesktop", RED,
      [["出現", "急いでいる現場"], ["発覚", "後でログを見直したとき"], ["危険度", stars(5)]],
      "証拠のディスクに書いてた…");
    cure(s);
    stamp(s, 10.95, 1.2, 1.75, 0.75, "封印", GREEN, 24);
    const chain = [["保存先", "デスクトップ", NAVY], ["ボリューム", "C:", NAVY], ["物理ディスク", "ディスク 0", RED]];
    chain.forEach(([lbl, val, col], i) => {
      const x = 5.95 + i * 1.75;
      card(s, x, 2.25, 1.5, 1.15, TINT, lbl + " の枠");
      text(s, lbl, { x: x + 0.12, y: 2.33, w: 1.3, h: 0.3, fontSize: 11, color: MUTED });
      text(s, val, { x: x + 0.12, y: 2.65, w: 1.3, h: 0.6, fontSize: 15, bold: true, color: col, valign: "middle" });
      if (i < 2) arrowRight(s, x + 1.5, 2.7, "たどる矢印 " + (i + 1), 0.25);
    });
    text(s, "＝", { x: 11.15, y: 2.45, w: 0.3, h: 0.7, fontSize: 26, bold: true, color: RED, align: "center", valign: "middle" });
    card(s, 11.45, 2.25, 1.28, 1.15, "FBE9E9", "取得元の枠");
    text(s, "取得元", { x: 11.55, y: 2.33, w: 1.1, h: 0.3, fontSize: 11, color: MUTED });
    text(s, "ディスク 0", { x: 11.55, y: 2.65, w: 1.1, h: 0.6, fontSize: 15, bold: true, color: RED, valign: "middle" });
    pill(s, 5.95, 3.65, 6.78, 0.6, "UNSAFE　→　取得を開始できない（正解は C）", RED, "判定", 16);
    const items = [
      ["FaShieldAlt", BLUE, "物理ディスクまでたどる", "保存先・作業フォルダ・ログ・TEMP を、物理ディスクで照合"],
      ["FaBan", RED, "「はい」で続ける道はない", "同じ物理ディスクなら別のパーティションでも不可。判定できないときも不可"],
    ];
    items.forEach(([ic, col, ttl, body], i) => {
      const y = 4.5 + i * 1.1;
      iconCircle(s, ic, 5.95, y, 0.6, col, ttl);
      text(s, ttl, { x: 6.75, y: y - 0.04, w: 6.0, h: 0.38, fontSize: 16, bold: true, color: NAVY });
      text(s, body, { x: 6.75, y: y + 0.33, w: 6.0, h: 0.6, fontSize: 13 });
    });
    s.addNotes("答えは C、そもそも開始できません。デスクトップは C: にあり、C: は取得元と同じ物理ディスク 0 です。S-Imager は保存先を物理ディスクまでたどって照合し、同じなら開始させません。確認画面で『はい』を押して続ける、という道も作っていません。");
  }

  // ---- 7 No.004 2 本目
  {
    const s = content("落とし穴図鑑", "No.004　隠れた 2 台目");
    zukanCard(s, "004", "隠れた\n2 台目", "FaHdd", AMBER,
      [["出現", "ディスクが 2 台ある PC"], ["発覚", "解析で「データが足りない」"], ["危険度", stars(4)]],
      "ディスク、もう 1 台\nあったの！？");
    cure(s);
    stamp(s, 10.75, 1.2, 1.95, 0.75, "要注意", AMBER, 22);
    text(s, "一覧に全部並ぶので、数えれば気付ける", { x: 5.95, y: 2.2, w: 6.78, h: 0.45, fontSize: 17, bold: true, color: NAVY });
    const hdr = ["ディスク", "接続", "容量", "実行元"];
    const cx = [6.15, 7.75, 8.85, 9.95];
    const cw = [1.5, 1.0, 1.0, 1.6];
    hdr.forEach((h, i) => text(s, h, { x: cx[i], y: 2.75, w: cw[i], h: 0.3, fontSize: 12, color: MUTED }));
    const rows = [["ディスク 0", "NVMe", "1 TB", ""], ["ディスク 1", "SATA", "2 TB", ""], ["ディスク 2", "USB", "4 TB", "S-Imager"]];
    rows.forEach((r, k) => {
      const y = 3.08 + k * 0.52;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.95, y, w: 6.78, h: 0.44, rectRadius: 0.06, fill: { color: k === 1 ? "FDF4E1" : WHITE }, line: { color: k === 1 ? AMBER : "D5DCE8", width: k === 1 ? 1.5 : 0.75 }, objectName: "一覧の行 " + (k + 1) });
      r.forEach((v, i) => {
        if (i === 3 && v) s.addShape(pres.shapes.RECTANGLE, { x: cx[i] - 0.08, y: y + 0.07, w: 1.05, h: 0.3, fill: { color: "FFD8A8" }, line: { color: "FFD8A8", width: 0 }, objectName: "実行元の印" });
        text(s, v, { x: cx[i], y, w: cw[i], h: 0.44, fontSize: 13, bold: i === 0, valign: "middle", color: k === 1 && i === 0 ? AMBER : INK });
      });
      if (k === 1) text(s, "← 見落としがち", { x: 11.35, y, w: 1.35, h: 0.44, fontSize: 13, bold: true, color: AMBER, valign: "middle" });
    });
    text(s, "S-Imager の USB には「実行元」の印。残りの内蔵ディスクを数えられる。", { x: 5.95, y: 4.7, w: 6.78, h: 0.4, fontSize: 13 });
    card(s, 5.95, 5.25, 6.78, 1.5, "E8F5EE", "S-One Imager の枠");
    iconCircle(s, "FaCopy", 6.15, 5.45, 0.65, GREEN, "S-One Imager");
    text(s, "全部まとめて取るなら S-One Imager", { x: 7.0, y: 5.4, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    text(s, "同じエンジンで、内蔵ディスクを全部続けて取る。操作はボタン 1 つ。", { x: 7.0, y: 5.85, w: 5.6, h: 0.75, fontSize: 13 });
    s.addNotes("この落とし穴だけは『要注意』です。S-Imager の物理保全は 1 回で 1 台で、2 台目があっても自動では止めません。ただ、取得元の一覧に全部の物理ディスクが並び、S-Imager の USB には実行元の印が付くので、数えれば気付けます。全部まとめて取るなら S-One Imager を使います。");
  }

  // ---- 8 上級編
  pres.addSection({ title: "上級編" });
  {
    const s = content("上級編", "上級編：知らないと手が出ない 4 つ");
    const items = [
      ["01", "FaKey", AMBER, "鍵のない BitLocker", "回復キーが取れなくても暗号化されている", "メモリから鍵を探す", "ロック解除中なら復号済みを取る"],
      ["02", "FaMicrochip", PURPLE, "消える鍵", "WeChat などの鍵はメモリの中。電源を切ると消える", "メモリを先に取る判断", "ディスクより先にメモリを保存"],
      ["03", "FaLifeRing", RED, "読めないセクタ", "エラーで止まって取れないディスク", "ddrescue などのコマンド", "レスキュー保全を画面で（次のページ）"],
      ["04", "FaUsb", BLUE, "名無しの USB", "どの機器だったかを示す ID が残らない", "どこを見れば分かるか", "インスタンス ID を自動で探して保全ログに"],
    ];
    const w = 5.94, h = 2.55, gx = 0.25, gy = 0.2;
    items.forEach(([no, ic, col, ttl, desc, need, fix], i) => {
      const x = 0.6 + (i % 2) * (w + gx), y = 1.4 + Math.floor(i / 2) * (h + gy);
      card(s, x, y, w, h, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.25, y + 0.22, 0.75, col, ttl);
      text(s, "上級 " + no, { x: x + 1.2, y: y + 0.18, w: 2.0, h: 0.3, fontSize: 12, bold: true, color: col });
      text(s, ttl, { x: x + 1.2, y: y + 0.48, w: 4.5, h: 0.5, fontSize: 21, bold: true, color: NAVY });
      text(s, desc, { x: x + 0.3, y: y + 1.1, w: w - 0.6, h: 0.35, fontSize: 13.5 });
      pill(s, x + 0.3, y + 1.55, 1.2, 0.36, "必要な知識", MUTED, "必要な知識の札", 11);
      text(s, need, { x: x + 1.6, y: y + 1.55, w: w - 1.9, h: 0.36, fontSize: 13.5, bold: true, valign: "middle" });
      pill(s, x + 0.3, y + 2.02, 1.2, 0.36, "S-Imager", GREEN, "S-Imager の札", 11);
      text(s, fix, { x: x + 1.6, y: y + 2.02, w: w - 1.9, h: 0.36, fontSize: 13.5, color: GREEN, bold: true, valign: "middle" });
    });
    s.addNotes("こちらは失敗というより、知識がないとそもそも手が出ないものです。回復キーがない BitLocker、メモリの中の鍵、エラーのあるディスク、USB の記録。どれも S-Imager の画面の中で、知識なしに対応できるようにしています。");
  }

  // ---- 9 呪文とボタン
  {
    const s = content("上級編", "読めないセクタ：呪文はいらない、ボタンでいい");
    card(s, 0.6, 1.45, 5.6, 3.1, "1E1E1E", "コマンドの枠");
    text(s, "コマンドで救出する場合", { x: 0.85, y: 1.6, w: 5.1, h: 0.4, fontSize: 15, bold: true, color: "AEB8CC" });
    text(s, "$ ddrescue -n /dev/sdb disk.img disk.map\n$ ddrescue -d -r3 /dev/sdb disk.img disk.map", { x: 0.85, y: 2.15, w: 5.2, h: 1.0, fontSize: 14, color: "7CE38B", fontFace: "Consolas", lang: "en-US" });
    text(s, "オプション・マップファイル・\n読み直す回数を、自分で組み立てる。", { x: 0.85, y: 3.45, w: 5.1, h: 0.9, fontSize: 14, color: WHITE });
    arrowRight(s, 6.4, 2.8, "矢印", 0.4);
    card(s, 7.0, 1.45, 5.73, 3.1, "E8F5EE", "レスキュー保全の枠");
    text(s, "S-Imager のレスキュー保全", { x: 7.25, y: 1.6, w: 5.2, h: 0.4, fontSize: 15, bold: true, color: NAVY });
    s.addText("レスキュー保全を開始", { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.1, x: 7.6, y: 2.2, w: 4.5, h: 0.8, fill: { color: BLUE }, line: { color: BLUE, width: 0 },
      color: WHITE, bold: true, fontSize: 20, align: "center", valign: "middle", margin: 0, fontFace: FONT, lang: "ja-JP", objectName: "開始ボタンの絵" });
    text(s, "取得元を選んで押すだけ。読む順番は S-Imager が進める。", { x: 7.25, y: 3.45, w: 5.25, h: 0.9, fontSize: 14 });
    const steps = [["Copy", "読める所から"], ["Trim", "端を詰める"], ["Scrape", "細かく読む"], ["Retry", "読み直す"]];
    steps.forEach(([t, sub], i) => {
      const x = 0.6 + i * 3.0;
      s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 4.8, w: 3.05, h: 0.65, fill: { color: [BLUE, PURPLE, AMBER, RED][i] }, line: { color: WHITE, width: 1.5 }, objectName: t + " の段" });
      text(s, t, { x: x + (i === 0 ? 0.3 : 0.55), y: 4.8, w: 1.2, h: 0.65, fontSize: 17, bold: true, color: WHITE, valign: "middle" });
      text(s, sub, { x: x + (i === 0 ? 1.45 : 1.65), y: 4.8, w: 1.35, h: 0.65, fontSize: 12, color: WHITE, valign: "middle" });
    });
    const items = [["FaMap", "中断しても続きから"], ["FaPlug", "切断されても自動で再開"], ["FaListUl", "読めなかったファイルの一覧"]];
    items.forEach(([ic, ttl], i) => {
      const x = 0.6 + i * 4.125;
      iconCircle(s, ic, x, 5.75, 0.55, NAVY, ttl);
      text(s, ttl, { x: x + 0.7, y: 5.75, w: 3.3, h: 0.55, fontSize: 15, bold: true, color: NAVY, valign: "middle" });
    });
    text(s, "読めなかった箇所はゼロで埋め、位置・セクタ数・エラーを保全ログに記録します。", { x: 0.6, y: 6.45, w: 12.13, h: 0.35, fontSize: 12.5, color: MUTED });
    s.addNotes("エラーのあるディスクは、ddrescue のようなコマンドを使えば取れますが、呪文のようなオプションを組み立てる知識が要ります。S-Imager のレスキュー保全は、同じ考え方の段階的な読み取りを、ボタンを押すだけで進めます。中断や切断からの再開、読めなかったファイルの一覧も出します。");
  }

  // ---- 10 図鑑コンプリート
  pres.addSection({ title: "まとめ" });
  {
    const s = content("まとめ", "図鑑コンプリート：8 つ中 7 つを封印");
    const all = [
      ["No.001", "読めないイメージ", "FaLock", PURPLE, true],
      ["No.002", "途中で眠る", "FaMoon", BLUE, true],
      ["No.003", "足元に保存", "FaDesktop", RED, true],
      ["No.004", "隠れた 2 台目", "FaHdd", AMBER, false],
      ["上級 01", "鍵のない BitLocker", "FaKey", AMBER, true],
      ["上級 02", "消える鍵", "FaMicrochip", PURPLE, true],
      ["上級 03", "読めないセクタ", "FaLifeRing", RED, true],
      ["上級 04", "名無しの USB", "FaUsb", BLUE, true],
    ];
    const w = 2.88, h = 2.3, gx = 0.2, gy = 0.25;
    all.forEach(([no, name, ic, col, ok], i) => {
      const x = 0.6 + (i % 4) * (w + gx), y = 1.45 + Math.floor(i / 4) * (h + gy);
      card(s, x, y, w, h, NAVY, name + " のカード");
      text(s, no, { x: x + 0.2, y: y + 0.18, w: 1.6, h: 0.3, fontSize: 12, bold: true, color: AMBER });
      iconCircle(s, ic, x + w - 0.85, y + 0.18, 0.65, col, name);
      text(s, name, { x: x + 0.2, y: y + 0.9, w: w - 0.4, h: 0.5, fontSize: 17, bold: true, color: WHITE });
      stamp(s, x + 0.55, y + 1.5, 1.75, 0.58, ok ? "封印" : "要注意", ok ? GREEN : AMBER, 18);
    });
    text(s, "封印：S-Imager の画面の中で防げる　　要注意：一覧で気付けるが、自動では止めない", { x: 0.6, y: 6.45, w: 12.13, h: 0.35, fontSize: 13, color: MUTED });
    s.addNotes("8 つの落とし穴のうち 7 つは、S-Imager の画面の中で防げます。隠れた 2 台目だけは、一覧で気付けますが自動では止めないので、台数を数えてから始めてください。");
  }

  // ---- 11 締め
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "まとめ" });
    s.addText("判断を、画面に入れる", { placeholder: "title", lang: "ja-JP" });
    s.addText("知識がなくても、同じ保全ができるように", { placeholder: "body", lang: "ja-JP" });
    const rows = [
      ["FaPowerOff", AMBER, "電源を切る前に、メモリ・回復キー・ディスクを 1 回で取る"],
      ["FaShieldAlt", BLUE, "証拠のディスクへの保存は、開始前に止める"],
      ["FaLifeRing", RED, "壊れかけの媒体も、コマンドなしで救出する"],
    ];
    rows.forEach(([ic, col, t], i) => {
      const y = 4.2 + i * 0.75;
      iconCircle(s, ic, 0.8, y, 0.55, col, "まとめ " + (i + 1));
      text(s, t, { x: 1.6, y, w: 8.4, h: 0.55, fontSize: 20, color: WHITE, valign: "middle" });
    });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 1.9, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("落とし穴の多くは、やる気や知識が足りないからではなく、判断を現場の人に任せていたからできていました。S-Imager は、その判断を画面と手順に入れています。");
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
