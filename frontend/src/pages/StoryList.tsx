import { useEffect } from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { MiniCoverage } from "../components/MiniCoverage";
import { Show } from "../components/Remote";
import { SectionFilter } from "../components/SectionFilter";
import { ViewSwitch } from "../components/ViewSwitch";
import { useI18n } from "../i18n";
import { countriesLabel, outletsLine, parseSection, parseView, relativeTime, type Section } from "../lib";
import type { StoryCard } from "../types";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function independentLabel(t: ReturnType<typeof useI18n>["t"], n: number): string {
  return n === 1 ? t("independentOne") : t("independentMany", { n });
}

function Item({ story, section }: { story: StoryCard; section: Section }) {
  const { t, lang } = useI18n();
  const articleLang = story.primary_article.source.language ?? undefined;
  const age = relativeTime(story.last_published_at, new Date(), lang);
  const outlets = outletsLine(story.outlets, story.outlet_count, (n) => t("moreOutlets", { n }), lang);
  // the section is named when the page is not already that section; no topic, nothing to say
  const topic = story.topic && story.topic !== section ? t(`section_${story.topic as Section}`) : "";
  const countries = countriesLabel(story.countries, (n) => t("countriesMany", { n }), lang);
  const meta = [independentLabel(t, story.independent_sources), age, topic, countries].filter(Boolean).join(", ");
  return (
    <li>
      <Link className="item" to={`/story/${story.id}`}>
        <h2 lang={articleLang}>{story.title}</h2>
        {/* Lists show the primary article's own extract (third-party metadata), never a model
            claim: a claim without its marker would break the citation rule. Claims live on the story page. */}
        {story.primary_article.extract ? (
          <p className="lead" lang={articleLang}>
            {story.primary_article.extract}
          </p>
        ) : null}
        {outlets ? (
          <p className="outlets">
            <span className="visually-hidden">{t("coveredBy")} </span>
            {outlets}
          </p>
        ) : null}
        <p className="meta">{meta}</p>
        <MiniCoverage marks={story.coverage} />
      </Link>
    </li>
  );
}

/** The old address of the 7-day list: Digest and Stories are one page now (DESIGN.md 5.13). */
export function StoriesRedirect() {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  params.set("v", "week");
  return <Navigate to={{ pathname: "/digest", search: `?${params.toString()}` }} replace />;
}

export function StoryList() {
  const { t } = useI18n();
  const title = t("digestTitle");
  useTitle(title);
  const [params, setParams] = useSearchParams();
  const rawSection = params.get("s");
  const rawView = params.get("v");
  const section = parseSection(rawSection);
  const view = parseView(rawView);
  // an unknown or default value ("?s=sports", "?s=world", "?v=today") is replaced by the canonical address
  useEffect(() => {
    const badSection = rawSection !== null && (section === "world" || rawSection !== section);
    const badView = rawView !== null && (view === "today" || rawView !== view);
    if (badSection || badView) {
      const next = new URLSearchParams(params);
      if (badSection) next.delete("s");
      if (badView) next.delete("v");
      setParams(next, { replace: true });
    }
  }, [rawSection, rawView, section, view, params, setParams]);
  const { state, reload } = useApi((signal) => api.list(view, section, signal), `${view}:${section}`);
  const intro = view === "today" ? t("digestIntro") : view === "latest" ? t("introLatest") : t("introWeek");
  return (
    <>
      <div>
        <h1 className="page-title">{title}</h1>
        <p className="page-intro">{intro}</p>
      </div>
      <div className="filters">
        <ViewSwitch current={view} />
        <SectionFilter current={section} />
      </div>
      <Show state={state} retry={reload}>
        {(data) =>
          data.stories.length === 0 ? (
            <p className="state">
              {section === "world" ? t("empty") : t("emptySection", { section: t(`section_${section}`) })}
            </p>
          ) : (
            <>
              <ul className="items">
                {data.stories.map((story) => (
                  <Item key={story.id} story={story} section={section} />
                ))}
              </ul>
              <p className="end">{t(view === "week" ? "endWeek" : "endDigest")}</p>
            </>
          )
        }
      </Show>
    </>
  );
}
