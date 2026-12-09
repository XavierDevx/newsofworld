# Task 19: the weather in the header

## Javier's literal request (2026-12-09)

> "Recuerda que habíamos hablado de incluir una fuente climatologica? podría colocarse en el header? que pida acceso a localización o que el usuario coloque el clima. Debe tener la información de la ciudad, minima/máxima y un pequeño icono dependiendo del clima."

It was in the original design (G12, "weather by geolocation, Open-Meteo") and in the plan of Task 11, which left it out until he decided (`docs/tasks/task-11-frontend-minimal.md`).

## Why this is a large task

DESIGN.md (a new component and a header change), the security headers (CSP and Permissions-Policy), a privacy decision, and the first call from the browser to a service that is not our API.

## Decisions (asked, and answered by Javier on 2026-12-09; all three were the recommended option)

1. **Where the weather is fetched from: straight from the browser.** The visitor's position never passes through our servers and is kept only in the browser. The price: the CSP (`connect-src`) lists three external hosts, the Permissions-Policy allows geolocation for the site itself, and Open-Meteo and BigDataCloud see the visitor's IP and coordinates (said in Settings). The alternative, a `/weather` endpoint of our API, would have kept one origin but put the coordinates in Fly's logs.
2. **The city's name:** a search by name (Open-Meteo geocoding), or "Use my location" with BigDataCloud's free, keyless reverse geocoding to name it. Open-Meteo has no reverse geocoding.
3. **The header:** from 64 rem in the header; below that a one-line strip under it. (Javier's choice was "header on desktop, thin strip on a phone"; the 64 rem line comes from measuring, see DESIGN.md 5.17. My first line, 48 rem, passed locally and failed in CI: from 36 to 64 rem the header is only 36 rem wide and the content ran past it.)

## Built

Front end only (no API, schema or registry change): `weather.ts` (WMO code to sky, parsing and validation of everything that comes from storage or a service, the three calls with a 10 s timeout, no cookies, no referrer, the browser position asked once and rounded), `weatherContext.tsx` (the place and today's forecast), `WeatherChip.tsx` (the link and eight icons), `WeatherSettings.tsx` (search, results, position, remove, the privacy note), header and strip in `Layout.tsx`, styles, English and Spanish texts, `_headers` (CSP and Permissions-Policy), DESIGN.md 5.17, architecture.md.

## Tests

60 unit (15 new: every WMO code, unknown codes, degrees, place and forecast validation, geocoding and reverse parsing) and 103 end to end (16 new). They cover: no call and an "Add weather" link until a place is chosen; search, pick, range and sky, the exact request parameters, storage and reload; no result and a failing search; the position rounded before anything uses it; a failing name service ("Your location"); a refused or unavailable position; a failing or unexpected forecast; removing the place; invalid stored values; Spanish; only the forecast host is called, with no referrer; the production CSP and Permissions-Policy and no violation; the header stays one row and its content stays inside the header's own width from 360 to 1920 px in both languages (long city name included), header or strip depending on the width; the strip scrolls away; the keyboard order and Enter; axe in light and dark, on a phone and a desktop, with results listed. Mutation-checked: the position not rounded, the CSP without the hosts, the strip breakpoint, the coordinate validation. Looked at on a phone, a desktop and in Settings, and the eight icons side by side (the snow and drizzle drawings looked alike and were redrawn).

## Not verified, and accepted limits

- **No call to the real services was made**: the sandbox cannot reach them. The addresses, parameters and answer shapes (`daily.weather_code`, `temperature_2m_max/min`, the geocoding `results` list with `latitude`, `longitude`, `admin1`, `country`, BigDataCloud's `city`, `locality`, `principalSubdivision`) are from my knowledge of those APIs and are exercised only against fixtures. **Javier should try it once on the deployed site**; a wrong field would show as "—" in the header, not as a wrong number (the parsers refuse what they do not recognise).
- The geolocation prompt and the Permissions-Policy header were tested in the headless test browser with a faked position, not in Safari, Firefox or a phone.
- No Fahrenheit, no option to hide the weather once the offer is in the header (a visitor who does not want it sees "Add weather"), no refresh while the page stays open for hours, no hourly or multi-day forecast.
- Open-Meteo's free tier is for non-commercial use and is rate-limited per IP; the project is non-commercial (PolyForm Noncommercial) but its terms and BigDataCloud's were not read to the letter.
- Not independently reviewed.
