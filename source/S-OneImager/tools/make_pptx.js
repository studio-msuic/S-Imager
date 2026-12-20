// S-One Imager 紹介プレゼンを作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const SHOTS = path.join(ROOT, "docs", "screenshots");
const version = (file) => /__version__\s*=\s*"([^"]+)"/.exec(fs.readFileSync(file, "utf8"))[1];
const VER = version(path.join(ROOT, "src", "soneimager", "__init__.py"));
const ENGINE = version(path.join(ROOT, "..", "src", "simager", "__init__.py"));
const pngSize = (file) => { const b = fs.readFileSync(file); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; };
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-OneImager_紹介プレゼン.pptx"));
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
pres.title = "S-One Imager の紹介";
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
  const px = pngSize(path.join(SHOTS, name + ".png"));
  const h = w * px.h / px.w;
  s.addImage({ path: path.join(SHOTS, name + ".png"), x, y, w, h, altText: alt, objectName: "画面 " + name });
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { type: "none" }, line: { color: "C9D2E3", width: 1 }, objectName: "画面の枠 " + name });
  return h;
}

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: NAVY },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.7, w: 8.8, h: 1.2, fontSize: 54, bold: true, color: WHITE, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.05, w: 9.0, h: 0.7, fontSize: 26, bold: true, color: AMBER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: WHITE },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 28, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "S-One Imager の紹介", options: { x: 0.6, y: 7.0, w: 4, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

async function build() {
  await loadIcons(["FaUsb", "FaHandPointer", "FaCheckCircle", "FaUserShield", "FaHdd", "FaKey", "FaBan", "FaMemory",
    "FaExclamationTriangle", "FaShieldAlt", "FaMoon", "FaLaptop", "FaStepForward", "FaWindowClose", "FaFileAlt",
    "FaFolderOpen", "FaFlask", "FaClipboardList", "FaPlug", "FaCogs", "FaPauseCircle", "FaPowerOff", "FaSyncAlt",
    "FaCopyright", "FaBalanceScale", "FaEyeSlash"]);
  const msuic = "image/png;base64," + (await sharp(path.join(ROOT, "..", "assets", "logo", "msuic_full_on_dark.svg"))
    .resize({ width: 1200 }).png().toBuffer()).toString("base64");

  // ---- 1 表紙
  pres.addSection({ title: "概要" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "概要" });
    s.addText("S-One Imager", { placeholder: "title", lang: "ja-JP" });
    s.addText("ボタン 1 つで、パソコンの内蔵ディスクを全部コピー", { placeholder: "body", lang: "ja-JP" });
    text(s, "本人が操作する完全コピー（E01・読み直して照合）", { x: 0.8, y: 3.95, w: 9.0, h: 0.45, fontSize: 18, color: WHITE });
    text(s, `v${VER}　／　取得エンジン S-Imager ${ENGINE}　／　2026年12月`, { x: 0.8, y: 4.5, w: 9.0, h: 0.4, fontSize: 14, color: TINT });
    s.addImage({ path: path.join(ROOT, "..", "assets", "s_imager.png"), x: 10.2, y: 1.9, w: 2.3, h: 2.3, altText: "アプリのアイコン", objectName: "アプリのアイコン" });
    s.addImage({ data: msuic, x: 0.8, y: 6.15, w: 2.0, h: 2.0 * 282 / 969, altText: "MSUIC のロゴ", objectName: "MSUIC のロゴ" });
    text(s, "© 2026 msuic", { x: 3.05, y: 6.38, w: 3.0, h: 0.3, fontSize: 14, color: TINT, valign: "middle" });
    s.addNotes("S-One Imager は、パソコンの持ち主本人が、ボタン 1 つで内蔵ディスク全部の完全コピーを USB に作るためのアプリです。取得の仕組みは S-Imager と同じものを使っています。");
  }

  // ---- 2 場面
  {
    const s = content("概要", "どんな場面で使うか：本人がコピーを作って提出する");
    card(s, 0.6, 1.45, 5.9, 4.6, TINT, "場面の枠");
    iconCircle(s, "FaUserShield", 0.9, 1.75, 0.9, BLUE, "本人");
    text(s, "本人が提供の作業をする場面", { x: 2.0, y: 1.9, w: 4.3, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    text(s, "電磁的記録提供命令のように、捜査機関ではなく、パソコンの持ち主本人がコピーを作って提出する場面を想定しています。", { x: 0.9, y: 2.95, w: 5.3, h: 1.3, fontSize: 16 });
    text(s, "本人はパソコンに詳しいとは限りません。何をすればよいかが明確で、誰でも最後までできる操作である必要があります。", { x: 0.9, y: 4.3, w: 5.3, h: 1.4, fontSize: 16 });
    const pts = [
      ["FaHandPointer", BLUE, "ボタンは 1 つだけ", "取得方法・形式・保存先を選ばせない"],
      ["FaHdd", GREEN, "内蔵ディスクを全部", "外付け・仮想・この USB は自動で外す"],
      ["FaShieldAlt", AMBER, "中身は S-Imager と同じ", "E01 で保存し、読み直して照合"],
    ];
    pts.forEach(([ic, col, ttl, body], i) => {
      const y = 1.5 + i * 1.55;
      iconCircle(s, ic, 6.95, y + 0.1, 0.8, col, ttl);
      text(s, ttl, { x: 7.95, y: y + 0.05, w: 4.8, h: 0.5, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: 7.95, y: y + 0.6, w: 4.8, h: 0.45, fontSize: 16 });
    });
    text(s, "フォルダを選んでコピーするだけなら右クリックのコピーで足ります。このツールの役目は、ディスクを「全部」正しく取ること。", { x: 0.6, y: 6.25, w: 12.13, h: 0.5, fontSize: 14, color: MUTED });
    s.addNotes("本人に操作してもらう以上、迷う場面を作らないことが一番大事です。ボタンは 1 つで、何を取るかはプログラムが決めます。");
  }

  // ---- 3 本人がすること
  {
    const s = content("概要", "本人がすること：3 ステップ");
    const steps = [
      ["USB を差して起動", "渡された USB の中の\nS-OneImager.exe を\nダブルクリック。\nWindows の確認画面では「はい」。", null],
      ["ボタンを押す", "「ディスクの完全コピーを作成します」を押す。あとは待つだけ。", "2_ready"],
      ["閉じて提出", "「完全コピーを作成しました」と出たら、ウィンドウを閉じて USB を抜き、提出する。", "5_done"],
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
    s.addNotes("本人がすることは 3 つだけです。差して起動する、ボタンを押す、終わったら抜いて提出する。途中で選ぶことはありません。");
  }

  // ---- 4 画面の流れ
  {
    const s = content("概要", "画面の流れ");
    const items = [
      ["2_ready", "1. 確認が終わると押せる", "台数と合計容量を表示"],
      ["4_running", "2. コピー中", "何台目か・進み具合・残り時間"],
      ["5_done", "3. 完了", "照合の後に提出を案内"],
      ["3_no_space", "始められないとき", "理由を出し、ボタンは押せない"],
    ];
    const W = 4.4, gap = 0.9, x0 = 0.6 + (12.13 - 2 * W - gap) / 2;
    items.forEach(([img, ttl, sub], i) => {
      const x = i % 2 ? x0 + W + gap : x0, y = i < 2 ? 1.28 : 4.0;
      text(s, ttl, { x, y, w: W, h: 0.35, fontSize: 16, bold: true, color: i === 3 ? RED : NAVY });
      text(s, sub, { x, y, w: W, h: 0.35, fontSize: 11, color: MUTED, align: "right", valign: "middle" });
      shot(s, img, x, y + 0.4, W, ttl + " の画面");
    });
    text(s, "終わりの表示は緑・黄・赤の 3 つです（黄・赤は担当者に連絡）。画面は試験用のディスク一覧（2 台）で表示したもので、容量は実際のパソコンとは違います。", { x: 0.6, y: 6.7, w: 12.13, h: 0.25, fontSize: 11, color: MUTED });
    s.addNotes("画面の状態はこれだけです。コピー中は何台目か、進み具合、残り時間を出します。終わりの表示は、緑（提出してよい）、黄（担当者の確認が必要）、赤（電源を切らずに担当者に連絡）の 3 つです。始められないときは赤で理由を出し、ボタンは押せません。右下の「© 2026 msuic」を押すと、版とライセンスを表示します。");
  }

  // ---- 5 何をコピーするか
  pres.addSection({ title: "仕組み" });
  {
    const s = content("仕組み", "何をコピーするか：内蔵ディスクは全部、ほかは自動で外す");
    const rows = [
      ["FaHdd", GREEN, "コピーする", "内蔵ディスク（NVMe・SATA・RAID など）", "ディスク全体をセクタ単位で E01（Deflate、MD5・SHA-1・SHA-256）に保存し、取得後に読み直して照合。ファイル名は Disk<番号>.E01"],
      ["FaKey", AMBER, "コピーする", "BitLocker（ロック解除中のボリューム）", "どのボリュームも復号済みで保存（復号まで本人の操作の中で終える）。暗号化のままの部分も、既定ではディスクのコピーに全部残す（鍵を確かめられないボリュームの分を省くかは org_settings.json で設定）"],
      ["FaBan", RED, "コピーしない", "このプログラムと保存先の USB・外付け", "ほかの USB の機器、取り外しできる SD カード、仮想ディスク（VHD など）・ネットワークのディスク、媒体の入っていないカードリーダー。Windows が入っているディスクは接続の種類に関係なくコピー"],
      ["FaMemory", MUTED, "コピーしない", "メモリ", "メモリは取りません"],
    ];
    rows.forEach(([ic, col, kind, ttl, body], i) => {
      const y = 1.45 + i * 1.3;
      card(s, 0.6, y, 12.13, 1.15, TINT, ttl + " の行");
      iconCircle(s, ic, 0.85, y + 0.22, 0.7, col, ttl);
      text(s, kind, { x: 1.75, y: y + 0.12, w: 1.6, h: 0.35, fontSize: 13, bold: true, color: col });
      text(s, ttl, { x: 1.75, y: y + 0.5, w: 3.6, h: 0.5, fontSize: 16, bold: true, color: NAVY });
      text(s, runs(body), { x: 5.5, y: y + 0.15, w: 7.0, h: 0.9, fontSize: 14, valign: "middle" });
    });
    text(s, "回復キーは Disk<番号>.bitlocker.txt、開けると確かめた鍵は Disk<番号>.<ドライブ>.fvek に保存（回復キーが出ない PC でも、外で中身を読めるように）。", { x: 0.6, y: 6.7, w: 12.13, h: 0.3, fontSize: 11, color: MUTED });
    s.addNotes("取る対象はプログラムが決めます。内蔵ディスクは全部です。BitLocker はどのボリュームも復号済みで取り、既定では暗号化のままの部分も全部取ります。鍵を確かめられないボリュームの暗号化のままの部分を省くかどうかは、USB の org_settings.json で組織ごとに決められます。省いたときは、画面の表示が「完全コピー」ではなく「ディスクのコピー」になります。外付けや、このプログラムが入っている USB は取りません。");
  }

  // ---- 6 始める前に止める
  {
    const s = content("仕組み", "始める前に止める：何も取得せずに「担当者に連絡」");
    const rows = [
      ["FaUsb", BLUE, "USB から起動していない", "内蔵ディスクに置いて起動すると、コピーにプログラム自身が混ざるため始めません。"],
      ["FaHdd", AMBER, "USB の空きが足りない", "圧縮前の合計で判定。何時間も後に容量不足で失敗しないよう、押す前に止めます。"],
      ["FaSyncAlt", MUTED, "起動したときと状態が違う", "押した後、書き込む前に数え直します。USB が違う・ディスクが増減した・空きが減ったときは始めません。"],
      ["FaShieldAlt", GREEN, "安全確認が通らない", "S-Imager の物理保全と同じ確認を全ディスク分まとめて行い、1 つでも通らなければ何も取得しません。"],
    ];
    rows.forEach(([ic, col, ttl, body], i) => {
      const y = 1.4 + i * 1.33;
      card(s, 0.6, y, 6.1, 1.2, TINT, ttl + " の枠");
      iconCircle(s, ic, 0.82, y + 0.27, 0.66, col, ttl);
      text(s, ttl, { x: 1.7, y: y + 0.12, w: 4.85, h: 0.4, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: 1.7, y: y + 0.54, w: 4.85, h: 0.58, fontSize: 13 });
    });
    const W = 4.5, x = 6.95 + (12.73 - 6.95 - W) / 2;
    text(s, "USB から起動していないとき", { x, y: 1.4, w: W, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    shot(s, "1_not_usb", x, 1.78, W, "USB から起動していないときの画面");
    text(s, "空きが足りないとき", { x, y: 4.2, w: W, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    shot(s, "3_no_space", x, 4.58, W, "空きが足りないときの画面");
    s.addNotes("始める前に止める理由は 4 つです。どれも、取得を始める前に止めます。USB から起動していないときと空きが足りないときは、ボタンを押せません。押した後は、何かを書き込む前にディスクと USB を数え直し、起動したときと違えば始めません。USB が違うときは、その USB には何も書きません。理由は操作記録に残り、本人には担当者に連絡するよう案内します。");
  }

  // ---- 7 コピー中
  {
    const s = content("仕組み", "コピー中に失敗しないように");
    const rows = [
      ["FaMoon", BLUE, "スリープを止める", "押してから全部終わるまで、何も操作しなくてもパソコンは眠りません（画面の消灯は通常どおり）。"],
      ["FaLaptop", AMBER, "ふたを閉じないよう案内", "ふたを閉じる・電源ボタンなど本人の操作によるスリープは止められないため、待つ間の画面で知らせます。"],
      ["FaPauseCircle", BLUE, "トリムの予約を止める", "「ドライブの最適化」が 24 時間以内か終了見込みまでに予定されていれば、コピーの間だけ止めて元に戻します。"],
      ["FaUsb", GREEN, "保存先の USB を確かめる", "各ディスクの前と、結果・最後の一覧を書く前に、始めたときと同じ USB かを確かめます。違えば何も書かずに止めます。"],
      ["FaStepForward", RED, "USB に問題があれば先に進まない", "USB に書き込めない・空きが足りない・結果が返らない・安全確認で止まったときは、残りのディスクに進みません。"],
      ["FaWindowClose", MUTED, "閉じる前に確認", "途中で閉じようとすると確認します。やめるときは、取得エンジンが止まったのを確かめてから閉じます。"],
      ["FaPowerOff", AMBER, "シャットダウンを待たせる", "コピー中に Windows のシャットダウン・サインアウトが求められたら、待つように返し、操作記録に書きます。"],
      ["FaExclamationTriangle", GREEN, "読めない場所は記録", "一部が読めなくても、その場所を記録して最後まで取ります。終わりの表示は黄色で知らせます。"],
    ];
    rows.forEach(([ic, col, ttl, body], i) => {
      const x = i % 2 ? 6.75 : 0.6, y = 1.35 + Math.floor(i / 2) * 1.33;
      card(s, x, y, 5.98, 1.22, TINT, ttl + " の枠");
      iconCircle(s, ic, x + 0.2, y + 0.27, 0.66, col, ttl);
      text(s, ttl, { x: x + 1.05, y: y + 0.1, w: 4.75, h: 0.4, fontSize: 16, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 1.05, y: y + 0.5, w: 4.75, h: 0.66, fontSize: 12.5 });
    });
    s.addNotes("数時間かかるコピーが途中で止まらないようにしています。スリープすると USB との接続が切れ、コピーは完成しません。ふたを閉じる操作だけはプログラムから止められないので、画面で案内します。SSD のトリムはコピー中の中身を変えるおそれがあるため、近く予定されているときだけコピーの間止めます。保存先の USB は、ディスクが 2 台なら 5 回確かめます。あるディスクが最後まで作成できなくても、USB に書き込めて空きが足りていれば次のディスクに進みます。同じディスクを自動でやり直すことはしません。");
  }

  // ---- 8 USB に残るもの
  {
    const s = content("仕組み", "USB に残るもの");
    card(s, 0.6, 1.45, 5.3, 5.3, TINT, "フォルダの枠");
    iconCircle(s, "FaFolderOpen", 0.85, 1.65, 0.65, BLUE, "フォルダ");
    text(s, "USB の中", { x: 1.7, y: 1.7, w: 3.9, h: 0.55, fontSize: 18, bold: true, color: NAVY, valign: "middle" });
    const tree = [
      ["S-OneImager\\", "プログラム", 0],
      ["OneImager_<PC名>_<日時>\\", "コピーの置き場", 0],
      ["操作記録.txt", "何が起きたかを時刻つきで", 1],
      ["Disk0.E01, .E02 …", "ディスク 0 のイメージ", 1],
      ["Disk0_C.E01 / Disk0_rest1.E01 …", "BitLocker の復号済み／（省く設定のとき）ディスクの残り", 1],
      ["Disk0_<日時>.log.txt / .json", "保全ログ（S-Imager と同じ。最後に PC の情報と時計のずれ）", 1],
      ["Disk0.bitlocker.txt / Disk0.C.fvek", "回復キーと、開けると確かめた鍵（BitLocker のとき）", 1],
      ["Disk1.E01 …", "2 台目があれば続けて", 1],
    ];
    tree.forEach(([name, note, lv], i) => {
      const y = 2.45 + i * 0.53;
      text(s, runs(name), { x: 0.9 + lv * 0.35, y, w: 4.7 - lv * 0.35, h: 0.3, fontSize: 13, bold: true, color: NAVY });
      text(s, note, { x: 0.9 + lv * 0.35, y: y + 0.27, w: 4.7 - lv * 0.35, h: 0.28, fontSize: 11, color: MUTED });
    });
    text(s, "操作記録.txt（例。一部を省き、名前と場所は置き換えています）", { x: 6.2, y: 1.45, w: 6.53, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    const rec = [
      `S-One Imager 操作記録（版 ${VER}、取得エンジン S-Imager ${ENGINE}）`,
      "起動: 2026-12-20 09:30:00",
      "コンピューター名: PC-01　Windows のユーザー: user01",
      "組織設定: なし（E:\\S-OneImager\\org_settings.json がありません）",
      "コピーするディスク（E01 に保存し、読み直して照合）:",
      "  PhysicalDrive0  …  2,000 GB  接続 NVMe",
      "  PhysicalDrive1  …  1,000 GB  接続 SATA",
      "コピーしないディスク:",
      "  PhysicalDrive9  …  接続 USB  … このプログラムと保存先の USB",
      "必要な空き（圧縮前の大きさ）: 3,000 GB　USB の空き: 4,000 GB",
      "[2026-12-20 09:30:12] 「ディスクの完全コピーを作成します」が押されました",
      "[2026-12-20 09:30:12] PhysicalDrive0 のコピーを開始",
      "[2026-12-20 14:02:40] PhysicalDrive0: 取得完了 ／ 照合 PASS（一致） ／ ファイル: Disk0.E01",
      "…",
      "[取得結果の一覧]",
      "総合結果: 正常終了",
      "  PhysicalDrive0  …  2,000 GB  接続 NVMe",
      "    結果: 正常終了",
      "    物理ディスク全体のイメージ: 作成（Disk0.E01）",
      "    照合: PASS（一致）",
      "  …",
      "担当者への注意事項:",
      "  なし",
      "[2026-12-20 16:21:09] すべて終了しました",
    ];
    s.addShape(pres.shapes.RECTANGLE, { x: 6.2, y: 1.85, w: 6.53, h: 4.9, fill: { color: "F7F9FC" }, line: { color: "C9D2E3", width: 1 }, objectName: "操作記録の枠" });
    text(s, runs(rec.join("\n")), { x: 6.32, y: 1.93, w: 6.33, h: 4.75, fontSize: 10, lineSpacingMultiple: 1.05 });
    s.addNotes("USB には、イメージと保全ログのほかに操作記録が残ります。起動した時刻、組織設定、取る・取らないディスクとその理由、ボタンが押された時刻、ディスクごとの開始と結果を、起きたときに 1 行ずつ書き足します。最後に「取得結果の一覧」として、ディスクごとの結果と、担当者への注意事項をまとめます。回復パスワードやディスクを開く鍵の値は書きません。");
  }

  // ---- 9 用意する側
  pres.addSection({ title: "導入" });
  {
    const s = content("導入", "用意する側がすること");
    const items = [
      ["FaFolderOpen", BLUE, "フォルダごと USB に入れる", "配布フォルダ S-OneImager\\（S-OneImager.exe と _internal\\）をそのまま入れます。Python は不要です。"],
      ["FaHdd", AMBER, "空きは内蔵ディスクの合計以上", "BitLocker で暗号化されたボリュームがあれば、その容量も足します（復号済みも保存するため）。"],
      ["FaPlug", GREEN, "FAT32 でも使える", "FAT32 は 4095 MiB ごと、NTFS・exFAT は 50 GiB ごとに E01 を分割します。"],
      ["FaUserShield", MUTED, "管理者として起動", "起動すると Windows の確認画面が出ます。本人には「はい」を押すよう伝えます。"],
    ];
    items.forEach(([ic, col, ttl, body], i) => {
      const x = i % 2 ? 6.75 : 0.6, y = i < 2 ? 1.45 : 4.0;
      card(s, x, y, 5.98, 2.35, TINT, ttl + " の枠");
      iconCircle(s, ic, x + 0.3, y + 0.3, 0.8, col, ttl);
      text(s, ttl, { x: x + 1.3, y: y + 0.35, w: 4.5, h: 0.7, fontSize: 19, bold: true, color: NAVY, valign: "middle" });
      text(s, runs(body), { x: x + 0.3, y: y + 1.25, w: 5.4, h: 1.0, fontSize: 15 });
    });
    text(s, runs("コピーは USB の、S-OneImager フォルダと同じ階層に OneImager_<コンピューター名>_<日時> として作られます。画面の言語は、同じフォルダの org_settings.json の language（ja / en）に従い、無ければ Windows の表示言語に合わせます（日本語以外は英語）。"), { x: 0.6, y: 6.45, w: 12.13, h: 0.5, fontSize: 12, color: MUTED });
    s.addNotes("準備は USB 1 本です。空きが足りないとボタンを押す前に止まるので、内蔵ディスクの合計より大きい USB を用意してください。");
  }

  // ---- 10 S-Imager との違い
  {
    const s = content("導入", "S-Imager との関係：同じエンジン、違うのは操作する人");
    const hdr = { bold: true, color: "FFFFFF", fill: { color: "0F1E3D" }, fontSize: 17 };
    const cell = (t, o) => ({ text: t, options: Object.assign({ fontSize: 16, color: "1A2233", valign: "middle" }, o || {}) });
    const rows = [
      [cell("", hdr), cell("S-Imager", hdr), cell("S-One Imager", hdr)],
      [cell("操作する人", { bold: true }), cell("担当者"), cell("本人（パソコンの持ち主）")],
      [cell("取得元", { bold: true }), cell("選んで 1 台ずつ"), cell("内蔵ディスクを全部、続けて")],
      [cell("設定", { bold: true }), cell("形式・圧縮・分割・ハッシュなどを選ぶ"), cell("固定（E01・ハッシュ 3 種・照合あり）")],
      [cell("メモリ", { bold: true }), cell("取れる"), cell("取らない")],
      [cell("安全確認", { bold: true }), cell("表を見て、目視確認のチェックで開始"), cell("同じ確認を自動で。通らなければ止まる")],
      [cell("取得エンジン", { bold: true }), cell("同じもの（読み取り・E01・照合・BitLocker）", { colspan: 2, align: "center" })],
    ];
    s.addTable(rows, { x: 0.6, y: 1.5, w: 12.13, colW: [2.4, 4.86, 4.87], rowH: 0.7, border: { type: "solid", pt: 0.75, color: "D5DCE8" }, fontFace: FONT, margin: 0.1 });
    text(s, runs("BitLocker の暗号化のままの部分を省くか・ファイルごとのハッシュ・表示言語は、USB の org_settings.json で組織ごとに決められます（本人には選ばせません）。S-Imager の取得エンジンを変えたときは、S-One Imager の試験とビルドもやり直します。"), { x: 0.6, y: 6.45, w: 12.13, h: 0.5, fontSize: 12, color: MUTED });
    s.addNotes("取得の中身は S-Imager と同じです。違うのは、誰が操作するかと、選ばせるかどうかです。");
  }

  // ---- 11 版・著作権者・ライセンス
  {
    const s = content("導入", "版・著作権者・ライセンスの確認");
    const credit = pngSize(path.join(SHOTS, "6_credit.png"));
    text(s, "画面の右下", { x: 0.6, y: 1.4, w: 4.4, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    const cw = 4.4, ch = cw * credit.h / credit.w;
    s.addImage({ path: path.join(SHOTS, "6_credit.png"), x: 0.6, y: 1.8, w: cw, h: ch, altText: "画面右下の「© 2026 msuic」", objectName: "画面 6_credit" });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: 1.8, w: cw, h: ch, fill: { type: "none" }, line: { color: "C9D2E3", width: 1 }, objectName: "画面の枠 6_credit" });
    const pts = [
      ["FaCopyright", BLUE, "著作権者", "押すと、版・著作権者・ライセンスを表示します。"],
      ["FaBalanceScale", GREEN, "ライセンス", "Apache License 2.0 で配布。同梱している部品は、それぞれの許諾条件に従います。"],
      ["FaFileAlt", AMBER, "LGPL の部品", "LGPL の部品（Qt・FFmpeg・libewf・talloc）の著作権表示と、GPL・LGPL の全文の場所もこの画面に出します。"],
      ["FaEyeSlash", MUTED, "画面の中で表示", "ライセンスの文面は画面の中で表示し、メモ帳などは開きません（本人のパソコンに、ほかのプログラムを使った記録を増やさないため）。"],
    ];
    pts.forEach(([ic, col, label, body], i) => {
      const y = 3.35 + i * 0.85;
      iconCircle(s, ic, 0.6, y, 0.55, col, label);
      text(s, body, { x: 1.35, y: y - 0.06, w: 5.6, h: 0.75, fontSize: 14, valign: "middle" });
    });
    const ab = pngSize(path.join(SHOTS, "7_about.png"));
    const ah = 4.9, aw = ah * ab.w / ab.h;
    text(s, "押すと出る画面", { x: 12.73 - aw, y: 1.4, w: aw, h: 0.35, fontSize: 14, bold: true, color: NAVY });
    shot(s, "7_about", 12.73 - aw, 1.8, aw, "版・著作権者・ライセンスの画面");
    s.addNotes("版と著作権者、ライセンスは、画面右下の「© 2026 msuic」から確かめられます。S-One Imager は Apache License 2.0 で配布しています。画面部品の Qt などは LGPL の部品なので、その著作権表示と、GPL・LGPL の全文の場所もこの画面に出しています。ライセンスの文面はこの画面の中で表示します。メモ帳などで開くと、本人のパソコンに最近使ったファイルなどの記録が残るためです。");
  }

  // ---- 12 未確認
  {
    const s = content("導入", "まだ確かめていないこと");
    card(s, 0.6, 1.45, 6.0, 4.9, "FDF4E1", "未確認の枠");
    iconCircle(s, "FaFlask", 0.85, 1.65, 0.7, AMBER, "未確認");
    text(s, "実ディスクでの取得", { x: 1.75, y: 1.7, w: 4.7, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    text(s, [
      { text: "USB から起動して内蔵ディスクを取ること", options: { bullet: true, breakLine: true } },
      { text: "BitLocker の復号済みボリューム・回復キー", options: { bullet: true, breakLine: true } },
      { text: "複数ディスクの連続取得、数百 GB での残り時間", options: { bullet: true, breakLine: true } },
      { text: "eMMC・UFS の内蔵ディスク、Thunderbolt 接続の NVMe", options: { bullet: true, breakLine: true } },
      { text: "コピー中の USB の抜き差し、シャットダウンを待たせる表示", options: { bullet: true } },
    ], { x: 0.95, y: 2.5, w: 5.4, h: 2.75, fontSize: 15, paraSpaceAfter: 6 });
    text(s, "開発用の PC が管理者で動かせず、USB も BitLocker もないためです。", { x: 0.95, y: 5.45, w: 5.4, h: 0.7, fontSize: 14, color: MUTED });
    card(s, 6.85, 1.45, 5.88, 4.9, "E8F5EE", "確認済みの枠");
    iconCircle(s, "FaCheckCircle", 7.1, 1.65, 0.7, GREEN, "確認済み");
    text(s, "ここまで確かめたこと", { x: 8.0, y: 1.7, w: 4.5, h: 0.6, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
    text(s, [
      { text: "取るディスクの選び方・空き容量・FAT32 の分割（偽のディスク一覧で試験）", options: { bullet: true, breakLine: true } },
      { text: "2 台の連続取得・照合・操作記録、失敗したディスクの次に進むこと、USB に問題があるときに止まること、閉じるときに取得エンジンの終了を待つこと、3 つの終わりの表示（試験用イメージと本物の取得エンジン）", options: { bullet: true, breakLine: true } },
      { text: "開発用 PC の実際の一覧で、内蔵 NVMe を取る対象と判定し、C: から起動すると止まること", options: { bullet: true } },
    ], { x: 7.2, y: 2.5, w: 5.3, h: 3.75, fontSize: 14, paraSpaceAfter: 6 });
    text(s, "確かめ方：証拠ではない PC に USB を差して実行し、操作記録の対象・除外、各 E01 の照合 PASS、BitLocker のある PC では各ボリュームの取り方、復号済みの E01 と回復キーを確認します。", { x: 0.6, y: 6.45, w: 12.13, h: 0.5, fontSize: 12, color: MUTED });
    s.addNotes("実際のディスクでの取得は、まだ確かめていません。使う前に、証拠ではない PC で一度動かして確認してください。");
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
