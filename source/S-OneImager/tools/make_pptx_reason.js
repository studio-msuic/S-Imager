// 「ボタン 1 つにする理由」のプレゼンを作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_reason.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const SHOTS = path.join(ROOT, "docs", "screenshots");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-OneImager_ボタン1つにする理由.pptx"));
const { applyTheme } = require(process.argv[3]);

const FONT = "BIZ UDPゴシック";
const THEME = {
  name: "S-One Imager",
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
pres.title = "S-One Imager：ボタン 1 つにする理由";
const C = pres.SchemeColor;
const NAVY = C.text2, INK = C.text1, WHITE = C.background1, TINT = C.background2;
const BLUE = C.accent1, AMBER = C.accent2, GREEN = C.accent3, RED = C.accent4, MUTED = C.accent6;

const icons = {};
async function loadIcons(names) {
  for (const n of names) {
    const svg = RDS.renderToStaticMarkup(React.createElement(fa[n], { color: "#FFFFFF", size: 256 }));
    const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
    icons[n] = "image/png;base64," + buf.toString("base64");
  }
}

function iconCircle(s, name, x, y, d, fill, label) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: label + " の丸" });
  const k = d * 0.52;
  s.addImage({ data: icons[name], x: x + (d - k) / 2, y: y + (d - k) / 2, w: k, h: k, altText: label, objectName: label + " のアイコン" });
}

function numCircle(s, n, x, y, d, fill) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: "番号 " + n });
  text(s, String(n), { x, y, w: d, h: d, fontSize: Math.round(d * 34), bold: true, color: WHITE, align: "center", valign: "middle" });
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

function shot(s, name, x, y, w, alt) {
  const h = w * 300 / 720;
  s.addImage({ path: path.join(SHOTS, name + ".png"), x, y, w, h, altText: alt, objectName: "画面 " + name });
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { type: "none" }, line: { color: "C9D2E3", width: 1 }, objectName: "画面の枠 " + name });
  return h;
}


pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: NAVY },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.5, w: 11.7, h: 1.3, fontSize: 50, bold: true, color: WHITE, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.0, w: 11.7, h: 0.8, fontSize: 26, bold: true, color: AMBER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 28, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "S-One Imager：ボタン 1 つにする理由", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

const BL_COLS = [
  ["FaMobileAlt", RED, "FBE9E9", "スマホ（決定の事案）", [["本人", "ロックを外すだけ"], ["捜査機関", "中身を抽出する"]], "違法とされた"],
  ["FaLock", AMBER, "FDF4E1", "BitLocker で\n同じ形にすると", [["本人", "回復キーを伝える・\nログインするだけ"], ["捜査機関", "ディスクを取得して復号する"]], "「ロックを外すだけ」と\n同じ形にならないか？"],
  ["FaLaptop", GREEN, "E8F5EE", "S-One Imager なら", [["本人", "ログインした自分の PC で\nボタンを押す"], ["USB に残る", "暗号化のままのディスク全体\n＋復号済みのボリューム\n＋回復キー"]], "復号まで、\n本人の操作の中で終わる"],
];

function bitlockerSlide(section, title, n, notes, footnote) {
  const s = content(section, title);
  const g = 0.29, w = (12.13 - g * (n - 1)) / n;
  BL_COLS.slice(0, n).forEach(([ic, col, fill, ttl, rows, foot], i) => {
    const x = 0.6 + i * (w + g);
    card(s, x, 1.45, w, 4.85, fill, ttl + " の枠");
    iconCircle(s, ic, x + 0.25, 1.65, 0.75, col, ttl);
    text(s, ttl, { x: x + 1.1, y: 1.65, w: w - 1.25, h: 0.75, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
    rows.forEach(([who, what], j) => {
      const y = 2.65 + j * 1.15;
      text(s, who, { x: x + 0.3, y, w: w - 0.6, h: 0.32, fontSize: 13, bold: true, color: col });
      text(s, what, { x: x + 0.3, y: y + 0.34, w: w - 0.6, h: 0.85, fontSize: 15 });
    });
    s.addShape(pres.shapes.LINE, { x: x + 0.3, y: 5.12, w: w - 0.6, h: 0, line: { color: col, width: 1.5 }, objectName: ttl + " の区切り" });
    text(s, foot, { x: x + 0.3, y: 5.25, w: w - 0.6, h: 0.95, fontSize: 16, bold: true, color: col });
    if (i < n - 1) text(s, "→", { x: x + w - 0.02, y: 3.4, w: g + 0.04, h: 0.5, fontSize: 20, bold: true, color: MUTED, align: "center", valign: "middle" });
  });
  if (footnote) text(s, footnote, { x: 0.6, y: 6.45, w: 12.13, h: 0.45, fontSize: 12, color: MUTED });
  s.addNotes(notes);
}
async function build() {
  await loadIcons(["FaGavel", "FaUserShield", "FaQuestionCircle", "FaEnvelope", "FaCopy", "FaBolt", "FaHandPointer",
    "FaClipboardList", "FaBan", "FaCheckCircle", "FaUsb", "FaLanguage", "FaCogs", "FaUserTie", "FaMobileAlt", "FaLock", "FaLaptop"]);

  // ---- 1 表紙
  pres.addSection({ title: "問い" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "問い" });
    s.addText("なぜ「ボタン 1 つ」なのか", { placeholder: "title", lang: "ja-JP" });
    s.addText("仕組みを知らなくても、押せばコピーできる", { placeholder: "body", lang: "ja-JP" });
    text(s, "S-One Imager と電磁的記録提供命令", { x: 0.8, y: 4.0, w: 11.0, h: 0.45, fontSize: 18, color: WHITE });
    text(s, "2026年12月", { x: 0.8, y: 4.55, w: 9.0, h: 0.4, fontSize: 14, color: TINT });
    s.addNotes("FTK Imager を少し習った人でも、全部は理解できません。命令を受けた普通の人なら「知らない」と言えます。そのために、ボタン 1 つで完全コピーができるこのツールがあります。");
  }

  // ---- 2 要件
  {
    const s = content("問い", "提供命令で求められること");
    card(s, 0.6, 1.45, 5.9, 4.5, "FBE9E9", "違法とされた形の枠");
    iconCircle(s, "FaBan", 0.9, 1.75, 0.85, RED, "違法とされた形");
    text(s, "違法とされた形", { x: 1.95, y: 1.85, w: 4.3, h: 0.6, fontSize: 21, bold: true, color: RED, valign: "middle" });
    text(s, [
      { text: "本人はスマホのロックを外すだけ", options: { bullet: true, breakLine: true } },
      { text: "データの抽出は捜査機関がする", options: { bullet: true } },
    ], { x: 0.95, y: 2.95, w: 5.3, h: 1.3, fontSize: 18, paraSpaceAfter: 10 });
    text(s, "提供の行為を本人がしていない", { x: 0.95, y: 4.6, w: 5.3, h: 0.9, fontSize: 18, bold: true, color: NAVY });
    card(s, 6.83, 1.45, 5.9, 4.5, "E7EEFB", "求められることの枠");
    iconCircle(s, "FaGavel", 7.13, 1.75, 0.85, BLUE, "求められること");
    text(s, "求められること", { x: 8.18, y: 1.85, w: 4.3, h: 0.6, fontSize: 21, bold: true, color: BLUE, valign: "middle" });
    text(s, [
      { text: "提供の行為は本人が行う", options: { bullet: true, breakLine: true } },
      { text: "何をすべきかが明確", options: { bullet: true, breakLine: true } },
      { text: "社会通念上、履行できる", options: { bullet: true } },
    ], { x: 7.18, y: 2.95, w: 5.3, h: 1.9, fontSize: 18, paraSpaceAfter: 10 });
    text(s, "本人が自分で、最後までできる操作が要る", { x: 7.18, y: 4.95, w: 5.3, h: 0.9, fontSize: 18, bold: true, color: NAVY });
    text(s, "最高裁決定 令和8年11月30日（令和8年(し)789・797）", { x: 0.6, y: 6.25, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("決定は、ロック解除だけ本人にさせて抽出を捜査機関が行う形を違法としました。提供は本人が行うもので、何をすべきかが明確で、社会通念上履行できることが求められます。");
  }

  // ---- 3 BitLocker の問い
  bitlockerSlide("問い", "問い：元はスマホの話。BitLocker のパソコンならどうなる？", 2,
    "決定はスマホの事案で、本人がロックを外すだけで抽出は捜査機関、という形を違法としました。パソコンの BitLocker で、本人に回復キーを言わせたりログインさせたりするだけで、取得と復号を捜査機関がするなら、同じ形にならないかが問題になります。");
  // ---- 4 FTK Imager で本人が決めること
  {
    const s = content("問い", "FTK Imager でコピーするとき、本人が決めること");
    const rows = [
      ["取得元の種類", "Physical Drive・Logical Drive・\nImage File・Contents of a Folder"],
      ["対象のディスク", "PHYSICALDRIVE0・1 … の一覧から、内蔵ディスクを見分ける"],
      ["保存形式", "Raw (dd) ／ SMART ／ E01 ／ AFF"],
      ["分割と圧縮", "Image Fragment Size（既定 1500 MB）、圧縮レベル 0〜9"],
      ["照合と暗号化", "Verify images after they are created、AD・AFF 暗号化"],
      ["事件情報と保存先", "Case Number・Evidence Number・Examiner、保存先"],
    ];
    rows.forEach(([ttl, body], i) => {
      const y = 1.4 + i * 0.72;
      card(s, 0.6, y, 8.1, 0.62, TINT, ttl + " の行");
      text(s, ttl, { x: 0.8, y, w: 2.2, h: 0.62, fontSize: 16, bold: true, color: NAVY, valign: "middle" });
      text(s, runs(body), { x: 2.95, y, w: 5.65, h: 0.62, fontSize: 12.5, valign: "middle" });
    });
    card(s, 9.0, 1.4, 3.73, 4.94, NAVY, "数字の枠");
    text(s, "24", { x: 9.0, y: 1.7, w: 3.73, h: 1.3, fontSize: 72, bold: true, color: AMBER, align: "center", valign: "middle" });
    text(s, "公式ガイドの\nイメージ作成の手順", { x: 9.2, y: 3.05, w: 3.33, h: 0.9, fontSize: 16, color: WHITE, align: "center" });
    text(s, "画面は英語。\n日本語にするには\nレジストリの設定が要る", { x: 9.2, y: 4.25, w: 3.33, h: 1.4, fontSize: 15, color: TINT, align: "center" });
    text(s, "少し習った人でも、全部は理解できない。\n命令を受けた普通の人なら「知らない」と言える。", { x: 0.6, y: 5.78, w: 8.1, h: 0.78, fontSize: 17, bold: true, color: RED });
    text(s, "出典: FTK Imager User Guide（同梱 PDF）「Imaging Complete Drives or Partitions」pp.36–40。暗号化されたドライブは論理でなく物理で取るよう注意書きがある。", { x: 0.6, y: 6.6, w: 12.13, h: 0.35, fontSize: 11, color: MUTED });
    s.addNotes("FTK Imager では、取得元の種類、対象ディスク、形式、分割、照合、事件情報を本人が選ぶことになります。公式ガイドの手順は 24 段階あり、選び方を誤ると証拠の価値が変わります。暗号化されたドライブは物理で取れ、という注意も、知らなければ守れません。");
  }

  // ---- 5 仕組みを知らなくても使える
  pres.addSection({ title: "考え方" });
  {
    const s = content("考え方", "仕組みを知らなくても、ボタンは押せる");
    const cols = [
      ["FaEnvelope", BLUE, "メールの送信", "通信の仕組みを知らなくても、\n送信を押せば届く"],
      ["FaCopy", GREEN, "コピー機", "感光や転写の仕組みを知らなくても、書類は写せる"],
      ["FaBolt", AMBER, "ディスクのコピー", "電気信号がどう動いているかは、作った人でも全部は説明できない。それでもコピーはできる"],
    ];
    cols.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * 4.11;
      card(s, x, 1.45, 3.91, 3.6, TINT, ttl + " の枠");
      iconCircle(s, ic, x + (3.91 - 1.0) / 2, 1.75, 1.0, col, ttl);
      text(s, ttl, { x: x + 0.25, y: 2.95, w: 3.41, h: 0.5, fontSize: 20, bold: true, color: NAVY, align: "center" });
      text(s, body, { x: x + 0.3, y: 3.55, w: 3.31, h: 1.4, fontSize: 15, align: "center" });
    });
    card(s, 0.6, 5.35, 12.13, 1.3, NAVY, "結論の枠");
    text(s, "求められているのは「どう動くか」の理解ではなく、「何をするか」が決まっていること", { x: 0.9, y: 5.35, w: 11.53, h: 1.3, fontSize: 21, bold: true, color: WHITE, valign: "middle", align: "center" });
    s.addNotes("仕組みが分からないことは、操作ができない理由になりません。ディスクの中で電気信号がどう扱われているかは誰にも説明しきれませんが、コピーのボタンは押せます。要件の『明確』は、何をするかの明確さです。");
  }

  // ---- 6 比べる
  pres.addSection({ title: "S-One Imager" });
  {
    const s = content("S-One Imager", "同じ「完全コピー」でも、本人にできるかが違う");
    const hdr = { bold: true, color: "FFFFFF", fill: { color: "0F1E3D" }, fontSize: 17 };
    const cell = (t, o) => ({ text: t, options: Object.assign({ fontSize: 15, color: "1A2233", valign: "middle" }, o || {}) });
    const red = { color: "B03030" }, green = { color: "177A42", bold: true };
    const rows = [
      [cell("", hdr), cell("FTK Imager", hdr), cell("S-One Imager", hdr)],
      [cell("本人が決めること", { bold: true }), cell("取得元・形式・分割・照合・事件情報・保存先", red), cell("なし（ボタン 1 つ）", green)],
      [cell("手順", { bold: true }), cell("公式ガイドで 24 段階", red), cell("差して起動 → 押す → 抜いて渡す", green)],
      [cell("画面の言語", { bold: true }), cell("英語（日本語はレジストリの設定が要る）", red), cell("Windows の表示言語に合わせる", green)],
      [cell("選び方を誤ると", { bold: true }), cell("足りないコピー・読めないコピーになりうる", red), cell("選ぶ場面がない", green)],
      [cell("「知らない」と言えるか", { bold: true }), cell("言える", red), cell("言いにくい", green)],
    ];
    s.addTable(rows, { x: 0.6, y: 1.5, w: 12.13, colW: [3.0, 4.6, 4.53], rowH: 0.78, border: { type: "solid", pt: 0.75, color: "D5DCE8" }, fontFace: FONT, margin: 0.12 });
    text(s, "コピーの中身は同じ E01（読み直して照合）。違うのは、本人に判断を求めるかどうか。", { x: 0.6, y: 6.4, w: 12.13, h: 0.4, fontSize: 14, color: MUTED });
    s.addNotes("取る中身はどちらも完全コピーです。違うのは、本人に判断を求めるかどうかです。FTK Imager を使えと命じても、本人は知らないと言えます。ボタン 1 つなら、知らないとは言いにくくなります。");
  }

  // ---- 7 本人がすること
  {
    const s = content("S-One Imager", "本人がすることは 3 つだけ：命令文に書ける");
    const steps = [
      ["USB を差して起動", "渡された USB の中の\nS-OneImager.exe を\nダブルクリック。\nWindows の確認画面では「はい」。", null],
      ["ボタンを押す", "「ディスクの完全コピーを作成します」を押す。あとは待つだけ。", "2_ready"],
      ["閉じて提出", "「完全コピーを作成しました」と\n出たら、ウィンドウを閉じて\nUSB を抜き、提出する。", "5_done"],
    ];
    const w = 3.9, g = 0.215;
    steps.forEach(([ttl, body, img], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.45, w, 5.25, TINT, ttl + " の枠");
      numCircle(s, i + 1, x + 0.25, 1.7, 0.6, BLUE);
      text(s, ttl, { x: x + 1.0, y: 1.7, w: w - 1.2, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
      text(s, runs(body), { x: x + 0.25, y: 2.5, w: w - 0.5, h: 1.3, fontSize: 15 });
      if (img) {
        shot(s, img, x + 0.2, 4.15, w - 0.4, "S-One Imager の画面");
      } else {
        iconCircle(s, "FaUsb", x + (w - 1.4) / 2, 4.35, 1.4, BLUE, "USB");
      }
    });
    s.addNotes("本人にお願いすることは、差して起動する、ボタンを押す、終わったら抜いて渡す、の 3 つだけです。待つ間はふたを閉じないよう画面で案内します。これなら命令の中で、何をすべきかをそのまま書けます。");
  }

  // ---- 8 選ぶことは道具が決めてある
  {
    const s = content("S-One Imager", "FTK Imager で迷うところは、全部道具が決めてある");
    const hdr = { bold: true, color: "FFFFFF", fill: { color: "0F1E3D" }, fontSize: 16 };
    const cell = (t, o) => ({ text: t, options: Object.assign({ fontSize: 14, color: "1A2233", valign: "middle" }, o || {}) });
    const rows = [
      [cell("FTK Imager で本人が決めること", hdr), cell("S-One Imager の決め方", hdr)],
      [cell("取得元の種類・対象のディスク", { bold: true }), cell("内蔵ディスクを全部、ディスク全体で（外付け・仮想・この USB は自動で外す）")],
      [cell("保存形式・圧縮", { bold: true }), cell("E01（Deflate）、MD5・SHA-1・SHA-256")],
      [cell("分割", { bold: true }), cell("USB が FAT32 なら 4095 MiB、NTFS・exFAT なら 50 GiB")],
      [cell("照合", { bold: true }), cell("必ず読み直して照合")],
      [cell("暗号化されたドライブ", { bold: true }), cell("BitLocker は暗号化のままのディスク全体＋復号済みボリューム＋回復キー")],
      [cell("保存先・ファイル名", { bold: true }), { text: runs("この USB の OneImager_<PC名>_<日時> フォルダに Disk<番号>.E01", { fontSize: 14, color: "1A2233" }), options: { valign: "middle" } }],
      [cell("画面の言語", { bold: true }), cell("Windows の表示言語に合わせる（日本語以外は英語）")],
    ];
    s.addTable(rows, { x: 0.6, y: 1.45, w: 12.13, colW: [4.3, 7.83], rowH: 0.6, border: { type: "solid", pt: 0.75, color: "D5DCE8" }, fontFace: FONT, margin: 0.1 });
    text(s, "選択肢を残すと、そこが「分からない」の理由になる。だから選ばせない。", { x: 0.6, y: 6.45, w: 12.13, h: 0.4, fontSize: 15, bold: true, color: NAVY });
    s.addNotes("FTK Imager で本人が迷うところを、S-One Imager ではすべてプログラムが決めています。選択肢を 1 つでも残すと、そこが『分からない』の理由になります。");
  }

  // ---- 9 BitLocker の答え
  bitlockerSlide("S-One Imager", "BitLocker のパソコンでも、復号まで本人の操作で終わる", 3,
    "BitLocker で本人に回復キーを言わせたりログインさせたりするだけでは、スマホの事案と同じ形になりかねません。S-One Imager では、本人がログインした自分のパソコンでボタンを押すと、暗号化のままのディスクに加えて、復号済みのボリュームと回復キーまで本人の操作の中で USB に保存します。",
    "対象はロックが解除されているボリューム（ふだんの起動とログインで C: は解除されている）。回復キーも保存するので、このパソコンの外でも中身を読める。");
  // ---- 10 本人の行為として残る・できなかったら区別できる
  {
    const s = content("S-One Imager", "本人の行為として残り、できなかった理由も残る");
    card(s, 0.6, 1.45, 5.9, 4.95, TINT, "本人の行為の枠");
    iconCircle(s, "FaHandPointer", 0.9, 1.75, 0.85, BLUE, "本人の行為");
    text(s, "コピーを始めるのは本人", { x: 1.95, y: 1.85, w: 4.4, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    text(s, "ロック解除だけでなく、コピーそのものを本人のボタン操作で始める。捜査機関が抽出する形とは違う。", { x: 0.95, y: 2.85, w: 5.3, h: 1.2, fontSize: 16 });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.95, y: 4.25, w: 5.25, h: 1.4, fill: { color: "F7F9FC" }, line: { color: "C9D2E3", width: 1 }, objectName: "操作記録の例の枠" });
    text(s, "操作記録.txt（例）\n[14:41:51] 「ディスクの完全コピーを作成します」が押されました\n[14:42:25] PhysicalDrive0: 取得完了 ／ 照合 PASS（一致）\n[14:42:45] すべて終了しました", { x: 1.1, y: 4.35, w: 5.0, h: 1.25, fontSize: 11.5, lineSpacingMultiple: 1.15 });
    card(s, 6.83, 1.45, 5.9, 4.95, TINT, "できなかったときの枠");
    iconCircle(s, "FaClipboardList", 7.13, 1.75, 0.85, AMBER, "できなかったとき");
    text(s, "できなかったら理由が残る", { x: 8.18, y: 1.85, w: 4.4, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    text(s, [
      { text: "USB から起動していない", options: { bullet: true, breakLine: true } },
      { text: "USB の空きが足りない", options: { bullet: true, breakLine: true } },
      { text: "安全確認が通らない", options: { bullet: true } },
    ], { x: 7.18, y: 2.85, w: 5.3, h: 1.5, fontSize: 16, paraSpaceAfter: 6 });
    text(s, "どれも何も書き込む前に止まり、\n「担当者に連絡してください」と出して\n理由を操作記録に残す。\n本人が従わなかったのか、道具や環境の\n問題なのかを、後から区別できる。", { x: 7.18, y: 4.3, w: 5.3, h: 1.95, fontSize: 15 });
    s.addNotes("コピーを始めるのは本人のボタン操作で、その時刻が操作記録に残ります。始められなかったときは、何も書かずに止まり、理由を残します。本人の不履行と、道具や環境の問題を区別できます。");
  }

  // ---- 11 まとめ
  pres.addSection({ title: "まとめ" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "まとめ" });
    s.addText("仕組みは知らなくていい", { placeholder: "title", lang: "ja-JP" });
    s.addText("何をするかが決まっていればいい", { placeholder: "body", lang: "ja-JP" });
    text(s, [
      { text: "FTK Imager は、少し習った人でも全部は理解できない → 命令を受けた人は「知らない」と言える", options: { bullet: true, breakLine: true } },
      { text: "S-One Imager は、選ぶことを全部道具が決め、本人はボタンを押すだけ", options: { bullet: true, breakLine: true } },
      { text: "コピーを始めるのは本人。できなかったときは理由が残る", options: { bullet: true, breakLine: true } },
      { text: "BitLocker も、復号済みのボリュームと回復キーまで本人の操作で残す", options: { bullet: true } },
    ], { x: 0.8, y: 4.0, w: 11.7, h: 2.3, fontSize: 18, color: WHITE, paraSpaceAfter: 8 });
    text(s, "技術面からの整理です。要件に当たるかの判断は法律の解釈によります。", { x: 0.8, y: 6.5, w: 11.7, h: 0.4, fontSize: 12, color: TINT });
    s.addNotes("電気信号の動きを説明できなくても、コピーのボタンは押せます。S-One Imager は、選ぶことをすべて道具の側で決め、本人の操作をボタン 1 つにしたものです。");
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
