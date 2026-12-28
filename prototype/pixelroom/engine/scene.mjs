// Paysages en pixel art tramé. Ici le ciel, la plage de Seignosse et le bord de mer ; les autres décors sont dans places.mjs.
// Chaque cellule reçoit un ton continu de 0 à 4, tramé (Bayer 8x8) entre 5 encres qui suivent l'heure et la météo.
import { clamp, lerp, smooth, hash, noise, fbm, BAYER } from "./base.mjs?v=2";
import { PLACES } from "./formats.mjs?v=2";
import * as scenes from "./places.mjs?v=2"; import * as cities from "./cities.mjs?v=2";
const places = Object.fromEntries(PLACES.slice(2).map(k => [k, scenes[k] ?? cities[k]])); places.front = scenes.front;

// t (secondes) et arrive ne servent qu'à la vidéo : à t = 0, l'image est celle du widget
// Couleurs, mélangées en OKLab
const lin = c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4), gam = c => (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055);
export const lab = h => { const [r, g, b] = [0, 2, 4].map(i => lin(parseInt(h.slice(i, i + 2), 16) / 255)); const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b); return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]; };
export const rgb = ([L, a, b]) => { const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3; return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s].map(c => Math.round(clamp(gam(clamp(c))) * 255)); };
export const mix = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
const inks = s => s.split(" ").map(lab);
const FAIR = [[0, "071226 11284a 1d4673 5c90ae f5e6b8"], [4.4, "0a142a 1a2c54 38507e 8a94ac f7e2ba"], [5.3, "191d3c 543158 ad4d62 ee8c6c ffe0b0"], [6.4, "222848 8c3d58 d4626a f8ab7c ffedc8"], [7.6, "1c3650 47687e 8fa79c f5c994 fff1d0"], [9.5, "0c3450 14699c 46a6c6 a8dcd8 fff6dc"], [13, "0a3150 0d619e 2c98ca 8fd6e2 fff8e0"], [16.4, "0f3650 1c6c96 55a8ba c8dcc0 fff3d2"], [17.8, "1b3248 5a5a68 c08a62 f5c37c ffeec0"], [18.9, "2a1a2e 93332f dc642e f7a746 ffe7a4"], [20, "22152e 74253f c5452f f28a3c ffdc90"], [20.9, "14173a 40295c 8f3f6a dc735e ffd09c"], [22, "0a1430 1a2a56 31507e 7492ae f6e2b8"], [24, "071226 11284a 1d4673 5c90ae f5e6b8"]].map(([h, s]) => [h, inks(s)]);
const VEIL = { cloudy: ["1b303c 40606e 74909a b2c4c2 f3efde", 0.86], rain: ["10222b 294752 4d7077 8daaa5 e9ebd6", 0.92], storm: ["0a161e 1b313b 34505a 6c8987 ecf0d6", 0.95], snow: ["1d3246 48677f 88a9be cde0e8 ffffff", 0.92], fog: ["2f404a 50656e 94a6a6 cad1c6 f5f1e2", 0.9] };
export const nightOf = H => 1 - smooth(4.8, 6.8, H) * (1 - smooth(19.6, 21.4, H));
export const inksAt = (H, sky) => {
  let i = 0; while (i < FAIR.length - 2 && H >= FAIR[i + 1][0]) i++;
  const t = clamp((H - FAIR[i][0]) / (FAIR[i + 1][0] - FAIR[i][0])), fair = FAIR[i][1].map((c, k) => mix(c, FAIR[i + 1][1][k], t));
  if (!VEIL[sky]) return fair;
  // le voile gris laisse passer un peu de l'aube, du couchant et beaucoup de la nuit
  const [hex, amount] = VEIL[sky], low = Math.max(0, 1 - Math.abs(H - 6.3) / 1.6, 1 - Math.abs(H - 19.6) / 1.6), k = amount * (1 - 0.35 * low) * (1 - 0.68 * nightOf(H));
  return fair.map((c, n) => mix(c, inks(hex)[n], k));
};

export function render({ W, H: rows, hz, floor, unit = 1, hour, sky, vx = 0.6, place = "seignosse", t: time = 0, arrive = 1 }) {
  const T = new Float32Array(W * rows), A = new Uint8Array(W * rows); // ton, et accent (1 rouge, 2 jaune, 3 lampe, 4 sable, 5 vert)
  const Hn = hour, night = nightOf(Hn), veiled = !!VEIL[sky], wet = sky === "rain" || sky === "storm", low = Math.max(0, 1 - Math.abs(Hn - 6.2) / 2, 1 - Math.abs(Hn - 19.8) / 2);
  const inside = (x, y) => x >= 0 && y >= 0 && x < W && y < rows;
  const set = (x, y, t, a = 0) => { x = Math.round(x); y = Math.round(y); if (inside(x, y)) { T[y * W + x] = t; A[y * W + x] = a; } };
  const add = (x, y, t) => { x = Math.round(x); y = Math.round(y); if (inside(x, y)) T[y * W + x] = clamp(T[y * W + x] + t, 0, 4); };
  const VX = vx * W, S = unit;
  // astre : de l'est (dunes) à l'ouest (océan)
  const isSun = Hn >= 5.5 && Hn <= 20.5, k = isSun ? (Hn - 6) / 14 : ((Hn + 24 - 20.5) % 24) / 9, arc = Math.sin(Math.PI * clamp(k));
  const R = (isSun ? 13 + 4 * low : 11) * S, sx = W * lerp(0.8, 0.17, k), sy = hz - 1 - (isSun ? 0 : 6 * S) - (hz - R * 1.2 - 3) * (isSun ? 0.9 : 0.86) * arc;
  const lit = veiled ? 0.25 : isSun ? 1 : 0.35;

  // 1. ciel
  const topTone = veiled ? 1.05 : 0.95;
  for (let y = 0; y < hz; y++) for (let x = 0; x < W; x++) {
    const v = y / hz; let t = lerp(topTone, night > 0.6 ? 2.05 : 2.95, Math.pow(v, 1.7));
    if (veiled) {
      const n = fbm((x + time * 5) / (46 * S) + 3, y / (13 * S) + 1), m = fbm((x + time * 9) / (20 * S) + 11, y / (7 * S));
      t = lerp(topTone + 0.15, 2.7, Math.pow(v, 1.2)) + (n - 0.5) * (sky === "storm" ? 2.6 : sky === "fog" ? 0.5 : 1.9) + (m - 0.5) * 0.6;
      if (sky === "storm") t -= 0.25;
      t = Math.max(0.35, t);
      if (v < 0.6) t = Math.min(t, 1.12 + smooth(0.28, 0.6, v) * 1.6);
    } else {
      const d = Math.hypot(x - sx, (y - sy) * 1.1);
      t += (isSun ? 1.5 : 0.95) * Math.exp(-d / ((isSun ? 26 + 26 * low : 17) * S));
      if (low > 0) t += low * 0.55 * smooth(0.45, 1, v) * Math.exp(-Math.abs(x - sx) / (W * 0.45));
    }
    T[y * W + x] = clamp(t, 0, 3.7);
  }
  if (!veiled && night > 0.35) for (let i = 0; i < (W * hz) / 170; i++) { const x = Math.floor(hash(i, 1) * W), y = Math.floor(hash(i, 2) ** 1.4 * hz * 0.86), b = hash(i, 3); if (b < night) { set(x, y, b > 0.6 ? 2.6 : 3.4); if (b < 0.07) for (const [p, q] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) set(x + p, y + q, 2.6); if (b < 0.07) set(x, y, 4); } }
  // disque
  if (!veiled) for (let y = Math.floor(sy - R); y < Math.min(hz, sy + R + 1); y++) for (let x = Math.floor(sx - R); x <= sx + R; x++) {
    const d = Math.hypot(x - sx, y - sy); if (d > R || !inside(x, y)) continue;
    let t = 4;
    if (!isSun) for (const [a, b, r] of [[-0.35, -0.25, 0.27], [0.3, 0.1, 0.32], [-0.2, 0.45, 0.2], [0.35, -0.5, 0.14], [-0.6, 0.15, 0.12]]) if (Math.hypot(x - sx - a * R, y - sy - b * R) < r * R) t = 3.1;
    T[y * W + x] = t;
  }
  // nuages : bourrelets à base plate, éclairés par l'astre
  const cloud = (cx, cy, w, seed) => {
    const puffs = Array.from({ length: 9 }, (_, i) => { const u = (i + 0.5) / 9; return [cx + (u - 0.5) * w * 1.85, cy - Math.sin(Math.PI * u) * w * 0.17 * (0.5 + hash(seed, i)), w * (0.1 + 0.17 * Math.sin(Math.PI * u) * (0.6 + 0.6 * hash(i, seed)))]; });
    for (let y = Math.floor(cy - w * 0.62); y <= cy + w * 0.07; y++) for (let x = Math.floor(cx - w * 1.15); x <= cx + w * 1.15; x++) {
      let best = -1, tone = 0;
      for (const [px, py, pr] of puffs) { const d = Math.hypot(x - px, (y - py) * 1.12); if (d < pr) { const e = 1 - d / pr; if (e > best) { best = e; const nx = (x - px) / pr, ny = (y - py) / pr, side = Math.sign(sx - cx) || 1; tone = 3.35 + (-ny * 0.75 + nx * side * 0.45); } } }
      if (best < 0 || y >= hz) continue;
      tone -= smooth(cy - w * 0.18, cy + w * 0.07, y) * 1.1;
      if (night > 0.5) tone = tone * 0.42 + 0.85; else if (low > 0.3) tone -= 0.35;
      set(x, y, clamp(tone, 0.8, 4));
    }
  };
  const list = sky === "clear" ? [[0.1, 0.72, 15], [0.52, 0.8, 11]] : sky === "wind" ? [[0.12, 0.6, 24], [0.45, 0.72, 18], [0.72, 0.5, 21]] : sky === "partly" ? [[0.06, 0.6, 27], [0.38, 0.74, 20], [0.62, 0.52, 25], [0.93, 0.64, 23]] : [];
  list.forEach(([u, v, w], i) => cloud(((u + (Hn - 12) * 0.012 + 1.1) % 1.1) * W, hz * v, w * S, i + 3));

  // éclair, au large
  if (sky === "storm") {
    const bolt = (x, y, end, w, seed, way = 0) => { let i = 0; while (y < end) { const dx = way ? way * (i % 2 ? 0.4 : 1.5) : i % 2 ? -1 : 0.95 + hash(seed, i) * 0.4, n = 3 + Math.floor(hash(i, seed) * 7 * S); for (let j = 0; j < n && y < end; j++) { x += dx * 0.75; y++; for (let q = 0; q < w; q++) set(x + q, y, 4); for (let g = 1; g < 5; g++) { add(x - g, y, 0.5 / g); add(x + w + g, y, 0.5 / g); } } if (w > 1 && (i === 2 || i === 5)) bolt(x, y, Math.min(end, y + hz * 0.24), 1, seed + i * 7 + 9, i === 2 ? -1 : 1); i++; } };
    bolt(W * 0.3, hz * 0.2, hz, 2, 4);
  }

  // 2. sol en perspective : s = position latérale, d = distance sous l'horizon ; tout fuit vers VX
  const depth = Math.max(1, floor - hz), near = d => d / depth, gust = sky === "wind" || sky === "storm" ? 1.5 : 0.7;
  const dayTone = t => clamp(t - night * 0.55 - (wet ? 0.15 : 0), 0, 4), wall = t => clamp(t - night * 2.1 - low * 0.35 - (veiled ? 0.25 : 0), 0.5, 4), lamp = night > 0.25 || (veiled && sky !== "snow" && sky !== "cloudy") || low > 0.55;
  const blade = (x, y, h, bend, tone) => { for (let i = 0; i <= h; i++) set(x + bend * (i / h) ** 2 * h * 0.55, y - i, tone); };
  let front = "herbes";
  const e = { time, arrive, W, rows, hz, floor, S, T, set, add, depth, night, low, lamp, sky, veiled, wet, sx, isSun, dayTone, wall, side: x => (veiled ? -1 : Math.sign(sx - x) || 1), grass: (dense, tall) => meadow(dense, tall) };
  if (places[place]) front = places[place](e); else {
  const s0 = (0.2 * W - VX) / depth;
  const shoreAt = d => s0 + 0.16 * Math.sin(5.5 * Math.log(d + 3)) + 0.05 * Math.sin(17 * Math.log(d + 3));
  const day = 1 - night;
  for (let y = hz; y < rows; y++) for (let x = 0; x < W; x++) {
    const d = y - hz + 0.5, n = near(d), s = (x - VX) / d, z = Math.log(d + 2), sh = shoreAt(d), pers = 3 + n * 26 * S;
    let t;
    if (s < sh) {
      // océan : reflet du ciel près de l'horizon, plus profond devant, rides horizontales
      const rip = noise(x / pers + y * 3.7 + time * 0.55, y * 0.9), swell = Math.sin(d * 1.9 / (0.6 + n * 2.2) - time * 1.6 + noise(x / (pers * 2), y / 3) * 5);
      t = lerp(night > 0.6 ? 1.5 : 2.15, 1.1, Math.pow(clamp(n), 0.55)) + (rip - 0.5) * 1.25 + swell * 0.16;
      if (wet || sky === "wind") t += (hash(Math.floor(x / 4), y) > 0.93 ? 1.6 : 0) * n;
      if (!veiled) { const wide = (isSun ? 5 : 4) * S + d * (0.2 + 0.16 * low), off = Math.abs(x - sx + (noise(y * 0.7, 3) - 0.5) * 5 * S) / wide; if (off < 1.6) { const g = noise(x / (3 + n * 9 * S) + time * 0.9, y * 1.3 + 40); if (g > 0.3 + off * 0.42) t = isSun ? 4 : 3.8; else t += 0.7 * (1.6 - off) * lit; } }
      // rouleaux parallèles au rivage
      for (const [gap, width, power] of [[0.55, 0.2, 1], [1.35, 0.26, 0.95], [2.7, 0.34, 0.85], [5, 0.5, 0.65], [9, 0.8, 0.45]]) {
        const c = sh - gap * (sky === "storm" || sky === "wind" ? 0.85 : 1) * (1 + 0.13 * Math.sin(time * (1 + gap * 0.07))) - 0.12 * Math.sin(z * 7 + gap * 5), e = (s - c) / width, broke = noise(z * 6 + gap * 9, gap * 3);
        if (e > -0.55 && e < 0.5 && broke > 0.24) t = lerp(t, 3.3 + power * 0.7 - Math.abs(e) * 0.8 - (noise(x / 2.2, y / 1.4) > 0.72 ? 0.9 : 0), clamp(power + 0.25));
        else if (e >= 0.5 && e < 1.7 && broke > 0.18) t -= 0.75 * power * (1 - (e - 0.5) / 1.2);
        else if (e > -1.7 && e <= -0.55) t += 0.35 * power;
      }
      if (sh - s < 0.24) t = noise(x / 3, y / 1.5) > 0.2 ? 3.8 : 2.9; // écume du bord
    } else {
      const g = s - sh, wetSand = 0.55 + 0.2 * Math.sin(z * 9);
      const grain = (noise(x / (2 + n * 7 * S), y / (1 + n * 1.6)) - 0.5) * 0.55, foot = noise(x / (3.5 * S), y / (1.7 * S)) > 0.8 ? -0.4 : 0;
      if (g < wetSand) { t = lerp(2.35, 1.75, n) + (noise(x / (pers * 0.8), y * 1.1) - 0.5) * 0.9; if (g < wetSand && g > wetSand - 0.07) t = 3.7; if (!veiled && Math.abs(x - sx) < d * 0.3 + 4 && hash(Math.floor(x / 4), y) > 0.5) t += 0.9 * lit; }
      else t = 3.02 + grain + foot * n;
      if (sky === "snow") t = Math.max(t, 3.55 + grain);
      if (wet) t -= 0.5;
      t -= night * 1.35 * (g < wetSand ? 0.5 : 1);
      if (low > 0) t -= low * 0.5;
    }
    T[y * W + x] = clamp(t, 0.25, 4); if (s >= sh && s - sh > 0.3) A[y * W + x] = 4;
  }
  for (let x = 0; x < W * 0.62; x++) if (hash(x >> 2, 77) > 0.25) set(x, hz, night > 0.6 ? 0.9 : 1.35); // ligne d'horizon

  // 3. forêt lointaine, puis pins maritimes et dune
  const sea = place === "mer";
  for (let x = Math.floor(VX - 14 * S); x < W; x++) { const u = clamp((x - VX + 14 * S) / (W * 0.32)), h = sea ? 1 + u * 4 * S : 1 + (u * 15 + noise(x / 6, 6) * 5 * Math.sqrt(u)) * S + noise(x / 2.4, 5) * 2.6 * u * S; for (let y = hz - h; y <= hz + 1; y++) set(x, y, dayTone(1.35 - 0.3 * u + (noise(x / 2.2, y / 1.8) - 0.5) * 1.3 + (sky === "snow" && y < hz - h + 2 ? 2 : 0)), u > 0.12 ? 5 : 0); }
  // bord de mer : pointe rocheuse et phare
  const headland = () => {
    const cliff = x => { const u = clamp((x - W * 0.7) / (W * 0.3)); return hz + 5 * S - 22 * S * smooth(0, 0.55, u) + noise(x / (6 * S), 9) * 4 * S - noise(x / (2 * S), 4) * 1.5 * S; };
    for (let x = Math.floor(W * 0.68); x < W; x++) for (let y = Math.round(cliff(x)); y < hz + 16 * S; y++) { const down = y - cliff(x), turf = down < (3 + noise(x / 4, 3) * 3) * S; set(x, y, dayTone(sky === "snow" && down < 3 * S ? 3.8 : turf ? 1.9 + (hash(x, y) - 0.5) : 1.7 + (noise(x / (2.5 * S), y / (7 * S)) - 0.5) * 2.6 - night * 0.4), turf ? 5 : 4); }
    const lx = Math.round(W * 0.86), ly = cliff(lx) + 2 * S, lh = 34 * S; for (let i = 0; i < lh; i++) { const half = (4 - (i / lh) * 1.6) * S; for (let q = -half; q <= half; q++) set(lx + q, ly - i, wall(3.8 + (q / half) * e.side(lx) * 0.4 - 0.3), Math.floor((i / lh) * 5) % 2 ? 1 : 0); }
    for (let q = -4 * S; q <= 4 * S; q++) set(lx + q, ly - lh, dayTone(0.4)); for (let i = 1; i < 6 * S; i++) for (let q = -2 * S; q <= 2 * S; q++) set(lx + q, ly - lh - i, lamp ? 4 : 3, lamp ? 3 : 0); for (let i = 0; i < 3 * S; i++) for (let q = -(3 * S - i); q <= 3 * S - i; q++) set(lx + q, ly - lh - 6 * S - i, 0, 1);
    if (lamp) for (let d = 5 * S; d < W * 0.5; d++) for (const k of [-1, 1]) for (let q = -d * 0.07; q <= d * 0.07; q++) add(lx + k * d, ly - lh - 3 * S + q - d * 0.05, 0.75 * (1 - d / (W * 0.5)) * Math.max(night, 0.35));
    for (let i = 0; i < 9 * S; i++) for (let q = 0; q < 13 * S; q++) set(lx + 6 * S + q, ly - i, i > 5 * S ? 0 : wall(3.7), i > 5 * S ? 1 : 0);
  };
  const crest = x => { const u = clamp((x - W * 0.69) / (W * 0.31)); return hz + 15 * S * (1 - u) ** 1.5 - 21 * S * smooth(0.12, 0.95, u) + Math.sin(x / (9 * S)) * 1.5 * S * u + noise(x / (5 * S), 8) * 2.4 * S * u; };
  const pine = (cx, foot, h, seed) => {
    const lean = (hash(seed, 1) - 0.3) * 0.16;
    for (let i = 0; i < h * 0.86; i++) { const x = cx + lean * i, w = Math.max(1, Math.round((1 - i / h) * 2.3 * S)); for (let q = 0; q < w; q++) set(x + q, foot - i, dayTone(q === 0 && !veiled ? 1.5 : 0.55)); }
    for (let b = 0; b < 3; b++) { const by = foot - h * (0.52 + b * 0.09), dir = hash(seed, b + 4) > 0.5 ? 1 : -1; for (let i = 0; i < h * 0.15; i++) set(cx + lean * (foot - by) + dir * i, by - i * 0.6, dayTone(0.6)); }
    const blobs = Array.from({ length: 8 }, (_, i) => { const a = (i / 8) * Math.PI * 2; return [cx + lean * h * 0.85 + Math.cos(a) * h * 0.18 * (0.6 + hash(seed, i + 9)), foot - h * 0.83 + Math.sin(a) * h * 0.11, h * (0.1 + 0.07 * hash(seed, i + 20))]; });
    for (const [bx, by, r] of blobs) for (let y = Math.floor(by - r); y <= by + r * 0.75; y++) for (let x = Math.floor(bx - r * 1.35); x <= bx + r * 1.35; x++) {
      const e = Math.hypot((x - bx) / 1.35, y - by) / r + (hash(x, y + seed) - 0.5) * 0.4; if (e > 1) continue;
      const side = isSun ? Math.sign(sx - bx) : 0; set(x, y, dayTone(0.62 + (by - y) / r * 0.75 + ((x - bx) / r) * side * 0.28 + (hash(x * 3, y * 5) - 0.5) * 0.9 + (sky === "snow" && y < by - r * 0.25 ? 2.4 : 0)), 5);
    }
  };
  if (sea) headland(); else [[0.7, 17, 21], [0.735, 20, 22], [0.765, 24, 23], [0.8, 27, 1], [0.835, 30, 24], [0.865, 35, 3], [0.9, 33, 25], [0.985, 47, 7], [0.93, 45, 5], [0.885, 27, 9], [0.955, 33, 12], [0.82, 21, 26], [1, 36, 27]].forEach(([u, h, seed]) => pine(u * W, crest(u * W) + 3 * S, h * S, seed));
  if (!sea) for (let x = Math.floor(W * 0.69); x < W; x++) {
    const top = Math.round(crest(x)), slope = crest(x + 2) - crest(x - 2);
    for (let y = top; y < rows; y++) {
      const e = (y - top) / (34 * S); if (e > 1.15 + noise(x / 6, 2) * 0.3) break;
      const fold = fbm(x / (17 * S) + 4, y / (9 * S)); let t = 3.15 + (fold - 0.5) * 2.1 - slope * 0.05 * (sx < x ? 1 : -1) - e * 0.25;
      if (sky === "snow") t = 3.6 + (fold - 0.5); if (wet) t -= 0.5;
      set(x, y, clamp(t - night * 1.45 - low * 0.55, 0.6, 3.9), 4);
    }
  }
  // oyats sur la dune
  if (!sea) for (let i = 0; i < 150; i++) { const x = W * (0.71 + 0.29 * hash(i, 31)), down = hash(i, 32) ** 2 * 26 * S, y = crest(x) + down; if (fbm(x / (12 * S), down / (8 * S)) < 0.46) continue; for (let b = 0; b < 5; b++) blade(x + (b - 2) * 1.1, y, (3.5 + hash(i, b) * 5) * S, (hash(b, i) - 0.25) * gust, dayTone(0.7 + hash(b, i + 3) * 1.1)); }
  // ganivelles : piquets qui fuient vers l'horizon
  if (!sea) for (let i = 0; i < 15; i++) { const d = depth * 0.95 * 0.83 ** i, x = VX + 0.78 * d + W * 0.02, y = hz + d, h = Math.max(2, d * 0.17); if (x > W * 0.985) continue; for (let j = 0; j < h; j++) { set(x, y - j, dayTone(0.7)); if (d > depth * 0.5) set(x + 1, y - j, dayTone(1.7)); } const d2 = d * 0.83, x2 = VX + 0.78 * d2 + W * 0.02; for (const f of [0.35, 0.8]) for (let q = 0; q <= 1; q += 0.04) set(lerp(x, x2, q), lerp(y - h * f, hz + d2 - Math.max(2, d2 * 0.17) * f, q), dayTone(1.1)); }

  if (!sea) {
  // 4. poste de secours sur pilotis
  const px = Math.round(W * 0.635), py = Math.round(hz + depth * 0.52), w = Math.round(25 * S), h = Math.round(12 * S), leg = Math.round(9 * S);
  for (let i = -3; i < w + 6; i++) for (let j = 0; j < 2 * S; j++) add(px + i + j * 2, py + j, -0.9);
  for (const q of [1, Math.round(w * 0.36), Math.round(w * 0.68), w - 2]) for (let j = 0; j < leg; j++) { set(px + q, py - j, dayTone(0.4)); if (S > 0.8) set(px + q + 1, py - j, dayTone(1.2)); }
  for (let j = 0; j < leg; j++) { set(px + 1 + (j / leg) * w * 0.33, py - j, dayTone(0.8)); set(px + w - 2 - (j / leg) * w * 0.3, py - j, dayTone(0.8)); }
  const deck = py - leg;
  for (let x = px - 3; x < px + w + 3; x++) { set(x, deck, wall(2.6)); set(x, deck + 1, dayTone(0.4)); }
  for (let y = deck - h; y < deck; y++) for (let x = px + 3; x < px + w - 1; x++) set(x, y, wall(y % 3 === 0 ? 3.15 : x > px + w * 0.74 ? 3.3 : 3.95));
  for (let i = 0; i < Math.round(5 * S); i++) for (let x = px - 1 + i * 1.7; x < px + w + 3 - i * 1.7; x++) set(x, deck - h - i, 0, 1);
  for (let x = px - 1; x < px + w + 3; x++) set(x, deck - h + 1, dayTone(0.6));
  const win = (x, ww, hh) => { for (let j = 0; j < hh; j++) for (let i = 0; i < ww; i++) set(x + i, deck - h + 3 + j, lamp ? 4 : dayTone(0.7), lamp ? 3 : 0); };
  win(px + 5, Math.round(5 * S), Math.max(2, Math.round(4 * S))); win(px + Math.round(12 * S) + 1, Math.round(4 * S), Math.max(2, Math.round(4 * S)));
  for (let y = deck - Math.round(8 * S); y < deck; y++) for (let x = px + w - Math.round(6 * S); x < px + w - Math.round(6 * S) + Math.max(2, 3 * S); x++) set(x, y, dayTone(0.9));
  for (let x = px - 3; x < px + 3; x += 2) for (let j = 1; j < 4 * S; j++) set(x, deck - j, wall(2.6)); for (let x = px - 3; x < px + 3; x++) set(x, deck - Math.round(4 * S), wall(3.2));
  if (lamp && night > 0.25) for (let j = 1; j < 9 * S; j++) for (let i = -j; i < w * 0.6 + j; i++) if (hash(i, j) > 0.55) add(px + 5 + i, py + j, 0.85 * (1 - j / (9 * S)) * night);
  // mât et drapeau de baignade rouge et jaune
  const mx = px - Math.round(5 * S), mt = deck - h - Math.round(17 * S); for (let y = mt; y < py; y++) set(mx, y, dayTone(0.5));
  const fw = Math.round(12 * S), fh = Math.max(4, Math.round(8 * S)); for (let i = 1; i <= fw; i++) for (let j = 0; j < fh; j++) set(mx - i, mt + j + Math.round(Math.sin(i / (2.2 * S)) * 0.9 * S), 0, j < fh / 2 ? 1 : 2);

  } else {
    // parasols et serviettes
    const shade = (u, v, k, a) => { const x = W * u, y = hz + depth * v, r = k * S; for (let i = -r; i < r; i++) for (let j = 0; j < 2 * S; j++) add(x + i + r * 0.4, y + j, -0.9); for (let j = 0; j < r * 1.5; j++) set(x, y - j, wall(3)); for (let q = -r; q <= r; q++) { const h = Math.sqrt(1 - (q / r) ** 2) * r * 0.7; for (let j = 0; j < h; j++) set(x + q, y - r * 1.4 - j, wall(3.9), Math.floor((q / r + 1) * 2.5) % 2 ? 0 : a); } for (let j = 0; j < 3 * S; j++) for (let q = 0; q < r * 1.3; q++) set(x + r * 0.9 + q + j, y - j, wall(3.8), Math.floor(q / (2 * S)) % 2 ? a : 0); };
    if (!wet && night < 0.5 && sky !== "snow" && sky !== "fog") [[0.72, 0.36, 8, 2], [0.62, 0.55, 10, 1], [0.8, 0.66, 13, 1], [0.5, 0.86, 12, 2]].forEach(a => shade(...a));
  }
  // 5. planches de surf plantées dans le sable
  const board = (cx, foot, L, seed) => { for (let i = 0; i < L; i++) { const u = i / L, half = Math.sin(Math.PI * clamp(u * 0.86 + 0.12)) ** 0.7 * L * 0.125, mid = cx + i * 0.1; for (let q = -half; q <= half; q++) set(mid + q, foot - i, wall(q > half * 0.45 ? 2.9 : 3.95), Math.abs(q) < 0.6 || (seed && u > 0.62 && u < 0.76) ? 1 : 0); set(mid - half - 0.5, foot - i, dayTone(0.7)); set(mid + half + 0.5, foot - i, dayTone(0.7)); } for (let i = 0; i < L * 0.55; i++) for (let q = 0; q < 3; q++) add(cx + 2 + i, foot + 1 + q - i * 0.05, -0.8); };
  if (!sea) board(W * 0.5, hz + depth * 0.82, 27 * S, 0);
  if (!sea) board(W * 0.5 + 10 * S, hz + depth * 0.86, 24 * S, 1);

  // 6. surfeur sur la deuxième vague, voilier au large, goélands
  if (!wet && night < 0.6 && sky !== "snow" && sky !== "fog") {
    const d = depth * 0.34, ux = VX + (shoreAt(d) - 1.42) * d, uy = hz + d, q = Math.max(0.62, S * 0.95);
    for (const [a, b] of ["-5,1", "-4,1", "-3,1", "-2,1", "-1,1", "0,1", "1,1", "2,1", "3,1", "4,0", "-2,0", "2,0", "-1,-1", "2,-1", "0,-2", "1,-2", "0,-3", "1,-3", "0,-4", "1,-4", "-1,-5", "0,-5", "1,-5", "2,-5", "-2,-4", "-3,-4", "3,-4", "4,-5", "0,-7", "1,-7", "0,-6", "1,-6"].map(v => v.split(",").map(Number))) set(ux + a * q, uy + b * q, b === 1 ? 3.95 : 0.1);
    const bx = W * 0.36, by = hz; for (let i = 0; i < 9 * S; i++) for (let j = 0; j < (9 * S - i) * 0.5; j++) set(bx + 1 + j, by - 1 - i, 3.9); for (let i = -3; i < 6 * S; i++) set(bx + i, by, 0.4);
    const gull = (x, y, r, up) => { for (let i = 0; i <= r; i++) { const v = up ? -Math.sin((i / r) * 2.4) * r * 0.45 : (i / r) * r * 0.3 - Math.sin((i / r) * 3) * r * 0.3; set(x + i, y + v, 0.3); set(x - i, y + v, 0.3); } };
    [[0.27, 0.62, 4, 1], [0.32, 0.55, 3, 0], [0.37, 0.65, 3, 1], [0.43, 0.58, 2, 0]].forEach(([u, v, r, up]) => gull(W * u, hz * v, Math.max(2, r * S), up));
  }
  }
  // brume, posée sur l'horizon
  if (sky === "fog") for (let y = 0; y < rows; y++) for (let x = 0; x < W; x++) { const i = y * W + x, a = Math.exp(-Math.abs(y - hz) / (30 * S)) * (0.75 + 0.5 * fbm(x / (30 * S), y / (6 * S))), f = clamp(a + (y < hz ? 0.18 : 0.2)); const up = smooth(0.4, 0.95, y / hz); T[i] = lerp(T[i], lerp(1.3, 2.8, up), f * lerp(0.4, 0.86, up)); if (A[i] && BAYER[(y & 7) * 8 + (x & 7)] < f * 0.7) A[i] = 0; }
  // pluie, neige, sable au vent
  if (wet) { for (let i = 0; i < (W * floor) / (sky === "storm" ? 62 : 85); i++) { const fall = time * (150 + 60 * hash(i, 50)) * S, wide = W * 1.15, x = time ? (((hash(i, 51) * wide - fall * 0.36) % wide) + wide) % wide : hash(i, 51) * W * 1.15, y = time ? (hash(i, 52) * floor + fall) % floor : hash(i, 52) * floor, L = (4 + hash(i, 53) * 7) * Math.max(0.7, S); for (let j = 0; j < L; j++) set(x - j * 0.36, y + j, hash(i, 54) > 0.5 ? 3.6 : 2.9); }
    if (!places[place]) for (let i = 0; i < 46; i++) { const d = depth * (0.2 + 0.8 * hash(i, 61)), x = hash(i, 62) * W * 0.55, r = (2 + 5 * near(d)) * S; for (let a = 0; a < 6.28; a += 0.25) set(x + Math.cos(a) * r, hz + d + Math.sin(a) * r * 0.32, 3.1); } }
  if (sky === "snow") for (let i = 0; i < (W * floor) / 70; i++) { const b = hash(i, 57), x = time ? (hash(i, 55) * W + (Math.sin(time * 1.3 + i) - Math.sin(i)) * 4 * S + W) % W : hash(i, 55) * W, y = time ? (hash(i, 56) * floor + time * (16 + 22 * b) * S) % floor : hash(i, 56) * floor; set(x, y, 4); if (b > 0.6) { set(x + 1, y, 4); set(x, y + 1, 4); set(x + 1, y + 1, 4); } }
  if (sky === "wind") { if (!places[place]) for (let i = 0; i < 26; i++) { const y = hz + depth * (0.35 + 0.6 * hash(i, 58)), x = W * (0.42 + 0.5 * hash(i, 59)); for (let j = 0; j < 20 * S; j++) if (hash(j, i) > 0.3) set(x + j, y - Math.sin(j / 7) * 1.5, 3.95); } for (let i = 0; i < 6; i++) { const x = (hash(i, 63) * W * 0.8 + time * 60) % W, y = hz * (0.35 + 0.5 * hash(i, 64)); for (let j = 0; j < 30 * S; j++) set(x + j, y + Math.sin(j / 8) * 1.4, 3.5); } }

  // 7. premier plan sombre, qui se fond dans le bandeau
  function meadow(dense, tall) {
  const ground = x => floor - 3 * S - 9 * S * Math.pow(Math.abs(x / W - 0.46) * 2, 2.4) - noise(x / (7 * S), 71) * 3.5 * S;
  for (let x = 0; x < W; x++) for (let y = Math.max(0, Math.round(ground(x))); y < rows; y++) set(x, y, 0);
  for (let i = 0; i < W * 1.25 * dense; i++) { const x = hash(i, 72) * W, e = Math.pow(Math.abs(x / W - 0.46) * 2, 1.8), L = (3 + hash(i, 73) * 7 + e * tall * hash(i, 74)) * S, bend = (hash(i, 75) - 0.3) * gust * 1.1; blade(x, ground(x) + 1, L, bend, 0); if (hash(i, 76) > 0.9 && e > 0.25) for (let q = 0; q < 5 * S; q++) for (const o of [0, 1]) set(x + bend * L * 0.55 + o, ground(x) + 1 - L - q + 2, 0); }

  }
  if (places[place]) places.front[front](e); else meadow(1, 24);

  // impression : 5 encres, 3 accents
  const P = inksAt(Hn, sky), dim = 0.12 + night * 0.45 + (veiled ? 0.14 : 0) + low * 0.08, pal = [...P, mix(lab("d8402c"), P[1], dim), mix(lab("f6c445"), P[2], dim), lab("ffd05a"), ...[[1, "7d6a52"], [2, "bd9a66"], [3, "ecd3a0"]].map(([i, c]) => mix(P[i], lab(c), (1 - night) * (1 - low) * (sky === "snow" ? 0.1 : veiled ? 0.42 : 0.88))), ...[[1, "1f5136"], [2, "4c8f45"], [3, "a5c764"]].map(([i, c]) => mix(P[i], lab(c), Math.max(place === "stade" && lamp ? 0.62 : 0.12, (1 - night) * (1 - low * 0.75) * 0.85) * (sky === "snow" ? 0.35 : veiled && !(place === "stade" && lamp) ? 0.62 : 1)))].map(rgb), out = new Uint8Array(W * rows);
  for (let y = 0; y < rows; y++) for (let x = 0; x < W; x++) { const i = y * W + x; const v = Math.min(4, Math.floor(T[i] + BAYER[(y & 7) * 8 + (x & 7)])); out[i] = A[i] >= 4 ? (v > 0 && v < 4 ? (A[i] === 4 ? 7 : 10) + v : v) : A[i] ? 4 + A[i] : v; }
  return { W, H: rows, data: out, pal };
}
