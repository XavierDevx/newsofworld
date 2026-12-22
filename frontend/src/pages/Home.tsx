import { Link, Navigate, useLocation } from "react-router-dom";
import { api } from "../api";
import { Show } from "../components/Remote";
import { StoryItem } from "../components/StoryItem";
import { WeekLink } from "../components/WeekLink";
import { useI18n } from "../i18n";
import { countryName, summarizeSources } from "../lib";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

/** How many stories the Home shows: a glance, the Digest has the rest. */
const HOME_STORIES = 5;

const MANIFESTO = ["manifesto1", "manifesto2", "manifesto3", "manifesto4", "manifesto5"] as const;

/** What the registry holds, counted from the API (DESIGN.md 5.14). No logos: they are the outlets' trademarks. */
function SourcesSummary() {
  const { t, lang } = useI18n();
  const { state, reload } = useApi((signal) => api.sources(signal), "sources-summary");
  return (
    <section className="home-sources" aria-labelledby="home-sources-h">
      <h2 id="home-sources-h">{t("homeSourcesHeading")}</h2>
      <Show state={state} retry={reload} label={t("homeSourcesHeading")} what={t("homeSourcesError")}>
        {(data) => {
          const sum = summarizeSources(data.sources);
          return (
            <>
              <p>{t("homeSourcesSummary", { outlets: sum.outlets, countries: sum.countries.length, languages: sum.languages })}</p>
              <ul className="countries">
                {sum.countries.map((c) => (
                  <li key={c.code}>
                    {countryName(c.code, lang)} <span className="count">{c.count}</span>
                  </li>
                ))}
              </ul>
            </>
          );
        }}
      </Show>
      <p>
        <Link to="/sources">{t("homeSourcesAll")}</Link>
      </p>
    </section>
  );
}

/** The most covered stories of the last 24 hours, the Digest's own first rows (DESIGN.md 5.14). */
function TopStories() {
  const { t } = useI18n();
  const { state, reload } = useApi((signal) => api.list("today", "world", signal), "home-stories", { refresh: true });
  return (
    <section className="home-stories" aria-labelledby="home-stories-h">
      <h2 id="home-stories-h">{t("homeStoriesHeading")}</h2>
      <Show state={state} retry={reload} label={t("homeStoriesHeading")} what={t("homeStoriesError")}>
        {(data) =>
          data.stories.length === 0 ? (
            <>
              <p className="state">{t("empty")}</p>
              <WeekLink section="world" />
            </>
          ) : (
            <ul className="items">
              {data.stories.slice(0, HOME_STORIES).map((story) => (
                <StoryItem key={story.id} story={story} section="world" heading="h3" />
              ))}
            </ul>
          )
        }
      </Show>
      <p>
        <Link to="/digest">{t("homeStoriesAll")}</Link>
      </p>
    </section>
  );
}

export function HomePage() {
  const { t } = useI18n();
  const { search } = useLocation();
  useTitle("");
  // the list used to live at "/": a bookmark with a section or a view goes to its new address;
  // any other query (a campaign or click tag) is still the Home
  const query = new URLSearchParams(search);
  if (query.has("s") || query.has("v")) return <Navigate to={{ pathname: "/digest", search }} replace />;
  return (
    <>
      <h1 className="home-title">{t("homeTitle")}</h1>
      <div className="manifesto read">
        {MANIFESTO.map((key) => (
          <p key={key}>{t(key)}</p>
        ))}
      </div>
      <p>
        <Link className="button primary" to="/digest">
          {t("homeCta")}
        </Link>
      </p>
      <TopStories />
      <SourcesSummary />
    </>
  );
}
