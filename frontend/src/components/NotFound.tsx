import { Link } from "react-router-dom";
import { useI18n } from "../i18n";

/** The logo's line, stopping short of an empty place where its dot should be (DESIGN.md 5.18).
 *  Still on purpose: it is not a loader. Decoration; the heading below says what happened. */
function LostLine() {
  return (
    <svg className="lost-line" viewBox="0 0 320 48" aria-hidden="true" focusable="false">
      <line className="ll-line" x1="0" y1="24" x2="240" y2="24" />
      <circle className="ll-gap" cx="296" cy="24" r="22" />
    </svg>
  );
}

/** A page or a story that is not there: what happened, and the two ways on. */
export function NotFound({ title, hint }: { title: string; hint: string }) {
  const { t } = useI18n();
  return (
    <div className="not-found">
      <LostLine />
      <h1 className="page-title">{title}</h1>
      <p className="page-intro">{hint}</p>
      <p className="actions">
        <Link className="button primary" to="/digest">
          {t("homeCta")}
        </Link>
        <Link className="button" to="/">
          {t("goHome")}
        </Link>
      </p>
    </div>
  );
}
