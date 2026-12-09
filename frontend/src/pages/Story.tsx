import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { Show } from "../components/Remote";
import { useI18n } from "../i18n";
import { citedSources, relativeTime } from "../lib";
import type { Article, StoryDetail } from "../types";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";
import { independentLabel } from "./StoryList";

function Outlet({ article }: { article: Article }) {
  return <Link to={`/sources#${encodeURIComponent(article.source.id)}`}>{article.source.name}</Link>;
}

function ReadHere({ article }: { article: Article }) {
  const { t } = useI18n();
  if (article.source.access_policy === "link_only") return null;
  return (
    <Link className="read-here" to={`/read?url=${encodeURIComponent(article.url)}`}>
      {t("readHere")}
    </Link>
  );
}

function ArticleLink({ article }: { article: Article }) {
  return (
    <a
      className="headline"
      href={article.url}
      target="_blank"
      rel="noopener noreferrer"
      lang={article.source.language ?? undefined}
    >
      {article.title}
    </a>
  );
}

function StoryBody({ story }: { story: StoryDetail }) {
  const { t, lang } = useI18n();
  const claims = story.summary?.claims ?? [];
  const { numbers, cited, other } = citedSources(story.summary, story.articles);
  const articleLang = story.primary_article.source.language ?? undefined;

  return (
    <>
      <div>
        <h1 className="page-title" lang={articleLang}>
          {story.title}
        </h1>
        <p className="meta" style={{ marginTop: "0.5rem" }}>
          {independentLabel(t, story.independent_sources)},{" "}
          {t("storyUpdated", { time: relativeTime(story.last_published_at, new Date(), lang) })}
        </p>
      </div>

      {claims.length === 0 ? (
        <p className="state">{t("noSummary")}</p>
      ) : (
        <div className="claims" data-testid="claims">
          {claims.map((claim, index) => (
            <p className="read" key={index}>
              {claim.text}
              {claim.supported ? (
                claim.article_ids.map((id) => {
                  const article = story.articles.find((a) => a.id === id);
                  const n = numbers.get(id);
                  if (!article || n === undefined) return null;
                  return (
                    <a
                      key={id}
                      className="marker"
                      href={article.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={t("markerLabel", { n, outlet: article.source.name, title: article.title })}
                    >
                      [{n}]
                    </a>
                  );
                })
              ) : (
                <span className="no-source">{t("noSource")}</span>
              )}
            </p>
          ))}
          {lang !== "en" && t("summaryNote") ? <p className="meta">{t("summaryNote")}</p> : null}
        </div>
      )}

      {cited.length > 0 && (
        <section className="panel" aria-labelledby="sources-h">
          <h2 id="sources-h">{t("sourcesHeading")}</h2>
          <ol className="sources">
            {cited.map((article) => (
              <li key={article.id}>
                <span className="n">{numbers.get(article.id)}</span>
                <span>
                  <span className="outlet">
                    <Outlet article={article} />
                  </span>
                  <ArticleLink article={article} />
                  <ReadHere article={article} />
                </span>
              </li>
            ))}
          </ol>
        </section>
      )}

      {other.length > 0 && (
        <section className="section" aria-labelledby="other-h">
          <h2 id="other-h">{t(cited.length > 0 ? "otherCoverage" : "coverage")}</h2>
          <ul className="sources plain">
            {other.map((article) => (
              <li key={article.id} style={{ gridTemplateColumns: "1fr" }}>
                <span>
                  <span className="outlet">
                    <Outlet article={article} />
                  </span>
                  <ArticleLink article={article} />
                  <ReadHere article={article} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function StoryPage() {
  const { id = "" } = useParams();
  const { t } = useI18n();
  const { state, reload } = useApi((signal) => api.story(id, signal), `story-${id}`);
  useTitle(state.status === "ok" ? state.data.title : "");
  return (
    <Show state={state} retry={reload} notFound={t("storyNotFound")}>
      {(story) => <StoryBody story={story} />}
    </Show>
  );
}
