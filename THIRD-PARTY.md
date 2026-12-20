# Third-party notices

The built front end redistributes the following third-party work (and the logo, which the project does not own). Its licence travels with it, in the app at `/third-party/` and in `frontend/public/third-party/`.

| Work | Used for | Licence |
|---|---|---|
| Source Serif 4 (Adobe, via `@fontsource-variable/source-serif-4`), self-hosted woff2 files | reading typeface | SIL Open Font License 1.1: [`frontend/public/third-party/source-serif-4-OFL.txt`](frontend/public/third-party/source-serif-4-OFL.txt) |
| The NOW logo (`frontend/public/logo.svg`, `favicon.svg`, `icon-192.png`, `icon-512.png`, `frontend/src/assets/logoPath.ts`) | the mark in the header, favicon and app icons | **Not the project's own work and not under its licences.** Generated with Recraft on its free plan: the provider owns the image, it is public, and it may be used for personal and non-commercial purposes only. Replace it before any commercial use. See the README |
| React, React DOM, React Router and their small runtime dependencies | the app | MIT (their licences are in `node_modules` and in each package) |

Development-only tools (Vite, Vitest, Playwright, axe-core) are not distributed with the app.

The `cloudflare/` tooling (wrangler and miniflare, and wrangler's optional sharp/libvips binaries, which are LGPL-3.0) is development-only: it is not distributed, and the optional packages are not installed in CI or in the deploy workflow (`npm ci --omit=optional`). The Worker itself has no runtime dependencies; `cloudflare/check-licenses.mjs` fails CI if one with a licence outside MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, CC0-1.0, BlueOak-1.0.0 or Python-2.0 is ever added.

This is not legal advice.
