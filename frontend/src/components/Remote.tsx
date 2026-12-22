import type { ReactNode } from "react";
import { ApiError } from "../api";
import { useI18n } from "../i18n";
import { Loading } from "./Loading";
import type { Remote } from "../useApi";

/** 404: there is no such thing; 422: its id is not even a number. Neither can succeed on retry. */
export function isGone(error: Error): boolean {
  return error instanceof ApiError && (error.status === 404 || error.status === 422);
}

/** Loading and error states for every screen; `ok` renders the screen itself. */
export function Show<T>({
  state,
  retry,
  notFound,
  heading,
  label,
  errorText,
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
  /** What failed, when only one block of a page did ("Could not load today's stories"); else the whole page's message. */
  errorText?: string;
  children: (data: T) => ReactNode;
}) {
  const { t } = useI18n();
  if (state.status === "loading") {
    return <Loading />;
  }
  if (state.status === "error") {
    if (notFound && isGone(state.error)) {
      return <>{notFound}</>;
    }
    return (
      <div role="alert">
        {heading ? (
          <h1 className="page-title">{errorText ?? t("loadError")}</h1>
        ) : (
          <p className="state error">{errorText ?? t("loadError")}</p>
        )}
        <p className="gap-above">
          <button type="button" onClick={retry} aria-label={label ? `${t("retry")}: ${label}` : undefined}>
            {t("retry")}
          </button>
        </p>
      </div>
    );
  }
  return <>{children(state.data)}</>;
}
