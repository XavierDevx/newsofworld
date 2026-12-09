# Task 18: a Back link on the story and the reader

## Javier's literal request (2026-12-09)

> "Quisiera un boton para retroceder cada vez que se lee una nota, no es intuitivo el uso actual."

## Why it is a small task

Front end only: one component, two pages, a style, DESIGN.md 5.16. No API, schema, registry or policy.

## Decisions

1. **Where.** The story page and the reader ("every time a note is read"). Not on lists, Home, Settings or Sources: they are destinations in the header, not pages opened from another.
2. **What it does.** Steps back in the browser's history when the app has an earlier page (`history.state.idx > 0`, the router's own counter), so the list returns with its view and section. When the tab started on the page, it goes to `/digest`. A plain `Link` to `/digest` underneath, so a middle click, "open in a new tab" and a Ctrl/Cmd/Shift click are the browser's.
3. **Always visible.** It is outside the loading/error/not-found switch of the page, so a failed story still has a way out.
4. **Layout.** On a wide screen the story page is a two-column grid; the Back link takes the first row across both columns and the claims and sources moved to the second row.
5. **Label.** "Back" / "Volver", with a chevron. Not "Back to the Digest": it can return to a list with another view, or to the story from the reader.

## Tests

45 unit (`canGoBack`), 87 end to end (7 new): returns to `/digest?v=latest&s=business` from a list; a pasted link falls back to the Digest; the reader returns to its story; present while loading, failing and not found; 44 px, first in the page for the keyboard, "Volver" in Spanish, Enter works; no overlap with the claims or the sources panel at 390, 1024 and 1440 px, no overflow; a Ctrl click does not move the tab. Mutation-checked: never step back, always step back, hijack modified clicks, `idx > -1`: all four are caught.

## Not done, and why

**The list does not return to where it was scrolled.** Going back to a long list lands at its top, because every route change scrolls to the top (`RouteChange` in `Layout.tsx`) and the list loads after the page is shown, so the browser cannot restore the position by itself. The Back link is correct (same view, same section), but a reader who was twenty rows down is at row one. Fixing it means remembering the scroll position per history entry and restoring it once the list has rendered. It was not asked for; Javier to decide.
