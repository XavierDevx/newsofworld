import { Link, useSearchParams } from "react-router-dom";
import { EventStrip } from "../components/EventStrip";
import { NewsFilters } from "../components/NewsFilters";
import { NewsList } from "../components/NewsList";
import { Show } from "../components/Remote";
import { SearchResults } from "../components/SearchResults";
import { formatEventDate, loadIndex } from "../context";
import { useI18n } from "../i18n";
import { relativeTime } from "../lib";
import { loadNews, loadSources, loadStatus, parseFilter, type Category } from "../news";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

/** The one screen (entry screen design, 2026-12-29). */
export function EntryPage() {
  const { t } = useI18n();
  useTitle("");
  const [params] = useSearchParams();
  const filter = parseFilter(params.get("c"));
  const query = (params.get("q") ?? "").trim();
  return (
    <>
      <h1 className="visually-hidden">{t("newsTitle")}</h1>
      {query ? (
        <SearchResults query={query} />
      ) : (
        <>
          <EventStrip />
          <NewsFilters current={filter} />
          {filter === "eventos" ? <Events /> : <News key={filter} name={filter === "all" ? "latest" : filter} />}
        </>
      )}
    </>
  );
}

function News({ name }: { name: "latest" | Category }) {
  const { t, lang } = useI18n();
  const news = useApi((signal) => loadNews(name, signal), `news ${name}`, { refresh: true });
  const status = useApi(loadStatus, "news status", { refresh: true });
  const sources = useApi(loadSources, "news sources");
  // without the profiles the rows still show, with the source's id
  const names = new Map(sources.state.status === "ok" ? sources.state.data.map((s) => [s.id, s.name]) : []);
  return (
    <Show state={news.state} retry={news.reload} what={t("newsError")}>
      {(items) => (
        <>
          {status.state.status === "ok" ? (
            <p className="news-updated">{t("newsUpdated", { age: relativeTime(status.state.data.at, new Date(), lang) })}</p>
          ) : null}
          {items.length ? <NewsList items={items} names={names} /> : <p className="state">{t("newsEmpty")}</p>}
          {items.length ? <p className="end">{t("newsEnd")}</p> : null}
        </>
      )}
    </Show>
  );
}

function Events() {
  const { t, lang } = useI18n();
  const { state, reload } = useApi(loadIndex, "context index");
  return (
    <Show state={state} retry={reload}>
      {(dossiers) =>
        dossiers.length ? (
          <ul className="context-list">
            {dossiers.map((d) => (
              <li key={d.id}>
                <Link to={`/context/${d.id}`}>{d.title[lang]}</Link>
                <p className="context-outlet">{t("contextAsOf", { date: formatEventDate(d.as_of, lang) })}</p>
                {d.draft ? <p className="context-draft">{t("contextDraft")}</p> : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="state">{t("contextEmpty")}</p>
        )
      }
    </Show>
  );
}
