/* One picture of a clip: the video, the heading and the captions. The preview and the export draw with the same code. */
export const SHAPES = { "9:16": [1080, 1920], "4:5": [1080, 1350], "1:1": [1080, 1080], "16:9": [1920, 1080] };
export const LOOKS = {
  bounce: { name: "Bounce", font: "SC Archivo", size: 78, per: 3, up: true, color: "#fff", hi: "#FFF000", line: 13, pop: .14 },
  hype: { name: "Hype", font: "SC Anton", size: 104, per: 2, up: true, color: "#fff", hi: "#FF3C3C", line: 13, pop: .1, tilt: -.035 },
  clean: { name: "Clean", font: "SC Poppins", size: 58, per: 4, color: "#fff", hi: "#6BD7FF", line: 8 },
  box: { name: "Box", font: "SC Poppins Black", size: 68, per: 3, up: true, color: "#fff", hi: "#fff", line: 10, box: "#7B35FF" },
  karaoke: { name: "Karaoke", font: "SC Poppins Black", size: 66, per: 4, color: "#fff", hi: "#B79BFF", line: 11, fill: true },
  comic: { name: "Comic", font: "SC Bangers", size: 100, per: 2, up: true, color: "#FFE600", hi: "#fff", line: 15, pop: .18 }
};
const REST = ', "Noto Sans", "Noto Sans Gurmukhi", "Nirmala UI", "Noto Sans Devanagari", "Noto Nastaliq Urdu", "Segoe UI", sans-serif';

/* the words shown together: a few at a time, a new group after a pause or at the end of a sentence */
export function linesOf(words, per) {
  const out = []; let g = [];
  words.forEach((w, i) => { if (!w.w.trim()) return; g.push(w); const n = words[i + 1]; if (g.length >= per || !n || n.s - w.e > .6 || /[.?!…।۔؟]$/.test(w.w)) { out.push(g); g = []; } }); if (g.length) out.push(g); return out;
}
function cover(ctx, src, sw, sh, x, y, w, h, px = .5) { const k = Math.max(w / sw, h / sh), cw = w / k, ch = h / k; ctx.drawImage(src, (sw - cw) * px, (sh - ch) / 2, cw, ch, x, y, w, h); }
let tiny = null;
function wrap(ctx, parts, max, more = 0) { const rows = [[]]; let w = 0; const gap = ctx.measureText(" ").width + more; for (const p of parts) { p.width = ctx.measureText(p.t).width; if (rows[rows.length - 1].length && w + gap + p.width > max) { rows.push([]); w = 0; } w += (w ? gap : 0) + p.width; rows[rows.length - 1].push(p); } return { rows, gap }; }

export function draw(ctx, W, H, src, c, t) {
  const u = Math.min(W, H) / 1080;
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = "#07090F"; ctx.fillRect(0, 0, W, H);
  const sw = src ? src.videoWidth || src.width : 0, sh = src ? src.videoHeight || src.height : 0;
  if (sw && sh && (src.readyState === undefined || src.readyState >= 2)) {
    if (c.layout === "fill") cover(ctx, src, sw, sh, 0, 0, W, H, c.x / 100);
    else {
      if (Math.abs(sw / sh - W / H) > .01) {       // blurred edges: drawn very small, then scaled up smoothly
        tiny ??= new OffscreenCanvas(1, 1); tiny.width = Math.max(8, Math.round(W / 40)); tiny.height = Math.max(8, Math.round(H / 40)); const x = tiny.getContext("2d"); x.imageSmoothingQuality = "high"; cover(x, src, sw, sh, 0, 0, tiny.width, tiny.height);
        ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high"; ctx.drawImage(tiny, 1, 1, tiny.width - 2, tiny.height - 2, 0, 0, W, H); ctx.fillStyle = "rgba(7,9,15,.45)"; ctx.fillRect(0, 0, W, H);
      }
      const m = Math.min(W / sw, H / sh); ctx.drawImage(src, (W - sw * m) / 2, (H - sh * m) / 2, sw * m, sh * m);
    }
  }
  ctx.textBaseline = "middle"; ctx.lineJoin = "round";
  if (c.head && c.hook.trim()) {                    // the heading, on white
    const s = 46 * u; ctx.font = `${s}px "SC Poppins"${REST}`; ctx.textAlign = "center"; const { rows } = wrap(ctx, c.hook.trim().split(/\s+/).map(x => ({ t: x })), W * .78), lh = s * 1.42; let y = H * .13;
    for (const r of rows.slice(0, 4)) { const line = r.map(p => p.t).join(" "), w = ctx.measureText(line).width; ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.roundRect(W / 2 - w / 2 - s * .42, y - lh / 2, w + s * .84, lh, s * .24); ctx.fill(); ctx.fillStyle = "#0F1220"; ctx.fillText(line, W / 2, y + s * .04); y += lh * .97; }
  }
  if (!c.caps || !c.words.length) return;
  const L = LOOKS[c.look] || LOOKS.bounce, groups = linesOf(c.words, L.per), gi = groups.findLastIndex(g => t >= g[0].s - .05); if (gi < 0) return;
  const g = groups[gi], next = groups[gi + 1], end = Math.min(g[g.length - 1].e + .7, next ? next[0].s - .05 : 1e9); if (t > end) return;
  const on = g.findLastIndex(w => t >= w.s - .02), s = L.size * u; ctx.font = `${s}px "${L.font}"${REST}`; ctx.textAlign = "left";
  const parts = g.map((w, i) => ({ t: L.up ? w.w.trim().toUpperCase() : w.w.trim(), i })), { rows, gap } = wrap(ctx, parts, W * .86, L.box ? s * .14 : 0), lh = s * 1.2;
  ctx.save(); ctx.translate(W / 2, H * c.y / 100); if (L.tilt) ctx.rotate(L.tilt); let y = -(rows.length - 1) * lh / 2;
  for (const r of rows) {
    const full = r.reduce((n, p) => n + p.width, 0) + gap * (r.length - 1), fit = Math.min(1, W * .92 / full); ctx.save(); ctx.translate(0, y); ctx.scale(fit, fit); let x = -full / 2;
    for (const p of r) {
      const hot = p.i === on, done = L.fill && p.i <= on, age = t - g[p.i].s, z = hot && L.pop ? 1 + L.pop * Math.max(0, 1 - age / .16) : 1;
      ctx.save(); ctx.translate(x + p.width / 2, 0); ctx.scale(z, z);
      if (hot && L.box) { ctx.fillStyle = L.box; ctx.beginPath(); ctx.roundRect(-p.width / 2 - s * .16, -s * .62, p.width + s * .32, s * 1.2, s * .18); ctx.fill(); }
      ctx.lineWidth = L.line * u; ctx.strokeStyle = "#000"; if (!(hot && L.box)) ctx.strokeText(p.t, -p.width / 2, 0); ctx.fillStyle = hot || done ? L.hi : L.color; ctx.fillText(p.t, -p.width / 2, 0); ctx.restore(); x += p.width + gap;
    }
    ctx.restore(); y += lh;
  }
  ctx.restore();
}
