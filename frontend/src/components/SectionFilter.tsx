import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { SECTIONS, type Section } from "../lib";

/** The sections of a list page. Plain links: the choice lives in the address (`?s=`), so it
 *  survives a reload and the back button, and it works without any script state. */
export function SectionFilter({ current }: { current: Section }) {
  const { t } = useI18n();
  return (
    <nav className="sections" aria-label={t("sectionsLabel")}>
      <ul>
        {SECTIONS.map((section) => (
          <li key={section}>
            <Link
              to={{ search: section === "world" ? "" : `?s=${section}` }}
              aria-current={section === current ? "true" : undefined}
            >
              {t(`section_${section}`)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
