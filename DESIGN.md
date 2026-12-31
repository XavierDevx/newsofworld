# DESIGN.md: art direction for NOW

**Status: approved by Javier on 2026-12-09.** Task 10 of the plan is closed; Task 11 (the minimal front end) builds from this file. The decisions that come from Javier are marked **(Javier)**; the rest were proposed and approved by him. A change to this file is a deliberate act, recorded in its commit message.

## 1. Direction

A quiet reading tool. **(Javier)** Sober, in the spirit of Instapaper (text first, one column, almost no chrome) and Microsoft Fluent Design (layered surfaces, light, calm motion, clear focus). Sober colours, a page with fewer elements on screen, simple pieces.

The product's job is to let someone understand a story and check where each statement comes from. So the interface has one thing to show well: **text with its sources attached**. Everything else stays out of the way.

Principles:

1. **Text is the interface.** Headlines and summaries are set like a book page; controls are small and recede.
2. **One thing to read at a time.** Reading is one column on every screen size, and nothing competes with it: no dashboards, no card grids, no sidebar of widgets. On a wide screen (section 4) a list uses columns so the page is not mostly empty, and the story keeps its reading column with the sources panel beside it. *(Amended with the wide-screen layout; confirmed by Javier 2026-12-09.)* *(Since the entry screen design of 2026-12-29, section 5.20: the first screen is not reading but choosing, so it is a dense list in a web-page shape, with one event block above it. Reading a dossier keeps this principle.)*
3. **Provenance is visible but quiet.** Every claim ends with its source markers; a claim without a source says so in plain words. This is the one distinctive element of the interface (section 5.3).
4. **Fewer elements, not more styling.** Before adding a border, a badge or an icon, remove something else.
5. **Calm.** No entrance animations, no autoplay, no infinite scroll (the product rule: lists end, stories show 3 to 5 antecedents and an end of the road).

## 2. Colour **(Javier: two palettes, cream and grey)**

Two palettes, chosen by the system setting (`prefers-color-scheme`) unless the person picks one with the theme button of the header (5.10) **(Javier: first no control at all; on 2026-12-09 he asked for the button)**. Tokens are named by role, never by colour, so a component never says "cream".

### 2.1 Light: Crema

| Token | Hex | Role |
|---|---|---|
| `base` | `#F2EDE0` | page background (the "mica" layer) |
| `surface` | `#FAF7EF` | raised areas: the sticky header, a story's sources panel, menus |
| `sunken` | `#E9E3D3` | inputs, code, pressed states |
| `border` | `#D6CFBB` | dividers between list items (decorative only) |
| `border-strong` | `#8F8873` | the edge of an interactive control (3:1 or better) |
| `text` | `#292724` | body and headlines |
| `text-2` | `#5A554B` | secondary text, summaries in lists |
| `text-3` | `#6E685B` | metadata (time, source names) |
| `accent` | `#2F5573` | links, focus ring, the current tab |
| `accent-hover` | `#22425A` | links on hover and press |
| `no-source` | `#7F5200` | the "no source" label |
| `error` | `#9A3A32` | errors |

### 2.2 Dark: Grises

**(Javier: varied greys.)** The dark palette is a ladder of several greys, one per layer and role (`base`, `surface`, `sunken`, `border`, `border-strong` and three text tones), not one grey. Neutral greys with no colour cast, and no pure black: black on a bright phone screen is harsher than the page it replaces.

| Token | Hex | Role |
|---|---|---|
| `base` | `#1E1E1E` | page background |
| `surface` | `#272727` | raised areas |
| `sunken` | `#313131` | inputs, pressed states (the lightest layer is the one under your finger) |
| `border` | `#434343` | dividers |
| `border-strong` | `#7A7A7A` | the edge of an interactive control |
| `text` | `#E6E6E6` | body and headlines |
| `text-2` | `#B0B0B0` | secondary text |
| `text-3` | `#919191` | metadata |
| `accent` | `#8FB3D4` | links, focus ring, the current tab |
| `accent-hover` | `#B0CBE3` | links on hover and press |
| `no-source` | `#D9B061` | the "no source" label |
| `error` | `#E8938A` | errors |

### 2.3 Rules

- **One accent, a desaturated slate blue** (Fluent's family, without Fluent's saturation). It is the only coloured thing on a normal screen. No warm clay or terracotta accent, no gradient, no colour used as decoration.
- **Depth comes from tone, not shadow.** Layers step `base` to `surface` (and in dark, lighter means closer). A soft shadow is allowed only on a floating menu.
- **Colour never carries meaning alone.** "No source" is also text and a dashed underline; errors also have a message.
- **No left-right colour for sources, ever** (product invariant). Source type is text, not a hue.
- Measured contrast (WCAG 2.x, computed from the hex values above):

| Pair | Light | Dark |
|---|---|---|
| `text` on `base` | 12.7 | 13.4 |
| `text-2` on `base` | 6.3 | 7.7 |
| `text-3` on `base` | 4.7 | 5.3 |
| `text-3` on `surface` | 5.2 | 4.7 |
| `accent` on `base` | 6.7 | 7.6 |
| `no-source` on `base` | 5.8 | 8.2 |
| `error` on `base` | 5.9 | 7.1 |
| `text-2` on `sunken` (a pressed list row) | 5.8 | 6.0 |
| `border-strong` on `base` (a control's edge) | 3.0 | 3.9 |

`text-3` on `sunken` is 4.3 (light) and 4.1 (dark), under AA, so `text-3` is never placed on `sunken`: a pressed row steps its metadata up to `text-2`. A hovered button keeps its fill and takes the `text-2` edge.

Every text pair passes AA (4.5). If a hex changes, the table is recomputed in the same commit.

## 3. Typography

Two families with clearly different jobs.

- **Reading: Newsreader** (Production Type, SIL Open Font License; replaced Source Serif 4 on 2026-12-30), variable, **self-hosted** (no request to a font CDN: the interface must not tell a third party what people read). Used for story headlines, summaries, claims, and the reader view. It was drawn for reading news on screen, and its optical sizes go from 6 to 72.
- **Interface: the system UI face.** `"Segoe UI Variable", system-ui, sans-serif`. On Windows this is Fluent's own typeface; elsewhere it is the platform's. Nothing to download. Used for navigation, metadata, buttons and labels.

Scale (ratio about 1.2, in `rem`, so the reader's font-size setting is respected):

| Step | Size | Use |
|---|---|---|
| `s-1` | 0.8125 rem (13 px) | metadata |
| `s0` | 0.9375 rem (15 px) | interface text |
| `s1` | 1.125 rem (18 px) | reading text |
| `s2` | 1.375 rem (22 px) | list headlines |
| `s3` | 1.75 rem (28 px) | story headline |

- Reading text: line height 1.65 (a serif wants more air); interface text: 1.45.
- **Measure: 66 characters** (a column of about `36rem`), never beyond 75.
- Left-aligned, ragged right. No justification, no centred paragraphs.
- Sentence case everywhere. No all-caps labels, no tracking tricks, no accenting one word of a headline.
- Weights: regular and semibold only. Italic for the book-style cases (titles of works, quotes).

## 4. Layout

Mobile first (it ships as a PWA). A phone has one column. **On a wide screen (amended 2026-12-09 at Javier's request: the single centred column left the desktop mostly empty; confirmed by Javier 2026-12-09):** the lists use the width and the reading pages keep their measure.

- From 64 rem (1024 px): the page is up to 72 rem wide; the Digest list and the Sources profiles are in two columns, with a hairline under every item; a story is its claims in a 38 rem reading column with the Sources panel beside it (sticky below the header). From 90 rem (1440 px): the lists and profiles are in three columns, up to 86 rem.
- The reading measure is not given up: claims stay at 38 rem at most, and the reader and Settings stay at 36 rem, centred, at every width.
- The order in the document never changes (claims, then their sources, then other coverage): only the placement does, so a screen reader and the keyboard order are the same as on a phone.
- Lists read left to right, then down: the ranking is by row. There is no master-detail pane and no cards.

```
┌────────────────────────────────────────┐
│ NOW         Home  Digest  Settings     │  sticky, surface, 1px border
├────────────────────────────────────────┤
│                                        │
│   Headline of the first story          │  s2, serif
│   One-line summary in text-2.          │
│   5 distinct sources, 2 hours ago      │  s-1, text-3
│   ─────────────────────────────────    │  border
│   Headline of the second story         │
│   ...                                  │
│                                        │
│   That is everything for the last 24 h │  the end of the list
└────────────────────────────────────────┘
```

Story page:

```
│   Headline (s3, serif)                 │
│   5 distinct sources, updated 2 h      │
│                                        │
│   The quake struck at dawn.  [1][2]    │  claim, then its sources
│   A tsunami warning followed.  [3]     │
│   Casualty figures are unconfirmed.    │
│   no source                            │  dashed underline, no-source colour
│                                        │
│   ─ Sources ───────────────────────    │  surface panel
│   1  Reuters   The quake that...       │
│   2  El País   Un sismo de...          │
│   3  NHK       津波警報...             │
```

- Spacing on a 4 px base; the vertical rhythm between list items is 24 px, inside an item 8 px.
- Tap targets 44 px at least for controls (navigation, buttons, choices, the list item as one block). Links inside a list of sources are at least 24 px tall, and the citation marker `[n]` inside a paragraph is about 28 px wide and a line tall: WCAG 2.2 AA (2.5.8), because a 44 px marker would overlap the next line of the prose. *(Amended after the front-end review; confirmed by Javier 2026-12-09.)*
- No images in lists. A story has no thumbnail; the product reads text.
- Header: Home, Digest, Context (5.19, added 2026-12-29), Settings (Stories was merged into the Digest, 5.13; the Sources tab was replaced by the Home, 5.14, and the Sources page stays reachable from it). Nothing else. Settings is a page, not a menu (section 9.1).

## 5. Components (the vocabulary the front end is allowed)

Few, on purpose. A new component needs a reason written here first.

### 5.1 List item (amended 2026-12-09, Task 15: the row now says who covers the story and in what section)
Headline (serif `s2`), one-line summary (`text-2`), then three small things, all `text-3`/`text-2`:
1. **The outlets**: up to three names in order of first report, then "and N more" ("La Tercera, BBC, ADN and 4 more"; one outlet is just its name). The outlets are what separates a single-source item from a broad one at a glance.
2. **The metadata line**: distinct source count, age, the **section** when the page is not already that section and the story has one ("Business"; a story with no topic names none, a label that says "other" is noise), and the **countries**: "N countries" from two, the country's name for one ("Chile"). Joined with commas as before. The country is where the outlet is from, not where the event happened.
3. **A mini coverage bar** (Javier asked for it): the story timeline of 5.12 in one line, a thin track on the story's own time axis with a dot per article, hollow for a wire. Same drawing rules as 5.12 (decoration, `aria-hidden`; the text above says the same; none when there are fewer than two outlets or no time span). At most 24 dots; the bar is as wide as the text column up to 14rem and sits under the metadata line, so rows without it keep their rhythm.
Separated by a `border` hairline, not by cards. On hover or press the row takes the `sunken` tone (Fluent's "reveal", reduced to a background change).

### 5.2 Story header
Headline, then the metadata line. The count says **distinct** sources: "5 distinct sources". The word distinct is not dropped for brevity: it is what tells a count of origins from a count of outlets, because a wire republished by thirty outlets is one source. (Amended 2026-12-10: the word was "independent", which read as a claim about the outlets' editorial independence when the outlets are established media; the count only says the copies were taken out.)

Under the metadata line, one more line gives what the list row gives: the number of outlets, the countries by name (a single country alone, several as a count and a list) and the time of the first report. When there are fewer distinct sources than outlets it says why in the same line ("8 distinct sources: repeated texts count once"), so the two numbers on the page never seem to disagree. When the API sends `wire_outlet_count` above zero the line says it instead ("8 distinct sources: 2 outlets used a wire", or "1 outlet used a wire" alone when the numbers match); it is never derived from the other two numbers, and with no count there is no mention of a wire (Task 36). It is built only from counts and names the API sends (`outlet_count`, `countries`, `first_published_at`, `independent_sources`, `wire_outlet_count`); what the API does not send is left out.

### 5.3 Claim with source markers (the memorable element)
Each claim is a sentence in reading type followed by small bracketed markers (`[1]`, `[2]`) in `accent`, set in the interface face at `s-1`. A marker is a real link to the cited article. Numbers here are references, so numbering is information: they match the numbered list of sources below the claims. A claim without a source gets the label **no source** (dashed underline, `no-source` colour) and no marker. This is how the product's central rule becomes visible without a badge or an icon.

### 5.4 Sources panel
A `surface` block under the claims: marker number, outlet name, headline, as links. The source's editorial profile (ownership, type, line, with its provenance) opens from the outlet name as plain text on its own page, never as a score or colour.

### 5.5 End of the road
The last line of every list and every antecedent path is a plain sentence ("Nothing earlier on record for this story"). It is the visible form of "no infinite scroll".

### 5.6 Reader view
Article text from reader mode, in `s1` serif at the same measure. A single line says it is shown on demand and not stored, with the link to the original.

**Paused (Task 35, T6).** A build with `VITE_READER=off` (a host with no reader, such as the snapshot Worker) shows no "Read here" link on a story: the headline already links to the original. `/read` (an old link or a bookmark) says reading here is paused and to open the original from the story page, with the Back link of 5.16, no retry button and no request to the API. The address in the query string is never linked. Unset, the reader behaves as above.

### 5.7 Empty and error states
Say what happened and what to do, in one or two sentences, no apology, no illustration. "No stories in the last 24 hours. Check again later." / "Could not load stories. Try again." with a retry action.

**Why it failed (Task 36).** A request is given up after 15 seconds (30 for the reader). The message says what the visitor can act on: "You are offline. Check your connection." when the browser is offline; "The news service is not answering." for a timeout, no answer, a 5xx or a 404 that is not the API's own; else "Could not load this page. Try again." A story is "not found" only on the API's own 404 or 422. Pressing "Try again" moves the focus to the block it belongs to. An empty Today or Latest adds a link to the Week, with the same section.

**A tab left open (Task 36).** The ages on a list, the Home and a story are recomputed every minute; on return to the tab, data older than 15 minutes is loaded again without a loading state, and a failure keeps what was there.

### 5.8 Section filter (Task 13 and 14; Javier asked for the sections, the form was confirmed by him on 2026-12-09)
A row of plain links under the view selector of the Digest (5.13): World, Chile, Business, Technology, Health & Science, Film & TV, Sports (Mundo, Chile, Negocios, Tecnología, Salud y ciencia, Cine y TV, Deportes; "Health & Science" since Task 22: the link is still `?s=health`). World is every story except sport, which lives only in Sports (Javier, Task 14); Chile keeps its own sport. Each has a hairline `border` and the `text-2` colour; the current one is `accent`, semibold and with an `accent` border, and carries `aria-current="page"`. Not a second navigation bar and not a drop-down: it is a filter of the list below it, so it sits with the list, not in the header (the header stays Digest, Sources, Settings). Links, not buttons, because the choice lives in the address (`?s=business`) and survives a reload and the back button. Same 44 px tap height as the header links. An empty section uses the empty-state sentence of 5.7 with the section named ("No stories in Health for this period."). Choosing a section keeps the other query parameters and the keyboard focus on the link that was activated; an unknown `?s=` is replaced by the canonical address.

**Phone (amended 2026-12-09, Task 15; Javier: the row took two lines).** Below 64 rem the section row is a **single scrollable line**: the chips keep their size and never wrap, scroll-snap aligns them, the row bleeds to the page edge of its container so the next chip is **cut off at the edge** (the hint that there is more; no arrows, no gradient), and the current section is scrolled to the middle when the page loads or the section changes. From 64 rem (where the list page widens) all seven chips are visible and the row wraps as before. Chosen over a hamburger menu: hidden navigation is found about 20 % less and is about 15 % slower on mobile (Nielsen Norman Group), and a section is a filter of the list, not a destination. Scrolling is by touch or trackpad; for a keyboard every chip is a link, and focus scrolls it into view.

### 5.9 Header (amended 2026-12-09, Javier: the header changed behaviour between pages)
The header is the same on every route and every width (from 64 rem it also holds the weather, 5.17): logo at the left, the four links, then the theme button (5.10), in **one width** that does not depend on the page (the list width: 72 rem from 64 rem, 86 rem from 90 rem; narrower screens fill their width). The reader and Settings keep their 36 rem reading column *below* it; their text starts further in than the logo, which is the price of a header that never moves. It is sticky at every width, phones included. On a phone (up to 36 rem) it stays **one row** of about 60 px (the same height as on a desktop): the logo shows only its mark (the line and dot; the wordmark does not fit next to four links and a button), the links tighten (13 px type, 4 px padding, still 44 px tall) and nothing wraps. Measured with the test browser's fallback face, one row holds down to about 335 px in English and 355 px in Spanish (a 360 px phone is fine in both); on a narrower screen the header wraps to two rows (about 110 px) and stays sticky: an accepted limit. Order in the document: logo, nav, theme button.

### 5.10 Theme button
One icon button at the end of the header that cycles **system, light, dark**. The icon shows the current choice (a half-filled circle for system, a sun for light, a moon for dark); its accessible name says the current choice and what a press does ("Theme: dark. Switch to system"), and a visually hidden live region announces the new choice after a press. 44 px square, the same focus ring as the links. The choice is stored on the device (`now.theme`); no choice means the system setting, as before. It sets `data-theme` on `<html>`; both palettes are the ones of section 2 and nothing else changes. A person who forces light on a dark system may see one dark frame before the script runs (the script is the bundle, because the policy forbids inline scripts).

### 5.11 Footer
Same width as the header. Two lines of licence, each with a link to the licence text (code: PolyForm Noncommercial 1.0.0; documentation and source registry: CC BY-NC-SA 4.0) and a **GitHub** link styled as a control (border, 44 px tall, the GitHub mark and the word) that opens the repository in a new tab, with a visually hidden "(opens in a new tab)". It sits at the bottom of the page (a short page does not leave it in the middle of the screen) and is in the document after the main content. No other links.

### 5.12 Coverage timeline (story page)
A section between the sources panel and "Other coverage", titled "How the coverage spread". One row per outlet (an outlet's section feeds are one, under the outlet's name; Task 36), ordered by its first article: the outlet's name, the time of its first article after the story's first report ("first report", "+35 min", "+2 h 10 min"), and a track on a shared time axis with a dot per article. A **hollow dot** is an article credited to a wire agency (the republished wire); a filled dot is the outlet's own text; a one-line key says so only when a hollow dot is present. The axis ends are labelled with the time of the first and the last article. It uses only what the story already carries (outlet, time, agency), so it shows how the news spread and not its antecedents (that is Phase 2). Shown only when at least two outlets have a dated article and the span is not zero; at most 10 outlets, with "and N more". The dots are decoration: each row's text carries the same facts for a screen reader. 

### 5.13 View selector (Task 15; Javier asked to merge Digest and Stories and filter by immediacy or relevance; the three modes were chosen by him on 2026-12-09)
Digest and Stories were the same page with another window (24 h, top 20 against 7 days, top 50), so they are one page, the **Digest**, with a selector above the section row of 5.8: **Today** (the last 24 hours, by how widely and how recently it is covered; the old Digest), **Latest** (the last 24 hours, newest report first), **Week** (the last 7 days, the same ranking; the old Stories). Immediacy is Latest, relevance is Today and Week. A segmented control of three links sharing one hairline border, the current one `sunken` with `accent` text and semibold and `aria-current="page"`; links, not buttons, for the same reason as 5.8 (the choice lives in the address: Today has none, `?v=latest`, `?v=week`; the section keeps `?s=`; changing one keeps the other). Each segment is at least 44 px high and they share the width on a phone. The title stays "Digest", the intro under it changes with the view and says what the order is. Every view ends with the "end of the road" marker (5.5): the lists are finite. The header drops its "Stories" link; the old address `/stories` redirects to `/digest?v=week`.

**Old news (Task 35, T7).** The public site is served from snapshots, so the list can be older than it looks. When the list answer says it was published more than **9 hours** ago (the 7 quiet hours, the 90-minute publish cadence and some slack), the Digest shows one plain line above the list in `text-3`, the metadata style: "News last updated N hours ago" / "Noticias actualizadas por última vez hace N horas", with N the whole hours. No line at or below that age, and none when the answer does not say when it was published (a live API). No colour, icon or banner. Only the Digest shows it, not the Home.

### 5.14 Home (Task 17; Javier asked for a manifesto and a summary of the sources in place of the Sources tab)
`/` is the Home, in the reading column (36 rem) like Settings. In order: the headline (serif, `s3`, 2.5 rem from 36 rem), the manifesto, a primary button to the Digest, **the day's top stories**, the sources summary, and a link to the full list. **The manifesto** is five short paragraphs in the reading face (`read`), each one a sentence or two, no list and no numbers (they are not a sequence): the same event arrives through many outlets, and NOW shows who reported it, in what order and from where; distinct sources are counted, not copies; every claim in a summary links to its article or says "no source"; outlets are not placed on a left-right scale, each has a profile that says how *we* describe its editorial line (the profiles are drafts, not the outlets' own words); NOW links and never copies. It says only what exists today: it does not promise antecedent chains (Phase 2). **The day's top stories** (Javier, 2026-12-10: the Home should carry live content, as a summary of the latest stories, not a ticker or news ribbon): an h2 "Top stories today" and the first five rows of the Digest's "Today" list (`/digest`, no extra endpoint), drawn by the same list item as the Digest (5.1) with the title one level down (h3) because it sits under the section's h2. Nothing is typed in: the rows are the primary article's own extract and the counts, as in the Digest, so the citation rule is not touched (no model claim appears without its marker). A link "All of today's stories" goes to `/digest`. If `/digest` fails the block says so with a retry named after the block ("Try again: Top stories today", because two blocks can fail at once) and the rest of the Home still shows; with no stories it says what the Digest says. **The sources summary** is built from `/sources`, never typed in: "92 outlets in 30 countries, in 3 languages" (a feed that is a section of another feed's outlet, `outlet` in the registry, is not counted again), then the countries as a wrapping list, each with its number of outlets (the country's name in the interface language, the count in `text-3`). No logos: they are the outlets' trademarks and artwork and the repository holds no third-party material. "All sources and their profiles" links to `/sources`, which is not in the header but is linked from here and from every outlet name on a story. If `/sources` fails the manifesto and the button still show and the block says so with a retry. Old addresses `/?s=` and `/?v=` redirect to `/digest`; any other query (a campaign tag) stays on the Home.

### 5.15 Loading (Task 17)
Two places, one drawing: the line of the logo drawn from left to right, then the dot. **The splash** is static markup in `index.html` inside `#root`, so it shows before any script runs and is replaced when the app mounts; centred in the window on the `base` tone, with the word "Loading" visually hidden (a live region). **The page loader** is the same drawing, smaller, above the "Loading…" line, in place of the bare text while a page waits for the API. One loop of about 1.6 s; with `prefers-reduced-motion` the drawing is still and complete. It uses no inline style or script (CSP). With JavaScript off the splash gives way to "NOW needs JavaScript."; when the script never runs, "Still loading? Reload the page." appears after 15 seconds (both in English and Spanish).

### 5.16 Back link (Task 18; Javier: reading a story gave no obvious way back)

A quiet link at the top of every page opened *from* another: the story and the reader. A chevron and "Back" ("Volver"), in `text-2`, on the `sunken` tone when hovered, one line above the title, with the same 44 px tap height as the header links; the chevron hangs 4 px into the margin so the arrow, not the word, is what lines up with the text below. The Sources page has it too (Task 36; with nothing to step back to it goes to the Home), and arriving on a named profile moves the focus to its heading. It is shown in every state of the page (loading, error, not found), because that is when a reader most needs a way out. On a wide screen it takes its own row above both columns of the story. It steps back in the browser's history, so the list comes back with the view and the section it had (`?v=`, `?s=`); when the tab started on that page (a pasted link, a bookmark) there is nothing to step back to and it goes to the Digest. It stays a real link to the Digest, so "open in a new tab" and a modified click keep working. The header does not change: the Back link is a way out of a page, not a destination. Not done: the list does not yet return to the scroll position it was left at (see the task document).

### 5.17 Weather (Task 19; Javier asked for it in the header, with the city, the minimum and maximum and a small icon; the three decisions below were taken by him on 2026-12-09)

One quiet link, in the style of the header links: a small icon, the city and "12°/21°" (today's minimum and maximum, in °C, whole degrees; the unit is not a setting yet). **Where:** on a screen of 64 rem or more it sits in the header between the links and the theme button; on a narrower one it moves to a one-line strip right under the header, which scrolls away with the page so the header stays one row (5.9). The line is 64 rem and not the 36 rem of the other phone rules because from 36 to 64 rem the header is only the width of the reading column (36 rem), where the logo, three links, a city and the theme button do not fit one row (the first version, with the line at 48 rem, passed here and failed in CI, whose font is wider: the header content ran past its column and moved from page to page with the width of the current link). The strip lines up with the page column under it. In the header the city gives way first (an ellipsis from 7 rem). **What it is:** a link to Settings, Weather (`/settings#weather`), where the place is chosen; nothing is configured in the header itself. With no place it reads "Add weather". **The place** is chosen in Settings by searching for a city by name (Open-Meteo's geocoding) or with "Use my location" (the browser asks permission; a second service, BigDataCloud, names the city; if it fails the place is called "Your location" and still works). It is kept only in this browser (`localStorage`, `now.place`), with coordinates rounded to two decimals, and a stored value that is not a valid place is ignored. **Data:** today's row of Open-Meteo's forecast (one request per page load and per change); a failure or a shape it does not know leaves the city with "—" and "weather unavailable" for assistive technology, and nothing else on the page depends on it. **Icons:** eight drawings of our own in the stroke style of the theme button (clear, partly cloudy, cloudy, fog, drizzle, rain, snow, thunderstorm; a code we do not know gets the cloud and no sky name), not third-party artwork. **Accessibility:** one spoken sentence in one piece ("Partly cloudy, Santiago, minimum 12°, maximum 21°"), the drawn pieces hidden from it, a 44 px target. **Privacy (the price of the first decision):** the browser calls Open-Meteo and BigDataCloud directly, so they receive the visitor's IP address and the coordinates and this site's servers never do; the call carries no cookies and no referrer, nothing is called until a place is chosen, and Settings says so. This opened the CSP (`connect-src` lists exactly three hosts) and the Permissions-Policy (`geolocation=(self)`).

### 5.18 Not found (Task 36)

An address that leads nowhere, or a story the API does not have (404, or 422 for an id that is not a number). One drawing, then an `h1` that says what is missing ("This page does not exist." / "This story does not exist."), one sentence on why it may be, and two ways on: "Read today's digest" (the primary button, the same name as on the Home) and "Go to Home". The drawing is the logo's line (5.15, the idea of Task 34 section 5) stopping short of an empty dashed circle where its dot should be. It is the one exception to the "no illustration" of 5.7, and only here: no other empty or error state gets a drawing. It is `aria-hidden`, uses `text` and `text-3`, and never moves. The document title is "Page not found" or "Story not found". A story keeps its Back link (5.16); an error that a retry could fix keeps the state of 5.7. The host serves `index.html` with status 200 for any path (`netlify.toml`), so this is a screen of the app, not an HTTP 404.

**Spanish names (Task 36).** The Digest page is "Portada" in Spanish, so that "Resumen" means only a story's summary. An outlet with no country of its own reads "International" / "Internacional". A link that opens a new tab says so to a screen reader.

### 5.19 Context pages (design `docs/superpowers/specs/2026-12-29-now-context-design.md`, approved by Javier 2026-12-29)
`/context` lists the dossiers; `/context/:id` shows one. It departs from the one-column rule of section 1 on purpose: the job here is to see how facts follow one another and what they connect to.

- **Timeline**: the facts oldest first on one horizontal line, the current fact last with a larger mark; choosing one shows it below with its relation and, beside or under it, the news that supports it. The line holds facts only: a dossier's gaps are not drawn (Javier, 2026-12-31). The line scrolls inside itself, never the page, and opens at its current end.
- **Concept graph**: the event in the centre, its concepts around it (solid line), and the other events they lead to (dashed line). The same information is reachable as buttons and text.
- A draft says so under the title, in the `no-source` colour. Unconfirmed notes say that no source supports them.

### 5.20 Entry screen (design `docs/superpowers/specs/2026-12-29-now-entry-screen-design.md`, approved by Javier 2026-12-29)

`/` is the one screen, and it replaces the Home (5.14), the Digest and the story pages. Where this differs from sections 1, 3 and 4, this wins: the screen is denser than a reading page, its headlines are in the reading serif (since 2026-12-30, so that they read as news), and news rows sit in two columns on a wide screen (one on a phone). Top to bottom: the event block, the category filters (one scrollable line below the wide layout), when the list was updated, the rows, and the line that says where the list ends.

The header holds NOW, the search box, the ES/EN button, the theme button and the settings link, and no page names; it replaces the header of 5.9. The weather (5.17) leaves the header and is shown in Settings, with a short "About" that replaces the manifesto. Saved addresses of removed screens land on `/`.

**Filters and actions (2026-12-30, Javier chose "A, text" from two mock-ups).** They speak the language of the headlines, not of an application: no box. A category filter is the kicker's small capitals; the current one is in `text`, semibold and underlined. An action ("See how we got here", and on a context page the two views) is italic text in the reading serif, underlined, in `accent`; the chosen view is in `text` and semibold. Both keep a 44 px target and the focus ring. This replaces, on these two screens, the bordered chips of 5.8. Accepted cost: an action looks like a link.

A news row is a kicker (category, outlet, age and, when it differs from the interface's, the language code, in small capitals), the title that links out, and an "Excerpt" button after it that opens the publisher's short excerpt. The order on screen is the order in the page, so keyboard and screen reader follow it. No images, no cards. Colour, focus, 44 px targets, "no source" and finite lists are unchanged.

## 6. What is taken from Fluent, and what is not

Taken: layered surfaces (`base`, `surface`, `sunken`); a translucent sticky header (a light `backdrop-filter` blur over `surface`, the only "acrylic" in the product); rounded corners (4 px on controls, 8 px on panels, nothing larger); a clear 2 px focus ring in `accent`; short decelerating motion; the system typeface.

Not taken: heavy acrylic, reveal gradients that follow the pointer, depth shadows, icon-heavy navigation, pill buttons. They add elements and the brief asks for fewer.

## 7. Motion

Only motion that answers a person's action: a menu opening, a row taking its pressed tone, the palette following a change of the system theme. 120 to 160 ms, easing `cubic-bezier(0.1, 0.9, 0.2, 1)` (Fluent's decelerate). No entrance animations, no scroll effects, no parallax. `prefers-reduced-motion` removes all of it.

## 8. Quality floor

- WCAG AA for text (section 2.3), visible keyboard focus on every interactive element, tap targets as in section 4.
- Respects the reader's font size (rem everywhere) and browser zoom to 200 %.
- Works with the keyboard alone and with a screen reader: markers are links with a text name ("source 1: Reuters, The quake that..."), not a bare "[1]".
- Fast on a bad connection: no web fonts beyond the two self-hosted files, no images in lists, no client framework required for the first view.
- All claim text is escaped by the front end (the API returns plain text; this is the second layer of the claim-sanitising rule recorded in the review ledger).

## 9. Voice

Sentence case, plain verbs, specific. Name things as people understand them ("sources", "stories", "digest"), not as the system builds them. An action keeps its name through the flow. No exclamation marks, no sales language, no arrows appended to links, no "WORD — fragment" labels, no meta strings joined with middle dots (use a comma: "5 distinct sources, 2 hours ago").

### 9.1 Language **(Javier)**

Three independent settings, all on the Settings page, all stored on the device (no account):

- **Interface language:** English or Spanish. It changes every label, message and date format, and nothing else.
- **Summary language (Task 16; Javier asked for it on 2026-12-09):** English or Spanish, a second radio group under the interface language with the same form. It is its own setting: it follows the interface language until the reader chooses, and after that it does not. It decides which version of the claims the story page asks for (`?lang=`); the claims carry the `lang` the API reports, so a Spanish interface with English summaries (or the reverse) is read correctly by a screen reader. A story with no summary in the chosen language yet is shown in English and a one-line note says so (a Spanish summary is written by the worker, never at read time). The group has a one-line note under it saying the same.
- **News languages:** English, Spanish, or both. It decides which articles and stories are shown, **whatever the interface language is**: someone can read the interface in Spanish and receive English news, or the reverse. The registry also holds seven Portuguese-language outlets (Brazil and Portugal; Task 13, beyond the literal English and Spanish request): the filter has no place for `pt` yet, so when it is built Javier decides whether Portuguese is a third choice or the entries are dropped.

Rules for the front end: every translated string comes from one catalogue per language (no copy inside components); each headline, summary and claim carries a `lang` attribute with the language of that text, so a screen reader pronounces it correctly and the browser picks hyphenation and a fallback face; the default interface language follows the browser, the default news languages are both. Spanish copy follows the same voice rules (sentence case, plain verbs). Newsreader covers both languages; a headline in another script (for example Japanese or Arabic, which the clustering can bring into a story) falls back to the system face through its `lang`.

**Summaries in two languages (Task 16, `docs/tasks/task-16-summary-language.md`):** what a person reads is never sent to an LLM, so a Spanish summary cannot be produced on request: the worker writes the English and the Spanish version of every claim in the same call, with the same citations, and the API serves the one asked for. Until a story has been rebuilt with the new prompt it has English only.

## 10. Logo constraints (for the logo that follows this file)

A wordmark first: **NOW** set in the reading serif or drawn to match it, single colour, so it works in `text` on cream and in `text` on grey with no variant. An optional small mark must hold up at 16 px (favicon). No gradient, no globe, no newspaper clichés. Delivered as SVG. Its licence is stated separately from the code and documentation licences.

## 11. Rejected on purpose

- Card grids with equal rounded cards and soft shadows.
- A terracotta, acid-green or vermilion accent; gradients; glassmorphism beyond the header.
- Broadsheet columns and hairline-ruled newspaper pastiche (the product is single-column).
- A tracked all-caps label above every heading; numbered markers on content that is not a sequence.
- Stock photography, illustration, emoji as icons.

## 12. Decisions (all approved by Javier, 2026-12-09)

1. **Palettes:** cream for the light mode; varied greys for the dark mode.
2. **Accent:** desaturated slate blue, the only colour.
3. **Reading serif:** Newsreader, self-hosted (Source Serif 4 until 2026-12-30).
4. **Language:** interface language selectable (English or Spanish), independent of the news languages (English, Spanish, or both), section 9.1.
5. **Theme:** follows the system unless the person picks system, light or dark with the header button (5.10; Javier asked for the button on 2026-12-09, replacing "no manual control").
6. **Section filter** (Task 13 and 14, 2026-12-09): the row of 5.8; confirmed by Javier.
7. **Wide screens** (2026-12-09, Javier's request): columns for lists and profiles, the story's sources beside its claims, reading pages keep the measure (section 4). This reverses the original "the emptiness is deliberate"; confirmed by Javier the form.
8. **Header, footer and coverage timeline** (2026-12-09, Javier's request after using the site): one header width and sticky at every width, one row on a phone (5.9); a footer with the licences and a GitHub link (5.11); a timeline of how the coverage spread on the story page (5.12), Javier's "grafo de la noticia" in the part the data supports today; the antecedent graph stays Phase 2.

Open, outside this file: the language of the summaries (end of section 9.1) needs a task document before any work on it.
