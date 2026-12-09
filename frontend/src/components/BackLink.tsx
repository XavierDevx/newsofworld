import type { MouseEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useI18n } from "../i18n";
import { canGoBack } from "../lib";

/**
 * "Back" at the top of a page that is opened from another (a story, an article in the reader).
 * It steps back in the browser's history, so the list returns with the view and section it had; when
 * this tab started on the page (a pasted link) there is nothing to step back to and it goes to
 * `fallback`. It is a real link to `fallback`, so a middle click or "open in a new tab" still works.
 */
export function BackLink({ fallback }: { fallback: string }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    // a click with a modifier key or a non-primary button is the browser's: open elsewhere
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (canGoBack(window.history.state)) {
      event.preventDefault();
      navigate(-1);
    }
  };
  return (
    <Link className="back" to={fallback} onClick={onClick}>
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
        <path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {t("back")}
    </Link>
  );
}
