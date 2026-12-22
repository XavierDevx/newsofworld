import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { countriesLabel, outletsLine, relativeTime, SECTIONS, type Section } from "../lib";
import type { StoryCard } from "../types";
import { MiniCoverage } from "./MiniCoverage";

export function distinctLabel(t: ReturnType<typeof useI18n>["t"], n: number): string {
  return n === 1 ? t("distinctOne") : t("distinctMany", { n });
}

/** `heading` is the level of the story's title: h2 on the pages whose title is the h1, h3 under a section heading (Home). */
export function StoryItem({ story, section, heading = "h2" }: { story: StoryCard; section: Section; heading?: "h2" | "h3" }) {
  const Heading = heading;
  const { t, lang } = useI18n();
  const articleLang = story.primary_article.source.language ?? undefined;
  const age = relativeTime(story.last_published_at, new Date(), lang);
  const outlets = outletsLine(story.outlets, story.outlet_count, (n) => t("moreOutlets", { n }), lang);
  // the section is named when the page is not already that section; no topic, nothing to say
  const known = SECTIONS.find((s) => s === story.topic); // a topic this build has no name for is left out
  const topic = known && known !== section ? t(`section_${known}`) : "";
  const countries = countriesLabel(story.countries, (n) => t("countriesMany", { n }), lang);
  const meta = [distinctLabel(t, story.independent_sources), age, topic, countries].filter(Boolean).join(", ");
  return (
    <li>
      <Link className="item" to={`/story/${story.id}`}>
        <Heading lang={articleLang}>{story.title}</Heading>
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
