// Погода и выбор сцены для темы «Пиксельная комната».
//
// Источники без API-ключей:
//   • Open-Meteo (геокодирование, текущая погода, восход/закат);
//   • IP-геолокация: ipwho.is, ipapi.co, get.geojs.io — по очереди.
//
// Списки CITY_CHOICES / PLACE_CHOICES / WEATHER_CHOICES должны совпадать
// по порядку с options в prototype/themes.json (Gtk.ComboBoxText в
// switcher.py хранит индекс выбранного пункта).

export const CITY_CHOICES = [
  { label: "Мой город (авто)", label_en: "My city (auto)", query: "", place: null },
  { label: "Москва", label_en: "Moscow", query: "Москва", place: "moscou" },
  { label: "Санкт-Петербург", label_en: "Saint Petersburg", query: "Санкт-Петербург", place: "ville" },
  { label: "Минск", label_en: "Minsk", query: "Минск", place: "ville" },
  { label: "Алматы", label_en: "Almaty", query: "Алматы", place: "ville" },
  { label: "Париж", label_en: "Paris", query: "Париж", place: "paris" },
  { label: "Лондон", label_en: "London", query: "Лондон", place: "londres" },
  { label: "Берлин", label_en: "Berlin", query: "Берлин", place: "berlin" },
  { label: "Рим", label_en: "Rome", query: "Рим", place: "rome" },
  { label: "Стамбул", label_en: "Istanbul", query: "Стамбул", place: "istanbul" },
  { label: "Нью-Йорк", label_en: "New York", query: "Нью-Йорк", place: "newyork" },
  { label: "Токио", label_en: "Tokyo", query: "Токио", place: "tokyo" },
  { label: "Сеул", label_en: "Seoul", query: "Сеул", place: "seoul" },
  { label: "Киото", label_en: "Kyoto", query: "Киото", place: "kyoto" },
  { label: "Дубай", label_en: "Dubai", query: "Дубай", place: "dubai" },
  { label: "Сидней", label_en: "Sydney", query: "Сидней", place: "sydney" },
];

// Индекс 0 — «авто»: вид выбирается по городу/погоде.
export const PLACE_CHOICES = [
  null,
  "campagne", "mer", "seignosse", "montagne", "ville",
  "gare", "aeroport", "stade", "desert", "jungle",
  "moscou", "paris", "londres", "newyork", "tokyo", "kyoto",
  "seoul", "rome", "venise", "istanbul", "dubai", "sydney",
  "sanfrancisco", "rio", "berlin",
];

// Индекс 0 — «авто» (по коду WMO из Open-Meteo).
export const WEATHER_CHOICES = [
  null,
  "clear", "partly", "cloudy", "fog",
  "rain", "storm", "snow", "wind",
];

// Город из IP-геолокации → подходящий вид за окном.
const GEO_CITY_TO_PLACE = {
  "moscow": "moscou", "москва": "moscou",
  "saint petersburg": "ville", "санкт-петербург": "ville",
  "paris": "paris", "париж": "paris",
  "london": "londres", "лондон": "londres",
  "berlin": "berlin", "берлин": "berlin",
  "rome": "rome", "рим": "rome",
  "istanbul": "istanbul", "стамбул": "istanbul",
  "new york": "newyork", "нью-йорк": "newyork",
  "tokyo": "tokyo", "токио": "tokyo",
  "seoul": "seoul", "сеул": "seoul",
  "kyoto": "kyoto", "киото": "kyoto",
  "dubai": "dubai", "дубай": "dubai",
  "sydney": "sydney", "сидней": "sydney",
};

// Код WMO + ветер → условие для движка (как cond_of в оригинале).
export function condOf(code, wind) {
  code = Number(code) || 0;
  wind = Number(wind) || 0;
  if (code >= 95) return "storm";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code >= 51) return "rain";
  if (code >= 45) return "fog";
  if (wind >= 40) return "wind";
  if (code === 3) return "cloudy";
  if (code >= 1) return "partly";
  return "clear";
}

// Час из реального времени и восход/закат → «живой» час сцены.
// День растягивается на 6..20, ночь — на 20..30 (как look_hour в оригинале).
export function lookHour(hour, rise, set) {
  const h = hour + 0.5;
  const length = Math.max(1, set - rise);
  let val;
  if (rise <= h && h <= set) val = 6 + ((h - rise) / length) * 14;
  else val = 20 + ((((h - set + 24) % 24)) / Math.max(1, 24 - length)) * 10;
  return Math.round(val) % 24;
}

function fetchJson(url, timeoutMs) {
  const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = ctrl ? setTimeout(function () { ctrl.abort(); }, timeoutMs || 6000) : null;
  return fetch(url, ctrl ? { signal: ctrl.signal } : undefined)
    .then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    })
    .finally(function () { if (timer) clearTimeout(timer); });
}

function locateByIp(lang) {
  const providers = [
    {
      url: "https://ipwho.is/?lang=" + encodeURIComponent(lang || "en"),
      pick: function (j) {
        if (j && j.success !== false && j.latitude != null)
          return { lat: Number(j.latitude), lon: Number(j.longitude), city: j.city || "" };
        return null;
      },
    },
    {
      url: "https://ipapi.co/json/",
      pick: function (j) {
        if (j && j.latitude != null)
          return { lat: Number(j.latitude), lon: Number(j.longitude), city: j.city || "" };
        return null;
      },
    },
    {
      url: "https://get.geojs.io/v1/ip/geo.json",
      pick: function (j) {
        if (j && j.latitude != null)
          return { lat: Number(j.latitude), lon: Number(j.longitude), city: j.city || "" };
        return null;
      },
    },
  ];
  let i = 0;
  function next() {
    if (i >= providers.length) return Promise.resolve(null);
    const p = providers[i++];
    return fetchJson(p.url, 4000)
      .then(function (j) { return p.pick(j); })
      .catch(function () { return null; })
      .then(function (res) { return res || next(); });
  }
  return next();
}

function geocodeCity(name, lang) {
  const url = "https://geocoding-api.open-meteo.com/v1/search?count=1&language=" + encodeURIComponent(lang || "en") + "&format=json&name=" +
    encodeURIComponent(name);
  return fetchJson(url, 6000).then(function (j) {
    const hit = (j && j.results && j.results[0]) || null;
    if (!hit) return null;
    return {
      lat: Number(hit.latitude),
      lon: Number(hit.longitude),
      city: hit.name || name,
    };
  });
}

function parseHm(iso) {
  // "2026-12-27T08:45" → 8.75
  if (!iso || iso.length < 16) return null;
  return parseInt(iso.slice(11, 13), 10) + parseInt(iso.slice(14, 16), 10) / 60;
}

// Вернуть { sky, baseHour, rise, set, placeHint, cityName, fetchedAt }
// или null, если сеть недоступна.
export function fetchWeather(cityIdx, lang) {
  lang = (lang === "ru") ? "ru" : "en";
  const choice = CITY_CHOICES[cityIdx] || CITY_CHOICES[0];
  const spot = choice.query
    ? geocodeCity(choice.query, lang)
    : locateByIp(lang);

  return spot.then(function (s) {
    if (!s) throw new Error("location unavailable");
    const lat = s.lat.toFixed(2), lon = s.lon.toFixed(2);
    const url = "https://api.open-meteo.com/v1/forecast?latitude=" + lat +
      "&longitude=" + lon +
      "&current=weather_code,wind_speed_10m,temperature_2m" +
      "&daily=sunrise,sunset&timezone=auto&forecast_days=1";
    return fetchJson(url, 8000).then(function (d) {
      const cur = (d && d.current) || {};
      const daily = (d && d.daily) || {};
      const code = Number(cur.weather_code) || 0;
      const wind = Number(cur.wind_speed_10m) || 0;
      const hour = parseInt(String(cur.time || "12:00").slice(11, 13), 10);
      const rise = parseHm((daily.sunrise || [])[0]);
      const set = parseHm((daily.sunset || [])[0]);
      const cityKey = String(s.city || "").trim().toLowerCase();
      const placeHint = choice.place || GEO_CITY_TO_PLACE[cityKey] || "campagne";
      const tempC = (cur.temperature_2m != null && isFinite(Number(cur.temperature_2m)))
        ? Number(cur.temperature_2m) : null;
      const cityName = s.city || "";
      const cityNames = {};
      if (cityName) cityNames[lang] = cityName;
      return {
        sky: condOf(code, wind),
        baseHour: isFinite(hour) ? hour : 12,
        rise: rise == null ? 6 : rise,
        set: set == null ? 20 : set,
        placeHint: placeHint,
        cityName: cityName,
        cityNames: cityNames,
        tempC: tempC,
        fetchedAt: Date.now(),
      };
    });
  });
}
