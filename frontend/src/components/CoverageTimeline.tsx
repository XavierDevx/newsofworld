import type { CSSProperties } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { coverageOf, formatMoment, formatSpan } from "../lib";
import type { Article } from "../types";

/** How the coverage spread: one row per outlet on a shared time axis (DESIGN.md 5.12). The dots
 *  are decoration; the row's text says the same for a screen reader. */
export function CoverageTimeline({ articles }: { articles: Article[] }) {
  const { t, lang } = useI18n();
  const coverage = coverageOf(articles);
  if (!coverage) return null;
  const { rows, startMs, endMs, hidden, hasWire } = coverage;
  return (
    <section className="section timeline" aria-labelledby="timeline-h">
      <h2 id="timeline-h">{t("timelineHeading")}</h2>
      <p className="meta">
        {t("timelineSummary", { outlets: rows.length + hidden, span: formatSpan(endMs - startMs) })}
      </p>
      <ol className="rows">
        {rows.map((row) => (
          <li key={row.source.id}>
            <span className="who">
              <Link to={`/sources#${encodeURIComponent(row.source.id)}`}>{row.source.name}</Link>
              <span className="when">
                {row.offsetMs === 0 ? t("firstReport") : `+${formatSpan(row.offsetMs)}`}
                {row.dots.length > 1 ? `, ${t("articlesCount", { n: row.dots.length })}` : ""}
              </span>
            </span>
            <span className="track" aria-hidden="true">
              {row.dots.map((dot) => (
                <span
                  key={dot.id}
                  className={dot.wire ? "dot wire" : "dot"}
                  style={{ "--at": dot.at } as CSSProperties}
                />
              ))}
            </span>
          </li>
        ))}
      </ol>
      <p className="axis meta">
        <span aria-hidden="true" />
        <span className="ends">
          <span>{formatMoment(startMs, lang)}</span>
          <span>{formatMoment(endMs, lang)}</span>
        </span>
      </p>
      {hidden > 0 ? <p className="meta">{t("timelineMore", { n: hidden })}</p> : null}
      {hasWire ? <p className="meta">{t("timelineKey")}</p> : null}
    </section>
  );
}
