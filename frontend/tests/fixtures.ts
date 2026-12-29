import type { Page } from "@playwright/test";

// Task 19: the three weather services the browser calls itself. Never the real ones.
export const SANTIAGO = { name: "Santiago", lat: -33.46, lon: -70.65 };
export const forecastBody = { daily: { weather_code: [2], temperature_2m_max: [21.4], temperature_2m_min: [11.6] } };
export const placesBody = {
  results: [
    { name: "Santiago", latitude: -33.45694, longitude: -70.64827, admin1: "Santiago Metropolitan", country: "Chile" },
    { name: "Santiago", latitude: 19.45, longitude: -70.7, admin1: "Santiago", country: "Dominican Republic" },
  ],
};

export interface WeatherLog {
  forecast: URL[];
  search: URL[];
  reverse: URL[];
}

export async function mockWeather(
  page: Page,
  over: { forecast?: () => { status: number; body: unknown }; search?: () => { status: number; body: unknown }; reverse?: () => { status: number; body: unknown } } = {},
): Promise<WeatherLog> {
  const log: WeatherLog = { forecast: [], search: [], reverse: [] };
  const serve = (route: import("@playwright/test").Route, result: { status: number; body: unknown }) =>
    route.fulfill({ status: result.status, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify(result.body) });
  await page.route("https://api.open-meteo.com/**", (route) => {
    log.forecast.push(new URL(route.request().url()));
    return serve(route, over.forecast?.() ?? { status: 200, body: forecastBody });
  });
  await page.route("https://geocoding-api.open-meteo.com/**", (route) => {
    log.search.push(new URL(route.request().url()));
    return serve(route, over.search?.() ?? { status: 200, body: placesBody });
  });
  await page.route("https://api.bigdatacloud.net/**", (route) => {
    log.reverse.push(new URL(route.request().url()));
    return serve(route, over.reverse?.() ?? { status: 200, body: { city: "Santiago", locality: "Providencia", principalSubdivision: "Región Metropolitana" } });
  });
  return log;
}

/** The place is already chosen, as if the visitor had done it on an earlier visit. */
export async function withPlace(page: Page, place: unknown = SANTIAGO): Promise<void> {
  await page.addInitScript((value) => { if (window.localStorage.getItem("now.place") === null) window.localStorage.setItem("now.place", JSON.stringify(value)); }, place); // set once: a removal is not undone by the next load
}
