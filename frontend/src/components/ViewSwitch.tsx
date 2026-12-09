import { Link, useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { VIEWS, type View } from "../lib";

/** Today / Latest / Week (DESIGN.md 5.13): a segmented control of plain links. The choice lives in
 *  the address (`?v=`, none for Today), so it survives a reload and the back button; the section
 *  and any other parameter are kept. */
export function ViewSwitch({ current }: { current: View }) {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const hrefFor = (view: View) => {
    const next = new URLSearchParams(params);
    if (view === "today") next.delete("v");
    else next.set("v", view);
    const query = next.toString();
    return { search: query ? `?${query}` : "" };
  };
  return (
    <nav className="views" aria-label={t("viewsLabel")}>
      <ul>
        {VIEWS.map((view) => (
          <li key={view}>
            <Link to={hrefFor(view)} aria-current={view === current ? "page" : undefined}>
              {t(`view_${view}`)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
