import type { CSSProperties } from "react";
import type { CoverageMark } from "../types";

/** The coverage timeline of the story page (DESIGN.md 5.12) in one line, for a list row (5.1).
 *  Decoration: the row's text says the same, so it is hidden from assistive technology. */
export function MiniCoverage({ marks }: { marks: CoverageMark[] | null | undefined }) {
  if (!marks || marks.length === 0) return null;
  return (
    <span className="mini" aria-hidden="true">
      {marks.map((mark, i) => (
        <span key={i} className={mark.wire ? "dot wire" : "dot"} style={{ "--at": mark.at } as CSSProperties} />
      ))}
    </span>
  );
}
