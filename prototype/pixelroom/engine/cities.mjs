// Vingt grandes villes et leurs monuments. Unités locales : x vers la droite, y vers le haut, depuis le pied du monument.
// Accents : 1 rouge, 2 jaune, 3 lampe, 4 ocre, 5 vert (4 et 5 gardent les nuances de ton, 1 à 3 sont unis).
import { clamp, lerp, smooth, hash, noise, fbm } from "./base.mjs?v=2";
import { blob, fir, box, palm } from "./places.mjs?v=2";

// Un monument reste éclairé la nuit
const glow = (e, t) => clamp(t - e.night * 0.75 - e.low * 0.3 - (e.wet ? 0.2 : 0), 0.3, 4);
const pen = (e, u, foot, k = 1) => {
  const X = e.W * u, K = e.S * k, put = (px, py, t, a) => e.set(px, py, a && a < 4 ? 0 : glow(e, typeof t === "function" ? t((px + 0.5 - X) / K, (foot - py - 0.5) / K) : t), a);
  const p = {
    K, X, foot,
    poly(pts, t, a = 0) { const q = pts.map(([x, y]) => [X + x * K, foot - y * K]), ys = q.map(v => v[1]); for (let y = Math.floor(Math.min(...ys)); y <= Math.max(...ys); y++) { const c = y + 0.5, xs = []; q.forEach(([x0, y0], i) => { const [x1, y1] = q[(i + 1) % q.length]; if ((y0 <= c) !== (y1 <= c)) xs.push(x0 + ((c - y0) / (y1 - y0)) * (x1 - x0)); }); xs.sort((m, n) => m - n); for (let i = 0; i + 1 < xs.length; i += 2) for (let x = Math.round(xs[i]); x < Math.max(Math.round(xs[i]) + 1, Math.round(xs[i + 1])); x++) put(x, y, t, a); } },
    rect(x, y, w, h, t, a = 0) { const x0 = Math.round(X + x * K), y1 = Math.round(foot - y * K), x1 = Math.max(x0 + 1, Math.round(X + (x + w) * K)), y0 = Math.min(y1 - 1, Math.round(foot - (y + h) * K)); for (let j = y0; j < y1; j++) for (let i = x0; i < x1; i++) put(i, j, t, a); },
    // demi-ellipse posée sur y ; onion = bulbe
    dome(x, y, rx, ry, t, a = 0, onion = 0) { for (let j = 0; j < ry * K; j++) { const v = j / (ry * K), half = (onion ? (v < 0.35 ? 0.72 + 0.28 * Math.sin((v / 0.35) * 1.57) : Math.cos(((v - 0.35) / 0.65) * 1.57) ** 1.25) : Math.sqrt(1 - v * v)) * rx * K; for (let i = Math.round(-half); i <= half; i++) put(Math.round(X + x * K) + i, Math.round(foot - y * K) - 1 - j, typeof t === "number" ? t + (i / (rx * K)) * e.side(X) * 0.7 : t, a); } },
    ball(x, y, r, t, a = 0) { for (let j = -r * K; j <= r * K; j++) for (let i = -r * K; i <= r * K; i++) if (Math.hypot(i, j) <= r * K) put(X + x * K + i, foot - y * K + j, typeof t === "number" ? t + ((i * e.side(X) - j) / (r * K)) * 0.5 : t, a); },
    line(x0, y0, x1, y1, w, t, a = 0) { const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0) * K * 1.4) + 1, q = Math.max(1, Math.round(w * K)); for (let i = 0; i <= n; i++) for (let j = 0; j < q; j++) for (let m = 0; m < q; m++) put(X + lerp(x0, x1, i / n) * K + j - q / 2, foot - lerp(y0, y1, i / n) * K + m - q / 2, t, a); },
    // fenêtres : sombres le jour, allumées en partie la nuit
    win(x, y, w, h, nx, ny, ww = 1.2, wh = 1.8, t = 1.1, share = 0.6) { for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const on = e.lamp && hash(i * 7 + x * 3, j * 5 + nx) < share; p.rect(x + ((i + 0.5) / nx) * w - ww / 2, y + ((j + 0.5) / ny) * h - wh / 2, ww, wh, t, on ? 3 : 0); } },
    // corps ombré d'un côté
    body(x, y, w, h, t, a = 0) { p.rect(x, y, w, h, (lx) => t + ((lx - x) / w - 0.5) * e.side(X) * 0.8, a); },
    arch(x, y, w, h, t, a = 0) { p.rect(x - w / 2, y, w, h - w / 2, t, a); p.dome(x, y + h - w / 2, w / 2, w / 2, () => t, a); },
  };
  return p;
};
const water = (e, y0, tone = 2.2) => { const { W, rows, S, depth, night, low } = e; for (let y = Math.round(y0); y < rows; y++) for (let x = 0; x < W; x++) { const d = y - y0 + 1, n = d / depth, rip = noise(x / (3 + n * 20 * S) + y * 3.1 + e.time * 0.7, y * 0.9); let t = lerp(night > 0.6 ? 1.4 : tone, 1.25, clamp(n * 1.4)) + (rip - 0.5) * 1.5; if (!e.veiled) { const off = Math.abs(x - e.sx + (noise(y * 0.7, 3) - 0.5) * 6 * S) / (5 * S + d * 0.3); if (off < 1.3 && rip > 0.3 + off * 0.3) t = e.isSun ? 3.9 : 3.3; } if (e.lamp && low < 0.9 && hash(Math.floor(x / (5 * S)), 8) > 0.72 && rip > 0.5 && n < 0.5) { e.set(x, y, 4, 3); continue; } e.set(x, y, clamp(t, 0.3, 4)); } };
const land = (e, y0, tone, a, rough = 1) => { const { W, rows, S, depth, night, low, wet } = e, snow = e.sky === "snow"; for (let x = 0; x < W; x++) for (let y = Math.round(typeof y0 === "function" ? y0(x) : y0); y < rows; y++) e.set(x, y, clamp((snow ? 3.6 : tone) + (noise(x / (4 * S), y / (1.6 * S)) - 0.5) * rough - ((y - e.hz) / depth) * 0.3 - night * 1.3 - low * 0.45 - (wet ? 0.4 : 0), 0.35, 4), snow ? 0 : a); };
// rangée d'immeubles. o : lo, hi hauteurs ; w0, w1 largeurs ; roof 1 zinc, 2 tuiles ; a accent ; peak centre des tours ; skip zones laissées libres
const row = (e, foot, seed, o) => { const { W, S } = e, snow = e.sky === "snow"; for (let x = -4 * S, i = 0; x < W; i++) {
  const w = Math.round((o.w0 + hash(i, seed) * (o.w1 - o.w0)) * S), u = (x + w / 2) / W, h = (o.lo + hash(i, seed + 1) * (o.hi - o.lo) * (o.peak ? 0.25 + 0.75 * Math.exp(-(((u - o.peak) / 0.24) ** 2)) : 1)) * S, top = Math.round(foot - h), sd = e.side(x + w / 2), far = o.far ?? 0;
  for (let y = top; y < foot; y++) for (let q = 0; q < w; q++) e.set(x + q, y, clamp(e.dayTone(o.t + (hash(i, seed + 4) - 0.5) * (o.mix ?? 0.5) + (q / w - 0.5) * sd * (far ? 0.3 : 0.9)) - e.night * (far ? 0.3 : 0.7) - e.low * 0.3, 0.3, 3.9), o.a && hash(i, seed + 5) < (o.share ?? 1) ? o.a : 0);
  if (o.roof) { const rh = (o.roof === 2 ? 3 : 4.5) * S; for (let j = 0; j < rh; j++) box(e, x + (j / rh) * w * (o.roof === 2 ? 0.45 : 0.12), top - j - 1, w * (1 - (j / rh) * (o.roof === 2 ? 0.9 : 0.24)), 1, e.dayTone(snow ? 3.8 : o.roof === 2 ? 1.9 : 1.2), o.roof === 2 && !snow && e.night < 0.6 ? 1 : 0); } else if (snow) box(e, x, top, w, 1, 3.8);
  if (!far && o.hi > 30 && hash(i, 9) > 0.65) box(e, x + w / 2, top - 7 * S, 1, 7 * S, e.dayTone(0.7));
  const sx = Math.max(3, Math.round((far ? 2.6 : 3.6) * S)), sy = Math.max(3, Math.round((far ? 3 : 4.4) * S)); for (let y = top + 2; y < foot - 2; y += sy) for (let q = 2; q < w - 1; q += sx) { const on = e.lamp && hash(x + q, y + seed) < (e.night > 0.3 ? 0.5 : 0.2); box(e, x + q, y, 1, far ? 1 : Math.max(1, Math.round(1.8 * S)), on ? 4 : clamp(e.dayTone(o.t - 0.9) - e.night * 0.4, 0.2, 4), on ? (far ? 0 : 3) : 0); }
  x += w; } };
const trees = (e, y, n, r, tone, seed, from = 0, to = 1) => { for (let i = 0; i < n; i++) blob(e, e.W * lerp(from, to, (i + hash(i, seed)) / n), y - r * e.S * (0.5 + hash(i, seed + 1) * 0.4), r * e.S * (0.75 + hash(i, seed + 2) * 0.5), tone, i + seed); };
const hills = (e, up, amp, len, ph, tone, a = 5) => { const { W, S, hz } = e; for (let x = 0; x < W; x++) { const top = Math.round(hz + 3 * S - (up + amp * Math.sin(x / (len * S) + ph) + noise(x / (4 * S), ph) * 2) * S); for (let y = top; y < hz + 6 * S; y++) e.set(x, y, clamp(e.dayTone(e.sky === "snow" ? 3.5 : tone + (noise(x / (3 * S), y / (3 * S)) - 0.5) * 0.7) - e.low * 0.3, 0.4, 4), e.sky === "snow" ? 0 : a); } };
const quay = (e, y, t = 3) => { box(e, 0, y - 2 * e.S, e.W, Math.max(1, 1.4 * e.S), e.wall(t)); box(e, 0, y - e.S, e.W, 4 * e.S, e.dayTone(1.9), 4); };
const boat = (e, u, y, l, cabin = 1, a = 0) => { const p = pen(e, u, y); p.poly([[0, 3.4], [l, 3.4], [l - 2.5, 0], [2, 0]], 0.7, a); p.rect(0, 3.2, l, 0.9, 3.9); if (cabin) { p.rect(l * 0.2, 4, l * 0.58, 3.4, 3.7); p.win(l * 0.22, 4.2, l * 0.54, 3, 5, 1, 1.8, 1.6, 1); } for (let i = 0; i < l * e.S; i++) e.add(p.X + i, y + 1, -0.8); };
const at = (e, v) => Math.round(e.hz + e.depth * v);

export function paris(e) {
  const g = at(e, 0.3), snow = e.sky === "snow"; row(e, at(e, 0.06), 3, { lo: 6, hi: 13, w0: 8, w1: 15, t: 2.6, far: 1, a: 4 });
  const d = pen(e, 0.17, at(e, 0.1)); d.body(-6, 0, 12, 14, 3.1, 4); d.dome(0, 14, 5.5, 9, 2.4, 2); d.rect(-0.6, 23, 1.2, 6, 2.6, 2);
  const p = pen(e, 0.55, g - e.S), H = 66, half = h => 1 + 15.5 * Math.exp(-h / 13.5) + 1.8 * (1 - h / H), leg = h => (h < 24 ? 5.2 - h * 0.11 : 99), top = Math.round(H * p.K);
  for (let j = 0; j < top; j++) { const h = j / p.K, o = half(h) * p.K, inner = o - leg(h) * p.K; for (let i = Math.round(-o); i <= Math.round(o); i++) { const s = Math.abs(i); if (s < inner && !(h < 12 && h > 11.2 - ((i / p.K) ** 2) * 0.09)) continue; const edge = s > o - 1.2 || (inner > 0 && s < inner + 1), lace = (i + j) % 4 === 0 || (i - j + 400) % 4 === 0; if (!edge && !lace && h < 52 && e.S > 0.9) { if ((i * 3 + j) % 2) continue; } const gold = e.lamp && hash(i, j) > 0.35; e.set(p.X + i, p.foot - 1 - j, gold ? 4 : clamp(e.dayTone(edge ? 1 : 1.7) + (i * e.side(p.X) > 0 ? 0.3 : -0.2), 0.3, 4), gold ? 3 : 4); } }
  for (const [h, w, t] of [[12, 13.5, 2], [24, 7.2, 1.8], [56, 2.6, 2]]) p.rect(-w / 2 - 1.5, h, w + 3, 1.7, h > 50 ? 1 : t - 0.8, e.lamp ? 3 : 4); p.rect(-0.4, H, 0.8, 6, 1); if (e.night > 0.4 && !e.veiled) for (let i = 0; i < 44 * e.S; i++) for (let q = 0; q < 1 + i * 0.14; q++) e.add(p.X - i, p.foot - H * p.K - i * 0.16 - q, 0.8 * (1 - i / (44 * e.S)));
  row(e, at(e, 0.2), 21, { lo: 9, hi: 13, w0: 15, w1: 22, t: 3.3, a: 4, roof: 1 }); // façades, puis le pied de la tour repasse devant
  for (let j = 0; j < 22 * p.K; j++) { const h = j / p.K, o = half(h) * p.K, inner = o - leg(h) * p.K; for (let i = Math.round(-o); i <= Math.round(o); i++) { const s = Math.abs(i); if (s < inner && !(h < 12 && h > 11.2 - ((i / p.K) ** 2) * 0.09)) continue; const gold = e.lamp && hash(i, j) > 0.35, edge = s > o - 1.2 || s < inner + 1; e.set(p.X + i, p.foot - 1 - j, gold ? 4 : clamp(e.dayTone(edge ? 0.8 : (i + j) % 3 ? 1.6 : 0.9), 0.3, 4), gold ? 3 : 4); } } p.rect(-9, 12, 18, 1.7, 0.9, e.lamp ? 3 : 4);
  trees(e, g, 15, 4.6, 1.4, 5, 0, 0.42); trees(e, g, 12, 4.6, 1.4, 9, 0.68, 1); quay(e, g); water(e, g + 3 * e.S);
  const b = pen(e, 0, at(e, 0.62)); const L = e.W / b.K; b.rect(0, 6, L * 0.44, 3, 3.4, 4); for (let x = 0; x < L * 0.44; x += 17) b.poly([[x, 0], [x + 3, 0], [x + 4, 4], [x + 7, 6], [x + 12, 6], [x + 15.5, 4], [x + 17, 0], [x + 17, 7], [x, 7]], 2.7, 4); b.rect(0, 9, L * 0.44, 0.9, snow ? 4 : 3.9); for (let x = 5; x < L * 0.44; x += 17) { b.rect(x, 9, 0.7, 6, 0.6); b.ball(x + 0.4, 15.4, 1.1, 3.9, e.lamp ? 3 : 0); }
  boat(e, 0.58, at(e, 0.66), 46); return "parapet";
}
export function londres(e) {
  const g = at(e, 0.3); row(e, at(e, 0.06), 13, { lo: 6, hi: 26, w0: 7, w1: 13, t: 2.6, far: 1, peak: 0.42 });
  const sh = pen(e, 0.46, at(e, 0.08)); sh.poly([[-5, 0], [5, 0], [0.8, 44], [-0.8, 44]], x => 2.9 + x * 0.12);
  row(e, g, 81, { lo: 12, hi: 17, w0: 10, w1: 17, t: 2.7, a: 4, share: 0.7, roof: 1 });
  const w = pen(e, 0.2, g - 2 * e.S), R = 22, cy = 26; for (let a = 0; a < 6.283; a += 0.02) { w.line(Math.cos(a) * R, cy + Math.sin(a) * R, Math.cos(a) * R, cy + Math.sin(a) * R, 1, 3.7, e.lamp && a % 0.12 < 0.06 ? 3 : 0); } for (let i = 0; i < 16; i++) { const a = (i / 16) * 6.283; w.line(0, cy, Math.cos(a) * R, cy + Math.sin(a) * R, 0.4, 3); w.ball(Math.cos(a) * (R + 1.6), cy + Math.sin(a) * (R + 1.6), 1.4, 3.8); } w.line(0, cy, -9, 0, 1.2, 3.4); w.line(0, cy, 9, 0, 1.2, 3.4); w.ball(0, cy, 2, 1.4);
  const p = pen(e, 0.72, g - e.S); p.body(5, 0, 74, 17, 2.8, 4); p.win(6, 2, 70, 13, 24, 3, 0.9, 2.8, 1.4, 0.7); for (let x = 5; x < 78; x += 6) { p.rect(x, 17, 1, 4, 2.4, 4); } for (const x of [30, 54]) { p.body(x, 17, 7, 12, 2.9, 4); p.poly([[x, 29], [x + 7, 29], [x + 3.5, 38]], 1.6); }
  p.body(-6, 0, 11, 44, 3, 4); p.win(-5, 3, 9, 28, 3, 6, 0.9, 3.2, 1.7, 0.4); p.rect(-6.8, 32.5, 12.6, 1, 2, 4); p.ball(-0.5, 38.5, 4.3, () => 4, e.lamp ? 3 : 0); p.line(-0.5, 38.5, -0.5, 41.4, 0.5, 0.2); p.line(-0.5, 38.5, 1.6, 37.6, 0.5, 0.2); p.rect(-6.8, 43.6, 12.6, 1.3, 2.1, 4); p.body(-5, 45, 9, 4, 2.9, 4); p.poly([[-5.6, 49], [4.6, 49], [0.4, 62], [-1.4, 62]], x => 1.4 + x * 0.1); p.rect(-0.8, 61, 0.7, 5, 1.4, 2);
  quay(e, g, 2.8); water(e, g + 3 * e.S);
  const y = at(e, 0.64), b = pen(e, 0, y), L = (e.W / b.K) * 0.62; b.rect(0, 7, L, 3, 1.8, 5); for (let x = 2; x < L; x += 21) b.poly([[x, 0], [x + 3, 0], [x + 5, 4.5], [x + 10, 7], [x + 14, 7], [x + 19, 4.5], [x + 21, 0], [x + 21, 8], [x, 8]], 1.6, 5); b.rect(0, 10, L, 0.8, 3.2);
  const bus = x => { b.rect(x, 11.5, 19, 11, 0, 1); b.rect(x + 1, 12.7, 16, 2.6, 3.7, e.lamp ? 3 : 0); b.rect(x + 1, 18, 17, 2.6, 3.7, e.lamp ? 3 : 0); b.ball(x + 4, 11.5, 1.6, 0.3); b.ball(x + 15, 11.5, 1.6, 0.3); }; bus(L * 0.5); if (e.W > 150) b.rect(L * 0.2, 11.4, 9, 4.6, 0.4), b.rect(L * 0.2 + 2, 14, 5, 2.4, 3.3);
  boat(e, 0.72, at(e, 0.74), 34); return "parapet";
}
export function newyork(e) {
  const g = at(e, 0.22); row(e, at(e, 0.04), 7, { lo: 18, hi: 44, w0: 6, w1: 11, t: 2.7, far: 1, peak: 0.55 });
  const w = pen(e, 0.33, g); w.body(-5, 0, 10, 38, 2.7); w.poly([[-5, 38], [5, 38], [3, 58], [-3, 58]], x => 3.2 + x * 0.2); w.rect(-0.4, 58, 0.8, 13, 2.4); w.win(-4, 2, 8, 50, 3, 14, 0.9, 1.4, 1.5, 0.5);
  row(e, g, 27, { lo: 14, hi: 40, w0: 9, w1: 15, t: 2.1, peak: 0.6, a: 4, share: 0.45 });
  const p = pen(e, 0.6, g); p.body(-10, 0, 20, 20, 2.9, 4); p.body(-7, 20, 14, 27, 3, 4); p.body(-4.5, 47, 9, 6, 3.1, 4); p.body(-2.5, 53, 5, 5, 3.2, 4); p.rect(-0.5, 58, 1, 13, 2); p.win(-9, 1, 18, 18, 7, 6, 0.9, 1.7, 1.4, 0.55); p.win(-6, 21, 12, 25, 5, 8, 0.9, 1.7, 1.4, 0.55); if (e.night > 0.4) p.rect(-2.5, 54, 5, 4, 4, 1);
  const c = pen(e, 0.78, g); c.body(-6, 0, 12, 36, 2.7); c.win(-5, 1, 10, 33, 4, 10, 0.9, 1.6, 1.3, 0.5); for (let i = 0; i < 4; i++) c.dome(0, 36 + i * 3.6, 6 - i * 1.4, 6 - i, 3.6 - (i % 2) * 0.8); c.poly([[-1.2, 49], [1.2, 49], [0, 64]], 3.6);
  water(e, g);
  const l = pen(e, 0.17, at(e, 0.62)); l.poly([[-15, 0], [15, 0], [12, 4], [-12, 4]], 1.6, 5); l.body(-7, 4, 14, 5, 2.8, 4); l.body(-4.5, 9, 9, 9, 3, 4); // la Liberté, vert-de-gris
  l.poly([[-3.6, 18], [3.6, 18], [2.6, 27], [2.2, 33], [-2, 33], [-2.7, 27]], (x, y) => 2.5 + x * 0.12 + (Math.floor(x * 1.6) % 2 ? 0.35 : 0), 5); l.line(1.8, 31.5, 4.4, 40, 1.5, 2.7, 5); l.rect(3.7, 40, 1.8, 1.2, 2, 2); l.ball(4.6, 42.4, 1.3, 4, 3); l.ball(0, 35, 1.9, 2.9, 5); for (const a of [0.5, 1, 1.57, 2.1, 2.6]) l.line(Math.cos(a) * 2, 35.6 + Math.sin(a) * 1.4, Math.cos(a) * 4, 35.6 + Math.sin(a) * 3.2, 0.4, 3, 5); l.rect(-3.4, 26, 2, 4, 3.2, 5);
  boat(e, 0.55, at(e, 0.6), 40, 1, 2); return "parapet";
}
export function tokyo(e) {
  const { W, S, hz } = e, g = at(e, 0.3), fx = W * 0.27, snow = e.sky === "snow";
  for (let x = 0; x < W; x++) { const d = Math.abs(x - fx) / S, h = Math.max(0, Math.min(40, 46 * Math.exp(-d / 40) - 3)); for (let j = 0; j < h * S; j++) { const v = j / S, cap = v > 25 + noise(x / (2.4 * S), 4) * 7; e.set(x, hz + 2 * S - j, clamp(e.dayTone(cap || snow ? 3.9 : 2.1 + v * 0.012) + ((x - fx) * e.side(fx) > 0 ? 0.2 : -0.35) - e.low * 0.2, 0.5, 4)); } }
  row(e, at(e, 0.05), 9, { lo: 7, hi: 27, w0: 6, w1: 12, t: 2.5, far: 1, peak: 0.75 }); row(e, g, 33, { lo: 16, hi: 28, w0: 9, w1: 16, t: 2.4, peak: 0.8 });
  const p = pen(e, 0.58, g), H = 58, half = h => 1.1 + 13 * Math.exp(-h / 14) + 1.4 * (1 - h / H);
  for (let j = 0; j < H * p.K; j++) { const h = j / p.K, o = half(h) * p.K, inn = h < 20 ? o - 4 * p.K : 0, white = [[27, 32], [39, 43], [50, 53]].some(([a, b]) => h > a && h < b); for (let i = Math.round(-o); i <= Math.round(o); i++) { const s = Math.abs(i); if (s < inn && !(h > 9.5 && h < 11)) continue; if (s < o - 1.2 && s > inn + 1 && (i + j) % 3 === 0 && (i - j + 300) % 2) continue; e.set(p.X + i, p.foot - 1 - j, white ? glow(e, 3.9) : 0, white ? 0 : e.lamp && hash(i, j) > 0.7 ? 3 : 1); } }
  p.body(-5.6, 21, 11.2, 4.6, 3.8); p.win(-5, 21.6, 10, 3, 5, 1, 1.3, 1.6, 1, 1); p.body(-2.4, 44, 4.8, 2.6, 3.8); p.rect(-0.4, H, 0.8, 11, 0, 1);
  land(e, g - S, 2.2, 5, 1.2);
  const t = pen(e, 0.86, at(e, 0.56)); for (let i = 0; i < 5; i++) { const y = i * 8.6, w = 11 - i * 1.3; t.rect(-w * 0.62, y, w * 1.24, 5.6, 0, 1); t.win(-w * 0.55, y + 0.6, w * 1.1, 4, 3, 1, 1.4, 2.4, 3.6, 0.9); t.poly([[-w - 2.5, y + 6.4], [-w, y + 5.2], [w, y + 5.2], [w + 2.5, y + 6.4], [w * 0.6, y + 8.8], [-w * 0.6, y + 8.8]], snow ? 3.8 : 0.9); } t.rect(-0.5, 43, 1, 11, 1.4, 2);
  for (const [u, v, r] of [[0.05, 0.62, 11], [0.17, 0.5, 8], [0.38, 0.66, 10], [0.69, 0.58, 8], [0.98, 0.7, 12]]) { const x = W * u, y = at(e, v); box(e, x - S, y - r * S, 2 * S, r * S, e.dayTone(0.8), 4); for (let k = 0; k < 7; k++) { const a = k * 0.9, cx = x + Math.cos(a) * r * 0.7 * S, cy = y - r * 1.35 * S + Math.sin(a) * r * 0.4 * S, q = r * 0.5 * S; for (let j = -q; j <= q; j++) for (let i = -q * 1.2; i <= q * 1.2; i++) if (Math.hypot(i / 1.2, j) / q + (hash(cx + i, cy + j) - 0.5) * 0.4 < 1) { const pink = hash(cx + i * 3, cy + j) > 0.86; e.set(cx + i, cy + j, pink ? 0 : glow(e, 3.6 - (j / q) * 0.5), pink ? 1 : 0); } } } // cerisiers
  return "herbes";
}
export function osaka(e) {
  const { W, S, hz } = e, g = at(e, 0.34), snow = e.sky === "snow";
  // Collines lointaines d'Ikoma & skyline moderne d'Osaka
  hills(e, 8, 4, 42, 1.4, 1.9);
  row(e, at(e, 0.08), 21, { lo: 10, hi: 26, w0: 7, w1: 13, t: 2.5, far: 1, peak: 0.25 });
  // Umeda Sky Building (tours jumelles reliées en haut) à gauche, bien ancré derrière le quai
  const u = pen(e, 0.14, g + 1);
  u.body(-10, 0, 7, 50, 2.5); u.win(-9, 2, 5, 44, 2, 13, 0.9, 1.3, 1.4, 0.55);
  u.body(3, 0, 7, 50, 2.5); u.win(4, 2, 5, 44, 2, 13, 0.9, 1.3, 1.4, 0.55);
  u.body(-11, 48, 22, 6, 3.2); u.win(-9, 49.5, 18, 2.8, 6, 1, 1.4, 1.4, 1.0, 0.85);
  u.dome(0, 54, 4, 1.6, 3.8, e.lamp ? 3 : 0);

  // Tour Tsutenkaku à droite
  const tw = pen(e, 0.84, g + 1);
  tw.poly([[-6.5, 0], [6.5, 0], [4.2, 32], [-4.2, 32]], (x, y) => (Math.floor(x + y) % 3 === 0 ? 1.4 : 2.9));
  tw.body(-5.5, 32, 11, 6, 3.6);
  tw.win(-4.5, 33, 9, 4, 4, 1, 1.2, 2.0, 1.0, 0.9);
  tw.body(-3.4, 38, 6.8, 12, 3.5);
  tw.rect(-3.4, 40, 6.8, 2.4, 3.9, e.lamp ? 3 : 1);
  tw.rect(-3.4, 45, 6.8, 2.4, 3.9, e.lamp ? 3 : 2);
  tw.poly([[-4.2, 50], [4.2, 50], [0, 55]], 2.2);
  tw.rect(-0.5, 55, 1, 8, 3.8, 1);

  // Grande île/rempart de pierre incliné du Château d'Osaka (Osaka-jo)
  const c = pen(e, 0.5, g + 2);
  c.poly([[-26, 0], [26, 0], [21, 15], [-21, 15]], (x, y) => 2.1 + ((Math.floor(y * 0.9) + Math.floor(x * 0.45)) % 3) * 0.35, 4);
  c.rect(-21, 14.5, 42, 1.5, snow ? 3.9 : 1.1);

  // Donjon principal (5 étages blancs, toits courbes vert jade, ornements dorés)
  const tiers = [
    [16, 17, 7.5],
    [23.5, 13.5, 6.5],
    [30, 10.5, 5.8],
    [35.8, 7.8, 5.2],
    [41, 5.6, 5.6],
  ];
  for (const [y, hw, hh] of tiers) {
    const topTier = y > 40;
    c.body(-hw, y, hw * 2, hh, topTier ? 1.1 : 3.85);
    c.win(-hw + 1.5, y + 1.2, hw * 2 - 3, hh - 2.4, Math.max(2, Math.round(hw / 3)), 1, 1.2, 1.8, 1.0, topTier ? 0.95 : 0.6);
    if (topTier) {
      // Galerie dorée noire caractéristique du dernier étage d'Osaka-jo
      c.rect(-hw + 0.6, y + hh - 2.2, hw * 2 - 1.2, 1.4, 3.8, 2);
    }
    const rW = hw + 3.2;
    c.poly(
      [[-rW, y + hh - 0.6], [-hw - 0.6, y + hh + 1.5], [hw + 0.6, y + hh + 1.5], [rW, y + hh - 0.6], [hw + 1.4, y + hh - 1.6], [-hw - 1.4, y + hh - 1.6]],
      snow ? 3.9 : 2.35,
      snow ? 0 : 5
    );
    // Faîtage doré
    c.rect(-hw * 0.65, y + hh + 1.2, hw * 1.3, 0.8, 3.9, 2);
  }
  // Toit sommital + shachihoko (poissons d'or)
  c.poly([[-7.5, 46.5], [7.5, 46.5], [3.6, 51.5], [-3.6, 51.5]], snow ? 3.9 : 2.3, snow ? 0 : 5);
  c.rect(-3.8, 51.2, 7.6, 1.1, 3.9, 2);
  c.rect(-4.6, 51.8, 1.2, 2.2, 3.9, 2);
  c.rect(3.4, 51.8, 1.2, 2.2, 3.9, 2);

  // Douves / Canal de Dotonbori au premier plan + quai lumineux aux enseignes néon
  quay(e, g + 1, 2.4);
  water(e, g + 4 * S, 2.0);
  // Reflets colorés des enseignes de Dotonbori sur l'eau la nuit ou au crépuscule
  const neonSigns = [
    [0.08, 9, 13, 1],
    [0.16, 10, 11, 2],
    [0.24, 8, 14, 3],
    [0.72, 10, 12, 1],
    [0.80, 9, 15, 3],
    [0.90, 11, 12, 2],
  ];
  for (const [su, sw, sh, sacc] of neonSigns) {
    const sx = W * su, sy = g;
    const bW = sw * S, bH = sh * S;
    // Petit cadre sombre d'immeuble + panneau néon lumineux avec liserés horizontaux
    box(e, sx - 1, sy - bH - 1, bW + 2, bH + 1, e.dayTone(0.9));
    box(e, sx, sy - bH, bW, bH, e.lamp ? 3.9 : e.dayTone(2.85), sacc);
    box(e, sx + 1, sy - bH + 2, Math.max(1, bW - 2), 1.5, e.lamp ? 4 : e.dayTone(3.7), 0);
    box(e, sx + 1, sy - bH + 5 * S, Math.max(1, bW - 2), 1.2, e.lamp ? 4 : e.dayTone(3.5), 0);
    if (e.lamp) {
      for (let j = 4 * S; j < 26 * S; j += 2) {
        if (hash(Math.round(sx), Math.round(j)) > 0.35) {
          box(e, sx + (hash(j, Math.round(sx)) - 0.5) * 3, g + 4 * S + j, bW * 0.75, 1, 3.8, sacc);
        }
      }
    }
  }
  // Petit pont voûté Ebisubashi à l'horizon du canal
  const br = pen(e, 0.5, at(e, 0.64));
  br.poly([[-22, 0], [-15, 0], [-10, 4], [10, 4], [15, 0], [22, 0], [22, 6.5], [-22, 6.5]], 2.1, 4);
  br.rect(-22, 6.4, 44, 1.2, snow ? 3.9 : 3.4);
  for (let x = -20; x <= 20; x += 5) br.rect(x, 7.4, 1.2, 3.2, 0.9);
  if (e.lamp) {
    for (const lx of [-18, 0, 18]) {
      br.rect(lx - 0.6, 10.6, 1.8, 2.2, 4, 3);
    }
  }
  // Cerisiers en fleurs encadrant le château
  for (const [cu, cv, r] of [[0.29, 0.36, 8], [0.70, 0.36, 8.5]]) {
    const x = W * cu, y = at(e, cv);
    box(e, x - S, y - r * S, 2 * S, r * S, e.dayTone(0.8), 4);
    for (let k = 0; k < 6; k++) {
      const a = k * 1.05, cx = x + Math.cos(a) * r * 0.68 * S, cy = y - r * 1.2 * S + Math.sin(a) * r * 0.36 * S, q = r * 0.48 * S;
      for (let j = -q; j <= q; j++) for (let i = -q * 1.2; i <= q * 1.2; i++) {
        if (Math.hypot(i / 1.2, j) / q + (hash(cx + i, cy + j) - 0.5) * 0.4 < 1) {
          const pink = hash(cx + i * 3, cy + j) > 0.84;
          e.set(cx + i, cy + j, pink ? 0 : glow(e, 3.6 - (j / q) * 0.5), pink ? 1 : 0);
        }
      }
    }
  }
  return "parapet";
}
export function rome(e) {
  const g = at(e, 0.42); hills(e, 7, 3, 40, 1, 1.9); row(e, at(e, 0.1), 5, { lo: 5, hi: 12, w0: 8, w1: 15, t: 3, a: 4, roof: 2 });
  const d = pen(e, 0.17, at(e, 0.08)); d.body(-15, 0, 30, 11, 3.3, 4); d.win(-14, 1, 28, 9, 9, 2, 1, 2.4, 1.6); d.body(-7.5, 11, 15, 7, 3.4, 4); d.win(-7, 11.5, 14, 6, 6, 1, 0.9, 4, 1.4); d.dome(0, 18, 8, 12, 2.7); for (const x of [-4, 0, 4]) d.line(x, 18, x * 0.3, 29, 0.4, 1.8); d.body(-1.4, 29, 2.8, 4, 3.4, 4); d.rect(-0.3, 33, 0.7, 4, 2, 2);
  land(e, at(e, 0.14), 2.7, 4); const p = pen(e, 0.57, g), R = 40; // Colisée : anneau extérieur haut à gauche, brisé à droite
  for (let x = Math.round(-R * p.K); x <= R * p.K; x++) { const u = x / p.K / R, sag = (1 - Math.sqrt(1 - u * u)) * 6, tall = u < 0.12 ? 35 : u < 0.2 ? 35 - (u - 0.12) * 110 : 25 + noise(x / (2 * p.K), 3) * 1.5; for (let j = 0; j < tall * p.K; j++) { const h = j / p.K, tier = h % 9, col = (Math.asin(clamp(u, -1, 1)) / 1.5708) * 11, f = Math.abs(col - Math.floor(col) - 0.5), arch = h < 27 && tier > 1 && tier < 7 - (f / 0.3) ** 2 * 1.6 && f < 0.3, hole = h > 29 && h < 32 && f < 0.13, rim = tier > 8 && h < 28; e.set(p.X + x, p.foot - 1 - j - sag * p.K * 0.7, arch && e.lamp ? 4 : glow(e, arch || hole ? 0.9 : rim ? 3.7 : 3 + u * e.side(p.X) * 0.7 + (hash(x, j) - 0.5) * 0.35), arch && e.lamp ? 3 : 4); } }
  for (const [u, v, h] of [[0.06, 0.66, 32], [0.95, 0.6, 36], [0.2, 0.52, 22], [0.86, 0.46, 22]]) { const x = e.W * u, y = at(e, v); box(e, x - 0.8 * e.S, y - h * e.S, Math.max(1, 1.8 * e.S), h * e.S, e.dayTone(1.1), 4); for (const q of [-1, 0, 1]) blob(e, x + q * h * 0.22 * e.S, y - h * e.S + Math.abs(q) * 1.5 * e.S, h * 0.15 * e.S, 1.2, h + q, 1.7); }
  const c = pen(e, 0.34, at(e, 0.72)); for (const [x, h] of [[0, 20], [7, 20], [14, 20], [24, 11], [31, 6]]) { c.body(x, 0, 2.6, h, 3.6, 4); c.rect(x - 0.7, 0, 4, 1.2, 2.8, 4); if (h === 20) c.rect(x - 0.7, h, 4, 1.4, 3.8, 4); } c.body(-1.5, 21.4, 19.5, 3, 3.5, 4); return "herbes";
}
export function barcelone(e) {
  const g = at(e, 0.28); hills(e, 13, 5, 34, 0.6, 1.8); row(e, at(e, 0.08), 15, { lo: 6, hi: 13, w0: 8, w1: 14, t: 2.9, a: 4, far: 1 }); row(e, at(e, 0.28), 87, { lo: 13, hi: 17, w0: 9, w1: 15, t: 2.7, a: 4 });
  const a = pen(e, 0.2, at(e, 0.12)); a.dome(0, 0, 5.5, 30, 2); a.win(-4, 1, 8, 22, 4, 8, 0.8, 1.2, 1.2, 0.8);
  const p = pen(e, 0.57, g), spire = (x, w, h, t = 2.9) => { p.poly([[x - w, 0], [x - w, h * 0.45], [x - w * 0.72, h * 0.75], [x - w * 0.25, h], [x + w * 0.25, h], [x + w * 0.72, h * 0.75], [x + w, h * 0.45], [x + w, 0]], (lx, ly) => (Math.abs((ly % 3.2) - 1.6) < 0.7 && Math.abs(lx - x) < w * 0.55 && ly > h * 0.35 && ly < h * 0.93 ? 1.1 : t + ((lx - x) / w) * e.side(p.X) * 0.45), 4); p.ball(x, h + 1, 1.2, 3.9, 2); p.rect(x - 0.3, h + 1, 0.7, 3.4, 3.8); };
  spire(0, 6, 60, 2.6); spire(-9, 4, 45, 2.5); spire(9, 4, 45, 2.5); spire(-18, 3.6, 42); spire(18, 3.6, 42); spire(-11.5, 3.4, 47); spire(11.5, 3.4, 47); spire(-5, 3.4, 51, 3.1); spire(5, 3.4, 51, 3.1);
  p.body(-24, 0, 48, 14, 2.9, 4); p.poly([[-15, 14], [15, 14], [0, 27]], (x, y) => 3.2 + (hash(x * 3, y * 3) - 0.5), 4); p.ball(0, 18, 2.4, 1, e.lamp ? 3 : 0); for (const x of [-14, 0, 14]) p.arch(x, 0, x ? 6 : 8, x ? 9 : 12, 0.8, e.lamp ? 3 : 0); for (const x of [-21, 21]) p.arch(x, 2, 3, 8, 1);
  row(e, at(e, 0.34), 41, { lo: 6, hi: 9, w0: 15, w1: 22, t: 3.1, a: 4, roof: 2 }); trees(e, at(e, 0.4), 22, 3.6, 1.4, 8); land(e, at(e, 0.4), 3.2, 4, 0.5);
  [[0.07, 0.68, 32, 2], [0.18, 0.6, 24, 5], [0.86, 0.6, 26, 3], [0.96, 0.7, 34, 7]].forEach(([u, v, h, k]) => palm(e, e.W * u, at(e, v), h * e.S, 1.4, k)); water(e, at(e, 0.72)); for (const [u, k] of [[0.34, 1], [0.7, 0.8]]) { const b = pen(e, u, at(e, 0.86), k); b.poly([[-6, 1], [6, 1], [4, -1.5], [-4, -1.5]], 0.6); b.poly([[0.6, 2], [7, 2], [0.6, 17]], 3.9); b.poly([[-0.4, 2], [-5, 2], [-0.4, 14]], 3.4); } return "herbes";
}
export function amsterdam(e) {
  const { W, S } = e, g = at(e, 0.4), snow = e.sky === "snow"; const c = pen(e, 0.3, at(e, 0.1)); c.body(-5, 0, 10, 40, 2.6, 4); c.body(-3.6, 40, 7.2, 7, 3.4); c.dome(0, 47, 4, 6, 1.6, 0, 1); c.poly([[-1, 52], [1, 52], [0, 64]], 1.6); c.ball(0, 36, 2.6, () => 4, e.lamp ? 3 : 2);
  for (let x = -3 * S, i = 0; x < W; i++) { const w = (12.5 + hash(i, 2) * 4.5) * S, h = (25 + hash(i, 3) * 9) * S, kind = i % 4, a = [1, 4, 0, 4][Math.floor(hash(i, 6) * 4)], t = [2, 1.5, 3.7, 2.9][Math.floor(hash(i, 6) * 4)], top = g - h, mid = x + w / 2; const col = q => (a === 1 && e.night > 0.5 ? [glow(e, 1.4), 0] : a === 1 ? [0, 1] : [glow(e, t) - e.night * 0.6, a]);
    box(e, x, top, w - 1, h, ...col()); box(e, x + w - 1, top, 1, h, e.dayTone(0.5)); const gh = 9 * S; for (let j = 0; j < gh; j++) { const v = j / gh, half = (kind === 0 ? 0.5 - Math.floor(v * 5) / 11 : kind === 1 ? (v < 0.35 ? 0.5 - v * 0.75 : 0.22) : kind === 2 ? 0.5 * Math.cos(v * 1.35) : 0.5 * (1 - v)) * w; box(e, mid - half, top - j - 1, half * 2 - 1, 1, ...col()); box(e, mid - half, top - j - 1, 1, 1, glow(e, 3.9)); box(e, mid + half - 1, top - j - 1, 1, 1, glow(e, 3.9)); } box(e, x, top, w - 1, 1, glow(e, 3.8));
    for (let r = 0; r < 4; r++) for (let q = 0; q < 3; q++) { const on = e.lamp && hash(i * 5 + q, r) > 0.4, wx = x + w * (0.14 + q * 0.27), wy = top + (3 + r * 6.3) * S; box(e, wx - 1, wy - 1, 2.6 * S + 2, 4 * S + 1, glow(e, 3.9)); box(e, wx, wy, Math.max(1, 2.6 * S), Math.max(2, 3.6 * S), on ? 4 : e.dayTone(0.7), on ? 3 : 0); } box(e, mid - S, top - 5 * S, 2 * S, 3 * S, e.dayTone(0.5)); x += w; }
  quay(e, g + 2 * S, 2.6); trees(e, g + S, 6, 5.5, 1.5, 14); water(e, g + 5 * S);
  const b = pen(e, 0.72, at(e, 0.78)); b.poly([[-40, 0], [-31, 0], [-24, 6], [-12, 9.5], [0, 10.5], [12, 9.5], [24, 6], [31, 0], [80, 0], [80, 13], [16, 15.5], [0, 16], [-16, 15.5], [-40, 12]], (x, y) => 2 + (Math.floor(y * 0.9) % 2) * 0.4, 4); b.poly([[-40, 12], [-16, 15.5], [16, 15.5], [80, 13], [80, 14.4], [16, 17], [-16, 17], [-40, 13.4]], snow ? 4 : 3.7); for (let x = -36; x < 60; x += 8) b.rect(x, 14, 0.6, 5.5, 0.4); b.line(-36, 18.6, 60, 19.4, 0.5, 0.4);
  const v = b; for (const x of [-9, -1]) { v.ball(x, 19.6, 2.8, 0.3); v.ball(x, 19.6, 1.9, 2.6); } v.line(-9, 19.6, -5, 23, 0.6, 0, 1); v.line(-5, 23, -1, 19.6, 0.6, 0, 1); v.line(-9, 19.6, -5.5, 19.6, 0.6, 0, 1); v.line(-2.4, 24, -1, 19.6, 0.6, 0, 1); v.rect(-6.4, 23, 2.6, 0.7, 0.3); v.rect(-3.6, 24, 2.4, 0.6, 0.3);
  boat(e, 0.12, at(e, 0.72), 40, 1, 5); return "parapet";
}
export function venise(e) {
  const { S } = e, g = at(e, 0.26); row(e, at(e, 0.1), 17, { lo: 8, hi: 14, w0: 9, w1: 15, t: 2.9, a: 4, roof: 2 });
  row(e, g, 83, { lo: 9, hi: 14, w0: 10, w1: 16, t: 3.1, a: 4, roof: 2 });
  const p = pen(e, 0.32, g); p.body(-5, 0, 10, 42, 2.1, 4); for (const x of [-3, 0, 3]) p.rect(x - 0.3, 2, 0.6, 38, 1.4, 4); p.body(-5.8, 42, 11.6, 9, 3.7); for (const x of [-3, 0, 3]) p.arch(x, 43, 1.9, 6.5, 0.9, e.lamp ? 3 : 0); p.body(-4.6, 51, 9.2, 4, 2.4, 4); p.poly([[-5, 55], [5, 55], [0, 69]], x => 1.8 + x * 0.12, 5); p.ball(0, 70, 1, 3.8, 2);
  const m = pen(e, 0.52, g); m.body(-14, 0, 46, 21, 3.6, 4); for (let i = 0; i < 11; i++) { m.arch(-11.5 + i * 4.1, 0, 3, 7, 1, e.lamp ? 3 : 0); m.arch(-11.5 + i * 4.1, 8.4, 2.6, 5, 1.4, 0); } for (let i = 0; i < 6; i++) m.arch(-9 + i * 7.6, 15, 2.2, 4.6, 1.2); for (let x = -14; x < 32; x += 2.6) m.poly([[x, 21], [x + 2, 21], [x + 1, 24]], 3.8);
  const d = pen(e, 0.84, at(e, 0.34)); d.body(-19, 0, 38, 15, 3.7); d.arch(0, 0, 8, 13, 1.1, e.lamp ? 3 : 0); for (const x of [-13, 13]) d.arch(x, 2, 4, 9, 1.4); d.poly([[-8, 15], [8, 15], [0, 20]], 3.8); d.body(-11, 15, 22, 9, 3.5); d.win(-10, 16, 20, 7, 6, 1, 1.4, 4, 1.4); for (const x of [-11, 11]) d.ball(x, 21, 3, 3.2); d.dome(0, 24, 12, 15, 2.9); for (const x of [-6, 0, 6]) d.line(x, 24, x * 0.3, 38, 0.4, 2); d.body(-2, 39, 4, 5, 3.6); d.dome(0, 44, 2.4, 3, 2.6); d.rect(-0.3, 47, 0.7, 4, 3);
  water(e, g); d.rect(-24, -1.5, 70, 2.5, 3.2, 4); for (const y of [0]) for (const x of [-19]) d.rect(x, y, 38, 0.8, 3.9);
  const gondola = (u, v, k) => { const q = pen(e, u, at(e, v), k); q.poly([[-21, 6.5], [-17, 2.4], [-8, 0], [8, 0], [17, 2.2], [21, 8.5], [18.5, 5.5], [9, 3.4], [-9, 3.2], [-17, 4.8]], 0.2); q.line(20.6, 8, 20.6, 11, 1.2, 3.4); q.rect(-4, 3, 9, 1.4, 0, 1); q.body(-13.6, 4.5, 2.6, 6.6, 0.4); q.rect(-14, 8, 3.4, 3.4, 3.9); q.rect(-13.6, 8.9, 2.6, 0.7, 0, 1); q.ball(-12.3, 12.8, 1.4, 2.8, 4); q.rect(-14.6, 13.8, 4.6, 0.8, 3.8, 2); q.line(-10, 10, -5, -2.4, 0.6, 1.4, 4); for (let i = -18; i < 18; i++) e.add(q.X + i * q.K, q.foot + 1, -0.8); };
  gondola(0.57, 0.62, 1.05); if (e.W > 150) gondola(0.22, 0.46, 0.75); for (const [u, h] of [[0.05, 22], [0.09, 18], [0.14, 20], [0.8, 17], [0.84, 21]]) { const q = pen(e, u, at(e, 0.86)); for (let y = 0; y < h; y += 2) q.rect(0, y, 1.7, 2, 3.8, (y / 2) % 2 ? 1 : 0); } return "parapet";
}
export function athenes(e) {
  const { W, S, hz } = e, cx = 0.56; hills(e, 9, 5, 42, 2, 2, 4);
  const top = x => { const u = Math.abs(x / W - cx); return hz - 13 * S * (1 - smooth(0.2, 0.36, u)) + noise(x / (5 * S), 3) * 3 * S; }; for (let x = 0; x < W; x++) for (let y = Math.round(top(x)); y < at(e, 0.4); y++) e.set(x, y, clamp(e.dayTone(2.3 + (noise(x / (3 * S), y / (9 * S)) - 0.5) * 2) - e.low * 0.3, 0.4, 4), 4); // rocher
  const p = pen(e, cx, hz - 11 * S); p.rect(-29, 0, 58, 1.4, 3.3, 4); p.rect(-27.5, 1.4, 55, 1.4, 3.7, 4); p.rect(-25, 2.8, 50, 15, 1.1, e.lamp ? 3 : 4); for (let i = 0; i < 9; i++) p.body(-26 + i * 6.1, 2.8, 3.2, 15, 3.6, 4); p.rect(-27, 17.8, 54, 2, 3.8, 4); p.rect(-27, 19.8, 54, 3, 3.1, 4); for (let x = -25; x < 26; x += 4) p.rect(x, 20, 1.4, 2.4, 2.2, 4); p.poly([[-28, 22.8], [28, 22.8], [13, 27.6], [7, 26.8], [2, 31.6], [0, 32]], 3.5, 4); p.poly([[-20, 23.6], [16, 23.6], [0, 29.4]], 2.5, 4);
  const q = pen(e, 0.24, hz + 1 * S); q.rect(-1, 0, 20, 9, 3, 4); for (let i = 0; i < 4; i++) q.rect(i * 5, 1, 2, 6.5, 1.4, 4);
  trees(e, at(e, 0.14), 26, 3.4, 1.3, 6); row(e, at(e, 0.34), 19, { lo: 5, hi: 11, w0: 9, w1: 15, t: 3.7, mix: 0.4 }); row(e, at(e, 0.56), 23, { lo: 6, hi: 12, w0: 12, w1: 20, t: 3.6, a: 4, share: 0.4, roof: 2 }); land(e, at(e, 0.55), 2.6, 4);
  for (const [u, v, h] of [[0.08, 0.66, 32], [0.13, 0.6, 26], [0.9, 0.62, 30], [0.95, 0.7, 36]]) { const x = W * u, y = at(e, v); for (let j = 0; j < h * S; j++) { const v2 = j / (h * S), half = Math.sin(Math.PI * Math.min(1, v2 * 0.85 + 0.14)) * h * 0.11 * S; for (let i = -half; i <= half; i++) e.set(x + i, y - j, e.dayTone(1.1 + (i / (half + 1)) * e.side(x) * 0.5 + (hash(x + i, y - j) - 0.5) * 0.7), 5); } } trees(e, at(e, 0.76), 9, 5, 1.8, 3); return "herbes";
}
export function istanbul(e) {
  const g = at(e, 0.24); hills(e, 5, 3, 50, 1, 2); row(e, at(e, 0.1), 25, { lo: 5, hi: 12, w0: 7, w1: 13, t: 2.8, a: 4, roof: 2 });
  row(e, g, 85, { lo: 9, hi: 13, w0: 8, w1: 14, t: 2.9, a: 4, roof: 2 });
  const mosque = (u, k, t, a) => { const p = pen(e, u, g, k); const min = (x, h) => { p.body(x - 1.1, 0, 2.2, h, 3.6); for (const y of [0.55, 0.75]) p.rect(x - 1.9, h * y, 3.8, 1.3, 3, 0); p.poly([[x - 1.4, h], [x + 1.4, h], [x, h + 9]], 1.3); p.rect(x - 0.2, h + 8, 0.5, 3, 3, 2); }; min(-31, 40); min(31, 40); min(-20, 47); min(20, 47); p.body(-28, 0, 56, 11, t, a); p.win(-27, 1, 54, 9, 14, 2, 1.2, 2.6, 1.2, 0.7); for (const x of [-22, -13, 13, 22]) p.dome(x, 11, 5, 4.6, 2.3); p.body(-14, 11, 28, 6, t, a); p.dome(-10, 16, 7, 7, 2.4); p.dome(10, 16, 7, 7, 2.4); p.body(-9.5, 17, 19, 5, t, a); p.win(-9, 18, 18, 3.4, 8, 1, 1, 2.2, 1.1, 1); p.dome(0, 22, 11.5, 12, 2.6); p.rect(-0.3, 34, 0.7, 5, 3, 2); p.arch(0, 0, 5, 8, 0.8, e.lamp ? 3 : 0); };
  mosque(0.6, 1.02, 3.3, 0); if (e.W > 150) mosque(0.17, 0.6, 2.8, 4); const t = pen(e, 0.93, g); t.body(-4.5, 0, 9, 25, 2.9, 4); t.win(-4, 3, 8, 20, 3, 4, 1, 2, 1.1); t.rect(-5.4, 25, 10.8, 1.4, 3.5, 4); t.body(-3.8, 26, 7.6, 5, 3, 4); t.poly([[-4.6, 31], [4.6, 31], [0, 43]], 1.5);
  trees(e, g + e.S, 24, 3.2, 1.3, 12); quay(e, g + e.S, 2.8); water(e, g + 4 * e.S); boat(e, 0.28, at(e, 0.62), 52); const f = pen(e, 0.28, at(e, 0.62)); f.rect(15, 7, 22, 3, 3.8); f.body(24, 10, 4, 6, 0, 2); f.rect(24, 14.4, 4, 1.6, 0.4); const b = pen(e, 0.78, at(e, 0.5)); b.poly([[-7, 2.4], [8, 2.8], [6, 0], [-5, 0]], 0, 1); b.rect(-1, 2.6, 4, 2.6, 3.8);
  for (const [u, v, r] of [[0.42, 0.55, 4], [0.36, 0.64, 3], [0.8, 0.5, 3]]) { const x = e.W * u, y = e.hz * v + 6 * e.S; for (let i = 0; i <= r * e.S; i++) for (const k of [-1, 1]) e.set(x + k * i, y - Math.sin((i / (r * e.S)) * 2.4) * r * 0.5 * e.S, e.night > 0.5 ? 3 : 3.9); } return "parapet";
}
export function moscou(e) {
  const g = at(e, 0.42), snow = e.sky === "snow"; row(e, at(e, 0.06), 29, { lo: 6, hi: 16, w0: 8, w1: 14, t: 2.6, far: 1 });
  const w = pen(e, 0, at(e, 0.24)), L = e.W / w.K; land(e, at(e, 0.2), 2.7, 4, 0.8); w.rect(0, 0, L, 13, 0, e.night > 0.6 ? 0 : 1); for (let x = 0; x < L; x += 3.4) w.rect(x, 13, 2, 2.4, 1.6, e.night > 0.6 ? 0 : 1); w.rect(0, 9.6, L, 0.7, 3.6);
  const s = pen(e, 0.24, at(e, 0.28)); s.rect(-7, 0, 14, 25, 0, 1); s.arch(0, 0, 5, 9, 0.6); for (const y of [11, 25]) s.rect(-7.6, y, 15.2, 1.2, 3.8); s.rect(-5, 26, 10, 10, 0, 1); s.ball(0, 31, 3.4, () => 0.6); s.ball(0, 31, 2.8, () => 3.9, e.lamp ? 3 : 2); s.rect(-5.6, 36, 11.2, 1, 3.8); s.poly([[-4.4, 37], [4.4, 37], [0.7, 53], [-0.7, 53]], 1.7, 5); s.ball(0, 55, 1.9, 0, 1);
  land(e, at(e, 0.3), 2.7, 4, 0.8); const p = pen(e, 0.62, g);
  const tower = (x, r, h, c, two) => { p.body(x - r * 0.72, 0, r * 1.44, h, 2.2, 4); p.rect(x - r * 0.72, h * 0.62, r * 1.44, 1.1, 3.8); p.rect(x - r * 0.72, h - 1.6, r * 1.44, 1.6, 3.8); p.arch(x, h * 0.7, r * 0.6, h * 0.18, 0.7, e.lamp ? 3 : 0); const dark = c === 5 ? 1.8 : 1; p.dome(x, h, r, r * 1.75, (lx, ly) => dark, c, 1); // bulbes rayés
    for (let j = 0; j < r * 1.75 * p.K; j++) { const v = j / (r * 1.75 * p.K), half = (v < 0.35 ? 0.72 + 0.28 * Math.sin((v / 0.35) * 1.57) : Math.cos(((v - 0.35) / 0.65) * 1.57) ** 1.25) * r * p.K; for (let i = Math.round(-half); i <= half; i++) if (Math.floor(((i / half) * 2.4 + v * (two === 9 ? 0 : 3) + 9) * 1.3) % 2) e.set(Math.round(p.X + x * p.K) + i, Math.round(p.foot - h * p.K) - 1 - j, glow(e, snow ? 4 : 3.7), two === 9 ? 0 : two); } p.rect(x - 0.3, h + r * 1.7, 0.7, 4.5, 3, 2); };
  tower(-13, 5, 30, 5, 2); tower(13, 5, 30, 1, 0); p.body(-5, 0, 10, 34, 2.2, 4); p.rect(-5.6, 33, 11.2, 1.4, 3.8); p.poly([[-5.4, 34], [5.4, 34], [1, 54], [-1, 54]], (x, y) => (Math.floor(y / 3) % 2 ? 3.6 : 2.2), 4); p.dome(0, 54, 2.4, 4.4, 1, 2, 1); p.rect(-0.3, 58, 0.7, 5, 3, 2); tower(-21, 4.6, 19, 1, 2); tower(21, 4.6, 19, 5, 0); tower(-8, 4.4, 21, 0, 1); tower(8, 4.4, 21, 5, 2); p.body(-27, 0, 54, 9, 2.4, 4); for (let i = 0; i < 9; i++) p.arch(-24 + i * 6, 0, 3.6, 7, 0.8, e.lamp && i % 2 ? 3 : 0); p.rect(-27.6, 9, 55.2, 1.4, 3.8);
  for (let i = 0; i < 9; i++) for (const k of [i]) fir(e, e.W * (k < 5 ? k * 0.035 : 0.82 + (k - 5) * 0.05), at(e, 0.5 + hash(k, 3) * 0.12), (16 + hash(k, 5) * 10) * e.S, 1.2, k); return "sapins";
}
export function dubai(e) {
  const g = at(e, 0.2); row(e, at(e, 0.05), 35, { lo: 9, hi: 32, w0: 5, w1: 10, t: 2.8, far: 1, peak: 0.55 });
  const p = pen(e, 0.56, g); for (const [w, h] of [[9, 20], [7.2, 32], [5.6, 43], [4, 53], [2.6, 62], [1.3, 70]]) { p.body(-w, 0, w * 2 - (h % 3), h, 2.9 + h * 0.008); for (let y = 3; y < h; y += 4) p.rect(-w, y, w * 2 - (h % 3), 0.6, 2.1, e.lamp && (y + h) % 3 < 1.6 ? 3 : 0); } p.rect(-0.35, 70, 0.8, 12, 3.2); for (const x of [-3, 0, 3]) p.line(x, 0, x * 0.3, 60, 0.4, 2);
  row(e, g, 39, { lo: 11, hi: 26, w0: 8, w1: 13, t: 2.4, peak: 0.75, a: 4, share: 0.4 }); water(e, g, 2.6);
  const b = pen(e, 0.2, at(e, 0.42)); b.poly([[-18, 0], [18, 0], [15, 3], [-15, 3]], 3.2, 4); const pts = []; for (let i = 0; i <= 12; i++) { const v = i / 12; pts.push([10 - v * v * 14 + Math.sin(v * 3.14) * 5, 3 + v * 40]); } b.poly([[-5, 3], ...pts, [-5, 46]], (x, y) => 3.7 - (Math.floor(y / 3.4) % 2) * 0.35 - (x > 6 ? 0.5 : 0)); b.line(-5, 3, -5, 53, 1.1, 1.8); b.rect(-9, 38, 8, 1.2, 1.6); for (let y = 6; y < 40; y += 3.4) b.line(-4, y, 7, y, 0.4, 1.8, e.lamp ? 3 : 0);
  land(e, x => at(e, 0.66) + Math.sin(x / (22 * e.S)) * 2.4 * e.S, 3.3, 4, 0.6); [[0.42, 0.78, 27, 2], [0.5, 0.74, 21, 5], [0.86, 0.76, 30, 3], [0.95, 0.82, 36, 8]].forEach(([u, v, h, k]) => palm(e, e.W * u, at(e, v), h * e.S, 1.5, k)); const y = pen(e, 0.66, at(e, 0.52)); y.poly([[-14, 3], [15, 4], [11, 0], [-12, 0]], 3.9); y.rect(-9, 3, 13, 2.6, 1.2); y.rect(-7, 5.6, 8, 2, 3.8); return "dunes";
}
export function lecaire(e) {
  const { W, S, hz } = e; for (const [u, h] of [[0.05, 26], [0.9, 30]]) { const m = pen(e, u, hz + 2 * S); m.body(-1.6, 0, 3.2, h, 2.6, 4); m.rect(-2.6, h * 0.65, 5.2, 1.3, 2.2, 4); m.dome(0, h, 1.8, 4, 2, 4, 1); } row(e, at(e, 0.05), 45, { lo: 3, hi: 9, w0: 6, w1: 12, t: 2.7, a: 4, far: 1 });
  land(e, x => hz + 3 * S + Math.sin(x / (30 * S)) * 2 * S, 3.2, 4, 0.6); const pyr = (u, v, w, h, cap) => { const p = pen(e, u, at(e, v)); const edge = -w * 0.16 * e.side(p.X); for (let j = 0; j < h * p.K; j++) { const y = j / p.K, half = w * (1 - y / h); for (let i = Math.round(-half * p.K); i <= half * p.K; i++) { const x = i / p.K, lit = (x - edge * (1 - y / h)) * e.side(p.X) > 0; e.set(p.X + i, p.foot - 1 - j, clamp(e.dayTone((lit ? 3.4 : 1.8) + (cap && y > h * 0.76 ? 0.5 : 0) - (Math.floor(y / 1.7) % 2) * 0.28 + (hash(i >> 1, j) - 0.5) * 0.45) - e.low * 0.35, 0.4, 4), 4); } } };
  pyr(0.36, 0.14, 31, 41, 0); pyr(0.66, 0.24, 36, 47, 1); pyr(0.89, 0.3, 19, 23, 0);
  const p = pen(e, 0.27, at(e, 0.64)); // Sphinx
  p.poly([[-7, 0], [44, 0], [45, 8], [41, 13], [30, 14], [8, 13], [2, 9], [-7, 4]], (x, y) => 1.5 + (Math.floor(y / 1.8) % 2) * 0.45 + y * 0.04, 4); p.rect(-15, 0, 22, 3.6, 2.1, 4); p.poly([[-3, 9], [11, 9], [9.4, 22], [6.6, 26], [0.4, 26], [-2, 22]], (x, y) => 0.9 + (Math.floor(y / 1.3) % 2) * 0.8, 4); p.poly([[-1.4, 12.5], [4.6, 12.5], [5.4, 23], [-1.4, 23]], 2.5, 4); p.rect(-1, 19.4, 1.6, 1, 0.3); p.rect(2.6, 19.4, 1.6, 1, 0.3); p.rect(-0.8, 15, 3.4, 0.7, 1.2, 4); for (let i = -15; i < 45; i++) for (let j = 0; j < 2; j++) e.add(p.X + i * p.K, p.foot + j, -0.8);
  [[0.05, 0.72, 34, 2], [0.13, 0.62, 25, 4], [0.86, 0.66, 27, 3], [0.95, 0.74, 35, 6]].forEach(([u, v, h, k]) => palm(e, W * u, at(e, v), h * S, 1.4, k)); const c = pen(e, 0.7, at(e, 0.7)); c.rect(-5, 6, 10, 4, 1, 4); c.dome(0, 9.6, 2.8, 4, 1, 4); for (const x of [-4.6, -2.8, 2.2, 4]) c.rect(x, 0, 0.9, 7, 0.9, 4); c.line(5, 8, 8.6, 13.4, 1.4, 1, 4); c.rect(8, 13, 3.6, 1.8, 1, 4); c.rect(-2, 12, 4, 1.4, 0, 1); return "dunes";
}
export function sydney(e) {
  const g = at(e, 0.2); row(e, at(e, 0.16), 47, { lo: 8, hi: 33, w0: 6, w1: 11, t: 2.7, far: 1, peak: 0.86 }); const t = pen(e, 0.8, at(e, 0.08)); t.rect(-0.9, 0, 1.9, 40, 1); t.body(-3.4, 38, 6.8, 5, 2.2, 2); t.rect(-0.3, 43, 0.7, 9, 0.8);
  trees(e, g, 30, 3.4, 1.4, 21); water(e, g, 2.5); const b = pen(e, 0.24, at(e, 0.24)), R = 47, arc = (x, h) => h * (1 - (x / R) ** 2); // pont du port
  for (let x = -R; x <= R; x += 0.5) { b.rect(x, 9 + arc(x, 25), 0.7, 1.5, 1.1); b.rect(x, 9 + arc(x, 25) - 5 + Math.abs(x / R) * 4, 0.7, 1.2, 1.1); } for (let x = -R; x < R; x += 4.6) { const y = 9 + arc(x, 25), y2 = 9 + arc(x + 4.6, 25) - 4; b.line(x, y, x + 4.6, y2, 0.5, 1.4); if (y > 14) b.rect(x, 13, 0.6, Math.max(0.1, y - 17), 1.6); } b.rect(-70, 11, 150, 2.4, 1.3); for (let x = -68; x < 78; x += 6) if (e.lamp) b.rect(x, 13.4, 1, 1, 4, 3); for (const x of [-R - 3, R - 1]) { b.body(x - 3, 0, 5, 23, 3, 4); b.body(x + 4, 0, 5, 23, 3, 4); }
  const p = pen(e, 0.66, at(e, 0.48), 1.12); p.poly([[-37, -2], [40, -2], [36, 5], [-33, 5]], 2.4, 4); p.rect(-33, 5, 69, 1, 3.4, 4); p.win(-30, 0, 62, 4, 16, 1, 2, 1.8, 1.2, 0.8);
  const shell = (x, w, h, d) => { const q = []; for (let i = 0; i <= 10; i++) { const v = i / 10; q.push([x + d * w * (1 - Math.cos(v * 1.57)) * 0.98, 6 + h * Math.sin(v * 1.57)]); } p.poly([[x, 6], ...q, [x + d * w * 0.72, 6 + h * 0.42], [x + d * w * 0.6, 6]], lx => 3.95 - Math.abs(Math.floor((lx - x) / 2.2) % 2) * 0.35); p.poly([[x + d * w * 0.6, 6], [x + d * w * 0.72, 6 + h * 0.42], [x + d * w * 0.97, 6 + h * 0.96], [x + d * w * 0.8, 6]], 1.2, e.lamp ? 3 : 4); };
  shell(-30, 14, 13, 1); shell(-22, 19, 23, 1); shell(-10, 22, 30, 1); shell(31, 15, 15, -1); shell(10, 16, 21, 1); shell(22, 13, 13, 1); boat(e, 0.16, at(e, 0.62), 36, 1, 5); if (e.W > 150) { const s = pen(e, 0.46, at(e, 0.74)); s.poly([[-6, 1], [6, 1], [4, -1.4], [-4, -1.4]], 0.5); s.poly([[0.5, 2], [7, 2], [0.5, 18]], 3.9); s.poly([[-0.5, 2], [-5, 2], [-0.5, 15]], 0, 1); } return "herbes";
}
export function rio(e) {
  const { W, S, hz } = e, g = at(e, 0.16), rock = (u, w, h, tone, seed, pow = 2.6) => { const cx = W * u; for (let x = Math.round(cx - w * S); x < cx + w * S; x++) { const q = Math.abs(x - cx) / (w * S), top = h * S * (1 - q ** pow) + (noise(x / (4 * S), seed) - 0.5) * 2 * S; for (let j = 0; j < top; j++) { const v = j / (h * S), green = v < 0.42 + noise(x / (5 * S), seed + 5) * 0.3 || pow < 2; e.set(x, g - j, clamp(e.dayTone(e.sky === "snow" && v > 0.6 ? 3.6 : tone + ((x - cx) / (w * S)) * e.side(cx) * 0.7 + (noise(x / (2.4 * S), j / (green ? 2.4 * S : 8 * S)) - 0.5) * 1) - e.low * 0.3, 0.4, 4), green ? 5 : 4); } } };
  rock(0.06, 60, 26, 2.2, 1, 1.6); rock(0.27, 34, 45, 2, 2, 1.25); rock(0.48, 44, 18, 2.1, 3, 1.8); const c = pen(e, 0.27, g - 43 * S); c.rect(-1.2, 0, 2.4, 2, 3); c.rect(-0.7, 2, 1.6, 6.4, 3.9); c.rect(-3.8, 5.8, 7.8, 1.2, 3.9); c.ball(0.1, 9, 0.9, 3.9); // au sommet du Corcovado
  rock(0.98, 30, 20, 2, 6, 1.8); rock(0.71, 21, 53, 2.4, 4, 3); rock(0.88, 25, 21, 2.2, 5, 2.4); const a = pen(e, 0.71, g), x2 = (W * 0.17) / a.K; a.rect(-3, 51.5, 7, 2.6, 3.6); a.rect(x2 - 3, 20, 7, 2.6, 3.6); a.line(2, 53, x2, 22, 0.4, 0.5); a.rect(x2 * 0.5 - 2, 34, 5, 3.4, 0, 1);
  row(e, g + 2 * S, 51, { lo: 4, hi: 11, w0: 5, w1: 9, t: 3.5, mix: 0.6 }); water(e, g + S, 2.7); for (const [u, v, k] of [[0.35, 0.3, 0.9], [0.52, 0.42, 1.1], [0.83, 0.26, 0.8]]) { const s = pen(e, u, at(e, v), k); s.poly([[-5, 1], [5, 1], [3.4, -1], [-3.4, -1]], 0.6); s.poly([[0.4, 1.6], [5.5, 1.6], [0.4, 12]], 3.9); }
  const shore = x => at(e, 0.58) + Math.sin(x / (52 * S) + 1.1) * 7 * S; land(e, shore, 3.6, 4, 0.4); for (let x = 0; x < W; x++) box(e, x, shore(x) - S, 1, 1.8 * S, glow(e, 4)); const wave = at(e, 0.8); for (let y = wave; y < e.rows; y++) for (let x = 0; x < W; x++) e.set(x, y, e.dayTone(Math.sin((y - wave) / (1.5 * S) + Math.sin(x / (5 * S)) * 1.5) > 0 ? 3.9 : 0.8));
  if (!e.wet && e.night < 0.5 && e.sky !== "snow") for (const [u, v, k] of [[0.32, 0.72, 1], [0.44, 0.7, 2], [0.58, 0.75, 1], [0.7, 0.72, 2]]) { const s = pen(e, u, at(e, v)); s.rect(-0.3, 0, 0.7, 6, 1.4, 4); s.dome(0, 5, 6, 4.4, 0, k); s.rect(-1, 5, 2, 3.6, 3.9); } [[0.07, 0.86, 40, 2], [0.17, 0.82, 30, 4], [0.9, 0.84, 34, 3], [0.99, 0.88, 42, 7]].forEach(([u, v, h, k]) => palm(e, W * u, at(e, v), h * S, 1.5, k)); return "feuillage";
}
export function sanfrancisco(e) {
  const { W, S, hz } = e, g = at(e, 0.12); hills(e, 13, 7, 40, 2.4, 2.2, 4); row(e, at(e, 0.05), 53, { lo: 0, hi: 24, w0: 5, w1: 9, t: 2.9, far: 1, peak: 0.12 }); const y = pen(e, 0.13, at(e, 0.06)); y.poly([[-5, 0], [5, 0], [0, 45]], (x, h) => 3.4 + x * 0.1 - (Math.floor(h / 2.4) % 2) * 0.4);
  water(e, g, 2.4); const p = pen(e, 0, at(e, 0.5)), L = W / p.K, a = L * 0.36, b = L * 0.82, deck = 19, H = 58, sag = x => { const half = (b - a) / 2, c = (a + b) / 2; return x < a ? deck + 2 + (H - deck - 2) * (x / a) ** 1.7 : x > b ? deck + 2 + (H - deck - 2) * Math.max(0, 1 - (x - b) / (L * 0.4)) ** 1.7 : deck + 3 + (H - deck - 3) * ((x - c) / half) ** 2; };
  const C = 1; for (let x = 0; x < L; x += 0.4) p.rect(x, sag(x), 0.8, 1.2, 0, C); for (let x = 2; x < L; x += 4) p.rect(x, deck, 0.35, Math.max(0.1, sag(x) - deck), 0, C); p.rect(0, deck - 2.6, L, 2.8, 0, C); for (let x = 0; x < L; x += 3) p.line(x, deck - 5, x + 1.5, deck - 2, 0.4, 0, C); p.rect(0, deck - 5.4, L, 0.8, 0, C); for (let x = 5; x < L; x += 11) if (e.lamp) p.rect(x, deck + 0.4, 1.2, 1.2, 4, 3);
  for (const x of [a, b]) { for (const q of [-3.4, 1.8]) { p.rect(x + q, 0, 2, H + 2, 0, C); p.rect(x + q + 1.4, 0, 0.6, H + 2, 1.2); } for (const h of [30, 39, 47.5, 56]) p.rect(x - 3.4, h, 7.2, 2.6, 0, C); p.body(x - 6, -4, 12, 6, 2.8, 4); }
  const f = pen(e, 0.97, at(e, 0.62)); f.poly([[-26, 0], [20, 0], [20, 24], [6, 20], [-6, 12], [-16, 8]], (x, h) => 2 + (hash(x * 2, h * 2) - 0.5) * 1.1, 4); trees(e, at(e, 0.42), 7, 5, 1.4, 4, 0.9, 1.02); if (!e.wet && e.night < 0.7) for (let x = 0; x < W; x++) for (let j = -5 * S; j < 6 * S; j++) { const m = fbm(x / (26 * S), j / (7 * S) + 3) * (1 - Math.abs(j) / (6 * S)); if (m > 0.3) e.add(x, at(e, 0.13) + j, (m - 0.3) * 5); } // nappe de brume
  for (const [u, v, k] of [[0.55, 0.6, 1], [0.66, 0.5, 0.7]]) { const s = pen(e, u, at(e, v), k); s.poly([[-6, 1], [6, 1], [4, -1.4], [-4, -1.4]], 0.6); s.poly([[0.5, 2], [7, 2], [0.5, 15]], 3.9); s.poly([[-0.5, 2], [-4.6, 2], [-0.5, 12]], 3.5); } return "herbes";
}
export function pekin(e) {
  const { W, S } = e, snow = e.sky === "snow", g = at(e, 0.46); hills(e, 17, 7, 24, 0.7, 2.1); hills(e, 8, 5, 31, 2.6, 1.6); trees(e, at(e, 0.16), 34, 5, 1.2, 31); land(e, at(e, 0.14), 3, 4, 0.5);
  const roof = (p, y, w, h, up, a) => { p.poly([[-w - 3, y + 2], [-w, y], [w, y], [w + 3, y + 2], [up + 1.4, y + h * 0.55], [up, y + h], [-up, y + h], [-up - 1.4, y + h * 0.55]], x => (snow ? 3.8 : 1.6 + (Math.floor(Math.abs(x) * 0.9) % 2) * 0.7 + (x * e.side(p.X) > 0 ? 0.3 : 0)), snow ? 0 : a); p.rect(-w - 1, y - 0.6, w * 2 + 2, 1, 3, 2); };
  for (const u of W > 150 ? [0.1, 0.94] : [0.05, 0.97]) { const q = pen(e, u, at(e, 0.34)); q.rect(-20, 0, 40, 9, 0, 1); q.win(-19, 1, 38, 7, 9, 1, 2, 5, 3.4, 0.8); q.poly([[-25, 11], [-21, 9], [21, 9], [25, 11], [16, 17], [-16, 17]], x => 1.2 + (Math.floor(Math.abs(x)) % 2) * 0.2, snow ? 0 : 2); q.rect(-16, 17, 32, 1.2, 2, 4); }
  const p = pen(e, 0.52, g); for (let i = 0; i < 3; i++) { p.body(-40 + i * 6, i * 4, 80 - i * 12, 4, 3.6); p.rect(-40 + i * 6, i * 4 + 3.4, 80 - i * 12, 0.7, 4); for (let x = -39 + i * 6; x < 39 - i * 6; x += 3) p.rect(x, i * 4 + 0.8, 0.6, 2.2, 2.6); } p.poly([[-6, 0], [6, 0], [4.4, 12], [-4.4, 12]], (x, y) => 3.9 - (Math.floor(y * 1.2) % 2) * 0.7); // temple du Ciel
  p.rect(-18, 12, 36, 9, 0, 1); p.win(-17, 12.6, 34, 8, 10, 1, 1.8, 6, 3.3, 0.9); p.arch(0, 12, 5, 8, 0.6, e.lamp ? 3 : 0); roof(p, 21, 22, 7, 14, 0); p.rect(-13.6, 28, 27.2, 5, 0, 1); p.win(-13, 28.5, 26, 4, 8, 1, 1.4, 2.6, 3, 0.9); roof(p, 33, 17, 7, 10, 0); p.rect(-9.6, 40, 19.2, 4.6, 0, 1); p.win(-9, 40.4, 18, 3.6, 6, 1, 1.4, 2.4, 3, 0.9); roof(p, 44.6, 13, 13, 1.6, 0); p.ball(0, 59, 2, 3.8, 2);
  for (const [u, v] of [[0.2, 0.72], [0.84, 0.72]]) { const q = pen(e, u, at(e, v)); q.rect(-0.4, 0, 0.9, 16, 0, 1); q.rect(-0.4, 15, 6, 0.9, 0, 1); q.ball(4.6, 11, 3, 0, 1); q.rect(3.4, 7.4, 2.4, 0.8, 2, 2); q.rect(4.4, 4.4, 0.6, 3, 2, 2); } trees(e, at(e, 0.74), 5, 6, 1.3, 2, -0.02, 0.16); trees(e, at(e, 0.74), 5, 6, 1.3, 6, 0.88, 1.03); return "herbes";
}
export function hongkong(e) {
  const g = at(e, 0.24); hills(e, 27, 9, 34, 0.3, 1.9); row(e, at(e, 0.06), 57, { lo: 16, hi: 40, w0: 5, w1: 9, t: 2.8, far: 1, peak: 0.5 });
  const i = pen(e, 0.8, g); i.body(-6, 0, 12, 50, 2.8); i.poly([[-6, 50], [6, 50], [4.4, 58], [-4.4, 58]], 3.2); for (let x = -4; x < 5; x += 2) i.rect(x, 57, 0.7, 3.4, 3.6); i.win(-5, 1, 10, 48, 4, 13, 1, 1.7, 1.6, 0.6); row(e, g, 61, { lo: 13, hi: 37, w0: 7, w1: 12, t: 2.3, peak: 0.55, a: 4, share: 0.3 });
  const p = pen(e, 0.42, g); p.poly([[-7, 0], [7, 0], [7, 26], [3.5, 38], [3.5, 46], [0, 55], [-3.5, 50], [-7, 36]], x => 1 + x * 0.05); for (const y of [2, 15, 28]) { p.line(-7, y, 7, y + 13, 0.8, 3.9); p.line(7, y, -7, y + 13, 0.8, 3.9); } p.rect(-7, 0, 0.8, 36, 3.9); p.rect(6.4, 0, 0.8, 26, 3.9); p.rect(-1.8, 51, 0.8, 14, 1); p.rect(0.8, 52, 0.8, 13, 1);
  p.rect(-7, 0, 0.8, 36, 3.9); quay(e, g + e.S, 2.8); water(e, g + 4 * e.S); const junk = (u, v, k) => { const q = pen(e, u, at(e, v), k); q.poly([[-22, 7], [-18, 1], [-12, -1.5], [12, -1.5], [19, 3], [23, 10], [15, 5], [-14, 4.4]], 1, 4); q.rect(11, 5, 8, 4, 1.7, 4); for (const [x, w, h] of [[-13, 9, 22], [-1, 14, 34], [13, 8, 21]]) { q.rect(x, 4, 0.8, h + 3, 0.6, 4); const pts = []; for (let n = 0; n <= 6; n++) { const s = n / 6; pts.push([x + w * (0.75 + 0.35 * Math.sin(s * 3)) * (1 - s * 0.45), 7 + s * h]); } q.poly([[x - w * 0.34, 7], ...pts, [x - w * 0.12, 7 + h]], 0, 1); for (let y = 10; y < 6 + h; y += 4) q.line(x - w * 0.3, y, x + w * (0.98 - ((y - 7) / h) * 0.4), y + 1, 0.5, 0.8); } for (let n = -18; n < 18; n++) e.add(q.X + n * q.K, q.foot + 3 * q.K, -0.8); };
  junk(0.56, 0.68, 1.02); boat(e, 0.12, at(e, 0.52), 28, 1, 5); return "parapet";
}
export function singapour(e) {
  const { W, S } = e, g = at(e, 0.26); row(e, at(e, 0.06), 63, { lo: 9, hi: 42, w0: 6, w1: 11, t: 2.7, far: 1, peak: 0.12 }); row(e, at(e, 0.22), 67, { lo: 7, hi: 34, w0: 8, w1: 12, t: 2.3, peak: 0.08 });
  const p = pen(e, 0.6, g); for (const x of [-27, -4, 19]) { p.poly([[x - 5, 0], [x + 5.4, 0], [x + 3.6, 40], [x - 2.4, 40]], (lx, y) => (Math.floor(y / 2.2) % 2 ? 3.6 : 2.4) + (lx - x) * 0.05); p.poly([[x + 0.4, 0], [x + 2.4, 0], [x + 1, 26]], 1); if (e.lamp) for (let k = 0; k < 26; k++) p.rect(x - 2.4 + hash(k, x) * 5.4, 2 + hash(x, k) * 36, 1, 1, 4, 3); } p.poly([[-37, 43], [-33, 40], [27, 40], [36, 42.6], [38, 45], [-37, 45]], 3.7); p.rect(-34, 40, 60, 1, 1.4); for (let x = -31; x < 32; x += 3.4) p.ball(x, 46, 1.5, 1.4, 5);
  const l = pen(e, 0.3, g + S); for (let k = -4; k <= 4; k++) { const a = k * 0.3; l.poly([[k * 1.2 - 1.4, 0], [k * 1.2 + 1.4, 0], [Math.sin(a) * 15 + 2, 5 + Math.cos(a) * 13], [Math.sin(a) * 15 - 1.6, 6 + Math.cos(a) * 14]], 3.9 - (Math.abs(k) % 2) * 0.55); }
  trees(e, g + S, 26, 3.6, 1.5, 17); quay(e, g + 2 * S, 3); water(e, g + 5 * S); land(e, x => at(e, 0.78) - (x > W * 0.62 ? smooth(0.62, 0.85, x / W) * 13 * S : 0) - (x < W * 0.2 ? smooth(0.2, 0, x / W) * 9 * S : 0), 1.8, 5, 1.2);
  for (const [u, v, h] of [[0.78, 0.82, 36], [0.91, 0.78, 46], [0.07, 0.84, 34]]) { const q = pen(e, u, at(e, v)); q.poly([[-2.6, 0], [2.6, 0], [1.6, h * 0.7], [-1.6, h * 0.7]], (x, y) => 1.7 + (hash(x * 2, y * 2) - 0.5) * 1.2, 5); for (let k = -6; k <= 6; k++) { const x = k * h * 0.058; q.line(k * 0.25, h * 0.6, x, h - Math.abs(k) * 0.2, 0.6, 2.2, e.lamp ? (k % 2 ? 3 : 1) : 1); } q.rect(-h * 0.36, h - 1.4, h * 0.72, 1, 1.6, e.lamp ? 3 : 5); } boat(e, 0.42, at(e, 0.6), 30, 1, 1); return "feuillage";
}
export function berlin(e) {
  const g = at(e, 0.42); row(e, at(e, 0.08), 69, { lo: 7, hi: 16, w0: 8, w1: 14, t: 2.7, far: 1 }); const t = pen(e, 0.2, at(e, 0.1)); t.poly([[-1.8, 0], [1.8, 0], [1, 42], [-1, 42]], 3.3); t.ball(0, 45, 4.6, 3.1); t.rect(-4.4, 44.4, 8.8, 1, 1.3, e.lamp ? 3 : 0); t.rect(-0.9, 49, 1.8, 5, 3.2); for (let y = 54; y < 68; y += 2) t.rect(-0.4, y, 0.8, 2, 3.8, (y / 2) % 2 ? 1 : 0);
  const d = pen(e, 0.89, at(e, 0.12)); d.body(-18, 0, 40, 13, 2.9, 4); d.win(-17, 1, 38, 11, 11, 2, 1.2, 3, 1.4); d.dome(0, 13, 8, 10, 3.4); for (const x of [-5, 0, 5]) d.line(x, 13, x * 0.3, 22, 0.4, 1.8, e.lamp ? 3 : 0); d.rect(-8, 17, 16, 0.6, 2);
  row(e, at(e, 0.2), 71, { lo: 8, hi: 12, w0: 14, w1: 20, t: 3.1, a: 4, roof: 1 }); trees(e, at(e, 0.26), 26, 5, 1.5, 41); land(e, at(e, 0.26), 2.9, 4, 0.5);
  const p = pen(e, 0.55, g); for (const s of [-1, 1]) { p.body(s * 42 - 9, 0, 18, 15, 3, 4); for (const x of [-6, 0, 6]) p.body(s * 42 + x - 1, 0, 2, 12, 3.6, 4); p.poly([[s * 42 - 10, 15], [s * 42 + 10, 15], [s * 42, 20]], 3.3, 4); } p.rect(-31, 0, 62, 24, 1, e.lamp ? 3 : 4); for (let i = 0; i < 6; i++) { const x = -29 + i * 11; p.body(x - 1.9, 1, 3.8, 23, 3.4, 4); p.rect(x - 2.8, 0, 5.6, 1.4, 3, 4); p.rect(x - 2.6, 23, 5.2, 1.4, 3.7, 4); } // porte de Brandebourg
  p.rect(-33, 24, 66, 2, 3.7, 4); p.rect(-32, 26, 64, 4, 3, 4); for (let x = -31; x < 32; x += 4.4) p.rect(x, 26.4, 1.4, 3, 2.2, 4); p.rect(-33.4, 30, 66.8, 1.4, 3.8, 4); p.rect(-17, 31.4, 34, 5, 3.2, 4); p.rect(-18, 36.2, 36, 1, 3.8, 4);
  for (const x of [-9, -4.4, 0.2, 4.8]) { p.poly([[x, 40], [x + 5, 40.4], [x + 7, 44.6], [x + 5.4, 45], [x + 4, 43], [x, 43]], 1.6, 5); p.rect(x + 0.4, 37, 0.8, 3.4, 1.4, 5); p.rect(x + 4, 37, 0.8, 3.6, 1.4, 5); } p.rect(-12, 38.6, 4, 3, 1.8, 5); p.rect(-10.8, 41, 2, 6.4, 1.8, 5); p.ball(-9.8, 48.4, 1.1, 2, 5); p.line(-8.4, 40, -7, 53, 0.5, 1.6, 5); p.ball(-7, 53, 1.3, 2, 2); p.poly([[-14.6, 48], [-10.6, 46.4], [-10.6, 43]], 2, 5);
  for (const u of [0.1, 0.92]) { const q = pen(e, u, at(e, 0.72)); q.rect(-0.5, 0, 1, 20, 0.5); q.rect(-5, 18.4, 10, 0.8, 0.5); for (const x of [-5, 0, 5]) q.ball(x, 20.6, 1.6, 3.9, e.lamp ? 3 : 0); } trees(e, at(e, 0.72), 4, 8, 1.7, 3, -0.03, 0.08); trees(e, at(e, 0.72), 4, 8, 1.7, 8, 0.94, 1.04); return "herbes";
}
export function kyoto(e) {
  const { W, S } = e, snow = e.sky === "snow", g = at(e, 0.44);
  // Montagnes brumeuses d'Arashiyama
  hills(e, 18, 8, 30, 0.5, 2.0, 5);
  hills(e, 9, 5, 24, 2.1, 1.5, 5);
  // Forêt de bambous à gauche
  for (let i = 0; i < 8; i++) {
    const bx = W * (0.04 + i * 0.025);
    for (let y = Math.round(g - (34 + (i % 3) * 8) * S); y < g + 8 * S; y++) {
      e.set(bx, y, e.dayTone((Math.floor(y / (4 * S)) % 2 ? 2.4 : 1.5)), 5);
      if (S > 0.7) e.set(bx + 1, y, e.dayTone(1.1), 5);
    }
  }
  land(e, g - 6 * S, 2.2, 5, 0.8);
  // Pagode Yasaka 5 étages au centre-gauche
  const p = pen(e, 0.42, g + 2 * S);
  for (let i = 0; i < 5; i++) {
    const y = i * 9.2, hw = 10.5 - i * 1.4;
    p.body(-hw * 0.72, y, hw * 1.44, 6.0, 2.8, 4);
    p.win(-hw * 0.55, y + 1.0, hw * 1.1, 3.8, 3, 1, 1.2, 2.2, 1.0, e.lamp ? 0.9 : 0.35);
    p.poly(
      [[-hw - 3.0, y + 6.2], [-hw, y + 5.2], [hw, y + 5.2], [hw + 3.0, y + 6.2], [hw * 0.65, y + 9.0], [-hw * 0.65, y + 9.0]],
      snow ? 3.9 : 0.95,
      0
    );
  }
  p.rect(-0.5, 46, 1.0, 12, 2.4, 2);
  // Torii vermillon Fushimi Inari à droite
  const t = pen(e, 0.76, at(e, 0.62));
  t.rect(-10, 0, 2.6, 26, 3.4, 1);
  t.rect(7.4, 0, 2.6, 26, 3.4, 1);
  t.rect(-12, 18.5, 24, 2.4, 3.4, 1);
  t.rect(-1.2, 20.5, 2.4, 4.5, 0.7);
  t.poly([[-15, 26], [15, 26], [12.5, 24], [-12.5, 24]], 3.6, 1);
  t.rect(-15.5, 26, 31, 1.6, snow ? 3.9 : 0.6);
  // Petit étang réfléchissant & érables rouges d'automne
  water(e, at(e, 0.68), 2.1);
  for (const [u, v, r, acc] of [[0.18, 0.56, 8, 1], [0.60, 0.56, 7, 1], [0.92, 0.58, 9, 1]]) {
    const x = W * u, y = at(e, v);
    box(e, x - 0.8 * S, y - r * S, 1.6 * S, r * S, e.dayTone(0.7), 4);
    blob(e, x, y - r * 1.1 * S, r * 0.65 * S, 2.6, Math.round(u * 99), 1.3);
    for (let k = -3; k <= 3; k++) e.set(x + k * S, y - r * 1.2 * S, 3.5, acc);
  }
  return "herbes";
}
export function seoul(e) {
  const { W, S } = e, g = at(e, 0.30);
  // Colline boisée Namsan à droite + N Seoul Tower illuminée
  hills(e, 14, 11, 46, 2.2, 1.6, 5);
  row(e, at(e, 0.08), 31, { lo: 10, hi: 32, w0: 6, w1: 11, t: 2.5, far: 1, peak: 0.28 });
  row(e, g, 47, { lo: 12, hi: 28, w0: 8, w1: 14, t: 2.2, peak: 0.32, a: 4, share: 0.25 });
  // N Seoul Tower
  const n = pen(e, 0.72, at(e, 0.14));
  n.body(-2.0, 0, 4.0, 28, 3.4);
  n.body(-6.2, 28, 12.4, 5.2, 3.8);
  n.win(-5.4, 29, 10.8, 3.2, 5, 1, 1.2, 1.8, 1.0, e.lamp ? 0.95 : 0.45);
  n.poly([[-4.5, 33.2], [4.5, 33.2], [1.4, 37.5], [-1.4, 37.5]], 3.5);
  n.rect(-0.5, 37.5, 1.0, 14, 3.6, e.lamp ? 1 : 0);
  if (e.lamp) n.ball(0, 51.5, 1.2, 4, 3);
  // Rivière Han + pont Banpo illuminé
  quay(e, g + 1, 2.6);
  water(e, g + 4 * S, 2.1);
  const br = pen(e, 0.5, at(e, 0.62));
  br.rect(-85, 4, 170, 3.0, 2.4);
  for (let x = -72; x <= 72; x += 24) br.body(x - 1.8, 0, 3.6, 5.2, 1.9);
  if (e.lamp) {
    for (let x = -78; x <= 78; x += 10) {
      br.rect(x, 7.0, 1.4, 1.4, 4, x % 20 === 0 ? 3 : 1);
    }
  }
  boat(e, 0.24, at(e, 0.74), 32, 1, 5);
  return "parapet";
}
export function montsaintmichel(e) {
  const { W, S, hz } = e, snow = e.sky === "snow", g = at(e, 0.36);
  // Mer / grève plate et reflets
  water(e, hz + 2 * S, 2.4);
  // Bancs de sable à marée basse
  for (let x = 0; x < W; x++) {
    const sTop = at(e, 0.72) + Math.sin(x / (32 * S)) * 3 * S;
    for (let y = Math.round(sTop); y < e.rows; y++) {
      e.set(x, y, e.dayTone(2.85 + (noise(x / (5 * S), y / 2) - 0.5) * 0.5), snow ? 0 : 4);
    }
  }
  // Îlot rocheux conique du Mont-Saint-Michel
  const m = pen(e, 0.52, g + 4 * S);
  m.poly([[-38, 0], [38, 0], [28, 12], [16, 22], [6, 28], [-6, 28], [-18, 21], [-30, 11]], (x, y) => 1.9 + (noise(x / 3, y / 3) - 0.5) * 1.1, 4);
  // Remparts & village médiéval étagé
  m.rect(-34, 0, 68, 6, 3.0, 4);
  for (let x = -30; x <= 26; x += 8) {
    m.body(x, 6, 6, 5 + (Math.abs(x) % 4), 3.4, 4);
    m.poly([[x - 0.5, 11 + (Math.abs(x) % 4)], [x + 6.5, 11 + (Math.abs(x) % 4)], [x + 3, 14 + (Math.abs(x) % 4)]], snow ? 3.9 : 1.0);
  }
  // Abbaye gothique au sommet + clocher & flèche élancée
  m.body(-12, 22, 24, 14, 3.5, 4);
  m.win(-10, 25, 20, 8, 5, 1, 1.4, 4.0, 1.0, e.lamp ? 0.85 : 0.35);
  m.body(-6, 36, 12, 9, 3.6, 4);
  m.poly([[-5.5, 45], [5.5, 45], [0, 63]], snow ? 3.9 : 1.25);
  m.rect(-0.5, 62, 1.0, 5.5, 3.9, 2);
  return "herbes";
}
