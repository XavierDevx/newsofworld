import { Link, useParams } from "react-router-dom";
import { api, isGone } from "../api";
import { BackLink } from "../components/BackLink";
import { CoverageTimeline } from "../components/CoverageTimeline";
import { NotFound } from "../components/NotFound";
import { Show } from "../components/Remote";
import { useI18n } from "../i18n";
import { citedSources, claimSources, relativeTime, safeHttpUrl, splitClaimTail, storyFacts } from "../lib";
import type { Article, StoryDetail } from "../types";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";
import { distinctLabel } from "../components/StoryItem";
import { READER } from "../features";

function Outlet({ article }: { article: Article }) {
  return <Link to={`/sources#${encodeURIComponent(article.source.id)}`}>{article.source.name}</Link>;
}

export function ReadHere({ article }: { article: Article }) {
  const { t } = useI18n();
  if (!READER || article.source.access_policy === "link_only") return null;
  return (
    <Link
      className="read-here"
      to={`/read?url=${encodeURIComponent(article.url)}`}
      state={{ lang: article.source.language }}
    >
      {t("readHere")}
    </Link>
  );
}

/** Said, not drawn: the link opens another tab (the space keeps it a separate word). */
function NewTab() {
  const { t, lang } = useI18n();
  return (
    <span className="visually-hidden" lang={lang}>
      {" "}
      {t("opensNewTab")}
    </span>
  );
}

function ArticleLink({ article }: { article: Article }) {
  const href = safeHttpUrl(article.url);
  if (!href) {
    return (
      <span className="headline" lang={article.source.language ?? undefined}>
        {article.title}
      </span>
    );
  }
  return (
    <a
      className="headline"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      lang={article.source.language ?? undefined}
    >
      {article.title}
      <NewTab />
    </a>
  );
}

function StoryBody({ story }: { story: StoryDetail }) {
  const { t, lang, summaryLang } = useI18n();
  const claims = story.summary?.claims ?? [];
  // the language the claims are really in: the API says it, an older one is English only
  const claimsLang = story.summary?.lang ?? "en";
  const { numbers, cited, other } = citedSources(story.summary, story.articles);
  const articleLang = story.primary_article.source.language ?? undefined;
  const facts = storyFacts(
    story,
    {
      outlets: (n) => (n === 1 ? t("outletOne") : t("outletMany", { n })),
      outletsIn: (outlets, place) => t("outletsIn", { outlets, place }),
      countries: (n) => t("countriesMany", { n }),
      firstReported: (moment) => t("storyFirstReported", { moment }),
      republished: (distinct) => t("storyRepublished", { distinct }),
      wire: (n) => (n === 1 ? t("wireOne") : t("wireMany", { n })),
      distinct: (n) => distinctLabel(t, n),
    },
    lang,
  );

  return (
    <>
      <div className="story-top">
        <div>
          <h1 className="page-title" lang={articleLang}>
            {story.title}
          </h1>
          <p className="meta gap-small">
            {distinctLabel(t, story.independent_sources)},{" "}
            {t("storyUpdated", { time: relativeTime(story.last_published_at, new Date(), lang) })}
          </p>
          {facts ? <p className="meta facts gap-small">{facts}</p> : null}
        </div>

        {claims.length === 0 ? (
          <p className="state">{t("noSummary")}</p>
        ) : (
          <div className="claims" data-testid="claims">
            {claims.map((claim, index) => {
              // decided from what really resolves, not from `supported` alone
              const sources = claimSources(claim, story.articles);
              // the last word travels with the markers: "[3] [4]" never starts a line of its own
              const [head, tail] = splitClaimTail(claim.text);
              return (
                <p className="read" key={index} lang={claimsLang}>
                  {head}
                  <span className="keep">
                    {tail}
                    {sources.length > 0 ? (
                      sources.map((article) => {
                        const n = numbers.get(article.id);
                        return (
                          <a
                            key={article.id}
                            className="marker"
                            href={safeHttpUrl(article.url) ?? undefined}
                            target="_blank"
                            rel="noopener noreferrer"
                            lang={lang}
                            aria-label={`${t("markerLabel", { n: n ?? 0, outlet: article.source.name, title: article.title })} ${t("opensNewTab")}`}
                          >
                            [{n}]
                          </a>
                        );
                      })
                    ) : (
                      <span className="no-source" lang={lang}>
                        {t("noSource")}
                      </span>
                    )}
                  </span>
                </p>
              );
            })}
            {summaryLang !== claimsLang ? <p className="meta">{t("summaryFallback")}</p> : null}
          </div>
        )}
      </div>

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

      <CoverageTimeline articles={story.articles} outlets={story.outlets} />

      {other.length > 0 && (
        <section className="section" aria-labelledby="other-h">
          <h2 id="other-h">{t(cited.length > 0 ? "otherCoverage" : "coverage")}</h2>
          <ul className="sources plain">
            {other.map((article) => (
              <li key={article.id}>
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
  const { t, summaryLang } = useI18n();
  const { state, reload } = useApi((signal) => api.story(id, summaryLang, signal), `story-${id}-${summaryLang}`, {
    refresh: true,
  });
  const gone = state.status === "error" && isGone(state.error);
  useTitle(state.status === "ok" ? state.data.title : gone ? t("storyNotFoundTitle") : "");
  return (
    <>
      <BackLink fallback="/digest" />
      <Show
        state={state}
        retry={reload}
        notFound={<NotFound title={t("storyNotFound")} hint={t("storyNotFoundHint")} />}
        heading
      >
        {(story) => <StoryBody story={story} />}
      </Show>
    </>
  );
}
