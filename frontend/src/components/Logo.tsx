import { LOGO_PATH, LOGO_VIEWBOX } from "../assets/logoPath";

// The mark (the line and the dot) is the left third of the artwork: x 264 to 424 of 494 units.
const MARK_VIEWBOX = "264 462 160 94";

/** The wordmark in one colour: it takes `currentColor`, so both palettes use it unchanged. `mark`
 *  draws only the line and the dot, for a phone header where the wordmark does not fit. */
export function Logo({ mark = false }: { mark?: boolean }) {
  return (
    <svg
      className={mark ? "logo-mark" : "logo-word"}
      viewBox={mark ? MARK_VIEWBOX : LOGO_VIEWBOX}
      role="img"
      aria-label="NOW"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path fill="currentColor" fillRule="evenodd" d={LOGO_PATH} />
    </svg>
  );
}
