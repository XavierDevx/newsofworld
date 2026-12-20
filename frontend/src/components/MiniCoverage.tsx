import type { CSSProperties } from "react";
import { mergeCloseMarks } from "../lib";
import type { CoverageMark } from "../types";

/** The coverage timeline of the story page (DESIGN.md 5.12) in one line, for a list row (5.1).
 *  Decoration: the row's text says the same, so it is hidden from assistive technology. */
export function MiniCoverage({ marks }: { marks: CoverageMark[] | null | undefined }) {
  if (!marks || marks.length === 0) return null;
  // dots too close to tell apart (early reports pile up on the left) are drawn as one
  return (
    <span className="mini" aria-hidden="true">
      {mergeCloseMarks(marks).map((mark, i) => (
        <span key={i} className={mark.wire ? "dot wire" : "dot"} style={{ "--at": mark.at } as CSSProperties} />
      ))}
    </span>
  );
}
