import { useState } from "react";
import { useI18n } from "../i18n";
import { chooseTheme, nextTheme, readTheme, type Theme } from "../theme";

/** The icon shows the current choice: a half-filled circle (system), a sun, a moon. */
function Icon({ theme }: { theme: Theme }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
      {theme === "system" && (
        <>
          <circle cx="10" cy="10" r="6.5" />
          <path d="M10 3.5a6.5 6.5 0 0 1 0 13z" fill="currentColor" stroke="none" />
        </>
      )}
      {theme === "light" && (
        <>
          <circle cx="10" cy="10" r="3.4" />
          <path d="M10 2.2v1.8M10 16v1.8M2.2 10H4M16 10h1.8M4.5 4.5l1.3 1.3M14.2 14.2l1.3 1.3M4.5 15.5l1.3-1.3M14.2 5.8l1.3-1.3" />
        </>
      )}
      {theme === "dark" && <path d="M16.2 11.6A6.6 6.6 0 0 1 8.4 3.8a6.6 6.6 0 1 0 7.8 7.8z" />}
    </svg>
  );
}

/** One button that cycles system, light and dark (DESIGN.md 5.10). */
export function ThemeButton() {
  const { t } = useI18n();
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [announced, setAnnounced] = useState(false); // nothing is announced on load, only after a press
  const next = nextTheme(theme);
  const label = t("themeButton", { current: t(`theme_${theme}`), next: t(`theme_${next}`) });
  return (
    <>
      <button
        type="button"
        className="theme-button"
        aria-label={label}
        title={label}
        onClick={() => {
          chooseTheme(next);
          setTheme(next);
          setAnnounced(true);
        }}
      >
        <Icon theme={theme} />
      </button>
      <span className="visually-hidden" role="status">
        {announced ? t("themeIs", { current: t(`theme_${theme}`) }) : ""}
      </span>
    </>
  );
}
