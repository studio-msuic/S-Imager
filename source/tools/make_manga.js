// ストーリー版の全 5 話を漫画のコマ割りで描く。絵は SVG、文字は PowerPoint の文字（編集できる）。
// 実行: NODE_PATH=<npm root -g> node tools/make_manga.js <出力.pptx> [color]
const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");
const sharp = require("sharp");

const OUT = path.resolve(process.argv[2]);
const COLOR = process.argv[3] === "color";
const FONT = "BIZ UDPゴシック";
const W = 1600, H = 900, PX = 120;
const GREEN = "#1F9D55", BLUE = "#1E5BD8", RED = "#C62828";
const K = COLOR
  ? { suit: "#2B3A67", skin: "#F6D5B5", hair: "#3B2A20", tie: "#C0392B", wall: "#F3E8D6", desk: "#C49A6C", dim: "#4B5675", zz: "#FFFFFF", shock: "#FFF1A8", win: "#BFE1FF", drop: "#BFE3FF", stick: "#3A6EA5", over: "#C62828", pcb: "#2E7D4F", key: "#E0A800", head: 1 }
  : { suit: "#2E3440", skin: "#fff", hair: "#1a1a1a", tie: "#555", wall: "url(#toneLight)", desk: "url(#tone)", dim: "url(#tone)", zz: "#000", shock: "#fff", win: "#fff", drop: "#fff", stick: "#555", over: "#222", pcb: "#666", key: "#888", head: 1 };
const GBG = "#E8F5EE", GDESK = "#CFE9DA";

const GRID6 = [
  { x: 30, y: 90, w: 500, h: 385 }, { x: 550, y: 90, w: 500, h: 385 }, { x: 1070, y: 90, w: 500, h: 385 },
  { x: 30, y: 495, w: 500, h: 385 }, { x: 550, y: 495, w: 500, h: 385 }, { x: 1070, y: 495, w: 500, h: 385 },
];
const GRID5 = GRID6.slice(0, 4).concat([{ x: 550, y: 495, w: 1020, h: 385 }]);
const GRID4 = [0, 1].flatMap((r) => [0, 1].map((c) => ({ x: 30 + c * 780, y: 90 + r * 405, w: 760, h: 385 })));

// ---------- 絵の部品 ----------
function chara(cx, cy, s, expr) {
  const k = (v) => (v * s).toFixed(1);
  let g = "";
  g += `<path d="M${cx - 80 * s},${cy + 190 * s} L${cx - 70 * s},${cy + 95 * s} Q${cx},${cy + 62 * s} ${cx + 70 * s},${cy + 95 * s} L${cx + 80 * s},${cy + 190 * s} Z" fill="${K.suit}" stroke="#000" stroke-width="3"/>`;
  g += `<polygon points="${cx - 20 * s},${cy + 70 * s} ${cx + 20 * s},${cy + 70 * s} ${cx},${cy + 130 * s}" fill="#fff" stroke="#000" stroke-width="2"/>`;
  g += `<polygon points="${cx - 7 * s},${cy + 76 * s} ${cx + 7 * s},${cy + 76 * s} ${cx + 9 * s},${cy + 122 * s} ${cx},${cy + 132 * s} ${cx - 9 * s},${cy + 122 * s}" fill="${K.tie}" stroke="#000" stroke-width="1.5"/>`;
  g += `<rect x="${cx - 12 * s}" y="${cy + 35 * s}" width="${k(24)}" height="${k(38)}" fill="${K.skin}" stroke="#000" stroke-width="2.5"/>`;
  g += `<g transform="translate(${cx},${cy + (K.head - 1) * 25 * s}) scale(${K.head}) translate(${-cx},${-cy})">`;
  g += `<ellipse cx="${cx - 44 * s}" cy="${cy + 8 * s}" rx="${k(7)}" ry="${k(11)}" fill="${K.skin}" stroke="#000" stroke-width="2.5"/>`;
  g += `<ellipse cx="${cx + 44 * s}" cy="${cy + 8 * s}" rx="${k(7)}" ry="${k(11)}" fill="${K.skin}" stroke="#000" stroke-width="2.5"/>`;
  g += `<ellipse cx="${cx}" cy="${cy}" rx="${k(44)}" ry="${k(52)}" fill="${K.skin}" stroke="#000" stroke-width="3"/>`;
  g += `<path d="M${cx - 47 * s},${cy + 2 * s} C${cx - 55 * s},${cy - 62 * s} ${cx + 52 * s},${cy - 70 * s} ${cx + 48 * s},${cy + 2 * s} C${cx + 38 * s},${cy - 28 * s} ${cx + 5 * s},${cy - 38 * s} ${cx - 14 * s},${cy - 30 * s} C${cx - 25 * s},${cy - 24 * s} ${cx - 40 * s},${cy - 14 * s} ${cx - 47 * s},${cy + 2 * s} Z" fill="${K.hair}"/>`;
  const eL = cx - 17 * s, eR = cx + 17 * s, eY = cy + 8 * s;
  const line = (d, w) => `<path d="${d}" fill="none" stroke="#000" stroke-width="${w || 2.5}" stroke-linecap="round"/>`;
  if (expr === "determined") {
    g += `<ellipse cx="${eL}" cy="${eY}" rx="${k(5)}" ry="${k(8)}"/><ellipse cx="${eR}" cy="${eY}" rx="${k(5)}" ry="${k(8)}"/>`;
    g += line(`M${eL - 10 * s},${eY - 9 * s} L${eL + 8 * s},${eY - 16 * s}`) + line(`M${eR - 8 * s},${eY - 16 * s} L${eR + 10 * s},${eY - 9 * s}`);
    g += line(`M${cx - 9 * s},${cy + 30 * s} Q${cx},${cy + 36 * s} ${cx + 9 * s},${cy + 30 * s}`);
  } else if (expr === "down") {
    g += line(`M${eL - 7 * s},${eY + 2 * s} Q${eL},${eY + 7 * s} ${eL + 7 * s},${eY + 2 * s}`, 3) + line(`M${eR - 7 * s},${eY + 2 * s} Q${eR},${eY + 7 * s} ${eR + 7 * s},${eY + 2 * s}`, 3);
    g += line(`M${eL - 9 * s},${eY - 12 * s} L${eL + 8 * s},${eY - 11 * s}`) + line(`M${eR - 8 * s},${eY - 11 * s} L${eR + 9 * s},${eY - 12 * s}`);
    g += line(`M${cx - 6 * s},${cy + 31 * s} L${cx + 6 * s},${cy + 31 * s}`);
  } else if (expr === "puzzled") {
    g += `<ellipse cx="${eL}" cy="${eY}" rx="${k(4.5)}" ry="${k(7)}"/><ellipse cx="${eR}" cy="${eY}" rx="${k(4.5)}" ry="${k(7)}"/>`;
    g += line(`M${eL - 9 * s},${eY - 17 * s} L${eL + 8 * s},${eY - 12 * s}`) + line(`M${eR - 8 * s},${eY - 12 * s} L${eR + 9 * s},${eY - 17 * s}`);
    g += line(`M${cx - 9 * s},${cy + 33 * s} Q${cx - 3 * s},${cy + 28 * s} ${cx + 2 * s},${cy + 33 * s} Q${cx + 6 * s},${cy + 37 * s} ${cx + 10 * s},${cy + 32 * s}`);
  } else if (expr === "shock") {
    g += `<circle cx="${eL}" cy="${eY}" r="${k(10)}" fill="#fff" stroke="#000" stroke-width="2.5"/><circle cx="${eR}" cy="${eY}" r="${k(10)}" fill="#fff" stroke="#000" stroke-width="2.5"/>`;
    g += `<circle cx="${eL}" cy="${eY}" r="${k(2.5)}"/><circle cx="${eR}" cy="${eY}" r="${k(2.5)}"/>`;
    g += line(`M${eL - 10 * s},${eY - 20 * s} Q${eL},${eY - 26 * s} ${eL + 9 * s},${eY - 20 * s}`) + line(`M${eR - 9 * s},${eY - 20 * s} Q${eR},${eY - 26 * s} ${eR + 10 * s},${eY - 20 * s}`);
    g += `<ellipse cx="${cx}" cy="${cy + 33 * s}" rx="${k(8)}" ry="${k(11)}" fill="#000"/>`;
    for (let i = -3; i <= 3; i++) g += `<line x1="${cx + i * 7 * s}" y1="${cy - 26 * s}" x2="${cx + i * 7 * s}" y2="${cy - 10 * s}" stroke="#000" stroke-width="1.6" opacity="0.7"/>`;
    g += `<path d="M${cx + 52 * s},${cy - 22 * s} Q${cx + 44 * s},${cy - 6 * s} ${cx + 52 * s},${cy - 2 * s} Q${cx + 60 * s},${cy - 6 * s} ${cx + 52 * s},${cy - 22 * s} Z" fill="${K.drop}" stroke="#000" stroke-width="2"/>`;
  } else {
    g += line(`M${eL - 7 * s},${eY + 3 * s} Q${eL},${eY - 6 * s} ${eL + 7 * s},${eY + 3 * s}`, 3) + line(`M${eR - 7 * s},${eY + 3 * s} Q${eR},${eY - 6 * s} ${eR + 7 * s},${eY + 3 * s}`, 3);
    g += line(`M${cx - 13 * s},${cy + 27 * s} Q${cx},${cy + 41 * s} ${cx + 13 * s},${cy + 27 * s}`, 3);
  }
  return g + "</g>";
}

function arm(x1, y1, x2, y2, s) {
  const d = `M${x1},${y1} Q${(x1 + x2) / 2},${Math.max(y1, y2) + 30 * s} ${x2},${y2}`;
  return `<path d="${d}" fill="none" stroke="#000" stroke-width="${26 * s}" stroke-linecap="round"/><path d="${d}" fill="none" stroke="${K.suit}" stroke-width="${21 * s}" stroke-linecap="round"/>` +
    `<circle cx="${x2}" cy="${y2}" r="${11 * s}" fill="${K.skin}" stroke="#000" stroke-width="2.5"/>`;
}

function lockIcon(cx, cy, r, col) {
  return `<path d="M${cx - 0.6 * r},${cy - 0.2 * r} V${cy - 0.75 * r} A${0.6 * r} ${0.6 * r} 0 0 1 ${cx + 0.6 * r},${cy - 0.75 * r} V${cy - 0.2 * r}" fill="none" stroke="#000" stroke-width="${0.32 * r}"/>` +
    `<path d="M${cx - 0.6 * r},${cy - 0.2 * r} V${cy - 0.75 * r} A${0.6 * r} ${0.6 * r} 0 0 1 ${cx + 0.6 * r},${cy - 0.75 * r} V${cy - 0.2 * r}" fill="none" stroke="${col}" stroke-width="${0.2 * r}"/>` +
    `<rect x="${cx - r}" y="${cy - 0.3 * r}" width="${2 * r}" height="${1.5 * r}" rx="${0.15 * r}" fill="${col}" stroke="#000" stroke-width="2.5"/>` +
    `<circle cx="${cx}" cy="${cy + 0.3 * r}" r="${0.18 * r}" fill="#000"/><rect x="${cx - 0.07 * r}" y="${cy + 0.35 * r}" width="${0.14 * r}" height="${0.4 * r}" fill="#000"/>`;
}

function keyIcon(cx, cy, s, col, op) {
  return `<g opacity="${op == null ? 1 : op}"><circle cx="${cx - 26 * s}" cy="${cy}" r="${15 * s}" fill="${col}" stroke="#000" stroke-width="2.5"/><circle cx="${cx - 26 * s}" cy="${cy}" r="${5 * s}" fill="#fff" stroke="#000" stroke-width="1.5"/>` +
    `<rect x="${cx - 12 * s}" y="${cy - 5 * s}" width="${46 * s}" height="${10 * s}" fill="${col}" stroke="#000" stroke-width="2.5"/>` +
    `<rect x="${cx + 20 * s}" y="${cy + 5 * s}" width="${7 * s}" height="${10 * s}" fill="${col}" stroke="#000" stroke-width="2"/><rect x="${cx + 8 * s}" y="${cy + 5 * s}" width="${7 * s}" height="${7 * s}" fill="${col}" stroke="#000" stroke-width="2"/></g>`;
}

function screenArt(ix, iy, iw, ih, state) {
  if (state === "dark") return `<rect x="${ix}" y="${iy}" width="${iw}" height="${ih}" fill="#0b0b0b"/><path d="M${ix + iw * 0.55},${iy} L${ix + iw * 0.35},${iy + ih}" stroke="#2a2a2a" stroke-width="${iw * 0.08}"/>`;
  const sim = ["simager", "block", "list3", "list3t", "sprogress", "bitwarn"].includes(state);
  let g = `<rect x="${ix}" y="${iy}" width="${iw}" height="${ih}" fill="#fff"/>`;
  if (state === "desktopfile") {
    g = `<rect x="${ix}" y="${iy}" width="${iw}" height="${ih}" fill="#9CC3E6"/>`;
    for (let i = 0; i < 3; i++) g += `<rect x="${ix + iw * 0.06}" y="${iy + ih * (0.1 + i * 0.25)}" width="${iw * 0.1}" height="${ih * 0.16}" fill="#fff" stroke="#333" stroke-width="1"/>`;
    const fx = ix + iw * 0.45, fy = iy + ih * 0.22, fw = iw * 0.3, fh = ih * 0.6;
    g += `<path d="M${fx},${fy} H${fx + fw * 0.7} L${fx + fw},${fy + fh * 0.22} V${fy + fh} H${fx} Z" fill="#fff" stroke="#000" stroke-width="2"/>`;
    g += `<text x="${fx + fw / 2}" y="${fy + fh * 0.7}" font-family="Arial" font-weight="bold" font-size="${fh * 0.28}" text-anchor="middle" fill="#000">E01</text>`;
    return g;
  }
  g += `<rect x="${ix}" y="${iy}" width="${iw}" height="${ih * 0.16}" fill="${sim ? BLUE : "#555"}"/>`;
  const bar = (frac, col) => {
    const bx = ix + iw * 0.1, by = iy + ih * 0.55, bw = iw * 0.8, bh = Math.max(8, ih * 0.1);
    return `<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#fff" stroke="#000" stroke-width="1.5"/><rect x="${bx}" y="${by}" width="${bw * frac}" height="${bh}" fill="${col}"/>`;
  };
  const lines = () => [0.32, 0.42].map((f, i) => `<rect x="${ix + iw * 0.1}" y="${iy + ih * f}" width="${iw * (i ? 0.45 : 0.6)}" height="${Math.max(3, ih * 0.04)}" fill="#bbb"/>`).join("");
  const check = (col) => {
    const tx = ix + iw * 0.5, ty = iy + ih * 0.8, r = ih * 0.1;
    return `<circle cx="${tx}" cy="${ty}" r="${r}" fill="${col}"/><path d="M${tx - r * 0.5},${ty} L${tx - r * 0.1},${ty + r * 0.4} L${tx + r * 0.55},${ty - r * 0.4}" fill="none" stroke="#fff" stroke-width="${r * 0.28}" stroke-linecap="round"/>`;
  };
  const rows = (n, hi, sel, noBar) => {
    let r = "";
    for (let i = 0; i < n; i++) {
      const ry = iy + ih * (0.24 + i * 0.22), rh = ih * 0.17, rx0 = ix + iw * 0.06, rw = iw * 0.88;
      r += `<rect x="${rx0}" y="${ry}" width="${rw}" height="${rh}" fill="${i === sel ? "#CFE2FF" : "#F2F2F2"}" stroke="${i === sel ? BLUE : "#999"}" stroke-width="1.5"/>`;
      if (hi) {
        r += `<circle cx="${rx0 + rh * 0.55}" cy="${ry + rh / 2}" r="${rh * 0.36}" fill="${BLUE}"/><text x="${rx0 + rh * 0.55}" y="${ry + rh * 0.72}" font-family="Arial" font-weight="bold" font-size="${rh * 0.55}" text-anchor="middle" fill="#fff">${i + 1}</text>`;
      } else {
        r += `<rect x="${rx0 + rw * 0.04}" y="${ry + rh * 0.2}" width="${rh * 0.8}" height="${rh * 0.6}" fill="#666"/>`;
      }
      if (!noBar && !(!hi && i === sel)) r += `<rect x="${rx0 + rw * 0.2}" y="${ry + rh * 0.4}" width="${rw * (0.5 - i * 0.08)}" height="${rh * 0.2}" fill="#999"/>`;
      if (hi && i === n - 1) r += `<rect x="${rx0 + rw * 0.74}" y="${ry + rh * 0.18}" width="${rw * 0.22}" height="${rh * 0.64}" rx="3" fill="${GREEN}"/>`;
    }
    return r;
  };
  if (state === "progress") g += lines() + bar(0.45, "#666");
  if (state === "sprogress") g += lines() + bar(0.45, BLUE);
  if (state === "folder2") g += rows(3, false, 2);
  if (state === "list3t") g += rows(3, true, -1, true);
  if (state === "bitwarn") {
    g += `<rect x="${ix + iw * 0.08}" y="${iy + ih * 0.3}" width="${iw * 0.84}" height="${ih * 0.5}" fill="#FFF4DC" stroke="#B26A00" stroke-width="2"/>`;
    g += lockIcon(ix + iw * 0.25, iy + ih * 0.55, ih * 0.13, "#E0A800");
    g += `<rect x="${ix + iw * 0.42}" y="${iy + ih * 0.45}" width="${iw * 0.4}" height="${ih * 0.06}" fill="#B26A00"/><rect x="${ix + iw * 0.42}" y="${iy + ih * 0.6}" width="${iw * 0.3}" height="${ih * 0.06}" fill="#B26A00" opacity="0.6"/>`;
  }
  if (state === "readable") {
    for (let i = 0; i < 5; i++) {
      const ry = iy + ih * (0.25 + i * 0.14), ind = i === 0 ? 0 : iw * 0.06;
      g += `<path d="M${ix + iw * 0.06 + ind},${ry} h${iw * 0.03} l${iw * 0.015},${ih * 0.025} h${iw * 0.035} v${ih * 0.075} h${-iw * 0.08} Z" fill="#F2C14E" stroke="#8a6d1f" stroke-width="1"/>`;
      g += `<rect x="${ix + iw * 0.17 + ind}" y="${ry + ih * 0.03}" width="${iw * (0.45 - (i % 3) * 0.08)}" height="${ih * 0.04}" fill="#888"/>`;
    }
  }
  if (state === "done") g += lines() + bar(1, "#666") + check("#555");
  if (state === "stopped") {
    g += lines() + bar(0.45, RED);
    const tx = ix + iw * 0.5, ty = iy + ih * 0.73, r = ih * 0.12;
    g += `<polygon points="${tx},${ty - r} ${tx + r * 1.1},${ty + r * 0.8} ${tx - r * 1.1},${ty + r * 0.8}" fill="${RED}"/><rect x="${tx - r * 0.1}" y="${ty - r * 0.45}" width="${r * 0.2}" height="${r * 0.7}" fill="#fff"/><circle cx="${tx}" cy="${ty + r * 0.5}" r="${r * 0.12}" fill="#fff"/>`;
  }
  if (state === "simager") g += lines() + bar(1, GREEN) + check(GREEN);
  if (state === "lock") g += lockIcon(ix + iw / 2, iy + ih * 0.55, ih * 0.2, "#E0A800");
  if (state === "encrypted") {
    let seed = 11;
    const rnd = () => { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
    const cw = iw / 14, ch = ih / 9;
    for (let r = 1; r < 9; r++) for (let c = 0; c < 14; c++) if (rnd() > 0.35) g += `<rect x="${ix + c * cw + 1}" y="${iy + r * ch + 1}" width="${cw * (0.3 + rnd() * 0.6)}" height="${ch * 0.45}" fill="#9a9a9a"/>`;
    g += lockIcon(ix + iw / 2, iy + ih * 0.58, ih * 0.17, "#E0A800");
  }
  if (state === "folder") g += rows(3, false, 1);
  if (state === "list2") g += rows(2, false, 0);
  if (state === "list3") g += rows(3, true, -1);
  if (state === "drives") {
    const dx = ix + iw * 0.1, dy = iy + ih * 0.35, dw = iw * 0.22, dh = ih * 0.3;
    g += `<rect x="${dx}" y="${dy}" width="${dw}" height="${dh}" rx="3" fill="#ddd" stroke="#333" stroke-width="1.5"/><rect x="${dx + dw * 0.1}" y="${dy + dh * 0.65}" width="${dw * 0.8}" height="${dh * 0.15}" fill="${BLUE}"/>`;
    g += `<text x="${dx + dw / 2}" y="${dy + dh * 0.5}" font-family="Arial" font-weight="bold" font-size="${dh * 0.4}" text-anchor="middle" fill="#000">C:</text>`;
    g += `<rect x="${dx + dw * 1.4}" y="${dy + dh * 0.3}" width="${iw * 0.4}" height="${dh * 0.14}" fill="#bbb"/>`;
  }
  if (state === "block") {
    const by = iy + ih * 0.32, bh = ih * 0.45;
    g += `<rect x="${ix + iw * 0.08}" y="${by}" width="${iw * 0.84}" height="${bh}" fill="#FDECEC" stroke="${RED}" stroke-width="2"/>`;
    const cx = ix + iw * 0.22, cy = by + bh / 2, r = bh * 0.3;
    g += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${RED}" stroke-width="${r * 0.3}"/><line x1="${cx - r * 0.7}" y1="${cy - r * 0.7}" x2="${cx + r * 0.7}" y2="${cy + r * 0.7}" stroke="${RED}" stroke-width="${r * 0.3}"/>`;
    g += `<rect x="${ix + iw * 0.38}" y="${cy - bh * 0.18}" width="${iw * 0.46}" height="${bh * 0.1}" fill="${RED}"/><rect x="${ix + iw * 0.38}" y="${cy + bh * 0.06}" width="${iw * 0.34}" height="${bh * 0.1}" fill="${RED}" opacity="0.6"/>`;
  }
  return g;
}

function laptop(x, y, w, state) {
  const hs = w * 0.62;
  let g = `<rect x="${x}" y="${y}" width="${w}" height="${hs}" rx="6" fill="#222" stroke="#000" stroke-width="3"/>`;
  g += screenArt(x + 8, y + 8, w - 16, hs - 16, state);
  const b = w * 0.12;
  g += `<polygon points="${x - 10},${y + hs} ${x + w + 10},${y + hs} ${x + w + 30},${y + hs + b} ${x - 30},${y + hs + b}" fill="#c8c8c8" stroke="#000" stroke-width="3"/>`;
  g += `<rect x="${x + w * 0.38}" y="${y + hs + b * 0.55}" width="${w * 0.24}" height="${b * 0.25}" rx="3" fill="#9a9a9a"/>`;
  return g;
}

function monitor(x, y, w, state) {
  const hs = w * 0.6;
  let g = `<rect x="${x + w * 0.44}" y="${y + hs}" width="${w * 0.12}" height="${w * 0.14}" fill="#555" stroke="#000" stroke-width="2.5"/>`;
  g += `<rect x="${x + w * 0.28}" y="${y + hs + w * 0.13}" width="${w * 0.44}" height="${w * 0.04}" rx="4" fill="#555" stroke="#000" stroke-width="2.5"/>`;
  g += `<rect x="${x}" y="${y}" width="${w}" height="${hs}" rx="6" fill="#222" stroke="#000" stroke-width="3"/>`;
  return g + screenArt(x + 9, y + 9, w - 18, hs - 18, state);
}

function hdd(x, y, w, h, on) {
  let g = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w * 0.08}" fill="#333" stroke="#000" stroke-width="3"/>`;
  g += `<rect x="${x + w * 0.1}" y="${y + h * 0.15}" width="${w * 0.8}" height="${h * 0.08}" fill="#4a4a4a"/>`;
  const lx = x + w * 0.82, ly = y + h * 0.82, r = Math.max(4, w * 0.045);
  if (on) g += `<circle cx="${lx}" cy="${ly}" r="${r * 2.6}" fill="#7CFC7C" opacity="0.35"/><circle cx="${lx}" cy="${ly}" r="${r}" fill="#3CDC3C"/>`;
  else g += `<circle cx="${lx}" cy="${ly}" r="${r}" fill="#666" stroke="#111"/>`;
  return g;
}

function ram(x, y, w, fade) {
  const h = w * 0.28;
  let g = `<g opacity="${fade ? 0.35 : 1}"><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="3" fill="${K.pcb}" stroke="#000" stroke-width="2.5" ${fade ? 'stroke-dasharray="6 4"' : ""}/>`;
  for (let i = 0; i < 4; i++) g += `<rect x="${x + w * (0.07 + i * 0.23)}" y="${y + h * 0.15}" width="${w * 0.17}" height="${h * 0.5}" fill="#111"/>`;
  for (let i = 0; i < 14; i++) g += `<rect x="${x + w * (0.05 + i * 0.065)}" y="${y + h * 0.78}" width="${w * 0.035}" height="${h * 0.2}" fill="#D4AF37"/>`;
  return g + "</g>";
}

function usbStick(x, y, w) {
  const h = w * 0.34;
  return `<rect x="${x + w}" y="${y + h * 0.2}" width="${w * 0.28}" height="${h * 0.6}" fill="#ccc" stroke="#000" stroke-width="2.5"/><rect x="${x + w * 1.08}" y="${y + h * 0.35}" width="${w * 0.07}" height="${h * 0.1}" fill="#000"/><rect x="${x + w * 1.08}" y="${y + h * 0.55}" width="${w * 0.07}" height="${h * 0.1}" fill="#000"/>` +
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${h * 0.25}" fill="${K.stick}" stroke="#000" stroke-width="3"/><rect x="${x + w * 0.12}" y="${y + h * 0.3}" width="${w * 0.45}" height="${h * 0.4}" rx="3" fill="#fff" opacity="0.8"/>`;
}

function pcCase(x, y, w, h) {
  let g = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6" fill="#BFC5CC" stroke="#000" stroke-width="3"/>`;
  g += `<rect x="${x + w * 0.07}" y="${y + h * 0.06}" width="${w * 0.86}" height="${h * 0.88}" fill="#2A2E35" stroke="#000" stroke-width="2"/>`;
  const drive = (dy, hl) => `<rect x="${x + w * 0.2}" y="${dy}" width="${w * 0.6}" height="${h * 0.2}" rx="4" fill="${hl ? "#9AA3AD" : "#6B7280"}" stroke="#000" stroke-width="2.5"/><rect x="${x + w * 0.26}" y="${dy + h * 0.05}" width="${w * 0.3}" height="${h * 0.04}" fill="#444"/>`;
  g += drive(y + h * 0.15, false) + drive(y + h * 0.55, true);
  g += `<path d="M${x + w * 0.8},${y + h * 0.25} C${x + w * 0.9},${y + h * 0.3} ${x + w * 0.9},${y + h * 0.6} ${x + w * 0.8},${y + h * 0.65}" fill="none" stroke="#E53935" stroke-width="3"/>`;
  g += `<ellipse cx="${x + w * 0.5}" cy="${y + h * 0.65}" rx="${w * 0.42}" ry="${h * 0.17}" fill="none" stroke="${RED}" stroke-width="4" stroke-dasharray="10 6"/>`;
  return g;
}

function platter(cx, cy, r) {
  let g = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="#D9DDE2" stroke="#000" stroke-width="3"/>`;
  const kinds = ["used", "del", "over", "over", "del", "used", "del", "over", "used", "del", "del", "used"];
  const n = kinds.length, r0 = r * 0.42, r1 = r * 0.93;
  kinds.forEach((kd, i) => {
    const a0 = (i / n) * Math.PI * 2 + 0.03, a1 = ((i + 1) / n) * Math.PI * 2 - 0.03;
    const p = (a, rr) => `${cx + Math.cos(a) * rr},${cy + Math.sin(a) * rr}`;
    const fill = kd === "used" ? "#9AA3AD" : kd === "del" ? "url(#hatch)" : K.over;
    g += `<path d="M${p(a0, r1)} A${r1} ${r1} 0 0 1 ${p(a1, r1)} L${p(a1, r0)} A${r0} ${r0} 0 0 0 ${p(a0, r0)} Z" fill="${fill}" stroke="#000" stroke-width="1.5"/>`;
  });
  g += `<circle cx="${cx}" cy="${cy}" r="${r * 0.22}" fill="#aaa" stroke="#000" stroke-width="2.5"/><circle cx="${cx}" cy="${cy}" r="${r * 0.07}" fill="#000"/>`;
  return g;
}

function bolt(x, y, s) {
  return `<polygon points="${x},${y} ${x + 22 * s},${y} ${x + 10 * s},${y + 26 * s} ${x + 26 * s},${y + 26 * s} ${x - 4 * s},${y + 64 * s} ${x + 4 * s},${y + 34 * s} ${x - 10 * s},${y + 34 * s}" fill="${RED}" stroke="#000" stroke-width="2.5"/>`;
}

function arrowLine(x1, y1, x2, y2, col, w) {
  const a = Math.atan2(y2 - y1, x2 - x1), hl = w * 3.2;
  const bx = x2 - Math.cos(a) * hl, by = y2 - Math.sin(a) * hl;
  return `<line x1="${x1}" y1="${y1}" x2="${bx}" y2="${by}" stroke="${col}" stroke-width="${w}"/>` +
    `<polygon points="${x2},${y2} ${bx + Math.sin(a) * hl * 0.6},${by - Math.cos(a) * hl * 0.6} ${bx - Math.sin(a) * hl * 0.6},${by + Math.cos(a) * hl * 0.6}" fill="${col}"/>`;
}

function clock(cx, cy, r, hh, mm) {
  let g = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="#fff" stroke="#000" stroke-width="3"/>`;
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    g += `<line x1="${cx + Math.sin(a) * r * 0.8}" y1="${cy - Math.cos(a) * r * 0.8}" x2="${cx + Math.sin(a) * r * 0.92}" y2="${cy - Math.cos(a) * r * 0.92}" stroke="#000" stroke-width="2"/>`;
  }
  const ha = ((hh % 12) + mm / 60) / 12 * Math.PI * 2, ma = mm / 60 * Math.PI * 2;
  g += `<line x1="${cx}" y1="${cy}" x2="${cx + Math.sin(ha) * r * 0.5}" y2="${cy - Math.cos(ha) * r * 0.5}" stroke="#000" stroke-width="4" stroke-linecap="round"/>`;
  g += `<line x1="${cx}" y1="${cy}" x2="${cx + Math.sin(ma) * r * 0.75}" y2="${cy - Math.cos(ma) * r * 0.75}" stroke="#000" stroke-width="2.5" stroke-linecap="round"/>`;
  return g;
}

function clipboard(x, y, w, h) {
  let g = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6" fill="#8d7b68" stroke="#000" stroke-width="3"/>`;
  g += `<rect x="${x + w * 0.08}" y="${y + h * 0.12}" width="${w * 0.84}" height="${h * 0.82}" fill="#fff" stroke="#000" stroke-width="1.5"/>`;
  for (let i = 0; i < 5; i++) g += `<line x1="${x + w * 0.16}" y1="${y + h * (0.28 + i * 0.13)}" x2="${x + w * 0.84}" y2="${y + h * (0.28 + i * 0.13)}" stroke="#999" stroke-width="1.5"/>`;
  g += `<rect x="${x + w * 0.35}" y="${y - h * 0.04}" width="${w * 0.3}" height="${h * 0.1}" rx="3" fill="#777" stroke="#000" stroke-width="2"/>`;
  return g;
}

function speedLines(cx, cy, rIn) {
  let g = "", seed = 7;
  const rnd = () => { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
  for (let i = 0; i < 90; i++) {
    const a = (i / 90) * Math.PI * 2 + rnd() * 0.05, r0 = rIn + rnd() * 50;
    g += `<line x1="${cx + Math.cos(a) * r0}" y1="${cy + Math.sin(a) * r0}" x2="${cx + Math.cos(a) * 700}" y2="${cy + Math.sin(a) * 700}" stroke="#000" stroke-width="${(1 + rnd() * 2.5).toFixed(1)}"/>`;
  }
  return g;
}

function callout(x, y, w, h, col, tailX) {
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10" fill="#fff" stroke="${col}" stroke-width="2.5"/>` +
    `<polygon points="${tailX - 10},${y + h} ${tailX + 10},${y + h} ${tailX + 5},${y + h + 16}" fill="#fff" stroke="${col}" stroke-width="2.5"/><rect x="${tailX - 12}" y="${y + h - 4}" width="24" height="6" fill="#fff"/>`;
}

function bubbleSvg(b) {
  const { cx, cy, rx, ry, tx, ty } = b;
  const a = Math.atan2((ty - cy) / ry, (tx - cx) / rx), d = 0.22;
  const pt = (t, f) => [cx + Math.cos(t) * rx * f, cy + Math.sin(t) * ry * f];
  const [b1x, b1y] = pt(a - d, 1), [b2x, b2y] = pt(a + d, 1), [i1x, i1y] = pt(a - d, 0.85), [i2x, i2y] = pt(a + d, 0.85);
  return `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="#fff" stroke="#000" stroke-width="2.5"/>` +
    `<polygon points="${i1x},${i1y} ${b1x},${b1y} ${tx},${ty} ${b2x},${b2y} ${i2x},${i2y}" fill="#fff"/>` +
    `<path d="M${b1x},${b1y} L${tx},${ty} L${b2x},${b2y}" fill="none" stroke="#000" stroke-width="2.5" stroke-linejoin="round"/>`;
}

// ---------- ページの組み立て ----------
function page(title, rects, notes, badge) { return { title, rects, notes, badge, art: [], bub: [], cap: [], se: [], txt: [], over: [] }; }
function panel(pg, i, fn) { const p = pg.rects[i]; pg.art[i] = fn(p, (v) => p.x + v, (v) => p.y + v); }
function over(pg, i, fn) { const p = pg.rects[i]; pg.over.push(fn(p, (v) => p.x + v, (v) => p.y + v)); }
function bub(pg, i, cx, cy, rx, ry, tx, ty, text, o) {
  const p = pg.rects[i];
  pg.bub.push(Object.assign({ cx: p.x + cx, cy: p.y + cy, rx, ry, tx: p.x + tx, ty: p.y + ty, text, vert: true, size: 14 }, o || {}));
}
const textW = (text, size) => Math.max(...text.split("\n").map((l) => [...l].reduce((a, ch) => a + (ch.charCodeAt(0) < 0x100 ? 0.55 : 1), 0))) * size * PX / 72;
function cap(pg, i, x, y, w, h, text, o) {
  const p = pg.rects[i], size = (o && o.size) || 13, ww = Math.max(w, Math.ceil(textW(text, size) + 22));
  pg.cap.push(Object.assign({ x: p.x + Math.min(x, p.w - 8 - ww), y: p.y + y, w: ww, h, text }, o || {}));
}
function se(pg, i, x, y, w, h, text, size, rot) { const p = pg.rects[i]; pg.se.push({ x: p.x + x, y: p.y + y, w: Math.max(w, Math.ceil(textW(text, size) + 10)), h, text, size, rot: rot || 0 }); }
function txt(pg, i, x, y, w, h, text, o) { const p = pg.rects[i]; pg.txt.push(Object.assign({ x: p.x + x, y: p.y + y, w, h, text }, o || {})); }

const TRAP = ["落とし穴", "C62828"], SIM = ["S-Imager なら", "1F9D55"];
const bg = (p, fill) => `<rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" fill="${fill}"/>`;
const desk = (p, y, fill) => `<rect x="${p.x - 5}" y="${p.y + y}" width="${p.w + 10}" height="${p.h - y + 5}" fill="${fill || K.desk}" stroke="#000" stroke-width="3"/>`;
const waves = (X, Y, x) => [0, 1, 2].map((k) => `<path d="M${X(x - 20 - k * 16)},${Y(118 - k * 12)} Q${X(x)},${Y(100 - k * 18)} ${X(x + 20 + k * 16)},${Y(118 - k * 12)}" fill="none" stroke="${GREEN}" stroke-width="3"/>`).join("");

// 失敗ページの最後（横長）: 驚くデキ太と、落とし穴の説明
function trapPanel(pg, i, device, top, say, trap) {
  panel(pg, i, (p, X, Y) => bg(p, K.shock) + speedLines(X(510), Y(200), 150) + chara(X(510), Y(180), 1.15, "shock") + device(X, Y));
  if (top) cap(pg, i, 10, 10, top[1], 34, top[0]);
  bub(pg, i, 290, 175, 60, 140, 420, 160, say);
  cap(pg, i, 660, 200, 120, 32, "落とし穴", { fill: "C62828", line: "C62828", color: "FFFFFF", size: 14, name: "落とし穴の札" });
  cap(pg, i, 660, 240, 340, 112, trap, { size: 14, name: "落とし穴の説明" });
}

// S-Imager ページの最後（横長）: しくみ
function howPanel(pg, i, how, mark) {
  panel(pg, i, (p, X, Y) => bg(p, GBG) + chara(X(115), Y(185), 0.9, "smile") + `<rect x="${X(-5)}" y="${Y(280)}" width="475" height="110" fill="${GDESK}" stroke="#000" stroke-width="3"/>` + laptop(X(210), Y(140), 210, "simager"));
  cap(pg, i, 500, 30, 110, 32, "しくみ", { fill: "0F1E3D", line: "0F1E3D", color: "FFFFFF", size: 14, name: "しくみの札" });
  if (mark) cap(pg, i, 625, 30, 180, 32, mark, { fill: "FFF4DC", line: "B26A00", color: "B26A00", size: 13, name: "注意の札" });
  txt(pg, i, 500, 80, 500, 290, how, { size: 15, color: "0F1E3D", bold: true, valign: "top", name: "しくみの説明" });
}

// 完了を声で知らせるコマ
function voiceDone(pg, i, top, topW) {
  panel(pg, i, (p, X, Y) => bg(p, K.wall) + desk(p, 275) + chara(X(360), Y(170), 0.85, "smile") + laptop(X(40), Y(140), 210, "simager") + hdd(X(275), Y(225), 60, 70, true) + waves(X, Y, 150));
  over(pg, i, (p, X, Y) => callout(X(25), Y(50), 230, 52, GREEN, X(140)));
  cap(pg, i, 10, 10, topW, 34, top);
  txt(pg, i, 25, 50, 230, 52, "保全が完了しました", { size: 14, color: "1F9D55", bold: true, align: "center", name: "完了の声" });
  se(pg, i, 410, 105, 90, 50, "ホッ", 22, -8);
}

// ---------- 表紙 ----------
function cover() {
  const pg = page(null, [{ x: 30, y: 30, w: 1540, h: 840 }], "S-Imager の漫画です。主人公のデキ太は、頼まれた仕事をきちんとやりたい、やる気のある人です。各話は 2 ページで、1 ページ目は落とし穴にはまった話、2 ページ目は同じ場面を S-Imager でやった話です。登場人物は架空です。");
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + `<rect x="${X(0)}" y="${Y(0)}" width="${p.w}" height="12" fill="#0F1E3D"/>` + desk(p, 620) +
    laptop(X(140), Y(400), 400, "simager") + hdd(X(620), Y(525), 95, 115, true) + usbStick(X(760), Y(590), 110) + chara(X(1180), Y(320), 1.9, "smile"));
  txt(pg, 0, 70, 70, 900, 110, "保全、任せてください", { size: 54, color: "0F1E3D", bold: true });
  txt(pg, 0, 72, 180, 900, 50, "やる気のある人を、落とし穴から守る話", { size: 24, color: "1F9D55", bold: true });
  txt(pg, 0, 72, 240, 900, 40, "S-Imager 漫画　全 5 話", { size: 18, color: "333333" });
  txt(pg, 0, 1180, 800, 340, 30, "※登場人物は架空です", { size: 12, color: "333333", align: "right" });
  return pg;
}

// ---------- 第 1 話 ----------
const T1 = "第 1 話　BitLocker でも、丸ごと取っておきます";
function ep1a() {
  const pg = page(T1, GRID5, "第 1 話の 1 ページ目。デキ太は BitLocker のパソコンでも、丁寧にディスク全体を取りました。取り終えて電源を切ると、鍵が入っていたメモリの中身は消えます。翌日、解析室で開くと、イメージは暗号化されたままで読めず、回復キーも見つかりません。", TRAP);
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "puzzled") + desk(p, 290) + laptop(X(60), Y(150), 220, "lock") + hdd(X(318), Y(203), 66, 85, true));
  cap(pg, 0, 10, 10, 250, 34, "午後 2 時　捜索先の事務所");
  bub(pg, 0, 295, 100, 105, 58, 395, 160, "BitLocker か。\n丸ごと取って\nおこう", { vert: false, size: 13 });

  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + chara(X(420), Y(250), 0.75, "smile") + desk(p, 300) + laptop(X(40), Y(60), 300, "done"));
  cap(pg, 1, 10, 10, 110, 34, "午後 4 時");
  bub(pg, 1, 430, 100, 50, 82, 425, 210, "全部\n取れた！");
  se(pg, 1, 290, 300, 80, 50, "ピッ", 24, -8);

  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + desk(p, 270) + laptop(X(30), Y(70), 250, "dark") + ram(X(300), Y(185), 175, true) + keyIcon(X(395), Y(140), 1.3, K.key, 0.35));
  cap(pg, 2, 10, 10, 250, 34, "取り終えて、電源を切る");
  se(pg, 2, 95, 245, 160, 60, "プツン", 30, -8);
  cap(pg, 2, 230, 318, 260, 56, "鍵の入ったメモリは\n電源を切ると消える", { size: 13 });

  panel(pg, 3, (p, X, Y) => bg(p, K.wall) + chara(X(420), Y(215), 0.85, "puzzled") + desk(p, 300) + monitor(X(40), Y(60), 290, "encrypted"));
  cap(pg, 3, 10, 10, 160, 34, "翌日　解析室");
  bub(pg, 3, 425, 85, 55, 78, 420, 165, "あれ…\n中身が\n読めない");

  trapPanel(pg, 4, (X, Y) => monitor(X(25), Y(270), 170, "encrypted"), ["回復キーも見つからない", 230], "鍵ごと\n消えてた！？",
    "取り終えて電源を切ると、\n鍵の入ったメモリが消え、\n暗号化のまま読めない");
  return pg;
}
function ep1b() {
  const pg = page(T1, GRID5, "第 1 話の 2 ページ目。S-Imager は BitLocker をディスク上の印で見つけ、開始前に知らせます。メモリ、回復キー、暗号化のままのディスク全体、復号済みのボリュームを、どの場合も同じ順番で 1 回で取ります。翌日、解析室で中身が読めます。", SIM);
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "puzzled") + desk(p, 290) + laptop(X(60), Y(150), 220, "bitwarn") + hdd(X(318), Y(203), 66, 85, true));
  over(pg, 0, (p, X, Y) => callout(X(20), Y(55), 310, 60, "#B26A00", X(170)));
  cap(pg, 0, 10, 10, 250, 34, "午後 2 時　捜索先の事務所");
  txt(pg, 0, 20, 55, 310, 60, "BitLocker を見つけました。\nメモリから順に取ります", { size: 13, color: "B26A00", bold: true, align: "center", name: "知らせ" });
  se(pg, 0, 330, 130, 110, 40, "ピコン", 20, -8);

  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + desk(p, 300) + laptop(X(110), Y(120), 280, "sprogress"));
  ["メモリ", "回復キー", "全体", "復号済み"].forEach((t, i) => cap(pg, 1, 20 + i * 120, 40, 100, 40, t, { size: 13, line: "1F9D55", color: "1F9D55", name: "順番 " + (i + 1) }));
  over(pg, 1, (p, X, Y) => [0, 1, 2].map((i) => arrowLine(X(122 + i * 120), Y(60), X(139 + i * 120), Y(60), GREEN, 3)).join(""));
  cap(pg, 1, 250, 335, 190, 34, "同じ順番で、1 回で", { size: 13 });

  voiceDone(pg, 2, "午後 4 時", 110);

  panel(pg, 3, (p, X, Y) => bg(p, K.wall) + chara(X(420), Y(215), 0.85, "smile") + desk(p, 300) + monitor(X(40), Y(60), 290, "readable"));
  cap(pg, 3, 10, 10, 160, 34, "翌日　解析室");
  bub(pg, 3, 425, 85, 55, 78, 420, 165, "中身が\n読める！");

  howPanel(pg, 4, "BitLocker は、ディスク上の印で見つけて、\n開始前に知らせる。\n\nメモリ → 回復キー → ディスク全体\n→ 復号済みのボリューム。\nどの場合も、同じ順番で 1 回で取る。");
  return pg;
}

// ---------- 第 2 話 ----------
const T2 = "第 2 話　取得の間に、目録作っておきます";
function ep2Start(pg, screen) {
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) +
    `<rect x="${X(410)}" y="${Y(30)}" width="80" height="80" fill="${K.win}" stroke="#000" stroke-width="2.5"/><line x1="${X(450)}" y1="${Y(30)}" x2="${X(450)}" y2="${Y(110)}" stroke="#000" stroke-width="2"/>` +
    chara(X(445), Y(205), 0.85, "determined") + desk(p, 290) + laptop(X(70), Y(168), 200, screen) +
    `<path d="M${X(300)},${Y(300)} C${X(320)},${Y(330)} ${X(330)},${Y(270)} ${X(345)},${Y(280)}" fill="none" stroke="#111" stroke-width="5"/>` +
    hdd(X(318), Y(203), 66, 85, true) + arm(X(395), Y(300), X(255), Y(300), 0.85));
  cap(pg, 0, 10, 10, 240, 34, "午前 10 時　捜索現場");
  bub(pg, 0, 300, 110, 62, 82, 380, 140, "よし、\n取得開始！");
  se(pg, 0, 155, 310, 150, 50, "カチッ", 24, -8);

  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + `<rect x="${X(360)}" y="${Y(300)}" width="150" height="90" fill="${K.desk}" stroke="#000" stroke-width="3"/>` +
    laptop(X(385), Y(248), 85, screen) + chara(X(140), Y(175), 0.85, "down") +
    `<rect x="${X(-5)}" y="${Y(290)}" width="300" height="110" fill="${K.desk}" stroke="#000" stroke-width="3"/>` + clipboard(X(60), Y(295), 150, 95) +
    arm(X(195), Y(270), X(170), Y(330), 0.85) + `<line x1="${X(170)}" y1="${Y(330)}" x2="${X(150)}" y2="${Y(360)}" stroke="#000" stroke-width="4" stroke-linecap="round"/>`);
  bub(pg, 1, 355, 105, 82, 100, 210, 125, "待ってる間に\n目録を\n作っとこう");
  se(pg, 1, 230, 305, 180, 50, "カリカリ", 24, -6);
}
function ep2a() {
  const pg = page(T2, GRID5, "第 2 話の 1 ページ目。午前 10 時に取得を始め、待っている間に押収品目録を作る。スリープは電源設定を変えれば防げるが、変えるのを忘れがち。誰も触らないまま 30 分でスリープし、USB の接続が切れる。11 時に見ると止まっている。", TRAP);
  ep2Start(pg, "progress");
  panel(pg, 2, (p, X, Y) => bg(p, K.dim) + clock(X(450), Y(60), 34, 10, 30) + laptop(X(85), Y(95), 330, "dark") +
    [0, 1, 2].map((k) => `<text x="${X(425 + k * 20)}" y="${Y(260 - k * 26)}" font-family="Arial" font-weight="bold" font-size="${22 + k * 6}" fill="${K.zz}">z</text>`).join(""));
  cap(pg, 2, 10, 10, 280, 34, "誰も触らないまま 30 分");
  se(pg, 2, 230, 305, 200, 60, "フッ…", 30, -6);

  panel(pg, 3, (p, X, Y) => bg(p, K.wall) + desk(p, 250) +
    `<rect x="${X(-20)}" y="${Y(140)}" width="110" height="130" fill="#c8c8c8" stroke="#000" stroke-width="3"/><rect x="${X(80)}" y="${Y(188)}" width="24" height="16" fill="#555" stroke="#000" stroke-width="2"/>` +
    `<path d="M${X(104)},${Y(196)} C${X(160)},${Y(196)} ${X(170)},${Y(260)} ${X(230)},${Y(250)}" fill="none" stroke="#111" stroke-width="7"/>` + hdd(X(230), Y(130), 190, 220, false) +
    `<polyline points="${X(112)},${Y(160)} ${X(130)},${Y(175)} ${X(118)},${Y(182)} ${X(138)},${Y(200)}" fill="none" stroke="#000" stroke-width="3"/><polyline points="${X(120)},${Y(230)} ${X(138)},${Y(220)} ${X(130)},${Y(212)} ${X(150)},${Y(205)}" fill="none" stroke="#000" stroke-width="3"/>`);
  se(pg, 3, 120, 45, 300, 90, "プツッ", 48, -10);
  cap(pg, 3, 270, 340, 220, 34, "USB の接続が切れる");

  trapPanel(pg, 4, (X, Y) => laptop(X(30), Y(285), 160, "stopped"), ["午前 11 時", 150], "え…\n止まってる！？",
    "電源設定で防げるのに、\n変えるのを忘れてスリープ。\n取得が途中で止まる");
  return pg;
}
function ep2b() {
  const pg = page(T2, GRID5, "第 2 話の 2 ページ目。S-Imager は、PC の電源設定を変えずに、取得と検証の間はスリープを止めます。終わったら声で知らせます（失敗したときも知らせます）。途中で止まったものは完成した名前にしません。ただし、ふたを閉じる・電源ボタンは止められないので、ふたは開けたままにします。", SIM);
  ep2Start(pg, "sprogress");
  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + clock(X(450), Y(60), 34, 10, 30) + laptop(X(85), Y(95), 330, "sprogress"));
  cap(pg, 2, 10, 10, 280, 34, "誰も触らないまま 30 分");
  cap(pg, 2, 160, 340, 330, 34, "電源設定はそのまま。でも眠らない", { size: 13 });

  voiceDone(pg, 3, "午前 11 時", 150);

  howPanel(pg, 4, "取得・検証の間は、電源設定を変えずに\nスリープを止める。\n終わったら声で知らせる（失敗したときも）。\n\n途中で止まったら、完成した名前にせず\n.partial と INCOMPLETE.txt で残す。", "ふたは閉じない");
  return pg;
}

// ---------- 第 3 話 ----------
const T3 = "第 3 話　保存先は、分かりやすくデスクトップに";
function ep3Start(pg) {
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "determined") + desk(p, 290) + laptop(X(50), Y(150), 230, "folder"));
  cap(pg, 0, 10, 10, 150, 34, "取得の準備");
  txt(pg, 0, 101, 216, 160, 21, "デスクトップ", { size: 10, color: "1E5BD8", bold: true, name: "画面の文字" });
  bub(pg, 0, 345, 105, 60, 92, 405, 165, "保存先は\nデスクトップに\nしとこう");
}
function ep3a() {
  const pg = page(T3, GRID5, "第 3 話の 1 ページ目。デキ太は、あとで探しやすいように保存先をデスクトップにしました。でも、デスクトップは C: にあり、C: は証拠のディスクそのものです。イメージを書き込むほど、消したファイルの跡の上に書いていきます。", TRAP);
  ep3Start(pg);
  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + chara(X(130), Y(200), 0.85, "smile") + desk(p, 290) + laptop(X(275), Y(150), 205, "progress"));
  cap(pg, 1, 10, 10, 100, 34, "取得中");
  bub(pg, 1, 240, 95, 55, 80, 168, 168, "あとで\n探しやすい");

  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + laptop(X(40), Y(55), 260, "desktopfile") + hdd(X(345), Y(140), 120, 150, true) +
    `<text x="${X(405)}" y="${Y(240)}" font-family="Arial" font-weight="bold" font-size="40" text-anchor="middle" fill="#fff">C:</text>` +
    arrowLine(X(255), Y(110), X(335), Y(175), RED, 6));
  cap(pg, 2, 10, 10, 220, 34, "でも、デスクトップは…");
  cap(pg, 2, 110, 315, 380, 56, "デスクトップは C: の中。\nC: は証拠のディスク", { size: 13 });

  panel(pg, 3, (p, X, Y) => bg(p, K.wall) + platter(X(250), Y(200), 145));
  cap(pg, 3, 10, 10, 330, 34, "消したファイルの跡に、上書きしていく");
  se(pg, 3, 275, 315, 150, 60, "ジワジワ…", 24, -8);

  trapPanel(pg, 4, (X, Y) => laptop(X(30), Y(285), 160, "progress"), ["気付いたときには", 170], "証拠のディスクに\n書いてた！？",
    "デスクトップは C:。\nC: は証拠のディスクの中。\n書くほど跡が消えていく");
  return pg;
}
function ep3b() {
  const pg = page(T3, GRID5, "第 3 話の 2 ページ目。S-Imager は保存先・作業フォルダ・ログ・TEMP を物理ディスクまでたどり、取得元と同じなら開始させません。確認画面で『はい』を押して続ける道も作っていません。デキ太は保存先を外付けディスクに変えて、取得します。", SIM);
  ep3Start(pg);
  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "puzzled") + desk(p, 290) + laptop(X(50), Y(150), 230, "block"));
  over(pg, 1, (p, X, Y) => callout(X(20), Y(50), 300, 60, RED, X(165)));
  txt(pg, 1, 20, 50, 300, 60, "取得元と同じディスクには\n保存できません", { size: 13, color: "C62828", bold: true, align: "center", name: "止める表示" });
  se(pg, 1, 40, 320, 130, 44, "ピタッ", 24, -8);

  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "determined") + desk(p, 290) + laptop(X(50), Y(150), 230, "folder2") +
    hdd(X(305), Y(205), 66, 85, true) + arm(X(395), Y(300), X(345), Y(262), 0.85));
  txt(pg, 2, 101, 244, 160, 21, "外付けディスク", { size: 10, color: "1E5BD8", bold: true, name: "画面の文字" });
  bub(pg, 2, 300, 100, 58, 85, 395, 165, "保存先は\n外付けに");

  voiceDone(pg, 3, "外付けに保存", 150);

  howPanel(pg, 4, "保存先・作業フォルダ・ログ・TEMP を、\n物理ディスクまでたどる。\n\n取得元と同じディスクなら、開始できない。\n「はい」を押して続ける道も作っていない。");
  return pg;
}

// ---------- 第 4 話 ----------
const T4 = "第 4 話　PC のディスク、取っておきます";
function ep4a() {
  const pg = page(T4, GRID5, "第 4 話の 1 ページ目。デキ太は、一覧の 1 行目にあったディスクを取りました。でも、D ドライブは 2 台目のディスクで、一覧の 2 行目にありました。", TRAP);
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "determined") + desk(p, 290) + laptop(X(50), Y(150), 230, "list2"));
  cap(pg, 0, 10, 10, 230, 34, "午後 1 時　会社の事務所");
  bub(pg, 0, 345, 100, 58, 84, 405, 165, "ディスク、\n取っとこう");
  cap(pg, 0, 30, 340, 200, 34, "一覧の 1 行目を選ぶ", { size: 12.5 });

  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + chara(X(420), Y(250), 0.75, "smile") + desk(p, 300) + laptop(X(40), Y(60), 300, "done"));
  cap(pg, 1, 10, 10, 110, 34, "午後 3 時");
  bub(pg, 1, 430, 100, 50, 82, 425, 210, "これで\n全部！");
  se(pg, 1, 290, 300, 80, 50, "ピッ", 24, -8);

  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + chara(X(420), Y(215), 0.85, "puzzled") + desk(p, 300) + monitor(X(40), Y(60), 290, "drives"));
  cap(pg, 2, 10, 10, 160, 34, "翌日　解析室");
  bub(pg, 2, 425, 95, 55, 88, 420, 165, "あれ…\nＤドライブが\n無い");

  panel(pg, 3, (p, X, Y) => bg(p, K.wall) + pcCase(X(130), Y(30), 240, 280));
  se(pg, 3, 385, 160, 80, 70, "！", 44, 8);
  cap(pg, 3, 20, 320, 460, 56, "D ドライブは 2 台目のディスク。\n一覧の 2 行目にいた", { size: 13 });

  trapPanel(pg, 4, (X, Y) => laptop(X(30), Y(285), 160, "list2"), null, "もう１台\nあったの！？",
    "D ドライブは\n2 台目のディスク。\n一覧の 2 行目にいた");
  return pg;
}
function ep4b() {
  const pg = page(T4, GRID5, "第 4 話の 2 ページ目。S-Imager の取得元の一覧には全部のディスクが並び、S-Imager の USB には実行元の印が付きます。物理保全は 1 回で 1 台で、取り忘れを自動では止めませんが、数えれば気付けます。全部まとめて取るなら S-One Imager（ボタン 1 つ）を使います。", SIM);
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "puzzled") + desk(p, 290) + laptop(X(50), Y(150), 230, "list3"));
  cap(pg, 0, 10, 10, 230, 34, "午後 1 時　会社の事務所");
  bub(pg, 0, 345, 100, 58, 84, 405, 165, "一覧に\n３行…？");

  panel(pg, 1, (p, X, Y) => bg(p, K.wall) + desk(p, 330) + laptop(X(40), Y(45), 420, "list3t"));
  ["内蔵ディスク 1", "内蔵ディスク 2", "S-Imager の USB"].forEach((t, i) => txt(pg, 1, 125, 111 + i * 53.8, 210, 41, t, { size: 13, bold: true, color: "222222", name: "一覧 " + (i + 1) }));
  txt(pg, 1, 330, 119 + 2 * 53.8, 78, 27, "実行元", { size: 11, bold: true, color: "FFFFFF", align: "center", name: "実行元の印" });

  panel(pg, 2, (p, X, Y) => bg(p, K.wall) + chara(X(425), Y(205), 0.85, "determined") + desk(p, 290) +
    hdd(X(40), Y(170), 90, 115, false) + hdd(X(150), Y(170), 90, 115, false) +
    `<text x="${X(85)}" y="${Y(250)}" font-family="Arial" font-weight="bold" font-size="40" text-anchor="middle" fill="#fff">1</text><text x="${X(195)}" y="${Y(250)}" font-family="Arial" font-weight="bold" font-size="40" text-anchor="middle" fill="#fff">2</text>`);
  cap(pg, 2, 10, 10, 190, 34, "数えれば気付ける");
  bub(pg, 2, 320, 100, 55, 84, 395, 165, "２台とも\n取らなきゃ");

  voiceDone(pg, 3, "2 台目も", 110);

  howPanel(pg, 4, "取得元の一覧に、全部のディスクが並ぶ。\nS-Imager の USB には「実行元」の印。\n\n1 回で取るのは 1 台。数えて確かめる。\n全部まとめて取るなら S-One Imager\n（ボタン 1 つ）。", "自動では止めない");
  return pg;
}

// ---------- 第 5 話 ----------
const T5 = "第 5 話　知らなくても、大丈夫";
const ITEMS5 = [
  ["回復キーがない BitLocker", "回復キーが\n見つからない…", "ロック解除中なら、復号済みを取る。\nメモリも先に取れる",
    (X, Y) => laptop(X(45), Y(165), 230, "lock")],
  ["WeChat の鍵", "鍵はメモリの中？\nどう取れば…", "ディスクより先に、\nメモリを保存",
    (X, Y) => ram(X(30), Y(270), 240, false) + keyIcon(X(150), Y(215), 1.7, K.key, 1)],
  ["エラーで止まるディスク", "ddrescue の\nオプションが分からない", "レスキュー保全を画面で。\n中断・切断からも再開",
    (X, Y) => hdd(X(70), Y(145), 140, 180, false) + bolt(X(225), Y(160), 1.3)],
  ["USB メモリの記録", "インスタンス ID…\nどこを見れば？", "自動で探して、\n保全ログに記録",
    (X, Y) => usbStick(X(40), Y(250), 190)],
];
function ep5a() {
  const pg = page(T5, GRID4, "第 5 話の 1 ページ目は、やる気があっても、知識がないと手が止まる場面です。回復キーのない BitLocker、メモリの中の WeChat の鍵、エラーで止まるディスク、USB メモリの記録。", TRAP);
  ITEMS5.forEach(([ttl, say, , prop], c) => {
    panel(pg, c, (p, X, Y) => bg(p, K.wall) + chara(X(430), Y(215), 0.85, c % 2 ? "puzzled" : "down") + desk(p, 320) + prop(X, Y));
    cap(pg, c, 10, 10, 300, 34, ttl, { size: 14 });
    bub(pg, c, 590, 110, 165, 62, 465, 168, say, { vert: false, size: 13 });
  });
  return pg;
}
function ep5b() {
  const pg = page(T5, GRID4, "第 5 話の 2 ページ目。S-Imager では、どれも画面の中で、知識なしに対応できます。", SIM);
  ITEMS5.forEach(([ttl, , fix], c) => {
    panel(pg, c, (p, X, Y) => bg(p, GBG) + chara(X(560), Y(185), 0.85, "smile") + desk(p, 270, GDESK) + laptop(X(70), Y(95), 260, "simager"));
    cap(pg, c, 10, 10, 300, 34, ttl, { size: 14 });
    cap(pg, c, 20, 300, 720, 70, fix, { size: 15, color: "1F9D55", name: ttl + " の答え" });
  });
  return pg;
}

// ---------- まとめ ----------
function summary() {
  const pg = page("S-Imager があれば", [{ x: 30, y: 90, w: 1540, h: 790 }],
    "まとめです。どの話も、悪いのは人ではなく落とし穴です。S-Imager は、やる気のある人の手間を、そのまま結果につなげます。", ["まとめ", "0F1E3D"]);
  const rows = [
    ["BitLocker を丸ごと取ったら、\n読めなかった", "メモリから同じ順番で 1 回で取る"],
    ["取得中にスリープして止まった", "電源設定を変えずに眠らせない。\n終わったら声で知らせる"],
    ["デスクトップに保存したら、\n証拠のディスクだった", "同じディスクへの保存は、\n始まる前に止める"],
    ["2 台目のディスクを取り忘れた", "全部のディスクが一覧に並ぶ。\n数えれば気付ける"],
    ["知らない手順で、手が止まった", "画面の中で、知識なしに進める"],
  ];
  panel(pg, 0, (p, X, Y) => bg(p, K.wall) + chara(X(300), Y(300), 1.3, "smile") + desk(p, 560) + laptop(X(40), Y(420), 240, "simager") + hdd(X(320), Y(480), 80, 95, true) +
    rows.map((_, i) => `<rect x="${X(520)}" y="${Y(25 + i * 112)}" width="990" height="96" rx="12" fill="#fff" stroke="#000" stroke-width="2.5"/>` +
      arrowLine(X(1030), Y(73 + i * 112), X(1075), Y(73 + i * 112), GREEN, 5)).join(""));
  rows.forEach(([a, b], i) => {
    cap(pg, 0, 540, 53 + i * 112, 110, 40, "第 " + (i + 1) + " 話", { fill: "0F1E3D", line: "0F1E3D", color: "FFFFFF", size: 14, name: "第 " + (i + 1) + " 話の札" });
    txt(pg, 0, 665, 25 + i * 112, 360, 96, a, { size: 15, color: "222222", bold: true, name: "落とし穴 " + (i + 1) });
    txt(pg, 0, 1085, 25 + i * 112, 415, 96, b, { size: 15, color: "1F9D55", bold: true, name: "S-Imager が " + (i + 1) });
  });
  txt(pg, 0, 520, 600, 990, 90, "やる気を、ちゃんと結果に", { size: 40, color: "0F1E3D", bold: true, align: "center" });
  return pg;
}

// ---------- 書き出し ----------
function svgOf(pg) {
  let s = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`;
  s += `<defs><pattern id="tone" width="8" height="8" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.5" fill="#000" opacity="0.45"/></pattern>`;
  s += `<pattern id="toneLight" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#000" opacity="0.3"/></pattern>`;
  s += `<pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#fff"/><line x1="0" y1="0" x2="0" y2="8" stroke="#555" stroke-width="3"/></pattern>`;
  pg.rects.forEach((p, i) => { s += `<clipPath id="c${i}"><rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}"/></clipPath>`; });
  s += `</defs><rect width="${W}" height="${H}" fill="#fff"/>`;
  pg.rects.forEach((p, i) => {
    const box = pg.imgBox && pg.imgBox[i] ? { x: p.x + pg.imgBox[i].x, y: p.y + pg.imgBox[i].y, w: pg.imgBox[i].w, h: pg.imgBox[i].h } : p;
    const pic = pg.img && pg.img[i] ? `<image xlink:href="${pg.img[i]}" x="${box.x}" y="${box.y}" width="${box.w}" height="${box.h}" preserveAspectRatio="xMidYMid slice"/>` : "";
    const art = pic && box === p ? pic : (pg.art[i] || "") + pic;
    s += `<g clip-path="url(#c${i})">${art}</g>`;
    s += `<rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" fill="none" stroke="#000" stroke-width="4"/>`;
  });
  pg.bub.forEach((b) => { s += bubbleSvg(b); });
  return s + pg.over.join("") + "</svg>";
}

const pres = new PptxGenJS();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = "S-Imager 漫画 全 5 話";
const inch = (v) => v / PX;

// view にコマの番号を渡すと、そのコマだけをスライドいっぱいに大きく出す（プレゼン用）
async function addPage(pg, n, deck, tf, view) {
  let svg = tf ? tf(svgOf(pg)) : svgOf(pg);
  const p = view == null ? null : pg.rects[view];
  const k = p ? Math.min(1540 / p.w, 790 / p.h) : 1;
  const ox = p ? (W - p.w * k) / 2 - p.x * k : 0, oy = p ? 90 + (790 - p.h * k) / 2 - p.y * k : 0;
  const X = (v) => ox + v * k, Y = (v) => oy + v * k;
  const inP = (x, y) => !p || (x >= p.x && x <= p.x + p.w && y >= p.y && y <= p.y + p.h);
  const area = p ? { x: p.x - 2, y: p.y - 2, w: p.w + 4, h: p.h + 4 } : { x: 0, y: 0, w: W, h: H };
  const pw = Math.round(area.w * k), ph = Math.round(area.h * k);
  if (p) svg = svg.replace(`width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"`, `width="${pw}" height="${ph}" viewBox="${area.x} ${area.y} ${area.w} ${area.h}"`);
  const r = sharp(Buffer.from(svg), { density: 144 }).resize(pw * 2, ph * 2);
  const png = pg.img ? await r.jpeg({ quality: 88 }).toBuffer() : await r.png().toBuffer();
  const s = deck.addSlide();
  s.addImage({ data: (pg.img ? "image/jpeg" : "image/png") + ";base64," + png.toString("base64"), x: inch(X(area.x)), y: inch(Y(area.y)), w: inch(pw), h: inch(ph), altText: (pg.title || "表紙") + " の漫画", objectName: "漫画の絵" });
  if (pg.title) {
    s.addText(pg.title, { x: inch(30), y: inch(22), w: inch(1150), h: inch(55), fontFace: FONT, fontSize: 24, bold: true, color: "0F1E3D", valign: "middle", margin: 0, isTextBox: true, lang: "ja-JP", objectName: "題" });
    const bw = Math.max(240, textW(pg.badge[0], 18) + 36);
    s.addText(pg.badge[0], { x: inch(1570 - bw), y: inch(30), w: inch(bw), h: inch(42), shape: deck.shapes.ROUNDED_RECTANGLE, rectRadius: 0.1, fill: { color: pg.badge[1] }, line: { color: pg.badge[1] },
      fontFace: FONT, fontSize: 18, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, lang: "ja-JP", objectName: "ページの札" });
  }
  pg.bub.filter((b) => inP(b.cx, b.cy)).forEach((b, i) => {
    const box = b.vert ? { x: b.cx - b.rx * 0.72, y: b.cy - b.ry * 0.88, w: b.rx * 1.44, h: b.ry * 1.76 } : { x: b.cx - b.rx * 0.74, y: b.cy - b.ry * 0.72, w: b.rx * 1.48, h: b.ry * 1.44 };
    s.addText(b.text, { x: inch(X(box.x)), y: inch(Y(box.y)), w: inch(box.w * k), h: inch(box.h * k), vert: b.vert ? "eaVert" : undefined, fontFace: FONT, fontSize: b.size * k, bold: true, color: "000000",
      align: "center", valign: "middle", margin: 0, isTextBox: true, lang: "ja-JP", objectName: "セリフ " + (i + 1) });
  });
  pg.cap.filter((c) => inP(c.x + c.w / 2, c.y + c.h / 2)).forEach((c) => {
    s.addText(c.text, { x: inch(X(c.x)), y: inch(Y(c.y)), w: inch(c.w * k), h: inch(c.h * k), shape: deck.shapes.RECTANGLE, fill: { color: c.fill || "FFFFFF" }, line: { color: c.line || "000000", width: 1.5 },
      fontFace: FONT, fontSize: (c.size || 13) * k, bold: true, color: c.color || "000000", align: "center", valign: "middle", margin: 2, lang: "ja-JP", objectName: c.name || "ト書き" });
  });
  pg.se.filter((e) => inP(e.x + e.w / 2, e.y + e.h / 2)).forEach((e) => {
    s.addText(e.text, { x: inch(X(e.x)), y: inch(Y(e.y)), w: inch(e.w * k), h: inch(e.h * k), fontFace: FONT, fontSize: e.size * k, bold: true, color: "000000", outline: { size: 0.75, color: "FFFFFF" },
      rotate: e.rot, wrap: false, align: "center", valign: "middle", margin: 0, isTextBox: true, lang: "ja-JP", objectName: "擬音 " + e.text });
  });
  pg.txt.filter((t) => inP(t.x + t.w / 2, t.y + t.h / 2)).forEach((t) => {
    s.addText(t.text, { x: inch(X(t.x)), y: inch(Y(t.y)), w: inch(t.w * k), h: inch(t.h * k), fontFace: FONT, fontSize: (t.size || 14) * k, bold: !!t.bold, color: t.color || "000000", align: t.align || "left", valign: t.valign || "middle",
      margin: 0, isTextBox: true, lang: "ja-JP", objectName: t.name || "文字 " + n });
  });
  s.addNotes(pg.notes);
}

async function build() {
  const pages = [cover(), ep1a(), ep1b(), ep2a(), ep2b(), ep3a(), ep3b(), ep4a(), ep4b(), ep5a(), ep5b(), summary()];
  for (let i = 0; i < pages.length; i++) await addPage(pages[i], i + 1, pres);
  await pres.writeFile({ fileName: OUT });
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT), { createFolders: false });
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(OUT);
}

if (require.main === module) build().catch((e) => { console.error(e); process.exit(1); });
module.exports = { K, GBG, GDESK, GREEN, RED, addPage, screenArt, laptop, monitor, hdd, ram, keyIcon, bolt, usbStick, arrowLine, callout, pages: { cover, ep1a, ep1b, ep2a, ep2b, ep3a, ep3b, ep4a, ep4b, ep5a, ep5b, summary } };
