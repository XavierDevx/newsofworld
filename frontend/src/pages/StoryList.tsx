import { Link } from "react-router-dom";
import { api } from "../api";
import { Show } from "../components/Remote";
import { useI18n } from "../i18n";
import { relativeTime } from "../lib";
import type { StoryCard } from "../types";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function independentLabel(t: ReturnType<typeof useI18n>["t"], n: number): string {
  return n === 1 ? t("independentOne") : t("independentMany", { n });
}

function Item({ story }: { story: StoryCard }) {
  const { t, lang } = useI18n();
  const articleLang = story.primary_article.source.language ?? undefined;
  const age = relativeTime(story.last_published_at, new Date(), lang);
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
        <p className="meta">
          {independentLabel(t, story.independent_sources)}, {age}
        </p>
      </Link>
    </li>
  );
}

export function StoryList({ kind }: { kind: "digest" | "stories" }) {
  const { t } = useI18n();
  const title = t(kind === "digest" ? "digestTitle" : "storiesTitle");
  useTitle(title);
  const { state, reload } = useApi((signal) => (kind === "digest" ? api.digest(signal) : api.stories(signal)), kind);
  return (
    <>
      <div>
        <h1 className="page-title">{title}</h1>
        <p className="page-intro">{t(kind === "digest" ? "digestIntro" : "storiesIntro")}</p>
      </div>
      <Show state={state} retry={reload}>
        {(data) =>
          data.stories.length === 0 ? (
            <p className="state">{t("empty")}</p>
          ) : (
            <>
              <ul className="items">
                {data.stories.map((story) => (
                  <Item key={story.id} story={story} />
                ))}
              </ul>
              <p className="end">{t(kind === "digest" ? "endDigest" : "endStories")}</p>
            </>
          )
        }
      </Show>
    </>
  );
}
