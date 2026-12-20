// 失敗事例と対策の別版（ストーリー）「保全、任せてください」を作る。やる気のある人を落とし穴から守る筋。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_cases_story.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-Imager_失敗事例と対策_ストーリー版.pptx"));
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
pres.title = "保全、任せてください";
const C = pres.SchemeColor;
const NAVY = C.text2, INK = C.text1, WHITE = C.background1, TINT = C.background2;
const BLUE = C.accent1, AMBER = C.accent2, GREEN = C.accent3, RED = C.accent4, PURPLE = C.accent5, MUTED = C.accent6;

const icons = {};
async function loadIcons(names) {
  for (const n of names) {
    const svg = RDS.renderToStaticMarkup(React.createElement(fa[n], { color: "#FFFFFF", size: 256 }));
    const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
    icons[n] = "image/png;base64," + buf.toString("base64");
  }
}

function iconCircle(s, name, x, y, d, fill, label) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: (label || name) + " の丸" });
  const k = d * 0.52;
  s.addImage({ data: icons[name], x: x + (d - k) / 2, y: y + (d - k) / 2, w: k, h: k, altText: label || name, objectName: (label || name) + " のアイコン" });
}

function card(s, x, y, w, h, fill, name, line) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || TINT }, line: { color: line || fill || TINT, width: line ? 1.5 : 0 }, objectName: name || "カード" });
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

function bubble(s, x, y, w, h, t, o) {
  const opt = o || {};
  s.addText(t, { shape: pres.shapes.ROUNDED_RECTANGULAR_CALLOUT, x, y, w, h, fill: { color: opt.fill || WHITE }, line: { color: opt.line || NAVY, width: 1.5 },
    color: opt.color || NAVY, bold: true, fontSize: opt.fontSize || 17, align: "center", valign: "middle", margin: 0.1, fontFace: FONT, lang: "ja-JP", objectName: opt.name || "吹き出し" });
}

// 登場人物
const DEKITA = ["FaUserTie", BLUE, "デキ太"];

function person(s, who, x, y, d) {
  const [ic, col, name] = who;
  iconCircle(s, ic, x, y, d, col, name);
  text(s, name, { x: x - 0.3, y: y + d + 0.05, w: d + 0.6, h: 0.3, fontSize: 11, bold: true, color: col, align: "center" });
}

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: NAVY },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.5, w: 8.2, h: 1.4, fontSize: 52, bold: true, color: WHITE, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.05, w: 8.4, h: 0.7, fontSize: 24, bold: true, color: AMBER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 26, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "保全、任せてください（S-Imager）　※登場人物は架空です", options: { x: 0.6, y: 7.0, w: 7, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

// 1 話 = 3 コマ（やろうとしたこと・落とし穴・S-Imager が）＋しくみ
function episode(s, panels, how, howMark) {
  const w = 3.91, g = 0.2, y0 = 1.4, h = 3.75;
  const tags = ["やろうとしたこと", "落とし穴", "S-Imager が"];
  const tagCol = [BLUE, RED, GREEN];
  const fills = [TINT, "FBE9E9", "E8F5EE"];
  panels.forEach((p, i) => {
    const x = 0.6 + i * (w + g);
    card(s, x, y0, w, h, fills[i], "コマ " + (i + 1));
    pill(s, x + 0.2, y0 + 0.18, 1.9, 0.36, tags[i], tagCol[i], "コマの札 " + (i + 1), 12);
    if (p.who) {
      person(s, p.who, x + 0.3, y0 + 2.45, 0.8);
      bubble(s, x + 0.25, y0 + 0.75, w - 0.5, 1.45, p.say, { name: "セリフ " + (i + 1), line: p.who[1] });
      if (p.note) text(s, p.note, { x: x + 1.35, y: y0 + 2.5, w: w - 1.55, h: 1.0, fontSize: 13, color: MUTED, valign: "middle" });
    } else {
      iconCircle(s, p.icon, x + (w - 1.3) / 2, y0 + 0.8, 1.3, p.col, tags[i] + "の絵");
      text(s, p.say, { x: x + 0.25, y: y0 + 2.3, w: w - 0.5, h: 1.3, fontSize: 16, bold: true, color: i === 2 ? GREEN : NAVY, align: "center", valign: "middle" });
    }
    if (i < 2) text(s, "▶", { x: x + w - 0.02, y: y0 + 1.6, w: g + 0.04, h: 0.4, fontSize: 12, color: MUTED, align: "center", valign: "middle" });
  });
  card(s, 0.6, 5.35, 12.13, 1.45, TINT, "しくみの枠");
  pill(s, 0.85, 5.55, 2.2, 0.45, "しくみ", NAVY, "しくみの札", 14);
  if (howMark) pill(s, 0.85, 6.15, 2.2, 0.4, howMark[0], howMark[1], "注意", 12);
  text(s, runs(how), { x: 3.3, y: 5.45, w: 9.25, h: 1.25, fontSize: 16, valign: "middle" });
}

async function build() {
  await loadIcons(["FaUserTie", "FaMoon", "FaDesktop", "FaHdd", "FaKey", "FaMicrochip", "FaLifeRing", "FaUsb",
    "FaPowerOff", "FaShieldAlt"]);
  const RESCUE = ["FaShieldAlt", GREEN];

  // ---- 1 表紙
  pres.addSection({ title: "はじめに" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "はじめに" });
    s.addText("「保全、任せてください」", { placeholder: "title", lang: "ja-JP" });
    s.addText("やる気のある人を、落とし穴から守る話", { placeholder: "body", lang: "ja-JP" });
    text(s, "S-Imager v0.1.0　／　2026年12月", { x: 0.8, y: 3.95, w: 8.4, h: 0.4, fontSize: 15, color: TINT });
    text(s, "※登場人物は架空です。落とし穴は、現場で実際に起きた事例から。", { x: 0.8, y: 6.6, w: 9.0, h: 0.35, fontSize: 12, color: "AEB8CC" });
    iconCircle(s, "FaUserTie", 10.1, 2.5, 2.0, BLUE, "デキ太");
    bubble(s, 9.2, 0.8, 3.8, 1.2, "差し押さえして、\n保全しときます！", { fontSize: 18, line: BLUE, name: "表紙のセリフ" });
    s.addNotes("今日は、やる気のある担当者が、保全の落とし穴にはまらずに済む話をします。登場人物は架空ですが、落とし穴は現場で実際に起きたものです。");
  }

  // ---- 2 登場人物
  {
    const s = content("はじめに", "登場人物");
    card(s, 0.6, 1.4, 7.4, 5.4, TINT, "デキ太の枠");
    iconCircle(s, "FaUserTie", 0.95, 1.75, 1.6, BLUE, "デキ太");
    text(s, "デキ太", { x: 2.85, y: 1.8, w: 4.9, h: 0.6, fontSize: 28, bold: true, color: NAVY });
    text(s, "やる気のある担当者", { x: 2.85, y: 2.45, w: 4.9, h: 0.4, fontSize: 16, bold: true, color: BLUE });
    s.addText([
      { text: "頼まれた仕事は、きちんとやりたい", options: { bullet: true, breakLine: true } },
      { text: "空いた時間も、ほかの作業に使う", options: { bullet: true, breakLine: true } },
      { text: "FTK Imager は研修で少し習った", options: { bullet: true } },
    ], { x: 1.0, y: 3.65, w: 6.7, h: 1.6, fontSize: 17, color: INK, valign: "top", margin: 0, isTextBox: true, lang: "ja-JP", paraSpaceAfter: 8, objectName: "デキ太の説明" });
    bubble(s, 1.0, 5.4, 6.6, 1.0, "保全、任せてください！ きちんとやります", { fontSize: 16, line: BLUE, name: "デキ太のセリフ" });
    card(s, 8.3, 1.4, 4.43, 5.4, "E8F5EE", "S-Imager の枠");
    iconCircle(s, "FaShieldAlt", 8.6, 1.75, 1.2, GREEN, "S-Imager");
    text(s, "S-Imager", { x: 9.95, y: 1.85, w: 2.6, h: 0.5, fontSize: 22, bold: true, color: NAVY });
    text(s, "現場の相棒", { x: 9.95, y: 2.4, w: 2.7, h: 0.5, fontSize: 14, color: GREEN, bold: true });
    text(s, "保全の落とし穴は、\n知っていないと\nその場では見えない。\nそこを画面が引き受ける。", { x: 8.6, y: 3.5, w: 3.9, h: 1.6, fontSize: 15 });
    bubble(s, 8.6, 5.4, 3.85, 1.0, "落とし穴は、こっちで止めます", { fontSize: 15, line: GREEN, name: "S-Imager のセリフ" });
    s.addNotes("主人公はデキ太。頼まれた仕事はきちんとやりたい、やる気のある担当者です。FTK Imager は研修で少し習いました。相棒は S-Imager。保全の落とし穴は、知っていないとその場では見えません。そこを画面が引き受けます。");
  }

  // ---- 3 第 1 話
  pres.addSection({ title: "落とし穴" });
  {
    const s = content("落とし穴", "第 1 話　「BitLocker でも、丸ごと取っておきます」");
    episode(s, [
      { who: DEKITA, say: "BitLocker でも、\nディスクを丸ごと\n取っておきます", note: "丁寧に、全体を\nイメージにした" },
      { icon: "FaPowerOff", col: MUTED, say: "取り終えて電源を切ると、\n鍵の入ったメモリが消え、\n暗号化のまま読めない" },
      { icon: RESCUE[0], col: RESCUE[1], say: "メモリ → 回復キー →\n復号済み → ディスクを、\n同じ順番で 1 回で" },
    ], "BitLocker はディスク上の印で見つけ、開始前に知らせる。\nメモリ・回復キー・鍵を確かめられないボリュームの復号済み・ディスクを、\nどの場合も同じ順番で取る。");
    s.addNotes("第 1 話。デキ太は BitLocker のパソコンでも、丁寧にディスク全体を取りました。ところが、取り終えて電源を切ると、鍵が入っていたメモリは消え、イメージは暗号化されたままで読めません。S-Imager は BitLocker を見つけて開始前に知らせ、メモリ、回復キー、鍵を確かめられないボリュームの復号済み、ディスクを、どの場合も同じ順番で 1 回で取ります。");
  }

  // ---- 4 第 2 話
  {
    const s = content("落とし穴", "第 2 話　「取得の間に、目録作っておきます」");
    episode(s, [
      { who: DEKITA, say: "取得の間に、\n押収品目録を\n作っておきます", note: "時間をむだにせず\n別の作業を片付ける" },
      { icon: "FaMoon", col: BLUE, say: "電源設定で防げるのに、\n変えるのを忘れて\nスリープ。途中で止まる" },
      { icon: RESCUE[0], col: RESCUE[1], say: "電源設定を変えなくても、\n取得中は眠らせない。\n終わったら声で知らせる" },
    ], "取得・検証の間は、PC の電源設定を変えずにスリープを止める。終わったら声で知らせる。\n途中で止まったら完成した名前にせず .partial と INCOMPLETE.txt で残す。", ["ふたは閉じない", AMBER]);
    s.addNotes("第 2 話。デキ太は取得の時間をむだにせず、押収品目録を作るなど、ほかの作業を片付けていました。スリープは電源設定を変えれば防げますが、取得の前に変えるのを忘れがちです。誰も PC に触らないので、ノート PC がスリープし、取得は途中で止まります。S-Imager は、PC の電源設定を変えずに、取得と検証の間はスリープを止め、終わったら声で知らせます。途中で止まったものは完成した名前にしません。ただし、ふたを閉じる・電源ボタンは止められないので、ふたは開けたままにします。");
  }

  // ---- 5 第 3 話
  {
    const s = content("落とし穴", "第 3 話　「保存先は、分かりやすくデスクトップに」");
    episode(s, [
      { who: DEKITA, say: "保存先は、\n分かりやすく\nデスクトップに", note: "あとで探しやすい\nように" },
      { icon: "FaDesktop", col: RED, say: "デスクトップは C:。\nC: は証拠の\nディスクの中" },
      { icon: RESCUE[0], col: RESCUE[1], say: "証拠のディスクへの\n保存は、\n始まる前に止める" },
    ], "保存先・作業フォルダ・ログ・TEMP を物理ディスクまでたどり、取得元と同じなら開始できない。\n「はい」を押して続ける道もない。");
    s.addNotes("第 3 話。デキ太は、あとで探しやすいように保存先をデスクトップにしました。でも、デスクトップは C: にあり、C: は証拠のディスクそのものです。S-Imager は保存先を物理ディスクまでたどり、取得元と同じなら開始させません。確認画面で『はい』を押して続ける道も作っていません。");
  }

  // ---- 6 第 4 話
  {
    const s = content("落とし穴", "第 4 話　「PC のディスク、取っておきます」");
    episode(s, [
      { who: DEKITA, say: "PC のディスク、\n取っておきます", note: "一覧の 1 行目を\n選んだ" },
      { icon: "FaHdd", col: AMBER, say: "D ドライブは\n2 台目のディスク。\n一覧の 2 行目にいた" },
      { icon: RESCUE[0], col: RESCUE[1], say: "全部のディスクが\n一覧に並ぶ。\n数えれば気付ける" },
    ], "取得元の一覧に全部のディスクが並び、S-Imager の USB には「実行元」の印。\n全部まとめて取るなら S-One Imager（ボタン 1 つ）。", ["自動では止めない", AMBER]);
    s.addNotes("第 4 話。デキ太は、一覧の 1 行目にあったディスクを取りました。でも、D ドライブは 2 台目のディスクで、一覧の 2 行目にありました。S-Imager の物理保全は 1 回で 1 台で、取り忘れを自動では止めません。ただ、取得元の一覧に全部のディスクが並び、S-Imager の USB には実行元の印が付くので、数えれば気付けます。全部まとめて取るなら S-One Imager を使います。");
  }

  // ---- 7 第 5 話
  {
    const s = content("落とし穴", "第 5 話　知らなくても、大丈夫");
    const items = [
      ["FaKey", AMBER, "回復キーがない BitLocker", "回復キーが\n見つからない…", "ロック解除中なら復号済みを\n取る。メモリも先に取れる"],
      ["FaMicrochip", PURPLE, "WeChat の鍵", "鍵はメモリの中？\nどう取れば…", "ディスクより先に\nメモリを保存"],
      ["FaLifeRing", RED, "エラーで止まる\nディスク", "ddrescue の\nオプションが分からない", "レスキュー保全を画面で。\n中断・切断からも再開"],
      ["FaUsb", BLUE, "USB メモリの記録", "インスタンス ID…\nどこを見れば？", "自動で探して保全ログに記録"],
    ];
    const w = 2.88, g = 0.2;
    items.forEach(([ic, col, ttl, say, fix], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.4, w, 5.4, TINT, ttl + " の枠");
      iconCircle(s, ic, x + 0.2, 1.6, 0.7, col, ttl);
      text(s, ttl, { x: x + 1.0, y: 1.6, w: w - 1.15, h: 0.7, fontSize: 14, bold: true, color: NAVY, valign: "middle" });
      bubble(s, x + 0.2, 2.55, w - 0.4, 1.4, say, { fontSize: 14, line: BLUE, name: ttl + " のセリフ" });
      iconCircle(s, "FaUserTie", x + 0.2, 4.15, 0.55, BLUE, "デキ太");
      s.addShape(pres.shapes.LINE, { x: x + 0.2, y: 4.95, w: w - 0.4, h: 0, line: { color: GREEN, width: 1.5 }, objectName: ttl + " の区切り" });
      pill(s, x + 0.2, 5.1, 1.6, 0.36, "S-Imager が", GREEN, ttl + " の札", 11);
      text(s, fix, { x: x + 0.2, y: 5.55, w: w - 0.4, h: 1.1, fontSize: 13.5, bold: true, color: GREEN });
    });
    s.addNotes("第 5 話は、やる気があっても、知識がないと進めない場面です。回復キーのない BitLocker、メモリの中の WeChat の鍵、エラーで止まるディスク、USB メモリの記録。S-Imager では、どれも画面の中で、知識なしに対応できます。");
  }

  // ---- 8 S-Imager があれば
  pres.addSection({ title: "まとめ" });
  {
    const s = content("まとめ", "S-Imager があれば");
    const head = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY }, fontSize: 14, align: "center" } });
    const mark = (m) => ({ text: m, options: { bold: true, align: "center", fontSize: 18, color: m === "○" ? GREEN : AMBER } });
    const rows = [
      [head("話"), head("デキ太がやろうとしたこと"), head("落とし穴"), head("S-Imager が"), head("")],
      ["第 1 話", "BitLocker でも丸ごと取る", "電源を切ると鍵が消える", "全部を、決まった順番で 1 回で", mark("○")],
      ["第 2 話", "取得の間に目録を作る", "電源設定の変え忘れ", "設定を変えずに眠らせない", mark("○")],
      ["第 3 話", "保存先をデスクトップに", "証拠のディスクに書く", "始まる前に止める", mark("○")],
      ["第 4 話", "PC のディスクを取る", "2 台目のディスク", "一覧で数えれば気付ける", mark("△")],
      ["第 5 話", "回復キー・メモリ・エラーほか", "知識が要る", "画面の操作だけで", mark("○")],
    ].map((r, i) => i === 0 ? r : r.map((c) => (typeof c === "string" ? { text: c, options: {} } : c)));
    s.addTable(rows, { x: 0.6, y: 1.45, w: 12.13, colW: [1.1, 3.75, 2.95, 3.6, 0.73], fontSize: 15, color: INK, rowH: 0.72, valign: "middle", lang: "ja-JP",
      border: { type: "solid", pt: 0.75, color: "D5DCE8" }, fill: { color: WHITE }, margin: [0.05, 0.12, 0.05, 0.12], objectName: "まとめの表" });
    pill(s, 0.6, 6.0, 4.2, 0.6, "やる気を、そのまま結果に", GREEN, "まとめの札", 18);
    text(s, "○ 画面の中で防げる　△ 気付けるが、自動では止めない", { x: 5.1, y: 6.0, w: 7.6, h: 0.6, fontSize: 14, color: MUTED, valign: "middle" });
    s.addNotes("デキ太がやろうとしたことは、どれもまじめな判断です。そのうち 4 つは S-Imager の画面の中で落とし穴を防げます。第 4 話の 2 台目だけは、一覧で気付けますが自動では止めないので、台数を数えてから始めます。");
  }

  // ---- 9 悪いのは落とし穴
  {
    const s = content("まとめ", "悪いのは人ではなく、落とし穴");
    card(s, 0.6, 1.45, 5.7, 4.0, "FBE9E9", "落とし穴の枠");
    text(s, "落とし穴の正体", { x: 0.9, y: 1.65, w: 5.1, h: 0.45, fontSize: 18, bold: true, color: RED });
    text(s, "判断が全部、\n現場の人まかせ", { x: 0.9, y: 2.3, w: 5.1, h: 1.5, fontSize: 32, bold: true, color: NAVY, valign: "middle" });
    text(s, "BitLocker・保存先・台数・メモリ・スリープ・エラー・記録。\nどれも、やる気があっても、\nその場では見えない。", { x: 0.9, y: 3.95, w: 5.1, h: 1.35, fontSize: 15 });
    text(s, "▶", { x: 6.35, y: 3.1, w: 0.6, h: 0.6, fontSize: 24, color: MUTED, align: "center", valign: "middle" });
    card(s, 7.0, 1.45, 5.73, 4.0, "E8F5EE", "S-Imager の枠");
    text(s, "S-Imager がしたこと", { x: 7.3, y: 1.65, w: 5.1, h: 0.45, fontSize: 18, bold: true, color: GREEN });
    text(s, "判断を、\n画面に入れた", { x: 7.3, y: 2.3, w: 5.1, h: 1.5, fontSize: 32, bold: true, color: NAVY, valign: "middle" });
    text(s, "取る順番は決めてある。危ない保存先では始まらない。眠らない。読めない所も画面で救出。記録は自動。", { x: 7.3, y: 3.95, w: 5.1, h: 1.35, fontSize: 15 });
    card(s, 0.6, 5.7, 12.13, 1.05, NAVY, "結論の枠");
    text(s, "知識の差を、人ではなく道具で埋める", { x: 0.9, y: 5.7, w: 11.53, h: 1.05, fontSize: 24, bold: true, color: WHITE, align: "center", valign: "middle" });
    s.addNotes("悪いのはデキ太ではなく、落とし穴です。その正体は、判断を全部現場の人に任せていたこと。S-Imager は、その判断を画面と手順に入れました。知識の差を、人ではなく道具で埋めます。");
  }

  // ---- 10 締め
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "まとめ" });
    s.addText("やる気を、\nちゃんと結果に", { placeholder: "title", lang: "ja-JP" });
    s.addText("S-Imager を持ったデキ太", { placeholder: "body", lang: "ja-JP" });
    const rows = [
      ["FaKey", AMBER, "メモリ・回復キー・ディスクを 1 回で取る"],
      ["FaShieldAlt", BLUE, "証拠のディスクへの保存は、始まる前に止まる"],
      ["FaMoon", PURPLE, "取得中は眠らない。終わったら声で知らせる"],
      ["FaLifeRing", RED, "壊れかけの媒体も、コマンドなしで救出"],
    ];
    rows.forEach(([ic, col, t], i) => {
      const y = 3.95 + i * 0.65;
      iconCircle(s, ic, 0.8, y, 0.5, col, "まとめ " + (i + 1));
      text(s, t, { x: 1.5, y, w: 7.6, h: 0.5, fontSize: 18, color: WHITE, valign: "middle" });
    });
    iconCircle(s, "FaUserTie", 10.1, 2.9, 2.0, BLUE, "デキ太");
    bubble(s, 9.2, 1.2, 3.8, 1.2, "差し押さえして、\n保全しときます！", { fontSize: 18, line: GREEN, name: "締めのセリフ" });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 11.6, y: 4.5, w: 1.2, h: 1.2, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("同じセリフでも、S-Imager を持っていれば、やる気がそのまま結果になります。判断が画面に入っているので、知識の差が落とし穴になりません。");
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
