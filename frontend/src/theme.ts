import { readStored, writeStored } from "./lib";

/** The palette choice: follow the system (default), or force light or dark (DESIGN.md 5.10). */
export const THEMES = ["system", "light", "dark"] as const;
export type Theme = (typeof THEMES)[number];

export const THEME_KEY = "now.theme";
const COLORS = { light: "#F2EDE0", dark: "#1E1E1E" } as const; // the --base of each palette

export function parseTheme(value: string | null): Theme {
  return (THEMES as readonly string[]).includes(value ?? "") ? (value as Theme) : "system";
}

export function nextTheme(theme: Theme): Theme {
  return THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
}

export const readTheme = (): Theme => parseTheme(readStored(THEME_KEY));

/** Put the choice on <html> (no attribute = the system's) and keep the browser bar colour in step. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") delete root.dataset.theme;
  else root.dataset.theme = theme;
  for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    const own = meta.media.includes("dark") ? "dark" : "light"; // what the system setting would pick
    meta.content = COLORS[theme === "system" ? own : theme];
  }
}

export function chooseTheme(theme: Theme): void {
  writeStored(THEME_KEY, theme);
  applyTheme(theme);
}
