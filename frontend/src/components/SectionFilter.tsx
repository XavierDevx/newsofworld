import { Link, useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { SECTIONS, type Section } from "../lib";

/** The sections of a list page. Plain links: the choice lives in the address (`?s=`), so it
 *  survives a reload and the back button, and it works without any script state. Other query
 *  parameters are kept; the default section has no `s`. */
export function SectionFilter({ current }: { current: Section }) {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const hrefFor = (section: Section) => {
    const next = new URLSearchParams(params);
    if (section === "world") next.delete("s");
    else next.set("s", section);
    const query = next.toString();
    return { search: query ? `?${query}` : "" };
  };
  return (
    <nav className="sections" aria-label={t("sectionsLabel")}>
      <ul>
        {SECTIONS.map((section) => (
          <li key={section}>
            <Link to={hrefFor(section)} aria-current={section === current ? "page" : undefined}>
              {t(`section_${section}`)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
