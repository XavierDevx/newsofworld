import type { ReactNode } from "react";
import { ApiError } from "../api";
import { useI18n } from "../i18n";
import { Loading } from "./Loading";
import type { Remote } from "../useApi";

/** Loading and error states for every screen; `ok` renders the screen itself. */
export function Show<T>({
  state,
  retry,
  notFound,
  heading,
  label,
  children,
}: {
  state: Remote<T>;
  retry: () => void;
  notFound?: string;
  /** The page has no title of its own while loading or failing: the message becomes its h1. */
  heading?: boolean;
  /** Names the retry button when a page has several blocks that can fail ("Try again: Top stories"). */
  label?: string;
  children: (data: T) => ReactNode;
}) {
  const { t } = useI18n();
  if (state.status === "loading") {
    return <Loading />;
  }
  if (state.status === "error") {
    // 404: no such story; 422: the id is not even a number. Neither can succeed on retry.
    const gone = state.error instanceof ApiError && (state.error.status === 404 || state.error.status === 422);
    if (notFound && gone) {
      return heading ? <h1 className="page-title">{notFound}</h1> : <p className="state">{notFound}</p>;
    }
    return (
      <div role="alert">
        {heading ? (
          <h1 className="page-title">{t("loadError")}</h1>
        ) : (
          <p className="state error">{t("loadError")}</p>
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
