import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import type { Section } from "../lib";

/** When the last 24 hours hold nothing, the next place to look (DESIGN.md 5.7). */
export function WeekLink({ section }: { section: Section }) {
  const { t } = useI18n();
  const query = section === "world" ? "?v=week" : `?s=${section}&v=week`;
  return (
    <p>
      <Link to={`/digest${query}`}>{t("seeWeek")}</Link>
    </p>
  );
}
