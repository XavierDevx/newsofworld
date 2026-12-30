import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { CENTRE, CONCEPT_BOX, graphLayout, OTHER_BOX, type Dossier } from "../context";
import { useI18n } from "../i18n";
import { EvidenceLinks } from "./EvidenceLinks";

/** The event, its concepts and the events they lead to (DESIGN.md 5.19). SVG attributes only: the
 *  site's CSP allows no inline style. */
export function ConceptGraph({ dossier }: { dossier: Dossier }) {
  const { t, lang } = useI18n();
  const [selected, select] = useState(dossier.concepts[0]!.id);
  const concept = dossier.concepts.find((c) => c.id === selected)!;
  const placed = graphLayout(dossier.concepts);
  const centre = { x: CENTRE.x + CENTRE.width / 2, y: CENTRE.y + CENTRE.height / 2 };
  // on a narrow screen the drawing opens on its middle, where the event is
  const middle = useCallback((box: HTMLDivElement | null) => {
    if (box) box.scrollLeft = (box.scrollWidth - box.clientWidth) / 2;
  }, []);
  return (
    <div className="context-columns graph-columns">
      <div className="graph" ref={middle}>
        <svg width="720" height="500" viewBox="0 0 720 500">
          {dossier.concepts.map((c, i) => {
            const { concept: at, other } = placed[i]!;
            const x = at.x + CONCEPT_BOX.width / 2;
            const y = at.y + CONCEPT_BOX.height / 2;
            return (
              <g key={c.id}>
                <line className="graph-edge" aria-hidden="true" x1={centre.x} y1={centre.y} x2={x} y2={y} />
                {other ? (
                  <line
                    className="graph-edge graph-edge-other"
                    aria-hidden="true"
                    x1={x}
                    y1={y}
                    x2={x}
                    y2={other.y + OTHER_BOX.height / 2}
                  />
                ) : null}
              </g>
            );
          })}
          <foreignObject {...CENTRE}>
            <div className="graph-box graph-centre">{dossier.title[lang]}</div>
          </foreignObject>
          {dossier.concepts.map((c, i) => {
            const { concept: at, other } = placed[i]!;
            return (
              <g key={c.id}>
                <foreignObject {...at} {...CONCEPT_BOX}>
                  <button
                    type="button"
                    className="graph-box graph-concept"
                    aria-pressed={c.id === selected}
                    onClick={() => select(c.id)}
                  >
                    {c.name[lang]}
                  </button>
                </foreignObject>
                {other ? (
                  <foreignObject {...other} {...OTHER_BOX}>
                    <div className="graph-box graph-other">{c.also_in[0]?.title[lang] ?? c.other?.[lang]}</div>
                  </foreignObject>
                ) : null}
              </g>
            );
          })}
        </svg>
      </div>
      <section className="graph-panel context-detail" aria-live="polite">
        <h2 className="context-fact">{concept.name[lang]}</h2>
        <p>{concept.why[lang]}</p>
        <EvidenceLinks dossier={dossier} ids={concept.evidence} />
        {concept.also_in.length ? (
          <p>
            {t("contextAlsoIn")}{" "}
            {concept.also_in.map((d) => (
              <Link className="graph-link" key={d.id} to={`/context/${d.id}`}>
                {d.title[lang]}
              </Link>
            ))}
          </p>
        ) : concept.other ? (
          <p>
            {t("contextAnotherEvent")} {concept.other[lang]}. {t("contextNoDossier")}
          </p>
        ) : null}
        <p className="context-outlet">
          {t("contextGraphKey")}
          {placed.some((p) => p.other) ? ` ${t("contextGraphKeyOther")}` : ""}
        </p>
      </section>
    </div>
  );
}
