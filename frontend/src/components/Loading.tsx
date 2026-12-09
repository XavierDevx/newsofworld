import { useI18n } from "../i18n";

/** The line and the dot of the logo drawing themselves (DESIGN.md 5.15). The same markup is the
 *  splash in index.html, so the two look like one screen. */
export function LoadingMark({ small = false }: { small?: boolean }) {
  return (
    <svg className={small ? "loading-mark small" : "loading-mark"} viewBox="0 0 160 60" aria-hidden="true" focusable="false">
      <line className="lm-line" x1="4" y1="30" x2="110" y2="30" />
      <circle className="lm-dot" cx="132" cy="30" r="22" />
    </svg>
  );
}

/** What a page shows while it waits for the API. */
export function Loading() {
  const { t } = useI18n();
  return (
    <div className="loading" role="status">
      <LoadingMark small />
      <p className="state">{t("loading")}</p>
    </div>
  );
}
