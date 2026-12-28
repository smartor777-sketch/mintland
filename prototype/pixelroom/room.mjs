// Pixel Room scene renderer: room + window landscape + animated loop frames.
// Adapted for Mintland from Animated-Pixel-Wallpaper (MIT License):
//   https://github.com/NetWiis/Animated-Pixel-Wallpaper-
// Original: pixel-room-wallpaper/render_room_wallpaper.mjs
// Changes: no GLib/ARGV; pure function renderRoomFrame(); pixels returned
// in canvas RGBA order instead of Cairo BGRA.
import { render, lab, rgb, mix, nightOf } from "./engine/scene.mjs?v=2";
import { clamp, lerp, smooth, hash, noise, BAYER } from "./engine/base.mjs?v=2";

const W = 480, H = 270;
export const ROOM_W = W, ROOM_H = H;
// Coordonnées de la baie vitrée (x=30..252, y=22..162 -> 222x140 cells = 888x560 px écran)
const WIN_X = 30, WIN_Y = 22, WIN_W = 222, WIN_H = 140;

function buildRoomPalette(hour, sky) {
  const night = nightOf(hour);
  const veiled = ["cloudy", "rain", "storm", "snow", "fog"].includes(sky);
  const sunset = Math.max(0, 1 - Math.abs(hour - 6.2) / 1.8, 1 - Math.abs(hour - 19.6) / 1.8);

  // Palette INTÉRIEURE dédiée (ne lave jamais les meubles en bleu ciel le jour !) :
  // Encre 0 : anthracite profond (ombres, bandeaux, écrans OLED)
  // Encre 1 : gris-charbon mat (châssis écrans, tour PC, clavier, tapis)
  // Encre 2 : gris-taupe / ardoise douce (reliefs matériel, ombres mur)
  // Encre 3 : mur éclairé (beige-sable chaud et lumineux le jour, ambre au coucher, bleu nuit cosy le soir)
  // Encre 4 : ivoire lumineux (reflets vifs, pattes du chat, pages, tasse)
  const dayInks = ["101622", "232b3b", "586070", veiled ? "9aa3ad" : "cbbba6", "fff8ea"].map(lab);
  const duskInks = ["14101f", "2b2033", "684858", "cc7e62", "ffebd0"].map(lab);
  const nightInks = ["080d18", "141d30", "293957", "475d82", "f2e2ba"].map(lab);

  const base = dayInks.map((c, i) => {
    const withDusk = mix(c, duskInks[i], sunset * 0.85);
    return mix(withDusk, nightInks[i], night);
  });

  const dim = night * 0.38 + (veiled ? 0.10 : 0);
  const shade = (hex, targetIdx, k = dim) => mix(lab(hex), base[targetIdx], k);

  return [
    ...base, // 0..4 : structure chambre & matériel à fort contraste
    // 5..7 : Accent 1 (terre cuite / rouge chaud / rayures chat / pots) — 3 nuances !
    shade("822f27", 0),
    shade("c94e3b", 1),
    shade("ed7d5f", 2),
    // 8..10 : Accent 2 (roux doré du chat / laiton / jaune chaud) — 3 nuances !
    shade("9c5822", 0),
    shade("e09338", 1),
    shade("ffd36b", 2),
    // 11 : Accent 3 (LEDs lumineuses / ampoule lampe chaude)
    lab("ffe27a"),
    // 12..14 : Accent 4 (bois chêne naturel du bureau, cadre fenêtre, étagère) — 3 nuances riches !
    shade("543b28", 0),
    shade("8f6642", 1),
    shade("c99e6e", 2),
    // 15..17 : Accent 5 (plantes vertes : ombre feuille, vert franc, éclat soleil)
    shade("18422a", 0),
    shade("3b8044", 1),
    shade("8ac75e", 2),
    // 18..20 : Accent 6 (verre trempé & reflets tech bleu-acier dans la tour PC uniquement)
    shade("152438", 0, night * 0.25),
    shade("2b5680", 1, night * 0.25),
    shade("6bb4e6", 2, night * 0.20),
  ].map(rgb);
}

export function renderRoomFrame(place, sky, hour, loadMode, frameIdx, numFrames, roomMode = 0) {
  const u = numFrames > 1 ? frameIdx / numFrames : 0;
  const period = 4.0;
  const t = u * period;
  const arrive = numFrames > 1 && place === "gare" ? 0.5 + 0.5 * smooth(0, 0.5, u) : 1;

  const T = new Float32Array(W * H);
  const A = new Uint8Array(W * H);
  const FG = new Uint8Array(W * H); // 1 = objet intérieur devant la vitre (écran, plante, lampe...)
  let markFg = 0;
  // roomMode: 0=auto, 1=day, 2=sunset, 3=night, 4=rainy night
  let roomHour = hour;
  let roomSky = sky;
  if (roomMode === 1) { roomHour = 12; roomSky = "clear"; }
  else if (roomMode === 2) { roomHour = 19.6; roomSky = "partly"; }
  else if (roomMode === 3) { roomHour = 23; roomSky = "clear"; }
  else if (roomMode === 4) { roomHour = 22; roomSky = "rain"; }
  const night = nightOf(roomHour);
  const veiled = ["cloudy", "rain", "storm", "snow", "fog"].includes(roomSky);
  const wet = roomSky === "rain" || roomSky === "storm";
  const low = Math.max(0, 1 - Math.abs(roomHour - 6.2) / 2, 1 - Math.abs(roomHour - 19.8) / 2);
  const lampOn = night > 0.22 || wet || roomSky === "fog" || low > 0.45;

  const inside = (x, y) => x >= 0 && y >= 0 && x < W && y < H;
  const set = (x, y, tone, acc = 0) => {
    x = Math.round(x); y = Math.round(y);
    if (inside(x, y)) {
      const idx = y * W + x;
      T[idx] = clamp(tone, 0, 4);
      A[idx] = acc;
      if (markFg) FG[idx] = 1;
    }
  };
  const add = (x, y, dt) => {
    x = Math.round(x); y = Math.round(y);
    if (inside(x, y)) T[y * W + x] = clamp(T[y * W + x] + dt, 0, 4);
  };
  const box = (x0, y0, w, h, tone, acc = 0) => {
    for (let y = Math.round(y0); y < Math.round(y0 + h); y++)
      for (let x = Math.round(x0); x < Math.round(x0 + w); x++) set(x, y, tone, acc);
  };

  // 1. Mur de la chambre : crépi clair et chaleureux le jour (ton ~2.7..3.2 -> beige sable), tamisé la nuit
  for (let y = 0; y < 198; y++) {
    for (let x = 0; x < W; x++) {
      const stripe = (x % 16 === 0) ? -0.10 : 0;
      const tex = (noise(x / 20, y / 14) - 0.5) * 0.20;
      let tone = lerp(2.55, 3.05, y / 198) - night * 1.45 - (veiled ? 0.28 : 0) + stripe + tex;

      // Lumière naturelle entrant par la grande baie vitrée le jour
      const dxW = Math.max(0, WIN_X - x, x - (WIN_X + WIN_W));
      const dyW = Math.max(0, WIN_Y - y, y - (WIN_Y + WIN_H));
      const dWin = Math.hypot(dxW, dyW);
      if (dWin < 64 && night < 0.7) {
        tone += (1 - dWin / 64) * 0.42 * (1 - night);
      }

      // Ombre portée douce et arrondie derrière le grand écran externe et le PC portable
      if (night < 0.65) {
        const dSetup = Math.max(
          1 - Math.hypot((x - 246) / 84, (y - 142) / 52),
          1 - Math.hypot((x - 384) / 60, (y - 154) / 42)
        );
        if (dSetup > 0) tone -= smooth(0, 0.7, dSetup) * 0.52 * (1 - night);
      }

      // Halo doux de l'écran externe et du PC portable la nuit
      if (night > 0.35) {
        const dMon = Math.hypot((x - 305) / 115, (y - 146) / 56);
        if (dMon < 1.2) tone += (1.2 - dMon) * 0.75;
      }

      T[y * W + x] = clamp(tone, 0.22, 3.65);
    }
  }
  // Plinthe murale boisée basse (y = 188..193)
  box(0, 188, W, 1, 0.8);
  box(0, 189, W, 5, night > 0.5 ? 1.5 : 2.3, 4);

  // 2. Cadre architectural de la grande baie vitrée (x = 18..258, y = 20..172)
  box(WIN_X - 5, WIN_Y - 5, WIN_W + 10, WIN_H + 10, night > 0.5 ? 0.45 : 0.95);
  box(WIN_X - 3, WIN_Y - 3, WIN_W + 6, WIN_H + 6, night > 0.5 ? 1.15 : 2.15, 4);
  box(WIN_X - 1, WIN_Y - 1, WIN_W + 2, WIN_H + 2, 0.35);

  // 3. Intégration du VRAI paysage météo extérieur via scene.mjs !
  const outdoor = render({
    W: WIN_W,
    H: WIN_H + 12, // +12 pour que le bandeau d'herbe/silhouette soit juste au bord du rebord de fenêtre
    hz: 78,
    floor: WIN_H - 2,
    unit: 0.92,
    vx: 0.56,
    place,
    sky,
    hour,
    t,
    arrive,
  });

  // Tous les objets dessinés à partir d'ici passent DEVANT la vitre (profondeur 3D !)
  markFg = 1;

  // Étagère murale droite au-dessus des écrans (x = 278..458, y = 44..49)
  // Ombre sous l'étagère
  for (let x = 278; x < 458; x++) {
    add(x, 49, -0.45);
    add(x, 50, -0.25);
  }
  box(276, 44, 184, 5, night > 0.5 ? 1.35 : 2.35, 4);
  box(276, 44, 184, 1, night > 0.5 ? 1.9 : 3.0, 4);
  // Équerres sous l'étagère
  box(292, 49, 4, 6, 0.45);
  box(440, 49, 4, 6, 0.45);

  // Livres colorés sur l'étagère (x = 284..332)
  const books = [
    [284, 5, 19, 1], [289, 4, 17, 2], [293, 6, 20, 4],
    [299, 4, 18, 5], [303, 5, 19, 0], [308, 6, 21, 1], [314, 4, 16, 2],
  ];
  for (const [bx, bw, bh, bacc] of books) {
    box(bx, 44 - bh, bw, bh, night > 0.5 ? 1.5 : 2.5, bacc);
    box(bx + 1, 44 - bh + 3, Math.max(1, bw - 2), 2, 3.5);
  }
  // Livre incliné
  for (let i = 0; i < 16; i++) {
    box(319 + i * 0.35, 44 - 16 + i, 4, 1, night > 0.5 ? 1.6 : 2.6, 4);
  }

  // Petit cactus fleuri à gauche des livres + succulente entre les livres et l'horloge
  box(327, 36, 11, 8, 2.3, 1);
  box(326, 35, 13, 2, 2.8, 1);
  for (const [dx, dy, r] of [[-3, -3, 3.2], [3, -3, 3.2], [0, -6, 3.6]]) {
    for (let b = -r; b <= r; b++)
      for (let a = -r; a <= r; a++)
        if (Math.hypot(a, b) <= r) set(332 + dx + a, 35 + dy + b, 2.2 - b * 0.2, 5);
  }
  for (let j = 0; j < 14; j++) {
    set(330 + Math.sin(j * 0.6) * 1.3, 44 + j, 2.1, 5);
  }

  // Boîtier horloge numérique rétro sur l'étagère (x = 344..386, y = 27..44) — Cairo y dessinera l'heure HH:MM !
  box(344, 28, 42, 16, 0.4);
  box(345, 29, 40, 14, 0.85);
  box(346, 30, 38, 12, 0.3);

  // Petite bougie / lampe de sel chaude à gauche des livres (x = 278..283, y = 34..44)
  box(278, 36, 5, 8, lampOn ? 3.1 : 2.3, 1);
  if (lampOn) {
    const flick = (frameIdx % 3 === 0) ? 1 : 0;
    set(280, 34, 4.0, 3);
    set(280, 33 - flick, 3.8, 2);
  }

  // Guirlande lumineuse suspendue au mur au-dessus de l'étagère et de la fenêtre (s'allume la nuit / pluie)
  for (let x = 26; x <= 468; x += 2) {
    const seg = ((x - 26) % 74) / 74;
    const wireY = 9 + Math.sin(seg * Math.PI) * 9;
    set(x, wireY, 0.65);
    if ((x - 26) % 18 === 0) {
      if (lampOn) {
        set(x, wireY + 1, 4.0, 3);
        set(x, wireY + 2, 3.5, 2);
      } else {
        set(x, wireY + 1, 2.9, 2);
      }
    }
  }

  // Grande plante tombante luxuriante (pothos / lierre) à droite de l'étagère (x = 430..458)
  box(434, 31, 15, 13, 2.2, 1);
  box(432, 29, 19, 3, 2.7, 1);
  for (const [dx, dy, r] of [[-5, -3, 5], [4, -4, 5.5], [0, -8, 5.2], [7, -2, 4], [-2, -10, 4.2]]) {
    for (let b = -r; b <= r; b++)
      for (let a = -r; a <= r; a++)
        if (Math.hypot(a, b) <= r) set(441 + dx + a, 29 + dy + b, 2.15 - b * 0.16, 5);
  }
  // Longues lianes feuillues tombantes vers la tour PC
  for (const [vx, len] of [[432, 22], [437, 34], [443, 44], [449, 30], [455, 20]]) {
    for (let j = 0; j < len; j++) {
      const sway = Math.sin(u * Math.PI * 2 + vx * 0.2) * (j / 35) * 0.8;
      const lx = vx + Math.sin(j * 0.52 + vx) * 1.7 + sway;
      set(lx, 44 + j, 1.85 + (j % 3) * 0.35, 5);
      if (j % 3 === 0) {
        set(lx + 1, 44 + j, 2.7, 5);
        set(lx - 1, 44 + j + 1, 1.6, 5);
      }
    }
  }

  // Plante suspendue en macramé au plafond entre la baie vitrée et l'étagère (x = 257..273, y = 0..76)
  for (let y = 0; y < 18; y++) set(265, y, 1.8, 4);
  for (let i = 0; i < 8; i++) {
    set(265 - i * 0.7, 16 + i, 2.1, 4);
    set(265 + i * 0.7, 16 + i, 2.1, 4);
  }
  box(260, 23, 11, 9, 2.4, 1);
  box(259, 22, 13, 2, 2.8, 1);
  for (const [dx, dy, r] of [[-4, -2, 4.2], [4, -2, 4.2], [0, -5, 4.8], [-2, 1, 3.5], [3, 1, 3.5]]) {
    for (let b = -r; b <= r; b++)
      for (let a = -r; a <= r; a++)
        if (Math.hypot(a, b) <= r) set(265 + dx + a, 22 + dy + b, 2.2 - b * 0.16, 5);
  }
  for (const [vx, len] of [[259, 28], [263, 44], [267, 36], [271, 24]]) {
    for (let j = 0; j < len; j++) {
      const sway = Math.sin(u * Math.PI * 2 + j * 0.12) * (j / 36) * 0.9;
      const lx = vx + Math.sin(j * 0.48 + vx) * 1.5 + sway;
      set(lx, 31 + j, 1.9 + (j % 3) * 0.35, 5);
      if (j % 3 === 1) set(lx + 1, 31 + j, 2.75, 5);
    }
  }

  // Lierre grimpant le long du montant gauche du cadre de la baie vitrée (x = 23..30, y = 40..135)
  for (let y = 42; y < 138; y++) {
    const lx = 26 + Math.sin(y * 0.32) * 2.1;
    set(lx, y, 1.8, 5);
    if (y % 4 === 0) {
      box(lx - 2, y - 1, 3, 2, 2.35, 5);
      set(lx + 1, y, 2.8, 5);
    }
  }

  // Petit cadre / poster pixel-art au mur (x = 396..424, y = 18..40)
  box(396, 16, 28, 22, 0.5);
  box(398, 18, 24, 18, night > 0.5 ? 1.4 : 2.3);
  // Mini montagne/soleil dans le poster
  box(414, 21, 4, 4, 3.8, 2);
  for (let px = 399; px < 421; px++) {
    const mh = 7 - Math.abs(px - 408) * 0.65;
    if (mh > 0) box(px, 35 - mh, 1, mh + 1, 1.1, 5);
  }

  // Mini-étagère de collection pour les figurines Evangelion (au-dessus du PC portable, x = 330..430, y = 98..102)
  box(330, 98, 100, 4, night > 0.5 ? 1.35 : 2.55, 4);
  box(330, 102, 100, 1, 0.55);
  box(340, 103, 3, 4, 0.65);
  box(417, 103, 3, 4, 0.65);

  // 4. Grand Bureau en bois (y = 194..270) sur toute la largeur
  // Rebord de la baie vitrée (x = 14..262, y = 166..171)
  box(WIN_X - 8, WIN_Y + WIN_H, WIN_W + 16, 4, night > 0.5 ? 1.45 : 2.65, 4);
  box(WIN_X - 8, WIN_Y + WIN_H + 4, WIN_W + 16, 2, 0.55);
  if (sky === "snow") {
    // Petit cordon de neige dehors juste contre la vitre !
    for (let x = WIN_X; x < WIN_X + WIN_W; x++) {
      const sh = 2 + Math.round(noise(x / 7, 3) * 2.5);
      box(x, WIN_Y + WIN_H - sh, 1, sh, 3.9);
    }
  }

  // Surface du bureau (y = 194..224) + tranche avant (y = 224..231) + dessous sombre (y = 231..270)
  for (let y = 194; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (y < 224) {
        const v = (y - 194) / 30;
        const grain = (noise(x / 16, y / 2.5) - 0.5) * 0.28;
        let tone = lerp(1.95, 2.55, v) - night * 0.72 + grain;
        set(x, y, clamp(tone, 0.45, 3.6), 4);
      } else if (y < 230) {
        set(x, y, clamp(1.35 - night * 0.55 - (y - 224) * 0.12, 0.25, 2.5), 4);
      } else {
        // Ombre profonde sous le bureau se fondant en encre 0
        const v = (y - 230) / (H - 230);
        set(x, y, lerp(0.45, 0.0, smooth(0.0, 0.45, v)), 0);
      }
    }
  }

  // 5. Lampe d'architecte articulée à l'extrême gauche, HORS de la vitre (x = 4..27, y = 136..196)
  if (lampOn) {
    for (let y = 152; y < 224; y++) {
      const dy = y - 150;
      const center = 26 + dy * 0.42;
      const halfW = 8 + dy * 0.72;
      for (let x = Math.floor(center - halfW); x <= Math.ceil(center + halfW); x++) {
        if (x < 0 || x >= W) continue;
        const dist = Math.abs(x - center) / halfW;
        const boost = (1 - dist ** 1.6) * (1 - dy / 85) * (night > 0.3 ? 1.55 : 0.85);
        if (boost > 0.05) add(x, y, boost);
      }
    }
  }
  box(8, 194, 15, 4, 0.55);
  for (let i = 0; i < 24; i++) set(13 - i * 0.2, 194 - i, 0.75);
  for (let i = 0; i < 20; i++) set(8 + i * 0.65, 170 - i * 0.9, 0.85);
  set(8, 170, 2.6, 2);
  for (let j = 0; j < 8; j++) {
    box(17 + j * 0.3, 148 + j, 5 + j * 0.9, 2, 0.7, 1);
  }
  if (lampOn) {
    box(19, 155, 8, 2, 4.0, 3);
  }

  // Grande Monstera luxuriante à gauche sur le bureau (x = 28..56, y = 162..203)
  box(37, 189, 14, 13, 2.35, 4);
  box(36, 187, 16, 3, 2.8, 4);
  const drawLeaf = (cx, cy, rx, ry, ang, toneBase) => {
    const ca = Math.cos(ang), sa = Math.sin(ang);
    const maxR = Math.max(rx, ry) + 2;
    for (let dy = -maxR; dy <= maxR; dy++) {
      for (let dx = -maxR; dx <= maxR; dx++) {
        const lx = (dx * ca + dy * sa) / rx;
        const ly = (-dx * sa + dy * ca) / ry;
        const d = Math.hypot(lx, ly);
        // Découpes caractéristiques de feuille de Monstera
        const notch = Math.abs(Math.sin(ly * 5.5)) < 0.22 && Math.abs(lx) > 0.38;
        if (d <= 1.0 && !notch) {
          set(cx + dx, cy + dy, toneBase - ly * 0.45 + (Math.abs(lx) < 0.12 ? 0.5 : 0), 5);
        }
      }
    }
  };
  // Tiges de la Monstera
  for (const [tx, ty] of [[33, 173], [44, 167], [53, 174], [36, 180], [51, 181]]) {
    for (let k = 0; k <= 12; k++) {
      set(lerp(44, tx, k / 12), lerp(187, ty, k / 12), 1.5, 5);
    }
  }
  drawLeaf(33, 172, 7.5, 5.0, -0.55, 2.25);
  drawLeaf(44, 166, 8.0, 5.5, 0.05, 2.55);
  drawLeaf(53, 173, 7.5, 4.8, 0.55, 2.35);
  drawLeaf(35, 180, 6.5, 4.2, -0.8, 1.95);
  drawLeaf(52, 181, 6.2, 4.0, 0.75, 2.05);

  // Plante buissonnante en pot terre cuite près de la fenêtre (x = 60..76, y = 176..198)
  box(62, 186, 12, 11, 2.2, 1);
  box(61, 184, 14, 3, 2.6, 1);
  for (const [dx, dy, r] of [[-4, -5, 5], [4, -6, 5.5], [0, -10, 5.2], [-2, -2, 4], [3, -2, 4]]) {
    for (let b = -r; b <= r; b++)
      for (let a = -r; a <= r; a++)
        if (Math.hypot(a, b) <= r) set(68 + dx + a, 184 + dy + b, 2.1 - b * 0.16, 5);
  }

  // Petit cactus fleuri entre le routeur Wi-Fi et la tasse de café (x = 120..129, y = 183..198)
  box(121, 191, 8, 7, 2.3, 1);
  box(120, 190, 10, 2, 2.7, 1);
  box(123, 182, 4, 8, 2.3, 5);
  set(124, 181, 2.5, 5); set(125, 181, 2.5, 5);
  // Petits bras du cactus + fleur rouge au sommet
  box(120, 185, 3, 2, 2.1, 5); box(120, 183, 2, 3, 2.3, 5);
  box(127, 186, 3, 2, 2.1, 5); box(128, 184, 2, 3, 2.3, 5);
  set(124, 180, 3.6, 1); set(125, 180, 3.8, 2);

  // Sansevieria (langue de belle-mère) + petite plante Pilea à droite du PC portable (x = 448..478, y = 152..198)
  box(462, 184, 12, 13, 2.1, 1);
  box(461, 182, 14, 3, 2.5, 1);
  for (const [bx, hLeaf, tilt] of [[463, 24, -0.14], [467, 31, -0.02], [470, 27, 0.08], [473, 21, 0.16], [465, 18, -0.05]]) {
    for (let j = 0; j < hLeaf; j++) {
      const wL = Math.max(1, Math.round(2.5 * Math.sin(Math.PI * (j / hLeaf) * 0.85 + 0.15)));
      const cxL = bx + j * tilt;
      for (let q = 0; q < wL; q++) {
        set(cxL + q, 182 - j, q === 0 ? 2.85 : 1.95, 5);
      }
    }
  }
  // Petit pot rond en céramique claire juste devant (x = 447..457, y = 186..199)
  box(448, 191, 9, 8, 3.1, 4);
  box(447, 190, 11, 2, 3.5, 4);
  for (const [dx, dy, r] of [[-3, -4, 3.2], [3, -5, 3.4], [0, -8, 3.5]]) {
    for (let b = -r; b <= r; b++)
      for (let a = -r; a <= r; a++)
        if (Math.hypot(a, b) <= r) set(452 + dx + a, 190 + dy + b, 2.35 - b * 0.15, 5);
  }

  // Routeur Wi-Fi (x = 86..120, y = 188..198) + antennes + ondes animées
  box(88, 190, 30, 8, 0.55);
  box(90, 191, 26, 2, 1.35);
  for (let i = 0; i < 13; i++) {
    set(92 - i * 0.15, 190 - i, 0.65);
    set(114 + i * 0.15, 190 - i, 0.65);
  }
  const blink = frameIdx % 2 === 0;
  set(94, 195, 4, 5);
  if (blink) set(99, 195, 4, 3);
  set(104, 195, 4, 2);
  if ((frameIdx + 1) % 3 !== 0) set(109, 195, 4, 5);
  const wavePhase = frameIdx % 4;
  for (let r = 4 + wavePhase * 2; r <= 12; r += 5) {
    for (let a = -0.75; a <= 0.75; a += 0.2) {
      set(103 + Math.sin(a) * r, 177 - Math.cos(a) * r * 0.65, 3.7, 3);
    }
  }

  // Câble HDMI / USB-C reliant le PC portable au grand second écran externe
  for (let x = 250; x <= 333; x++) {
    const cyCable = 191 + Math.sin(((x - 250) / 83) * Math.PI) * 3.2;
    set(x, cyCable, 0.45);
    set(x, cyCable + 1, 0.2);
  }
  box(329, 189, 5, 3, 1.35); // connecteur USB-C branché sur le flanc gauche du portable

  // 6. Grand Second Écran Externe au centre — STATS CPU / RAM / SSD (x = 170..320, y = 98..182)
  box(188, 196, 116, 4, 0.35); // ombre socle
  box(240, 180, 12, 15, 0.85); // pied
  box(220, 194, 52, 4, 1.45);  // base
  box(170, 98, 150, 82, 0.15); // contour noir net
  box(171, 99, 148, 80, 1.15); // chanfrein anthracite
  box(173, 101, 144, 76, 0.25);
  // Dalle OLED noire unie de l'écran externe (x = 175..315, y = 109..175 -> 560x264 px écran)
  box(175, 109, 140, 66, 0.0);
  // Barre de titre écran externe (y = 103..109)
  box(175, 103, 140, 6, 1.35);
  set(178, 106, 3.2, 1); set(182, 106, 3.2, 2); set(186, 106, 3.2, 5);
  set(311, 177, 4, 5); // LED power écran externe

  // 7. PC PORTABLE OUVERT À DROITE (x = 326..444, y = 118..201) — remplace l'unité centrale !
  const hotCpu = loadMode === "hot";
  for (let x = 325; x <= 445; x++) {
    set(x, 201, 0.32);
    set(x, 202, 0.45);
  }
  // Écran ouvert du PC portable (x = 334..436, y = 118..182)
  box(334, 118, 102, 64, 0.15); // contour capot fin
  box(335, 119, 100, 62, 1.15); // cadre alu/anthracite
  box(337, 121, 96, 58, 0.25);
  // Webcam + voyant discret en haut de l'écran du portable
  set(385, 120, 0.15);
  set(387, 120, 2.8, 5);
  // Dalle OLED noire unie du PC portable (x = 338..432, y = 128..177 -> 376x196 px écran !)
  box(338, 128, 94, 49, 0.0);
  // Barre de titre sur l'écran du portable (y = 122..128)
  box(338, 122, 94, 6, 1.35);
  set(341, 125, 3.2, 1); set(345, 125, 3.2, 2); set(349, 125, 3.2, 5);

  // Charnière centrale du portable (x = 342..428, y = 181..183)
  box(342, 181, 86, 2, 0.2);

  // Base clavier inclinée en perspective trapézoïdale (y = 183..198, s'élargissant de 334..436 vers 326..444)
  for (let dy = 0; dy < 15; dy++) {
    const v = dy / 14;
    const xL = Math.round(lerp(334, 326, v));
    const xR = Math.round(lerp(436, 444, v));
    for (let x = xL; x <= xR; x++) {
      const edge = (x === xL || x === xR);
      set(x, 183 + dy, edge ? 0.45 : lerp(1.55, 2.05, v));
    }
  }
  // Clavier chiclet rétroéclairé intégré au PC portable (y = 185..191)
  for (let ky = 185; ky <= 191; ky += 2) {
    const v = (ky - 183) / 14;
    const kL = Math.round(lerp(339, 333, v));
    const kR = Math.round(lerp(431, 437, v));
    box(kL, ky, kR - kL, 1, 0.35);
    for (let kx = kL + 1; kx < kR - 1; kx += 3) {
      const hotKey = hotCpu && (kx % 6 === 0);
      set(kx, ky, 2.9, hotKey ? 1 : ((kx + ky) % 12 === 0 ? 3 : 0));
    }
  }
  // Pavé tactile (trackpad) centré à l'avant du portable (x = 372..398, y = 193..196)
  for (let ty = 193; ty <= 196; ty++) {
    for (let tx = 372; tx <= 398; tx++) {
      const border = ty === 193 || ty === 196 || tx === 372 || tx === 398;
      set(tx, ty, border ? 1.05 : 1.55);
    }
  }
  // Tranche avant aluminium du PC portable + encoche d'ouverture + LED de charge/activité (y = 198..200)
  box(326, 198, 118, 2, 1.15);
  box(326, 200, 118, 1, 0.25);
  box(378, 198, 14, 1, 0.55); // encoche pouce centrale
  set(438, 199, 4.0, 5); // LED verte batterie/secteur sur la tranche avant
  if (frameIdx % 3 !== 0) set(435, 199, 4.0, 3); // LED activité SSD

  // 9. Tapis de bureau + Clavier mécanique externe + Souris + Tasse de café fumante
  // Tapis de bureau ajusté devant le grand écran externe (x = 166..318, y = 202..219)
  box(166, 202, 152, 17, 0.48);
  box(167, 203, 150, 15, 0.72);
  // Clavier mécanique (x = 180..272, y = 204..215)
  box(180, 204, 92, 11, 1.25);
  for (let ky = 206; ky <= 212; ky += 2) {
    for (let kx = 183; kx < 269; kx += 3) {
      set(kx, ky, 3.3, ((kx + ky) % 11 === 0) ? 3 : 0);
    }
  }
  box(208, 212, 28, 1, 3.4);
  // Souris sans fil (x = 292..304, y = 206..214)
  box(292, 206, 12, 8, 1.45);
  box(293, 207, 10, 6, 2.2);
  set(297, 208, 3.8, 3);

  // Tasse de café rouge fumante (x = 132..145, y = 197..210)
  box(133, 199, 11, 11, 3.5);
  box(134, 200, 9, 9, 3.0, 1);
  box(144, 201, 3, 6, 3.2);
  for (let s = 0; s < 8; s++) {
    const sxw = 138 + Math.sin(u * Math.PI * 2 + s * 0.85) * 2.0;
    set(sxw, 197 - s * 1.8, 3.4 - s * 0.32);
  }

  // 10. PETIT CHAT ROUX / CRÈME ENDORMI EN BOULE SUR LE BUREAU (x = 336..374, y = 204..219)
  // Blotti au chaud juste devant le PC portable et à côté du tapis de souris !
  {
    const cx = 354, cy = 213;
    // Respiration douce : le dos du chat se soulève d'1 pixel au fil de la boucle
    const breath = Math.sin(u * Math.PI * 2) > 0.15 ? 0.65 : 0.0;
    // Ombre douce sous le chat
    for (let y = -3; y <= 5; y++) {
      for (let x = -17; x <= 17; x++) {
        if (Math.hypot(x / 17, y / 4.2) <= 1.0) set(cx + x, cy + 2 + y, 0.42);
      }
    }
    // Petit coussin / coin douillet bordeaux-ocre sous le chat
    for (let y = -2; y <= 4; y++) {
      for (let x = -16; x <= 16; x++) {
        if (Math.hypot(x / 16, y / 3.8) <= 1.0) set(cx + x, cy + 1 + y, 1.65, 1);
      }
    }
    // Corps roulé en boule (pelage roux doré + rayures tigrées + ventre crème)
    const ryBody = 7.4 + breath;
    for (let dy = -Math.ceil(ryBody); dy <= 3; dy++) {
      for (let dx = -12; dx <= 13; dx++) {
        const d = Math.hypot(dx / 12.2, dy / ryBody);
        if (d <= 1.0) {
          const stripe = dy < -1 && Math.abs(((dx + 14) % 4) - 1) < 1.1 && dx > -4;
          const belly = dy >= 1 && dx > -6 && dx < 8;
          const furTone = belly ? 3.75 : stripe ? 1.85 : 3.05 - (dy / ryBody) * 0.45;
          set(cx + dx, cy + dy, furTone, belly ? 0 : stripe ? 1 : 2);
        }
      }
    }
    // Tête posée sur ses pattes avant à gauche (hx = cx - 9, hy = cy - 2)
    const hx = cx - 9, hy = cy - 2;
    for (let dy = -6; dy <= 4; dy++) {
      for (let dx = -6; dx <= 6; dx++) {
        if (Math.hypot(dx / 6.2, dy / 5.2) <= 1.0) {
          const cheek = dy >= 1 && Math.abs(dx) <= 4;
          set(hx + dx, hy + dy, cheek ? 3.75 : 3.15 - dy * 0.12, cheek ? 0 : 2);
        }
      }
    }
    // Deux petites oreilles pointues (avec léger frémissement d'oreille sur une trame !)
    const earTwitch = (frameIdx === 5) ? 1 : 0;
    for (let h = 0; h < 5; h++) {
      for (let w = 0; w < 4 - h * 0.7; w++) {
        // Oreille gauche
        set(hx - 5 + w, hy - 5 - h + earTwitch, 2.8, 2);
        // Oreille droite
        set(hx + 2 + w, hy - 5 - h, 2.9, 2);
      }
    }
    // Intérieur rose des oreilles
    set(hx - 4, hy - 6 + earTwitch, 3.1, 1);
    set(hx + 3, hy - 6, 3.1, 1);

    // Yeux fermés paisibles + petit museau rose + petites pattes blanches devant
    set(hx - 4, hy, 0.45); set(hx - 3, hy + 1, 0.45);
    set(hx + 1, hy, 0.45); set(hx + 2, hy + 1, 0.45);
    set(hx - 1, hy + 2, 2.8, 1); // petit nez rose
    // Petites pattes avant crème posées sur le bureau
    box(hx - 5, cy + 2, 4, 2, 3.85);
    box(hx + 1, cy + 2, 4, 2, 3.85);

    // Queue touffue enroulée à droite avec le bout crème qui remue doucement
    const tailTip = Math.sin(u * Math.PI * 2) > 0.5 ? -1 : 0;
    for (let i = 0; i <= 14; i++) {
      const a = 0.15 + (i / 14) * 2.1;
      const tx = cx + 8 + Math.cos(a) * 6.5;
      const ty = cy + 1 + Math.sin(a) * 2.8 + (i > 10 ? tailTip : 0);
      const isTip = i >= 11;
      box(tx, ty, 2.4, 2.2, isTip ? 3.85 : 2.75, isTip ? 0 : 2);
    }

    // Petits « z Z » de sommeil qui flottent doucement au-dessus du chat (avec fin contour sombre pour être visibles même sur mur clair le jour)
    const drawTinyZ = (zx, zy, big, alphaTone) => {
      const pts = [];
      if (big) {
        for (let k = 0; k < 4; k++) pts.push([zx + k, zy], [zx + 3 - k, zy + k], [zx + k, zy + 3]);
      } else {
        for (let k = 0; k < 3; k++) pts.push([zx + k, zy], [zx + 2 - k, zy + k], [zx + k, zy + 2]);
      }
      for (const [px, py] of pts) {
        for (const [ox, oy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) set(px + ox, py + oy, 0.35);
      }
      for (const [px, py] of pts) set(px, py, alphaTone);
    };
    const zPhase1 = (u + 0.0) % 1.0;
    const zPhase2 = (u + 0.5) % 1.0;
    drawTinyZ(Math.round(hx - 2 + Math.sin(zPhase1 * 6.28) * 1.5), Math.round(hy - 11 - zPhase1 * 9), zPhase1 > 0.45, 3.8 - zPhase1 * 1.2);
    drawTinyZ(Math.round(hx + 3 + Math.cos(zPhase2 * 6.28) * 1.5), Math.round(hy - 11 - zPhase2 * 9), zPhase2 > 0.45, 3.8 - zPhase2 * 1.2);
  }

  // Palette de la chambre + tramage Bayer 8x8, puis incrustation directe des pixels exacts de scene.mjs dans la baie vitrée !
  const roomPal = buildRoomPalette(roomHour, roomSky);
  const rgbaBuf = new Uint8Array(W * H * 4);

  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const o = (y * W + x) * 4;
      const idx = y * W + x;
      if (!FG[idx] && x >= WIN_X && x < WIN_X + WIN_W && y >= WIN_Y && y < WIN_Y + WIN_H) {
        // Pixel venant directement de scene.mjs (paysage météo extérieur authentique !)
        const wx = x - WIN_X;
        const wy = y - WIN_Y;
        const c = outdoor.pal[outdoor.data[wy * WIN_W + wx]];
        rgbaBuf[o] = c[0];     // R
        rgbaBuf[o + 1] = c[1]; // G
        rgbaBuf[o + 2] = c[2]; // B
        rgbaBuf[o + 3] = 255;  // A
      } else {
        const i = y * W + x;
        const v = Math.min(4, Math.floor(T[i] + BAYER[(y & 7) * 8 + (x & 7)]));
        const acc = A[i];
        // Mapping des 6 accents riches (chacun sur 3 nuances sauf accent 3 LED pure = index 11) :
        // 0..4 = base | 5..7 = acc 1 rouge/terre cuite | 8..10 = acc 2 roux/or | 11 = acc 3 LED |
        // 12..14 = acc 4 bois | 15..17 = acc 5 plantes | 18..20 = acc 6 verre/tech
        let palIdx = v;
        if (acc === 3) {
          palIdx = 11;
        } else if (acc > 0) {
          if (v === 0) palIdx = 0;
          else if (v === 4) palIdx = 4;
          else {
            const baseMap = { 1: 4, 2: 7, 4: 11, 5: 14, 6: 17 };
            palIdx = (baseMap[acc] || 0) + v;
          }
        }
        const c = roomPal[palIdx];
        rgbaBuf[o] = c[0];     // R
        rgbaBuf[o + 1] = c[1]; // G
        rgbaBuf[o + 2] = c[2]; // B
        rgbaBuf[o + 3] = 255;  // A
      }
    }
  }

  // Effets vitre : gouttes de pluie animées ou poussières dorées au soleil
  const putRaw = (px, py, c) => {
    px = Math.round(px); py = Math.round(py);
    if (px < WIN_X || px >= WIN_X + WIN_W || py < WIN_Y || py >= WIN_Y + WIN_H) return;
    if (FG[py * W + px]) return;
    const o = (py * W + px) * 4;
    rgbaBuf[o] = c[0]; rgbaBuf[o + 1] = c[1]; rgbaBuf[o + 2] = c[2]; rgbaBuf[o + 3] = 255;
  };
  if (wet) {
    const dropCol = [225, 240, 255];
    for (let i = 0; i < 16; i++) {
      const dx = WIN_X + 8 + ((hash(i, 71) * (WIN_W - 16)) | 0);
      const dy = WIN_Y + (((hash(i, 72) * WIN_H + u * WIN_H * (0.8 + hash(i, 73))) % WIN_H) | 0);
      putRaw(dx, dy, dropCol);
      putRaw(dx, dy - 1, [195, 218, 240]);
    }
  } else if (sky === "clear" && night < 0.25) {
    const moteCol = [255, 246, 206];
    for (let i = 0; i < 12; i++) {
      const mx = WIN_X + 12 + hash(i, 81) * (WIN_W - 24) + Math.sin(u * Math.PI * 2 + i) * 3;
      const my = WIN_Y + 12 + hash(i, 82) * (WIN_H - 28) + Math.cos(u * Math.PI * 2 + i * 1.3) * 2;
      putRaw(mx, my, moteCol);
    }
  }

  // Figurines Evangelion détaillées (Eva-02, Eva-01, Eva-00) posées sur la mini-étagère (y = 98)
  const shadeEva = (hex, glow = false) => {
    const base = [0, 2, 4].map(i => parseInt(hex.slice(i + 1, i + 3), 16));
    if (glow) return base;
    const f = 1 - night * 0.40 - (veiled ? 0.08 : 0);
    return base.map((v, i) => Math.round(clamp(v * f + roomPal[0][i] * (1 - f) * 0.32, 0, 255)));
  };
  const drawSprite = (rows, pal, cx, bottomY) => {
    const x0 = Math.round(cx - rows[0].length / 2);
    const y0 = bottomY - rows.length;
    for (let r = 0; r < rows.length; r++) {
      const line = rows[r];
      for (let c = 0; c < line.length; c++) {
        const ch = line[c];
        if (ch === "." || ch === " ") continue;
        const col = pal[ch];
        if (!col) continue;
        const px = x0 + c, py = y0 + r;
        if (px < 0 || px >= W || py < 0 || py >= H) continue;
        const o = (py * W + px) * 4;
        rgbaBuf[o] = col[0]; rgbaBuf[o + 1] = col[1]; rgbaBuf[o + 2] = col[2]; rgbaBuf[o + 3] = 255;
      }
    }
  };

  // Eva-02 (24x33) — rouge carmin, pylônes blancs/orange, 4 yeux verts, armure musclée
  const eva02Pal = {
    k: shadeEva("#181318"), // contour sombre
    R: shadeEva("#ff5c47"), // rouge éclairé
    r: shadeEva("#d92f26"), // rouge franc
    d: shadeEva("#8c1b18"), // rouge ombre
    o: shadeEva("#f5a028"), // orange
    w: shadeEva("#f0e8da"), // blanc cassé
    s: shadeEva("#46424c"), // articulation gris foncé
    g: shadeEva("#7aff52", true), // 4 yeux verts
    b: shadeEva("#26222c"), // socle
  };
  const eva02 = [
    ".kk..................kk.",
    "kRwk................kwRk",
    "kRrk......kkkk......krRk",
    "krok....kkrRRrkk....kork",
    "krRk...krgRrrRgrk...kRrk",
    "krok...kdgRrrRgdK...kork",
    "kdrk...krRooooRrk...kdrk",
    "kdrk...kdrRwwRrdK...kdrk",
    "kdrkk...kdrRRrdk...kkdrk",
    "kRrrk..kkksssskkk..krrRk",
    "kRrRkkkkwwRRRRwwkkkkrRRk",
    "kRrrkRrrRRRRRRRRrrRkrRrk",
    "kdrkRrokrrwwwwrrkorRkdrk",
    "kdrkdrk.drRrrRrd.krdkdrk",
    ".kkkdrk.kdrrrrdk.krdkkk.",
    "...kdrk..kssssk..krdk...",
    "...ksrk..krrrrk..krsk...",
    "...krrk..kRrrRk..krrk...",
    "...kdrk..kdoook..krdk...",
    "...kskk..kdrRdk..kksk...",
    ".........kssssk.........",
    "........krrRRrrk........",
    ".......krrRrrRrrk.......",
    ".......kdrk..krdk.......",
    ".......krrk..krrk.......",
    ".......kRrk..krRk.......",
    "......kdook..koodk......",
    "......krrrk..krrrk......",
    "......kdrdk..kdrdk......",
    "......krrrk..krrrk......",
    ".....krRork..kroRrk.....",
    "...kbbbbbbbbbbbbbbbbk...",
    "...kkkkkkkkkkkkkkkkkk...",
  ].map(line => line.replace(/K/g, "k"));

  // Eva-01 (26x36) — violet profond/clair, corne frontale, pylônes vert néon, œil doré, posture héroïque
  const eva01Pal = {
    k: shadeEva("#14101a"), // contour
    P: shadeEva("#a366e0"), // violet éclairé
    p: shadeEva("#6f35ab"), // violet franc
    d: shadeEva("#411e69"), // violet ombre
    g: shadeEva("#7ef54c", true), // vert néon signature
    G: shadeEva("#46a832"), // vert ombre
    y: shadeEva("#ffe04a", true), // œil doré
    s: shadeEva("#3c3945"), // articulations
    w: shadeEva("#dfd8eb"), // blanc dents/détails
    b: shadeEva("#231e2c"), // socle
  };
  const eva01 = [
    ".............g............",
    ".kk.........kgk........kk.",
    "kPgk........kPk.......kgPk",
    "kPgk.......kPPk.......kgPk",
    "kpgk......kPggPk......kgpk",
    "kpgk.....kPyPPyPk.....kgpk",
    "kdgk.....kPppppPk.....kgdk",
    "kdgk.....kdppppdk.....kgdk",
    "kdpk......kPwwPk......kpdk",
    "kdpkk.....kppppk.....kkpdk",
    "kPPpk..kkkksssskkkk..kpPPk",
    "kPpgkkkkggPPPPPPggkkkkgpPk",
    "kPppkPppPPggPPggPPppPkppPk",
    "kdpkPpgkppPPPPPPppkgpPkpdk",
    "kdpkdpk.dppggggppd.kpdkpdk",
    ".kkkdpk.kdppppppdk.kpdkkk.",
    "...kdpk..kdGggGdk..kpdk...",
    "...kspk..kksssskk..kpsk...",
    "...kppk..kPppppPk..kppk...",
    "...kdpk..kdgGGgdk..kpdk...",
    "...kskk..kdppppdk..kksk...",
    ".........kssssssk.........",
    "........kppPPPPppk........",
    ".......kppPppppPppk.......",
    ".......kdpk....kpdk.......",
    ".......kppk....kppk.......",
    ".......kggk....kggk.......",
    "......kdPPk....kPPdk......",
    "......kpppk....kpppk......",
    "......kdpdk....kdpdk......",
    "......kpppk....kpppk......",
    "......kdgpk....kpgdk......",
    ".....kpPggk....kggPpk.....",
    "....kbbbbbbbbbbbbbbbbk....",
    "....kkkkkkkkkkkkkkkkkk....",
  ];

  // Eva-00 (24x32) — bleu cobalt/ciel, plaques blanches, casque lisse + mono-œil rouge
  const eva00Pal = {
    k: shadeEva("#121721"), // contour
    B: shadeEva("#74b3ff"), // bleu éclairé
    b: shadeEva("#3973bd"), // bleu franc
    d: shadeEva("#204170"), // bleu ombre
    w: shadeEva("#f2ece0"), // blanc ivoire
    W: shadeEva("#cfc6b4"), // blanc ombre
    s: shadeEva("#3e4552"), // articulations
    r: shadeEva("#ff4238", true), // mono-œil rouge
    p: shadeEva("#20242e"), // socle
  };
  const eva00 = [
    ".kk..................kk.",
    "kBwk......kkkk......kwBk",
    "kBbk....kkBBBBkk....kbBk",
    "kBwk...kBbwrrwbBk...kwBk",
    "kbbk...kBbwBBwbBk...kbbk",
    "kdbk...kdbWWWWbdk...kbdk",
    "kdbk....kdbbbbdK....kbdk",
    "kdbkk...kdwBBwdk...kkbdk",
    "kBbbk..kkksssskkk..kbbBk",
    "kBbBkkkkwwBBBBwwkkkkbBBk",
    "kBbbkBbbBBBBBBBBbbBkbBbk",
    "kdbkBbwkbbwwwwbbkwbBkdbk",
    "kdbkdbk.dbbWWbbd.kbdkbdk",
    ".kkkdbk.kdbbbbdK.kbdkkk.",
    "...kdbk..kssssk..kbdk...",
    "...ksbk..kbbbbk..kbsk...",
    "...kbbk..kBwwBk..kbbk...",
    "...kdbk..kdbbbk..kbdk...",
    "...kskk..kdbbbk..kksk...",
    ".........kssssk.........",
    "........kbbBBbbk........",
    ".......kbbBbbBbbk.......",
    ".......kdbk..kbdk.......",
    ".......kbbk..kbbk.......",
    ".......kBbk..kbBk.......",
    "......kdbwk..kwbdk......",
    "......kbbbk..kbbbk......",
    "......kdbdk..kdbdk......",
    "......kbbbk..kbbbk......",
    ".....kbBwk....kwBbk.....",
    "...kppppppppppppppppk...",
    "...kkkkkkkkkkkkkkkkkk...",
  ].map(line => line.replace(/K/g, "k"));

  drawSprite(eva02, eva02Pal, 349, 98);
  drawSprite(eva01, eva01Pal, 380, 98);
  drawSprite(eva00, eva00Pal, 411, 98);

  return { rgbaBuf, ground: roomPal[0] };
}
