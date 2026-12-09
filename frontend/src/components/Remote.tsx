import type { ReactNode } from "react";
import { ApiError } from "../api";
import { useI18n } from "../i18n";
import type { Remote } from "../useApi";

/** Loading and error states for every screen; `ok` renders the screen itself. */
export function Show<T>({
  state,
  retry,
  notFound,
  children,
}: {
  state: Remote<T>;
  retry: () => void;
  notFound?: string;
  children: (data: T) => ReactNode;
}) {
  const { t } = useI18n();
  if (state.status === "loading") {
    return (
      <p className="state" role="status">
        {t("loading")}
      </p>
    );
  }
  if (state.status === "error") {
    if (notFound && state.error instanceof ApiError && state.error.status === 404) {
      return <p className="state">{notFound}</p>;
    }
    return (
      <div role="alert">
        <p className="state error">{t("loadError")}</p>
        <p style={{ marginTop: "1rem" }}>
          <button type="button" onClick={retry}>
            {t("retry")}
          </button>
        </p>
      </div>
    );
  }
  return <>{children(state.data)}</>;
}
