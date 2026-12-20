// S-Imager 保全ログに残す項目の一覧を作る。
// 実行: NODE_PATH=<npm root -g> node tools/make_pptx_logitems.js <出力.pptx> <pptx スキルの scripts/apply_theme.js>
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(process.argv[2] || path.join(ROOT, "docs", "S-Imager_保全ログの項目.pptx"));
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
pres.title = "S-Imager 保全ログの項目";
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
    { text: { text: "S-Imager 保全ログの項目", options: { x: 0.6, y: 7.0, w: 4, h: 0.3, fontSize: 10, color: MUTED, margin: 0, isTextBox: true } } },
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


const HEAD_FILL = "0F1E3D", ZEBRA = "F5F7FB", LINE = "D5DCE8";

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

function tbl(s, head, rows, o) {
  const fs_ = o.fontSize || 13;
  const H = head.map((t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HEAD_FILL }, fontSize: fs_ } }));
  const B = rows.map((r, i) => r.map((c, j) => {
    const bold = j === 0 && o.boldFirst !== false;
    return { text: runs(c, { bold }), options: { fill: { color: i % 2 ? ZEBRA : "FFFFFF" }, bold, color: j === 0 ? "0F1E3D" : "1A2233" } };
  }));
  s.addTable([H, ...B], {
    x: o.x, y: o.y, w: o.w, colW: o.colW, fontSize: fs_, valign: "middle", lang: "ja-JP",
    border: { type: "solid", pt: 0.5, color: LINE }, margin: [0.07, 0.1, 0.07, 0.1], objectName: o.name || "項目の表",
  });
}

function note(s, t, y) {
  text(s, runs(t), { x: 0.6, y: y || 6.45, w: 12.13, h: 0.4, fontSize: 13, color: MUTED });
}

async function build() {
  await loadIcons(["FaHdd", "FaLifeRing", "FaFolderOpen", "FaMicrochip", "FaFileAlt", "FaBan", "FaKey", "FaUsb", "FaShieldAlt", "FaCheckCircle"]);

  // ---- 1 表紙
  pres.addSection({ title: "はじめに" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "はじめに" });
    s.addText("保全ログに残す項目", { placeholder: "title", lang: "ja-JP" });
    s.addText("S-Imager の取得ログに、何が記録されるか", { placeholder: "body", lang: "ja-JP" });
    text(s, "プログラムの中身と、実際に出力したログで確かめた一覧", { x: 0.8, y: 4.2, w: 8.8, h: 0.45, fontSize: 18, color: WHITE });
    text(s, "S-Imager v0.1.0　／　2026年12月14日 時点", { x: 0.8, y: 4.75, w: 8.8, h: 0.4, fontSize: 14, color: TINT });
    s.addImage({ path: path.join(ROOT, "assets", "s_imager.png"), x: 10.0, y: 2.1, w: 2.4, h: 2.4, altText: "S-Imager のアイコン", objectName: "アプリのアイコン" });
    s.addNotes("S-Imager の保全ログに記録される項目を、保全の種類ごとに一覧にしました。項目はプログラムの書き出し処理から拾い、試験用イメージで実際に出したログと照らし合わせています。");
  }

  // ---- 2 ログの種類とファイル
  {
    const s = content("はじめに", "保全ログは 4 種類。どれも TXT と JSON の両方を残す");
    const kinds = [
      ["FaHdd", BLUE, "物理保全", "ディスク全体・ボリューム"],
      ["FaLifeRing", RED, "レスキュー保全", "エラーのあるディスク"],
      ["FaFolderOpen", GREEN, "論理保全", "ファイル・フォルダ単位"],
      ["FaMicrochip", PURPLE, "メモリ保全", "稼働中の物理メモリ"],
    ];
    kinds.forEach(([ic, col, t, sub], i) => {
      const y = 1.45 + i * 1.22;
      card(s, 0.6, y, 3.6, 1.07, TINT, t + " のカード");
      iconCircle(s, ic, 0.8, y + 0.2, 0.65, col, t);
      text(s, t, { x: 1.65, y: y + 0.17, w: 2.4, h: 0.4, fontSize: 17, bold: true, color: NAVY });
      text(s, sub, { x: 1.65, y: y + 0.57, w: 2.45, h: 0.35, fontSize: 12, color: MUTED });
    });
    tbl(s, ["ファイル", "置き場所", "中身"], [
      ["<名前>_<日時>.log.txt", "ログ保存先", "人が読む形（UTF-8）"],
      ["<名前>_<日時>.log.json", "ログ保存先", "全項目（ツールで読む用）"],
      ["<名前>.txt", "イメージと同じフォルダ", "物理保全の完了時。TXT と同じ"],
      ["<名前>.INCOMPLETE.txt", "イメージと同じフォルダ", "物理保全が途中で止まったとき"],
      ["<名前>.rescue.log.txt / .json", "ログ保存先・イメージ隣", "最新の回。各回は <名前>_rescue_logs"],
      ["<名前>.affected_files.csv", "ログ保存先", "読めなかった範囲のファイル"],
      ["<名前>.manifest.json / .csv", "論理保全の保存先", "論理保全：ファイルごとの記録"],
      ["イメージ検証・変換・復元のログ", "ログ保存先", "保全ログと同じく TXT と JSON"],
    ], { x: 4.5, y: 1.45, w: 8.23, colW: [3.15, 2.2, 2.88], name: "ログファイルの表" });
    note(s, "同じ名前のログがあるときは _2、_3 を付け、上書きしません。ログ保存先が取得元と同じ物理ディスクのときは、ログを書きません。", 6.35);
    s.addNotes("保全の種類ごとにログがあり、どれも人が読む TXT と、全項目を持つ JSON を残します。物理保全は、イメージの隣にも同じ内容の TXT を置きます。途中で止まったときは名前に INCOMPLETE を付けます。");
  }

  // ---- 3 物理保全 1
  pres.addSection({ title: "物理保全" });
  {
    const s = content("物理保全", "物理保全ログ（1）見出し・取得元・ケース情報・時刻の照合");
    tbl(s, ["欄", "記録する項目"], [
      ["見出し", "アプリ名・版／取得開始日時・取得終了日時・ログ更新日時（タイムゾーン付き）／結果（取得完了・読み取りエラーあり・中止・安全確認により取得せず など）"],
      ["[取得元]", "種別（ディスク全体・ボリューム・BitLocker 復号済み など）／対象／デバイスパス（\\\\.\\PhysicalDriveN など）／モデル／シリアル／接続方式"],
      ["[取得元] USB", "USB 機器のインスタンス ID／VID・PID／USB シリアル（Windows の記録。機器が報告しないときは「Windows が接続位置から付けた値」と明記）／機器の名前／接続位置／USB ドライバ"],
      ["[取得元] 容量など", "容量（bytes）／セクタサイズ／BitLocker の状態"],
      ["[取得元] 書き込み・履歴", "USB ライトブロッカー／自動マウント／USB メモリ読み取り拒否（使ったとき）／VSS の数／前回のトリム（この PC の記録）／削除時の TRIM（この PC の設定）"],
      ["[ケース情報]", "事件番号／証拠番号／担当者／証拠名（Description）／備考（入力したものだけ）"],
      ["[時刻の照合]", "時刻サーバー：サーバー名・サーバーの時刻・その瞬間の PC の時刻・ずれ・往復時間／基準の時計：基準・基準の時刻・その瞬間の PC の時刻・ずれ"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.4, 9.73], name: "物理保全ログの表 1" });
    note(s, "USB の項目は、取得元が USB 接続のときに出ます。時刻の照合は、この PC の内蔵ディスクを取るときに出ます。", 6.35);
    s.addNotes("物理保全ログの前半です。取得元には、ディスクの識別に必要なモデル・シリアルに加えて、USB 接続ならインスタンス ID などを記録します。ケース情報は入力した項目だけを書きます。時刻の照合は、PC の時計が時刻サーバーや基準の時計とどれだけずれていたかを記録します。");
  }

  // ---- 4 物理保全 2 安全確認
  {
    const s = content("物理保全", "物理保全ログ（2）実行環境・安全確認");
    tbl(s, ["区分", "項目（判定 SAFE／UNSAFE／UNKNOWN／NOTICE と、内容・パス・物理ディスク番号）"], [
      ["実行ファイル", "実行中のプログラム・同梱ライブラリの場所（最大 4 件）／実行元ディスク（取得元と同じ物理ディスクなら UNSAFE）"],
      ["実行環境", "管理者権限（バックアップ特権の有無）"],
      ["取得元", "物理ディスクの特定／媒体の同一性（選んだときと取得時で同じ媒体か）／ドライブの最適化（トリム）の予約が近いときの注意（NOTICE）"],
      ["保存先", "保存先ごとの物理ディスク／出力ファイル名（既存ファイルを上書きしないか）／容量・ファイルシステム"],
      ["作業領域", "作業フォルダ／ログ保存先／一時ファイル／設定ファイル／キャッシュ／エンジン作業領域／クラッシュダンプ出力先／環境変数 TEMP・TMP／GetTempPath"],
      ["BitLocker", "暗号化ボリュームの注意（ロック中・回復パスワードなし・暗号化の途中・状態不明）"],
      ["書き込み防止", "USB ライトブロッカーの状態（使ったとき）"],
      ["総合判定", "すべての項目をまとめた判定（UNSAFE が 1 つでもあれば取得しない）"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.0, 10.13], name: "安全確認の表" });
    note(s, "どの項目も「[判定] 区分 / 項目: 内容 (パス)」の 1 行で書きます。取得元と同じ物理ディスクに書く場所がないことを、ここで残します。", 6.35);
    s.addNotes("安全確認の結果は、画面に出たものと同じ内容をすべてログに残します。実行元ディスク、保存先、作業領域、TEMP まで、どの物理ディスクにあるかを番号付きで記録します。");
  }

  // ---- 5 物理保全 3 SMART・BitLocker・構成
  {
    const s = content("物理保全", "物理保全ログ（3）SMART・BitLocker・ディスク構成");
    tbl(s, ["欄", "記録する項目"], [
      ["[メモリ保全]", "「ディスクの取得の前にメモリも保全する」を選んだとき、メモリ保全ログと同じ項目（メモリ保全のページ）"],
      ["[SMART]", "対象ディスク・接続方式／判定／読み取り日時／取得方法／温度・使用時間・寿命などの項目／属性表（ID・現在値・最悪値・しきい値・生の値）／取得できなかった情報"],
      ["[BitLocker 回復キー]", "取得日時／取得方法と管理者権限の有無／回復キーを保存した別ファイルの名前と SHA-256／外部キー（BEK）のファイルと SHA-256／ボリュームごとの GUID・保護・ロック・暗号化の進み具合・暗号化方式・種類・PersistentVolumeID・プロテクター ID と種類・回復パスワードの取得有無／取得できなかった項目"],
      ["[BitLocker ボリュームの取り方]", "鍵を確かめられないときの設定／対象のボリューム（ディスク上の位置と大きさ）／ボリュームごとの取り方と理由／ディスクの残りの部分として取った範囲"],
      ["[ディスク構成]", "PhysicalDrive 番号・モデル・シリアル・容量／パーティション形式・ディスク ID・論理セクタ／パーティションごとの開始位置・長さ・種類"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.6, 9.53], name: "物理保全ログの表 3" });
    note(s, "回復キー（回復パスワード）そのものはログに書きません。別ファイルに保存し、ログにはそのファイル名と SHA-256 だけを書きます。", 6.35);
    s.addNotes("BitLocker の欄には、回復キーを保存した別ファイルの名前とハッシュ、ボリュームごとの保護の状態を書きます。回復キーそのものはログに書きません。");
  }

  // ---- 6 物理保全 4 イメージ・ハッシュ
  {
    const s = content("物理保全", "物理保全ログ（4）イメージ・ハッシュ・エラー");
    tbl(s, ["欄", "記録する項目"], [
      ["[イメージ]", "形式（E01・RAW・AFF4）／圧縮方式・レベル／チャンクサイズ／セクタサイズ／分割サイズ（分割なし）／ファイル数／セット ID（E01）・イメージ URN（AFF4）"],
      ["[イメージ] 出力", "保存先／出力ファイル（全部）／並列処理の設定／取得済み容量／取得時間／平均取得速度／保存容量と圧縮率／工程別の稼働時間／未取得範囲（あるとき）"],
      ["[ハッシュ]", "取得時のハッシュ（既定は MD5・SHA-1・SHA-256 の 3 つ）／検証時のハッシュ／検証結果（PASS・FAIL・INCOMPLETE・NOT_VERIFIED）／検証の開始・終了と所要時間／検証リーダー／出力ファイルごとの SHA-256 とサイズ／検証メッセージ"],
      ["[取得部分]", "BitLocker で複数に分けて取ったときの、部分ごとの結果・検証・出力ファイル／復号済みボリューム・ディスクの残りの部分ごとの容量・ハッシュ・検証・読み取りエラー数（残りの部分のエラーの位置は範囲の先頭から）"],
      ["[読み取りエラー]", "件数と、1 件ごとの時刻・デバイス・位置（offset）・セクタ数・エラーコード・再試行回数・結果"],
      ["[ライブラリ]", "Python・zlib・libewf・pyaff4 などの版／E01・AFF4 ライターの種類"],
      ["[メッセージ]", "取得中に出したメッセージ（時刻付き。トリムの予約を止めた・元に戻したことも）"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.4, 9.73], name: "物理保全ログの表 4" });
    s.addNotes("イメージの形式と設定、取得と検証のハッシュ、読み取りエラーを 1 件ずつ書きます。検証に使ったリーダーと、使ったライブラリの版も残します。");
  }

  // ---- 7 物理保全 5 取得した PC
  {
    const s = content("物理保全", "物理保全ログ（5）最後に、取得した PC の情報");
    tbl(s, ["まとまり", "記録する項目（Windows の管理情報 WMI を読み取り専用で。値は Windows が返したそのまま）"], [
      ["識別", "記録日時（PC の時計と UTC）／コンピューター名／OS と版／最後の起動日時／ドメイン"],
      ["本体", "メーカー・機種／SKU／本体・BIOS・マザーボード・筐体のシリアル番号／UUID／BIOS の版と日付／資産タグ／CPU／物理メモリ"],
      ["サインイン", "サインイン中のセッション（ドメイン＼ユーザー・端末・状態）"],
      ["ネットワーク", "アダプターごとの MAC・物理か仮想か・接続状態・IP・DHCP・ゲートウェイ・DNS／接続中のネットワーク（Wi‑Fi は SSID）／ネットワークドライブ・共有への接続"],
      ["通信", "TCP の接続・待ち受け（相手先とプロセス）／ARP・近隣キャッシュ（同じネットワークの機器の MAC）／DNS キャッシュ"],
      ["ディスク", "接続中のディスク（USB の外付けを含む。番号・モデル・シリアル・容量・接続方式）"],
      ["プロセス", "PID・親 PID・名前・起動日時・コマンドライン"],
      ["取れなかった項目", "項目と、取れなかった理由"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.2, 9.93], name: "取得した PC の表" });
    note(s, "ディスクの保全が終わってから取ります。この PC の内蔵ディスクを取るときだけで、USB でつないだ媒体では取りません。", 6.35);
    s.addNotes("電源を切ると消えてしまう、その PC が動いている間にしか取れない情報を、ログの最後に残します。ディスクの保全が終わった後に取るので、保全の結果には影響しません。USB でつないだ媒体のときは、つないだ PC の情報になってしまうので取りません。メモリ保全でも、メモリの取得の後に同じ情報を取ります。");
  }

  // ---- 7 レスキュー
  pres.addSection({ title: "レスキュー・論理・メモリ" });
  {
    const s = content("レスキュー・論理・メモリ", "レスキュー保全ログ：物理保全の項目に加えて");
    tbl(s, ["欄", "記録する項目"], [
      ["[取得元]", "物理保全と同じ項目（USB の項目を含む）＋媒体の識別情報"],
      ["[レスキュー設定]", "各段の設定／再開元のマップ／再開時の確認（ジャーナル再生・照合したチャンク数・やり直しに戻した数・拒否理由）／切断時の自動再開の設定"],
      ["[切断と自動再開]", "回数と、1 回ごとの切断日時・段・位置・長さ・エラー・同じ位置の回数・直前の回収量・後回し・待ち時間・結果・再開時のデバイス"],
      ["[実行環境・安全確認]", "物理保全と同じ項目（トリムの予約の注意を含む）＋Windows のディスクの待ち時間"],
      ["[パス]", "Copy・Trim・Scrape・Retry の各段の開始・終了・回収量・読み取りエラー回数／全体の読み取り回数・所要時間"],
      ["[マップ要約]", "状態ごとの量（取得済み・不良など）／取得済み割合・不良割合・範囲数"],
      ["[読み取れなかった範囲]", "1 件ごとの位置・長さ・セクタ・セクタ数・エラー・再試行・段・時刻・状態（0 で埋めたことを明記）"],
      ["[読めていない範囲に当たるファイル]", "パーティション・パス・影響を受けたバイト数・ファイルサイズ・最初の位置・状態（全件は CSV）"],
      ["[出力]", "形式／保存先／出力ファイル／イメージの設定／ハッシュと検証結果／変換ジョブの結果"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [3.3, 8.83], name: "レスキュー保全ログの表" });
    s.addNotes("レスキュー保全は、物理保全の項目に加えて、読み取りの各段の結果、切断と再開の記録、読めなかった範囲とそこに当たるファイルを残します。");
  }

  // ---- 8 論理保全
  {
    const s = content("レスキュー・論理・メモリ", "論理保全ログ：ファイル単位の取得");
    tbl(s, ["欄", "記録する項目"], [
      ["見出し", "結果／検証（読み直したリーダーごとの結果・件数・所要時間・問題）／開始・終了"],
      ["[ケース情報]・[時刻の照合]", "入力したケース情報／基準の時計と見比べたずれ（取得元がすべてこの PC の内蔵ディスク上にあるとき）"],
      ["[取得元]・[保存先]", "パスごとの種別（HDD・SSD・NVMe・USB・NAS）と、PhysicalDrive 番号・製品名・バス・シーク遅延／取得元が USB なら、物理保全と同じ USB の項目（インスタンス ID・VID・PID・シリアル・名前・接続位置・ドライバ）"],
      ["BitLocker", "物理保全と同じ BitLocker の欄（回復キーを取ったとき）"],
      ["[出力]・[コンテナのハッシュ]", "AFF4-L ファイル／コンテナ全体のサイズとハッシュ"],
      ["[件数]", "ファイル・ADS・フォルダ・取得済み・取得中に変更あり・内容を取得しなかった・失敗・合計バイト／ファイルサイズの構成"],
      ["[自動最適化]", "並列数とメモリ上限の変化（時刻・前後の値・理由）"],
      ["[セクタ直接読み]", "ボリュームごとの $MFT 保存（取得開始時刻・サイズ）・$LogFile・$UsnJrnl:$J／読み取り経路ごとの件数と、Windows 経由にした理由"],
      ["[書込み防止の保証範囲]", "読み取り専用で開いたこと・アクセス日時が変わりうる範囲の説明"],
      ["[取得できなかった項目]", "先頭 200 件（全件は manifest）"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [3.0, 9.13], name: "論理保全ログの表" });
    note(s, "ファイルごとの記録は、次のページの manifest に入ります。", 6.4);
    s.addNotes("論理保全のログは、取得元と保存先の媒体、件数、セクタ直接読みの記録が中心です。USB メモリから取ったときは、物理保全と同じく USB 機器のインスタンス ID なども記録します。");
  }

  // ---- 9 manifest
  {
    const s = content("レスキュー・論理・メモリ", "論理保全 manifest：ファイルごとに残す列");
    const cols = [
      ["パス", "元の絶対パス／格納名（AFF4 メンバー）／種別／サイズ"],
      ["ハッシュ", "SHA-256／MD5／SHA-1"],
      ["日時（UTC）", "作成／更新／アクセス／変更（ChangeTime）"],
      ["取得開始時のディスク上の日時", "作成／更新／アクセス／変更（$STANDARD_INFORMATION）／注記"],
      ["$FILE_NAME の日時", "作成／更新／アクセス／変更"],
      ["読み取り", "読み取り経路（セクタ直接読み・Windows 経由）と理由／MFT レコード番号"],
      ["所有者・権限", "所有者／所有者 SID／ACL（SDDL）"],
      ["属性", "ADS／属性／リパースポイント／ファイル ID／リンク数"],
      ["結果", "状態／エラー／取得できなかった情報／取得方法／取得日時／取得元番号"],
    ];
    tbl(s, ["まとまり", "列"], cols, { x: 0.6, y: 1.45, w: 12.13, colW: [3.4, 8.73], name: "manifest の列の表" });
    note(s, "manifest.json と manifest.csv は同じ列です。CSV は Excel で開けます（数式に見える値は無害化して書きます）。", 6.35);
    s.addNotes("論理保全では、ファイルごとにハッシュと 3 種類の日時を残します。取得開始時にディスク上にあった日時を先に記録するので、取得で日時が変わっても元の値が分かります。");
  }

  // ---- 10 メモリ
  {
    const s = content("レスキュー・論理・メモリ", "メモリ保全ログ：何をしたかを時刻付きで");
    tbl(s, ["欄", "記録する項目"], [
      ["見出し", "結果／開始・終了／ケース情報／[時刻の照合]（時刻サーバー・基準の時計とのずれ）"],
      ["[取得元]", "コンピューター名／OS／搭載メモリ／起動時刻（概算）／カーネル（NtBuildNumber・KernBase・CR3）"],
      ["[出力]", "出力ファイル／サイズ／取得開始・終了／読み取り所要時間／読み取り方式と注意／読めなかった量（0 で埋めた範囲の数）"],
      ["[ハッシュ]", "取得時・検証時のハッシュ／検証結果・検証メッセージ"],
      ["[メモリ範囲]", "範囲の数と取得元（ドライバ・レジストリ、両者の一致）／範囲ごとの開始・長さ"],
      ["[読み取れなかった範囲]", "時刻・位置・長さ・エラー（先頭 200 件）"],
      ["[メモリ保全に伴う処理]", "使用ドライバ名・リリース・版／方法／取り出し元とその SHA-256／サービス名・デバイス／ドライバファイルとその SHA-256／ドライバの置き場所（作業フォルダが NAS のときはこの PC の一時フォルダ）／サービス登録の実行前後／Windows の pmem サービスの実行前後／行った操作（時刻付き）"],
      ["[安全確認]・BitLocker", "安全確認の全項目／BitLocker の欄（回復キーを取ったとき）"],
      ["[取得した PC]", "物理保全と同じ PC の情報（メモリの取得の後に取る）"],
    ], { x: 0.6, y: 1.45, w: 12.13, colW: [2.8, 9.33], name: "メモリ保全ログの表" });
    note(s, "ドライバの読み込みとサービス登録で、対象 PC のメモリ・レジストリ・イベントログは変わります。その操作を時刻付きで残します。", 6.35);
    s.addNotes("メモリ保全は対象 PC にドライバを読み込むので、何をいつ行ったかを時刻付きで記録します。ドライバとその取り出し元のハッシュも残します。作業フォルダが NAS のときは、Windows がネットワーク上からドライバを読み込めないため、この PC の一時フォルダに置いて読み込み、すぐ削除します。その置き場所もログに書きます。");
  }

  // ---- 11 書かないもの
  pres.addSection({ title: "まとめ" });
  {
    const s = content("まとめ", "ログに書かないもの");
    const items = [
      ["FaKey", AMBER, "回復キー・パスワード", "回復パスワードと外部キー（BEK）は別ファイルに保存し、ログにはファイル名と SHA-256 だけを書きます。JSON にも、鍵やパスワードを思わせる名前の項目は書きません。"],
      ["FaBan", RED, "取得元のディスクへのログ", "ログ保存先が取得元と同じ物理ディスクのときは、ログを書きません（画面にその旨を出します）。"],
    ];
    items.forEach(([ic, col, t, body], i) => {
      const y = 1.6 + i * 1.75;
      card(s, 0.6, y, 12.13, 1.45, TINT, t + " のカード");
      iconCircle(s, ic, 0.85, y + 0.35, 0.75, col, t);
      text(s, t, { x: 1.85, y: y + 0.2, w: 10.6, h: 0.45, fontSize: 19, bold: true, color: NAVY });
      text(s, body, { x: 1.85, y: y + 0.68, w: 10.6, h: 0.7, fontSize: 14 });
    });
    s.addNotes("鍵そのものはログに書かず、別ファイルに分けます。ログを取得元のディスクに書いてしまうこともありません。");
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
