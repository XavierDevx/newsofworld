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
export function Loading({ heading }: { heading?: boolean }) {
  const { t } = useI18n();
  return (
    <div className="loading" role="status">
      {/* a page with no title of its own yet still has its h1 */}
      {heading ? <h1 className="visually-hidden">{t("loading")}</h1> : null}
      <LoadingMark small />
      <p className="state" aria-hidden={heading || undefined}>
        {t("loading")}
      </p>
    </div>
  );
}
