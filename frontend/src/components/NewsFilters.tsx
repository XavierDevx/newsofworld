import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { CATEGORIES, type Filter } from "../news";

const FILTERS: Filter[] = ["all", "eventos", ...CATEGORIES];

export function NewsFilters({ current }: { current: Filter }) {
  const { t } = useI18n();
  return (
    <nav className="sections" aria-label={t("categoriesLabel")}>
      <ul>
        {FILTERS.map((filter) => (
          <li key={filter}>
            <Link to={filter === "all" ? "/" : `/?c=${filter}`} aria-current={filter === current ? "page" : undefined}>
              {t(`cat_${filter}`)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
