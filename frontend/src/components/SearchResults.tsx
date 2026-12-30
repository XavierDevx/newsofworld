import { Link } from "react-router-dom";
import { formatEventDate } from "../context";
import { useI18n } from "../i18n";
import { everything, search } from "../news";
import { useApi } from "../useApi";
import { NewsList } from "./NewsList";
import { Show } from "./Remote";

const ROWS = 100;

export function SearchResults({ query }: { query: string }) {
  const { t, lang } = useI18n();
  const { state, reload } = useApi(everything, "everything");
  return (
    <Show state={state} retry={reload}>
      {(all) => {
        const found = search(query, all.items, all.names, all.dossiers);
        const events = found.events.length + found.facts.length;
        return (
          <>
            <p className="news-updated" role="status">
              {t("searchScope", { n: found.news.length + events })}
            </p>
            {all.failed.length ? (
              <p className="state error">
                {t("searchFailed", { names: all.failed.map((name) => t(`cat_${name}`)).join(", ") })}
              </p>
            ) : null}
            {events ? (
              <ul className="context-list">
                {found.events.map((d) => (
                  <li key={d.id}>
                    <Link to={`/context/${d.id}`}>{d.title[lang]}</Link>
                  </li>
                ))}
                {found.facts.map(({ dossier, event }) => (
                  <li key={`${dossier.id} ${event.id}`}>
                    <Link to={`/context/${dossier.id}`}>{event.line[lang]}</Link>
                    <p className="context-outlet">
                      {dossier.title[lang]}, {formatEventDate(event.date, lang)}
                    </p>
                  </li>
                ))}
              </ul>
            ) : null}
            {found.news.length ? <NewsList items={found.news.slice(0, ROWS)} names={all.names} /> : null}
            {found.news.length > ROWS ? <p className="end">{t("searchMore", { n: ROWS })}</p> : null}
            {found.news.length + events ? null : <p className="state">{t("searchNone")}</p>}
          </>
        );
      }}
    </Show>
  );
}
