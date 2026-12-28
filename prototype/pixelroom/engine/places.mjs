// Décors autres que la plage : chaque fonction peint le sol et l'horizon sur un ciel déjà tracé.
// e = outils et état partagés par scene.mjs. Accents : 1 rouge, 2 jaune, 3 lampe, 4 ocre, 5 vert.
import { clamp, lerp, smooth, hash, noise, fbm } from "./base.mjs?v=2";

export const blob = (e, cx, cy, r, tone, seed, flat = 1.2) => { for (let y = Math.floor(cy - r); y <= cy + r; y++) for (let x = Math.floor(cx - r * flat); x <= cx + r * flat; x++) { const d = Math.hypot((x - cx) / flat, y - cy) / r + (hash(x, y + seed) - 0.5) * 0.35; if (d <= 1) e.set(x, y, e.dayTone(tone + ((cy - y) / r) * 0.7 + ((x - cx) / r) * e.side(cx) * 0.3 + (hash(x * 3, y * 5) - 0.5) * 0.8 + (e.sky === "snow" && y < cy - r * 0.2 ? 2.2 : 0)), 5); } };
export const fir = (e, cx, foot, h, tone, seed, dark = false) => { for (let i = 0; i < h; i++) { const u = i / h, tier = (u * 5.5) % 1, half = Math.max(0.4, (0.1 + u * 0.9) * h * 0.24 * (0.62 + 0.5 * tier)), y = foot - h + i; for (let x = Math.round(cx - half); x <= cx + half; x++) dark ? e.set(x, y, 0) : e.set(x, y, e.sky === "snow" && tier < 0.45 ? e.dayTone(3.7) : e.dayTone(tone + ((x - cx) / (half + 1)) * e.side(cx) * 0.6 + (hash(x, y + seed) - 0.5) * 0.8 - tier * 0.3), 5); } for (let j = 0; j < h * 0.08; j++) e.set(cx, foot + j, dark ? 0 : e.dayTone(0.5)); };
export const box = (e, x0, y0, w, h, t, a = 0) => { for (let y = Math.round(y0); y < Math.round(y0 + h); y++) for (let x = Math.round(x0); x < Math.round(x0 + w); x++) e.set(x, y, t, a); };
const gable = (e, x, y, w, h, t, a) => { for (let i = 0; i < h; i++) box(e, x + (i / h) * w * 0.5, y - i - 1, w * (1 - i / h), 1, t, a); };
const lampOr = (e, on, t) => (on ? [4, 3] : [t, 0]);

// GRANDE VILLE : trois rangs d'immeubles, un quai planté, un fleuve
export function ville(e) {
  const { W, rows, hz, S, depth, set, add, dayTone, wall, night, low, lamp, sky, veiled } = e, quay = Math.round(hz + depth * 0.36), snow = sky === "snow";
  for (let y = quay; y < rows; y++) for (let x = 0; x < W; x++) {
    const d = y - quay + 1, n = d / depth, rip = noise(x / (3 + n * 20 * S) + y * 3.1 + e.time * 0.7, y * 0.9); let t = lerp(night > 0.6 ? 1.4 : 2.3, 1.2, clamp(n * 1.5)) + (rip - 0.5) * 1.5;
    if (!veiled) { const off = Math.abs(x - e.sx + (noise(y * 0.7, 3) - 0.5) * 6 * S) / (5 * S + d * 0.3); if (off < 1.3 && rip > 0.3 + off * 0.3) t = e.isSun ? 3.9 : 3.3; }
    set(x, y, clamp(t, 0.3, 4));
  }
  const middle = u => Math.exp(-(((u - 0.52) / 0.2) ** 2));
  const rank = (seed, wMin, wMax, hLow, hHigh, tone, foot, detail) => {
    for (let x = -4, i = 0; x < W; i++) {
      const w = Math.round((wMin + hash(i, seed) * (wMax - wMin)) * S), u = (x + w / 2) / W, h = Math.round((hLow + hash(i, seed + 1) * hLow * 0.7 + middle(u) * hHigh * hash(i, seed + 2)) * S), top = foot - h, tower = h > 30 * S, stone = detail && !tower && hash(i, seed + 3) > 0.25, sd = e.side(x + w / 2);
      for (let y = top; y < foot; y++) for (let q = 0; q < w; q++) { const edge = q / w - 0.5; set(x + q, y, clamp(dayTone(tone + edge * sd * (detail ? 1 : 0.4) + (stone ? 0.7 : 0) - low * 0.35) - night * (detail ? 0.75 : 0.35), 0.25, 3.8), stone ? 4 : 0); }
      if (detail && !tower) { const rf = Math.round(5 * S); for (let j = 0; j < rf; j++) box(e, x + j * 0.45, top - j - 1, w - j * 0.9, 1, snow ? dayTone(3.8) : dayTone(0.9 - night * 0.3)); for (let c = 0; c < 2; c++) box(e, x + w * (0.2 + 0.5 * c), top - rf - 3 * S, Math.max(1, 2 * S), 3 * S, dayTone(0.6), hash(i, c) > 0.5 && night < 0.5 ? 1 : 0); }
      else if (tower) { box(e, x + w * 0.2, top - 3 * S, w * 0.6, 3 * S, dayTone(tone - 0.2 - night * 0.4)); if (hash(i, 9) > 0.4) { box(e, x + w / 2, top - 11 * S, 1, 8 * S, dayTone(0.6)); if (night > 0.3) set(x + w / 2, top - 11 * S, 4, 1); } if (snow) box(e, x, top, w, 1, 3.9); }
      const sx = detail ? Math.max(3, Math.round(4 * S)) : 3, sy = detail ? Math.max(4, Math.round(5 * S)) : 4, ww = detail && S > 0.9 ? 2 : 1, wh = detail ? Math.max(2, Math.round(2.6 * S)) : 1;
      for (let y = top + 2; y < foot - sy * 0.7; y += sy) for (let q = 2; q < w - ww; q += sx) { const on = lamp && hash(x + q, y + seed) < (night > 0.3 ? 0.5 : 0.22), [t, a] = lampOr(e, on, clamp(dayTone(tone - 0.85) - night * 0.5, 0.2, 4)); box(e, x + q, y, ww, wh, on && !detail ? 3 : t, on && !detail ? 0 : a); }
      x += w + (detail && hash(i, 7) > 0.8 ? Math.round(3 * S) : 0);
    }
  };
  rank(11, 8, 17, 9, 46, 2.5, hz + 2, false);
  rank(31, 11, 20, 11, 40, 1.9, Math.round(hz + depth * 0.14), true);
  rank(53, 13, 23, 13, 12, 2.3, quay - 2, true);
  // quai, arbres, réverbères et leurs reflets
  box(e, 0, quay - 2, W, 2, wall(3)); box(e, 0, quay, W, Math.max(3, 5 * S), dayTone(1.9), 4); for (let x = 0; x < W; x += Math.round(6 * S)) box(e, x, quay + 1, 1, 4 * S, dayTone(1.2), 4);
  for (let i = 0; i < 13; i++) { const x = W * ((i + 0.3 + hash(i, 4) * 0.4) / 13); if (i % 3 === 1) { box(e, x, quay - 11 * S, 1, 11 * S, dayTone(0.4)); set(x, quay - 11 * S, 4, lamp ? 3 : 0); if (lamp) { for (let a = -4; a <= 4; a++) for (let b = -4; b <= 4; b++) add(x + a, quay - 11 * S + b, 0.9 / (1 + Math.hypot(a, b))); for (let j = 6; j < 30 * S; j += 2) if (hash(i, j) > 0.3) box(e, x - 1 + hash(j, i) * 2, quay + j, 2, 1, 4, 3); } } else { box(e, x, quay - 5 * S, 1, 4 * S, dayTone(0.4)); blob(e, x, quay - 8 * S, (4 + hash(i, 5) * 2) * S, 1.3, i); } }
  // péniche (boucle fluide en mode animé)
  const span = W + 60 * S, bx = Math.round((((W * 0.6 + 50 * S - e.time * 4 * S) % span) + span) % span - 50 * S), by = Math.round(quay + depth * 0.2), bl = 44 * S; box(e, bx, by, bl, 5 * S, dayTone(0.5)); box(e, bx + 2, by - 1, bl - 2, 1, wall(3.8)); box(e, bx + bl * 0.6, by - 7 * S, bl * 0.28, 6 * S, wall(3.6)); box(e, bx + bl * 0.6, by - 8 * S, bl * 0.3, 1, 0, 1); for (let q = 0; q < 3; q++) box(e, bx + bl * (0.64 + q * 0.08), by - 5 * S, Math.max(1, 2 * S), Math.max(1, 2 * S), ...lampOr(e, lamp, dayTone(0.8)));
  for (let i = 0; i < bl; i++) add(bx + i, by + 6 * S, -0.8);
  return "parapet";
}

// MONTAGNE : sommets enneigés, forêt de sapins, alpage et chalet
export function montagne(e) {
  const { W, rows, hz, S, depth, set, dayTone, wall, night, low, lamp, sky, wet } = e, snow = sky === "snow";
  const range = (peaks, rough, seed, tone, line) => { for (let x = 0; x < W; x++) {
    let h = 0, px = 0; for (const [u, v, k] of peaks) { const q = v * hz - Math.abs(x - u * W) * k; if (q > h) { h = q; px = u * W; } }
    h += (fbm(x / (9 * S), seed) - 0.5) * rough * S; const top = Math.round(hz + 4 * S - h);
    for (let y = top; y < hz + 8 * S; y++) {
      const down = y - top, rib = (x - px) + (noise(y / (7 * S), seed + px) - 0.5) * 26 * S + (noise(x / (5 * S), y / (6 * S)) - 0.5) * 20 * S, lit = Math.sign(rib) === e.side(px) ? 1 : 0;
      const white = snow || down < line * hz * (0.55 + 0.9 * noise(x / (4 * S), seed + 3)) * clamp(h / (0.45 * hz)); let t = white ? (lit ? 3.9 : 2.75) : lit ? tone + 0.5 : tone - 0.35;
      t += (noise(x / (2.5 * S), y / (3 * S)) - 0.5) * (white ? 0.5 : 0.9) + clamp(down / (hz * 0.7)) * 0.3; set(x, y, clamp(t - night * (white ? 1.35 : 0.6) - low * 0.4 - (wet ? 0.5 : 0), 0.4, 4));
    } } };
  range([[0.06, 0.4, 0.62], [0.3, 0.52, 0.8], [0.56, 0.6, 0.9], [0.8, 0.5, 0.7], [1, 0.62, 0.9]], 14, 5, 2.3, 0.3);
  range([[-0.02, 0.34, 0.5], [0.42, 0.3, 0.55], [0.93, 0.44, 0.6]], 10, 17, 1.7, 0.1);
  // versants boisés
  for (const [off, amp, size, tone, seed] of [[9, 9, 7, 1.5, 1], [2, 7, 10, 1, 2]]) for (let x = -3, i = 0; x < W + 3; x += (1.6 + hash(i, seed) * 1.8) * S, i++) { const y = hz + 5 * S - off * S - Math.abs(x / W - 0.42) * amp * 2.4 * S + noise(x / (14 * S), seed) * 5 * S; fir(e, Math.round(x), y + 6 * S, (size + hash(i, seed + 4) * 5) * S, tone, i); for (let q = -2; q < 4 * S; q++) for (let j = 5 * S; j < 14 * S; j++) set(x + q, y + j, dayTone(tone - 0.2 + (hash(x + q, y + j) - 0.5) * 0.7), 5); }
  // alpage
  const brow = x => hz + 8 * S + Math.sin(x / (26 * S) + 1) * 2.4 * S + Math.abs(x / W - 0.45) * 5 * S;
  for (let x = 0; x < W; x++) for (let y = Math.round(brow(x)); y < rows; y++) { const n = (y - hz) / depth, path = Math.abs(x - W * (0.52 + 0.12 * Math.sin(n * 5)) ) < 1 + n * 5 * S; let t = 2.75 - n * 0.5 + (fbm(x / (16 * S), y / (5 * S)) - 0.5) * 1.8; if (snow) t = 3.7 + (fbm(x / (16 * S), y / 5) - 0.5); if (wet) t -= 0.4; t -= night * 1.35 + low * 0.5; set(x, y, clamp(path ? t + 0.6 : t, 0.5, 4), snow ? 0 : path ? 4 : 5); if (!snow && !path && hash(x, y) > 0.992 - n * 0.006) set(x, y, dayTone(3.9), hash(y, x) > 0.5 ? 2 : 0); }
  // chalet
  const w = Math.round(30 * S), h = Math.round(9 * S), x0 = Math.round(W * 0.6), y0 = Math.round(hz + depth * 0.5); box(e, x0, y0 - h * 0.45, w, h * 0.5, wall(2.9)); for (let y = y0 - h * 1.5; y < y0 - h * 0.45; y++) box(e, x0, y, w, 1, clamp(dayTone(Math.round(y) % 2 ? 1.7 : 1.2) - night * 0.5, 0.3, 4), 4);
  const rh = Math.round(9 * S); for (let i = 0; i < rh; i++) { const half = (1 - i / rh) * (w / 2 + 5 * S), y = y0 - h * 1.5 - i; box(e, x0 + w / 2 - half, y, half * 2, 1, clamp(dayTone(1.5) - night * 0.5, 0.3, 4), 4); for (let q = 0; q < 3 * S; q++) { set(x0 + w / 2 - half + q, y, snow ? 3.9 : dayTone(0.5)); set(x0 + w / 2 + half - q, y, snow ? 3.9 : dayTone(0.5)); } }
  box(e, x0 - 2, y0 - h * 0.62, w + 4, 1, dayTone(0.5)); for (const u of [0.14, 0.42, 0.7]) box(e, x0 + w * u, y0 - h * 1.25, 4 * S, 4 * S, ...lampOr(e, lamp, dayTone(0.6))); box(e, x0 + w * 0.44, y0 - h * 1.5 - rh * 0.55, 3 * S, 3 * S, ...lampOr(e, lamp, dayTone(0.6))); box(e, x0 + w * 0.74, y0 - h * 1.5 - rh * 1.1, 3 * S, 6 * S, dayTone(1), 0);
  for (let i = 0; i < 14 * S; i++) for (let q = 0; q < 2 + i * 0.2; q++) if (hash(i, q) > 0.35) e.add(x0 + w * 0.78 + i * 0.4 + q, y0 - h * 1.5 - rh * 1.1 - i, 0.7);
  [[0.9, 0.55, 24, 3], [0.96, 0.62, 30, 4], [0.84, 0.44, 17, 5], [0.05, 0.5, 20, 6], [0.11, 0.42, 15, 7], [0.24, 0.34, 10, 8]].forEach(([u, v, k, s]) => fir(e, W * u, hz + depth * v, k * S, 1.2, s));
  return "sapins";
}

// CAMPAGNE : collines cultivées, village et clocher, bottes de paille, grand chêne
export function campagne(e) {
  const { W, rows, hz, S, depth, set, dayTone, wall, night, low, lamp, sky, wet } = e, snow = sky === "snow";
  const hill = (base, amp, len, ph, k) => x => base - (Math.sin(x / (len * S) + ph) * 0.6 + Math.sin(x / (len * 0.43 * S) + ph * 2) * 0.25) * amp * S - k * S;
  const layers = [hill(hz, 4, 38, 0.5, 5), hill(hz + depth * 0.1, 4.5, 46, 2.4, 2), hill(hz + depth * 0.3, 4, 60, 4.2, 0), hill(hz + depth * 0.58, 3, 74, 0.9, 0)];
  layers.forEach((top, k) => { const size = (17 + k * 17) * S, next = layers[k + 1];
    for (let x = 0; x < W; x++) { const y0 = Math.round(top(x)), y1 = next ? next(x) + 2 : rows; for (let y = y0; y < y1; y++) {
      const down = y - y0, cut = (x + down * (k % 2 ? 1.6 : -1.6)) / size + k * 3.3, id = Math.floor(cut), f = cut - id, kind = hash(id, k + 40), gold = kind > 0.55, row = Math.sin((x + down * (k % 2 ? 2.6 : -2.6)) * (2.6 / (1 + k * 0.75)) / S);
      let t = (gold ? 2.9 : 2.2) + k * 0.05 + (kind < 0.3 || gold ? row * 0.45 : 0) + (noise(x / (4 * S), y / (2 * S)) - 0.5) * 0.7; if (snow) t = 3.65 + row * 0.25; if (wet) t -= 0.45; t -= night * 1.3 + low * 0.45;
      const hedge = !snow && (f < 0.06 || down < 1.5); set(x, y, clamp(hedge ? dayTone(0.9) : t, 0.4, 4), snow ? 0 : gold && !hedge ? 4 : 5);
    } }
    for (let i = 0; i < 26 - k * 5; i++) { const x = hash(i, k + 60) * W; if (k === 1 && x > W * 0.55 && x < W * 0.86) continue; blob(e, x, top(x) - (1 + k * 0.8) * S, (1.6 + k * 0.9 + hash(i, k) * 1.4) * S, 1, i + k * 50); }
    if (k !== 1) return;
    // village
    const house = (u, w, h, d) => { const x = W * u, y = top(x) + d * S; box(e, x, y - h * S, w * S, h * S, wall(3.6), night > 0.4 ? 0 : 4); gable(e, x - S, y - h * S, (w + 2) * S, 4 * S, snow ? 3.9 : dayTone(2), snow ? 0 : 1); for (let q = 1.5; q < w - 1.5; q += 3.4) box(e, x + q * S, y - h * 0.62 * S, Math.max(1, 1.5 * S), Math.max(1, 2 * S), ...lampOr(e, lamp && hash(q * 10, u * 99) > 0.25, dayTone(0.8))); };
    [[0.57, 9, 5, 3], [0.63, 11, 6, 4], [0.76, 10, 6, 4], [0.81, 9, 5, 3]].forEach(a => house(...a));
    const cx = W * 0.7, cy = top(cx) + 4 * S; box(e, cx, cy - 8 * S, 15 * S, 8 * S, wall(3.4), 4); gable(e, cx, cy - 8 * S, 15 * S, 5 * S, snow ? 3.9 : dayTone(1.2), 0); box(e, cx - S, cy - 17 * S, 6 * S, 17 * S, wall(3.8), 4); for (let i = 0; i < 12 * S; i++) { const half = (1 - i / (12 * S)) * 3.6 * S; box(e, cx + 2 * S - half, cy - 17 * S - i, half * 2, 1, dayTone(0.9)); } box(e, cx + S, cy - 14 * S, 2 * S, 3 * S, ...lampOr(e, lamp, dayTone(0.7))); [[0.67, 3], [0.745, 3.4], [0.855, 3]].forEach(([u, r], i) => blob(e, W * u, top(W * u) + S, r * S, 1.1, i + 9));
  });
  [[0.3, 0.7, 6], [0.42, 0.62, 5], [0.52, 0.76, 7]].forEach(([u, v, r]) => { const x = W * u, y = hz + depth * v; r *= S; for (let i = 0; i < r * 2; i++) e.add(x + i - r * 0.4, y + r * 0.9, -1); for (let b = -r; b <= r; b++) for (let a = -r; a <= r * 1.7; a++) { const c = a > 0 ? Math.max(0, a - r * 0.7) : a; if (Math.hypot(c, b) <= r) { const ring = Math.hypot(a, b); set(x + a, y + b, clamp((a < r * 0.7 && ring < r ? 2.6 + Math.sin(ring * 2.4) * 0.6 : 3.1 - b / r * 0.7) - night * 1.4 - low * 0.4, 0.5, 4), snow && b < -r * 0.4 ? 0 : 4); } } });
  const ox = W * 0.92, oy = hz + depth * 0.62; box(e, ox - S, oy - 16 * S, 3.4 * S, 16 * S, dayTone(0.5)); for (let i = 0; i < 11; i++) blob(e, ox + Math.cos(i * 2.4) * 10 * S * Math.sqrt(i / 11), oy - 22 * S + Math.sin(i * 2.4) * 7 * S * Math.sqrt(i / 11), (6 + hash(i, 8) * 2.5) * S, 1.1, i + 70);
  return "herbes";
}

// STADE : vu de la tribune, pelouse, tribune d'en face pleine, projecteurs
export function stade(e) {
  const { W, rows, hz, S, depth, set, add, dayTone, night, low, lamp, sky, wet } = e, snow = sky === "snow", dim = lamp ? 0.1 : 0, bend = x => ((x / W - 0.5) * 2) ** 2, foot = x => hz + depth * 0.14 + bend(x) * 5 * S, top = x => hz - (24 + bend(x) * 7) * S;
  for (const u of [0.3, 0.7]) { const x = Math.round(W * u), y0 = Math.round(hz - 41 * S); for (let y = y0; y < hz; y++) { set(x, y, dayTone(0.8)); set(x + Math.round(3 * S), y, dayTone(0.8)); if (y % 4 === 0) for (let q = 0; q < 3 * S; q++) set(x + q, y, dayTone(1.2)); } if (lamp) for (let a = -22 * S; a < 22 * S; a++) for (let b = -18 * S; b < 18 * S; b++) add(x + a + 1, y0 + b, 1.7 * Math.exp(-Math.hypot(a, b) / (7 * S))); for (let b = 0; b < 3; b++) for (let a = -2; a < 3; a++) box(e, x + a * 3 * S + S, y0 + b * 3 * S - 4 * S, Math.max(1, 2 * S), Math.max(1, 2 * S), lamp ? 4 : dayTone(2.6)); }
  for (let x = 0; x < W; x++) {
    const a = Math.round(top(x)), b = Math.round(foot(x)), roof = Math.round(6 * S);
    for (let y = a; y < b; y++) {
      const v = (y - a) / (b - a), aisle = Math.abs(((x - W / 2) * (1.15 - v * 0.3) + 500 * S) % (24 * S)) < 1.2, tier = Math.abs(v - 0.56) < 0.045;
      if (y - a < roof) { set(x, y, y - a < 1.5 ? (snow ? 3.9 : dayTone(3.3)) : clamp(dayTone(1.7) - (y - a) * 0.12, 0.3, 4)); if (lamp && y - a === roof - 1 && x % Math.round(9 * S) < 3 * S) set(x, y, 4, 3); continue; }
      const shade = v < 0.42 ? -0.75 * (1 - v / 0.42) : 0, r = hash(x, y), who = hash(Math.floor(x / 1.5), y + 9);
      if (tier) set(x, y, dayTone(2.8) - night * 0.6); else if (aisle) set(x, y, dayTone(1.7) - night * 0.4 + shade); else if (who > 0.86 && v > 0.2) set(x, y, 3, 1); else if (who > 0.74 && v > 0.2) set(x, y, 3, 2); else set(x, y, clamp(0.6 + r * 2.9 + shade - night * 0.35 - low * 0.2, 0.3, 3.9), r > 0.6 ? 4 : 0);
    }
    for (let y = b; y < b + 4 * S; y++) { const ad = Math.floor(x / (19 * S)) % 4; set(x, y, y === b ? 3.9 : ad === 2 ? 3.7 : ad === 1 ? 0.8 : 3, ad === 0 ? 1 : ad === 3 ? 2 : 0); if (ad === 2 && y > b && y < b + 3 * S && x % 3) set(x, y, 0.9); }
  }
  // pelouse en perspective
  const y0 = hz + depth * 0.14 + 4 * S, vy = hz - 34 * S, mid = W * 0.5, D = floor => floor - vy, near = D(rows), pt = (u, v) => { const y = y0 + (v ** 1.5) * (e.floor + 4 * S - y0); return [mid + u * (y - vy) * 1.62 * (W / hz) * 0.42, y]; };
  for (let x = 0; x < W; x++) for (let y = Math.round(foot(x) + 4 * S); y < rows; y++) { const s = (x - mid) / D(y), band = Math.floor(s * 7.5 * (hz / W) * 2 + 100) % 2; let t = (band ? 2.85 : 2.05) + (hash(x, y) - 0.5) * 0.35; if (snow) t = 3.7 - band * 0.3; if (wet) t -= 0.3; set(x, y, clamp(t - (lamp ? night * 0.35 : night) - low * 0.25 + dim, 0.5, 4), snow ? 0 : 5); }
  const chalk = snow ? [1.4, 1] : [4, 0], line = (u0, v0, u1, v1) => { const n = 340; for (let i = 0; i <= n; i++) { const [x, y] = pt(lerp(u0, u1, i / n), lerp(v0, v1, i / n)); set(x, y, ...chalk); if (v0 > 0.5 && S > 0.9) set(x, y + 1, ...chalk); } };
  line(-1, 0.06, 1, 0.06); line(0, 0.06, 0, 1); line(-1, 0.06, -1, 1); line(1, 0.06, 1, 1); for (const k of [-1, 1]) { line(k, 0.28, k * 0.68, 0.28); line(k * 0.68, 0.28, k * 0.68, 0.86); line(k * 0.68, 0.86, k, 0.86); }
  for (let a = 0; a < 6.283; a += 0.006) { const [x, y] = pt(Math.cos(a) * 0.24, 0.5 + Math.sin(a) * 0.25); set(x, y, ...chalk); }
  for (const k of [-1, 1]) { const [gx, g0] = pt(k, 0.44), [gx2, g1] = pt(k, 0.62), gh = 10 * S; for (let i = 0; i < gh; i++) { set(gx, g0 - i, 4); set(gx2, g1 - i, 4); } for (let q = 0; q <= 1; q += 0.03) { set(lerp(gx, gx2, q), lerp(g0, g1, q) - gh, 4); for (let i = 1; i < gh; i += 2) add(lerp(gx, gx2, q) + k * 2, lerp(g0, g1, q) - i, 0.8); } }
  [[-0.5, 0.35, 1], [-0.28, 0.62, 0], [-0.12, 0.3, 1], [0.1, 0.55, 1], [0.2, 0.22, 0], [0.36, 0.7, 0], [0.5, 0.4, 1], [-0.62, 0.55, 0], [0.62, 0.62, 1], [-0.04, 0.78, 0], [0.42, 0.18, 0], [-0.36, 0.16, 1]].forEach(([u, v, red], i) => { const [x, y] = pt(u, v), k = Math.max(0.55, (0.62 + v * 0.75) * S); for (let q = 1; q < 6 * k; q++) add(x + q, y + 1, -0.9); box(e, x - k, y - 3 * k, k, 3 * k, 0.5); box(e, x + k * (i % 2 ? 0.8 : 1.4), y - 3 * k, k, 3 * k, 0.5); box(e, x - k * 1.2, y - 6.4 * k, 3.4 * k, 3.6 * k, 3.9, red); box(e, x - k * 0.4, y - 8.4 * k, 2 * k, 2 * k, dayTone(1.6), 4); });
  const [bx, by] = pt(0.04, 0.6); box(e, bx, by - 1, Math.max(2, 2 * S), Math.max(2, 2 * S), 4);
  return "supporters";
}

// GARE : quai, voies qui fuient, train à l'approche, bâtiment et marquise à droite.
// Repère en mètres : X = côté, Y = hauteur, q = pixels par mètre à cette distance ; l'oeil est à E mètres.
export function gare(e) {
  const { W, rows, hz, S, depth, set, add, dayTone, wall, night, low, lamp, sky, wet } = e, snow = sky === "snow", E = 2.3, VX = W * 0.6, px = (X, q) => VX + X * q, py = (Y, q) => hz + (E - Y) * q, qAt = y => (y - hz) / E, near = qAt(rows), u = S * (W / hz > 2 ? 1 : 0.9);
  // ville au loin
  for (let x = 0, i = 0; x < W; i++) { const w = Math.round((7 + hash(i, 81) * 10) * S), h = (7 + hash(i, 82) * 11) * S; box(e, x, hz - h, w, h + 2, clamp(dayTone(1.35 + hash(i, 83) * 0.55) - night * 0.5 - low * 0.3, 0.4, 3.6)); if (snow) box(e, x, hz - h, w, 1, 3.9); for (let y = hz - h + 2; y < hz - 1; y += 4) for (let k = 2; k < w - 1; k += 3) if (lamp && hash(x + k, y) < 0.35) set(x + k, y, 4, 3); x += w; }
  // sol : ballast, traverses, quais
  for (let y = hz + 1; y < rows; y++) { const q = qAt(y + 0.5), z = 60 / q, n = clamp((y - hz) / depth); for (let x = 0; x < W; x++) {
    const X = (x - VX) / q, quai = X > 2.1 || X < -7.6; let t = (quai ? 3.05 : 1.75) + (hash(x, y) - 0.5) * (quai ? 0.35 : 1.3 * n + 0.3), a = 4;
    if (quai) { const joint = X > 0 ? (X - 2.1) % 1.6 < 0.07 : false; if (joint || (z * 1.4) % 1 < 0.06) t -= 0.55; if (X > 2.1 && X < 2.5) t = 3.7; if (X > 2.75 && X < 3) { t = 3.2; a = 2; } }
    else for (const c of [-4.6, 0.3]) { const o = Math.abs(X - c); if (o < 1.3 && (z * 3.2) % 1 < 0.42) t = 0.95; if (Math.abs(o - 0.72) < Math.max(0.055, 0.6 / q)) { t = 3.9; a = 0; } }
    if (X < 2.1 && X > 1.75) { t = 0.9; a = 0; }
    if (snow) t = a === 0 ? t : Math.max(t, 3.5 + (hash(x, y) - 0.5) * 0.6); if (wet && quai) { t -= 0.5 - (noise(x / (5 * S), y / 2) > 0.62 ? 1 : 0); }
    set(x, y, clamp(t - night * (a === 2 ? 0.6 : 1.15) - low * 0.4, 0.3, 4), snow && a !== 2 ? 0 : a);
  } }
  // bâtiment de gare : mur de pierre à arcades, toit d'ardoise, en fuite vers l'horizon
  const X0 = 7.6, Hm = 6.2;
  for (let x = Math.ceil(px(X0, 1.4)); x < W; x++) { const q = (x - VX) / X0, z = 60 / q, y1 = py(0, q), y0 = py(Hm, q), yr = py(Hm + 1.7, q);
    for (let y = Math.round(yr); y < y0; y++) set(x, y, snow ? 3.8 : clamp(dayTone(1.5 + ((y - yr) % 3 < 1 ? 0.35 : 0)) - night * 0.3, 0.3, 4), 0);
    for (let y = Math.round(y0); y < y1; y++) { const Y = E - (y - hz) / q, c = (z * 0.62 + 0.18) % 1, o = Math.abs(c - 0.5), arch = o < 0.31 && Y < 2.7 + Math.sqrt(Math.max(0, 1 - (o / 0.31) ** 2)) * 1.1, win = o < 0.17 && Y > 4.4 && Y < 5.6; let t = wall(3.35 + (hash(x, y) - 0.5) * 0.3), a = 4; if (Y > Hm - 0.3 || (Y > 4 && Y < 4.2)) { t = wall(3.9); a = 0; } if (arch || win) { const bar = arch && (Math.abs(o) < 0.02 || Math.abs(Y - 2.7) < 0.08); [t, a] = bar ? [dayTone(0.5), 0] : lamp ? [4, 3] : [dayTone(1 + (Y > 2 ? 0.5 : 0)), 0]; } set(x, y, t, a); } }
  // marquise vitrée portée par des poteaux
  const Xm = 4.3, Ym = 4.25;
  for (let y = Math.floor(py(Ym + 0.6, W)); y < hz; y++) for (let x = Math.ceil(VX); x < W; x++) { const q = (hz - y) / (Ym - E); if (q < 1.2) continue; const X = (x - VX) / q; if (X >= Xm && X <= X0) set(x, y, clamp(dayTone((60 / q * 1.3) % 1 < 0.12 || (X - Xm) % 1.1 < 0.09 ? 0.6 : 1.7 + (lamp ? 0.8 : 0)), 0.3, 4), 0); }
  for (let x = Math.ceil(px(Xm, 1.3)); x < W; x++) { const q = (x - VX) / Xm, y = py(Ym, q), h = Math.max(1.5, 0.42 * q); box(e, x, y - h, 1, h, snow ? 3.9 : dayTone(1.1), snow ? 0 : 5); if (h > 2.5 && x % 3 === 0) set(x, y, dayTone(1.1), 5); }
  for (const q of [2.4, 3.6, 5.4, 8.4, 13.5]) { const x = px(Xm + 0.15, q), w = Math.max(1, 0.2 * q); if (x > W + 2) continue; box(e, x, py(Ym, q), w, Ym * q, dayTone(0.6), 0); for (let i = 0; i < 0.9 * q; i++) { set(x + w + i, py(Ym, q) + 0.9 * q - i, dayTone(0.7)); } if (lamp) for (let a = -7 * S; a < 7 * S; a++) for (let b = -5 * S; b < 7 * S; b++) add(x + q * 0.8 + a, py(3.7, q) + b, 0.9 * Math.exp(-Math.hypot(a, b) / (0.35 * q + 1))); }
  // caténaires : poteaux à gauche, fils vers l'horizon
  for (const q of [2.2, 3.4, 5.6, 9.6, 15]) { const x = px(-6.7, q), w = Math.max(1, 0.18 * q), y = py(6.6, q); box(e, x, y, w, 6.6 * q, dayTone(0.7)); box(e, x, y + 0.5 * q, 3.4 * q, Math.max(1, 0.1 * q), dayTone(0.7)); for (let i = 0; i < 2.2 * q; i++) set(x + i, y + 1.6 * q - i * 0.5, dayTone(0.8)); }
  for (const [X, Y] of [[-4.6, 5.2], [-4.6, 5.9]]) for (let q = 1; q < 40; q += 0.12) { const x = px(X, q), y = py(Y + Math.sin(60 / q) * 0.05, q); if (x < 0 || y < 0) break; set(x, y, dayTone(0.6)); }
  // train : flanc en fuite, puis la face avec pare-brise et phares
  const q1 = Math.min(near * 0.62, 15 * S) * e.arrive, L = -6.1, R = -3.1, top = 4.1, low0 = 0.35;
  for (let x = Math.round(px(R, q1)); x < px(R, 1.1); x++) { const q = (x - VX) / R, z = 60 / q; for (let y = Math.round(py(top - 0.15, q)); y < py(low0, q); y++) { const Y = E - (y - hz) / q, win = Y > 2.15 && Y < 3.05 && (z * 1.7) % 1 < 0.72, door = (z * 0.42) % 1 < 0.1 && Y < 3.2; const [t, a] = win ? lampOr(e, lamp, dayTone(0.6)) : door ? [dayTone(1.2), 0] : Y > 1.1 && Y < 1.75 ? [wall(3), 1] : [wall(Y > 3.5 ? 2.6 : 3.7), 0]; set(x, y, t, a); } for (let y = py(low0, q); y < py(0, q); y++) set(x, y, 0.3); if (snow) set(x, py(top - 0.15, q), 4); }
  for (let y = Math.round(py(top, q1)); y < py(0.12, q1); y++) { const Y = E - (y - hz) / q1, v = clamp((Y - 2) / (top - 2)), half = 1.5 * (Y > 2 ? Math.sqrt(1 - 0.62 * v ** 3.2) : Y < 0.6 ? 0.93 : 1); for (let x = Math.round(px((L + R) / 2 - half, q1)); x <= px((L + R) / 2 + half, q1); x++) {
    const X = (x - VX) / q1 - (L + R) / 2, n = X / half; let t = wall(3.85 - Math.max(0, n * e.side(px(L, q1)) * -1) * 0.8), a = 0;
    if (Y > 2.25 && Y < 3.45 && Math.abs(n) < 0.84 - Math.max(0, Y - 3) * 0.3) { t = dayTone(0.5 + (n - Y * 0.6 + 2.2 > 0 && n - Y * 0.6 + 1.9 < 0 ? 1.6 : 0)); }
    else if (Y > 0.95 && Y < 1.75) { t = wall(3); a = 1; } else if (Y < 0.55) t = dayTone(0.5);
    if (Math.abs(Math.abs(X) - 1.02) < 0.27 && Math.abs(Y - 1.98) < 0.17) { t = 4; a = lamp ? 3 : 2; }
    if (Math.abs(n) > 0.94) t = Math.min(t, dayTone(1.6)); set(x, y, t, a);
  } }
  if (snow) box(e, px(L + 0.7, q1), py(top, q1), 1.6 * q1, 1, 4);
  if (lamp) for (const X of [-5.62, -3.58]) for (let a = -16 * S; a < 16 * S; a++) for (let b = -9 * S; b < 16 * S; b++) { const d = Math.hypot(a, b * (b > 0 ? 0.7 : 1)); if (d > 0.3 * q1) add(px(X, q1) + a, py(1.98, q1) + b, 1.5 * Math.exp(-d / (4.5 * S))); }
  // voyageurs et valises sur le quai
  const person = (X, q, tone, a, bag) => { const x = px(X, q), y = py(0, q); for (let i = 0; i < 1.4 * q; i++) add(x + i, y + 1, -0.8); box(e, x, y - 0.85 * q, 0.17 * q, 0.85 * q, dayTone(0.5)); box(e, x + 0.24 * q, y - 0.85 * q, 0.17 * q, 0.85 * q, dayTone(0.5)); box(e, x - 0.06 * q, y - 1.5 * q, 0.54 * q, 0.75 * q, dayTone(tone), a); box(e, x + 0.08 * q, y - 1.78 * q, 0.27 * q, 0.27 * q, dayTone(2.6), 4); box(e, x + 0.08 * q, y - 1.84 * q, 0.27 * q, 0.1 * q, dayTone(0.5)); if (bag) { box(e, x + 0.62 * q, y - 0.62 * q, 0.42 * q, 0.6 * q, dayTone(bag), a === 1 ? 2 : 1); box(e, x + 0.8 * q, y - 0.92 * q, 1, 0.3 * q, dayTone(0.5)); } };
  [[3.4, 3.6, 1.6, 0, 0], [5.2, 4.4, 3, 1, 0], [3.5, 6.2, 2, 5, 2.4], [5.3, 9, 3, 1, 2.6], [3.6, 11.5, 1.2, 0, 2.8]].forEach(([X, q, t, a, b]) => person(X, q * S, t, a, b));
  // grande horloge, toujours à 10 h 10 : l'heure des images est ramenée sur une journée type
  const cx = W * 0.72, cy = hz - 13 * S, r = 6.5 * S; box(e, cx - 0.8 * S, cy, 1.8 * S, hz + depth * 0.3 - cy, dayTone(0.4)); for (let b = -r - 1; b <= r + 1; b++) for (let a = -r - 1; a <= r + 1; a++) { const d = Math.hypot(a, b); if (d <= r + 0.8) set(cx + a, cy + b, d > r - 0.9 * S ? dayTone(0.4) : 4, 0); if (lamp && d > r) add(cx + a, cy + b, 0.5); }
  for (const [g, k] of [[1.69, 0.45], [0.33, 0.7]]) for (let i = 0; i < r * k; i += 0.4) { set(cx + Math.sin(g * Math.PI) * i, cy - Math.cos(g * Math.PI) * i, 0.2); if (S > 0.9) set(cx + Math.sin(g * Math.PI) * i + 1, cy - Math.cos(g * Math.PI) * i, 0.2); }
  return "voyageurs";
}

// AÉROPORT : vu de la salle d'embarquement, avion au parking, un autre qui décolle, aérogare et tour de contrôle
export function aeroport(e) {
  const { W, rows, hz, S, depth, set, add, dayTone, wall, night, low, lamp, sky, wet } = e, snow = sky === "snow";
  for (let x = 0; x < W; x++) { const h = (2 + fbm(x / (26 * S), 4) * 7) * S; for (let y = Math.round(hz - h); y <= hz; y++) set(x, y, clamp(dayTone(2.1 + (hash(x, y) - 0.5) * 0.4) - night * 0.4 - low * 0.3, 0.4, 3.6), 5); }
  // herbe, piste au loin, puis tarmac et ses dalles
  const vx = W * 0.4;
  for (let y = hz + 1; y < rows; y++) for (let x = 0; x < W; x++) { const d = y - hz, n = d / depth, X = (x - vx) / d, z = 34 / d; let t, a = 0;
    if (n < 0.24) { const run = n > 0.09 && n < 0.17; t = run ? 1.3 : 2.5 + (noise(x / (4 * S), y) - 0.5) * 0.9; a = run ? 4 : 5; if (run && Math.abs(n - 0.13) < 0.02 && x % Math.round(11 * S) < 6 * S) { t = 3.8; a = 0; } }
    else { t = 2.75 + (fbm(x / (14 * S), y / (4 * S)) - 0.5) * 0.9 - n * 0.25; a = 4; if (((X + 40) * 1.15) % 1 < 0.035 || (z * 4) % 1 < 0.07) t -= 0.5; }
    if (snow) t = 3.55 + (hash(x, y) - 0.5) * 0.4 - (a === 4 ? 0.3 : 0); if (wet && a === 4) t += noise(x / (6 * S), y / 2) > 0.62 ? 0.5 : -0.5;
    set(x, y, clamp(t - night * 1.3 - low * 0.45, 0.35, 4), snow ? 0 : a); }
  if (lamp) for (let x = 0; x < W; x += Math.round(7 * S)) for (const v of [0.08, 0.18]) { set(x, hz + depth * v, 4, v < 0.1 ? 3 : 2); add(x + 1, hz + depth * v, 1); add(x - 1, hz + depth * v, 1); }
  // aérogare vitrée au toit courbe
  const x0 = -4, x1 = W * 0.44, f = hz + depth * 0.13; for (let x = x0; x < x1; x++) { const u = (x - x0) / (x1 - x0), roof = f - (13 + Math.sin(u * Math.PI) * 7) * S; for (let y = Math.round(roof); y < f; y++) { const g = y - roof; let t, a = 0; if (g < 2.4 * S) t = snow && g < 1.5 ? 4 : wall(3.8); else if ((x + 40) % Math.round(5 * S) < 1 || Math.abs(y - f + 6 * S) < 0.6) t = dayTone(1.1); else [t, a] = lamp && hash(Math.floor((x + 40) / Math.round(5 * S)), Math.floor((f - y) / (6 * S))) > 0.2 ? [4, 3] : [clamp(dayTone(1.9 + (f - y) / (20 * S) + ((x + y) % Math.round(17 * S) < 4 * S ? 0.7 : 0)), 0, 3.4), 0]; set(x, y, t, a); } }
  // tour de contrôle
  const tx = Math.round(W * 0.87), tf = hz + depth * 0.14, th = 43 * S; for (let i = 0; i < th; i++) { const h = (2.7 - (i / th) * 0.7) * S + (i > th * 0.86 ? (i - th * 0.86) * 0.7 : 0); for (let q = -h; q <= h; q++) set(tx + q, tf - i, wall(3.6 + (q / h) * e.side(tx) * 0.5 - 0.3), 0); }
  const cab = 6.6 * S; for (let i = 0; i < 6.5 * S; i++) for (let q = -cab - i * 0.22; q <= cab + i * 0.22; q++) set(tx + q, tf - th - i, ...(i < 1.2 * S ? [wall(3.9), 0] : Math.abs(((q + 60) % (4 * S)) - 1) < 0.6 ? [dayTone(0.4), 0] : lampOr(e, lamp, dayTone(1.1 + (q / cab) * -0.5)))); box(e, tx - cab * 1.3, tf - th - 8 * S, cab * 2.6, 1.8 * S, snow ? 4 : wall(3.8)); box(e, tx - 2 * S, tf - th - 10.5 * S, 4 * S, 2.6 * S, wall(3), 1); box(e, tx, tf - th - 17 * S, Math.max(1, S), 7 * S, dayTone(0.5)); if (lamp) for (let a = -5; a <= 5; a++) for (let b = -5; b <= 5; b++) { const d = Math.hypot(a, b); if (d < 1.5) set(tx + a, tf - th - 17 * S + b, 4, 1); else add(tx + a, tf - th - 17 * S + b, 0.8 / d); }
  box(e, tx - 15 * S, tf - 7 * S, 26 * S, 7 * S, wall(3.3), 4); box(e, tx - 16 * S, tf - 8 * S, 28 * S, 1.4 * S, snow ? 4 : dayTone(1.2)); for (let q = -13; q < 10; q += 4) box(e, tx + q * S, tf - 5 * S, 2 * S, 2 * S, ...lampOr(e, lamp, dayTone(0.8)));
  // avion de profil : k = longueur, nez à gauche (dir -1) ou à droite, incliné de tilt
  const plane = (cx, cy, k, dir, tilt, down) => {
    const wall = t => clamp(t - night * 1.35 - low * 0.35 - (e.veiled ? 0.25 : 0), 0.5, 4);
    const c = Math.cos(tilt), s = Math.sin(tilt), r = k * 0.058, step = 0.5, put = (p, y, t, a = 0) => set(cx + dir * (p * c + y * s), cy + p * -s + y * c, t, a), fill = (test, p0, p1, v0, v1) => { for (let p = p0 * k; p <= p1 * k; p += step) for (let v = v0 * k; v <= v1 * k; v += step) { const z = test(p / k, v / k); if (z) put(p, v, ...z); } };
    const shade = (v, t = 3.95) => wall(t - clamp(v + 0.3, 0, 1.3) * 1.05), body = p => (p > 0.33 ? Math.sqrt(Math.max(0, 1 - ((p - 0.33) / 0.17) ** 2)) : p < -0.2 ? 1 - ((-0.2 - p) / 0.3) ** 1.5 * 0.86 : 1), lift = p => (p < -0.2 ? -((-0.2 - p) / 0.3) * 0.036 : 0);
    fill((p, v) => { const u = (v + 0.205) / 0.17; const a = -0.475 + (1 - u) * -0.02, b = -0.4 + (u - 0.5) * 0.15 + 0.0; return p > a && p < b ? [wall(u > 0.72 ? 3.8 : 3), u > 0.72 ? 0 : 1] : 0; }, -0.52, -0.3, -0.205, -0.035); // dérive
    fill((p, v) => { const h = body(p) * 0.058, m = lift(p), n = (v - m) / Math.max(h, 0.001); if (Math.abs(n) > 1) return 0; if (p > 0.425 && p < 0.465 && n > -0.75 && n < -0.15) return [dayTone(0.4), 0]; if (n > -0.32 && n < 0.02 && p > -0.34 && p < 0.38 && (p * k + 200) % Math.max(2, k * 0.03) < Math.max(1, k * 0.014)) return lampOr(e, lamp, dayTone(0.6)); if ((Math.abs(p - 0.375) < 0.011 || Math.abs(p + 0.35) < 0.011) && n > -0.45 && n < 0.5) return [dayTone(1.6), 0]; if (snow && n < -0.8 && down) return [4, 0]; return n > 0.2 && n < 0.42 ? [wall(3), 1] : [shade(n), 0]; }, -0.5, 0.5, -0.07, 0.07);
    fill((p, v) => { const u = (v - 0.008) / 0.085, a = 0.1 - u * 0.27, b = -0.09 - u * 0.15; return p < a && p > b ? [wall(2.9 - u * 0.9 + (p > a - 0.014 ? 0.9 : 0)), 0] : 0; }, -0.26, 0.12, 0.012, 0.09); // aile
    fill((p, v) => { const u = (v + 0.052) / 0.036; return p < -0.395 - u * 0.06 && p > -0.47 - u * 0.05 ? [wall(2.7), 0] : 0; }, -0.53, -0.38, -0.052, -0.014); // empennage
    fill((p, v) => { const h = 0.028 * (p > 0.06 ? 1 : 1 - (0.06 - p) * 4.5); return Math.abs(v - 0.075) < h ? (p > 0.112 ? [dayTone(0.4), 0] : [shade((v - 0.075) / h, 3.8), 0]) : 0; }, 0, 0.125, 0.04, 0.105); // réacteur
    if (down) for (const p of [0.34, -0.06, -0.11]) { box(e, cx + dir * p * k, cy + r * 0.9, Math.max(1, k * 0.012), k * 0.062, dayTone(1)); const w = k * 0.021; for (let a = -w; a <= w; a++) for (let b = -w; b <= w; b++) if (Math.hypot(a, b) <= w) set(cx + dir * p * k + a, cy + r * 0.9 + k * 0.062 + b, 0.2); }
    if (lamp) for (const [p, v, a] of [[-0.46, -0.2, 1], [-0.23, 0.08, 2]]) { const x = cx + dir * (p * c + v * s) * k, y = cy + (p * -s + v * c) * k; for (let i = -3; i <= 3; i++) for (let j = -3; j <= 3; j++) if (i || j) add(x + i, y + j, 0.9 / Math.hypot(i, j)); set(x, y, 4, a); }
  };
  if (sky !== "storm" && sky !== "fog") { const pt = e.time ? ((e.time + 2.5) % 16) - 2.5 : 0; if (pt < 7) plane(W * 0.5 + pt * 20 * S, hz * 0.6 - pt * 6.2 * S, 54 * S, 1, 0.3, false); }
  // avion au parking, son ombre, la passerelle et les engins de piste
  const k = 122 * S, ax = W * 0.56, ay = hz + depth * 0.36, gy = ay + k * 0.135; for (let q = -0.5; q < 0.5; q += 0.5 / k) for (let j = 0; j < 7 * S; j++) add(ax + q * k + j, gy + j - 2 * S, -0.75 * Math.sqrt(1 - (q * 2) ** 2)); plane(ax, ay, k, -1, 0, true);
  const nx = ax - k * 0.372; for (let x = -2; x < nx + 3 * S; x++) { const y = ay - 8.5 * S + (x / nx) * 3 * S; for (let j = 0; j < 9.5 * S; j++) set(x, y + j, ...(j < 1.6 * S ? [snow ? 4 : wall(3.7), 0] : j > 8 * S ? [dayTone(0.7), 0] : j > 3 * S && j < 6 * S && (x + 20) % Math.round(6 * S) > 1 ? lampOr(e, lamp, dayTone(1.2)) : [wall(2.9), 0])); } for (const v of [0.35, 0.8]) box(e, nx * v, ay, 2 * S, gy - ay + 1, dayTone(0.7)); box(e, nx - 3 * S, ay - 7 * S, 6.5 * S, 11 * S, dayTone(1.3));
  const cart = (x, y, n) => { for (let i = 0; i < n; i++) { const X = x + i * 11 * S; for (let j = 0; j < 10 * S; j++) add(X + j, y + 1.5 * S, -0.8); box(e, X, y - 3 * S, 9 * S, 2 * S, dayTone(0.8)); if (i) for (let b = 0; b < 3; b++) box(e, X + b * 3 * S, y - (5 + hash(i, b) * 2) * S, 2.6 * S, 3 * S, dayTone(1.6 + hash(b, i) * 1.8), [1, 2, 0, 5][(i + b) % 4]); else { box(e, X, y - 5 * S, 9 * S, 3 * S, wall(3.4), 2); box(e, X + S, y - 8.5 * S, 4.5 * S, 3.6 * S, dayTone(0.7)); if (lamp) box(e, X - 1, y - 4 * S, 2, 2, 4, 3); } for (const w of [1.6, 6.4]) box(e, X + w * S, y - 1.4 * S, 2.2 * S, 2.2 * S, 0.2); } };
  cart(W * 0.56, hz + depth * 0.8, 4);
  return "embarquement";
}

// Premier plan sombre, qui se fond dans le bandeau
// Palme : une nervure qui retombe, des folioles de chaque côté. tone null = silhouette du premier plan
const frond = (e, x, y, len, a, tone, w = 0.3) => { for (let i = 0; i <= len; i += 0.5) { const u = i / len, px = x + Math.cos(a) * i, py = y - Math.sin(a) * i + u * u * len * 0.55, leaf = Math.sin(Math.PI * Math.min(1, u * 0.9 + 0.1)) * len * w; for (let j = 0; j <= leaf; j++) e.set(px - Math.cos(a) * j * 0.35, py + j, tone === null ? 0 : e.dayTone(tone + 0.8 - (j / (leaf + 1)) * 1.1 + (Math.round(i) % 2 ? 0.25 : -0.25)), tone === null ? 0 : 5); } };
export const palm = (e, x, foot, h, tone, seed) => { const lean = (hash(seed, 1) - 0.5) * 0.5, S = e.S; for (let i = 0; i < h; i++) box(e, x + lean * h * (i / h) ** 2, foot - i, Math.max(1, (2.2 - i / h) * S), 1, tone === null ? 0 : e.dayTone(1.1 + (Math.floor(i / (2 * S)) % 2) * 0.5), tone === null ? 0 : 4); const tx = x + lean * h + S * 0.5, ty = foot - h; for (const a of [0.15, 0.75, 1.25, 1.9, 2.4, 3]) frond(e, tx, ty, h * (0.42 + hash(seed, a * 10) * 0.12), a, tone, 0.24); };

// DÉSERT : mesas au loin, dunes à crête vive, oasis et caravane
export function desert(e) {
  const { W, rows, hz, S, depth, set, dayTone, wall, night, low, lamp, sky, wet } = e, snow = sky === "snow", sandy = snow ? 0 : 4;
  for (const [u, w, h, seed] of [[0.1, 0.2, 15, 1], [0.36, 0.09, 21, 2], [0.47, 0.05, 11, 3], [0.88, 0.26, 18, 4]]) for (let x = Math.floor((u - w) * W); x < (u + w) * W; x++) { const q = Math.abs(x / W - u) / w, top = hz + 3 * S - (h * S * (1 - smooth(0.52, 0.95, q)) + (noise(x / (4 * S), seed) - 0.5) * 2.5 * S); for (let y = Math.round(top); y < hz + 6 * S; y++) set(x, y, dayTone(1.75 + (Math.sin((y - top) / (1.5 * S)) > 0.45 ? 0.45 : 0) + (e.side(u * W) * (x / W - u) > 0 ? 0.35 : -0.2) + (noise(x / (2 * S), y / (5 * S)) - 0.5) * 0.7 - low * 0.3), sandy); }
  // dunes : une face au soleil, une face à l'ombre, la crête entre les deux
  const dune = (base, peaks, k) => { for (let x = 0; x < W; x++) {
    let h = 0, c = 0; for (const [u, v, w] of peaks) { const d = (x / W - u) / w, q = v * Math.exp(-(Math.abs(d) ** 1.45) * 1.5); if (q > h) { h = q; c = u * W; } }
    const top = Math.round(base - h * S + Math.sin(x / (21 * S) + k * 2) * 1.2 * S);
    for (let y = top; y < rows; y++) { const down = y - top, edge = c + Math.sin(down / (8 * S) + k) * down * 0.35 + down * 0.4 * e.side(c), bright = (x - edge) * e.side(c) > 0 || down > h * S * 1.5 - 2 * S + noise(x / (6 * S), k) * 2.5 * S, rip = Math.sin((down * 1.5 + noise(x / (9 * S), y / (12 * S)) * 13 * S) / ((0.9 + k * 0.32) * S));
      let t = (bright ? 3.35 : 2.2) - clamp(down / (depth * 0.8)) * 0.35 + rip * (0.16 + k * 0.05) + (noise(x / (3 * S), y / (2 * S)) - 0.5) * 0.35; if (down < 1.3) t = 3.8; if (snow) t += 0.7; if (wet) t -= 0.55; set(x, y, clamp(t - night * 1.4 - low * (bright ? 0.25 : 0.7), 0.4, 4), sandy); }
  } };
  dune(hz + 3 * S, [[0.24, 9, 0.13], [0.62, 12, 0.16], [0.97, 9, 0.12]], 0);
  dune(hz + depth * 0.2, [[0.04, 12, 0.17], [0.45, 8, 0.2], [0.84, 15, 0.17]], 1);
  // caravane sur la crête
  const ridge = hz + depth * 0.2 - 5 * S; for (let i = 0; i < (W > 150 ? 4 : 3); i++) { const m = S * 0.85, x = W * 0.3 + i * 15 * S, y = ridge + Math.sin(i * 1.7) * S - (i / 4) * 2 * S, ink = dayTone(0.35); box(e, x, y - 7 * m, 8 * m, 3.4 * m, ink); for (let a = -2.4 * m; a <= 2.4 * m; a++) box(e, x + 4 * m + a, y - 7 * m - Math.sqrt(1 - (a / (2.5 * m)) ** 2) * 3 * m, 1, 3 * m, ink); for (const q of [0.3, 2, 5.6, 7]) box(e, x + q * m, y - 4 * m, Math.max(1, 0.9 * m), 5 * m, ink); for (let j = 0; j < 5 * m; j++) box(e, x + 8 * m + j * 0.55, y - 5.5 * m - j, Math.max(1, 1.5 * m), 1.4, ink); box(e, x + 10 * m, y - 11 * m, 3.2 * m, 1.8 * m, ink); if (i % 2 === 0) { box(e, x + 3 * m, y - 14.5 * m, 2.4 * m, 5 * m, wall(3.8)); box(e, x + 3 * m, y - 16 * m, 2.4 * m, 2 * m, dayTone(2), 1); } }
  dune(hz + depth * 0.5, [[0.2, 9, 0.22], [1.02, 12, 0.24]], 2);
  // oasis
  const ox = W * 0.68, oy = hz + depth * 0.62, rx = 33 * S, ry = 7 * S; for (let j = -ry - 3 * S; j <= ry + 3 * S; j++) for (let i = -rx - 8 * S; i <= rx + 8 * S; i++) { const d = Math.hypot(i / rx, j / ry) + (noise(i / (5 * S), j / (2 * S)) - 0.5) * 0.25; if (d < 1) set(ox + i, oy + j, clamp((night > 0.6 ? 1.6 : 2.5) + j / ry * -0.6 + (noise(i / (6 * S), j * 1.4) - 0.5) * 1.6, 0.6, 3.9)); else if (d < 1.28 && !snow) set(ox + i, oy + j, dayTone(1.3 + (hash(i, j) - 0.5)), 5); }
  [[0.55, 0.52, 25, 3], [0.6, 0.47, 33, 1], [0.8, 0.5, 30, 6], [0.86, 0.6, 38, 2]].forEach(([u, v, h, k]) => palm(e, W * u, hz + depth * v, h * S, 1.3, k));
  for (let i = 0; i < 9; i++) blob(e, ox + (hash(i, 21) - 0.5) * 76 * S, oy + (hash(i, 22) > 0.5 ? 1 : -1) * (6 + hash(i, 23) * 2) * S, (1.8 + hash(i, 24) * 1.6) * S, 1.1, i + 30);
  // tente, éclairée la nuit
  const tx = W * 0.33, ty = hz + depth * 0.74; for (let i = 0; i < 12 * S; i++) { const half = (i / (12 * S)) ** 0.8 * 13 * S; for (let q = -half; q <= half; q++) set(tx + q, ty - 12 * S + i, wall(3.7 - (q * e.side(tx) < 0 ? 0.9 : 0)), Math.abs(q) > half - 2 * S || i > 10 * S ? 1 : 0); } for (let i = 0; i < 8 * S; i++) { const half = (i / (8 * S)) * 3 * S; for (let q = -half; q <= half; q++) set(tx + q, ty - 8 * S + i, ...lampOr(e, lamp, dayTone(0.4))); }
  return "dunes";
}

// JUNGLE : montagnes dans la brume, canopée, cascade et rivière
export function jungle(e) {
  const { W, rows, hz, S, depth, set, add, dayTone, night, low, sky, wet } = e, fallX = W * 0.6, half = 4.6 * S;
  for (const [amp, len, ph, up, tone] of [[13, 31, 0.4, 17, 2.35], [10, 22, 2.2, 8, 1.8]]) for (let x = 0; x < W; x++) { const top = Math.round(hz + 3 * S - (up + amp * (0.5 + 0.5 * Math.sin(x / (len * S) + ph)) ** 1.6 + noise(x / (3 * S), ph) * 3) * S); for (let y = top; y < hz + 8 * S; y++) { const k = clamp((y - top) / (24 * S)); set(x, y, clamp(dayTone(tone + k * 0.85 + (noise(x / (3 * S), y / (3 * S)) - 0.5) * 0.9) - low * 0.25, 0.4, 4), 5); } }
  // falaise couverte d'arbres, fendue par la cascade
  const cliff = x => hz - 13 * S * smooth(0.26, 0.5, x / W) * (1 - 0.35 * smooth(0.72, 1, x / W)) + (noise(x / (7 * S), 4) - 0.5) * 4 * S, foot = hz + depth * 0.4;
  for (let x = 0; x < W; x++) for (let y = Math.round(cliff(x)); y < rows; y++) { const rock = x > W * 0.44 && x < W * 0.78 && y < foot + 2 * S && noise(x / (5 * S), y / (9 * S)) > 0.42; set(x, y, dayTone(rock ? 1.35 + (noise(x / (2 * S), y / (6 * S)) - 0.5) * 1.8 : 1.1 + (hash(x, y) - 0.5) * 0.7), rock ? 4 : 5); }
  for (let i = 0; i < W / (3.2 * S); i++) { const x = i * 3.3 * S; blob(e, x, cliff(x) + (hash(i, 2) - 0.2) * 3 * S, (3.6 + hash(i, 3) * 3) * S, 1.6, i); if (Math.abs(x - fallX) > 17 * S) blob(e, x, cliff(x) + (9 + hash(i, 5) * 6) * S, (4 + hash(i, 6) * 3) * S, 1.25, i + 60); }
  // rivière
  const mid = n => fallX - W * 0.2 * smooth(0.35, 1.1, n), wide = n => (9 + 60 * clamp(n - 0.36) ** 1.2) * S;
  for (let y = Math.round(foot); y < rows; y++) { const n = (y - hz) / depth; for (let x = 0; x < W; x++) { const d = Math.abs(x - mid(n) + (noise(y / (4 * S), 8) - 0.5) * 6 * S) - wide(n); if (d < 0) { const rip = noise(x / ((3 + n * 10) * S) + e.time * 0.6, y * 0.9); set(x, y, clamp((night > 0.6 ? 1.3 : 2.05) + (rip - 0.5) * 1.7 + (d > -1.5 * S ? 0.9 : 0), 0.4, 4)); } else set(x, y, dayTone(1.5 + (noise(x / (4 * S), y / (2 * S)) - 0.5) * 1.5 - n * 0.2), 5); } }
  // cascade, écume et embrun
  for (let y = Math.round(cliff(fallX) - 1); y < foot + 2 * S; y++) { const u = (y - cliff(fallX)) / (foot - cliff(fallX)), w = half * (0.75 + u * 0.55); for (let q = -w; q <= w; q++) set(fallX + q, y, clamp(3.75 - (noise(q / (1.1 * S), y / (11 * S) - e.time * 2) > 0.56 ? 1.1 : 0) - night * 1, 1.2, 4)); }
  for (let i = 0; i < 260 * S; i++) { const a = hash(i, 41) * 6.28, r = hash(i, 42) ** 0.7; add(fallX + Math.cos(a) * r * 15 * S, foot + Math.sin(a) * r * 5 * S, 1.3 * (1 - r) + 0.2); }
  // grands arbres et palmiers des rives
  const kapok = (u, v, h, seed) => { const x = W * u, y = hz + depth * v; for (let i = 0; i < h * S; i++) { const w = (1.5 + 5 * (1 - i / (h * S)) ** 7) * S; box(e, x - w, y - i, w * 2, 1, dayTone(1.7 - (i % 5 === 0 ? 0.5 : 0)), 4); } for (let k = 0; k < 9; k++) { const a = (k / 9) * 6.28; blob(e, x + Math.cos(a) * h * 0.27 * S, y - h * S + Math.sin(a) * h * 0.09 * S, h * 0.13 * S, 1.8, seed + k, 1.5); } for (let k = 0; k < 5; k++) { const lx = x + (hash(seed, k) - 0.5) * h * 0.6 * S, l = (6 + hash(k, seed) * 13) * S; for (let i = 0; i < l; i++) set(lx + Math.sin(i / (4 * S)) * S, y - h * 0.9 * S + i, dayTone(0.9), 5); } };
  kapok(0.13, 0.62, 47, 11); kapok(0.88, 0.58, 42, 31);
  [[0.29, 0.6, 24, 4], [0.36, 0.68, 19, 7], [0.76, 0.64, 25, 3], [0.98, 0.76, 28, 8]].forEach(([u, v, h, k]) => palm(e, W * u, hz + depth * v, h * S, 1.7, k));
  for (let i = 0; i < 34; i++) { const n = 0.5 + hash(i, 51) * 0.5, k = i % 2 ? 1 : -1; blob(e, mid(n) + k * (wide(n) + (5 + hash(i, 52) * 26) * S), hz + depth * n, (2 + n * 3 * hash(i, 53) + 1) * S, 1.6, i + 90); if (i % 4 === 0) box(e, mid(n) + k * (wide(n) + 8 * S), hz + depth * n - 2 * S, Math.max(1, 1.6 * S), Math.max(1, 1.6 * S), dayTone(3), i % 8 ? 2 : 1); }
  // aras rouges en vol
  if (!wet && night < 0.6 && sky !== "fog" && sky !== "snow") for (const [u, v, r] of [[0.4, 0.68, 6], [0.47, 0.75, 5]]) { const x = W * u, y = hz * v, q = r * S; for (let i = -q; i <= q; i++) box(e, x + i, y - Math.abs(i) * 0.55, 1, Math.max(1.4, (1 - Math.abs(i) / q) * 2.6 * S), 0, Math.abs(i) > q * 0.6 ? 2 : 1); box(e, x - q * 0.1, y + S, Math.max(1, S), q * 0.8, 0, 1); }
  // nappes de brume
  if (!wet) for (const [v, a] of [[-5, 0.75], [4, 0.55]]) for (let x = 0; x < W; x++) for (let j = -4 * S; j < 4 * S; j++) { const m = fbm(x / (24 * S) + v, j / (6 * S)) * (1 - Math.abs(j) / (4 * S)); if (m > 0.3 && Math.abs(x - fallX) > half * 1.6) add(x, hz + v * S + j, (m - 0.3) * 2.6 * a); }
  return "feuillage";
}

export const front = {
  dunes(e) { const { W, rows, floor, S, set } = e; for (let x = 0; x < W; x++) { const y0 = floor - (3 + 9 * Math.abs(x / W - 0.52) ** 1.5 * 2.4 + Math.sin(x / (30 * S)) * 1.4) * S; for (let y = Math.round(y0); y < rows; y++) set(x, y, 0); } for (const [u, n, h] of [[0.05, 13, 17], [0.13, 9, 11], [0.93, 13, 18], [0.85, 8, 10], [0.36, 6, 6]]) for (let i = 0; i < n; i++) { const a = (i / (n - 1) - 0.5) * 1.9, l = h * S * (0.6 + hash(i, u * 100) * 0.5); for (let j = 0; j < l; j++) set(W * u + Math.sin(a) * j, floor - 4 * S - Math.cos(a) * j + (j / l) ** 2 * Math.abs(a) * 3 * S, 0); } },
  feuillage(e) { const { W, rows, floor, S, set } = e; box(e, 0, floor - 3 * S, W, rows, 0); for (const [u, l, list] of [[-0.02, 44, [0.35, 0.8, 1.2]], [0.09, 26, [0.5, 1.1, 1.9, 2.6]], [1.02, 46, [1.95, 2.35, 2.8]], [0.91, 26, [0.5, 1.2, 2, 2.65]], [0.33, 13, [0.4, 1.1, 2, 2.7]], [0.7, 12, [0.4, 1.2, 2, 2.7]]]) for (const a of list) frond(e, W * u, floor - S, l * S, a, null, 0.2);
    for (const [u, r] of [[0.18, 9], [0.82, 10], [0.5, 6]]) { const x = W * u, y = floor - r * S; for (let b = -r * S; b <= r * S; b++) for (let a = -r * S; a <= r * S; a++) { const d = Math.hypot(a, b) / (r * S), g = Math.atan2(b, a); if (d < 1 && !(d > 0.45 && Math.abs(Math.sin(g * 3.5)) < 0.17)) set(x + a, y + b * 0.8, 0); } } },
  parapet(e) { const { W, rows, floor, S, set, lamp } = e, y0 = Math.round(floor - 12 * S); box(e, 0, floor - 3 * S, W, rows, 0); box(e, 0, y0, W, 2.4 * S, 0); for (let x = 0; x < W; x += Math.max(4, Math.round(6 * S))) { box(e, x, y0, Math.max(1, 1.6 * S), 12 * S, 0); } for (const u of [0.13, 0.9]) { const x = Math.round(W * u), t = floor - 46 * S; box(e, x, t, Math.max(1, 2 * S), 46 * S, 0); box(e, x - 2 * S, floor - 16 * S, 6 * S, 6 * S, 0); box(e, x - 2.5 * S, t - 6 * S, 7 * S, 6 * S, 0); box(e, x - S, t - 5 * S, 4 * S, 4 * S, lamp ? 4 : 3, lamp ? 3 : 0); gable(e, x - 3.5 * S, t - 6 * S, 9 * S, 3 * S, 0, 0); if (lamp) for (let a = -14 * S; a < 14 * S; a++) for (let b = -14 * S; b < 14 * S; b++) { const d = Math.hypot(a, b); if (d > 4 * S) e.add(x + S + a, t - 3 * S + b, 0.9 * Math.exp(-d / (6 * S)) * (e.T[Math.round(t - 3 * S + b) * W + Math.round(x + S + a)] > 0 ? 1 : 0)); } } },
  sapins(e) { const { W, S, floor } = e; e.grass(0.7, 9); [[0.0, 62], [0.055, 44], [0.105, 30], [0.16, 18], [0.965, 50], [1.01, 66], [0.915, 30], [0.87, 17], [0.3, 9], [0.74, 11]].forEach(([u, h], i) => fir(e, Math.round(u * W), floor + 3 * S, h * S, 0, i, true)); },
  herbes(e) { e.grass(1, 20); },
  supporters(e) { const { W, rows, floor, S, set } = e; box(e, 0, floor - 5 * S, W, rows, 0); for (let i = 0, x = -2; x < W + 4; i++) { const r = (3.6 + hash(i, 1) * 1) * S, y = floor - (6 + hash(i, 2) * 5 + Math.abs(x / W - 0.5) * 13) * S; for (let b = -r; b <= r * 1.1; b++) for (let a = -r * 0.85; a <= r * 0.85; a++) if (Math.hypot(a / 0.85, b / 1.1) <= r) set(x + a, y + b, 0); box(e, x - r * 1.7, y + r * 1.25, r * 3.4, floor - y, 0); if (hash(i, 3) > 0.62) { const k = hash(i, 4) > 0.5 ? 1 : -1; for (const s of hash(i, 5) > 0.5 ? [1, -1] : [k]) for (let j = 0; j < 13 * S; j++) box(e, x + s * (r * 1.3 + j * 0.16) - S, y + r * 1.5 - j, 2.2 * S, 1, 0); } x += r * 2.5; }
    const fx = Math.round(W * 0.09), fy = floor - 44 * S; box(e, fx, fy, Math.max(1, 1.4 * S), 40 * S, 0); for (let i = 0; i < 25 * S; i++) for (let j = 0; j < 15 * S; j++) set(fx + 1 + i, fy + j + Math.sin(i / (4.5 * S)) * 1.8 * S, 3.6, i < 8 * S ? 1 : i < 17 * S ? 0 : 1); },
  // voyageurs de dos, valise à la main
  voyageurs(e) { const { W, rows, floor, S, set } = e; box(e, 0, floor - 2 * S, W, rows, 0); [[0.05, 34, 1, 1], [0.135, 29, -1, 0], [0.93, 36, -1, 1]].filter((_, i) => W > 150 || i !== 1).forEach(([u, h, d, bag], i) => silhouette(e, W * u, floor, h * S, d, bag, i)); },
  embarquement(e) { const { W, rows, floor, S } = e; box(e, 0, floor - 2 * S, W, rows, 0); for (let i = 0; i < 7; i++) { const x = W * 0.36 + i * 10.5 * S; if (x > W * 0.72) break; box(e, x, floor - 12 * S, 8.5 * S, 7.5 * S, 0); box(e, x - S, floor - 6 * S, 10.5 * S, 2 * S, 0); } box(e, W * 0.36 + 3 * S, floor - 5 * S, 1.6 * S, 5 * S, 0); box(e, W * 0.62, floor - 5 * S, 1.6 * S, 5 * S, 0); [[0.06, 36, 1, 1], [0.15, 30, -1, 0], [0.92, 34, -1, 1]].filter((_, i) => W > 150 || i !== 1).forEach(([u, h, d, bag], i) => silhouette(e, W * u, floor, h * S, d, bag, i + 3)); },
};
function silhouette(e, x, foot, h, d, bag, seed) {
  const m = h / 34, oval = (cx, cy, a, b) => { for (let j = -b; j <= b; j++) for (let i = -a; i <= a; i++) if (Math.hypot(i / a, j / b) <= 1) e.set(cx + i, cy + j, 0); };
  oval(x, foot - 31 * m, 2.9 * m, 3.5 * m); if (seed % 2) oval(x, foot - 29 * m, 3.8 * m, 4.6 * m); box(e, x - 1.4 * m, foot - 28.5 * m, 2.8 * m, 4 * m, 0); // tête et cou
  for (let i = 0; i < 15 * m; i++) { const v = i / (15 * m), half = (v < 0.18 ? 2.5 + Math.sqrt(v / 0.18) * 3 : 5.5 - v * 1.3) * m; box(e, x - half, foot - 26 * m + i, half * 2, 1.2, 0); }
  for (const k of [-1, 1]) { for (let i = 0; i < 13 * m; i++) box(e, x + k * 2.1 * m - 1.7 * m + k * i * 0.05, foot - 12 * m + i, 3.4 * m, 1.2, 0); for (let i = 0; i < 13 * m; i++) box(e, x + k * (5 * m + i * (bag && k === d ? 0.26 : 0.06)) - 1.1 * m, foot - 24.5 * m + i, 2.3 * m, 1.2, 0); }
  if (bag) { const bx = x + d * 9.6 * m; box(e, bx - 0.4 * m, foot - 13 * m, Math.max(1, 0.9 * m), 5 * m, 0); box(e, bx - 3.6 * m, foot - 10 * m, 7.2 * m, 9 * m, 0); }
  else { box(e, x - 3.4 * m, foot - 25 * m, 6.8 * m, 10 * m, 0); }
}
