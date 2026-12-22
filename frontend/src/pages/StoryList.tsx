import { useEffect } from "react";
import { Navigate, useLocation, useSearchParams } from "react-router-dom";
import { WeekLink } from "../components/WeekLink";
import { api } from "../api";
import { Show } from "../components/Remote";
import { SectionFilter } from "../components/SectionFilter";
import { StoryItem } from "../components/StoryItem";
import { ViewSwitch } from "../components/ViewSwitch";
import { useI18n } from "../i18n";
import { parseSection, parseView, staleHours } from "../lib";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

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
  const { state, reload } = useApi((signal) => api.list(view, section, signal), `${view}:${section}`, { refresh: true });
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
        {(data) => {
          const stale = staleHours(data.published_at, Date.now());
          return (
            <>
              {stale === null ? null : <p className="meta">{t("staleNews", { n: stale })}</p>}
              {data.stories.length === 0 ? (
                <>
                  <p className="state">
                    {section === "world" ? t("empty") : t("emptySection", { section: t(`section_${section}`) })}
                  </p>
                  {view === "week" ? null : <WeekLink section={section} />}
                </>
              ) : (
                <>
                  <ul className="items">
                    {data.stories.map((story) => (
                      <StoryItem key={story.id} story={story} section={section} />
                    ))}
                  </ul>
                  <p className="end">{t(view === "week" ? "endWeek" : "endDigest")}</p>
                </>
              )}
            </>
          );
        }}
      </Show>
    </>
  );
}
