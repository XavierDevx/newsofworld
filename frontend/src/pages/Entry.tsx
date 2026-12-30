import { useDeferredValue } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { EventStrip } from "../components/EventStrip";
import { NewsFilters } from "../components/NewsFilters";
import { NewsList } from "../components/NewsList";
import { Show } from "../components/Remote";
import { SearchResults } from "../components/SearchResults";
import { formatEventDate, loadIndex } from "../context";
import { useI18n } from "../i18n";
import { relativeTime } from "../lib";
import { loadNews, loadSources, loadStatus, parseFilter, type Category, type NewsStatus } from "../news";
import { useApi, type Remote } from "../useApi";
import { useTitle } from "../useTitle";

/** The one screen (entry screen design, 2026-12-29). */
export function EntryPage() {
  const { t } = useI18n();
  useTitle("");
  const [params] = useSearchParams();
  const filter = parseFilter(params.get("c"));
  // drawing a long result list must not hold up the typing
  const query = useDeferredValue((params.get("q") ?? "").trim());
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
            <p className="news-updated">
              {t("newsUpdated", { age: relativeTime(status.state.data.at, new Date(), lang) })}
              {Date.now() - Date.parse(status.state.data.at) > STALE_MS ? <strong> {t("newsStale")}</strong> : null}
            </p>
          ) : null}
          {status.state.status === "error" ? <p className="news-updated">{t("newsUpdatedUnknown")}</p> : null}
          {items.length ? <NewsList items={items} names={names} /> : <p className="state">{t("newsEmpty")}</p>}
          {items.length ? <End shown={items.length} cap={name === "latest" ? 100 : 200} status={status.state} /> : null}
        </>
      )}
    </Show>
  );
}

/** The job runs every two hours, and its schedule slips; past this something is wrong. */
const STALE_MS = 6 * 3_600_000;

/** How the list ends, saying only what is known: a cut list and a missed feed are not "everything". */
function End({ shown, cap, status }: { shown: number; cap: number; status: Remote<NewsStatus> }) {
  const { t } = useI18n();
  if (shown >= cap) return <p className="end">{t("newsCut", { n: cap })}</p>;
  if (status.status !== "ok") return null;
  const { failed, at } = status.data;
  if (failed.length)
    return (
      <p className="end">
        {t("newsPartial", { n: failed.length })} <Link to="/sources">{t("newsPartialWhich")}</Link>
      </p>
    );
  return Date.now() - Date.parse(at) > STALE_MS ? null : <p className="end">{t("newsEnd")}</p>;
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
