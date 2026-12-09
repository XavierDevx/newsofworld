/**
 * Weather in the header (Task 19). Everything here is plain data in, plain data out, so it is tested
 * without a browser; the three services are called straight from the visitor's browser (never through
 * this site's API), so a place never reaches a server of ours. See DESIGN.md 5.17.
 */

export interface Place {
  name: string;
  lat: number;
  lon: number;
}

export type Sky = "clear" | "partly" | "cloudy" | "fog" | "drizzle" | "rain" | "snow" | "thunder" | "unknown";

export interface Today {
  sky: Sky;
  min: number;
  max: number;
}

export interface FoundPlace extends Place {
  /** "Santiago, Santiago Metropolitan, Chile": enough to tell two cities of one name apart */
  detail: string;
}

export const PLACE_KEY = "now.place";
const NAME_MAX = 80;
const SERVICE_TIMEOUT_MS = 10_000;

/** WMO weather interpretation codes, as Open-Meteo returns them, folded into the eight skies we draw. */
export function skyOf(code: number): Sky {
  if (code === 0) return "clear";
  if (code === 1 || code === 2) return "partly";
  if (code === 3) return "cloudy";
  if (code === 45 || code === 48) return "fog";
  if (code >= 51 && code <= 57) return "drizzle";
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code === 95 || code === 96 || code === 99) return "thunder";
  return "unknown";
}

/** A temperature as the header writes it: whole degrees, never "-0". */
export function degrees(value: number): string {
  const rounded = Math.round(value);
  return `${rounded === 0 ? 0 : rounded}°`;
}

/** Coordinates are kept to two decimals (about a kilometre): enough for a city, and less than the visitor's position. */
export function roundCoordinate(value: number): number {
  return Math.round(value * 100) / 100;
}

const cleanName = (value: unknown): string | null => {
  if (typeof value !== "string") return null;
  // eslint-disable-next-line no-control-regex
  const name = value.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  return name.length > 0 && name.length <= NAME_MAX ? name : null;
};

const inRange = (value: unknown, limit: number): value is number =>
  typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= limit;

/** A place from anywhere untrusted (storage, a service): all three fields valid, or nothing. */
export function toPlace(raw: unknown): Place | null {
  if (typeof raw !== "object" || raw === null) return null;
  const { name, lat, lon } = raw as Record<string, unknown>;
  const clean = cleanName(name);
  if (clean === null || !inRange(lat, 90) || !inRange(lon, 180)) return null;
  return { name: clean, lat: roundCoordinate(lat), lon: roundCoordinate(lon) };
}

export function parseStoredPlace(stored: string | null): Place | null {
  if (!stored) return null;
  try {
    return toPlace(JSON.parse(stored));
  } catch {
    return null;
  }
}

/** Today's row of Open-Meteo's `daily` block. */
export function parseForecast(json: unknown): Today | null {
  const daily = (json as { daily?: Record<string, unknown> } | null)?.daily;
  if (typeof daily !== "object" || daily === null) return null;
  const first = (key: string): unknown => (Array.isArray(daily[key]) ? (daily[key] as unknown[])[0] : undefined);
  const [max, min, code] = [first("temperature_2m_max"), first("temperature_2m_min"), first("weather_code")];
  if (!inRange(max, 100) || !inRange(min, 100) || !inRange(code, 1000)) return null;
  return { sky: skyOf(code), min, max };
}

/** Open-Meteo's geocoding answer: up to five places, the invalid ones dropped, repeats of one point counted once. */
export function parsePlaces(json: unknown): FoundPlace[] {
  const results = (json as { results?: unknown } | null)?.results;
  if (!Array.isArray(results)) return [];
  const found: FoundPlace[] = [];
  const seen = new Set<string>();
  for (const item of results) {
    const row = (item ?? {}) as Record<string, unknown>;
    const place = toPlace({ name: row.name, lat: row.latitude, lon: row.longitude });
    if (!place) continue;
    const key = `${place.lat},${place.lon}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const parts = [place.name, row.admin1, row.country].map(cleanName).filter((p): p is string => p !== null);
    found.push({ ...place, detail: [...new Set(parts)].join(", ") });
    if (found.length === 5) break;
  }
  return found;
}

/** BigDataCloud's reverse geocoding answer: the city, else the locality, else the region; null when it names none. */
export function parseReverse(json: unknown): string | null {
  const row = (json ?? {}) as Record<string, unknown>;
  return cleanName(row.city) ?? cleanName(row.locality) ?? cleanName(row.principalSubdivision);
}

async function getJson(url: string, signal?: AbortSignal): Promise<unknown> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), SERVICE_TIMEOUT_MS);
  const abort = () => timeout.abort();
  signal?.addEventListener("abort", abort);
  try {
    const response = await fetch(url, { signal: timeout.signal, credentials: "omit", referrerPolicy: "no-referrer" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

const query = (params: Record<string, string | number>): string =>
  new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();

export async function fetchToday(place: Place, signal?: AbortSignal): Promise<Today | null> {
  const url = `https://api.open-meteo.com/v1/forecast?${query({
    latitude: place.lat,
    longitude: place.lon,
    daily: "weather_code,temperature_2m_max,temperature_2m_min",
    forecast_days: 1,
    timezone: "auto",
  })}`;
  return parseForecast(await getJson(url, signal));
}

export async function searchPlaces(text: string, lang: string, signal?: AbortSignal): Promise<FoundPlace[]> {
  const url = `https://geocoding-api.open-meteo.com/v1/search?${query({ name: text.trim(), count: 5, language: lang, format: "json" })}`;
  return parsePlaces(await getJson(url, signal));
}

export async function nameOfPosition(lat: number, lon: number, lang: string, signal?: AbortSignal): Promise<string | null> {
  const url = `https://api.bigdatacloud.net/data/reverse-geocode-client?${query({ latitude: lat, longitude: lon, localityLanguage: lang })}`;
  return parseReverse(await getJson(url, signal));
}

export type PositionError = "denied" | "unavailable";

/** The browser's position, asked once and never watched; rounded before it is used for anything. */
export function currentPosition(): Promise<{ lat: number; lon: number }> {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject("unavailable" satisfies PositionError);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({ lat: roundCoordinate(position.coords.latitude), lon: roundCoordinate(position.coords.longitude) }),
      (error) => reject((error.code === error.PERMISSION_DENIED ? "denied" : "unavailable") satisfies PositionError),
      { enableHighAccuracy: false, timeout: SERVICE_TIMEOUT_MS, maximumAge: 10 * 60_000 },
    );
  });
}
