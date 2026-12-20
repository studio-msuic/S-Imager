// S-Imager 紹介プレゼン（ライブ保全軸）を作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_intro.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-Imager_紹介プレゼン.pptx"));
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
pres.title = "S-Imager の紹介";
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
    { text: { text: "S-Imager の紹介", options: { x: 0.6, y: 7.0, w: 4, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
  ],
  slideNumber: { x: 12.13, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});

function content(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", lang: "ja-JP" });
  return s;
}

async function build() {
  await loadIcons([
    "FaMicrochip", "FaKey", "FaFileAlt", "FaRandom", "FaPowerOff", "FaShieldAlt", "FaCheckCircle", "FaLaptop", "FaUsb",
    "FaHdd", "FaBan", "FaExclamationTriangle", "FaDatabase", "FaClipboardList", "FaListUl", "FaFolderOpen", "FaFingerprint",
    "FaRegClock", "FaSyncAlt", "FaLifeRing", "FaExchangeAlt", "FaDownload", "FaTachometerAlt", "FaLock", "FaSlidersH",
    "FaCopy", "FaSearch", "FaBuilding", "FaUserShield", "FaFlask", "FaHourglassHalf", "FaArrowRight",
  ]);

  // ---- 1 表紙
  pres.addSection({ title: "はじめに" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "はじめに" });
    s.addText("S-Imager", { placeholder: "title", lang: "ja-JP" });
    s.addText("電源を切る前に、失われるものから確実に保全する", { placeholder: "body", lang: "ja-JP" });
    text(s, "Windows 用 ライブ保全・フォレンジックイメージ作成ツール", { x: 0.8, y: 4.2, w: 8.8, h: 0.45, fontSize: 18, color: WHITE });
    text(s, "v0.1.0　／　2026年12月", { x: 0.8, y: 4.75, w: 8.8, h: 0.4, fontSize: 14, color: TINT });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 2.1, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("S-Imager は、稼働中の Windows PC をその場で保全するためのツールです。電源を切ると失われるものを、取りこぼさずに取ることを目的にしています。");
  }

  // ---- 2 課題
  {
    const s = content("はじめに", "ライブ保全で取りこぼしやすいもの");
    const items = [
      ["FaMicrochip", PURPLE, "メモリ", "電源を切ると消えます。稼働中の状態を残せるのは、電源が入っている今だけです。"],
      ["FaKey", AMBER, "BitLocker", "ロック解除中なら復号した状態で読めます。電源を切ると、回復キーがなければ中身を読めません。"],
      ["FaFileAlt", BLUE, "使用中のファイル", "レジストリ・メールの PST などは普通のコピーでは開けません。読み方によってはアクセス日時も変わります。"],
      ["FaRandom", RED, "保全ミス", "保存先やディスク番号の取り違えで、証拠のディスクにイメージやログを書いてしまいます。"],
    ];
    const w = 2.85, g = 0.243;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.55, w, 4.0, TINT, ttl + " のカード");
      iconCircle(s, ic, x + (w - 1.0) / 2, 1.85, 1.0, col, ttl);
      text(s, ttl, { x: x + 0.2, y: 3.05, w: w - 0.4, h: 0.45, fontSize: 20, bold: true, color: NAVY, align: "center" });
      text(s, body, { x: x + 0.25, y: 3.65, w: w - 0.5, h: 1.8, fontSize: 16 });
    });
    iconCircle(s, "FaExclamationTriangle", 0.6, 5.95, 0.55, RED, "注意");
    text(s, "どれも、電源を切った後や保全が終わった後では取り直せません。", { x: 1.35, y: 5.95, w: 11.3, h: 0.55, fontSize: 18, bold: true, color: RED, valign: "middle" });
    s.addNotes("現場で起きやすい取りこぼしは 4 つです。メモリと BitLocker は電源を切った時点で失われ、使用中のファイルは普通のコピーでは取れません。保存先の取り違えは証拠そのものを壊します。");
  }

  // ---- 3 3 つの柱
  {
    const s = content("はじめに", "S-Imager の 3 つの柱");
    const items = [
      ["FaPowerOff", AMBER, "失われるものから 1 回で", "メモリ → BitLocker 回復キー → 鍵を確かめられないボリュームの復号済み → ディスクを、続けて取得します。"],
      ["FaShieldAlt", BLUE, "物理ディスク単位で照合", "取得元・保存先・作業フォルダ・ログ・実行ファイルを物理ディスクまでたどり、同じなら開始させません。"],
      ["FaCheckCircle", GREEN, "別の実装で検証", "取得後に libewf・pyaff4 で読み直してハッシュを照合します。保全ログは検証の前に書き出します。"],
    ];
    const w = 3.88, g = 0.245;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.6, w, 4.6, TINT, ttl + " のカード");
      iconCircle(s, ic, x + (w - 1.2) / 2, 2.0, 1.2, col, ttl);
      text(s, ttl, { x: x + 0.25, y: 3.5, w: w - 0.5, h: 0.5, fontSize: 20, bold: true, color: NAVY, align: "center" });
      text(s, body, { x: x + 0.35, y: 4.25, w: w - 0.7, h: 1.8, fontSize: 17 });
    });
    s.addNotes("柱は 3 つです。失われるものから順に 1 回で取ること、保全ミスを開始前に止めること、取得したイメージを別の実装で確かめて記録を残すことです。");
  }

  // ---- 4 運用の形
  pres.addSection({ title: "ライブ保全" });
  {
    const s = content("ライブ保全", "運用の形：保全対象の PC で、USB から動かす");
    const boxes = [
      ["FaLaptop", NAVY, "保全対象の PC", "電源を入れたまま\n管理者として起動"],
      ["FaUsb", BLUE, "S-Imager の USB", "インストール不要\n作業フォルダも USB に"],
      ["FaHdd", GREEN, "保存先ディスク", "取得元とは別の\n外付けディスク"],
    ];
    const w = 3.7, gap = 0.515;
    boxes.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (w + gap);
      card(s, x, 1.5, w, 1.95, TINT, ttl + " の枠");
      iconCircle(s, ic, x + 0.25, 1.75, 0.85, col, ttl);
      text(s, ttl, { x: x + 1.25, y: 1.75, w: w - 1.35, h: 0.45, fontSize: 18, bold: true, color: NAVY });
      text(s, body, { x: x + 1.25, y: 2.3, w: w - 1.35, h: 1.0, fontSize: 14 });
      if (i < 2) s.addImage({ data: icons["FaArrowRight:navy"], x: x + w + (gap - 0.35) / 2, y: 2.3, w: 0.35, h: 0.35, altText: "矢印", objectName: "矢印 " + (i + 1) });
    });
    const rows = [
      ["FaBan", NAVY, "対象 PC には何もインストールしません。Python もネットワークも要りません。コピーするのは、作業フォルダを NAS にしてメモリ保全をするときのドライバだけで、読み込んだらすぐ削除します。"],
      ["FaShieldAlt", BLUE, "書き込み先は、安全確認が物理ディスク単位で照合します。取得元と同じディスクなら開始できません。"],
      ["FaExclamationTriangle", AMBER, "動いている Windows 自身の更新（ログ・レジストリなど）は止められません。S-Imager が行った操作は時刻つきでログに残します。"],
    ];
    rows.forEach(([ic, col, body], i) => {
      const y = 3.85 + i * 0.85;
      iconCircle(s, ic, 0.6, y, 0.55, col, "注記 " + (i + 1));
      text(s, body, { x: 1.35, y, w: 11.38, h: 0.6, fontSize: 15, valign: "middle" });
    });
    text(s, "電源を切った媒体・取り外したディスクは、別の保全用 PC から取得することもできます（ハードウェアライトブロッカーと併用）。", { x: 0.6, y: 6.45, w: 12.13, h: 0.35, fontSize: 12, color: MUTED });
    s.addNotes("前提はライブ保全です。対象 PC に USB を挿し、そこから S-Imager を起動します。保存先は別の外付けディスクです。Windows 自身の更新は止められないため、ツールが何をしたかを記録に残します。");
  }

  // ---- 5 1 回で取る
  {
    const s = content("ライブ保全", "電源を切る前に 1 回で取る：BitLocker の取りこぼしを防ぐ");
    const steps = [
      ["メモリ", PURPLE, "<名前>.mem\nディスクを開く前に"],
      ["回復キー", AMBER, "回復パスワードを別ファイルに\n開ける鍵か確かめる"],
      ["復号済み", BLUE, "鍵を確かめられないものを\nWindows が復号した状態で"],
      ["ディスク", GREEN, "残りを元のまま\n鍵ありは暗号化のまま"],
    ];
    const w = 3.1, g = -0.09;
    steps.forEach(([ttl, col, cap], i) => {
      const x = 0.6 + i * (w + g);
      s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 1.45, w, h: 0.85, fill: { color: col }, line: { color: WHITE, width: 1.5 }, objectName: ttl + " の段" });
      text(s, (i + 1) + "　" + ttl, { x: x + (i === 0 ? 0.25 : 0.5), y: 1.45, w: w - 0.9, h: 0.85, fontSize: 20, bold: true, color: WHITE, valign: "middle" });
      text(s, cap, { x: x + 0.25, y: 2.45, w: w - 0.4, h: 0.7, fontSize: 14 });
    });
    text(s, "「ディスクの取得の前にメモリも保全する」と「BitLocker の回復キーを取得する」（既定オン）で、この順に続けて取得します。", { x: 0.6, y: 3.3, w: 12.13, h: 0.45, fontSize: 14, color: NAVY, bold: true });
    const cards = [
      ["FaExclamationTriangle", RED, "開始前に知らせる", "ロック中・回復パスワードなし・暗号化の途中・状態不明を、安全確認の表に注意として出します。"],
      ["FaDatabase", BLUE, "鍵なしでも中身を残す", "鍵を確かめられないボリュームは、どの設定でも必ず復号済みで取得します。量は既定でディスク 1 台分。"],
      ["FaCheckCircle", GREEN, "途中で失敗しても残す", "後の工程が失敗しても、終わった部分は有効です。結果は「一部のみ完了」と表示します。"],
    ];
    const cw = 3.88, cg = 0.245;
    cards.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (cw + cg);
      card(s, x, 3.95, cw, 1.95, TINT, ttl + " のカード");
      iconCircle(s, ic, x + 0.25, 4.15, 0.6, col, ttl);
      text(s, ttl, { x: x + 1.0, y: 4.15, w: cw - 1.2, h: 0.6, fontSize: 18, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 0.25, y: 4.9, w: cw - 0.5, h: 0.9, fontSize: 14 });
    });
    s.addImage({ data: icons["FaKey:amber"], x: 0.6, y: 6.12, w: 0.38, h: 0.38, altText: "鍵", objectName: "鍵のアイコン" });
    text(s, "回復パスワードは通常のログに書かず、別ファイルにだけ保存します。保護の停止・解除など、BitLocker の設定は変えません。", { x: 1.15, y: 6.05, w: 11.58, h: 0.55, fontSize: 14, valign: "middle" });
    s.addNotes("電源を切ると、メモリと復号済みの状態は二度と取れません。物理保全 1 回で、メモリ、回復キー、復号済みのボリューム、ディスクを続けて取ります。鍵を確かめられないボリュームは、どの設定でも必ず復号済みで取ります。回復パスワードがないなど危ない状態は、開始前に安全確認の表で知らせます。");
  }

  // ---- 6 論理保全
  {
    const s = content("ライブ保全", "使用中のファイルも、日時を変えずに取る：論理保全");
    const rows = [
      ["FaHdd", BLUE, "セクタを直接読む", "Windows のファイル機能を使わずにディスクから読みます。使用中のファイルも取れ、アクセス日時を変えません。"],
      ["FaClipboardList", AMBER, "取得開始時を記録", "$MFT・$LogFile・$UsnJrnl:$J を保存し、各ファイルの取得開始時の日時と $FILE_NAME の日時を記録します。"],
      ["FaListUl", PURPLE, "ファイルごとの記録", "所有者・ACL・代替データストリーム・時刻・ハッシュを manifest.json / .csv に残します。"],
      ["FaFolderOpen", GREEN, "AFF4-L で保存", "対応する製品の例は Magnet AXIOM（Cyber 4.5 以降）。FTK Imager では開けません。"],
    ];
    rows.forEach(([ic, col, ttl, body], i) => {
      const y = 1.5 + i * 1.28;
      iconCircle(s, ic, 0.6, y + 0.05, 0.7, col, ttl);
      text(s, ttl, { x: 1.55, y, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: NAVY });
      text(s, runs(body), { x: 1.55, y: y + 0.45, w: 5.6, h: 0.75, fontSize: 14 });
    });
    const stats = [["3,009 件", "直接読みと Windows の一覧が一致"], ["22 秒", "$MFT（4.3 GB）を保存した時間"], ["変化なし", "直接読みしたファイルのアクセス日時"]];
    stats.forEach(([num, lbl], i) => {
      const y = 1.5 + i * 1.5;
      card(s, 7.6, y, 5.13, 1.3, TINT, "実測 " + (i + 1));
      text(s, num, { x: 7.9, y: y + 0.12, w: 4.6, h: 0.7, fontSize: 36, bold: true, color: BLUE });
      text(s, lbl, { x: 7.9, y: y + 0.82, w: 4.6, h: 0.4, fontSize: 14 });
    });
    text(s, "開発機の C:（NTFS・管理者）で確認（2026-11-24）。日時は取得しない対照フォルダと比べました。FAT・exFAT は試験用イメージでの自動テストのみです。", { x: 7.6, y: 5.95, w: 5.13, h: 0.7, fontSize: 12, color: MUTED });
    s.addNotes("ファイル単位で取りたいときは論理保全です。セクタを直接読むので、使用中のレジストリや PST も取れ、アクセス日時を変えません。取得開始時の $MFT なども一緒に保存するので、取得時点の日時を後から示せます。");
  }

  // ---- 7 メモリ保全
  {
    const s = content("ライブ保全", "メモリ保全：Windows 標準のドライバには触れない");
    const rows = [
      ["FaMicrochip", PURPLE, "専用の名前で読み込む", "同梱 WinPmem のドライバだけを取り出し、S-Imager 専用のサービス名で読み込みます。WinPmem.exe は実行しません。"],
      ["FaFingerprint", BLUE, "読みながらハッシュ", "MD5・SHA-256 を読み取りと同時に計算し、再読込で照合します。読めないページは 0 で埋めて位置を記録します。"],
      ["FaRegClock", AMBER, "操作を時刻つきで記録", "ドライバの置き場所・登録・読み込み・解放・削除を、時刻つきでログに残します。作業フォルダが NAS のときは C:\\Windows\\Temp に置き、読み込んだらすぐ削除します。"],
    ];
    rows.forEach(([ic, col, ttl, body], i) => {
      const y = 1.5 + i * 1.5;
      iconCircle(s, ic, 0.6, y + 0.05, 0.8, col, ttl);
      text(s, ttl, { x: 1.65, y, w: 5.7, h: 0.42, fontSize: 18, bold: true, color: NAVY });
      text(s, body, { x: 1.65, y: y + 0.48, w: 5.7, h: 0.9, fontSize: 14 });
    });
    text(s, "保存先は Windows が入っているディスク以外。物理保全の前に続けて取ることもできます。", { x: 0.6, y: 6.1, w: 6.8, h: 0.6, fontSize: 14, color: NAVY, bold: true });
    card(s, 7.9, 1.5, 4.83, 5.2, TINT, "ドライバの流れの枠");
    text(s, "ドライバの扱い", { x: 8.2, y: 1.7, w: 4.3, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    const flow = ["取り出す", "専用の名前で登録", "読み込む", "メモリを読み取る", "解放する", "削除する"];
    flow.forEach((t, i) => {
      const y = 2.25 + i * 0.66;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.2, y, w: 4.23, h: 0.5, rectRadius: 0.25, fill: { color: i === 3 ? PURPLE : WHITE }, line: { color: PURPLE, width: 1.25 }, objectName: "段 " + (i + 1) });
      text(s, (i + 1) + "　" + t, { x: 8.45, y, w: 3.8, h: 0.5, fontSize: 14, bold: i === 3, color: i === 3 ? WHITE : INK, valign: "middle" });
    });
    text(s, "Windows 標準の pmem サービスには触れません。", { x: 8.2, y: 6.2, w: 4.3, h: 0.35, fontSize: 12, color: MUTED });
    s.addNotes("メモリは最も失われやすいので最初に取ります。ドライバは専用の名前で読み込み、終わったら削除します。Windows 標準の pmem サービスを消してしまう問題を避けるための作りです。Windows はネットワーク上のドライバを読み込めないため、作業フォルダが NAS のときだけ、この PC の C:\\Windows\\Temp に置いて読み込み、すぐ削除します。");
  }

  // ---- 8 安全確認
  pres.addSection({ title: "保全ミスを防ぐ・検証" });
  {
    const s = content("保全ミスを防ぐ・検証", "開始前に、関係する場所をすべて物理ディスクで照合");
    card(s, 0.6, 1.55, 2.9, 3.9, "FBE9E9", "取得元の枠");
    iconCircle(s, "FaHdd", 0.6 + (2.9 - 1.0) / 2, 1.85, 1.0, RED, "取得元");
    text(s, "取得元", { x: 0.8, y: 3.0, w: 2.5, h: 0.45, fontSize: 20, bold: true, color: NAVY, align: "center" });
    text(s, "物理ディスク 0", { x: 0.8, y: 3.5, w: 2.5, h: 0.4, fontSize: 16, bold: true, color: RED, align: "center" });
    text(s, "対象 PC の内蔵ディスク", { x: 0.8, y: 3.95, w: 2.5, h: 0.4, fontSize: 14, align: "center" });
    const hx = 3.9;
    text(s, "照合する場所（例）", { x: hx + 0.2, y: 1.5, w: 3.8, h: 0.35, fontSize: 12, color: MUTED });
    text(s, "どの物理ディスクか", { x: hx + 4.3, y: 1.5, w: 2.8, h: 0.35, fontSize: 12, color: MUTED });
    text(s, "判定", { x: hx + 7.25, y: 1.5, w: 1.5, h: 0.35, fontSize: 12, color: MUTED, align: "center" });
    const rows = [
      ["実行ファイル（EXE・DLL）", "物理ディスク 1（USB）", "SAFE", GREEN],
      ["作業フォルダ・TEMP", "物理ディスク 1（USB）", "SAFE", GREEN],
      ["保存先フォルダ", "物理ディスク 2（外付け）", "SAFE", GREEN],
      ["ログ保存先", "物理ディスク 0", "UNSAFE", RED],
      ["ネットワーク保存先", "実体を特定できない", "UNKNOWN", AMBER],
    ];
    rows.forEach(([a, b, j, col], i) => {
      const y = 1.9 + i * 0.72;
      const bad = j === "UNSAFE";
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: hx, y, w: 8.83, h: 0.6, rectRadius: 0.08, fill: { color: bad ? "FBE9E9" : TINT }, line: { color: bad ? RED : TINT, width: bad ? 1.5 : 0 }, objectName: a + " の行" });
      text(s, a, { x: hx + 0.2, y, w: 4.0, h: 0.6, fontSize: 15, bold: true, color: NAVY, valign: "middle" });
      text(s, b, { x: hx + 4.3, y, w: 2.9, h: 0.6, fontSize: 15, color: bad ? RED : INK, bold: bad, valign: "middle" });
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: hx + 7.3, y: y + 0.1, w: 1.4, h: 0.4, rectRadius: 0.2, fill: { color: col }, line: { color: col, width: 0 }, objectName: a + " の判定" });
      text(s, j, { x: hx + 7.3, y: y + 0.1, w: 1.4, h: 0.4, fontSize: 12, bold: true, color: WHITE, align: "center", valign: "middle" });
    });
    s.addShape(pres.shapes.LINE, { x: 3.5, y: 1.9 + 3 * 0.72 + 0.3, w: 0.4, h: 0.0, line: { color: RED, width: 2, dashType: "dash" }, objectName: "取得元とログの対応線" });
    text(s, "同じ物理ディスク → 開始できない（別パーティションでも同じ）", { x: hx, y: 5.5, w: 8.83, h: 0.35, fontSize: 14, bold: true, color: RED });
    const legend = [["SAFE", GREEN, "確認できた"], ["UNSAFE", RED, "禁止に当たる"], ["UNKNOWN", AMBER, "判定できない"]];
    legend.forEach(([j, col, t], i) => {
      const x = 0.6 + i * 2.75;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 6.15, w: 1.25, h: 0.38, rectRadius: 0.19, fill: { color: col }, line: { color: col, width: 0 }, objectName: j + " の凡例" });
      text(s, j, { x, y: 6.15, w: 1.25, h: 0.38, fontSize: 11, bold: true, color: WHITE, align: "center", valign: "middle" });
      text(s, t, { x: x + 1.35, y: 6.15, w: 1.35, h: 0.38, fontSize: 12, valign: "middle" });
    });
    card(s, 8.95, 6.0, 3.78, 0.7, TINT, "開始条件");
    text(s, "すべて SAFE ＋ 目視確認のチェック\n→「取得開始」が押せる", { x: 9.1, y: 6.03, w: 3.5, h: 0.64, fontSize: 12, bold: true, color: NAVY, valign: "middle" });
    s.addNotes("ここがツールの中心です。取得元・実行ファイル・作業フォルダ・保存先・ログを、ドライブ文字ではなく物理ディスクまでたどって照合します。1 つでも赤か黄があれば開始できません。例外設定はありません。");
  }

  // ---- 9 画面
  {
    const s = content("保全ミスを防ぐ・検証", "画面は手順のタブを左から進めるだけ");
    const IW = 1280, IH = 340;
    const ix = 1.25, iw = 11.48, ih = iw * IH / IW;
    s.addImage({ path: path.join(ROOT, "docs", "screenshots", "intro_source_select.png"), x: ix, y: 1.45, w: iw, h: ih, altText: "S-Imager の取得元選択の画面", objectName: "画面写真" });
    s.addShape(pres.shapes.RECTANGLE, { x: ix, y: 1.45, w: iw, h: ih, fill: { type: "none" }, line: { color: "C9D2E3", width: 1 }, objectName: "画面写真の枠" });
    const marks = [[1, 0.85, 1.45 + ih * (90 / IH)], [2, 0.85, 1.45 + ih * (133 / IH)], [3, 0.85, 1.45 + ih * (298 / IH)]];
    marks.forEach(([n, x, y]) => {
      s.addShape(pres.shapes.OVAL, { x: x - 0.2, y: y - 0.2, w: 0.4, h: 0.4, fill: { color: AMBER }, line: { color: WHITE, width: 1.5 }, objectName: "番号 " + n });
      text(s, String(n), { x: x - 0.2, y: y - 0.2, w: 0.4, h: 0.4, fontSize: 14, bold: true, color: WHITE, align: "center", valign: "middle" });
    });
    const cols = [
      ["機能のタブ", "物理・論理・メモリ・レスキュー保全から、検証・変換・復元まで切り替えます。"],
      ["手順のタブ", "取得元選択 → 取得設定 → 安全確認 → 進捗 → 結果。左から順に進めるだけです。"],
      ["番号ではなく中身で確認", "モデル・シリアル・容量・実行元・BitLocker・VSS・トリムを一覧に。見出しに台数、入りきらないと赤字。"],
    ];
    const w = 3.88, g = 0.245;
    cols.forEach(([ttl, body], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 4.9, w, 1.8, TINT, ttl + " のカード");
      s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: 5.08, w: 0.45, h: 0.45, fill: { color: AMBER }, line: { color: AMBER, width: 0 }, objectName: "番号 " + (i + 1) + " の説明" });
      text(s, String(i + 1), { x: x + 0.25, y: 5.08, w: 0.45, h: 0.45, fontSize: 15, bold: true, color: WHITE, align: "center", valign: "middle" });
      text(s, ttl, { x: x + 0.85, y: 5.08, w: w - 1.0, h: 0.45, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
      text(s, body, { x: x + 0.25, y: 5.68, w: w - 0.5, h: 0.95, fontSize: 14 });
    });
    s.addNotes("画面は上の機能タブと、その下の手順タブだけです。取得元は番号ではなく、モデル・シリアル・容量で確かめてもらう作りです。");
  }

  // ---- 10 検証とログ
  {
    const s = content("保全ミスを防ぐ・検証", "検証とログ：あとから説明できる形で残す");
    const flow = [
      ["取得完了", "取得時ハッシュを計算済み", NAVY],
      ["保全ログを先に書き出す", "取得元の情報・安全確認の結果・取得時ハッシュ", AMBER],
      ["別の実装で読み直す", "E01 は libewf、AFF4 は pyaff4 で照合", BLUE],
      ["ログを検証結果で更新", "途中で止めても、取得の記録は残る", GREEN],
    ];
    flow.forEach(([ttl, sub, col], i) => {
      const y = 1.5 + i * 1.15;
      s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.12, w: 0.6, h: 0.6, fill: { color: col }, line: { color: col, width: 0 }, objectName: "段 " + (i + 1) });
      text(s, String(i + 1), { x: 0.6, y: y + 0.12, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: WHITE, align: "center", valign: "middle" });
      if (i < 3) s.addShape(pres.shapes.LINE, { x: 0.9, y: y + 0.75, w: 0, h: 0.5, line: { color: "C9D2E3", width: 2 }, objectName: "つなぎ線 " + (i + 1) });
      text(s, ttl, { x: 1.4, y: y + 0.05, w: 5.4, h: 0.42, fontSize: 18, bold: true, color: NAVY });
      text(s, sub, { x: 1.4, y: y + 0.5, w: 5.4, h: 0.38, fontSize: 14 });
    });
    text(s, "検証結果", { x: 7.3, y: 1.5, w: 5.4, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    const res = [["PASS", GREEN, "読み直したハッシュが取得時と一致"], ["FAIL", RED, "不一致・破損、または検証の前後でファイルが置き換わった"], ["INCOMPLETE", AMBER, "取得・検証が完了していない（ファイルの欠落を含む）"], ["NOT_VERIFIED", MUTED, "検証をしていない"]];
    res.forEach(([j, col, t], i) => {
      const y = 2.0 + i * 0.95;
      card(s, 7.3, y, 5.43, 0.82, TINT, j + " の行");
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.45, y: y + 0.2, w: 1.75, h: 0.42, rectRadius: 0.21, fill: { color: col }, line: { color: col, width: 0 }, objectName: j + " の札" });
      text(s, j, { x: 7.45, y: y + 0.16, w: 1.75, h: 0.5, fontSize: 12, fontFace: "Arial", bold: true, color: WHITE, align: "center", valign: "middle" });
      text(s, t, { x: 9.35, y: y + 0.06, w: 3.25, h: 0.7, fontSize: 13, valign: "middle" });
    });
    card(s, 0.6, 6.0, 12.13, 0.75, "FDF4E1", "動いているディスクの注記");
    iconCircle(s, "FaSyncAlt", 0.8, 6.1, 0.55, AMBER, "注記");
    text(s, "動いているディスクのハッシュは、読んだ時点の内容です。取り直して一致しないのは正常で、報告書には取得の開始・終了時刻と一緒に書きます。", { x: 1.55, y: 6.03, w: 11.0, h: 0.7, fontSize: 14, valign: "middle" });
    s.addNotes("取得が終わった時点で保全ログを書き出し、その後で別の実装で読み直して検証します。検証を途中で止めても取得の記録は残ります。ライブ保全ではディスクが動いているので、ハッシュの意味を報告書でどう書くかもあわせて示しています。");
  }

  // ---- 11 速度
  {
    const s = content("保全ミスを防ぐ・検証", "圧縮しても速い：マルチコアで並列に圧縮");
    s.addChart(pres.charts.BAR, [{ name: "取得速度", labels: ["E01 非圧縮", "RAW", "E01 Deflate L1", "AFF4 Snappy", "AFF4 LZ4"], values: [124.8, 191.6, 437.6, 492.3, 771.2] }], {
      x: 0.6, y: 1.45, w: 7.4, h: 4.2, barDir: "bar", chartColors: [THEME.colors.accent1],
      showTitle: true, title: "取得速度（MB/s、圧縮はワーカー 8）", titleFontFace: FONT, titleFontSize: 14, titleColor: THEME.colors.dk2,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", dataLabelFontFace: FONT, dataLabelFontSize: 12, dataLabelColor: THEME.colors.dk1,
      catAxisLabelFontFace: FONT, catAxisLabelFontSize: 12, catAxisLabelColor: THEME.colors.dk1,
      valAxisLabelFontFace: FONT, valAxisLabelFontSize: 11, valAxisLabelColor: THEME.colors.accent6, valAxisMinVal: 0, valAxisMaxVal: 900,
      valGridLine: { color: "E3E8F0", size: 0.75 }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 60,
      objectName: "取得速度のグラフ", altText: "形式ごとの取得速度の棒グラフ",
    });
    text(s, "※ AFF4（3 方式とも）は FTK Imager 4.7.3 で読めることを確認。\nX-Ways・EnCase などは未確認。LZ4 はツールで書き方が違うため特に注意。", { x: 0.6, y: 5.72, w: 7.4, h: 0.5, fontSize: 12, bold: true, color: AMBER });
    const stats = [["3.1 倍", "E01 Deflate の並列化（ワーカー 1 → 8）"], ["899 MB/s", "E01 の検証（libewf で並列読み取り）"], ["64 %", "試験データでのサイズ削減（ゼロ・文字・乱数が約 1/3 ずつ）"]];
    stats.forEach(([num, lbl], i) => {
      const y = 1.45 + i * 1.62;
      card(s, 8.4, y, 4.33, 1.45, TINT, "数値 " + (i + 1));
      text(s, num, { x: 8.65, y: y + 0.15, w: 3.9, h: 0.72, fontSize: 36, bold: true, color: BLUE });
      text(s, lbl, { x: 8.65, y: y + 0.9, w: 3.9, h: 0.45, fontSize: 13 });
    });
    text(s, "測定条件：既存の RAW イメージ（1 GiB の混在データ）を取得元、保存先は NVMe、OS のキャッシュ有効、各 1 回の測定。圧縮率はデータ次第で、暗号化されたディスクはほとんど縮みません。実ディスク全体を物理保全で取得したときの速度は、まだ測っていません。", { x: 0.6, y: 6.35, w: 12.13, h: 0.5, fontSize: 11, color: MUTED });
    s.addNotes("圧縮はマルチコアで並列に動くので、E01 の Deflate でも 1 本のときの 3.1 倍出ます。条件は開発機での測定で、実際のディスクからの速度はまだ測っていない点に注意してください。");
  }

  // ---- 12 全機能
  pres.addSection({ title: "機能と導入" });
  {
    const s = content("機能と導入", "保全の全工程を 1 つのツールで");
    const items = [
      ["FaHdd", BLUE, "物理保全", "E01 / RAW / AFF4"], ["FaFolderOpen", GREEN, "論理保全", "ファイル単位で AFF4-L"],
      ["FaMicrochip", PURPLE, "メモリ保全", "稼働中の PC のメモリ"], ["FaLifeRing", RED, "レスキュー保全", "障害媒体を段階的に"],
      ["FaShieldAlt", GREEN, "イメージ検証", "いつでも検証し直す"], ["FaExchangeAlt", BLUE, "イメージ変換", "VHD / VHDX からも"],
      ["FaDownload", AMBER, "復元・複製", "イメージ → ディスク"], ["FaTachometerAlt", PURPLE, "ベンチマーク", "形式ごとの速度を実測"],
      ["FaLock", NAVY, "USBライトブロッカー", "書き込みを拒否させる"], ["FaSlidersH", MUTED, "初期設定", "組織の既定値を画面で"],
    ];
    const w = 2.25, h = 2.15, gx = 0.22, gy = 0.25;
    items.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + (i % 5) * (w + gx), y = 1.5 + Math.floor(i / 5) * (h + gy);
      card(s, x, y, w, h, TINT, ttl + " のカード");
      iconCircle(s, ic, x + (w - 0.75) / 2, y + 0.22, 0.75, col, ttl);
      text(s, ttl, { x: x + 0.1, y: y + 1.07, w: w - 0.2, h: 0.4, fontSize: 15, bold: true, color: NAVY, align: "center" });
      text(s, body, { x: x + 0.15, y: y + 1.5, w: w - 0.3, h: 0.55, fontSize: 12, align: "center" });
    });
    text(s, "USBライトブロッカーなど Windows の設定を変える機能は、保全用 PC で使います（ライブ保全の対象 PC では使いません）。", { x: 0.6, y: 6.35, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("取得だけでなく、障害媒体の救出、検証、形式の変換、ディスクへの書き戻しまで 1 つのツールで行えます。Windows の設定を変える機能は、対象 PC では使わず保全用 PC で使います。");
  }

  // ---- 13 関連ツール
  {
    const s = content("機能と導入", "関連ツール（別のアプリ）");
    const tools = [
      ["FaCopy", BLUE, "S-One Imager", "ボタン 1 つでディスクの完全コピー",
        "パソコンに詳しくない人が、自分の PC の内蔵ディスク全部の完全コピーを USB に作ります。電磁的記録提供命令のように、本人が提供する場面を想定しています。",
        ["E01 で取得し、読み直して照合", "内蔵ディスクを全部（外付け・仮想は除く）", "BitLocker は解除中なら復号済みも取得＋回復キー", "取得エンジン・安全確認は S-Imager と共通"]],
      ["FaSearch", PURPLE, "S-Triage", "収集 → 解析 → レポート",
        "稼働中の PC から調査に使う記録を集め、その場で解析して、画面と 1 ファイルの HTML レポートで見られるようにします。",
        ["使用中のレジストリ・$MFT はボリュームを直接読む", "USB 履歴・実行痕跡・ブラウザ履歴・イベントログ", "日時を 1 本にまとめた統合タイムライン", "S-Imager とは別に、単独で動く"]],
    ];
    const w = 5.94, g = 0.25;
    tools.forEach(([ic, col, name, tag, body, list], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.5, w, 4.75, TINT, name + " のカード");
      iconCircle(s, ic, x + 0.35, 1.75, 1.0, col, name);
      text(s, name, { x: x + 1.6, y: 1.75, w: w - 1.9, h: 0.5, fontSize: 24, bold: true, color: NAVY });
      text(s, tag, { x: x + 1.6, y: 2.3, w: w - 1.9, h: 0.45, fontSize: 16, bold: true, color: col });
      text(s, body, { x: x + 0.35, y: 3.0, w: w - 0.7, h: 1.2, fontSize: 15 });
      list.forEach((t, k) => {
        const y = 4.35 + k * 0.45;
        s.addShape(pres.shapes.OVAL, { x: x + 0.33, y: y + 0.04, w: 0.3, h: 0.3, fill: { color: col }, line: { color: col, width: 0 }, objectName: name + " の項目 " + (k + 1) + " の丸" });
        s.addImage({ data: icons["FaCheckCircle"], x: x + 0.38, y: y + 0.09, w: 0.2, h: 0.2, altText: "項目", objectName: name + " の項目 " + (k + 1) + " のアイコン" });
        text(s, t, { x: x + 0.8, y, w: w - 1.1, h: 0.38, fontSize: 14, valign: "middle" });
      });
    });
    text(s, "どちらも管理者として起動し、Python 不要。実機（管理者）での取得はまだ確認していません。", { x: 0.6, y: 6.4, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
    s.addNotes("同じ考え方で作った別のアプリが 2 つあります。S-One Imager は S-Imager の取得エンジンを使い、本人がボタン 1 つで完全コピーを作るためのものです。S-Triage は痕跡をその場で集めて読めるレポートにします。");
  }

  // ---- 14 導入と運用
  {
    const s = content("機能と導入", "導入と運用");
    const steps = [
      ["FaUsb", BLUE, "配布フォルダを USB に", "S-Imager フォルダをコピーするだけ。Python 不要・オフラインで動きます。"],
      ["FaBuilding", PURPLE, "組織の既定値", "「初期設定」タブで、形式・分割サイズ・ハッシュを全員にそろえます。"],
      ["FaUserShield", AMBER, "対象 PC で起動", "S-Imager.exe は常に管理者として起動します。UAC の確認が出ます。"],
      ["FaCheckCircle", GREEN, "安全確認 → 取得", "全項目 SAFE と目視確認で開始。TXT と JSON の保全ログが残ります。"],
    ];
    const w = 2.75, g = (12.13 - 4 * 2.75) / 3;
    steps.forEach(([ic, col, ttl, body], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.55, w, 3.95, TINT, ttl + " のカード");
      text(s, String(i + 1), { x: x + 0.3, y: 1.75, w: 0.8, h: 0.8, fontSize: 40, bold: true, color: col });
      iconCircle(s, ic, x + w - 1.15, 1.8, 0.8, col, ttl);
      text(s, ttl, { x: x + 0.3, y: 2.95, w: w - 0.5, h: 0.75, fontSize: 18, bold: true, color: NAVY });
      text(s, body, { x: x + 0.3, y: 3.75, w: w - 0.55, h: 1.6, fontSize: 15 });
      if (i < 3) s.addImage({ data: icons["FaArrowRight:navy"], x: x + w + (g - 0.25) / 2, y: 3.45, w: 0.25, h: 0.25, altText: "矢印", objectName: "矢印 " + (i + 1) });
    });
    text(s, "表示は日本語と英語に対応（Windows の表示言語で自動選択）。保全ログは取得した時点の言語で出力します。操作の詳細は「S-Imager 操作マニュアル」をご覧ください。", { x: 0.6, y: 5.95, w: 12.13, h: 0.7, fontSize: 14, color: INK });
    s.addNotes("導入はフォルダを USB にコピーするだけです。組織で決めたい値は初期設定タブで全員の初期値にできます。");
  }

  // ---- 15 確認状況
  {
    const s = content("機能と導入", "確かめたこと・これから確かめること");
    const cols = [
      ["FaCheckCircle", GREEN, "E8F5EE", "確かめたこと", [
        "安全確認の判定（同じ物理ディスク・識別情報の不一致など、模擬構成と一部実機）",
        "RAW・E01・AFF4 を libewf・pyaff4・FTK Imager で読み、ハッシュが一致",
        "1 バイトの改ざんで FAIL、ファイル欠落で INCOMPLETE",
        "読み取り専用にした USB SSD のセクタを読めること（2026-10-23）",
        "論理保全の直接読み：使用中ファイル・アクセス日時（開発機の C:、2026-11-24）",
        "メモリ保全のドライバ単体（管理者、2026-10-13）",
      ]],
      ["FaHourglassHalf", AMBER, "FDF4E1", "これから確かめること", [
        "BitLocker 媒体での取得と回復キーの照合",
        "メモリ保全タブからの実取得",
        "X-Ways・EnCase での読み込み",
        "実ディスク全体の物理保全（取得・検証・速度）",
        "実際の障害媒体でのレスキュー保全",
        "Python のない別 PC での EXE 起動",
      ]],
    ];
    const w = 5.94, g = 0.25;
    cols.forEach(([ic, col, bg, ttl, list], i) => {
      const x = 0.6 + i * (w + g);
      card(s, x, 1.5, w, 5.2, bg, ttl + " の枠");
      iconCircle(s, ic, x + 0.3, 1.7, 0.65, col, ttl);
      text(s, ttl, { x: x + 1.15, y: 1.7, w: w - 1.4, h: 0.65, fontSize: 20, bold: true, color: NAVY, valign: "middle" });
      s.addText(list.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < list.length - 1, paraSpaceAfter: 8 } })),
        { x: x + 0.3, y: 2.6, w: w - 0.6, h: 3.95, fontSize: 14, color: INK, valign: "top", margin: 0, isTextBox: true, lang: "ja-JP", objectName: ttl + " の一覧" });
    });
    s.addNotes("BitLocker の実媒体での取得やメモリ保全タブからの実取得など、管理者権限と実機が要る試験はまだ残っています。試験の手順は用意してあります。");
  }

  // ---- 16 まとめ
  pres.addSection({ title: "まとめ" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "まとめ" });
    s.addText("まとめ", { placeholder: "title", lang: "ja-JP" });
    s.addText("取り直せないものを、確実に、説明できる形で", { placeholder: "body", lang: "ja-JP" });
    const rows = [
      ["FaPowerOff", AMBER, "電源を切る前に、メモリ・回復キー・ディスクを 1 回で取る"],
      ["FaShieldAlt", BLUE, "物理ディスク単位の照合で、保全ミスを開始前に止める"],
      ["FaCheckCircle", GREEN, "別の実装で検証し、保全ログは検証の前に残す"],
    ];
    rows.forEach(([ic, col, t], i) => {
      const y = 4.35 + i * 0.75;
      iconCircle(s, ic, 0.8, y, 0.55, col, "まとめ " + (i + 1));
      text(s, t, { x: 1.6, y, w: 8.4, h: 0.55, fontSize: 20, color: WHITE, valign: "middle" });
    });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 2.1, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("取り直せないものを、確実に、あとから説明できる形で残す。それが S-Imager の目的です。");
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  // テーマの日本語用フォント（ea と Jpan）も BIZ UDPゴシック にする。lang ja-JP の文字は Jpan が使われる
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
