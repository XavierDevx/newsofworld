import { LOGO_PATH, LOGO_VIEWBOX } from "../assets/logoPath";

/** The wordmark in one colour: it takes `currentColor`, so both palettes use it unchanged. */
export function Logo() {
  return (
    <svg viewBox={LOGO_VIEWBOX} role="img" aria-label="NOW" xmlns="http://www.w3.org/2000/svg">
      <path fill="currentColor" fillRule="evenodd" d={LOGO_PATH} />
    </svg>
  );
}
