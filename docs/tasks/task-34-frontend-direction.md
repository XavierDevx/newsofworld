# Task 34: front-end audit and design direction

**Status:** analysis and direction only. No production code is changed by this document. Each task in section 7 needs Javier's go-ahead, and the direction-dependent tasks also need a change to `DESIGN.md` first (a change to that file is a deliberate act, section 0 of it).

## 0. The request (literal)

Javier, 2026-12-20: "determine improvements and fixes in the frontend. The app must stay simple but feel more stimulating and less generic."

## 1. How this was checked

- I read `DESIGN.md`, `CLAUDE.md`, all of `frontend/src` (App, pages, components, `styles.css`, `lib.ts`, `i18n.tsx`, `theme.ts`, `api.ts`, `types.ts`) and the tests (`tests/app.spec.ts`, `tests/fixtures.ts`, the vitest files).
- I ran the production build (`vite build` and `vite preview`) with `/api/*` and Open-Meteo answered by Playwright route fulfilment. The data was fictional: 12 invented headlines ("Port workers in the fictional city of Valdora…"), 46 invented outlets in 12 countries, and a story with 6 claims, 14 articles and wire credits. There was no real article text.
- I took screenshots of Home, Digest (Today and Week), a story with a summary and the coverage timeline, Sources, an empty section, and errors (list, Home blocks, story). Each was taken at 390 px and 1280 px, in light, with Home, Digest and story also in dark. I also took keyboard-focus shots. The screenshots stay out of the repository, so the claims below cite the file and line together with what the screenshot showed.

## 2. What already works and must stay

- **The claim with its markers and "no source"** (`pages/Story.tsx:69-102`, DESIGN 5.3). It is the product's honesty made visible, and it reads well in both themes. It stays the core of the story page.
- **The "distinct sources" wording, finite lists and the end-of-list line** (`StoryList.tsx:64`, `.end`). Together they are the product's voice. Keep them.
- **The logo: a line ending in a dot.** It is the most specific shape the product owns, and section 5 builds on it. The loading mark that draws it (`Loading.tsx`, `styles.css:1040-1110`) is already the right idea.
- **Hairline lists rather than cards, the scrolling section row on a phone, one sticky header, and the quiet weather link.** These are disciplined and should not grow.
- **The dark palette.** It is a ladder of neutral greys with no near-black #0B0B0B and no acid accent. It is not a generic tell, so leave it alone.
- **The quality floor:** skip link, focus moved to `main` on route change, `rem` everywhere, axe tests in both schemes and both languages, a CSP-clean stylesheet, and `lang` on every third-party string. All of it stays.

## 3. Bugs and fixes (do these whatever the direction)

| # | What | Where | Seen |
|---|---|---|---|
| F1 | **Home headlines render in the system sans, not the serif.** Only `.item h2` is styled. The Home uses `heading="h3"`, so its rows fall back to the browser's default bold sans at about 18.7 px, while the same rows on the Digest are serif `s2`. | `styles.css:399` (`.item h2`); `Home.tsx:63` | home-390/1280: computed `font-family` of `.item h3` is `"Segoe UI Variable", system-ui` |
| F2 | **Headlines are hyphenated.** `.page { hyphens: auto }` also applies to titles, which gives "fictio-nal", "Val-dora", "in-flation", "clo-sed" and "pro-tection" on the Digest at 1280 px and on story titles at 390 px. The Home manifesto already opts out. | `styles.css:338`, `.page-title`, `.item h2` | digest-1280, story-390 |
| F3 | **A large gap opens under the claims on a wide story.** The sources panel shares grid row 2 with `.story-top`, so the coverage timeline starts below the taller of the two. With the panel's 9 sources this left 190 px of empty page, and more sources make it worse. Fix: give the panel `grid-row: 2 / span 3` so it runs beside the timeline. | `styles.css:902-924` | story-1280: `.story-top` ends at 666 px, `.timeline` starts at 857 px |
| F4 | **The focus ring on a section chip is clipped** at the top and bottom by the scrolling row (`overflow-x: auto`), so only the two vertical edges show. Fix: vertical padding on the `ul`, or an inset outline as `.views a` already uses. | `styles.css:268-290` | focus-digest-390 |
| F5 | **Markers wrap onto their own line**, so "[3] [4]" starts a line under the claim. Fix: keep the claim's last word and its markers together (a `nowrap` span around the last word and the markers; the text stays escaped). | `Story.tsx:76-100` | story-390, story-1280 |
| F6 | **The Sources page shows raw codes**, so country reads "CL" and language "es", in both interface languages. `countryName()` already exists. Language needs `Intl.DisplayNames(lang, {type: "language"})`. | `Sources.tsx:39-41` | sources-1280 |
| F7 | **A block's error says "Could not load this page"** even when the rest of the page loaded (Home blocks), and it does not say what to do beyond "Try again". It should name the block and give a next step, for example "Could not load today's stories. Check your connection, then try again." This needs a per-block string in `i18n.tsx` (EN and ES). | `Remote.tsx:43-46`, `i18n.tsx:64` | home-error-390 |
| F8 | **Mini coverage dots pile up** at the left of the bar when early articles are close together, which shows as one dark smudge. Minimum spacing, or merging dots closer than about 1 dot width into one, fixes it. | `MiniCoverage.tsx`, `.mini .dot` | digest-390/1280, the first rows |
| F9 | A hollow wire dot in a list row is filled with `--surface`, but the row sits on `--base`, so it shows as a faintly tinted dot rather than a hollow one. The timeline gets this right with `--base`. | `styles.css:443` | digest-1280, at zoom |
| F10 | `DESIGN.md` 2.3 repeats the "`border-strong` on `base`" row after the paragraph below the table. This is a documentation slip. | `DESIGN.md` line 80 | n/a |

These checked out and are **not problems**. At 390 px no page scrolls sideways (`scrollWidth` 390 on all five routes). Reduced motion is honoured (`styles.css:690`, `1100`). List rendering is fine: lists are capped at 50 rows with no virtualisation needed. The only waste is new `Intl.RelativeTimeFormat`, `ListFormat` and `DisplayNames` objects per row (`lib.ts:22`, `153`, `211`), and caching them per language is a cheap tidy-up with no visible effect. Dead CSS is close to none: every class I checked is used, and the dark palette written twice is deliberate and tested.

## 4. What reads as generic now, and where the information design is weak

**Generic.**

1. **Cream background with a high-contrast serif** (`styles.css:4` `#f2ede0`, Source Serif 4 600 on every title). This is the commonest generated-page look (cream, serif, quiet accent). The accent is slate blue, not terracotta, which helps, but at first glance the page still reads as "an AI-made editorial page". DESIGN 12.1 pins cream (Javier's decision). Section 5 argues for leaving it and asks him (Q1).
2. **The Home opens on five paragraphs of manifesto** (`Home.tsx:84-88`). On a phone the first story starts below the first screen (home-390: at y ≈ 975 px on an 844 px screen). The product's most specific asset, live stories with their spread, is below a block of mission prose and a filled "Read today's digest" CTA button. This is the template order for a landing page: mission, CTA, then content.
3. **Two type systems without a hierarchy between them.** Home section headings ("Top stories today", "Where it comes from") are browser-default bold sans at 1.5 em. Story section headings ("Sources", "How the coverage spread", "Other coverage") are 15 px bold sans. Titles are serif. None of the sans sizes come from the scale (`styles.css:604` styles `.panel h2, .section h2` only. The Home `h2` has no rule at all).
4. **Link density in the sources panel.** Each source has three underlined links (outlet, headline, "Read here"), so the panel is a column of underlines (story-1280). The busiest block on the page is the least important one.

**Information design.** The question is how well the page answers "how many outlets, which countries, when, and what came before".

- **The story header says less than its list row.** The row says "Diario Austral, El Faro del Sur, Rheinblatt, and 6 more / 8 distinct sources, 20 minutes ago, 5 countries" plus the bar. The story page says only "8 distinct sources, updated 20 minutes ago" (`Story.tsx:63-66`). It drops the outlet count, the countries and the first-report time, although `StoryDetail` carries `outlet_count`, `countries` and `first_published_at`. The two numbers also clash without explanation: "8 distinct sources" in the header and "10 outlets reported it" in the timeline. Nothing on the page explains that 10 outlets became 8 distinct sources because 2 republished a wire, which is the product's whole thesis.
- **"When" is split across three places:** the relative age in the header, the timeline's axis ends (with a 12-hour clock, "02:44 AM", in an `en-US` locale), and the per-row offsets. Nothing says "first reported yesterday at 02:44, still being covered".
- **Countries are a count, never names**, except in the Home's registry list. On the story page they are absent. "From where" is a promise the manifesto makes (`i18n.tsx`, manifesto1) and the story does not keep.
- **The list row stacks three metadata lines and a bar** (outlets, meta, dots), which is dense on a phone (digest-390). The bar repeats in drawing what the text says, so it is decoration and earns no information of its own.
- **"Context" is not visible yet.** Phase 2 (antecedents) is not built, so the honest state today is that the page should be shaped so earlier events have an obvious place to arrive: the left end of the story's line (section 5).

## 5. Proposed direction: "The line to now"

**Point of view.** The logo is already the idea: a line that ends in a dot. A story in NOW is exactly that, a run of reports on a time axis that ends at the latest one, and in Phase 2 a run of earlier events that ends at this one. The direction makes that line the single memorable element. It appears at full size once per story, small in each list row, and as the loading mark, always drawn the same way. Everything else gets quieter.

### 5.1 Colour (light; dark stays as approved)

| Name | Hex | Role | Contrast on Paper |
|---|---|---|---|
| Paper | `#EEF0EE` | page base: a cool, faintly green-grey, like newsprint under daylight rather than parchment | n/a |
| Leaf | `#F7F8F6` | raised surface (header, sources panel) | n/a |
| Ink | `#1D2731` | text: a blue-black that relates to the accent, not a tinted #111 | 13.2 |
| Ink 2 | `#4B5661` | secondary text, metadata (`text-3` becomes `#5F6A73`, 4.8) | 6.5 |
| Slate | `#2F5573` | the one accent (kept from DESIGN 12.2): links, markers, the line and its dots | 6.9 |
| Amber | `#7F5200` | "no source" only (kept) | 5.9 |

Computed: Ink 2 on the sunken tone (`#E2E6E3`) is 5.9. `text-3` on sunken is 4.4, so the existing rule stays: a pressed row steps its metadata up to Ink 2. The control edge `#7E8A90` is 3.1 on Paper. The full table is recomputed in the `DESIGN.md` commit.

**Departure from DESIGN 12.1, argued.** Cream was chosen for warmth and calm. Today the same calm reads as the default generated look, and the slate accent already looks cleaner on a cooler ground (it is a blue on yellow-beige now). The palette keeps every role and token name, so this is a change of seven hex values and the table, not a redesign. If Javier prefers cream, everything else in this direction still works (Q1).

### 5.2 Type

- **Reading and titles: Newsreader** (Production Type, SIL OFL 1.1, `@fontsource-variable/newsreader` 5.3.1, self-hosted like today). It was designed for on-screen news reading and has an optical-size axis (6 to 72). Titles take the high optical size at weight 500, a lighter and sharper form than Source Serif 600, which is the "editorial default". Body claims take the text optical size. One family replaces another, so the number of files stays the same.
  - Licence: OFL allows bundling with any software, including software under PolyForm Noncommercial. The font keeps its own licence: add it to `THIRD-PARTY.md` with the OFL text, as is done for Source Serif 4 today.
  - Fallback if Javier wants no font change: keep Source Serif 4 at weight 500 for titles (Q2).
- **Interface and data: the system UI face, kept** (DESIGN 3, zero download). Every time, count and offset uses `font-variant-numeric: tabular-nums` so that columns of times line up. Monospace is not used for data labels.
- **Scale:** keep the 1.2 ratio. Add one rule for section headings: sans, `s0`, weight 600, sentence case, `text`, on every page (Home included). That gives one level, used the same way everywhere.

### 5.3 The memorable element: the story's line

On the story page, directly under the title, a full-width line sits in the reading column. It runs from the first report (left) to the latest (right), with one dot per outlet at its first report, hollow when the article is a credited wire. The last dot is drawn as the logo's dot, larger, and it marks the latest report. Under the line, a sentence carries what the line shows. It is the accessible equivalent, and the dots stay `aria-hidden`:

> 10 outlets in 5 countries (Chile, Argentina, Spain, United Kingdom, United States) reported it over 25 hours. 8 distinct sources: 2 republished a wire. First report 19 Dec, 02:44.

The same drawing at small size replaces the mini bar in list rows (with F8's spacing), so the list and the story share one grammar. The existing per-outlet timeline (5.12) stays further down as the detailed view of the same line.

**Phase 2 has a place.** Antecedents arrive as dots to the left of the first report, on the same line, separated by a break. "A story is a collection of earlier events" then becomes literally visible, without a second visual system.

**The one orchestrated motion.** On the first load of a story, the line draws from left to right in about 600 ms and the dots appear as the line reaches them. It reuses the loading mark's easing, so the loader and the line feel like one gesture. It happens once per story and is static under `prefers-reduced-motion`. Nothing else on the site moves on its own.

**Departure from DESIGN 1.5 and 7 ("no entrance animations"), argued.** This is one motion, it draws attention to the one element that carries the product's thesis, and it encodes time order (left is earlier). A generic page-wide fade does neither. If Javier says no, the line is simply static (Q4).

### 5.4 Layout

Alignment: everything left-aligned, ragged right, on one left edge per column. The line starts where the title's first letter starts, and its end labels align with the line's ends, not centred under it.

**Home** (live content first, the manifesto shortened to one paragraph):

```
┌──────────────────────────────────────────────┐
│ —● NOW            Home  Digest  Settings  ◐  │
├──────────────────────────────────────────────┤
│ One story, every source.            (serif)  │
│ NOW lines up who reported each event, in     │
│ what order and from where. How it works      │  link to the full manifesto
│                                              │
│ Top stories today                    (sans)  │
│ Port workers in Valdora vote to end…  (serif)│
│ ●─●●──○──●────●───●                          │  the small line, Slate
│ 9 outlets, 5 countries, 20 min ago           │  one meta line, not two
│ ──────────────────────────────────────────── │
│ Central bank of Estrelia holds rates…        │
│ …                                            │
│ All of today's stories                       │
│                                              │
│ Where it comes from                          │
│ 41 outlets in 12 countries, in 5 languages.  │
│ Argentina 4  Chile 4  Colombia 4 …           │  each country links to /sources#country
└──────────────────────────────────────────────┘
```

On a wide screen the Home stays one 36 rem column (DESIGN 5.14). The filled CTA button goes, and "All of today's stories" carries that job, because the list is now the first thing on the page.

**Story:**

```
│ ‹ Back                                                         │
│ Port workers in the fictional city of Valdora   │ Sources       │
│ vote to end a nine-day strike        (serif 500)│ 1 Diario Aus… │
│                                                 │   Valdora po… │
│ ●──●●─────●──────●─────○───────●──────●●●     ● │ 2 The Meridi… │
│ 19 Dec, 02:44                    20 Dec, 03:34  │   …           │  panel spans down
│ 10 outlets in 5 countries (Chile, …) over 25 h. │               │  (F3)
│ 8 distinct sources: 2 republished a wire.       │               │
│                                                 │               │
│ Workers at the port of Valdora stopped work     │               │
│ nine days ago over wages. [1] [2]               │               │
│ The exact terms have not been published.        │               │
│ no source                                       │               │
│                                                 │               │
│ How the coverage spread    (detail: per outlet) │               │
│ Other coverage                                  │               │
```

On a phone, the order is the same in one column: title, line, sentence, claims, sources, timeline, other coverage.

### 5.5 Reviewed against the generic defaults (what I changed)

- First draft: a vermilion "live" dot at the end of the line, as a signal. That is generated look number 2 (dark with one hot accent), so it was **dropped**. The last dot is Slate and larger, the logo's own dot.
- First draft: monospace timestamps on the axis. That is template chrome, so it was **replaced** by tabular figures in the UI face.
- First draft: a hero sentence with the day's totals as a big number ("214 articles → 37 stories"). That is the stat-hero default, and the API cannot count distinct outlets across stories anyway. **Cut.** The live list is the hero.
- First draft: the manifesto as five numbered points. It is not a sequence (DESIGN 5.14 says so), so it was **cut** to one paragraph and a link.
- First draft: a colour per country on the line. It reads as decoration and comes close to the "no colour for sources" invariant. **Cut.** Countries are named in text.
- Checked and kept: no ALL-CAPS labels, no middle dots (commas, as DESIGN 9 requires), no "→" on links, radius stays 4/8 px by role (not one radius everywhere), no shadow except the floating menu, no hover transition on rows beyond the existing tone change.

### 5.6 Not to be done (restraint)

- No cards, stat tiles, dashboards, maps or flags (flags are emoji or third-party artwork, both excluded by DESIGN 11).
- No colour per outlet, country or section. No second accent.
- No change to the dark palette, the header, the weather, the section row or the view selector.
- No scroll, hover or entrance effects other than the one line draw.
- No antecedent graph or "how we got here" UI before Phase 2 is planned. The line only leaves room for it.
- No more than one web font family.
- No changes to the copy of claims or to the citation rule. The line's sentence uses only counts and names the API already sends.

## 6. Copy

- Block errors name the block and the next step (F7). Errors do not say "sorry".
- Empty Home block: "No stories in the last 24 hours yet. New stories arrive during the day; check the Week view meanwhile." with a link to `?v=week`. The worker pauses from 03:00 to 10:00 UTC (Task 32), so an empty Today is expected at night and "Check again later" gives no direction; offering the Week view does.
- The story sentence explains the outlet and distinct numbers in one clause ("2 republished a wire"), so the header and the timeline no longer contradict each other.
- Time format: the axis ends read "Dec 19, 02:44 AM" (`formatMoment`, `lib.ts`). A 24-hour clock ("19 Dec, 02:44") suits a Chilean product and both languages; decide it in the DESIGN change.

## 7. Tasks (ordered by value and risk)

| # | Title | Kind | Files | Size | How it is tested |
|---|---|---|---|---|---|
| T1 | Front-end fixes F1 to F10 | **Pure fix** | `styles.css`, `Story.tsx`, `Sources.tsx`, `Remote.tsx`, `Home.tsx`, `i18n.tsx`, `MiniCoverage.tsx`, `DESIGN.md` (F10 only) | M | Playwright: Home `.item h3` computes the reading family; `hyphens` on titles is `manual`; on the wide story `.timeline` top is less than 32 px below `.story-top` bottom; a focused chip's outline box lies inside the visible row (no clipping); the last marker is on the same line as the claim's last word (bounding boxes); Sources shows "Chile" or "Spanish" and never "CL" or "es", in EN and ES; each block error names its block. Existing axe run in both schemes and languages. Vitest for the dot-merge helper. |
| T2 | Story header says outlets, countries and when | **Pure fix** (information design; the data is already in `StoryDetail`) | `Story.tsx`, `lib.ts` (a sentence builder), `i18n.tsx`, `DESIGN.md` 5.2 | S | Vitest on the sentence builder (1 country named, 2 or more listed, wire difference stated only when it is greater than 0, ES plurals). Playwright: the fixture story header contains its outlet count, country names and first-report time. |
| T3 | Home: live stories first, short manifesto, countries link to Sources | Direction-dependent (Q3) | `Home.tsx`, `i18n.tsx`, `styles.css`, `Sources.tsx` (country anchors), `DESIGN.md` 5.14 | M | Update the Home Playwright tests (order of landmarks: h1, the stories h2, then the sources h2; the manifesto link). The existing failure-isolation tests stay green. axe. |
| T4 | The story's line and its once-only draw | Direction-dependent (Q4 for the motion) | new `components/StoryLine.tsx`, `MiniCoverage.tsx` (same grammar), `lib.ts` (reuses `coverageOf`), `styles.css`, `DESIGN.md` 5.1, 5.12, 7 | L | Vitest for positions (first and last dot at 0 and 100, a wire dot hollow, merge spacing). Playwright: the line is `aria-hidden`, and the sentence carries the same facts; with `reducedMotion: "reduce"` the computed animation is `none`; no overflow at 320 px; screenshot review in both schemes. |
| T5 | Palette and type tokens (Paper and Ink, Newsreader, one section-heading rule, tabular figures) | Direction-dependent (Q1, Q2) | `styles.css` tokens, `main.tsx` (font import), `package.json`, `theme.ts` (`COLORS.light`), `index.html` (`theme-color`), `THIRD-PARTY.md`, `DESIGN.md` 2.1, 2.3, 3, 12 | M | Contrast table recomputed in the same commit (a small script). The existing "palettes follow the system" and theme tests are updated to the new hex values. axe in both schemes. "Nothing leaves the page except the API" confirms the font is still self-hosted. CSP test. |
| T6 | Sources page grouped by country, with a country index | Mostly a fix (it builds on F6) | `Sources.tsx`, `lib.ts`, `styles.css`, `DESIGN.md` 5.4 | M | Playwright: the headings are countries in the interface language, the `#source-id` deep links still scroll to the profile, and a country anchor from the Home lands on its group. axe. |

Suggested order: T1, then T2 (these two can go now), then T5 and T4 together once Q1, Q2 and Q4 are answered, then T3 and T6. Per `CLAUDE.md`, T4 and T5 each touch more than one module, so each gets its own task document with this spec before work starts.

## 8. Questions only Javier can answer

1. **Cream:** may the light palette move from cream (`#F2EDE0`, your decision 12.1) to the cool Paper `#EEF0EE` of 5.1? Or keep cream?
2. **Reading font:** replace Source Serif 4 with Newsreader (OFL, self-hosted, made for news on screen)? Or keep Source Serif and only lighten the titles to weight 500?
3. **Home order:** may the live stories come before the manifesto, with the manifesto cut to one paragraph and a "How it works" link (the full text kept on that page)?
4. **One motion:** may the story's line draw itself once when a story opens (static with reduced motion), as the single exception to "no entrance animations"?
