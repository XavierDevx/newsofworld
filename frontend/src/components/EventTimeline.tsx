import { useEffect, useRef, useState } from "react";
import { formatEventDate, type Point } from "../context";
import { useI18n } from "../i18n";

/** The facts in order, oldest first (DESIGN.md 5.19). It scrolls inside itself on a narrow screen. */
export function EventTimeline({
  points,
  selected,
  select,
}: {
  points: Point[];
  selected: string;
  select: (id: string) => void;
}) {
  const { t, lang } = useI18n();
  const box = useRef<HTMLDivElement>(null);
  const [overflows, setOverflows] = useState(false);
  // a long line opens at its end, where the current fact is, and says that there is more before
  useEffect(() => {
    const line = box.current!;
    line.scrollLeft = line.scrollWidth;
    const watch = new ResizeObserver(() => setOverflows(line.scrollWidth > line.clientWidth));
    watch.observe(line);
    return () => watch.disconnect();
  }, []);
  return (
    <>
    {overflows ? <p className="context-outlet">{t("contextEarlier")}</p> : null}
    <div className="timeline" role="group" aria-label={t("contextTimeline")} ref={box}>
      <ol>
        {points.map(({ event, now }) => (
          <li key={event.id} className={now ? "timeline-now" : undefined}>
            <button type="button" aria-pressed={event.id === selected} onClick={() => select(event.id)}>
              <span className="timeline-date">{formatEventDate(event.date, lang)}</span>
              <span className="timeline-mark" aria-hidden="true" />
              <span>{event.line[lang]}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
    </>
  );
}
