import { describe, expect, it } from "vitest";
import { degrees, parseForecast, parsePlaces, parseReverse, parseStoredPlace, roundCoordinate, skyOf, toPlace } from "./weather";

describe("skyOf", () => {
  it("folds the WMO codes into the skies we draw", () => {
    const table: Record<number, string> = {
      0: "clear", 1: "partly", 2: "partly", 3: "cloudy", 45: "fog", 48: "fog",
      51: "drizzle", 53: "drizzle", 55: "drizzle", 56: "drizzle", 57: "drizzle",
      61: "rain", 63: "rain", 65: "rain", 66: "rain", 67: "rain", 80: "rain", 81: "rain", 82: "rain",
      71: "snow", 73: "snow", 75: "snow", 77: "snow", 85: "snow", 86: "snow",
      95: "thunder", 96: "thunder", 99: "thunder",
    };
    for (const [code, sky] of Object.entries(table)) expect(skyOf(Number(code)), `code ${code}`).toBe(sky);
  });
  it("does not guess a sky for a code it does not know", () => {
    for (const code of [-1, 4, 10, 58, 68, 78, 83, 97, 100, 1.5, NaN]) expect(skyOf(code), `code ${code}`).toBe("unknown");
  });
});

describe("degrees", () => {
  it("rounds to whole degrees and never writes -0", () => {
    expect(degrees(12.4)).toBe("12°");
    expect(degrees(12.5)).toBe("13°");
    expect(degrees(-0.4)).toBe("0°");
    expect(degrees(-3.6)).toBe("-4°");
  });
});

describe("toPlace and parseStoredPlace", () => {
  it("accepts a valid place and rounds the coordinates to two decimals", () => {
    expect(toPlace({ name: " Santiago ", lat: -33.45694, lon: -70.64827 })).toEqual({ name: "Santiago", lat: -33.46, lon: -70.65 });
    expect(roundCoordinate(1.005)).toBeCloseTo(1, 1);
  });
  it("refuses anything with a missing or out-of-range field", () => {
    for (const bad of [null, 3, "x", {}, { name: "A", lat: 91, lon: 0 }, { name: "A", lat: 0, lon: 181 }, { name: "A", lat: "1", lon: 0 }, { name: "", lat: 0, lon: 0 }, { name: "   ", lat: 0, lon: 0 }, { name: "A", lat: NaN, lon: 0 }, { name: "A".repeat(81), lat: 0, lon: 0 }, { name: 5, lat: 0, lon: 0 }]) {
      expect(toPlace(bad), JSON.stringify(bad)).toBeNull();
    }
  });
  it("strips control characters from a name", () => {
    expect(toPlace({ name: "San\u0000tiago\n", lat: 1, lon: 1 })?.name).toBe("San tiago");
  });
  it("reads storage defensively", () => {
    expect(parseStoredPlace(null)).toBeNull();
    expect(parseStoredPlace("")).toBeNull();
    expect(parseStoredPlace("{not json")).toBeNull();
    expect(parseStoredPlace('{"name":"A","lat":1,"lon":2}')).toEqual({ name: "A", lat: 1, lon: 2 });
  });
});

describe("parseForecast", () => {
  const ok = { daily: { weather_code: [2], temperature_2m_max: [21.4], temperature_2m_min: [11.6] } };
  it("reads today's row", () => {
    expect(parseForecast(ok)).toEqual({ sky: "partly", min: 11.6, max: 21.4 });
  });
  it("refuses a shape it does not know instead of showing a wrong number", () => {
    for (const bad of [null, {}, { daily: null }, { daily: {} }, { daily: { ...ok.daily, temperature_2m_max: [] } }, { daily: { ...ok.daily, temperature_2m_min: ["11"] } }, { daily: { ...ok.daily, weather_code: [null] } }, { daily: { ...ok.daily, temperature_2m_max: [900] } }, { daily: { ...ok.daily, temperature_2m_max: "21" } }]) {
      expect(parseForecast(bad), JSON.stringify(bad)).toBeNull();
    }
  });
  it("an unknown code still gives the temperatures", () => {
    expect(parseForecast({ daily: { ...ok.daily, weather_code: [123] } })?.sky).toBe("unknown");
  });
});

describe("parsePlaces", () => {
  const row = (over: Record<string, unknown> = {}) => ({ name: "Santiago", latitude: -33.46, longitude: -70.65, admin1: "Santiago Metropolitan", country: "Chile", ...over });
  it("keeps what is valid, names the region and country, and stops at five", () => {
    const found = parsePlaces({ results: [row(), row({ latitude: 1 }), row({ latitude: 2 }), row({ latitude: 3 }), row({ latitude: 4 }), row({ latitude: 5 })] });
    expect(found).toHaveLength(5);
    expect(found[0]).toEqual({ name: "Santiago", lat: -33.46, lon: -70.65, detail: "Santiago, Santiago Metropolitan, Chile" });
  });
  it("drops invalid rows and a point listed twice, and does not repeat a name inside the detail", () => {
    const found = parsePlaces({ results: [row(), row(), row({ latitude: 200 }), null, 4, row({ name: "Chile", latitude: 9, admin1: "Chile" })] });
    expect(found.map((p) => p.detail)).toEqual(["Santiago, Santiago Metropolitan, Chile", "Chile"]);
  });
  it("answers an empty list when there is no result list", () => {
    for (const bad of [null, {}, { results: "x" }, { results: [] }]) expect(parsePlaces(bad)).toEqual([]);
  });
});

describe("parseReverse", () => {
  it("prefers the city, then the locality, then the region", () => {
    expect(parseReverse({ city: "Santiago", locality: "Providencia", principalSubdivision: "Región Metropolitana" })).toBe("Santiago");
    expect(parseReverse({ city: "", locality: "Providencia", principalSubdivision: "X" })).toBe("Providencia");
    expect(parseReverse({ city: "", locality: "", principalSubdivision: "Región Metropolitana" })).toBe("Región Metropolitana");
  });
  it("says nothing when no name is there", () => {
    expect(parseReverse({})).toBeNull();
    expect(parseReverse(null)).toBeNull();
    expect(parseReverse({ city: 5 })).toBeNull();
  });
});
