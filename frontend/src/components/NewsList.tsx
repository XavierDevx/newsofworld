import { useId, useState } from "react";
import { useI18n } from "../i18n";
import { languageName, relativeTime, safeHttpUrl } from "../lib";
import type { NewsItem } from "../news";

/** Rows of news (DESIGN.md 5.20): section and outlet, then the title that links out; the publisher's excerpt opens under it. */
export function NewsList({ items, names }: { items: NewsItem[]; names: Map<string, string> }) {
  const { t } = useI18n();
  const now = new Date();
  return (
    <ul className="news">
      {items.map((item) => (
        <Row key={item.url} item={item} outlet={names.get(item.source) ?? item.source} now={now} more={t("newsExcerpt")} />
      ))}
    </ul>
  );
}

function Row({ item, outlet, now, more }: { item: NewsItem; outlet: string; now: Date; more: string }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const url = safeHttpUrl(item.url);
  const titleId = useId();
  return (
    <li>
      <p className="news-meta">
        <span>{t(`cat_${item.category}`)}</span>
        <span>{outlet}</span>
        <span>{relativeTime(item.published, now, lang)}</span>
        {item.language === lang ? null : (
          <abbr className="news-lang" title={languageName(item.language, lang)}>
            {item.language}
          </abbr>
        )}
      </p>
      <h2 id={titleId} lang={item.language}>
        {url ? (
          <a href={url} rel="noopener noreferrer">
            {item.title}
          </a>
        ) : (
          item.title
        )}
      </h2>
      {item.extract ? (
        <button type="button" className="news-more" aria-describedby={titleId} aria-expanded={open} onClick={() => setOpen(!open)}>
          {more}
        </button>
      ) : null}
      {open ? (
        <p className="news-extract" lang={item.language}>
          {item.extract}
        </p>
      ) : null}
    </li>
  );
}
