import { useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useI18n } from "../i18n";
import { paragraphs } from "../lib";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function ReaderPage() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const url = params.get("url") ?? "";
  useTitle(t("readerTitle"));
  const { state, reload } = useApi((signal) => (url ? api.read(url, signal) : Promise.reject(new ApiError(0, null))), `read-${url}`);

  const original = url ? (
    <p>
      <a href={url} target="_blank" rel="noopener noreferrer">
        {t("openOriginal")}
      </a>
    </p>
  ) : null;

  if (!url) return <p className="state">{t("readerMissing")}</p>;
  if (state.status === "loading") {
    return (
      <p className="state" role="status">
        {t("loading")}
      </p>
    );
  }
  if (state.status === "error") {
    const refused = state.error instanceof ApiError && state.error.status === 403;
    return (
      <div role="alert">
        <p className={refused ? "state" : "state error"}>{refused ? t("readerRefused") : t("readerFailed")}</p>
        <div style={{ marginTop: "1rem", display: "flex", gap: "1rem", alignItems: "center" }}>
          {original}
          {!refused && (
            <button type="button" onClick={reload}>
              {t("retry")}
            </button>
          )}
        </div>
      </div>
    );
  }
  const page = state.data;
  return (
    <>
      <div>
        <h1 className="page-title">{page.title ?? t("readerTitle")}</h1>
        <p className="meta" style={{ marginTop: "0.5rem" }}>
          {t("readerNote")}
        </p>
      </div>
      <div className="reader-text read">
        {paragraphs(page.text).map((p, i) => (
          <p key={i}>{p}</p>
        ))}
      </div>
      {original}
    </>
  );
}
