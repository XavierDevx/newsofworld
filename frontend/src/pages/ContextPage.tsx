import { useState } from "react";
import { useParams } from "react-router-dom";
import { BackLink } from "../components/BackLink";
import { ConceptGraph } from "../components/ConceptGraph";
import { EventTimeline } from "../components/EventTimeline";
import { EvidenceLinks } from "../components/EvidenceLinks";
import { NotFound } from "../components/NotFound";
import { Show } from "../components/Remote";
import { formatEventDate, loadDossier, timeline, type Dossier, type Relation } from "../context";
import { useI18n } from "../i18n";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function ContextPage() {
  const { id = "" } = useParams();
  const { t, lang } = useI18n();
  const { state, reload } = useApi((signal) => loadDossier(id, signal), `context ${id}`);
  const dossier = state.status === "ok" ? state.data : null;
  useTitle(dossier ? dossier.title[lang] : state.status === "ok" ? t("contextNotFound") : "");
  return (
    <>
      <BackLink fallback="/?c=eventos" />
      <Show state={state} retry={reload} heading>
        {(data) =>
          data ? (
            <Context key={data.id} dossier={data} />
          ) : (
            <NotFound title={t("contextNotFound")} hint={t("contextNotFoundHint")} />
          )
        }
      </Show>
    </>
  );
}

/** A relation is never "stated by the source" until someone has opened a source that says it. */
function basisKey(dossier: Dossier, relation: Relation) {
  if (relation.basis === "inferred") return "basis_inferred" as const;
  const checked = relation.evidence.map((id) => dossier.evidence.find((e) => e.id === id)?.checked);
  if (checked.some((c) => c === "opened" || c === "reviewed")) return "basis_stated" as const;
  return checked.includes("search_summary")
    ? ("basis_stated_summary" as const)
    : ("basis_stated_unopened" as const);
}

/** The fact a relation points at: without it a "cause" can be read as belonging to another fact. */
function Target({ dossier, id, select }: { dossier: Dossier; id: string; select: (id: string) => void }) {
  const { lang } = useI18n();
  const target = dossier.events.find((e) => e.id === id)!;
  return (
    <button type="button" className="context-target" onClick={() => select(id)}>
      {target.line[lang]} ({formatEventDate(target.date, lang)})
    </button>
  );
}

function Context({ dossier }: { dossier: Dossier }) {
  const { t, lang } = useI18n();
  const [selected, select] = useState(dossier.now[dossier.now.length - 1]!);
  const [view, show] = useState<"time" | "graph">("time");
  const event = dossier.events.find((e) => e.id === selected)!;
  const relations = dossier.relations.filter((r) => r.source === selected);
  const positions = [...dossier.positions].sort((a, b) => Number(b.local) - Number(a.local));
  return (
    <>
      <div className="context-top">
        <h1 className="page-title">{dossier.title[lang]}</h1>
        <p className="context-outlet">{t("contextAsOf", { date: formatEventDate(dossier.as_of, lang) })}</p>
        {dossier.draft ? <p className="context-draft">{t("contextDraft")}</p> : null}
        {dossier.licence ? <p className="context-outlet">{t("contextLicence", { licence: dossier.licence })}</p> : null}
      </div>
      {dossier.concepts.length ? (
        <div className="context-views">
          <button type="button" aria-pressed={view === "time"} onClick={() => show("time")}>
            {t("contextTimeline")}
          </button>
          <button type="button" aria-pressed={view === "graph"} onClick={() => show("graph")}>
            {t("contextGraph")}
          </button>
        </div>
      ) : null}
      {view === "graph" ? (
        <ConceptGraph dossier={dossier} />
      ) : (
        <>
          <p className="context-outlet">{t("contextEnd")}</p>
          <EventTimeline points={timeline(dossier)} selected={selected} select={select} />
          <div className="context-columns">
            <section className="context-detail" aria-live="polite">
              <p className="context-outlet">
                {formatEventDate(event.date, lang)}, {t(`status_${event.status}`)}
              </p>
              <p className="context-fact">{event.line[lang]}</p>
              {relations.map((r) => (
                <div key={r.target}>
                  <p>
                    <strong>
                      {t(`kind_${r.kind}`)} ({t(basisKey(dossier, r))}):
                    </strong>{" "}
                    {r.line[lang]}{" "}
                    <Target dossier={dossier} id={r.target} select={select} />
                  </p>
                  {r.evidence.length ? <EvidenceLinks dossier={dossier} ids={r.evidence} /> : null}
                </div>
              ))}
            </section>
            <section>
              <h2 className="context-heading">{t("contextNews")}</h2>
              <EvidenceLinks dossier={dossier} ids={event.evidence} />
            </section>
          </div>
        </>
      )}
      {positions.length ? (
        <section>
          <h2 className="context-heading">{t("contextPositions")}</h2>
          <ul className="context-positions">
            {positions.map((p) => (
              <li key={p.actor.en}>
                <p>
                  <strong>{p.actor[lang]}:</strong> {p.line[lang]}
                </p>
                <EvidenceLinks dossier={dossier} ids={p.evidence} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {dossier.unconfirmed.length ? (
        <section className="context-unconfirmed">
          <h2 className="context-heading">{t("contextUnconfirmed")}</h2>
          <p className="context-draft">{t("contextUncited")}</p>
          <ul>
            {dossier.unconfirmed.map((line) => (
              <li key={line.en}>{line[lang]}</li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}
