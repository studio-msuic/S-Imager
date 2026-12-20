// S-Imager 漫画 全話 カラー プレゼン用（v3：第2話の USB の絵、第3話を夜8時・6台目・書類作成に、分割サイズの初期値を追加）
// 実行: NODE_PATH=<npm root -g> node tools/make_manga_present_v3.js [出力.pptx]
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.resolve(
  process.argv[2] || path.join(ROOT, "docs", "S-Imager_漫画_全話_カラー_プレゼン用_v3.pptx")
);
const MANGA_DIR = path.join(ROOT, "work", "manga_full");
const FIX_DIR = path.join(ROOT, "work", "manga_usbfix", "final");
const SHOT_DIR = path.join(ROOT, "docs", "screenshots");
const APP_ICON = path.join(ROOT, "assets", "s_imager.png");

const FONT = "BIZ UDPゴシック";
const MONO = "Consolas";

const C = {
  NAVY: "0F1E3D",
  NAVY_SUB: "1B315E",
  INK: "1A2233",
  MUTED: "5A667A",
  LIGHT: "F4F6FA",
  CARD: "F8FAFC",
  BORDER: "CBD5E1",
  WHITE: "FFFFFF",
  BLUE: "1E5BD8",
  BLUE_BG: "EBF2FF",
  BLUE_LINE: "93B4F8",
  AMBER: "B86B00",
  AMBER_BRIGHT: "E8A317",
  AMBER_BG: "FFF6E0",
  AMBER_LINE: "E6B44C",
  RED: "C62828",
  RED_DARK: "8E1818",
  RED_BG: "FDECEC",
  RED_CARD: "FFF7F7",
  RED_LINE: "F1AEB5",
  GREEN: "15803D",
  GREEN_BRIGHT: "1F9D55",
  GREEN_BG: "EAF7F0",
  GREEN_CANVAS: "F5FBF7",
  GREEN_LINE: "A7DFC0",
  PURPLE: "6B4FD8",
  PURPLE_BG: "F2EEFF",
  TERM_BG: "141A24",
  TERM_TEXT: "E2E8F0",
};

// ---------- アイコン生成 ----------
const icons = {};
async function loadIcons(list) {
  for (const [key, iconName, hex] of list) {
    const Comp = fa[iconName];
    if (!Comp) throw new Error("Missing react-icon: " + iconName);
    const svg = RDS.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: 256 }));
    const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
    icons[key] = "image/png;base64," + buf.toString("base64");
  }
}

// ---------- 画像加工・漫画コマ合成 ----------
const imgCache = {};

// 漫画パネル画像に枠線と吹き出し（SVG）を焼き込み、高解像度JPEGのbase64を返す
// bub: { cx, cy, rx, ry, tx, ty, shape?: 'ellipse'|'round' } （0..1 の正規化座標）
async function renderMangaPanel(fileKey, wIn, hIn, opts = {}) {
  const pxW = Math.round(wIn * 180);
  const pxH = Math.round(hIn * 180);
  const cacheKey = JSON.stringify({ fileKey, pxW, pxH, opts });
  if (imgCache[cacheKey]) return imgCache[cacheKey];

  const fixPath = path.join(FIX_DIR, fileKey + ".png");
  const srcPath = fs.existsSync(fixPath) ? fixPath : path.join(MANGA_DIR, fileKey + ".png");
  let pipeline = sharp(srcPath);
  if (opts.crop) {
    pipeline = pipeline.extract(opts.crop);
  }
  if (opts.flip) {
    pipeline = pipeline.flop();
  }
  const baseBuf = await pipeline
    .resize(pxW, pxH, { fit: "cover", position: opts.position || "centre" })
    .png()
    .toBuffer();
  const baseB64 = baseBuf.toString("base64");

  let overlaySvg = "";
  if (opts.dim) {
    overlaySvg += `<rect x="0" y="0" width="${pxW}" height="${pxH}" fill="#081020" opacity="${opts.dim}"/>`;
  }
  if (opts.bub) {
    const b = opts.bub;
    const cx = b.cx * pxW;
    const cy = b.cy * pxH;
    const rx = b.rx * pxW;
    const ry = b.ry * pxH;
    const tx = b.tx * pxW;
    const ty = b.ty * pxH;
    const ang = Math.atan2((ty - cy) / ry, (tx - cx) / rx);
    const spread = b.spread || 0.24;
    const pt = (t, f) => [cx + Math.cos(t) * rx * f, cy + Math.sin(t) * ry * f];
    const [b1x, b1y] = pt(ang - spread, 1.0);
    const [b2x, b2y] = pt(ang + spread, 1.0);
    const [i1x, i1y] = pt(ang - spread, 0.82);
    const [i2x, i2y] = pt(ang + spread, 0.82);

    overlaySvg +=
      `<ellipse cx="${cx + 3}" cy="${cy + 4}" rx="${rx}" ry="${ry}" fill="#000000" opacity="0.16"/>` +
      `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="#FFFFFF" stroke="#111827" stroke-width="4.5"/>` +
      `<polygon points="${i1x},${i1y} ${b1x},${b1y} ${tx},${ty} ${b2x},${b2y} ${i2x},${i2y}" fill="#FFFFFF"/>` +
      `<path d="M${b1x},${b1y} L${tx},${ty} L${b2x},${b2y}" fill="none" stroke="#111827" stroke-width="4.5" stroke-linejoin="round"/>`;
  }

  const borderCol = opts.borderColor || "#111827";
  const borderW = opts.borderWidth || 7;
  const fullSvg =
    `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${pxW}" height="${pxH}" viewBox="0 0 ${pxW} ${pxH}">` +
    `<image xlink:href="data:image/png;base64,${baseB64}" x="0" y="0" width="${pxW}" height="${pxH}"/>` +
    overlaySvg +
    `<rect x="${borderW / 2}" y="${borderW / 2}" width="${pxW - borderW}" height="${pxH - borderW}" fill="none" stroke="${borderCol}" stroke-width="${borderW}"/>` +
    `</svg>`;

  const outBuf = await sharp(Buffer.from(fullSvg)).jpeg({ quality: 90 }).toBuffer();
  const dataUrl = "image/jpeg;base64," + outBuf.toString("base64");
  imgCache[cacheKey] = dataUrl;
  return dataUrl;
}

// スクリーンショットを指定範囲で切り抜いてbase64を返す
async function renderScreenshot(fileName, wIn, hIn, extractBox = null) {
  const pxW = Math.round(wIn * 180);
  const pxH = Math.round(hIn * 180);
  const key = JSON.stringify({ fileName, pxW, pxH, extractBox });
  if (imgCache[key]) return imgCache[key];

  const src = path.isAbsolute(fileName) ? fileName : path.join(SHOT_DIR, fileName);
  let p = sharp(src);
  if (extractBox) p = p.extract(extractBox);
  const buf = await p.resize(pxW, pxH, { fit: "contain", background: "#FFFFFF" }).png().toBuffer();
  const data = "image/png;base64," + buf.toString("base64");
  imgCache[key] = data;
  return data;
}

// BIZ UDPゴシックで「_」や「\」が消えたり化けたりするのを防ぐため、該当トークンを Consolas に切り替える
function runs(str, baseOpt = {}) {
  if (Array.isArray(str)) return str;
  const re = /~\$|[A-Za-z0-9_\\/:.&-]+_[A-Za-z0-9_\\/:.&-]*|[A-Za-z]:\\[A-Za-z0-9_\\.:-]+|USB\\[A-Za-z0-9_&\\.-]+|\.[A-Za-z0-9.]+|\bddrescue\b/g;
  const out = [];
  let last = 0;
  for (const m of str.matchAll(re)) {
    if (m.index > last) {
      out.push({ text: str.slice(last, m.index), options: Object.assign({ fontFace: FONT, lang: "ja-JP" }, baseOpt) });
    }
    out.push({ text: m[0], options: Object.assign({ fontFace: MONO, lang: "en-US" }, baseOpt) });
    last = m.index + m[0].length;
  }
  if (last < str.length) {
    out.push({ text: str.slice(last), options: Object.assign({ fontFace: FONT, lang: "ja-JP" }, baseOpt) });
  }
  return out.length ? out : [{ text: str, options: Object.assign({ fontFace: FONT, lang: "ja-JP" }, baseOpt) }];
}

// ---------- 図形ヘルパー ----------
function addText(s, t, opt) {
  const body = typeof t === "string" ? runs(t, { bold: opt.bold, color: opt.color, fontSize: opt.fontSize }) : t;
  s.addText(
    body,
    Object.assign(
      {
        fontFace: FONT,
        fontSize: 14,
        color: C.INK,
        margin: 0,
        valign: "top",
        align: "left",
        isTextBox: true,
        lang: "ja-JP",
      },
      opt
    )
  );
}

function addBox(pres, s, x, y, w, h, opt = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x,
    y,
    w,
    h,
    rectRadius: opt.radius != null ? opt.radius : 0.12,
    fill: { color: opt.fill || C.WHITE },
    line: { color: opt.line || opt.fill || C.BORDER, width: opt.lineWidth != null ? opt.lineWidth : 1.25 },
    objectName: opt.name || "カード",
  });
}

function addPill(pres, s, x, y, w, h, label, fill, textColor = C.WHITE, fontSize = 13, lineCol = null) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x,
    y,
    w,
    h,
    rectRadius: h / 2,
    fill: { color: fill },
    line: { color: lineCol || fill, width: lineCol ? 1.5 : 0 },
    objectName: "ピル " + label,
  });
  addText(s, label, {
    x,
    y,
    w,
    h,
    fontSize,
    bold: true,
    color: textColor,
    align: "center",
    valign: "middle",
  });
}

function addIconBadge(pres, s, iconKey, x, y, d, fill) {
  s.addShape(pres.shapes.OVAL, {
    x,
    y,
    w: d,
    h: d,
    fill: { color: fill },
    line: { color: fill, width: 0 },
  });
  const k = d * 0.54;
  s.addImage({
    data: icons[iconKey],
    x: x + (d - k) / 2,
    y: y + (d - k) / 2,
    w: k,
    h: k,
  });
}

// 漫画の角型ト書き（左上などの状況ラベル）
function addMangaCaption(pres, s, x, y, w, h, label, opt = {}) {
  s.addShape(pres.shapes.RECTANGLE, {
    x,
    y,
    w,
    h,
    fill: { color: opt.fill || C.WHITE },
    line: { color: opt.line || "111827", width: 1.75 },
  });
  addText(s, label, {
    x: x + 0.08,
    y,
    w: w - 0.16,
    h,
    fontSize: opt.fontSize || 14,
    bold: true,
    color: opt.color || C.INK,
    align: opt.align || "center",
    valign: "middle",
  });
}

// 視認性の高い擬音バッジ（暗い背景の上でも必ず読める白フチ・斜め文字）
function addSfx(s, x, y, w, h, label, color = C.RED, size = 26, rot = -8) {
  s.addText(label, {
    x,
    y,
    w,
    h,
    fontFace: FONT,
    fontSize: size,
    bold: true,
    color,
    glow: { size: 5, opacity: 1, color: C.WHITE },
    rotate: rot,
    align: "center",
    valign: "middle",
    margin: 0,
    wrap: false,
    isTextBox: true,
    lang: "ja-JP",
  });
}

// 共通ヘッダー＋フッター（各エピソード用）
function setupEpisodeSlide(pres, slideNo, totalSlides, epNo, epTitle, mode, stepIdx, stepTotal, bgCol, badge) {
  const s = pres.addSlide();
  s.background = { color: bgCol || (mode === "success" ? C.GREEN_CANVAS : C.WHITE) };

  const isSuccess = mode === "success";
  const isClimax = mode === "climax";

  // 上部アクセントライン
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0,
    y: 0,
    w: 13.333,
    h: 0.08,
    fill: { color: isSuccess ? C.GREEN_BRIGHT : isClimax ? C.RED : C.NAVY },
    line: { color: isSuccess ? C.GREEN_BRIGHT : isClimax ? C.RED : C.NAVY, width: 0 },
  });

  // 話数ピル
  addPill(
    pres,
    s,
    0.45,
    0.22,
    1.18,
    0.44,
    `第 ${epNo} 話`,
    isSuccess ? C.GREEN_BRIGHT : C.NAVY,
    C.WHITE,
    14
  );

  // エピソード題名
  addText(s, epTitle, {
    x: 1.76,
    y: 0.20,
    w: 7.55,
    h: 0.48,
    fontSize: 21,
    bold: true,
    color: C.NAVY,
    valign: "middle",
  });

  // 右上の状態ピル＋ステップドット
  if (isSuccess) {
    addPill(pres, s, 9.48, 0.20, 3.40, 0.48, "S-Imager なら ── これだけ！", C.GREEN_BRIGHT, C.WHITE, 14.5);
  } else {
    const badgeLabel = badge || (isClimax
      ? `落とし穴  ${stepIdx} / ${stepTotal} 【発覚！】`
      : `落とし穴の過程  ${stepIdx} / ${stepTotal}`);
    addPill(
      pres,
      s,
      9.58,
      0.18,
      3.30,
      0.40,
      badgeLabel,
      isClimax ? C.RED : "334155",
      C.WHITE,
      13
    );
    // ステップ進行インジケーターバー
    const barW = 3.30;
    const gap = 0.08;
    const segW = (barW - gap * (stepTotal - 1)) / stepTotal;
    for (let i = 0; i < stepTotal; i++) {
      const active = i < stepIdx;
      const col = !active ? "E2E8F0" : i === stepTotal - 1 && isClimax ? C.RED : i === stepIdx - 1 ? C.AMBER_BRIGHT : "64748B";
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
        x: 9.58 + i * (segW + gap),
        y: 0.64,
        w: segW,
        h: 0.09,
        rectRadius: 0.04,
        fill: { color: col },
        line: { color: col, width: 0 },
      });
    }
  }

  // フッター
  addText(s, "保全、任せてください（S-Imager プレゼン用）　この物語はフィクションのようで実際に起こった悲劇です", {
    x: 0.45,
    y: 7.16,
    w: 8.5,
    h: 0.24,
    fontSize: 9.5,
    color: C.MUTED,
    valign: "middle",
  });
  addText(s, `${slideNo} / ${totalSlides}`, {
    x: 11.8,
    y: 7.16,
    w: 1.08,
    h: 0.24,
    fontSize: 10,
    bold: true,
    color: C.MUTED,
    align: "right",
    valign: "middle",
  });

  return s;
}

// 失敗ステップの標準レイアウト（左：大判漫画パネル、右：その時の画面・内部状態カード）
async function buildFailureStepSlide(pres, cfg) {
  const s = setupEpisodeSlide(
    pres,
    cfg.slideNo,
    cfg.totalSlides,
    cfg.epNo,
    cfg.epTitle,
    cfg.isLastStep ? "climax" : "step",
    cfg.stepIdx,
    cfg.stepTotal,
    undefined,
    cfg.badge
  );

  const mx = 0.45,
    my = 0.88,
    mw = 7.48,
    mh = 6.12;
  const imgData = await renderMangaPanel(cfg.img, mw, mh, {
    flip: cfg.flip,
    bub: cfg.bub,
    position: cfg.position,
    crop: cfg.crop,
  });
  s.addImage({ data: imgData, x: mx, y: my, w: mw, h: mh });
  if (cfg.overlay) await cfg.overlay(pres, s, mx, my, mw, mh);

  if (cfg.tag) {
    addMangaCaption(pres, s, mx + 0.16, my + 0.16, cfg.tagW || 2.8, 0.44, cfg.tag);
  }
  if (cfg.bub && cfg.say) {
    const bx = mx + (cfg.bub.cx - cfg.bub.rx * 0.76) * mw;
    const by = my + (cfg.bub.cy - cfg.bub.ry * 0.74) * mh;
    const bw = cfg.bub.rx * 1.52 * mw;
    const bh = cfg.bub.ry * 1.48 * mh;
    addText(s, cfg.say, {
      x: bx,
      y: by,
      w: bw,
      h: bh,
      fontSize: cfg.saySize || 19,
      bold: true,
      color: "111827",
      align: "center",
      valign: "middle",
    });
  }
  if (cfg.sfx) {
    addSfx(
      s,
      mx + cfg.sfx.x * mw,
      my + cfg.sfx.y * mh,
      cfg.sfx.w || 2.0,
      cfg.sfx.h || 0.7,
      cfg.sfx.text,
      cfg.sfx.color || C.RED,
      cfg.sfx.size || 28,
      cfg.sfx.rot != null ? cfg.sfx.rot : -8
    );
  }

  // 右カード
  const rx = 8.12,
    ry = 0.88,
    rw = 4.76,
    rh = 6.12;
  const danger = cfg.dangerLevel || 0; // 0: normal, 1: warn, 2: critical
  const cardFill = danger === 2 ? C.RED_CARD : danger === 1 ? "FFFDF7" : C.CARD;
  const cardLine = danger === 2 ? C.RED_LINE : danger === 1 ? C.AMBER_LINE : C.BORDER;
  addBox(pres, s, rx, ry, rw, rh, { fill: cardFill, line: cardLine, lineWidth: 1.5, name: "状況カード" });

  const pillCol = danger === 2 ? C.RED : danger === 1 ? C.AMBER : C.BLUE;
  addPill(pres, s, rx + 0.22, ry + 0.20, cfg.sideTagW || 2.05, 0.36, cfg.sideTag || "現場の状況", pillCol, C.WHITE, 12);

  addText(s, cfg.sideTitle, {
    x: rx + 0.22,
    y: ry + 0.66,
    w: rw - 0.44,
    h: 0.78,
    fontSize: 18,
    bold: true,
    color: danger === 2 ? C.RED_DARK : C.NAVY,
    valign: "middle",
  });

  // 図解ゾーン (y: ry + 1.50 .. ry + 4.48, h: 2.98)
  if (cfg.drawDiagram) {
    await cfg.drawDiagram(pres, s, rx + 0.22, ry + 1.50, rw - 0.44, 2.98);
  }

  // 下部解説ボックス
  const by2 = ry + 4.62;
  const bh2 = 1.28;
  addBox(pres, s, rx + 0.22, by2, rw - 0.44, bh2, {
    fill: C.WHITE,
    line: danger === 2 ? C.RED_LINE : C.BORDER,
    lineWidth: 1,
    radius: 0.08,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: rx + 0.22,
    y: by2,
    w: 0.09,
    h: bh2,
    fill: { color: pillCol },
    line: { color: pillCol, width: 0 },
  });
  addText(s, cfg.sideBody, {
    x: rx + 0.42,
    y: by2 + 0.10,
    w: rw - 0.74,
    h: bh2 - 0.20,
    fontSize: 13.5,
    color: C.INK,
    valign: "middle",
  });

  if (cfg.notes) s.addNotes(cfg.notes);
  return s;
}

// 失敗クライマックス（ワイド驚き顔＋発覚スペック＋「ここが落とし穴」赤帯）
async function buildShockClimaxSlide(pres, cfg) {
  const s = setupEpisodeSlide(
    pres,
    cfg.slideNo,
    cfg.totalSlides,
    cfg.epNo,
    cfg.epTitle,
    "climax",
    cfg.stepIdx,
    cfg.stepTotal
  );

  // 上段左：ワイド驚き顔（2.4:1 ネイティブ比率で顔・髪が一切切れない 9.60 x 4.00）
  const mx = 0.45,
    my = 0.88,
    mw = 9.60,
    mh = 4.05;
  const bub = cfg.flip
    ? { cx: 0.21, cy: 0.52, rx: 0.145, ry: 0.37, tx: 0.38, ty: 0.49 }
    : { cx: 0.21, cy: 0.52, rx: 0.145, ry: 0.37, tx: 0.39, ty: 0.49 };
  const imgData = await renderMangaPanel("ep1a_4", mw, mh, {
    flip: !!cfg.flip,
    bub,
    borderColor: "#991B1B",
    borderWidth: 8,
  });
  s.addImage({ data: imgData, x: mx, y: my, w: mw, h: mh });
  if (cfg.overlay) await cfg.overlay(pres, s, mx, my, mw, mh);

  if (cfg.tag) {
    addMangaCaption(pres, s, mx + 0.16, my + 0.15, cfg.tagW || 2.6, 0.42, cfg.tag);
  }
  // ワイド驚きコマの吹き出し（横書き太字で一目で読める！）
  addText(s, cfg.say, {
    x: mx + (bub.cx - bub.rx * 0.78) * mw,
    y: my + (bub.cy - bub.ry * 0.72) * mh,
    w: bub.rx * 1.56 * mw,
    h: bub.ry * 1.44 * mh,
    fontSize: 19,
    bold: true,
    color: C.RED_DARK,
    align: "center",
    valign: "middle",
  });

  addSfx(s, mx + 7.15, my + 0.22, 2.25, 0.75, cfg.sfxText || "ガーン！！", C.RED, 30, 7);

  // 上段右：発覚・影響サマリーカード
  const rx = 10.22,
    ry = 0.88,
    rw = 2.66,
    rh = 4.05;
  addBox(pres, s, rx, ry, rw, rh, { fill: C.RED_BG, line: C.RED, lineWidth: 2, radius: 0.12 });
  addPill(pres, s, rx + 0.20, ry + 0.18, rw - 0.40, 0.38, "被害の現実", C.RED, C.WHITE, 13);

  cfg.impacts.forEach(([k, v], idx) => {
    const iy = ry + 0.74 + idx * 1.06;
    addBox(pres, s, rx + 0.16, iy, rw - 0.32, 0.92, { fill: C.WHITE, line: C.RED_LINE, radius: 0.08 });
    addText(s, k, {
      x: rx + 0.26,
      y: iy + 0.08,
      w: rw - 0.52,
      h: 0.26,
      fontSize: 11,
      bold: true,
      color: C.MUTED,
    });
    addText(s, v, {
      x: rx + 0.26,
      y: iy + 0.34,
      w: rw - 0.52,
      h: 0.52,
      fontSize: 14,
      bold: true,
      color: idx === 2 ? C.RED : C.NAVY,
      valign: "middle",
    });
  });

  // 下段全幅：「ここが落とし穴」インパクトバナー
  const by = 5.10,
    bh = 1.88;
  addBox(pres, s, 0.45, by, 12.43, bh, { fill: C.NAVY, line: C.NAVY, lineWidth: 0, radius: 0.14 });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.45,
    y: by,
    w: 0.16,
    h: bh,
    fill: { color: C.RED },
    line: { color: C.RED, width: 0 },
  });
  addPill(pres, s, 0.82, by + 0.22, 1.95, 0.42, "ここが落とし穴", C.RED, C.WHITE, 14);
  addText(s, cfg.trapHeadline, {
    x: 2.95,
    y: by + 0.18,
    w: 9.70,
    h: 0.50,
    fontSize: 20,
    bold: true,
    color: "FFD166",
    valign: "middle",
  });
  addText(s, cfg.trapDetail, {
    x: 0.82,
    y: by + 0.80,
    w: 11.82,
    h: 0.92,
    fontSize: 15.5,
    bold: true,
    color: C.WHITE,
    valign: "middle",
  });

  if (cfg.notes) s.addNotes(cfg.notes);
  return s;
}

// 成功スライド（「成功は簡単に」：各話たった1枚、明るく一目で分かる解決レイアウト）
async function buildSimpleSuccessSlide(pres, cfg) {
  const s = setupEpisodeSlide(
    pres,
    cfg.slideNo,
    cfg.totalSlides,
    cfg.epNo,
    cfg.epTitle,
    "success",
    1,
    1
  );

  // 上段全幅：「やることは 1 つ」ヒーローバー
  addBox(pres, s, 0.45, 0.86, 12.43, 0.88, {
    fill: C.GREEN_BG,
    line: C.GREEN_BRIGHT,
    lineWidth: 2,
    radius: 0.14,
  });
  addPill(pres, s, 0.68, 1.06, 2.05, 0.48, "やることはシンプル", C.GREEN_BRIGHT, C.WHITE, 13.5);
  addText(s, cfg.oneAction, {
    x: 2.88,
    y: 0.88,
    w: 9.84,
    h: 0.84,
    fontSize: 18.8,
    bold: true,
    color: C.NAVY,
    valign: "middle",
  });

  // 左カラム：笑顔のデキ太 1 コマ＋セリフカード（顔に一切文字をかぶせない！）
  const lx = 0.45,
    ly = 1.92,
    lw = 4.35,
    lh = 3.40;
  const imgData = await renderMangaPanel(cfg.img, lw, lh, {
    flip: !!cfg.flip,
    borderColor: "#15803D",
    borderWidth: 7,
    position: cfg.position || "top",
  });
  s.addImage({ data: imgData, x: lx, y: ly, w: lw, h: lh });

  if (cfg.imgOverlayBadge) {
    addPill(pres, s, lx + 0.16, ly + lh - 0.54, cfg.imgOverlayBadgeW || 2.55, 0.40, cfg.imgOverlayBadge, C.GREEN_BRIGHT, C.WHITE, 12.5);
  }

  // デキ太のひとこと吹き出しカード（漫画パネルの下に配置）
  s.addText(runs(cfg.dekitaSay, { bold: true, color: C.NAVY, fontSize: 16 }), {
    shape: pres.shapes.ROUNDED_RECTANGLE,
    rectRadius: 0.12,
    x: lx,
    y: 5.48,
    w: lw,
    h: 1.50,
    fill: { color: C.WHITE },
    line: { color: C.GREEN_BRIGHT, width: 2 },
    align: "center",
    valign: "middle",
    margin: 0.14,
    lang: "ja-JP",
  });
  // 上向き三角しっぽ
  s.addShape("triangle", {
    x: lx + lw / 2 - 0.16,
    y: 5.30,
    w: 0.32,
    h: 0.22,
    fill: { color: C.GREEN_BRIGHT },
    line: { color: C.GREEN_BRIGHT, width: 0 },
  });

  // 右カラム：3秒で分かるしくみカード
  const rx = 5.02,
    ry = 1.92,
    rw = 7.86,
    rh = 5.06;
  addBox(pres, s, rx, ry, rw, rh, { fill: C.WHITE, line: C.GREEN_LINE, lineWidth: 1.75, radius: 0.14 });

  addPill(pres, s, rx + 0.26, ry + 0.20, 2.55, 0.38, "S-Imager が自動でやること", C.NAVY, C.WHITE, 12.5);
  if (cfg.caveatPill) {
    addPill(
      pres,
      s,
      rx + rw - (cfg.caveatW || 2.85) - 0.26,
      ry + 0.20,
      cfg.caveatW || 2.85,
      0.38,
      cfg.caveatPill,
      C.AMBER_BG,
      C.AMBER,
      12,
      C.AMBER_LINE
    );
  }

  // 右上ビジュアル領域 (y: ry + 0.72 .. ry + 3.22, h: 2.50)
  if (cfg.drawVisual) {
    await cfg.drawVisual(pres, s, rx + 0.26, ry + 0.72, rw - 0.52, 2.52);
  }

  // 右下ポイント領域 (y: ry + 3.38 .. ry + 4.88)
  const many = cfg.points.length > 2;
  const ph = many ? 0.50 : 0.68;
  cfg.points.forEach(([iconKey, col, title, desc], i) => {
    const py = ry + 3.38 + i * (many ? 0.55 : 0.78);
    addBox(pres, s, rx + 0.26, py, rw - 0.52, ph, {
      fill: C.GREEN_CANVAS,
      line: C.GREEN_LINE,
      lineWidth: 1,
      radius: 0.08,
    });
    addIconBadge(pres, s, iconKey, rx + 0.40, py + (ph - (many ? 0.38 : 0.46)) / 2, many ? 0.38 : 0.46, col);
    addText(s, title, {
      x: rx + 0.98,
      y: py + 0.03,
      w: 2.45,
      h: ph - 0.06,
      fontSize: many ? 13.5 : 14.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });
    addText(s, desc, {
      x: rx + 3.48,
      y: py + 0.03,
      w: rw - 3.88,
      h: ph - 0.06,
      fontSize: many ? 12 : 13.5,
      color: C.INK,
      valign: "middle",
    });
  });

  if (cfg.notes) s.addNotes(cfg.notes);
  return s;
}

// 章扉スライド
function buildPartDividerSlide(pres, slideNo, totalSlides, partLabel, partTitle, partSub, episodes, accentCol) {
  const s = pres.addSlide();
  s.background = { color: C.NAVY };

  s.addShape(pres.shapes.RECTANGLE, {
    x: 0,
    y: 0,
    w: 0.22,
    h: 7.5,
    fill: { color: accentCol },
    line: { color: accentCol, width: 0 },
  });

  addPill(pres, s, 0.85, 0.85, 3.15, 0.48, partLabel, accentCol, C.WHITE, 15);
  addText(s, partTitle, {
    x: 0.85,
    y: 1.52,
    w: 11.6,
    h: 0.95,
    fontSize: 34,
    bold: true,
    color: C.WHITE,
    valign: "middle",
  });
  addText(s, partSub, {
    x: 0.85,
    y: 2.52,
    w: 11.6,
    h: 0.50,
    fontSize: 17,
    color: "CBD5E1",
    valign: "middle",
  });

  const n = episodes.length;
  if (n === 4) {
    const gapX = 0.35,
      gapY = 0.22;
    const cardW = (11.63 - gapX) / 2;
    const cardH = 1.66;
    episodes.forEach((ep, i) => {
      const colIdx = i % 2;
      const rowIdx = Math.floor(i / 2);
      const cx = 0.85 + colIdx * (cardW + gapX);
      const cy = 3.22 + rowIdx * (cardH + gapY);
      addBox(pres, s, cx, cy, cardW, cardH, {
        fill: C.NAVY_SUB,
        line: "334E85",
        lineWidth: 1.5,
        radius: 0.12,
      });
      addPill(pres, s, cx + 0.20, cy + 0.16, 1.08, 0.34, ep.no, accentCol, C.WHITE, 12);
      addIconBadge(pres, s, ep.icon, cx + cardW - 0.74, cy + 0.14, 0.54, ep.col);
      addText(s, ep.title.replace(/\n/g, " "), {
        x: cx + 1.38,
        y: cy + 0.14,
        w: cardW - 2.22,
        h: 0.40,
        fontSize: 15.5,
        bold: true,
        color: C.WHITE,
        valign: "middle",
      });
      addText(s, ep.desc, {
        x: cx + 0.20,
        y: cy + 0.66,
        w: cardW - 0.40,
        h: 0.88,
        fontSize: 12.5,
        color: "D8E2F3",
        valign: "middle",
      });
    });
  } else {
    const gap = n === 2 ? 0.42 : 0.28;
    const cardW = n === 2 ? (11.63 - gap) / 2 : 3.75;
    episodes.forEach((ep, i) => {
      const cx = 0.85 + i * (cardW + gap);
      const cy = 3.40;
      addBox(pres, s, cx, cy, cardW, 3.15, {
        fill: C.NAVY_SUB,
        line: "334E85",
        lineWidth: 1.5,
        radius: 0.14,
      });
      addPill(pres, s, cx + 0.24, cy + 0.24, 1.20, 0.38, ep.no, accentCol, C.WHITE, 13);
      addIconBadge(pres, s, ep.icon, cx + cardW - 0.88, cy + 0.20, 0.64, ep.col);
      addText(s, ep.title, {
        x: cx + 0.24,
        y: cy + 0.84,
        w: cardW - 0.48,
        h: 0.78,
        fontSize: n === 2 ? 20 : 18.5,
        bold: true,
        color: C.WHITE,
        valign: "middle",
      });
      addText(s, ep.desc, {
        x: cx + 0.24,
        y: cy + 1.72,
        w: cardW - 0.48,
        h: 1.18,
        fontSize: n === 2 ? 14.5 : 13.5,
        color: "D8E2F3",
        valign: "top",
      });
    });
  }

  addText(s, `${slideNo} / ${totalSlides}`, {
    x: 11.8,
    y: 7.12,
    w: 1.08,
    h: 0.24,
    fontSize: 10,
    color: "94A3B8",
    align: "right",
  });
  return s;
}

// ---------- メインビルド ----------
async function build() {
  await loadIcons([
    ["shield", "FaShieldAlt", "FFFFFF"],
    ["lock", "FaLock", "FFFFFF"],
    ["folderOpen", "FaFolderOpen", "FFFFFF"],
    ["key", "FaKey", "FFFFFF"],
    ["moon", "FaMoon", "FFFFFF"],
    ["vol", "FaVolumeUp", "FFFFFF"],
    ["desktop", "FaDesktop", "FFFFFF"],
    ["hdd", "FaHdd", "FFFFFF"],
    ["usb", "FaUsb", "FFFFFF"],
    ["chip", "FaMicrochip", "FFFFFF"],
    ["ring", "FaLifeRing", "FFFFFF"],
    ["ban", "FaBan", "FFFFFF"],
    ["check", "FaCheckCircle", "FFFFFF"],
    ["warn", "FaExclamationTriangle", "FFFFFF"],
    ["file", "FaFileAlt", "FFFFFF"],
    ["term", "FaTerminal", "FFFFFF"],
    ["mouse", "FaMousePointer", "FFFFFF"],
    ["bolt", "FaBolt", "FFFFFF"],
    ["list", "FaListUl", "FFFFFF"],
    ["tach", "FaTachometerAlt", "FFFFFF"],
    ["server", "FaServer", "FFFFFF"],
    ["sliders", "FaSlidersH", "FFFFFF"],
    ["eye", "FaEye", "FFFFFF"],
    ["pen", "FaPenFancy", "FFFFFF"],
    ["clock", "FaClock", "FFFFFF"],
    ["wifi", "FaWifi", "FFFFFF"],
    ["q_amber", "FaQuestionCircle", "E8A317"],
    ["arrow_r", "FaArrowRight", "1F9D55"],
    ["arrow_red", "FaArrowRight", "C62828"],
  ]);

  const pres = new PptxGenJS();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
  pres.title = "保全、任せてください — S-Imager 漫画プレゼン（全9話＋追加機能）";

  const TOTAL = 59;
  let no = 0;

  // =========================================================================
  // Slide 1: 表紙
  // =========================================================================
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.NAVY };

    // 左アクセントバー
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0,
      y: 0,
      w: 0.18,
      h: 7.5,
      fill: { color: C.GREEN_BRIGHT },
      line: { color: C.GREEN_BRIGHT, width: 0 },
    });

    // 右側ヒーロー漫画パネル（cover_0.png のデキ太を中心に額装、髪や顔に文字が一切かぶらない）
    const heroImg = await renderMangaPanel("cover_0", 5.55, 6.40, {
      crop: { left: 260, top: 0, width: 920, height: 832 },
      borderColor: "#FFFFFF",
      borderWidth: 8,
    });
    s.addImage({ data: heroImg, x: 7.35, y: 0.55, w: 5.55, h: 6.40 });

    // 表紙吹き出し（デキ太の左下スペース、顔にかからない）
    s.addText("現場の保全、\n任せてください！", {
      shape: pres.shapes.ROUNDED_RECTANGLE,
      rectRadius: 0.15,
      x: 6.75,
      y: 5.55,
      w: 2.95,
      h: 1.12,
      fill: { color: C.WHITE },
      line: { color: C.NAVY, width: 2.5 },
      fontFace: FONT,
      fontSize: 17,
      bold: true,
      color: C.NAVY,
      align: "center",
      valign: "middle",
      lang: "ja-JP",
    });

    // 左側タイトル群
    addPill(pres, s, 0.72, 0.82, 3.88, 0.46, "S-Imager 漫画プレゼン（全9話＋追加機能）", C.GREEN_BRIGHT, C.WHITE, 13.5);

    addText(s, "「保全、\n　任せてください」", {
      x: 0.55,
      y: 1.55,
      w: 6.60,
      h: 2.15,
      fontSize: 48,
      bold: true,
      color: C.WHITE,
      valign: "middle",
    });

    addText(s, "やる気のある人を、現場の落とし穴から守る話", {
      x: 0.72,
      y: 3.85,
      w: 6.30,
      h: 0.60,
      fontSize: 21,
      bold: true,
      color: "FFD166",
      valign: "middle",
    });

    // 構成コンセプトカード
    addBox(pres, s, 0.72, 4.72, 5.95, 1.45, {
      fill: C.NAVY_SUB,
      line: "35518A",
      lineWidth: 1.5,
      radius: 0.12,
    });
    if (fs.existsSync(APP_ICON)) {
      s.addImage({ path: APP_ICON, x: 0.94, y: 4.95, w: 0.98, h: 0.98, altText: "S-Imager のアイコン" });
    }
    addText(s, "現場では「細かい連鎖」で失敗や時間切れが発生。\nS-Imager なら「簡単な 1 操作」で安全・高速に防ぐ。", {
      x: 2.08,
      y: 4.86,
      w: 4.46,
      h: 1.16,
      fontSize: 13.6,
      bold: true,
      color: "E2E8F0",
      valign: "middle",
    });

    addText(s, "この物語はフィクションのようで実際に起こった悲劇です。", {
      x: 0.72,
      y: 6.65,
      w: 6.0,
      h: 0.35,
      fontSize: 11,
      color: "94A3B8",
      valign: "middle",
    });

    s.addNotes(
      "S-Imager の漫画プレゼンです。主人公のデキ太は、頼まれた仕事をきちんとこなしたい、やる気のある担当者です。現場でまじめな判断がどのように失敗へつながるのかを細かく追い、S-Imager ならどれほど簡単に防げるかを全9話と、高速化・分割サイズの初期値の追加機能で紹介します。"
    );
  }

  // =========================================================================
  // Slide 2: 登場人物と現場の現実
  // =========================================================================
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.LIGHT };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 13.333, h: 0.08, fill: { color: C.NAVY }, line: { color: C.NAVY, width: 0 } });

    addPill(pres, s, 0.45, 0.24, 1.35, 0.42, "はじめに", C.NAVY, C.WHITE, 13.5);
    addText(s, "まじめな担当者でも、現場の「見えない落とし穴」にはまる", {
      x: 1.95,
      y: 0.20,
      w: 10.9,
      h: 0.50,
      fontSize: 23,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    // 左カード：主人公デキ太
    addBox(pres, s, 0.45, 0.95, 5.75, 5.98, { fill: C.WHITE, line: C.BORDER, lineWidth: 1.5, radius: 0.14 });
    const refImg = await renderMangaPanel("ref", 2.05, 2.55, {
      borderColor: "#1E5BD8",
      borderWidth: 6,
      position: "top",
    });
    s.addImage({ data: refImg, x: 0.75, y: 1.25, w: 2.05, h: 2.55 });

    addPill(pres, s, 3.02, 1.28, 1.55, 0.36, "主人公", C.BLUE, C.WHITE, 12);
    addText(s, "デキ太", { x: 3.02, y: 1.72, w: 2.8, h: 0.60, fontSize: 30, bold: true, color: C.NAVY });
    addText(s, "やる気のある現場担当者", { x: 3.02, y: 2.34, w: 2.9, h: 0.38, fontSize: 15, bold: true, color: C.BLUE });
    addText(s, "「頼まれた保全、\n　丁寧にきっちりやります！」", {
      x: 2.95,
      y: 2.86,
      w: 3.0,
      h: 0.90,
      fontSize: 15,
      bold: true,
      color: C.INK,
      valign: "middle",
    });

    const traits = [
      "頼まれた仕事は手を抜かず、丁寧にやりたい",
      "取得の待ち時間もサボらず、書類作成など別の作業を進める",
      "定番ツール（FTK Imager）の基本操作は研修で習った",
    ];
    traits.forEach((t, i) => {
      const ty = 4.08 + i * 0.84;
      addBox(pres, s, 0.75, ty, 5.15, 0.70, { fill: C.BLUE_BG, line: C.BLUE_LINE, lineWidth: 1, radius: 0.08 });
      addIconBadge(pres, s, "check", 0.90, ty + 0.14, 0.42, C.BLUE);
      addText(s, t, { x: 1.46, y: ty + 0.06, w: 4.30, h: 0.58, fontSize: 13.5, bold: true, color: C.NAVY, valign: "middle" });
    });

    // 右カード：なぜ現場で失敗が起きるのか
    addBox(pres, s, 6.45, 0.95, 6.43, 5.98, { fill: C.WHITE, line: C.AMBER_LINE, lineWidth: 1.75, radius: 0.14 });
    addPill(pres, s, 6.75, 1.22, 2.75, 0.38, "定番ツールの「隙間」", C.AMBER, C.WHITE, 12.5);
    addText(s, "イメージを作る機能はあっても、\n「現場の判断」はすべて人まかせ", {
      x: 6.75,
      y: 1.72,
      w: 5.85,
      h: 0.88,
      fontSize: 20,
      bold: true,
      color: C.NAVY,
    });

    const questions = [
      ["第1話", "保存先は、本当に証拠と別の物理ディスクか？"],
      ["第2話", "見つけた USB を挿して開き、削除痕跡を上書きしないか？"],
      ["第3話", "待っている間にスリープで切れたり、トリムで消えたりしないか？"],
      ["第4話", "パソコンの中に 2 台目のディスクが隠れていないか？"],
      ["第5話", "いつものコマンドで取った回復キー、本当に取れているか？"],
      ["第6話", "不良セクタで慣れない ddrescue を打ち、証拠を消さないか？"],
      ["第7話", "接続履歴と照合できる USB インスタンス ID が残るか？"],
      ["第8話", "PC のメーカー・シリアル・MAC、手で写して間違えないか？"],
      ["第9話", "高速 RAID・NVMe が保存先 1 台の速度・容量で詰まらないか？"],
    ];
    questions.forEach(([ep, q], i) => {
      const qy = 2.64 + i * 0.37;
      addPill(pres, s, 6.75, qy + 0.03, 0.84, 0.29, ep, C.NAVY, C.WHITE, 10);
      s.addImage({ data: icons["q_amber"], x: 7.67, y: qy + 0.05, w: 0.24, h: 0.24 });
      addText(s, q, { x: 7.98, y: qy, w: 4.72, h: 0.35, fontSize: 11.2, bold: true, color: C.INK, valign: "middle" });
    });

    addBox(pres, s, 6.75, 6.06, 5.83, 0.64, { fill: C.RED_BG, line: C.RED_LINE, radius: 0.08 });
    addText(s, "1 つでも見落とすと証拠を逃すか時間切れに（＋自動高速化機能も後半で紹介）", {
      x: 6.86,
      y: 6.06,
      w: 5.62,
      h: 0.64,
      fontSize: 12.2,
      bold: true,
      color: C.RED,
      align: "center",
      valign: "middle",
    });

    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.16, w: 1.08, h: 0.24, fontSize: 10, bold: true, color: C.MUTED, align: "right" });
    s.addNotes(
      "主人公のデキ太は、研修で定番の FTK Imager を習った、まじめでやる気のある担当者です。しかし定番ツールは『選んだ場所のイメージを作る』だけで、保存先・USB接続時の書込み防止・スリープ・台数・暗号鍵・エラー救出・機器記録・大容量RAIDの並列書込・ワーカー数最適化の判断はすべて現場の人に委ねられています。"
    );
  }

  // =========================================================================
  // Slide 3: 第1部 扉（第1話〜第4話）
  // =========================================================================
  no++;
  buildPartDividerSlide(
    pres,
    no,
    TOTAL,
    "PART 1（第1話〜第4話）",
    "まじめな判断が裏目に出る「現場の落とし穴」",
    "サボったわけでも、雑にやったわけでもない。丁寧に確認・保全しようとした行動のすぐ隣にある4つの罠。",
    [
      {
        no: "第 1 話",
        icon: "desktop",
        col: C.RED,
        title: "保存先は、デスクトップに",
        desc: "見失わないよう選んだ「デスクトップ」の実体は C: ドライブ＝今まさに保全中の証拠ディスク自身だった。",
      },
      {
        no: "第 2 話",
        icon: "usb",
        col: C.PURPLE,
        title: "重要そうな USB、中身を確認",
        desc: "関係あるか確かめようと接続してファイルを開いた瞬間、自動書込みが発生し、復元できたはずの削除ファイルが消滅。",
      },
      {
        no: "第 3 話",
        icon: "moon",
        col: C.BLUE,
        title: "取得の間に、書類を作成",
        desc: "夜 8 時、本日 6 台目。慣れと疲れの中で書類作成へ。電源設定がそのままの PC は 30 分後に静かに眠り USB が切断。",
      },
      {
        no: "第 4 話",
        icon: "hdd",
        col: C.AMBER_BRIGHT,
        title: "PC のディスクを取って撤収",
        desc: "一覧の 1 行目を確実に取得して撤収。翌日、解析室で開くと肝心の「Dドライブ（2台目）」がどこにも無い。",
      },
    ],
    C.BLUE
  );

  // =========================================================================
  // 第1話：保存先の落とし穴（失敗4枚＋成功1枚）
  // =========================================================================
  const EP1_TITLE = "保存先は、分かりやすくデスクトップに";

  // Slide 4: 1-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 1,
    epTitle: EP1_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep3a_0",
    tag: "取得の準備 ／ 捜索先の PC",
    tagW: 2.95,
    bub: { cx: 0.36, cy: 0.34, rx: 0.19, ry: 0.22, tx: 0.56, ty: 0.30 },
    say: "保存先は\nデスクトップに\nしとこう",
    sideTag: "まじめな判断",
    sideTitle: "「あとで迷わない場所」を\n選んだつもりのスタート",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.42, fill: { color: "475569" }, line: { color: "475569", width: 0 } });
      addText(s, "保存先フォルダの選択（定番ツール）", { x: x + 0.15, y, w: w - 0.3, h: 0.42, fontSize: 12.5, bold: true, color: C.WHITE, valign: "middle" });
      const rows = [
        ["PC", false],
        ["  📁 デスクトップ   ← これを選択", true],
        ["  📁 ドキュメント", false],
        ["  💽 保全用 SSD (E:)", false],
      ];
      rows.forEach(([label, sel], idx) => {
        const ry = y + 0.62 + idx * 0.54;
        addBox(pres, s, x + 0.20, ry, w - 0.40, 0.44, {
          fill: sel ? C.BLUE_BG : "F8FAFC",
          line: sel ? C.BLUE : "E2E8F0",
          lineWidth: sel ? 2 : 1,
          radius: 0.06,
        });
        addText(s, label, {
          x: x + 0.34,
          y: ry,
          w: w - 0.68,
          h: 0.44,
          fontSize: 13.5,
          bold: sel,
          color: sel ? C.BLUE : C.INK,
          valign: "middle",
        });
      });
    },
    sideBody: "デキ太は「作ったイメージをすぐ見つけられるように」とデスクトップを選択。この時点では警告ひとつ出ません。",
    notes: "第1話のステップ1。デキ太は後で探しやすいように、保存先を対象PCのデスクトップにしました。",
  });

  // Slide 5: 1-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 1,
    epTitle: EP1_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep3a_1",
    tag: "取得開始から 20 分",
    tagW: 2.40,
    bub: { cx: 0.23, cy: 0.36, rx: 0.18, ry: 0.22, tx: 0.45, ty: 0.33 },
    say: "よし順調！\nあとで\n探しやすいぞ",
    sideTag: "画面上の見え方",
    sideTitle: "エラーも警告も出ず、\n進捗バーは順調に進む",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.42, fill: { color: "475569" }, line: { color: "475569", width: 0 } });
      addText(s, "Creating Image...", { x: x + 0.15, y, w: w - 0.3, h: 0.42, fontSize: 12.5, bold: true, color: C.WHITE, valign: "middle" });
      addText(s, "Source: \\\\.\\PhysicalDrive0\nDest:   C:\\Users\\user\\Desktop\\CASE01.E01", {
        x: x + 0.22,
        y: y + 0.60,
        w: w - 0.44,
        h: 0.72,
        fontSize: 12,
        color: C.INK,
      });
      // プログレスバー
      addBox(pres, s, x + 0.22, y + 1.52, w - 0.44, 0.42, { fill: "E2E8F0", line: "94A3B8", radius: 0.06 });
      s.addShape(pres.shapes.RECTANGLE, {
        x: x + 0.24,
        y: y + 1.54,
        w: (w - 0.48) * 0.48,
        h: 0.38,
        fill: { color: C.BLUE },
        line: { color: C.BLUE, width: 0 },
      });
      addText(s, "48% 完了（警告表示：なし）", {
        x: x + 0.22,
        y: y + 2.10,
        w: w - 0.44,
        h: 0.45,
        fontSize: 14,
        bold: true,
        color: C.AMBER,
        align: "center",
      });
    },
    sideBody: "定番ツールは指定されたフォルダへ忠実に書き込むだけ。進捗バーが順調に伸びるほど、実は被害が広がっています。",
    notes: "第1話のステップ2。画面上はエラーも警告も出ず順調に進むため、その場では間違いに気付けません。",
  });

  // Slide 6: 1-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 1,
    epTitle: EP1_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep3a_3",
    tag: "その頃、証拠ディスクの内部では…",
    tagW: 3.65,
    sfx: { x: 0.56, y: 0.80, w: 2.7, h: 0.75, text: "ジワジワ上書き…", color: C.RED, size: 25, rot: -6 },
    sideTag: "裏で起きていること",
    sideTagW: 2.25,
    sideTitle: "デスクトップ＝C:＝証拠自身！\n消された痕跡を自ら塗りつぶす",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      const chain = [
        ["選んだ保存先", "デスクトップ", C.NAVY, C.WHITE],
        ["実際の場所", "C:\\Users\\...\\Desktop", C.NAVY, C.WHITE],
        ["物理ディスク", "PhysicalDrive0 ＝ 証拠ディスク自身！", C.RED, C.RED_BG],
      ];
      chain.forEach(([k, v, col, bg], i) => {
        const cy = y + i * 0.72;
        addBox(pres, s, x, cy, w, 0.56, { fill: bg, line: col === C.RED ? C.RED : C.BORDER, lineWidth: col === C.RED ? 2 : 1, radius: 0.08 });
        addText(s, k, { x: x + 0.14, y: cy, w: 1.25, h: 0.56, fontSize: 11.5, bold: true, color: C.MUTED, valign: "middle" });
        addText(s, v, { x: x + 1.42, y: cy, w: w - 1.54, h: 0.56, fontSize: 13, bold: true, color: col, valign: "middle" });
      });

      // セクタ上書き図
      const sy = y + 2.22;
      addText(s, "証拠ディスクのセクタ領域：", { x, y: sy - 0.04, w, h: 0.26, fontSize: 11.5, bold: true, color: C.INK });
      s.addShape(pres.shapes.RECTANGLE, { x, y: sy + 0.24, w: w * 0.34, h: 0.46, fill: { color: "94A3B8" }, line: { color: C.WHITE, width: 1 } });
      addText(s, "通常ファイル", { x, y: sy + 0.24, w: w * 0.34, h: 0.46, fontSize: 11, bold: true, color: C.WHITE, align: "center", valign: "middle" });
      s.addShape(pres.shapes.RECTANGLE, { x: x + w * 0.34, y: sy + 0.24, w: w * 0.66, h: 0.46, fill: { color: C.RED }, line: { color: C.WHITE, width: 1 } });
      addText(s, "削除痕跡の上に E01 を上書き破壊！", { x: x + w * 0.34, y: sy + 0.24, w: w * 0.66, h: 0.46, fontSize: 11.5, bold: true, color: C.WHITE, align: "center", valign: "middle" });
    },
    sideBody: "OSは「空き領域（未割当領域）」に新しいファイルを書き込みます。そこはまさに、復元したかった削除ファイルの痕跡がある場所です。",
    notes: "第1話のステップ3。デスクトップは C ドライブの中にあり、C ドライブは今まさに保全している証拠ディスクそのものです。イメージを書くほど削除痕跡を上書きしてしまいます。",
  });

  // Slide 7: 1-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 1,
    epTitle: EP1_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: false,
    tag: "気付いたときには手遅れ",
    tagW: 2.85,
    say: "証拠のディスクに\n自分で\n書いてた！？",
    impacts: [
      ["発覚の時期", "取得途中、またはログ確認時"],
      ["起きた被害", "証拠ディスクへの大量書込み"],
      ["取り直し", "不可（上書き痕跡は消滅）"],
    ],
    trapHeadline: "「分かりやすいフォルダ名」の裏にある物理ディスクが見えていない",
    trapDetail: "デスクトップやドキュメントは C: ドライブ ＝ 証拠の物理ディスクそのもの。\nイメージファイル（数十〜数百GB）を書き込むほど、証拠の未割当領域に取り返しのつかない汚染が起きます。",
    notes: "第1話の落とし穴まとめ。一度上書きしてしまった削除痕跡は二度と元に戻りません。",
  });

  // Slide 8: 1-解決（成功は簡単に 1枚！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 1,
    epTitle: EP1_TITLE,
    oneAction: "外付けの保存用ディスクを選ぶだけ（間違えても始まる前に止まる）",
    img: "ep3b_4",
    imgOverlayBadge: "始まる前にピタッと防止！",
    dekitaSay: "「うっかり同じディスクを選んでも、\n　開始前に止めてくれるから安心！」",
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      const boxes = [
        ["保存先・ログ\n作業フォルダ・TEMP", C.BLUE_BG, C.BLUE],
        ["物理ディスク番号まで\n自動で逆引き照合", "EEF2FF", C.NAVY],
        ["取得元と同じなら\n開始不可（UNSAFE）", C.RED_BG, C.RED],
      ];
      const bw = 2.12,
        gap = 0.46;
      boxes.forEach(([txt, bg, col], idx) => {
        const bx = x + 0.18 + idx * (bw + gap);
        addBox(pres, s, bx, y + 0.30, bw, 1.20, { fill: bg, line: col, lineWidth: 2, radius: 0.10 });
        addText(s, txt, { x: bx + 0.1, y: y + 0.30, w: bw - 0.2, h: 1.20, fontSize: 13.5, bold: true, color: col, align: "center", valign: "middle" });
        if (idx < 2) {
          s.addImage({ data: icons["arrow_r"], x: bx + bw + 0.10, y: y + 0.74, w: 0.28, h: 0.28 });
        }
      });
      addPill(pres, s, x + 0.18, y + 1.76, w - 0.36, 0.52, "✓ 外付けディスクを選べば SAFE（緑）になり、安全に取得スタート！", C.GREEN_BRIGHT, C.WHITE, 14);
    },
    points: [
      ["shield", C.BLUE, "4か所すべて物理照合", "保存先・作業フォルダ・ログ・TEMP をすべて物理ディスク単位で検査"],
      ["ban", C.RED, "強行突破の抜け道なし", "別パーティションでも同一ディスクなら不可。「はい」で続けるボタンもなし"],
    ],
    notes: "S-Imager なら、保存先や作業フォルダを物理ディスクまで自動でたどり、取得元と同じなら開始自体をブロックします。確認画面で『はい』を押して強行する道も作っていません。",
  });

  // =========================================================================
  // 第2話：USBメモリの接続・中身確認による書き込み汚染（失敗4枚＋成功1枚）
  // =========================================================================
  const EP_USBWRITE_TITLE = "重要そうな USB メモリ、中身を確かめておきます";

  // Slide 9: 2-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 2,
    epTitle: EP_USBWRITE_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep2_usb_plug",
    tag: "捜索現場 ／ 引き出しから USB メモリを発見",
    tagW: 4.10,
    bub: { cx: 0.80, cy: 0.33, rx: 0.19, ry: 0.22, tx: 0.59, ty: 0.31 },
    say: "重要なUSBかも！\n関係あるか挿して\n中身を確かめよう",
    saySize: 17,
    sfx: { x: 0.40, y: 0.73, w: 1.7, h: 0.60, text: "カチッ", color: C.BLUE, size: 26, rot: -6 },
    overlay: async (pres, s, mx, my, mw, mh) => {
      const d = 1.95,
        cx = mx + 5.25,
        cy = my + 3.62;
      s.addShape(pres.shapes.LINE, { x: mx + 3.95, y: cy + d * 0.80, w: cx + d * 0.12 - (mx + 3.95), h: my + 5.42 - (cy + d * 0.80), flipV: true, line: { color: "111827", width: 2.5, dashType: "dash" } });
      s.addImage({ path: path.join(ROOT, "work", "manga_usbfix", "inset_stick.png"), x: cx, y: cy, w: d, h: d, altText: "ラベル「重要案件」の USB メモリの拡大図" });
      addPill(pres, s, cx - 0.05, cy + d - 0.08, d + 0.10, 0.36, "ラベル「重要案件」", C.PURPLE, C.WHITE, 12);
    },
    sideTag: "現場での確認行動",
    sideTitle: "証拠に関係ある媒体か見極めようと\nそのまま PC の USB ポートへ接続",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.20, y + 0.22, w - 0.40, 1.08, { fill: C.PURPLE_BG, line: C.PURPLE, radius: 0.08 });
      addIconBadge(pres, s, "usb", x + 0.34, y + 0.46, 0.56, C.PURPLE);
      addText(s, "発見した USB メモリ（64 GB）\nラベル：「重要案件」\n※実は直前に「決定的な証拠ファイル」が削除されていた！", {
        x: x + 1.04,
        y: y + 0.24,
        w: w - 1.32,
        h: 1.02,
        fontSize: 12,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.20, y + 1.48, w - 0.40, 1.24, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "デキ太の考え：\n「ファイルを編集・保存しなければ、挿して見るだけならデータは変わらないはず…」", {
        x: x + 0.32,
        y: y + 1.52,
        w: w - 0.64,
        h: 1.16,
        fontSize: 12.5,
        bold: true,
        color: C.INK,
        valign: "middle",
      });
    },
    sideBody: "現場には多数のUSBメモリが転がっていることも多く、どれを押収・保全すべきかその場で中身を確認したくなります。",
    notes: "第2話のステップ1。現場で重要そうなUSBメモリを発見したデキ太は、事件に関係があるか確かめようとライトブロッカーなしでPCに接続しました。",
  });

  // Slide 10: 2-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 2,
    epTitle: EP_USBWRITE_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep2_usb_open",
    tag: "エクスプローラーでフォルダとファイルを開く",
    tagW: 4.15,
    bub: { cx: 0.24, cy: 0.28, rx: 0.19, ry: 0.21, tx: 0.49, ty: 0.28 },
    say: "どれどれ…\n中のファイルを\n開いて見てみよう",
    saySize: 18,
    sfx: { x: 0.56, y: 0.80, w: 1.9, h: 0.56, text: "ピカピカ", color: C.RED, size: 22, rot: -6 },
    overlay: async (pres, s, mx, my, mw, mh) => {
      const wx = mx + 0.30,
        wy = my + 3.18,
        ww = 3.30,
        wh = 1.92;
      s.addShape(pres.shapes.LINE, { x: wx + ww - 0.40, y: wy + wh, w: mx + 3.62 - (wx + ww - 0.40), h: my + 5.30 - (wy + wh), line: { color: "111827", width: 2.5, dashType: "dash" } });
      s.addShape(pres.shapes.RECTANGLE, { x: wx, y: wy, w: ww, h: wh, fill: { color: C.WHITE }, line: { color: "111827", width: 2.5 }, objectName: "エクスプローラー" });
      s.addShape(pres.shapes.RECTANGLE, { x: wx, y: wy, w: ww, h: 0.36, fill: { color: "E2E8F0" }, line: { color: "111827", width: 2.5 } });
      addText(s, "エクスプローラー ─ 重要案件 (E:)", { x: wx + 0.10, y: wy, w: ww - 0.20, h: 0.36, fontSize: 11, bold: true, color: C.NAVY, valign: "middle" });
      const files = [
        ["見積書", "E8A317", C.INK, false],
        ["重要資料.xlsx", "1F9D55", C.INK, false],
        ["~$重要資料.xlsx", C.RED, C.RED, true],
      ];
      files.forEach(([n, ic, col, isNew], i) => {
        const ry = wy + 0.46 + i * 0.44;
        if (isNew) s.addShape(pres.shapes.RECTANGLE, { x: wx + 0.06, y: ry - 0.03, w: ww - 0.12, h: 0.40, fill: { color: C.RED_BG }, line: { color: C.RED, width: 1 } });
        s.addShape(pres.shapes.RECTANGLE, { x: wx + 0.16, y: ry + 0.07, w: 0.22, h: 0.20, fill: { color: ic }, line: { color: ic, width: 0 } });
        addText(s, n, { x: wx + 0.46, y: ry, w: 1.60, h: 0.34, fontSize: 11.5, bold: true, color: col, valign: "middle" });
        if (isNew) addText(s, "← 開いた瞬間に作成", { x: wx + 1.80, y: ry, w: ww - 1.86, h: 0.34, fontSize: 9.5, bold: true, color: C.RED, valign: "middle" });
      });
      addPill(pres, s, mx + 3.10, my + 5.50, 1.65, 0.32, "挿した USB メモリ", C.PURPLE, C.WHITE, 11);
    },
    sideTag: "裏で発生する書込み",
    sideTagW: 2.25,
    sideTitle: "「見るだけ」のつもりが、接続時と\n閲覧時に次々と自動書込みが発生！",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      const writes = [
        ["1 接続した瞬間", "Windows が自動マウントし System Volume Information や索引情報を生成・書込み", C.AMBER, C.AMBER_BG],
        ["2 フォルダを開いた時", "エクスプローラーがサムネイルキャッシュや表示メタデータを更新・書込み", C.RED, C.RED_BG],
        ["3 ファイルを開いた時", "Office 等が一時ファイル（~$重要資料.xlsx 等）を同じ USB 上に新規作成！", C.RED_DARK, C.RED_BG],
      ];
      writes.forEach(([ttl, sub, col, bg], idx) => {
        const wy = y + 0.06 + idx * 0.98;
        addBox(pres, s, x, wy, w, 0.86, { fill: bg, line: col, lineWidth: 1.5, radius: 0.08 });
        addPill(pres, s, x + 0.12, wy + 0.08, 1.62, 0.30, ttl, col, C.WHITE, 10.5);
        addText(s, sub, { x: x + 0.14, y: wy + 0.40, w: w - 0.28, h: 0.42, fontSize: 11.2, bold: true, color: C.NAVY, valign: "middle" });
      });
    },
    sideBody: "利用者が「上書き保存」を押さなくても、Windows とアプリはマウントした媒体の空き領域へ自動的にいくつものデータを書き込みます。",
    notes: "第2話のステップ2。接続した瞬間の自動マウント処理や、エクスプローラー・Office等でファイルを開いた瞬間の一時ファイル作成により、USBメモリへの書き込みが発生します。",
  });

  // Slide 11: 2-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 2,
    epTitle: EP_USBWRITE_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep2_usb_overwrite",
    flip: false,
    overlay: async (pres, s, mx, my, mw, mh) => {
      const bx = mx + 4.24,
        by = my + 0.30,
        bw = 3.08,
        bh = 2.30;
      s.addShape(pres.shapes.LINE, { x: mx + 5.05, y: by + bh, w: 0.35, h: 0.78, line: { color: "111827", width: 2.5, dashType: "dash" } });
      addBox(pres, s, bx, by, bw, bh, { fill: C.WHITE, line: "111827", lineWidth: 2.5, radius: 0.10, name: "USBの中" });
      addText(s, "USB メモリの中では…", { x: bx + 0.14, y: by + 0.08, w: bw - 0.28, h: 0.32, fontSize: 13, bold: true, color: C.NAVY, valign: "middle" });
      s.addShape(pres.shapes.RECTANGLE, { x: bx + 0.16, y: by + 0.46, w: bw - 0.32, h: 0.52, fill: { color: C.GREEN_BG }, line: { color: C.GREEN_BRIGHT, width: 1.5, dashType: "dash" } });
      addText(s, "削除済みの「決定的な証拠」\n（まだ復元できる）", { x: bx + 0.16, y: by + 0.46, w: bw - 0.32, h: 0.52, fontSize: 11.5, bold: true, color: C.GREEN, align: "center", valign: "middle" });
      addText(s, "▼ 挿して開いただけで、上に書き込まれる", { x: bx + 0.10, y: by + 1.00, w: bw - 0.20, h: 0.30, fontSize: 10.5, bold: true, color: C.RED, align: "center", valign: "middle" });
      const cw = (bw - 0.40) / 2;
      [["一時ファイル\n~$重要資料.xlsx", 0], ["Windows の\n管理情報", 1]].forEach(([t, i]) => {
        s.addShape(pres.shapes.RECTANGLE, { x: bx + 0.16 + i * (cw + 0.08), y: by + 1.32, w: cw, h: 0.52, fill: { color: C.RED }, line: { color: C.RED_DARK, width: 1 } });
        addText(s, t, { x: bx + 0.16 + i * (cw + 0.08), y: by + 1.32, w: cw, h: 0.52, fontSize: 10.5, bold: true, color: C.WHITE, align: "center", valign: "middle" });
      });
      addText(s, "→ 証拠は消えて、もう戻らない", { x: bx + 0.10, y: by + 1.88, w: bw - 0.20, h: 0.32, fontSize: 11.5, bold: true, color: C.RED_DARK, align: "center", valign: "middle" });
    },
    tag: "その瞬間、USB メモリの空き領域では…",
    tagW: 3.92,
    sfx: { x: 0.42, y: 0.82, w: 3.3, h: 0.68, text: "ジュワッ…上書き消滅！", color: C.RED, size: 24, rot: -5 },
    sideTag: "決定的な証拠の破壊",
    sideTagW: 2.25,
    sideTitle: "空き領域に残っていた「削除済み\n重要ファイル」を直撃して塗りつぶす",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED_LINE, radius: 0.10 });
      addText(s, "接続前の USB メモリ内部：", { x: x + 0.18, y: y + 0.16, w: w - 0.36, h: 0.28, fontSize: 12, bold: true, color: C.NAVY });
      s.addShape(pres.shapes.RECTANGLE, { x: x + 0.18, y: y + 0.48, w: (w - 0.36) * 0.38, h: 0.48, fill: { color: "64748B" }, line: { color: C.WHITE, width: 1 } });
      addText(s, "現存ファイル", { x: x + 0.18, y: y + 0.48, w: (w - 0.36) * 0.38, h: 0.48, fontSize: 11, bold: true, color: C.WHITE, align: "center", valign: "middle" });
      s.addShape(pres.shapes.RECTANGLE, { x: x + 0.18 + (w - 0.36) * 0.38, y: y + 0.48, w: (w - 0.36) * 0.62, h: 0.48, fill: { color: C.GREEN_BRIGHT }, line: { color: C.WHITE, width: 1 } });
      addText(s, "★削除された重要ファイル（復元可能だった！）", {
        x: x + 0.18 + (w - 0.36) * 0.38,
        y: y + 0.48,
        w: (w - 0.36) * 0.62,
        h: 0.48,
        fontSize: 10.5,
        bold: true,
        color: C.WHITE,
        align: "center",
        valign: "middle",
      });

      addText(s, "▼  接続＆ファイル閲覧による自動書込み後：", {
        x: x + 0.18,
        y: y + 1.16,
        w: w - 0.36,
        h: 0.32,
        fontSize: 12,
        bold: true,
        color: C.RED,
      });
      s.addShape(pres.shapes.RECTANGLE, { x: x + 0.18, y: y + 1.54, w: (w - 0.36) * 0.38, h: 0.54, fill: { color: "64748B" }, line: { color: C.WHITE, width: 1 } });
      addText(s, "現存ファイル", { x: x + 0.18, y: y + 1.54, w: (w - 0.36) * 0.38, h: 0.54, fontSize: 11, bold: true, color: C.WHITE, align: "center", valign: "middle" });
      s.addShape(pres.shapes.RECTANGLE, { x: x + 0.18 + (w - 0.36) * 0.38, y: y + 1.54, w: (w - 0.36) * 0.62, h: 0.54, fill: { color: C.RED }, line: { color: C.WHITE, width: 1 } });
      addText(s, "✕ 管理情報・一時ファイルが上書き → 復元不能！", {
        x: x + 0.18 + (w - 0.36) * 0.38,
        y: y + 1.54,
        w: (w - 0.36) * 0.62,
        h: 0.54,
        fontSize: 10.5,
        bold: true,
        color: C.WHITE,
        align: "center",
        valign: "middle",
      });

      addText(s, "※削除ファイルはOSから「空き領域」扱いされるため、新規書込みの最初の犠牲になります", {
        x: x + 0.18,
        y: y + 2.24,
        w: w - 0.36,
        h: 0.58,
        fontSize: 11.2,
        bold: true,
        color: C.RED_DARK,
        valign: "middle",
      });
    },
    sideBody: "削除直後のファイルは目次が消えただけで中身は空き領域に無傷で残っています。そこに一時ファイルが書かれると完全に破壊されます。",
    notes: "第2話のステップ3。削除された重要ファイルはOSからは空き領域に見えるため、接続時や閲覧時に作られるシステムフォルダや一時ファイルがその上に書き込まれ、復元できなくなってしまいます。",
  });

  // Slide 12: 2-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 2,
    epTitle: EP_USBWRITE_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: false,
    tag: "後日、解析室で削除ファイルを復元すると…",
    tagW: 4.10,
    say: "挿して開いたら\n重要ファイルが\n消えてた！？",
    impacts: [
      ["発覚の時期", "解析室でのファイル復元作業時"],
      ["起きた被害", "復元できたはずの重要証拠が破損"],
      ["さらなる問題", "現場接続時刻の書込み痕跡が残る"],
    ],
    trapHeadline: "「保存」を押さなくても、Windows にそのまま挿して開けば書き換わる",
    trapDetail: "現場で良かれと思って行った「ちょっと挿して中身を確認」が、自動マウントと一時ファイル作成を引き起こし、\n未割当領域に残っていた決定的な削除済みファイルを自ら上書き消滅させてしまいます。",
    notes: "第2話の落とし穴まとめ。後日解析室で復元を試みると、現場で接続・閲覧した時刻の一時ファイル等に上書きされており、本来復元できたはずの重要ファイルが消えていました。",
  });

  // Slide 13: 2-解決（成功は簡単に 1枚！ USBライトブロッカー ＋ セクタ直接読み「中身を表示」）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 2,
    epTitle: EP_USBWRITE_TITLE,
    oneAction: "挿す前に「USBライトブロッカー」をオン。確認は「中身を表示」を押すだけ",
    img: "ep2_usb_safe",
    imgOverlayBadge: "1バイトも書かずに中身確認！",
    imgOverlayBadgeW: 2.95,
    dekitaSay: "「挿す前にブロックして『中身を表示』！\n　消されたファイルも安全に見られる！」",
    caveatPill: "※ハードウェアライトブロッカー併用も推奨",
    caveatW: 3.35,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      addText(s, "実際の「USBライトブロッカー」画面（書き込み：禁止 ／ オフライン・読み取り専用）", {
        x: x + 0.18,
        y: y + 0.08,
        w: w - 0.36,
        h: 0.26,
        fontSize: 11.5,
        bold: true,
        color: C.BLUE,
      });
      // モデル列中央の広い空白を詰めて一覧文字を大きく鮮明に表示（モデル列見出しも保持）
      const wbSrc = path.join(SHOT_DIR, "usb_writeblocker.png");
      const leftBuf = await sharp(wbSrc).extract({ left: 26, top: 1180, width: 355, height: 148 }).png().toBuffer();
      const rightBuf = await sharp(wbSrc).extract({ left: 1055, top: 1180, width: 830, height: 148 }).png().toBuffer();
      const modelHdrBuf = await sharp(wbSrc).extract({ left: 585, top: 1180, width: 65, height: 38 }).png().toBuffer();
      const mergedBuf = await sharp({
        create: { width: 355 + 830, height: 148, channels: 4, background: "#FFFFFF" },
      })
        .composite([
          { input: leftBuf, left: 0, top: 0 },
          { input: rightBuf, left: 355, top: 0 },
          { input: modelHdrBuf, left: 205, top: 0 },
        ])
        .png()
        .toBuffer();
      const shot = "image/png;base64," + mergedBuf.toString("base64");
      addBox(pres, s, x + 0.10, y + 0.38, w - 0.20, 1.34, { fill: C.WHITE, line: C.BLUE_LINE, radius: 0.06 });
      s.addImage({ data: shot, x: x + 0.16, y: y + 0.56, w: w - 0.32, h: 0.98 });

      addBox(pres, s, x + 0.10, y + 1.80, w - 0.20, 0.60, { fill: C.GREEN_BG, line: C.GREEN_BRIGHT, lineWidth: 1.5, radius: 0.08 });
      addText(s, "さらに「中身を表示」：エクスプローラーを使わずセクタを直接解析 → 一時ファイルも日時更新もゼロ！", {
        x: x + 0.18,
        y: y + 1.80,
        w: w - 0.36,
        h: 0.60,
        fontSize: 12,
        bold: true,
        color: C.GREEN,
        align: "center",
        valign: "middle",
      });
    },
    points: [
      ["lock", C.BLUE, "挿す前に書込みを遮断", "USB 書込禁止＋新規ディスクのオフライン読取専用化（自動マウント無効・読取拒否も搭載）"],
      ["eye", C.GREEN_BRIGHT, "削除ファイルも安全確認", "「中身を表示」はセクタ直接読みのため 1 バイトも書かず、削除済みファイルや先頭プレビューも表示"],
    ],
    notes: "S-Imager なら、媒体を挿す前に『USBライトブロッカー』を有効にするだけで書き込みと自動マウントをブロックします。さらに現場で中身を確かめたいときも、エクスプローラーではなく S-Imager の『中身を表示』ボタンを押せば、Windowsのファイル機能を使わずセクタを読み取り専用で直接解析するため、一時ファイルもアクセス日時更新も一切発生せず、削除済みファイルまで安全に確認できます（可能な限りハードウェアライトブロッカーの併用も推奨します）。",
  });

  // =========================================================================
  // 第3話：待ち時間の落とし穴（失敗5枚＋成功1枚）
  // =========================================================================
  const EP3_SLEEP_TITLE = "取得の間に、書類作っておきます";

  // Slide 14: 3-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 1,
    stepTotal: 5,
    img: "ep3_ext_hdd_start",
    tag: "午後 8 時 ／ 本日 6 台目の保全",
    tagW: 3.55,
    bub: { cx: 0.30, cy: 0.36, rx: 0.17, ry: 0.21, tx: 0.52, ty: 0.34 },
    say: "6 台目か…\n慣れたもんだ\n取得開始っと",
    sfx: { x: 0.54, y: 0.82, w: 1.9, h: 0.60, text: "ふぁ〜…", color: C.NAVY, size: 26, rot: -8 },
    sideTag: "慣れた手つきで開始",
    sideTitle: "6 台目ともなれば手が覚えている。\n保全用 SSD に取得を開始",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addPill(pres, s, x + 0.22, y + 0.24, 1.65, 0.38, "20:00 開始", C.BLUE, C.WHITE, 12.5);
      addText(s, "取得元：対象ノート PC (512 GB)\n保存先：保全用 SSD (E:)\n完了見込み：約 1 時間〜1 時間半", {
        x: x + 0.24,
        y: y + 0.80,
        w: w - 0.48,
        h: 1.15,
        fontSize: 14,
        bold: true,
        color: C.NAVY,
      });
      addBox(pres, s, x + 0.24, y + 2.10, w - 0.48, 0.56, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "見落とし：いつも変える電源設定を、今回は変え忘れ\n（スリープは 30 分のまま）", {
        x: x + 0.34,
        y: y + 2.10,
        w: w - 0.68,
        h: 0.56,
        fontSize: 11.5,
        bold: true,
        color: C.AMBER,
        valign: "middle",
      });
    },
    sideBody: "朝から 5 台を保全し、手順はすっかり手慣れたもの。ただ疲れもたまり、細かい確認がつい抜けがちな時間帯です。",
    notes: "第3話のステップ1。夜8時、この日6台目の保全です。手順には慣れたものの疲れもたまり、いつも変えている電源設定を変え忘れたまま、保全用SSDへ取得を開始しました。",
  });

  // Slide 15: 3-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 2,
    stepTotal: 5,
    img: "ep2a_1",
    tag: "午後 8 時 10 分 ／ 別の机で書類作成",
    tagW: 3.90,
    bub: { cx: 0.80, cy: 0.35, rx: 0.18, ry: 0.24, tx: 0.59, ty: 0.35 },
    say: "待ってる間に\nたまった書類を\n片付けとこう",
    sfx: { x: 0.46, y: 0.81, w: 2.2, h: 0.65, text: "カリカリ…", color: C.NAVY, size: 25, rot: -6 },
    sideTag: "まじめな並行作業",
    sideTitle: "時間を無駄にせず書類作成。\nその間、PC には誰も触らない",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, 1.32, { fill: C.BLUE_BG, line: C.BLUE_LINE, radius: 0.10 });
      addText(s, "デキ太の動き", { x: x + 0.18, y: y + 0.12, w: 2.0, h: 0.30, fontSize: 12, bold: true, color: C.BLUE });
      addText(s, "別の机で、朝からたまった 6 台分の書類作成に集中（サボっているわけではない！）", {
        x: x + 0.18,
        y: y + 0.44,
        w: w - 0.36,
        h: 0.75,
        fontSize: 13.5,
        bold: true,
        color: C.NAVY,
      });

      addBox(pres, s, x, y + 1.50, w, 1.42, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.10 });
      addText(s, "対象ノート PC の状態", { x: x + 0.18, y: y + 1.62, w: 2.5, h: 0.30, fontSize: 12, bold: true, color: C.AMBER });
      addText(s, "マウスもキーボードも無操作のまま経過。\nOS の無操作スリープタイマーが刻々と進む…", {
        x: x + 0.18,
        y: y + 1.96,
        w: w - 0.36,
        h: 0.82,
        fontSize: 13.5,
        bold: true,
        color: C.INK,
      });
    },
    sideBody: "書類は台数分たまる一方。疲れていても PC の前に張り付かず片付けるのは、むしろ仕事熱心な行動です。",
    notes: "第3話のステップ2。デキ太は待ち時間を無駄にせず、たまった書類を作成しています。その間、誰もノートPCに触りません。",
  });

  // Slide 16: 3-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 3,
    stepTotal: 5,
    img: "ep2a_2",
    tag: "午後 8 時 30 分 ／ 無操作で 30 分経過",
    tagW: 4.25,
    sfx: { x: 0.54, y: 0.78, w: 2.4, h: 0.75, text: "フッ… Zzz", color: "1E3A8A", size: 28, rot: -6 },
    sideTag: "スリープ発動",
    sideTitle: "電源設定を変え忘れた PC が\n自動でスリープへ移行",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "0F172A", line: "334155", radius: 0.10 });
      addIconBadge(pres, s, "moon", x + (w - 0.9) / 2, y + 0.30, 0.90, C.BLUE);
      addText(s, "20:30 — Windows スリープ移行", {
        x: x + 0.12,
        y: y + 1.35,
        w: w - 0.24,
        h: 0.45,
        fontSize: 14.5,
        bold: true,
        color: "93C5FD",
        align: "center",
      });
      addText(s, "画面の消灯だけでなく、\nCPU・読取り・USB 制御がすべて休止！", {
        x: x + 0.16,
        y: y + 1.88,
        w: w - 0.32,
        h: 0.85,
        fontSize: 13,
        bold: true,
        color: C.WHITE,
        align: "center",
      });
    },
    sideBody: "定番ツールにはOSのスリープを止める仕組みがないことが多く、事前に電源設定を手で変え忘れるとそのまま眠ってしまいます。",
    notes: "第3話のステップ3。誰も触らないまま30分が経ち、電源設定がそのままだったノートPCがスリープに入りました。",
  });

  // Slide 17: 3-4
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 4,
    stepTotal: 5,
    img: "ep3_ext_hdd_cut",
    tag: "スリープと同時に…",
    tagW: 2.35,
    sfx: { x: 0.52, y: 0.12, w: 2.6, h: 0.75, text: "プツッ！！", color: C.RED, size: 32, rot: -8 },
    sideTag: "裏で起きていること",
    sideTagW: 2.25,
    sideTitle: "USB 給電と接続が切れ、\n書き込みが途中で強制切断！",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      const steps = [
        ["1", "ノート PC がスリープ突入", C.BLUE],
        ["2", "USB ポートの通信・給電が遮断", C.AMBER],
        ["3", "保全用 SSD が「突然抜かれた」状態に", C.RED],
        ["4", "イメージ作成が途中エラーで停止！", C.RED_DARK],
      ];
      steps.forEach(([num, txt, col], i) => {
        const sy = y + 0.12 + i * 0.70;
        addBox(pres, s, x, sy, w, 0.56, { fill: C.WHITE, line: col, lineWidth: 1.5, radius: 0.08 });
        addPill(pres, s, x + 0.12, sy + 0.10, 0.36, 0.36, num, col, C.WHITE, 12);
        addText(s, txt, { x: x + 0.60, y: sy, w: w - 0.72, h: 0.56, fontSize: 13.5, bold: true, color: col === C.BLUE ? C.NAVY : col, valign: "middle" });
      });
    },
    sideBody: "音も鳴らず静かに切れるため、離れた机で書類を書いているデキ太には異常がまったく伝わりません。",
    notes: "第3話のステップ4。スリープによってUSB接続の外付けディスクが切断され、取得が途中で止まります。",
  });

  // Slide 18: 3-5 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 5,
    stepTotal: 5,
    flip: true,
    tag: "午後 9 時 ／ そろそろ終わったかなと見ると",
    tagW: 4.15,
    say: "えっ…\n止まってる！？\nやり直し…？",
    impacts: [
      ["発覚の時期", "1 時間後に\n画面を見に行った時"],
      ["起きた被害", "夜 9 時から\n最初からやり直し"],
      ["もう一つの罠", "変えた電源設定を\n戻し忘れる"],
    ],
    trapHeadline: "電源設定は、変え忘れればスリープで止まり、変えれば戻し忘れる",
    trapDetail: "慣れと疲れがたまるほど確認が抜けます。変え忘れれば、今回のように最初からやり直し。\n変えれば終わった後に戻す手間が増え、戻し忘れると対象 PC の設定を変えたまま引き渡すことになります。",
    notes: "第3話の落とし穴まとめ。夜9時に見に行くと途中で止まっており、6台目を最初からやり直すことになります。電源設定は変え忘れれば止まり、変えれば終わった後に戻す手間と戻し忘れが生じます。",
  });

  // Slide 19: 3-もう一つの罠（眠らせなければ、放置中にトリム）
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    stepIdx: 5,
    stepTotal: 5,
    isLastStep: true,
    badge: "もう一つの罠 【眠らせなくても】",
    img: "ep3a_2",
    tag: "電源設定を変えて眠らせなかったら… ／ 誰もいない机",
    tagW: 5.10,
    sfx: { x: 0.50, y: 0.70, w: 3.2, h: 0.75, text: "最適化を実行中…", color: C.RED, size: 25, rot: -6 },
    sideTag: "放置中に起きること",
    sideTitle: "誰も触らない PC で\n「ドライブの最適化」が始まる",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      const steps = [
        ["1", "12/7 10:00　前回のトリム", C.BLUE],
        ["2", "周期 7 日 → 次回は 12/14 10:00 頃", C.AMBER],
        ["3", "12/14 9:00 保全開始、そのまま無操作", C.AMBER],
        ["4", "10:00 トリム実行 → 削除データが消える", C.RED_DARK],
      ];
      steps.forEach(([num, txt, col], i) => {
        const sy = y + 0.12 + i * 0.70;
        addBox(pres, s, x, sy, w, 0.56, { fill: C.WHITE, line: col, lineWidth: 1.5, radius: 0.08 });
        addPill(pres, s, x + 0.12, sy + 0.10, 0.36, 0.36, num, col, C.WHITE, 12);
        addText(s, txt, { x: x + 0.60, y: sy, w: w - 0.72, h: 0.56, fontSize: 13, bold: true, color: col === C.BLUE ? C.NAVY : col, valign: "middle" });
      });
    },
    sideBody: "Windows は前回の最適化から周期（標準は毎週）が過ぎると、無操作の間に SSD をトリムします。多くの SSD はトリムした領域を 0 で返すため、削除ファイルは戻せません。",
    notes: "第3話のもう一つの罠。電源設定を変えて眠らせなければ止まりはしませんが、今度は誰も触らない時間が続きます。Windows は前回の最適化から周期（標準は毎週）が過ぎていると、無操作の間に「ドライブの最適化」を自動で実行し、SSD の空き領域をトリムします。多くの SSD はトリムした領域を 0 で返すため、削除されたファイルの痕跡がまとめて消えます。",
  });

  // Slide 20: 3-解決（成功は簡単に 1枚！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 3,
    epTitle: EP3_SLEEP_TITLE,
    oneAction: "電源設定はそのままで「開始」を押すだけ。終わったら声でお知らせ",
    img: "ep2b_3",
    imgOverlayBadge: "🔊 「保全が完了しました」",
    imgOverlayBadgeW: 2.75,
    dekitaSay: "「電源設定に触らないから戻し忘れもない。\n　書類を書いてる間に声で教えてくれる！」",
    caveatPill: "注意：ノートPCの「ふた」は閉じない",
    caveatW: 3.05,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      const stages = [
        ["取得開始", C.NAVY],
        ["イメージ取得中", C.BLUE],
        ["ハッシュ検証中", C.BLUE],
        ["完了（音声通知）", C.GREEN_BRIGHT],
      ];
      const sw = (w - 0.60) / 4;
      stages.forEach(([lbl, col], i) => {
        const sx = x + 0.18 + i * (sw + 0.08);
        addBox(pres, s, sx, y + 0.28, sw, 0.68, { fill: col, line: col, radius: 0.08 });
        addText(s, lbl, { x: sx, y: y + 0.28, w: sw, h: 0.68, fontSize: 13.5, bold: true, color: C.WHITE, align: "center", valign: "middle" });
      });
      addBox(pres, s, x + 0.18, y + 1.16, w - 0.36, 0.56, { fill: C.BLUE_BG, line: C.BLUE, lineWidth: 1.5, radius: 0.08 });
      addText(s, "◀── この間ずっと、OS の電源設定を変えずにスリープを自動ブロック ──▶", {
        x: x + 0.22,
        y: y + 1.16,
        w: w - 0.44,
        h: 0.56,
        fontSize: 12.8,
        bold: true,
        color: C.BLUE,
        align: "center",
        valign: "middle",
      });
      addText(s, "※AC電源に接続し、ふたは開けたままにします（ふた閉じ・電源ボタンによる休止はOS仕様上止められません）", {
        x: x + 0.20,
        y: y + 1.88,
        w: w - 0.40,
        h: 0.48,
        fontSize: 12,
        bold: true,
        color: C.MUTED,
        valign: "middle",
      });
    },
    points: [
      ["vol", C.GREEN_BRIGHT, "完了も異常も声で通知", "画面を見ていなくても、完了・エラー停止を音声アナウンスで即座に把握"],
      ["check", C.BLUE, "電源設定は戻し不要", "スリープは取得・検証の間だけ止め、終われば自動で解除。対象 PC の電源設定は変えない"],
      ["shield", C.RED, "次回トリムを予測して止める", "次回のトリム予定（例：12/14 10:00 頃）を表示。近ければ保全の間だけ止める"],
    ],
    notes: "S-Imager なら、対象PCの電源設定を変更せずに取得・検証中のスリープを自動で止め、終わったら音声で知らせます。設定を変えないので、終わった後に戻す作業も戻し忘れもありません。さらに、前回のトリムとトリムの周期から次回の予定を計算して、取得元を選んだ時点で「次回のトリム予定（予測）」として画面に出し、24時間以内か保全の終了見込みまでに来るなら、保全の間だけ「ドライブの最適化」の予約タスクを止め、終わったら自動で元に戻します。止めたこと・戻したことは保全ログに残ります。",
  });

  // =========================================================================
  // 第4話：台数の落とし穴（失敗5枚＋成功1枚）
  // =========================================================================
  const EP4_DISK_TITLE = "PC のディスク、取っておきます";

  // Slide 20: 4-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    stepIdx: 1,
    stepTotal: 5,
    img: "ep4a_0",
    tag: "午後 1 時 ／ 会社の事務所",
    tagW: 2.75,
    bub: { cx: 0.24, cy: 0.33, rx: 0.18, ry: 0.22, tx: 0.48, ty: 0.30 },
    say: "よし、PC の\nディスクを\n取っとこう",
    sideTag: "取得元の選択",
    sideTitle: "一覧の 1 行目にあった\nPhysicalDrive0 を迷わず選択",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.42, fill: { color: "475569" }, line: { color: "475569", width: 0 } });
      addText(s, "Select Drive（定番ツールの表示イメージ）", { x: x + 0.14, y, w: w - 0.28, h: 0.42, fontSize: 12, bold: true, color: C.WHITE, valign: "middle" });
      const drives = [
        ["\\\\.\\PhysicalDrive0  [256 GB]  ← 選択", true],
        ["\\\\.\\PhysicalDrive1  [1000 GB]", false],
        ["\\\\.\\PhysicalDrive2  [2000 GB]", false],
      ];
      drives.forEach(([d, sel], idx) => {
        const dy = y + 0.58 + idx * 0.54;
        addBox(pres, s, x + 0.18, dy, w - 0.36, 0.44, {
          fill: sel ? C.BLUE_BG : "F8FAFC",
          line: sel ? C.BLUE : "E2E8F0",
          lineWidth: sel ? 2 : 1,
          radius: 0.06,
        });
        addText(s, d, { x: x + 0.30, y: dy, w: w - 0.60, h: 0.44, fontSize: 12.5, bold: sel, color: sel ? C.BLUE : C.MUTED, valign: "middle" });
      });
    },
    sideBody: "一覧は容量だけ。ツールを入れた保全用 SSD も並ぶ中、これまでの PC が内蔵 1 本だった慣れで、先頭の Drive0 だけを選んでしまいがちです。",
    notes: "第4話のステップ1。デキ太は一覧の1行目にあった PhysicalDrive0 を選んで取得を始めました。",
  });

  // Slide 21: 4-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    stepIdx: 2,
    stepTotal: 5,
    img: "ep4a_1",
    tag: "午後 3 時 ／ 取得完了・撤収",
    tagW: 2.95,
    bub: { cx: 0.81, cy: 0.34, rx: 0.16, ry: 0.21, tx: 0.56, ty: 0.32 },
    say: "よし、\nこれで全部！",
    sfx: { x: 0.55, y: 0.81, w: 1.6, h: 0.65, text: "ピッ！", color: C.GREEN_BRIGHT, size: 26, rot: -6 },
    sideTag: "現場からの撤収",
    sideTitle: "ハッシュも完全一致！\n自信を持って現場を引き上げる",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addIconBadge(pres, s, "check", x + (w - 0.86) / 2, y + 0.26, 0.86, C.GREEN_BRIGHT);
      addText(s, "PhysicalDrive0.E01\n取得完了・ベリファイ OK", {
        x: x + 0.2,
        y: y + 1.24,
        w: w - 0.4,
        h: 0.72,
        fontSize: 16,
        bold: true,
        color: C.NAVY,
        align: "center",
      });
      addBox(pres, s, x + 0.24, y + 2.12, w - 0.48, 0.60, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "機材を片付けて現場から撤収（もう戻れない）", {
        x: x + 0.30,
        y: y + 2.12,
        w: w - 0.60,
        h: 0.60,
        fontSize: 13,
        bold: true,
        color: C.AMBER,
        align: "center",
        valign: "middle",
      });
    },
    sideBody: "選んだディスク自体は100%正常に取れているため、エラーは何も出ません。「PC 1台＝ディスク1本」と思い込んだまま撤収します。",
    notes: "第4話のステップ2。選んだ1台目の取得と検証は完璧に終わり、デキ太は現場から撤収しました。",
  });

  // Slide 22: 4-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    stepIdx: 3,
    stepTotal: 5,
    img: "ep4a_2",
    flip: false,
    tag: "翌日 ／ 解析室",
    tagW: 2.05,
    bub: { cx: 0.78, cy: 0.25, rx: 0.19, ry: 0.21, tx: 0.56, ty: 0.30 },
    say: "あれ…\nD ドライブが\n無い！？",
    sideTag: "解析室での異変",
    sideTitle: "イメージを開いても C: だけ。\n業務データの D: が見当たらない",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addText(s, "解析ツールで開いた中身（PhysicalDrive0.E01）", {
        x: x + 0.18,
        y: y + 0.16,
        w: w - 0.36,
        h: 0.36,
        fontSize: 12.5,
        bold: true,
        color: C.NAVY,
      });
      addBox(pres, s, x + 0.20, y + 0.64, w - 0.40, 0.86, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addText(s, "💽 C: ドライブ (256 GB)\n　 Windows とプログラムのみ", {
        x: x + 0.34,
        y: y + 0.68,
        w: w - 0.68,
        h: 0.78,
        fontSize: 13.5,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.20, y + 1.68, w - 0.40, 1.06, { fill: C.RED_BG, line: C.RED, lineWidth: 2, radius: 0.08 });
      addText(s, "❓ D: ドライブ（業務データ保存先）\n　 このイメージの中には存在しない！", {
        x: x + 0.34,
        y: y + 1.72,
        w: w - 0.68,
        h: 0.98,
        fontSize: 13.5,
        bold: true,
        color: C.RED,
        valign: "middle",
      });
    },
    sideBody: "CドライブとDドライブが「1台の分割パーティション」ではなく、「物理的に別の2台目のディスク」だったことに翌日ようやく気付きます。",
    notes: "第4話のステップ3。翌日、解析室で開くとOSだけのCドライブしかなく、データ用のDドライブがありません。",
  });

  // Slide 23: 4-4
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    stepIdx: 4,
    stepTotal: 5,
    img: "ep4a_3_laptop",
    tag: "現場に置いてきたノート PC の内部",
    tagW: 3.55,
    sfx: { x: 0.25, y: 0.56, w: 2.2, h: 0.75, text: "2 台目！？", color: C.RED, size: 30, rot: -8 },
    sideTag: "裏で起きていたこと",
    sideTagW: 2.25,
    sideTitle: "ノート PC 内部に SSD が 2 本！\n2 行目のディスク 1 を現場に置き去り",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "1E293B", line: "475569", radius: 0.10 });
      addText(s, "対象ノート PC の内部構成（4-1 の一覧と対応）", { x: x + 0.18, y: y + 0.14, w: w - 0.36, h: 0.34, fontSize: 12.2, bold: true, color: "CBD5E1" });
      addBox(pres, s, x + 0.20, y + 0.56, w - 0.40, 0.96, { fill: "334155", line: "60A5FA", lineWidth: 1.5, radius: 0.08 });
      addText(s, "スロット 1（青）：内蔵 NVMe SSD [256 GB] ＝ C:\n→ PhysicalDrive0（1 行目・取得済み）", {
        x: x + 0.32,
        y: y + 0.60,
        w: w - 0.64,
        h: 0.88,
        fontSize: 12.2,
        bold: true,
        color: C.WHITE,
        valign: "middle",
      });
      addBox(pres, s, x + 0.20, y + 1.70, w - 0.40, 1.08, { fill: C.RED_BG, line: C.RED, lineWidth: 2.5, radius: 0.08 });
      addText(s, "スロット 2（赤）：内蔵 SATA SSD [1000 GB] ＝ D:\n→ PhysicalDrive1（2 行目・取らずに撤収！）", {
        x: x + 0.32,
        y: y + 1.74,
        w: w - 0.64,
        h: 1.00,
        fontSize: 12.5,
        bold: true,
        color: C.RED,
        valign: "middle",
      });
    },
    sideBody: "近年の業務ノートPCやデスクトップでは「OS用 256GB SSD ＋ データ用 1000GB SSD/HDD」の2台構成が珍しくありません。",
    notes: "第4話のステップ4。現場のノートPC内部にはスロットが2つあり、4-1の一覧の2行目にあった PhysicalDrive1（1000GB＝Dドライブ）が2台目の内蔵ディスクでした。",
  });

  // Slide 24: 4-5 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    stepIdx: 5,
    stepTotal: 5,
    flip: false,
    tag: "現場からは既に撤収済み…",
    tagW: 3.0,
    say: "もう 1 台\n入ってたの！？",
    impacts: [
      ["発覚の時期", "翌日以降（解析を始めた時）"],
      ["起きた被害", "PhysicalDrive1（D:）を取り逃し"],
      ["取り直し", "現場撤収後は極めて困難"],
    ],
    trapHeadline: "保全用 SSD も並ぶ一覧では、内蔵ディスクの台数を見誤る",
    trapDetail: "容量だけの一覧では、2 行目の PhysicalDrive1 [1000 GB] が内蔵か外付けか見分けられず、\n「1 行目の PhysicalDrive0 を取ったから終わり」と思い込んで本命の D: ドライブを置き去りにしてしまいます。",
    notes: "第4話の落とし穴まとめ。現場を引き上げた後では2台目の PhysicalDrive1 の再取得は困難です。",
  });

  // Slide 25: 4-解決（成功は簡単に 1枚！ 4-1と同じ4台が S-Imager でどう見えるかを完全整合で表示！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 4,
    epTitle: EP4_DISK_TITLE,
    oneAction: "オレンジ色の「S-Imager」印と「接続方式」を見て、残りの内蔵ディスクを数えて取る",
    img: "ep4b_4",
    imgOverlayBadge: "実行元と接続方式が一目瞭然！",
    imgOverlayBadgeW: 3.20,
    dekitaSay: "「実行元印と接続方式が出るから、\n　内蔵の Drive 0・1 が一目で分かる！」",
    caveatPill: "△ 1回1台（自動では止めない）",
    caveatW: 2.95,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      // S-Imager ヘッダーバー（4-1と全く同じ4台のディスク構成での「1. 取得元選択」画面）
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.36, fill: { color: "0F2942" }, line: { color: "0F2942", width: 0 } });
      if (fs.existsSync(APP_ICON)) {
        s.addImage({ path: APP_ICON, x: x + 0.12, y: y + 0.05, w: 0.26, h: 0.26, altText: "S-Imager のアイコン" });
      }
      addText(s, "S-Imager  ｜  物理保全  ›  1. 取得元選択（同じ 3 台を接続したときの表示）", {
        x: x + 0.44,
        y,
        w: w - 0.56,
        h: 0.36,
        fontSize: 11.2,
        bold: true,
        color: C.WHITE,
        valign: "middle",
      });

      const hCell = (t) => ({
        text: t,
        options: { bold: true, fontSize: 10, color: C.NAVY, fill: { color: "E2E8F0" }, align: "center", valign: "middle" },
      });
      const cCell = (t, opt = {}) => ({
        text: t,
        options: Object.assign({ fontSize: 10, color: C.INK, valign: "middle", fill: { color: C.WHITE } }, opt),
      });

      const diskRows = [
        [hCell("Drive"), hCell("実行元"), hCell("モデル / ボリューム"), hCell("容量"), hCell("接続方式"), hCell("現場での見分け")],
        [
          cCell("0", { bold: true, align: "center", fill: { color: C.BLUE_BG } }),
          cCell("—", { align: "center", color: C.MUTED, fill: { color: C.BLUE_BG } }),
          cCell("内蔵 NVMe SSD (C: OS)", { bold: true, fill: { color: C.BLUE_BG } }),
          cCell("256 GB", { bold: true, align: "right", fill: { color: C.BLUE_BG } }),
          cCell("NVMe", { bold: true, align: "center", color: C.BLUE, fill: { color: C.BLUE_BG } }),
          cCell("★ 内蔵 1 台目（取得）", { bold: true, color: C.BLUE, fill: { color: C.BLUE_BG } }),
        ],
        [
          cCell("1", { bold: true, align: "center", fill: { color: C.GREEN_BG } }),
          cCell("—", { align: "center", color: C.MUTED, fill: { color: C.GREEN_BG } }),
          cCell("内蔵 SATA SSD (D: データ)", { bold: true, fill: { color: C.GREEN_BG } }),
          cCell("1000 GB", { bold: true, align: "right", fill: { color: C.GREEN_BG } }),
          cCell("SATA", { bold: true, align: "center", color: C.GREEN, fill: { color: C.GREEN_BG } }),
          cCell("★ 内蔵 2 台目（取得対象！）", { bold: true, color: C.GREEN, fill: { color: C.GREEN_BG } }),
        ],
        [
          cCell("2", { bold: true, align: "center", color: C.MUTED, fill: { color: "FFFBEB" } }),
          cCell("S-Imager", { bold: true, align: "center", color: "9A3412", fill: { color: "FED7AA" } }),
          cCell("保全用 SSD (E:)", { color: C.MUTED, fill: { color: "FFFBEB" } }),
          cCell("2000 GB", { align: "right", color: C.MUTED, fill: { color: "FFFBEB" } }),
          cCell("USB", { align: "center", color: C.AMBER, bold: true, fill: { color: "FFFBEB" } }),
          cCell("実行元（選択不可）", { bold: true, color: C.AMBER, fill: { color: "FFFBEB" } }),
        ],
      ];

      s.addTable(diskRows, {
        x: x + 0.10,
        y: y + 0.42,
        w: w - 0.20,
        colW: [0.58, 0.86, 2.10, 0.86, 0.74, w - 0.20 - 5.14],
        rowH: [0.28, 0.31, 0.31, 0.31],
        fontFace: FONT,
        border: { type: "solid", pt: 0.6, color: "CBD5E1" },
        margin: [0.01, 0.05, 0.01, 0.05],
        lang: "ja-JP",
      });

      addBox(pres, s, x + 0.10, y + 1.78, w - 0.20, 0.52, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.06 });
      addText(s, "↑ 保全用 SSD（Drive 2）に「S-Imager」印、接続方式も出るので、\n内蔵 2 台（Drive 0・1）が一目で分かる！", {
        x: x + 0.18,
        y: y + 1.78,
        w: w - 0.36,
        h: 0.52,
        fontSize: 10.6,
        bold: true,
        color: C.AMBER,
        valign: "middle",
      });
    },
    points: [
      ["list", C.AMBER, "開始前に内蔵台数を確認", "物理保全は 1 回 1 台。保全用 SSD を除いた内蔵 Drive 0 と Drive 1 を順番に取得"],
      ["mouse", C.BLUE, "全自動なら S-One Imager", "別ツール S-One Imager なら「ボタン 1 つ」で全内蔵ディスク（Drive 0・1）をまとめて取得"],
    ],
    notes: "4-1と同じ3台（Drive0: 256GB、Drive1: 1000GB、Drive2: 2000GB の保全用SSD。S-Imager もここに入れて実行）をS-Imagerで見ると、実行元の Drive2 にはオレンジ色で『S-Imager』の印が付いて選択不可になり、さらに接続方式（NVMe / SATA / USB）が並ぶため、内蔵ディスクが Drive0 と Drive1 の2台あることに一目で気付けます。全内蔵ディスクをボタン1つでまとめて取るなら S-One Imager を使います。",
  });

  // =========================================================================
  // Slide 26: 第2部 扉（第5話〜第7話）
  // =========================================================================
  no++;
  buildPartDividerSlide(
    pres,
    no,
    TOTAL,
    "PART 2（第5話〜第8話）",
    "電源オフや専門知識の壁で詰む「ライブ保全の落とし穴」",
    "シャットダウンした瞬間に消える暗号鍵、難解なコマンド、USB変換チップが隠す個体番号、手で写した機器情報。現場を離れると取り直せない4つの壁。",
    [
      {
        no: "第 5 話",
        icon: "key",
        col: C.PURPLE,
        title: "回復キーが取れておらず、\n取ったのに読めない",
        desc: "物理ディスクを取った後、いつもの情報取得コマンドで回復キーも取ったつもりで電源オフ。持ち帰ると回復キーは取れていなかった。",
      },
      {
        no: "第 6 話",
        icon: "ring",
        col: C.RED,
        title: "慣れない ddrescue で\nI/O を誤り証拠を上書き",
        desc: "不良セクタ媒体を救出しようと慣れない ddrescue を実行。しかし入力と出力（I/O）を逆に打ち、救出どころか空データで証拠を上書き破壊。",
      },
      {
        no: "第 7 話",
        icon: "usb",
        col: C.GREEN_BRIGHT,
        title: "PC の接続履歴と照合不可\nUSB の同一性が立証不能",
        desc: "対象 PC のレジストリ解析で深夜の USB 接続履歴を発見！しかし現場の保全ログはシリアル 0000 で、返却した USB と同一か立証できない。",
      },
      {
        no: "第 8 話",
        icon: "pen",
        col: C.BLUE,
        title: "機器情報を手で写したら\n機器名が UNTICOM に",
        desc: "保全の後、本体のラベルを見て機器保全メモに手書きで転記。1 週間後、機器名が UNTICOM（正しくは UNITCOM）と発覚。PC は返却済み。",
      },
    ],
    C.AMBER_BRIGHT
  );

  // =========================================================================
  // 第5話：BitLocker とメモリの落とし穴（失敗5枚＋成功1枚）
  // =========================================================================
  const EP5_BITLOCKER_TITLE = "回復キーはいつものコマンドで取ってあります";

  // Slide 27: 5-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    stepIdx: 1,
    stepTotal: 5,
    img: "ep1a_1",
    tag: "午後 4 時 ／ 稼働中 PC の物理取得完了",
    tagW: 4.05,
    bub: { cx: 0.81, cy: 0.34, rx: 0.16, ry: 0.22, tx: 0.46, ty: 0.30 },
    say: "とりあえず\nディスクは\n取れた！",
    sfx: { x: 0.18, y: 0.81, w: 1.6, h: 0.65, text: "ピッ！", color: C.GREEN_BRIGHT, size: 26, rot: -6 },
    sideTag: "まずはイメージ",
    sideTagW: 2.05,
    sideTitle: "BitLocker の PC。まずは\n物理ディスク 512 GB を取得完了！",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.22, y + 0.28, w - 0.44, 1.04, { fill: "F1F5F9", line: "94A3B8", radius: 0.08 });
      addText(s, "PhysicalDrive0.E01（物理セクタそのまま）\n9F A3 4C 81 E7 02 B4 5D ...（全面が暗号文）", {
        x: x + 0.34,
        y: y + 0.32,
        w: w - 0.68,
        h: 0.96,
        fontSize: 12.5,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.22, y + 1.54, w - 0.44, 1.16, { fill: C.AMBER_BG, line: C.AMBER_LINE, lineWidth: 1.5, radius: 0.08 });
      addText(s, "回復キーは、この後いつもの\n情報取得コマンドで取れば OK", {
        x: x + 0.34,
        y: y + 1.58,
        w: w - 0.68,
        h: 1.08,
        fontSize: 13.5,
        bold: true,
        color: C.AMBER,
        valign: "middle",
      });
    },
    sideBody: "物理ディスク取得は「暗号化されたセクタを暗号化されたまま」コピーします。鍵がなければ誰にも開けません。",
    notes: "第5話のステップ1。稼働中のPCがBitLockerで暗号化されていました。デキ太は現場の手順どおり、まず物理ディスク全体のイメージを取りました。イメージの中身は暗号化されたままで、回復キーはこの後いつもの情報取得コマンドで取るつもりです。",
  });

  // Slide 28: 5-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    stepIdx: 2,
    stepTotal: 5,
    img: "ep1a_0",
    tag: "続けて ／ いつもの情報取得",
    tagW: 3.05,
    bub: { cx: 0.75, cy: 0.36, rx: 0.21, ry: 0.23, tx: 0.50, ty: 0.34 },
    say: "いつものコマンドで\n回復キーも取った！\n撤収っと",
    sideTag: "回復キーは取ったつもり",
    sideTagW: 2.55,
    sideTitle: "イメージの後、いつもの\n情報取得コマンドで回復キーも取得",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.20, y + 0.16, w - 0.40, 1.12, { fill: C.PURPLE_BG, line: C.PURPLE, radius: 0.08 });
      addIconBadge(pres, s, "lock", x + 0.34, y + 0.44, 0.56, C.PURPLE);
      addText(s, "いつもの情報取得バッチを\nダブルクリックで実行", {
        x: x + 1.04,
        y: y + 0.20,
        w: w - 1.34,
        h: 1.04,
        fontSize: 12.2,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.20, y + 1.44, w - 0.40, 1.34, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "結果は info.txt に保存\n画面は一瞬で閉じて「完了」\n→ 回復キーも取れたはず\n※ 中身はその場で開いていない", {
        x: x + 0.32,
        y: y + 1.48,
        w: w - 0.64,
        h: 1.26,
        fontSize: 11.8,
        bold: true,
        color: C.INK,
        valign: "middle",
      });
    },
    sideBody: "BitLocker への備えは分かっている。いつもの手順で回復キーも取ったつもりなので、電源を切る前に他に何を取るかはもう考えません。",
    notes: "第5話のステップ2。イメージを取り終えた後、デキ太はいつもの情報取得バッチを実行し、回復キーも取れたと思い込みます。結果のファイルはその場で開いていません。",
  });

  // Slide 29: 5-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    stepIdx: 3,
    stepTotal: 5,
    img: "ep1a_2",
    tag: "取り終えて、PC の電源を切る",
    tagW: 3.15,
    sfx: { x: 0.54, y: 0.10, w: 2.4, h: 0.75, text: "プツン…", color: C.RED, size: 30, rot: -6 },
    sideTag: "決定的な瞬間",
    sideTitle: "シャットダウンした瞬間に、\nメモリ上の暗号鍵がすべて消滅！",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "0F172A", line: C.RED, lineWidth: 2, radius: 0.10 });
      addPill(pres, s, x + 0.22, y + 0.20, 2.35, 0.38, "電源 OFF ＝ RAM 揮発", C.RED, C.WHITE, 12);
      const lost = [
        ["key", C.AMBER_BRIGHT, "BitLocker ディスク鍵 (FVEK) → 消滅"],
        ["chip", C.PURPLE, "WeChat 等のアプリ DB 復号鍵 → 消滅"],
        ["lock", C.RED, "Windows 復号済みアクセス状態 → 終了"],
      ];
      lost.forEach(([ic, col, txt], idx) => {
        const ly = y + 0.78 + idx * 0.68;
        addBox(pres, s, x + 0.20, ly, w - 0.40, 0.54, { fill: "1E293B", line: "475569", radius: 0.06 });
        addIconBadge(pres, s, ic, x + 0.30, ly + 0.08, 0.38, col);
        addText(s, txt, { x: x + 0.78, y: ly, w: w - 1.04, h: 0.54, fontSize: 12, bold: true, color: "FCA5A5", valign: "middle" });
      });
    },
    sideBody: "物理メモリ（RAM）は電気で記憶を保つ揮発性メモリです。電源を切った時点で、鍵を取り戻す手段は失われます。",
    notes: "第5話のステップ3。取り終えて電源を切った瞬間、物理メモリに入っていたBitLockerの鍵やアプリの復号鍵はすべて消えます。",
  });

  // Slide 30: 5-4
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    stepIdx: 4,
    stepTotal: 5,
    img: "ep1a_3",
    flip: true,
    tag: "翌日 ／ 解析室",
    tagW: 2.05,
    bub: { cx: 0.26, cy: 0.39, rx: 0.18, ry: 0.23, tx: 0.46, ty: 0.36 },
    say: "回復キーが…\n取れてない！？",
    sideTag: "回復キーが無い",
    sideTitle: "info.txt を開くと、回復キーの行は\n「アクセスが拒否されました」",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED, lineWidth: 1.5, radius: 0.10 });
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.42, fill: { color: C.RED }, line: { color: C.RED, width: 0 } });
      addText(s, "info.txt — いつもの情報取得の結果", { x: x + 0.15, y, w: w - 0.3, h: 0.42, fontSize: 12.5, bold: true, color: C.WHITE, valign: "middle" });
      addBox(pres, s, x + 0.22, y + 0.64, w - 0.44, 1.10, { fill: C.RED_BG, line: C.RED_LINE, radius: 0.08 });
      addText(s, "> manage-bde -protectors -get C:\n⚠ アクセスが拒否されました\n（管理者で実行していなかった）", {
        x: x + 0.32,
        y: y + 0.68,
        w: w - 0.64,
        h: 1.02,
        fontSize: 11.5,
        bold: true,
        color: C.RED_DARK,
        valign: "middle",
      });
      addText(s, "✕ 回復パスワード：取れていなかった\n✕ メモリイメージ：未取得（電源オフで消滅）\n✕ 復号済みイメージ：未取得", {
        x: x + 0.26,
        y: y + 1.90,
        w: w - 0.52,
        h: 0.95,
        fontSize: 12.5,
        bold: true,
        color: C.INK,
      });
    },
    sideBody: "バッチは最後まで走って「完了」に見えても、回復キーの行だけ失敗していることがあります。回復キーが無ければ何百GBのイメージも開けません。",
    notes: "第5話のステップ4。翌日、解析室でイメージを開くと BitLocker のまま読めません。info.txt を開くと、回復キーを出すはずの行は権限不足のエラーで、回復キーは取れていませんでした。",
  });

  // Slide 31: 5-5 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    stepIdx: 5,
    stepTotal: 5,
    flip: false,
    tag: "回復キーは取れていなかった…",
    tagW: 3.25,
    say: "取れたつもりで\n電源を切って\nしまった…",
    impacts: [
      ["発覚の時期", "持ち帰って\n解析室で開いた時"],
      ["起きた被害", "イメージ全面が解読不能"],
      ["取り直し", "不可\n（電源断で鍵が消滅）"],
    ],
    trapHeadline: "回復キーは「取ったつもり」でも、確かめなければ取れていないことがある",
    trapDetail: "いつもの情報取得コマンドは完了したように見えても、権限不足などで回復キーの行だけ失敗していることがあります。\n確かめないまま電源を切ると、メモリ上の鍵も復号済みデータも二度と取れません。",
    notes: "第5話の落とし穴まとめ。回復キーが取れたかをその場で確かめずに電源を切ったため、メモリの鍵も復号済みボリュームも取り直せません。",
  });

  // Slide 32: 5-解決（成功は簡単に 1枚！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 5,
    epTitle: EP5_BITLOCKER_TITLE,
    oneAction: "電源を切る前に S-Imager で開始するだけ（決まった順番で 1 回で全部取る）",
    img: "ep1b_3",
    imgOverlayBadge: "分かれ道なしの 1 本道！",
    dekitaSay: "「回復キーが取れたかその場で分かって、\n　中身まで見られる！」",
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      addText(s, "どの場合でも迷わない「自動連続取得の 1 本道」：", {
        x: x + 0.20,
        y: y + 0.14,
        w: w - 0.40,
        h: 0.34,
        fontSize: 13.5,
        bold: true,
        color: C.NAVY,
      });
      const steps = [
        ["1 メモリ (.mem)", "BitLocker・WeChat等の\nRAM上の鍵を最優先確保", C.PURPLE],
        ["2 回復キー・鍵照合", "回復キーとFVEKを抽出し\n実際に開けるかその場で照合", C.AMBER],
        ["3 復号済み領域", "鍵のないボリューム\nは平文で先に取得", C.GREEN_BRIGHT],
        ["4 ディスク原本", "暗号化されたままの\n原本を取得\n（鍵のない部分は\n既定で省く）", C.BLUE],
      ];
      const sw = (w - 0.66) / 4;
      steps.forEach(([ttl, sub, col], i) => {
        const sx = x + 0.18 + i * (sw + 0.10);
        addBox(pres, s, sx, y + 0.58, sw, 1.72, { fill: C.WHITE, line: col, lineWidth: 2, radius: 0.10 });
        addPill(pres, s, sx + 0.10, y + 0.70, sw - 0.20, 0.38, ttl, col, C.WHITE, 11.5);
        addText(s, sub, { x: sx + 0.08, y: y + 1.20, w: sw - 0.16, h: 0.98, fontSize: 11.5, bold: true, color: C.INK, align: "center", valign: "middle" });
      });
    },
    points: [
      ["lock", C.PURPLE, "取れたつもりにならない", "回復キーは実際に開けるかをその場で照合。稼働中のシステムディスクはメモリも既定で取得"],
      ["key", C.AMBER, "鍵は別ファイルで安全保管", "回復キーと確認済み FVEK（.fvek）は通常ログに混ぜず専用ファイルに保存"],
      ["folderOpen", C.GREEN_BRIGHT, "保全後すぐ中身を確認", "取得結果の「中身を確認」で、BitLocker も鍵で復号してその場でファイルを表示"],
    ],
    notes: "S-Imager はディスク上の印で BitLocker を自動検知し、①メモリ → ②回復キーとFVEK照合 → ③鍵で開けると確かめられないボリュームは復号済みで → ④ディスク（暗号化のまま）を、どの場合も同じ順番で1回の実行で連続取得します。回復キーは実際にボリュームを開けるかをその場で照合するので、「取れたつもり」のまま電源を切ることはありません。保全が終わったら、取得結果の「中身を確認」を押すだけで、BitLocker で暗号化されたままのイメージも鍵で復号して中のファイルをその場で確認できます。FTK Imager で読めずに困ることはありません。",
  });

  // =========================================================================
  // 第6話：障害媒体と慣れない ddrescue の I/O 誤爆（失敗4枚＋成功1枚）
  // =========================================================================
  const EP6_RESCUE_TITLE = "エラーで止まった！ ddrescue で救出しておきます";

  // Slide 33: 6-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 6,
    epTitle: EP6_RESCUE_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep5b_2",
    tag: "劣化 HDD・断線しかけた SD カードの保全中",
    tagW: 4.10,
    bub: { cx: 0.76, cy: 0.32, rx: 0.195, ry: 0.22, tx: 0.50, ty: 0.32 },
    say: "エラーで止まった！\nよし、ddrescue で\n救出してみよう！",
    saySize: 17,
    sideTag: "不良セクタ・瞬断に遭遇",
    sideTagW: 2.35,
    sideTitle: "不良セクタや SD カード断線で停止。\n聞きかじった ddrescue に挑戦",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED_LINE, radius: 0.10 });
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.42, fill: { color: C.RED }, line: { color: C.RED, width: 0 } });
      addText(s, "Read Error / Disconnected — Aborted", { x: x + 0.15, y, w: w - 0.3, h: 0.42, fontSize: 12.2, bold: true, color: C.WHITE, valign: "middle" });
      addText(s, "✕ Sector 14,829,312 : 巡回冗長検査 (CRC) エラー\n✕ SD カードの接触不良・内部断線で瞬断し途中停止", {
        x: x + 0.22,
        y: y + 0.64,
        w: w - 0.44,
        h: 0.86,
        fontSize: 12.8,
        bold: true,
        color: C.RED_DARK,
      });
      addBox(pres, s, x + 0.22, y + 1.66, w - 0.44, 1.08, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "デキ太の判断：\n「不良セクタがあるときは Linux の ddrescue コマンドで救出するって聞いたぞ。やってみよう！」", {
        x: x + 0.32,
        y: y + 1.70,
        w: w - 0.64,
        h: 1.00,
        fontSize: 12.2,
        bold: true,
        color: C.INK,
        valign: "middle",
      });
    },
    sideBody: "通常の取得ツールが不良セクタで止まったとき、普段コマンドに慣れていない担当者がネットで調べながら ddrescue を起動します。",
    notes: "第6話のステップ1。劣化したディスクの保全中に読み取りエラーで止まり、デキ太は聞きかじった ddrescue コマンドでの救出を試みます。",
  });

  // Slide 34: 6-2（手が2本に修正済みの ep3b_3_fixed を使用！）
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 6,
    epTitle: EP6_RESCUE_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep3b_3_fixed",
    tag: "慣れない黒い画面でコマンドを入力",
    tagW: 3.55,
    bub: { cx: 0.24, cy: 0.34, rx: 0.205, ry: 0.23, tx: 0.49, ty: 0.34 },
    say: "入力と出力の順番…\nsdb から sdc で\n合ってるよな…実行！",
    saySize: 17,
    sideTag: "I/O（入出力）の取り違え",
    sideTagW: 2.35,
    sideTitle: "慣れない位置引数と /dev/sdX で、\n入力（I）と出力（O）を逆に指定！",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.TERM_BG, line: C.RED, lineWidth: 1.75, radius: 0.10 });
      addText(s, "Terminal — GNU ddrescue [入力] [出力]", { x: x + 0.16, y: y + 0.10, w: w - 0.32, h: 0.28, fontSize: 11.2, bold: true, color: "94A3B8" });
      addText(
        s,
        [
          {
            text: "$ ddrescue -f /dev/sdb /dev/sdc rescue.map\n\n",
            options: { fontFace: MONO, fontSize: 12.2, color: "FDE047", bold: true },
          },
          {
            text: "第1引数 (In) : /dev/sdb ＝ 空の保存先！\n",
            options: { fontFace: FONT, fontSize: 12.2, color: "93C5FD", bold: true },
          },
          {
            text: "第2引数 (Out): /dev/sdc ＝ 証拠 HDD！\n\n",
            options: { fontFace: FONT, fontSize: 12.2, color: "FCA5A5", bold: true },
          },
          {
            text: "⚠ 確認なし！ Enter で即、逆方向にコピー開始",
            options: { fontFace: FONT, fontSize: 11.8, color: "F87171", bold: true },
          },
        ],
        { x: x + 0.18, y: y + 0.48, w: w - 0.36, h: 2.34 }
      );
    },
    sideBody: "SDカードの瞬断・再接続やLinux起動では sdb / sdc の番号も変わりやすく、位置引数（入力・出力）を不慣れなまま打つと簡単に入れ替わります。",
    notes: "第6話のステップ2。慣れないコマンド操作で /dev/sdb（空の保存用ディスク）と /dev/sdc（証拠ディスク）の入力・出力（I/O）を逆に指定して実行してしまいました。",
  });

  // Slide 35: 6-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 6,
    epTitle: EP6_RESCUE_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep5a_2",
    tag: "画面上はエラーゼロで高速進行…",
    tagW: 3.30,
    bub: { cx: 0.25, cy: 0.36, rx: 0.195, ry: 0.22, tx: 0.48, ty: 0.36 },
    say: "おおっ、エラー 0 で\nどんどん進むぞ！\nさすが ddrescue！",
    saySize: 17.5,
    sfx: { x: 0.56, y: 0.80, w: 2.8, h: 0.72, text: "ザーッ…全消去中！", color: C.RED, size: 24, rot: -6 },
    sideTag: "裏で起きている悲劇",
    sideTagW: 2.25,
    sideTitle: "救出（Rescue）なんかしていない！\n空データで証拠を猛烈に上書き中",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED_LINE, radius: 0.10 });
      addBox(pres, s, x + 0.18, y + 0.18, w - 0.36, 0.78, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addText(s, "入力 (/dev/sdb)：新品の空ディスク（00 00…）\n→ 不良セクタゼロなので「エラーなし・高速」で進行！", {
        x: x + 0.28,
        y: y + 0.20,
        w: w - 0.56,
        h: 0.74,
        fontSize: 11.4,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addText(s, "▼  救出とは真逆の方向へ丸ごと書き込み！", {
        x: x + 0.2,
        y: y + 1.02,
        w: w - 0.4,
        h: 0.32,
        fontSize: 12.2,
        bold: true,
        color: C.RED,
        align: "center",
      });
      addBox(pres, s, x + 0.18, y + 1.40, w - 0.36, 1.36, { fill: C.RED_BG, line: C.RED, lineWidth: 2, radius: 0.08 });
      addText(s, "出力 (/dev/sdc)：救出したかった証拠 HDD！\n残っていた 99% の正常な証拠データの上に、\n空っぽのゼロデータを次々と上書きして破壊！", {
        x: x + 0.28,
        y: y + 1.44,
        w: w - 0.56,
        h: 1.28,
        fontSize: 12.2,
        bold: true,
        color: C.RED_DARK,
        valign: "middle",
      });
    },
    sideBody: "入力側が空の新品ディスクなので読み取りエラーは1つも出ず、「rescued: 100%」と表示されるため完了するまで誤爆に気付けません。",
    notes: "第6話のステップ3。入力側にした新品の保存用ディスクには不良セクタがないため、画面上はエラーゼロで100%進みますが、実際には証拠HDDをゼロデータで塗りつぶしています。",
  });

  // Slide 36: 6-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 6,
    epTitle: EP6_RESCUE_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: true,
    tag: "完了後、ディスクの中身を開くと両方とも空っぽ…",
    tagW: 4.55,
    say: "I/O を逆に打って\n救出どころか\n証拠を消した！？",
    impacts: [
      ["発覚の時期", "完了後に中身を確認した時"],
      ["起きた被害", "空ディスクで証拠を上書き消滅"],
      ["取り直し", "不可（99%の正常領域まで喪失）"],
    ],
    trapHeadline: "慣れないコマンドの I/O（入出力）取り違えは、救出ではなく証拠破壊になる",
    trapDetail: "ddrescue は「第1引数＝入力、第2引数＝出力」を逆に書いてもそのまま走り、空の保存先データで証拠媒体を塗りつぶします。\n不良セクタで焦る現場ほど、普段使い慣れないコマンドでのデバイス直接指定は致命的な I/O 誤爆を招きます。",
    notes: "第6話の落とし穴まとめ。慣れない ddrescue で入力と出力（I/O）を取り違えた結果、救出するどころか残っていた99%の証拠データまで空データで上書き消滅させてしまいました。",
  });

  // Slide 37: 6-解決（成功は簡単に 1枚！ I/O逆書き防止 ＋ SDカード断線・瞬断対応！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 6,
    epTitle: EP6_RESCUE_TITLE,
    oneAction: "コマンド不要。「レスキュー保全」で取得元を選び、保存先ファイル名を付けるだけ",
    img: "ep5b_1",
    imgOverlayBadge: "I/O 誤爆ゼロ＋SD断線にも対応！",
    imgOverlayBadgeW: 3.18,
    dekitaSay: "「I/O 逆書きの心配ゼロ！ 断線しかけた\n　SD カードも自動で待って再開できる！」",
    caveatPill: "※再接続時はUSBライトブロッカー併用",
    caveatW: 3.25,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      // 左半分：実際のレスキュー保全「救出設定（SDカードの瞬断など）」画面
      const shot = await renderScreenshot("4_rescue.png", w * 0.47, h - 0.44, {
        left: 650,
        top: 486,
        width: 608,
        height: 382,
      });
      addBox(pres, s, x + 0.10, y + 0.12, w * 0.48, h - 0.24, { fill: C.WHITE, line: C.BLUE_LINE, radius: 0.08 });
      addText(s, "実際の救出設定（SD カードの断線・瞬断対応）", {
        x: x + 0.18,
        y: y + 0.16,
        w: w * 0.45,
        h: 0.26,
        fontSize: 10.8,
        bold: true,
        color: C.BLUE,
      });
      s.addImage({ data: shot, x: x + 0.14, y: y + 0.44, w: w * 0.48 - 0.08, h: h - 0.62 });

      // 右半分：SDカードの断線・瞬断時の自動再開フロー
      const dx = x + w * 0.51;
      const dw = w * 0.47;
      addText(s, "SD カードの断線・瞬断が起きたときの自動動作：", {
        x: dx,
        y: y + 0.14,
        w: dw,
        h: 0.28,
        fontSize: 11,
        bold: true,
        color: C.NAVY,
      });
      const sdSteps = [
        ["1 切断を検知して待機", "以降の正常領域を不良セクタ扱いせず、再接続を自動待機", C.BLUE, C.BLUE_BG],
        ["2 同じ媒体か照合し再開", "番号が変わっても識別情報・取得済み領域を照合し誤爆防止", C.GREEN, C.GREEN_BG],
        ["3 切れる箇所は後回し", "同じ位置で繰り返し切断される範囲は飛ばして残りを回収", C.AMBER, C.AMBER_BG],
      ];
      sdSteps.forEach(([ttl, sub, col, bg], idx) => {
        const sy = y + 0.46 + idx * 0.66;
        addBox(pres, s, dx, sy, dw, 0.58, { fill: bg, line: col, lineWidth: 1.25, radius: 0.07 });
        addPill(pres, s, dx + 0.08, sy + 0.05, 1.56, 0.22, ttl, col, C.WHITE, 9.5);
        addText(s, sub, { x: dx + 0.10, y: sy + 0.28, w: dw - 0.18, h: 0.28, fontSize: 9.8, bold: true, color: C.INK, valign: "middle" });
      });
    },
    points: [
      ["shield", C.BLUE, "I/O 逆書きを構造的に遮断", "取得元は常に読取専用で開き、出力はファイル指定＋物理ディスク照合で証拠への上書き不可"],
      ["ring", C.RED, "SDカードの断線・瞬断対応", "接触不良や電源瞬断で切れても、再接続後に同一媒体か照合したうえで Rescue Map から自動再開"],
    ],
    notes: "S-Imager ならコマンドは一切不要です。『レスキュー保全』タブでは取得元を常に読み取り専用で開き、出力先はファイル指定＋物理ディスク照合を行うため I/O 誤爆は起きません。さらに接触不良や内部断線で電源が一瞬切れる SD カード等に対しても、『切断時に自動で再開する』を選べば、切断箇所から後ろを誤って不良セクタ扱いせず再接続を待ち、番号が変わっても同じ媒体か識別情報と取得済みデータで再照合してから安全に続きを回収します。",
  });

  // =========================================================================
  // 第7話：対象PCのレジストリ（USB接続履歴）解析とUSBインスタンスID照合（失敗4枚＋成功1枚）
  // =========================================================================
  const EP7_USBID_TITLE = "PC の接続履歴と、保全した USB が照合できない！";

  // Slide 38: 7-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 7,
    epTitle: EP7_USBID_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep7_usb_ssd_desk",
    tag: "捜索現場 ／ 会社 PC と机の USB 媒体を保全",
    tagW: 4.45,
    bub: { cx: 0.32, cy: 0.33, rx: 0.225, ry: 0.22, tx: 0.56, ty: 0.33 },
    say: "会社 PC も USB 媒体も\nハッシュ一致で完了！\n現物は返却しよう",
    saySize: 15.8,
    sideTag: "現場での保全と返却",
    sideTagW: 2.25,
    sideTitle: "持ち出し疑惑の PC と USB を保全。\nUSB 現物はその場で返却して撤収",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.18, y + 0.20, w - 0.36, 0.84, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addIconBadge(pres, s, "desktop", x + 0.30, y + 0.36, 0.50, C.BLUE);
      addText(s, "保全①：持ち出し疑惑の「会社の PC」\n→ Office_PC.E01（MD5 / SHA-1 一致 ✓）", {
        x: x + 0.92,
        y: y + 0.22,
        w: w - 1.16,
        h: 0.80,
        fontSize: 11.4,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.18, y + 1.16, w - 0.36, 0.84, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addIconBadge(pres, s, "usb", x + 0.30, y + 1.32, 0.50, C.PURPLE);
      addText(s, "保全②：机にあった「USB 外付け SSD」\n→ Desk_USB.E01（定番ツールで取得 ✓）", {
        x: x + 0.92,
        y: y + 1.18,
        w: w - 1.16,
        h: 0.80,
        fontSize: 11.4,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.18, y + 2.14, w - 0.36, 0.64, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.08 });
      addText(s, "「ログも出たし完璧！」→ USB 現物は現場で返却", {
        x: x + 0.24,
        y: y + 2.14,
        w: w - 0.48,
        h: 0.64,
        fontSize: 11.8,
        bold: true,
        color: C.AMBER,
        align: "center",
        valign: "middle",
      });
    },
    sideBody: "現場でイメージだけ取得して媒体現物はその場で還付・返却する運用では、取得時のログが唯一の個体記録になります。",
    notes: "第7話のステップ1。情報持ち出し調査の現場で、会社のPCと机にあったUSB外付けSSDを両方保全し、USB媒体の現物はその場で返却して撤収しました。",
  });

  // Slide 39: 7-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 7,
    epTitle: EP7_USBID_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep4b_3",
    tag: "後日 ／ 解析室で会社 PC のレジストリを解析",
    tagW: 4.25,
    bub: { cx: 0.77, cy: 0.28, rx: 0.21, ry: 0.21, tx: 0.58, ty: 0.30 },
    say: "PC のレジストリから\n深夜の USB 履歴が\n出てきたぞ！",
    saySize: 15.6,
    sideTag: "レジストリ解析の発見",
    sideTagW: 2.30,
    sideTitle: "PC のレジストリに深夜の接続履歴！\n保全した USB と同じ個体か照合へ",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.TERM_BG, line: "334155", radius: 0.10 });
      addPill(pres, s, x + 0.18, y + 0.14, 3.85, 0.34, "会社 PC の SYSTEM レジストリ（USB 接続履歴）", C.BLUE, C.WHITE, 11);
      addText(
        s,
        [
          { text: "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\\n", options: { fontFace: MONO, fontSize: 11, color: "94A3B8", bold: true } },
          { text: "  VID_0BDA&PID_9210\\MSFT30012938051AA3\n\n", options: { fontFace: MONO, fontSize: 12, color: "4ADE80", bold: true } },
          { text: "・最終接続日時：事件当夜 23:42\n", options: { fontFace: FONT, fontSize: 12, color: "FDE047", bold: true } },
          { text: "・VID/PID（メーカー・製品）：0BDA / 9210\n", options: { fontFace: FONT, fontSize: 12, color: "E2E8F0", bold: true } },
          { text: "・USB 個体シリアル：MSFT30012938051AA3", options: { fontFace: FONT, fontSize: 12, color: "93C5FD", bold: true } },
        ],
        { x: x + 0.20, y: y + 0.58, w: w - 0.40, h: 2.24 }
      );
    },
    sideBody: "Windowsは過去に接続されたUSB機器の履歴を「VID / PID / USBシリアル（＝USBインスタンスID）」の形式でレジストリに記録しています。",
    notes: "第7話のステップ2。解析室で会社PCのSYSTEMレジストリ（Enum\\USB）を解析すると、事件当夜に接続されたUSB機器の履歴（VID_0BDA&PID_9210\\MSFT30012938051AA3）が見つかりました。あとは現場で保全したUSBと同じ個体か突き合わせるだけです。",
  });

  // Slide 40: 7-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 7,
    epTitle: EP7_USBID_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep5a_3",
    tag: "現場の USB 保全ログと照合すると…",
    tagW: 3.65,
    bub: { cx: 0.76, cy: 0.34, rx: 0.205, ry: 0.23, tx: 0.53, ty: 0.35 },
    say: "えっ… 保全ログの\nシリアルが 0 埋め！？\n履歴と照合できない！",
    saySize: 16.5,
    sideTag: "2 つの名札のズレ",
    sideTagW: 2.10,
    sideTitle: "定番ログは「ディスク番号」だけ！\n変換チップで 0 埋めになり番号不一致",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, 1.32, { fill: C.BLUE_BG, line: C.BLUE, lineWidth: 1.5, radius: 0.08 });
      addText(s, "① PC のレジストリ接続履歴が記録している名札（外側：USB機器）：", { x: x + 0.14, y: y + 0.08, w: w - 0.28, h: 0.28, fontSize: 10.6, bold: true, color: C.BLUE });
      addText(s, "USB\\VID_0BDA&PID_9210\\MSFT30012938051AA3\n（この「USB インスタンス ID」と照合したい！）", {
        x: x + 0.14,
        y: y + 0.40,
        w: w - 0.28,
        h: 0.82,
        fontSize: 12,
        bold: true,
        color: C.NAVY,
      });

      addBox(pres, s, x, y + 1.48, w, 1.42, { fill: C.RED_BG, line: C.RED, lineWidth: 1.75, radius: 0.08 });
      addText(s, "② 定番保全ツールのログに残っていた名札（内側：ディスク）：", { x: x + 0.14, y: y + 1.56, w: w - 0.28, h: 0.28, fontSize: 10.6, bold: true, color: C.RED });
      addText(s, "Drive Serial: 000000000000\n✕ USB 変換チップがディスクシリアルを 0 埋めに隠蔽\n✕ 外側の USB インスタンス ID はそもそも未記録！", {
        x: x + 0.14,
        y: y + 1.86,
        w: w - 0.28,
        h: 0.96,
        fontSize: 11.6,
        bold: true,
        color: C.RED_DARK,
      });
    },
    sideBody: "定番ツールは内側の「ディスクとしてのシリアル」しか記録しません。USB変換ケース等を通すとここが0埋めになり、USB側の番号が残りません。",
    notes: "第7話のステップ3。現場で取ったUSBの保全ログを開くと、定番ツールが記録するディスクシリアル欄はUSB変換チップの影響で 000000000000 になっており、レジストリに残る USB インスタンス ID は記録されていませんでした。",
  });

  // Slide 41: 7-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 7,
    epTitle: EP7_USBID_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: false,
    tag: "USB 媒体の現物はすでに返却済み…",
    tagW: 3.75,
    say: "媒体は返却済み…\n同じ USB だと\n証明できない！？",
    impacts: [
      ["発覚の時期", "PC のレジストリ履歴と照合した時"],
      ["起きた被害", "接続履歴と保全USBの同一性不明"],
      ["取り直し", "媒体返却後は二度と確認不能"],
    ],
    trapHeadline: "レジストリの接続履歴と照合するには「USB インスタンス ID」が必須",
    trapDetail: "手作業で控えるにはデバイスマネージャーを「接続別」に切り替え、親の USB 機器のプロパティ奥深くを開く必要があります。\nその手順を知らないまま現場で USB 媒体を外して返却すると、PC のレジストリ接続履歴と結びつけられなくなります。",
    notes: "第7話の落とし穴まとめ。媒体を返却した後ではデバイスマネージャーからUSBインスタンスIDを確認し直すこともできず、会社PCに接続されたUSBと同一個体であることの立証に行き詰まります。",
  });

  // Slide 42: 7-解決（成功は簡単に 1枚！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 7,
    epTitle: EP7_USBID_TITLE,
    oneAction: "何もしなくて OK。つないで普通に取るだけでレジストリ照合用の ID まで自動記録",
    img: "ep5b_3",
    imgOverlayBadge: "レジストリ履歴と 1 対 1 で照合！",
    imgOverlayBadgeW: 3.15,
    dekitaSay: "「普通に取って帰るだけで記録されるから、\n　PC の接続履歴と一発で照合！」",
    caveatPill: "※シリアル非搭載機の仮ID(&付)も自動判別",
    caveatW: 3.40,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      const bw = (w - 1.16) / 2;
      // 左：対象PCのレジストリ解析結果
      addBox(pres, s, x + 0.14, y + 0.18, bw, 1.62, { fill: C.TERM_BG, line: C.BLUE, lineWidth: 1.5, radius: 0.08 });
      addPill(pres, s, x + 0.24, y + 0.28, bw - 0.20, 0.30, "会社 PC のレジストリ（Enum\\USB）", C.BLUE, C.WHITE, 10.2);
      addText(
        s,
        [
          { text: "VID_0BDA&PID_9210\\\n", options: { fontFace: MONO, fontSize: 11, color: "FDE047", bold: true } },
          { text: "MSFT30012938051AA3\n", options: { fontFace: MONO, fontSize: 11, color: "4ADE80", bold: true } },
          { text: "（最終接続：事件当夜 23:42）", options: { fontFace: FONT, fontSize: 10.2, color: "CBD5E1", bold: true } },
        ],
        { x: x + 0.24, y: y + 0.70, w: bw - 0.20, h: 0.98 }
      );

      // 中央：一致バッジ
      addPill(pres, s, x + 0.20 + bw, y + 0.78, 0.76, 0.42, "一致 ✓", C.GREEN_BRIGHT, C.WHITE, 11.5);

      // 右：S-Imager の保全ログ
      const rx2 = x + 1.02 + bw;
      addBox(pres, s, rx2, y + 0.18, bw, 1.62, { fill: C.TERM_BG, line: C.GREEN_BRIGHT, lineWidth: 1.75, radius: 0.08 });
      addPill(pres, s, rx2 + 0.10, y + 0.28, bw - 0.20, 0.30, "S-Imager 保全ログ（自動記録）", C.GREEN_BRIGHT, C.WHITE, 10.2);
      addText(
        s,
        [
          { text: "USB インスタンスID:\n", options: { fontFace: FONT, fontSize: 10.2, color: "93C5FD", bold: true } },
          { text: "USB\\VID_0BDA&PID_9210\\\nMSFT30012938051AA3", options: { fontFace: MONO, fontSize: 10.6, color: "4ADE80", bold: true } },
        ],
        { x: rx2 + 0.12, y: y + 0.68, w: bw - 0.24, h: 1.02 }
      );

      addBox(pres, s, x + 0.14, y + 1.92, w - 0.28, 0.46, { fill: C.GREEN_BG, line: C.GREEN_LINE, radius: 0.06 });
      addText(s, "✓ 媒体を現場で返却した後でも、ログだけで対象 PC の接続履歴と確実に突き合わせ可能！", {
        x: x + 0.22,
        y: y + 1.92,
        w: w - 0.44,
        h: 0.46,
        fontSize: 11.5,
        bold: true,
        color: C.GREEN,
        align: "center",
        valign: "middle",
      });
    },
    points: [
      ["usb", C.BLUE, "接続履歴と同じ形式で記録", "USB メモリ（USBSTOR）も外付け SSD（UAS）も親 USB 機器まで自動探索して記録"],
      ["file", C.GREEN_BRIGHT, "全モードで控え漏れゼロ", "物理・論理・レスキューのすべてでログに自動出力（&付きポート仮IDも自動で注記）"],
    ],
    notes: "S-Imager なら特別な操作は何もいりません。ディスクから親のUSB機器を自動でたどり、Windowsレジストリの接続履歴（Enum\\USB等）とそのまま照合できる USB インスタンス ID・VID/PID・シリアル・接続位置を保全ログに自動記録します。シリアルを持たない安価なUSBメモリでWindowsがポート由来の仮ID（&を含む値）を付けた場合も、機器固有のシリアルではない旨をログに自動で明記します。",
  });

  // =========================================================================
  // 第8話：機器情報を手書きで写して誤記（失敗4枚＋成功1枚）
  // =========================================================================
  const EP8_PCINFO_TITLE = "機器の情報は、機器保全メモに書いておきます";
  const HAND = "Ink Free";

  const drawMemo = (pres, s, x, y, w, h, rows, opt = {}) => {
    addBox(pres, s, x, y, w, h, { fill: "FFFDF2", line: "D6C79A", lineWidth: 1.25, radius: 0.04 });
    addText(s, "機器保全メモ", { x: x + 0.14, y: y + 0.06, w: w - 0.28, h: 0.32, fontSize: 12.5, bold: true, color: C.INK });
    const rh = (h - 0.46) / rows.length;
    rows.forEach(([label, value, mark], i) => {
      const ry = y + 0.40 + i * rh;
      s.addShape(pres.shapes.LINE, { x: x + 0.14, y: ry + rh - 0.02, w: w - 0.28, h: 0, line: { color: "C9B98A", width: 0.75 } });
      addText(s, label, { x: x + 0.14, y: ry, w: 1.05, h: rh, fontSize: 10.5, bold: true, color: C.MUTED, valign: "bottom" });
      const size = opt.size || 17;
      const col = mark ? C.RED : "1E3A8A";
      addText(s, [{ text: value, options: { fontFace: HAND, fontSize: size, color: col, bold: !!mark, lang: "en-US" } }], {
        x: x + 1.18,
        y: ry - 0.02,
        w: w - 1.34,
        h: rh,
        fontSize: size,
        fontFace: HAND,
        color: col,
        valign: "bottom",
      });
    });
  };

  // 8-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 8,
    epTitle: EP8_PCINFO_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep3a_1",
    tag: "夜 9 時 ／ 保全を終えて撤収前",
    tagW: 3.25,
    bub: { cx: 0.25, cy: 0.30, rx: 0.20, ry: 0.22, tx: 0.50, ty: 0.34 },
    say: "ラベルを見て\n機器保全メモに\n書いとこう",
    sideTag: "いつもの手書きメモ",
    sideTagW: 2.25,
    sideTitle: "保全を終えて、本体裏のラベルから\nメーカー・型番・シリアルを手で転記",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.22, y + 0.16, w - 0.44, 0.98, { fill: "E5E7EB", line: "9CA3AF", radius: 0.04 });
      addText(s, "本体裏のラベル（小さな印字）", { x: x + 0.32, y: y + 0.18, w: w - 0.64, h: 0.26, fontSize: 9.5, bold: true, color: C.MUTED });
      addText(s, "UNITCOM   MODEL: LV-15FX\nS/N: B8O1-I0Z7-2S5Q", {
        x: x + 0.32,
        y: y + 0.44,
        w: w - 0.64,
        h: 0.66,
        fontSize: 12,
        fontFace: MONO,
        bold: true,
        color: C.INK,
        valign: "middle",
      });
      addText(s, "▼ 1 文字ずつ手で写す", { x: x + 0.22, y: y + 1.16, w: w - 0.44, h: 0.28, fontSize: 11, bold: true, color: C.AMBER, align: "center" });
      drawMemo(pres, s, x + 0.22, y + 1.46, w - 0.44, h - 1.62, [
        ["メーカー", "UNTICOM"],
        ["型番", "LV-15FX"],
        ["S/N", "B801-10Z7-255Q"],
      ], { size: 15 });
    },
    sideBody: "撤収前に機器の情報を紙のメモへ写すのは、いつもの手順。疲れた夜でも、小さなラベルを見ながら丁寧に書いています。",
    notes: "第8話のステップ1。夜9時、保全を終えたデキ太は、撤収前に本体裏のラベルを見てメーカー・型番・シリアル番号を機器保全メモに手書きで写しました。よく見るとメーカー名の文字が入れ替わっていますが、本人は気付いていません。",
  });

  // 8-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 8,
    epTitle: EP8_PCINFO_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep3b_3",
    tag: "MAC アドレスも転記",
    tagW: 2.45,
    bub: { cx: 0.22, cy: 0.30, rx: 0.19, ry: 0.22, tx: 0.46, ty: 0.32 },
    say: "MAC は\nipconfig で見て\n写しとこう",
    sideTag: "紛らわしい英数字",
    sideTagW: 2.15,
    sideTitle: "シリアルや MAC は 0 と O、\n1 と l、8 と B が紛らわしい",
    dangerLevel: 1,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.AMBER_LINE, radius: 0.10 });
      const pairs = [["0", "O"], ["1", "l", "I"], ["8", "B"], ["5", "S"], ["2", "Z"]];
      const pw = (w - 0.44 - 0.08 * 4) / 5;
      pairs.forEach((p, i) => {
        const px = x + 0.22 + i * (pw + 0.08);
        addBox(pres, s, px, y + 0.18, pw, 0.62, { fill: C.AMBER_BG, line: C.AMBER_LINE, radius: 0.06 });
        addText(s, p.join(" "), { x: px, y: y + 0.18, w: pw, h: 0.62, fontSize: 16, fontFace: MONO, bold: true, color: C.AMBER, align: "center", valign: "middle" });
      });
      addText(s, "ipconfig /all の画面 → 見ながら写す", { x: x + 0.22, y: y + 0.90, w: w - 0.44, h: 0.28, fontSize: 11, bold: true, color: C.MUTED });
      drawMemo(pres, s, x + 0.22, y + 1.22, w - 0.44, h - 1.38, [
        ["MAC", "3C-7l-BF-2A-0E-8l"],
        ["IP", "192.168.1.24"],
        ["記入", "21:05"],
      ], { size: 15 });
    },
    sideBody: "画面やラベルの英数字を見比べながら写すと、似た形の文字は簡単に入れ替わります。書いた本人ほど、見直しても気付きません。",
    notes: "第8話のステップ2。MAC アドレスも ipconfig の画面を見ながら手で写します。0 と O、1 と l、8 と B など、形の似た英数字は写し間違えやすく、書いた本人は見直しても気付きにくいものです。",
  });

  // 8-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 8,
    epTitle: EP8_PCINFO_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep4a_2",
    tag: "1 週間後 ／ 報告書の作成",
    tagW: 2.75,
    bub: { cx: 0.24, cy: 0.30, rx: 0.20, ry: 0.22, tx: 0.48, ty: 0.34 },
    say: "このメーカー…\n調べても\n出てこない…",
    sideTag: "報告書に転記",
    sideTagW: 1.85,
    sideTitle: "メモを見て報告書の「機器名」を入力。\nメーカー名で調べても何も出てこない",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED_LINE, radius: 0.10 });
      addBox(pres, s, x + 0.22, y + 0.18, w - 0.44, 1.02, { fill: "F1F5F9", line: "94A3B8", radius: 0.06 });
      addText(s, "報告書　機器名：UNTICOM LV-15FX\n　　　　シリアル：B801-10Z7-255Q", {
        x: x + 0.32,
        y: y + 0.20,
        w: w - 0.64,
        h: 0.98,
        fontSize: 12,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.22, y + 1.38, w - 0.44, 1.38, { fill: C.RED_BG, line: C.RED, lineWidth: 1.5, radius: 0.08 });
      addText(s, "🔍 UNTICOM → 該当なし\n上司「UNTICOM って、どこのメーカー？」\nPC は持ち主に返却済み", {
        x: x + 0.32,
        y: y + 1.42,
        w: w - 0.64,
        h: 1.30,
        fontSize: 12.5,
        bold: true,
        color: C.RED_DARK,
        valign: "middle",
      });
    },
    sideBody: "報告書はメモを正として書き写されます。メモが間違っていれば、報告書も同じように間違います。",
    notes: "第8話のステップ3。1週間後、報告書の機器名欄にメモのとおり UNTICOM と入力しました。メーカー名で調べても何も出てきません。PC はすでに持ち主に返却しています。",
  });

  // 8-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 8,
    epTitle: EP8_PCINFO_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: false,
    tag: "正しくは UNITCOM…",
    tagW: 2.45,
    say: "機器名\nUNTICOM…\nええっ！？",
    impacts: [
      ["発覚の時期", "報告書の\n決裁の直前"],
      ["起きた被害", "機器名・シリアル・MAC\nの記載が誤り"],
      ["確かめ直し", "不可\n（PC は返却済み）"],
    ],
    trapHeadline: "手で写した機器情報は、写し間違いに後から気付いても確かめ直せない",
    trapDetail: "正しくは「UNITCOM」。疲れた夜に小さなラベルの英数字を 1 文字ずつ写すと、文字の入れ替わりや 0 と O の取り違えは誰にでも起きます。\nPC を返した後では、シリアル番号も MAC アドレスも、もう一度見る手段がありません。",
    notes: "第8話の落とし穴まとめ。正しいメーカー名は UNITCOM でした。手で写したメモは文字の入れ替わりや似た文字の取り違えが起きやすく、PC を返却した後では確かめ直すことができません。",
  });

  // 8-解決
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 8,
    epTitle: EP8_PCINFO_TITLE,
    oneAction: "ラベルは写真を 1 枚。シリアル・MAC・時計のずれは S-Imager が自動で記録",
    img: "ep3b_4",
    imgOverlayBadge: "写し間違いゼロ！",
    imgOverlayBadgeW: 2.25,
    dekitaSay: "「ラベルは写真で残して、\n　英数字は S-Imager に\n　おまかせ！」",
    caveatPill: "※社名・型番はラベルの写真で残す",
    caveatW: 3.45,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "0F172A", line: C.NAVY, radius: 0.10 });
      addText(s, "保全ログ（例。値は Windows が返したそのまま）", {
        x: x + 0.20,
        y: y + 0.10,
        w: w - 0.40,
        h: 0.30,
        fontSize: 11.5,
        bold: true,
        color: "93C5FD",
      });
      const lines = [
        ["[取得した PC（動いている間にしか取れない情報）]", "FDE68A"],
        ["  メーカー / 機種   : To Be Filled By O.E.M.", "FFFFFF"],
        ["    ← BTO では社名が入っていないことも。ラベルは写真で", "FCA5A5"],
        ["  UUID             : 2F6A1C3E-8B4D-11EE-9A10-3C71BF2A0E81", "FFFFFF"],
        ["  Wi-Fi  MAC 3C:71:BF:2A:0E:81  物理  接続中", "FFFFFF"],
        ["  PhysicalDrive0  シリアル 0025_38B4_21A0_7F3C", "FFFFFF"],
        ["[時刻の照合]", "FDE68A"],
        ["  時刻サーバー : ntp.nict.jp", "FFFFFF"],
        ["  ずれ         : PC の時計は 83 秒遅れています", "86EFAC"],
      ];
      addText(
        s,
        lines.map(([t, col], i) => ({ text: t, options: { color: col, breakLine: i < lines.length - 1 } })),
        { x: x + 0.22, y: y + 0.42, w: w - 0.44, h: h - 0.52, fontSize: 11.5, fontFace: "BIZ UDゴシック", bold: true, valign: "top", paraSpaceAfter: 1 }
      );
    },
    points: [
      ["chip", C.BLUE, "写さずにそのまま記録", "UUID・マザーボードやディスクのシリアルを Windows が返した値のまま"],
      ["wifi", C.GREEN_BRIGHT, "今のネットワークも", "MAC アドレス・IP・接続中の Wi-Fi 名・ARP・TCP の接続・プロセスの一覧まで"],
      ["clock", C.AMBER, "時計のずれも照合", "時刻サーバー（ntp.nict.jp など）か、手元の時計と見比べて記録"],
    ],
    notes: "社名と型番は本体のラベルを写真で残します。BTO の PC などでは、Windows から読めるメーカー欄に社名が入っておらず「To Be Filled By O.E.M.」のような値になっていることがあるためです。そのうえで S-Imager は、その PC の内蔵ディスクを保全したとき、ディスクの保全が終わった後に、PC が動いている間にしか取れない情報を Windows から読み取って保全ログに残します。UUID、BIOS・マザーボード・ディスクのシリアル番号、アダプターごとの MAC アドレスと IP、接続中の Wi-Fi 名、ARP、TCP の接続、プロセスの一覧などです。値は Windows が返したそのままなので、写し間違いは起きません。ネットにつながっていれば時刻サーバーに問い合わせて PC の時計のずれも記録します。つながっていないときは、手元の時計と見比べてボタンを押すだけで記録できます。ディスクの保全の後に取るので、イメージに取得の跡は入りません。",
  });

  // =========================================================================
  // Slide 43: 第3部 扉（第9話 ＋ 高速化の追加機能）
  // =========================================================================
  no++;
  buildPartDividerSlide(
    pres,
    no,
    TOTAL,
    "PART 3（第9話＋追加機能）",
    "大容量現場の「時間切れ」を防ぎ、速く・楽に取得する",
    "保存先 1 台の限界を突破する AFF4 分散保存、媒体ごとに最適な速度を自動で引き出す並列＆自動調整、容量を毎回書き換えなくてよい分割サイズの初期値。",
    [
      {
        no: "第 9 話",
        icon: "server",
        col: C.BLUE,
        title: "高速 RAID・大容量 SSD、\n保存先 1 台じゃ帰れません",
        desc: "OS から 1 本に見える高速 RAID や内蔵 NVMe なのに、外付け 1 台の書込速度・容量上限で詰まる。途中で 2 台を声で勧め、AFF4 分散保存で複数ドライブへ同時書込。",
      },
      {
        no: "追加機能",
        icon: "tach",
        col: C.GREEN_BRIGHT,
        title: "取得中の自動調整で\n通常より高速に取得",
        desc: "定番ツールは 1 コア固定で圧縮が遅く、手動設定も媒体ごとに最適値が変わり難しい。S-Imager は取得中に実測して自動調整。",
      },
      {
        no: "追加機能",
        icon: "sliders",
        col: C.AMBER_BRIGHT,
        title: "分割サイズは初期値のままで\n容量の変更が不要",
        desc: "FTK Imager の初期値は 1500 MB で毎回書き換えていた。S-Imager は最初から 50 GiB。組織の値も「初期設定」で 1 回保存。",
      },
    ],
    C.GREEN_BRIGHT
  );

  // =========================================================================
  // 第9話：OSから1本に見える高速RAID・内蔵NVMe・大容量媒体と保存先1台の限界（失敗4枚＋成功1枚）
  // =========================================================================
  const EP8_RAID_TITLE = "高速 RAID・大容量 SSD、保存先 1 台じゃ帰れません";

  // Slide 43: 8-1
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 9,
    epTitle: EP8_RAID_TITLE,
    stepIdx: 1,
    stepTotal: 4,
    img: "ep3a_0",
    flip: true,
    tag: "午後 2 時 ／ 大容量サーバー・高速 PC の保全",
    tagW: 4.35,
    bub: { cx: 0.65, cy: 0.34, rx: 0.20, ry: 0.22, tx: 0.44, ty: 0.30 },
    say: "1 本に見えてるし\n外付け 1 台へ\n分割で取ろう",
    sideTag: "高速・大容量の 1 本",
    sideTagW: 2.25,
    sideTitle: "OS から 1 本に見える高速 RAID や\n大容量 NVMe を外付け 1 台へ開始",
    dangerLevel: 0,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.BORDER, radius: 0.10 });
      addBox(pres, s, x + 0.18, y + 0.18, w - 0.36, 1.30, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addIconBadge(pres, s, "server", x + 0.30, y + 0.52, 0.56, C.BLUE);
      addText(s, "OS から「1 本のディスク／ボリューム」に見える高速・大容量対象：\n・ハードウェア RAID / 記憶域スペース（例：8 TB）\n・読込が超高速な内蔵 NVMe SSD（例：4 TB、数千 MB/s）", {
        x: x + 0.98,
        y: y + 0.22,
        w: w - 1.24,
        h: 1.22,
        fontSize: 11.4,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addBox(pres, s, x + 0.18, y + 1.62, w - 0.36, 1.16, { fill: "F8FAFC", line: C.BORDER, radius: 0.08 });
      addText(s, "デキ太の設定：\n・保存先：USB 外付けドライブ 1 台のみ\n・形式：従来の分割イメージ（.E01, .E02 ...）", {
        x: x + 0.30,
        y: y + 1.66,
        w: w - 0.60,
        h: 1.08,
        fontSize: 12.2,
        bold: true,
        color: C.INK,
        valign: "middle",
      });
    },
    sideBody: "サーバーのハードウェアRAIDだけでなく、最近の一般的なPCの内蔵 NVMe SSD（1本）も、外付け保存先1台よりはるかに高速に読めます。",
    notes: "第9話のステップ1。OSから1本のディスク・ボリュームとして見えているハードウェアRAIDや高速・大容量の内蔵NVMe SSDに対し、いつも通り1台の外付けドライブへ保存を開始しました。",
  });

  // Slide 44: 8-2
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 9,
    epTitle: EP8_RAID_TITLE,
    stepIdx: 2,
    stepTotal: 4,
    img: "ep5a_0",
    crop: { left: 0, top: 0, width: 1150, height: 704 },
    tag: "取得開始から 30 分後…",
    tagW: 2.65,
    bub: { cx: 0.26, cy: 0.38, rx: 0.21, ry: 0.23, tx: 0.52, ty: 0.38 },
    say: "残り 18 時間！？\n分割にしても\n1 台じゃ詰まる…",
    saySize: 17.5,
    sideTag: "保存先 1 台の限界",
    sideTagW: 2.15,
    sideTitle: "従来の「分割」は同じ 1 台に順番書き！\n速度も空き容量も 1 台分で頭打ち",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: C.WHITE, line: C.RED_LINE, radius: 0.10 });
      addBox(pres, s, x + 0.18, y + 0.16, w - 0.36, 0.76, { fill: C.BLUE_BG, line: C.BLUE, radius: 0.08 });
      addText(s, "取得元（RAID / 内蔵 NVMe）：1,000〜3,000+ MB/s で読める余力！", {
        x: x + 0.26,
        y: y + 0.16,
        w: w - 0.52,
        h: 0.76,
        fontSize: 11.8,
        bold: true,
        color: C.NAVY,
        valign: "middle",
      });
      addText(s, "▼  外付け 1 台（120〜420 MB/s）が細い出口に！", {
        x: x + 0.14,
        y: y + 0.96,
        w: w - 0.28,
        h: 0.34,
        fontSize: 11.6,
        bold: true,
        color: C.RED,
        align: "center",
      });
      addBox(pres, s, x + 0.18, y + 1.34, w - 0.36, 1.46, { fill: C.RED_BG, line: C.RED, lineWidth: 1.75, radius: 0.08 });
      addText(s, "従来のファイル分割（.E01 → .E02 → .E03）：\n・同じ 1 つの保存先フォルダ内に「順番に」書くだけで速くならない\n・手元に「2 TB × 3 台」の外付けがあっても複数台へ同時振り分け不可", {
        x: x + 0.26,
        y: y + 1.38,
        w: w - 0.52,
        h: 1.38,
        fontSize: 11.5,
        bold: true,
        color: C.RED_DARK,
        valign: "middle",
      });
    },
    sideBody: "取得元がどれほど速くても保存先1台の書込速度が天井になり、さらに保存先1台の空き容量を超える対象は途中で容量不足になります。",
    notes: "第9話のステップ2。RAIDや内蔵NVMe側は速く読めるのに、USB外付け1台への直列書き込みがボトルネックになります。また従来の分割は同じ1フォルダに順番に書くだけなので、速度も上がらず複数ドライブの空き容量も束ねられません。",
  });

  // Slide 45: 8-3
  no++;
  await buildFailureStepSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 9,
    epTitle: EP8_RAID_TITLE,
    stepIdx: 3,
    stepTotal: 4,
    img: "ep4b_0",
    flip: true,
    tag: "午後 9 時 ／ 外はすっかり夜に…",
    tagW: 3.35,
    bub: { cx: 0.78, cy: 0.33, rx: 0.19, ry: 0.23, tx: 0.58, ty: 0.31 },
    say: "まだ 3 割しか\n終わってない…\n時間切れになる！",
    sideTag: "現場の時間・容量制約",
    sideTagW: 2.35,
    sideTitle: "現場の立会時間は限られている！\n容量不足・時間切れで焦りが広がる",
    dangerLevel: 2,
    drawDiagram: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "1E293B", line: C.RED, lineWidth: 1.5, radius: 0.10 });
      addPill(pres, s, x + 0.22, y + 0.20, 2.35, 0.36, "現場にのしかかる制約", C.RED, C.WHITE, 12);
      const limits = [
        "業務サーバーや現場 PC は何十時間も拘束し続けられない",
        "4 TB〜8 TB 対象に対し、手元に 2 TB 外付けが複数台しかない場面も",
        "途中で容量不足や時間切れになれば、最初からやり直し",
      ];
      limits.forEach((t, idx) => {
        const ly = y + 0.74 + idx * 0.68;
        addBox(pres, s, x + 0.20, ly, w - 0.40, 0.54, { fill: "334155", line: "64748B", radius: 0.06 });
        addText(s, `⚠ ${t}`, { x: x + 0.30, y: ly, w: w - 0.56, h: 0.54, fontSize: 11.8, bold: true, color: "FDE68A", valign: "middle" });
      });
    },
    sideBody: "現場保全では「正確に取れること」と同じくらい「手持ちの保存ドライブ群を使って制限時間内に取り切れること」が重要になります。",
    notes: "第9話のステップ3。現場の立会時間や手持ち外付けドライブ1台あたりの容量・速度上限に阻まれ、追い詰められます。",
  });

  // Slide 46: 8-4 発覚クライマックス
  no++;
  await buildShockClimaxSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 9,
    epTitle: EP8_RAID_TITLE,
    stepIdx: 4,
    stepTotal: 4,
    flip: true,
    tag: "制限時間が迫る現場…",
    tagW: 2.65,
    say: "保存先 1 台じゃ\n速度も容量も\n足りない！？",
    impacts: [
      ["ボトルネック", "外付け 1 台の書込速度・容量"],
      ["従来の分割", "1 台に順番書きで並列化不可"],
      ["現場の結果", "時間切れ・容量不足で断念の危機"],
    ],
    trapHeadline: "1 本に見える高速・大容量データを、保存先 1 台の細い出口に流し込んでいる",
    trapDetail: "ハードウェア RAID や高速な内蔵 NVMe SSD は読込が非常に速くても、外付け 1 台への直列書込では出口が詰まります。\nまた手元に小さい保存用 SSD が複数台あっても、従来の分割保存（E01 等）では複数ドライブへ同時分散できません。",
    notes: "第9話の落とし穴まとめ。OSから1本に見える高速RAIDや内蔵NVMeに対し、保存先1台の直列書込では速度も空き容量も限界に達します。",
  });

  // Slide 47: 8-解決（成功は簡単に 1枚！ AFF4 分散保存！）
  no++;
  await buildSimpleSuccessSlide(pres, {
    slideNo: no,
    totalSlides: TOTAL,
    epNo: 9,
    epTitle: EP8_RAID_TITLE,
    oneAction: "「AFF4」を選び、別ポートにつないだ複数の外付け保存先を追加して開始するだけ",
    img: "ep1b_4",
    imgOverlayBadge: "速度も空き容量も複数台で束ねる！",
    imgOverlayBadgeW: 3.15,
    dekitaSay: "「別ポートの SSD を複数追加するだけ！\n　RAID も高速 NVMe も一気に完了！」",
    caveatPill: "※解析時は分散した全ファイルが必要",
    caveatW: 3.10,
    drawVisual: async (pres, s, x, y, w, h) => {
      addBox(pres, s, x, y, w, h, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
      // 左半分：実画面の AFF4 分散保存 UI 切り抜き
      const shot = await renderScreenshot("1b_physical_settings.png", w * 0.46, h - 0.16, {
        left: 12,
        top: 484,
        width: 625,
        height: 150,
      });
      addBox(pres, s, x + 0.12, y + 0.14, w * 0.46, h - 0.28, { fill: C.WHITE, line: C.BLUE_LINE, radius: 0.08 });
      addText(s, "実際の設定画面（AFF4 分散保存）", {
        x: x + 0.20,
        y: y + 0.20,
        w: w * 0.44,
        h: 0.30,
        fontSize: 11.5,
        bold: true,
        color: C.BLUE,
      });
      s.addImage({ data: shot, x: x + 0.18, y: y + 0.54, w: w * 0.46 - 0.12, h: h - 0.78 });

      // 右半分：ストライプ同時書き込み図解
      const dx = x + w * 0.51;
      const dw = w * 0.47;
      addBox(pres, s, dx, y + 0.16, dw, 0.56, { fill: C.NAVY, line: C.NAVY, radius: 0.08 });
      addText(s, "1 本に見える高速媒体（RAID / 内蔵 NVMe）", {
        x: dx + 0.08,
        y: y + 0.16,
        w: dw - 0.16,
        h: 0.56,
        fontSize: 11.5,
        bold: true,
        color: C.WHITE,
        align: "center",
        valign: "middle",
      });
      addText(s, "▼  別ポートの複数ドライブへ別スレッド同時書込！", {
        x: dx,
        y: y + 0.76,
        w: dw,
        h: 0.30,
        fontSize: 10.8,
        bold: true,
        color: C.GREEN,
        align: "center",
      });
      const vols = ["外付けSSD 1\nCASE_1.aff4", "外付けSSD 2\nCASE_2.aff4", "外付けSSD 3\nCASE_3.aff4"];
      const vw = (dw - 0.20) / 3;
      vols.forEach((v, idx) => {
        const vx = dx + idx * (vw + 0.10);
        addBox(pres, s, vx, y + 1.12, vw, 0.90, { fill: C.GREEN_BG, line: C.GREEN_BRIGHT, lineWidth: 1.75, radius: 0.08 });
        addText(s, v, { x: vx + 0.04, y: y + 1.12, w: vw - 0.08, h: 0.90, fontSize: 10.5, bold: true, color: C.NAVY, align: "center", valign: "middle" });
      });
      addText(s, "※Snappy/LZ4等の他ツール互換は事前確認（検証はpyaff4対応）", {
        x: dx,
        y: y + 2.10,
        w: dw,
        h: 0.32,
        fontSize: 10,
        bold: true,
        color: C.AMBER,
        align: "center",
      });
    },
    points: [
      ["server", C.BLUE, "高速 RAID・内蔵 NVMe を加速", "別 USB ポート（別コントローラ）の複数 SSD へ同時ストライプ書込し、1 台の上限を突破"],
      ["hdd", C.GREEN_BRIGHT, "容量の束ね＋高速並列圧縮", "4TB〜8TBの1本を「2TB×複数台」へ均等分散。Snappy・LZ4 並列圧縮でさらに時間短縮"],
      ["vol", C.AMBER, "1 台でも途中で知らせる", "保存先が詰まり、2 台なら 1 時間以上早いときだけ黄色の表示と声で知らせる"],
    ],
    notes: "S-Imager の AFF4 分散保存は、OSから1本のディスク・ボリュームとして見えている対象（ハードウェアRAID・記憶域スペースだけでなく、読込が超高速な内蔵NVMe SSDや、手持ち外付け1台に入りきらない大容量ディスク）に有効です。別々のUSBポートに接続した複数の外付けSSDを指定するだけで、書込速度と空き容量の両方を束ねて同時に書き出せます。保存先1台で始めた場合も、取得を始めて10分ほど経ってから保存先の書き込みが詰まっているかを見続け、2台でやり直すほうが1時間以上かつ3割以上早く終わる見込みのときだけ、画面の黄色の表示と音声で「保存先を2台にしてやり直すと約○時間早く終わる」と知らせます。この知らせはログには残しません。",
  });

  // =========================================================================
  // 追加項目（高速化機能）：失敗ではなく「通常より速く取得できる仕組み」として2枚で紹介
  // =========================================================================

  // Slide 49: 高速化機能 1/2（なぜ既存ツールより速くなるのか：マルチコア並列 × 媒体別I/O制御）
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.LIGHT };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 13.333, h: 0.08, fill: { color: C.BLUE }, line: { color: C.BLUE, width: 0 } });

    addPill(pres, s, 0.45, 0.22, 1.85, 0.44, "追加機能（高速化）", C.BLUE, C.WHITE, 13.5);
    addText(s, "通常ツールより高速取得 ── マルチコア並列 × 自動調整", {
      x: 2.44,
      y: 0.20,
      w: 7.45,
      h: 0.48,
      fontSize: 20,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });
    addPill(pres, s, 10.05, 0.22, 2.83, 0.44, "高速化のポイント  1 / 2", C.NAVY, C.WHITE, 13);

    // 左カード：既存ツールの方式と課題
    addBox(pres, s, 0.45, 0.90, 6.02, 5.10, { fill: C.WHITE, line: C.BORDER, lineWidth: 1.5, radius: 0.14 });
    addPill(pres, s, 0.72, 1.14, 2.55, 0.36, "これまでの一般的な Imager", "475569", C.WHITE, 12);
    addText(s, "「1 コア固定」か「開始時の手動・固定値」が主流", {
      x: 0.72,
      y: 1.60,
      w: 5.48,
      h: 0.46,
      fontSize: 16.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    // 左上：1コア固定
    addBox(pres, s, 0.72, 2.18, 5.48, 1.72, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
    addPill(pres, s, 0.90, 2.32, 3.10, 0.30, "① Windows 定番 GUI（FTK Imager 等）", "64748B", C.WHITE, 11);
    addText(s, "・ワーカー数の設定自体がなく、E01 圧縮は 1 スレッド動作\n・高性能な多コア PC でも 1 コアしか使えず、CPU の圧縮待ちで速度が頭打ちになる", {
      x: 0.90,
      y: 2.70,
      w: 5.12,
      h: 1.08,
      fontSize: 12.2,
      bold: true,
      color: C.INK,
      valign: "middle",
    });

    // 左下：手動・固定スレッド指定
    addBox(pres, s, 0.72, 4.06, 5.48, 1.72, { fill: "FFFDF7", line: C.AMBER_LINE, radius: 0.10 });
    addPill(pres, s, 0.90, 4.20, 3.50, 0.30, "② 一部 Linux / CLI ツールのスレッド数指定", C.AMBER, C.WHITE, 11);
    addText(s, "・開始時に決めた「固定スレッド数」で最後まで走るだけ\n・NVMe（キュー深めが高速）と HDD（深くするとヘッド競合で減速）や保存先の詰まり具合に自動追従できない", {
      x: 0.90,
      y: 4.58,
      w: 5.12,
      h: 1.08,
      fontSize: 12.2,
      bold: true,
      color: C.INK,
      valign: "middle",
    });

    // 右カード：S-Imager の並列パイプライン＋動的制御
    addBox(pres, s, 6.70, 0.90, 6.18, 5.10, { fill: C.WHITE, line: C.BLUE, lineWidth: 2, radius: 0.14 });
    addPill(pres, s, 6.98, 1.14, 2.65, 0.36, "S-Imager の高速パイプライン", C.BLUE, C.WHITE, 12);
    addText(s, "全工程を並列化し、媒体ごとの最適値へ自動追従", {
      x: 6.98,
      y: 1.60,
      w: 5.62,
      h: 0.46,
      fontSize: 16.5,
      bold: true,
      color: C.BLUE,
      valign: "middle",
    });

    const pipe = [
      ["1 非同期読込（キュー深度 N）", "NVMe なら深く並列発行、回転式 HDD なら浅く抑えて競合を回避", C.BLUE, C.BLUE_BG],
      ["2 アルゴリズム別 並列ハッシュ", "MD5 / SHA-1 / SHA-256 を別々のスレッドで同時に計算し遅延ゼロへ", C.PURPLE, C.PURPLE_BG],
      ["3 マルチコア並列圧縮ワーカー", "複数 CPU コアでチャンクを同時並列圧縮（E01 / AFF4 とも対応）", C.GREEN_BRIGHT, C.GREEN_BG],
      ["4 実行中の自動最適化（Auto Tune）", "CPU・メモリ・書込先の詰まりを見ながらワーカー数とキュー深度を動的調整", C.NAVY, "EEF2FF"],
    ];
    pipe.forEach(([ttl, sub, col, bg], idx) => {
      const py = 2.18 + idx * 0.92;
      addBox(pres, s, 6.98, py, 5.62, 0.80, { fill: bg, line: col, lineWidth: 1.5, radius: 0.08 });
      addPill(pres, s, 7.12, py + 0.08, 2.72, 0.26, ttl, col, C.WHITE, 10.5);
      addText(s, sub, { x: 7.14, y: py + 0.36, w: 5.32, h: 0.40, fontSize: 11.4, bold: true, color: C.NAVY, valign: "middle" });
    });

    // 下段まとめバー
    addBox(pres, s, 0.45, 6.18, 12.43, 0.78, { fill: C.NAVY, line: C.NAVY, radius: 0.12 });
    addText(s, "ポイント：証拠媒体で事前に何回もベンチマークテストをしなくても、本番の取得中に自動で最適速度へ到達します", {
      x: 0.70,
      y: 6.18,
      w: 11.93,
      h: 0.78,
      fontSize: 16,
      bold: true,
      color: "FFD166",
      align: "center",
      valign: "middle",
    });

    addText(s, "保全、任せてください（S-Imager プレゼン用）　この物語はフィクションのようで実際に起こった悲劇です", { x: 0.45, y: 7.16, w: 8.5, h: 0.24, fontSize: 9.5, color: C.MUTED, valign: "middle" });
    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.16, w: 1.08, h: 0.24, fontSize: 10, bold: true, color: C.MUTED, align: "right", valign: "middle" });
    s.addNotes(
      "ここからは失敗事例ではなく、通常より速く取得できる高速化機能の紹介です。定番の FTK Imager は圧縮がシングルスレッド動作でワーカー数設定がなく、一部のLinux/CLIツールも開始時の固定スレッド数で走るだけです。S-Imager は読込・ハッシュ・圧縮を並列化したうえで、媒体ごとに異なる最適なワーカー数とキュー深度へ取得中に自動追従します。"
    );
  }

  // Slide 50: 高速化機能 2/2（設定ノータッチで最速へ：実画面＋速度比較グラフ）
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.GREEN_CANVAS };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 13.333, h: 0.08, fill: { color: C.GREEN_BRIGHT }, line: { color: C.GREEN_BRIGHT, width: 0 } });

    addPill(pres, s, 0.45, 0.22, 1.85, 0.44, "追加機能（高速化）", C.GREEN_BRIGHT, C.WHITE, 13.5);
    addText(s, "設定ノータッチで高速化 ──「自動最適化」が最初からオン", {
      x: 2.44,
      y: 0.20,
      w: 7.45,
      h: 0.48,
      fontSize: 20,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });
    addPill(pres, s, 10.05, 0.22, 2.83, 0.44, "高速化のポイント  2 / 2", C.GREEN_BRIGHT, C.WHITE, 13);

    // 上段ヒーローバー
    addBox(pres, s, 0.45, 0.86, 12.43, 0.88, { fill: C.GREEN_BG, line: C.GREEN_BRIGHT, lineWidth: 2, radius: 0.14 });
    addPill(pres, s, 0.68, 1.06, 2.05, 0.48, "やることはシンプル", C.GREEN_BRIGHT, C.WHITE, 13.5);
    addText(s, "数値は一切触らなくて OK（既定オンのまま開始するだけで、通常より高速に取得）", {
      x: 2.88,
      y: 0.88,
      w: 9.84,
      h: 0.84,
      fontSize: 18.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    // 左カラム：笑顔のデキ太
    const lx = 0.45,
      ly = 1.92,
      lw = 4.35,
      lh = 3.40;
    const imgData = await renderMangaPanel("ep5b_0", lw, lh, {
      borderColor: "#15803D",
      borderWidth: 7,
      position: "top",
    });
    s.addImage({ data: imgData, x: lx, y: ly, w: lw, h: lh });
    addPill(pres, s, lx + 0.16, ly + lh - 0.54, 2.85, 0.40, "実測で自動チューニング！", C.GREEN_BRIGHT, C.WHITE, 12.5);

    s.addText(runs("「難しい設定はノータッチで OK！\n　いつも通り始めるだけで速く終わる！」", { bold: true, color: C.NAVY, fontSize: 15.8 }), {
      shape: pres.shapes.ROUNDED_RECTANGLE,
      rectRadius: 0.12,
      x: lx,
      y: 5.48,
      w: lw,
      h: 1.50,
      fill: { color: C.WHITE },
      line: { color: C.GREEN_BRIGHT, width: 2 },
      align: "center",
      valign: "middle",
      margin: 0.14,
      lang: "ja-JP",
    });
    s.addShape("triangle", {
      x: lx + lw / 2 - 0.16,
      y: 5.30,
      w: 0.32,
      h: 0.22,
      fill: { color: C.GREEN_BRIGHT },
      line: { color: C.GREEN_BRIGHT, width: 0 },
    });

    // 右カラム：実画面＋速度グラフ＋仕組み
    const rx = 5.02,
      ry = 1.92,
      rw = 7.86,
      rh = 5.06;
    addBox(pres, s, rx, ry, rw, rh, { fill: C.WHITE, line: C.GREEN_LINE, lineWidth: 1.75, radius: 0.14 });
    addPill(pres, s, rx + 0.26, ry + 0.20, 2.75, 0.38, "自動最適化の画面と実測効果", C.NAVY, C.WHITE, 12.5);

    const vx = rx + 0.26,
      vy = ry + 0.72,
      vw = rw - 0.52,
      vh = 2.52;
    addBox(pres, s, vx, vy, vw, vh, { fill: "F8FAFC", line: C.BORDER, radius: 0.10 });
    const shot = await renderScreenshot("1b_physical_settings.png", vw * 0.47, vh - 0.16, {
      left: 650,
      top: 165,
      width: 615,
      height: 250,
    });
    addBox(pres, s, vx + 0.12, vy + 0.14, vw * 0.47, vh - 0.28, { fill: C.WHITE, line: C.BLUE_LINE, radius: 0.08 });
    addText(s, "実際の設定画面（既定でオン）", {
      x: vx + 0.20,
      y: vy + 0.18,
      w: vw * 0.44,
      h: 0.28,
      fontSize: 11.5,
      bold: true,
      color: C.BLUE,
    });
    s.addImage({ data: shot, x: vx + 0.16, y: vy + 0.48, w: vw * 0.47 - 0.08, h: vh - 0.68 });

    const gx = vx + vw * 0.51;
    const gw = vw * 0.47;
    addText(s, "マルチコア並列化の効果（開発機測定例）", {
      x: gx,
      y: vy + 0.16,
      w: gw,
      h: 0.30,
      fontSize: 11.5,
      bold: true,
      color: C.NAVY,
    });
    const bars = [
      ["E01 (1ワーカー)", 140, "140 MB/s", "94A3B8"],
      ["E01 (8ワーカー)", 438, "438 MB/s (3.1倍!)", C.BLUE],
      ["AFF4 Snappy", 492, "492 MB/s", C.GREEN_BRIGHT],
      ["AFF4 LZ4", 771, "771 MB/s", C.PURPLE],
    ];
    bars.forEach(([lbl, val, txt, col], idx) => {
      const by = vy + 0.54 + idx * 0.46;
      addText(s, lbl, { x: gx, y: by, w: 1.24, h: 0.36, fontSize: 10.2, bold: true, color: C.INK, valign: "middle" });
      const trackW = gw - 1.28;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
        x: gx + 1.26,
        y: by + 0.05,
        w: trackW,
        h: 0.26,
        rectRadius: 0.05,
        fill: { color: "E2E8F0" },
        line: { color: "E2E8F0", width: 0 },
      });
      const bw = Math.max(0.24, (val / 820) * trackW);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
        x: gx + 1.26,
        y: by + 0.05,
        w: bw,
        h: 0.26,
        rectRadius: 0.05,
        fill: { color: col },
        line: { color: col, width: 0 },
      });
      if (val >= 700) {
        addText(s, txt, { x: gx + 1.34, y: by, w: bw - 0.12, h: 0.36, fontSize: 10, bold: true, color: C.WHITE, valign: "middle" });
      } else {
        addText(s, txt, { x: gx + 1.26 + bw + 0.06, y: by, w: trackW - bw + 0.10, h: 0.36, fontSize: 9.8, bold: true, color: col === "94A3B8" ? C.NAVY : col, valign: "middle" });
      }
    });

    const pts = [
      ["tach", C.BLUE, "取得しながら実測比較", "事前テストで証拠に余計な負荷をかけず、本番中に往復比較して +8% 以上速い値だけ採用"],
      ["sliders", C.GREEN_BRIGHT, "遅ければ自動で元に戻す", "CPU・書込詰まり・空きメモリを監視し、効果がなければ自動ロールバック（履歴もログ記録）"],
    ];
    pts.forEach(([iconKey, col, title, desc], i) => {
      const py = ry + 3.40 + i * 0.78;
      addBox(pres, s, rx + 0.26, py, rw - 0.52, 0.68, { fill: C.GREEN_CANVAS, line: C.GREEN_LINE, lineWidth: 1, radius: 0.08 });
      addIconBadge(pres, s, iconKey, rx + 0.40, py + 0.11, 0.46, col);
      addText(s, title, { x: rx + 0.98, y: py + 0.06, w: 2.45, h: 0.56, fontSize: 14.5, bold: true, color: C.NAVY, valign: "middle" });
      addText(s, desc, { x: rx + 3.48, y: py + 0.06, w: rw - 3.88, h: 0.56, fontSize: 13.5, color: C.INK, valign: "middle" });
    });

    addText(s, "保全、任せてください（S-Imager プレゼン用）　この物語はフィクションのようで実際に起こった悲劇です", { x: 0.45, y: 7.16, w: 8.5, h: 0.24, fontSize: 9.5, color: C.MUTED, valign: "middle" });
    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.16, w: 1.08, h: 0.24, fontSize: 10, bold: true, color: C.MUTED, align: "right", valign: "middle" });
    s.addNotes(
      "S-Imager は『取得中に自動最適化する』が既定でオンになっており、事前ベンチマークで証拠媒体に余計な読込をさせることなく、本番の取得を進めながらワーカー数やキュー深度を実測調整します。マルチコア並列圧縮により、E01 Deflate でも1ワーカー比で約3.1倍高速に取得できます（数値は開発機1GiB混在データでの測定例）。"
    );
  }

  // 追加機能（便利）：分割サイズの初期値が 50 GiB なので、FTK Imager（初期値 1500 MB）のように毎回容量を書き換えなくてよい
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: "FFFBF2" };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 13.333, h: 0.08, fill: { color: C.AMBER_BRIGHT }, line: { color: C.AMBER_BRIGHT, width: 0 } });

    addPill(pres, s, 0.45, 0.22, 1.85, 0.44, "追加機能（便利）", C.AMBER, C.WHITE, 13.5);
    addText(s, "容量の設定は触らなくて OK ── 初期値が 50 GiB", {
      x: 2.44,
      y: 0.20,
      w: 7.45,
      h: 0.48,
      fontSize: 20,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });
    addPill(pres, s, 10.05, 0.22, 2.83, 0.44, "便利のポイント", C.AMBER, C.WHITE, 13);

    addBox(pres, s, 0.45, 0.86, 12.43, 0.88, { fill: C.AMBER_BG, line: C.AMBER_LINE, lineWidth: 2, radius: 0.14 });
    addPill(pres, s, 0.68, 1.06, 2.05, 0.48, "やることはシンプル", C.AMBER, C.WHITE, 13.5);
    addText(s, "FTK Imager の分割サイズは初期値 1500 MB。S-Imager は最初から 50 GiB なので、毎回の容量変更がいらない", {
      x: 2.88,
      y: 0.88,
      w: 9.84,
      h: 0.84,
      fontSize: 16.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    const lx = 0.45,
      ly = 1.92,
      lw = 4.35,
      lh = 3.40;
    const imgData = await renderMangaPanel("ep5b_1", lw, lh, { borderColor: "#B86B00", borderWidth: 7, position: "top" });
    s.addImage({ data: imgData, x: lx, y: ly, w: lw, h: lh });
    addPill(pres, s, lx + 0.16, ly + lh - 0.54, 2.85, 0.40, "容量の変更はいらない！", C.AMBER, C.WHITE, 12.5);

    s.addText(runs("「毎回 1500 を書き換えなくていい！\n　そのまま開始で OK！」", { bold: true, color: C.NAVY, fontSize: 15.8 }), {
      shape: pres.shapes.ROUNDED_RECTANGLE,
      rectRadius: 0.12,
      x: lx,
      y: 5.48,
      w: lw,
      h: 1.50,
      fill: { color: C.WHITE },
      line: { color: C.AMBER_BRIGHT, width: 2 },
      align: "center",
      valign: "middle",
      margin: 0.14,
      lang: "ja-JP",
    });
    s.addShape("triangle", {
      x: lx + lw / 2 - 0.16,
      y: 5.30,
      w: 0.32,
      h: 0.22,
      fill: { color: C.AMBER_BRIGHT },
      line: { color: C.AMBER_BRIGHT, width: 0 },
    });

    const rx = 5.02,
      ry = 1.92,
      rw = 7.86,
      rh = 5.06;
    addBox(pres, s, rx, ry, rw, rh, { fill: C.WHITE, line: C.AMBER_LINE, lineWidth: 1.75, radius: 0.14 });
    addPill(pres, s, rx + 0.26, ry + 0.20, 2.95, 0.38, "分割サイズの初期値", C.NAVY, C.WHITE, 12.5);

    const cw = (rw - 0.52 - 0.50) / 2;
    const cards = [
      ["FTK Imager", "1500 MB", "512 GB のディスクなら\n300 個以上のファイルに分かれる", "→ 取得のたびに容量を書き換え", "64748B", "F1F5F9", C.MUTED],
      ["S-Imager", "50 GiB", "512 GB のディスクでも\n10 個ほどに収まる", "→ そのまま開始で OK", C.AMBER, C.AMBER_BG, C.AMBER],
    ];
    cards.forEach(([name, val, sub, res, col, bg, resCol], i) => {
      const cx = rx + 0.26 + i * (cw + 0.50);
      const cy = ry + 0.72;
      addBox(pres, s, cx, cy, cw, 1.86, { fill: bg, line: col, lineWidth: i ? 2.25 : 1.25, radius: 0.10 });
      addText(s, name, { x: cx + 0.14, y: cy + 0.08, w: cw - 0.28, h: 0.32, fontSize: 13, bold: true, color: col, valign: "middle" });
      addText(s, val, { x: cx + 0.14, y: cy + 0.38, w: cw - 0.28, h: 0.52, fontSize: 28, bold: true, color: i ? C.AMBER : C.INK, valign: "middle" });
      addText(s, sub, { x: cx + 0.14, y: cy + 0.92, w: cw - 0.28, h: 0.52, fontSize: 11.5, color: C.INK, valign: "middle" });
      addText(s, res, { x: cx + 0.14, y: cy + 1.44, w: cw - 0.28, h: 0.34, fontSize: 12.5, bold: true, color: resCol, valign: "middle" });
    });
    s.addImage({ data: icons.arrow_r, x: rx + 0.26 + cw + 0.10, y: ry + 0.72 + 0.73, w: 0.30, h: 0.30 });

    const shotW = 3.95;
    const shotH = shotW * 148 / 615;
    const sy = ry + 2.74;
    const shot = await renderScreenshot(path.join(ROOT, "work", "manga_usbfix", "seg_default_crop.png"), shotW, shotH);
    s.addImage({ data: shot, x: rx + 0.26, y: sy, w: shotW, h: shotH });
    addText(s, "S-Imager の取得設定（開いたままの状態）\n分割サイズは最初から 51200 MiB\n（= 50 GiB）。触らずに開始できる", {
      x: rx + 0.26 + shotW + 0.18,
      y: sy,
      w: rw - 0.52 - shotW - 0.18,
      h: shotH,
      fontSize: 11.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    const pts = [
      ["sliders", C.AMBER_BRIGHT, "組織の決まりがあるなら", "FAT32 の保存先なら 4095 MiB など、「初期設定」タブで 1 回保存すれば全員その値で始まる"],
      ["check", C.GREEN_BRIGHT, "各自の変更も覚える", "画面で変えた値は次回もそのまま。毎回の入力は不要"],
    ];
    pts.forEach(([iconKey, col, title, desc], i) => {
      const py = ry + 3.82 + i * 0.62;
      addBox(pres, s, rx + 0.26, py, rw - 0.52, 0.54, { fill: "FFFBF2", line: C.AMBER_LINE, lineWidth: 1, radius: 0.08 });
      addIconBadge(pres, s, iconKey, rx + 0.38, py + 0.07, 0.40, col);
      addText(s, title, { x: rx + 0.90, y: py + 0.02, w: 2.35, h: 0.50, fontSize: 13, bold: true, color: C.NAVY, valign: "middle" });
      addText(s, desc, { x: rx + 3.28, y: py + 0.02, w: rw - 3.66, h: 0.50, fontSize: 11.5, color: C.INK, valign: "middle" });
    });

    addText(s, "保全、任せてください（S-Imager プレゼン用）　この物語はフィクションのようで実際に起こった悲劇です", { x: 0.45, y: 7.16, w: 8.5, h: 0.24, fontSize: 9.5, color: C.MUTED, valign: "middle" });
    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.16, w: 1.08, h: 0.24, fontSize: 10, bold: true, color: C.MUTED, align: "right", valign: "middle" });
    s.addNotes(
      "失敗事例ではなく、毎回の手間を省く便利な点です。定番の FTK Imager は分割サイズの初期値が 1500 MB のため、大きなディスクでは数百個のファイルに分かれ、取得のたびに容量を書き換えることになります。S-Imager は最初から 50 GiB（51200 MiB）になっているので、容量は触らずにそのまま開始できます。FAT32 の保存先なら 4095 MiB など、組織で決まった値があるときは「初期設定」タブで 1 回保存すれば、次の起動から全員その値で始まります。各自が画面で変えた値も次回そのまま使われます。"
    );
  }

  // =========================================================================
  // Slide 51: 総括テーブル「悪いのは人ではなく、落とし穴」
  // =========================================================================
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.LIGHT };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 13.333, h: 0.08, fill: { color: C.NAVY }, line: { color: C.NAVY, width: 0 } });

    addPill(pres, s, 0.45, 0.22, 1.35, 0.42, "総まとめ", C.NAVY, C.WHITE, 13.5);
    addText(s, "悪いのは人ではなく、落とし穴 ── 「現場の判断」を画面に入れた", {
      x: 1.95,
      y: 0.18,
      w: 10.9,
      h: 0.52,
      fontSize: 22.5,
      bold: true,
      color: C.NAVY,
      valign: "middle",
    });

    const th = (t) => ({
      text: t,
      options: { bold: true, color: C.WHITE, fill: { color: C.NAVY }, fontSize: 12, align: "center", valign: "middle" },
    });
    const td = (t, opt = {}) => ({
      text: t,
      options: Object.assign({ fontSize: 10.8, color: C.INK, valign: "middle" }, opt),
    });
    const badgeCell = (t, col, bg) => ({
      text: t,
      options: { bold: true, fontSize: 11.2, color: col, fill: { color: bg }, align: "center", valign: "middle" },
    });

    const tableRows = [
      [th("話"), th("まじめにやったこと"), th("細かく起きた落とし穴"), th("S-Imager なら（簡単な解決）"), th("対応")],
      [
        td("第 1 話\n保存先", { bold: true, align: "center", color: C.NAVY }),
        td("探しやすいデスクトップを選択"),
        td("C:（証拠ディスク自身）の削除痕跡を上書き破壊", { color: C.RED_DARK, bold: true }),
        td("物理ディスクまで自動照合し、開始前にブロック", { color: C.GREEN, bold: true }),
        badgeCell("○ 自動", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 2 話\nUSB確認", { bold: true, align: "center", color: C.NAVY }),
        td("重要そうな USB を挿して中身確認"),
        td("自動マウント・一時ファイル書込みで削除証拠が消滅", { color: C.RED_DARK, bold: true }),
        td("挿す前に USB ライトブロッカー＋「中身を表示」で直接確認", { color: C.GREEN, bold: true }),
        badgeCell("○ 遮断", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 3 話\n待ち時間", { bold: true, align: "center", color: C.NAVY }),
        td("夜 8 時・6 台目、待ち時間に書類作成"),
        td("電源設定の変え忘れでスリープ → USB 切断停止。眠らせなければ放置中にトリム", { color: C.RED_DARK, bold: true }),
        td("設定変更なしで眠らせず、次回トリムを予測し近ければ最適化も止める。完了・異常は声で通知", { color: C.GREEN, bold: true }),
        badgeCell("○ 自動", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 4 話\n台数", { bold: true, align: "center", color: C.NAVY }),
        td("一覧 1 行目の Drive0 だけ取得し撤収"),
        td("2 行目の内蔵 Drive1（D:）を現場に置き去り", { color: C.RED_DARK, bold: true }),
        td("実行元の印と接続方式で内蔵 2 台を可視化（一括は S-One）", { color: C.NAVY, bold: true }),
        badgeCell("△ 可視化", C.AMBER, C.AMBER_BG),
      ],
      [
        td("第 5 話\n暗号化・鍵", { bold: true, align: "center", color: C.NAVY }),
        td("物理取得後、回復キーを取ったつもりで電源断"),
        td("RAM 上の復号鍵（BitLocker・アプリ）が消滅し解読不能", { color: C.RED_DARK, bold: true }),
        td("メモリ → 回復キー・鍵照合 → 復号済み → ディスクを 1 回で取得", { color: C.GREEN, bold: true }),
        badgeCell("○ 自動", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 6 話\n障害媒体", { bold: true, align: "center", color: C.NAVY }),
        td("エラー媒体に慣れない ddrescue を実行"),
        td("入力と出力（I/O）を逆に打ち、救出どころか証拠を上書き消滅", { color: C.RED_DARK, bold: true }),
        td("「レスキュー保全」で逆書き防止＋SDカードの断線・瞬断も照合再開", { color: C.GREEN, bold: true }),
        badgeCell("○ 画面", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 7 話\n履歴照合", { bold: true, align: "center", color: C.NAVY }),
        td("PC と USB 媒体を保全し USB 現物を返却"),
        td("PC のレジストリ接続履歴と照合時、ログが 0 埋めで立証不能", { color: C.RED_DARK, bold: true }),
        td("レジストリと同じ形式の USB インスタンス ID まで自動記録", { color: C.GREEN, bold: true }),
        badgeCell("○ 自動", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 8 話\n機器情報", { bold: true, align: "center", color: C.NAVY }),
        td("保全後、ラベルを見て機器保全メモに手書き"),
        td("機器名 UNITCOM を UNTICOM と誤記。PC 返却後で確かめ直せない", { color: C.RED_DARK, bold: true }),
        td("ラベルは写真、シリアル・MAC・時計のずれは保全後に自動で記録", { color: C.GREEN, bold: true }),
        badgeCell("○ 自動", C.GREEN, C.GREEN_BG),
      ],
      [
        td("第 9 話\n分散保存", { bold: true, align: "center", color: C.NAVY }),
        td("1 本に見える RAID・高速 SSD を 1 台へ保存"),
        td("保存先 1 台の書込速度・空き容量が天井になり時間切れ", { color: C.RED_DARK, bold: true }),
        td("詰まれば 2 台を声で勧め、AFF4 分散保存で複数ドライブへ同時書込", { color: C.GREEN, bold: true }),
        badgeCell("◎ 高速", C.BLUE, C.BLUE_BG),
      ],
      [
        td("追加機能\n自動高速化", { bold: true, align: "center", color: C.BLUE, fill: { color: "F0F7FF" } }),
        td("マルチコア並列＋ワーカー数・キュー調整", { fill: { color: "F0F7FF" } }),
        td("定番は 1 コア固定、手動指定も媒体ごとに最適値が異なり困難", { color: C.MUTED, bold: true, fill: { color: "F0F7FF" } }),
        td("既定オンの「自動最適化」が取得中に実測して通常より高速取得", { color: C.BLUE, bold: true, fill: { color: "F0F7FF" } }),
        badgeCell("◎ 高速", C.BLUE, C.BLUE_BG),
      ],
      [
        td("追加機能\n既定値", { bold: true, align: "center", color: C.AMBER, fill: { color: "FFFBF2" } }),
        td("取得のたびに分割サイズを書き換え", { fill: { color: "FFFBF2" } }),
        td("FTK Imager の初期値 1500 MB では数百個に分かれ、毎回の変更が手間", { color: C.MUTED, bold: true, fill: { color: "FFFBF2" } }),
        td("初期値が 50 GiB でそのまま開始。組織の値は「初期設定」で 1 回保存", { color: C.AMBER, bold: true, fill: { color: "FFFBF2" } }),
        badgeCell("◎ 便利", C.AMBER, C.AMBER_BG),
      ],
    ];

    s.addTable(tableRows, {
      x: 0.45,
      y: 0.80,
      w: 12.43,
      colW: [1.32, 2.42, 3.60, 4.04, 1.05],
      rowH: [0.38, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44, 0.44],
      fontFace: FONT,
      border: { type: "solid", pt: 0.75, color: "CBD5E1" },
      fill: { color: C.WHITE },
      margin: [0.02, 0.08, 0.02, 0.08],
      lang: "ja-JP",
    });

    addBox(pres, s, 0.45, 6.28, 12.43, 0.68, { fill: C.NAVY, line: C.NAVY, radius: 0.10 });
    addText(s, "知識の差を、人ではなく「道具の設計」で埋める ── だから初めての現場でも迷わない", {
      x: 0.65,
      y: 6.29,
      w: 12.03,
      h: 0.68,
      fontSize: 18,
      bold: true,
      color: "FFD166",
      align: "center",
      valign: "middle",
    });

    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.16, w: 1.08, h: 0.24, fontSize: 10, bold: true, color: C.MUTED, align: "right" });
    s.addNotes(
      "全9話と追加機能のまとめです。デキ太がやろうとしたことは、どれもまじめな判断でした。悪いのは人ではなく、判断をすべて人まかせにしていた環境です。S-Imager はその判断を画面と自動処理に入れ、簡単な操作だけで失敗を防ぎ、さらに自動最適化で通常より速く取得でき、分割サイズも初期値のままで済むため、毎回容量を書き換える必要もありません。"
    );
  }

  // =========================================================================
  // Slide 52: クロージング
  // =========================================================================
  {
    no++;
    const s = pres.addSlide();
    s.background = { color: C.NAVY };

    s.addShape(pres.shapes.RECTANGLE, {
      x: 0,
      y: 0,
      w: 0.18,
      h: 7.5,
      fill: { color: C.GREEN_BRIGHT },
      line: { color: C.GREEN_BRIGHT, width: 0 },
    });

    const standImg = await renderMangaPanel("summary_0", 4.15, 6.25, {
      borderColor: "#FFFFFF",
      borderWidth: 8,
      position: "top",
    });
    s.addImage({ data: standImg, x: 0.65, y: 0.62, w: 4.15, h: 6.25 });

    addPill(pres, s, 5.25, 0.78, 3.35, 0.44, "S-Imager  ／  S-One Imager", C.GREEN_BRIGHT, C.WHITE, 13.5);

    addText(s, "やる気を、\nちゃんと結果に。", {
      x: 5.25,
      y: 1.42,
      w: 7.5,
      h: 1.75,
      fontSize: 46,
      bold: true,
      color: C.WHITE,
      valign: "middle",
    });

    addText(s, "複雑な失敗の連鎖を、シンプルな 1 ステップで過去にする。", {
      x: 5.25,
      y: 3.22,
      w: 7.5,
      h: 0.48,
      fontSize: 18.5,
      bold: true,
      color: "FFD166",
      valign: "middle",
    });

    const promises = [
      ["shield", C.RED, "失敗させない", "証拠への上書き・USB接続時の自動書込み・スリープをブロック"],
      ["key", C.AMBER_BRIGHT, "取りこぼさない", "電源を切る前に、メモリ・回復キー照合・復号済み・機器情報まで 1 回で確保"],
      ["ring", C.GREEN_BRIGHT, "迷わせない", "不良セクタ・SDカード断線の救出も USB 記録も、いつもの画面で完結"],
      ["tach", C.BLUE, "待たせない", "高速 RAID・NVMe は AFF4 分散保存で同時書込、ワーカー数も自動最適化"],
    ];
    promises.forEach(([ic, col, ttl, sub], idx) => {
      const py = 3.84 + idx * 0.76;
      addBox(pres, s, 5.25, py, 7.45, 0.66, { fill: C.NAVY_SUB, line: "35518A", lineWidth: 1.5, radius: 0.10 });
      addIconBadge(pres, s, ic, 5.43, py + 0.10, 0.46, col);
      addText(s, ttl, { x: 6.06, y: py, w: 1.95, h: 0.66, fontSize: 16, bold: true, color: C.WHITE, valign: "middle" });
      addText(s, sub, { x: 8.05, y: py, w: 4.50, h: 0.66, fontSize: 13, color: "E2E8F0", valign: "middle" });
    });

    addText(s, `${no} / ${TOTAL}`, { x: 11.8, y: 7.12, w: 1.08, h: 0.24, fontSize: 10, color: "94A3B8", align: "right" });
    s.addNotes(
      "以上で終了です。やる気のある現場の担当者が、落とし穴にはまらず確実に制限時間内で証拠を持ち帰れるよう、S-Imager は『失敗させない・取りこぼさない・迷わせない・待たせない』を画面の中で実現します。"
    );
  }

  console.log(`Total slides built: ${no}`);

  await pres.writeFile({ fileName: OUT });
  // OOXML 互換性のため空ディレクトリエントリを除去
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT), { createFolders: false });
  for (const k of Object.keys(zip.files)) {
    if (zip.files[k].dir) delete zip.files[k];
  }
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("Saved:", OUT);
}

build().catch((err) => {
  console.error(err);
  process.exit(1);
});
