import { useEffect, useRef } from "react";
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
  const list = useRef<HTMLUListElement>(null);
  // On a phone the row scrolls (DESIGN.md 5.8): keep the current section in the middle of it. Set
  // scrollLeft directly: scrollIntoView could also move the page.
  useEffect(() => {
    const row = list.current;
    const chip = row?.querySelector<HTMLElement>('a[aria-current="page"]');
    if (!row || !chip) return;
    row.scrollLeft = chip.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2;
  }, [current]);
  return (
    <nav className="sections" aria-label={t("sectionsLabel")}>
      <ul ref={list}>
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
