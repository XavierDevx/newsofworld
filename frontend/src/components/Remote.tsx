import type { MouseEvent, ReactNode } from "react";
import { failureOf, isGone } from "../api";
import { useI18n } from "../i18n";
import { Loading } from "./Loading";
import type { Remote } from "../useApi";

/** The button is gone once pressed: hand the focus to the block it belongs to, where the result appears. */
export function retryKeepingFocus(event: MouseEvent<HTMLButtonElement>, retry: () => void) {
  const block = event.currentTarget.closest<HTMLElement>("section, main");
  if (block) {
    if (!block.hasAttribute("tabindex")) block.tabIndex = -1;
    block.focus({ preventScroll: true });
  }
  retry();
}

/** Loading and error states for every screen; `ok` renders the screen itself. */
export function Show<T>({
  state,
  retry,
  notFound,
  heading,
  label,
  what,
  children,
}: {
  state: Remote<T>;
  retry: () => void;
  /** What to show when the thing asked for does not exist; it brings its own heading. */
  notFound?: ReactNode;
  /** The page has no title of its own while loading or failing: the message becomes its h1. */
  heading?: boolean;
  /** Names the retry button when a page has several blocks that can fail ("Try again: Top stories"). */
  label?: string;
  /** What failed, when only one block of a page did ("Could not load today's stories."); the reason follows it. */
  what?: string;
  children: (data: T) => ReactNode;
}) {
  const { t } = useI18n();
  if (state.status === "loading") {
    return <Loading heading={heading} />;
  }
  if (state.status === "error") {
    if (notFound && isGone(state.error)) {
      return <>{notFound}</>;
    }
    const failure = failureOf(state.error, navigator.onLine);
    const reason = t(failure === "offline" ? "errOffline" : failure === "down" ? "errDown" : "errRetry");
    const message = what ? `${what} ${reason}` : failure === "other" ? t("loadError") : reason;
    return (
      <div role="alert">
        {heading ? <h1 className="page-title">{message}</h1> : <p className="state error">{message}</p>}
        <p className="gap-above">
          <button type="button" onClick={(e) => retryKeepingFocus(e, retry)} aria-label={label ? `${t("retry")}: ${label}` : undefined}>
            {t("retry")}
          </button>
        </p>
      </div>
    );
  }
  return <>{children(state.data)}</>;
}
