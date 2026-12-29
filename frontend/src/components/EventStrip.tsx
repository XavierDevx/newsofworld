import { useState } from "react";
import { Link } from "react-router-dom";
import { formatEventDate, loadDossier, loadIndex, timeline, type Dossier } from "../context";
import { useI18n } from "../i18n";
import { useApi } from "../useApi";
import { EventTimeline } from "./EventTimeline";
import { EvidenceLinks } from "./EvidenceLinks";

async function newest(signal: AbortSignal): Promise<Dossier | null> {
  const index = await loadIndex(signal);
  const top = [...index].sort((a, b) => b.as_of.localeCompare(a.as_of))[0];
  return top ? loadDossier(top.id, signal) : null;
}

/** The newest dossier, compact, above the news (DESIGN.md 5.20). With none, or if it cannot be
 *  loaded, there is nothing here: the news does not depend on it. */
export function EventStrip() {
  const { state } = useApi(newest, "newest dossier");
  return state.status === "ok" && state.data ? <Strip dossier={state.data} /> : null;
}

function Strip({ dossier }: { dossier: Dossier }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [selected, select] = useState(dossier.now[dossier.now.length - 1]!);
  const points = timeline(dossier);
  const shown = points.filter((p, i) => p.kind === "gap" || i === 0 || i === points.length - 1);
  const event = dossier.events.find((e) => e.id === selected)!;
  return (
    <section className="event-strip" aria-labelledby="event-title">
      <div className="event-head">
        <h2 id="event-title">{dossier.title[lang]}</h2>
        <p className="news-updated">{t("contextAsOf", { date: formatEventDate(dossier.as_of, lang) })}</p>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {t("eventOpen")}
        </button>
      </div>
      {dossier.draft ? <p className="context-draft">{t("contextDraft")}</p> : null}
      {open ? (
        <>
          <EventTimeline points={points} selected={selected} select={select} />
          <p>{event.line[lang]}</p>
          <EvidenceLinks dossier={dossier} ids={event.evidence} />
          <p>
            <Link to={`/context/${dossier.id}`}>{t("eventPage")}</Link>
          </p>
        </>
      ) : (
        <ol className="event-line">
          {shown.map((point) =>
            point.kind === "gap" ? (
              <li className="event-gap" key={`gap ${point.line.en}`}>
                <span>
                  {t("contextGap")}: {point.line[lang]}
                </span>
              </li>
            ) : (
              <li key={point.event.id}>
                <b>{formatEventDate(point.event.date, lang)}</b>
                <span>{point.event.line[lang]}</span>
              </li>
            ),
          )}
        </ol>
      )}
    </section>
  );
}
