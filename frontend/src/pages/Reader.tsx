import { useLocation, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { BackLink } from "../components/BackLink";
import { retryKeepingFocus } from "../components/Remote";
import { READER } from "../features";
import { useI18n } from "../i18n";
import { paragraphs, safeHttpUrl } from "../lib";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

/** The article's language, handed over by the story page; a direct visit does not know it. */
function useTextLang(): string | undefined {
  const { state } = useLocation();
  const lang = (state as { lang?: unknown } | null)?.lang;
  return typeof lang === "string" && /^[a-z]{2,3}(-[A-Za-z0-9]+)*$/.test(lang) ? lang : undefined;
}

/** The link to the original comes from the API (the stored article), never from the query string. */
function OriginalLink({ href }: { href: string | null }) {
  const { t } = useI18n();
  if (!href) return null;
  return (
    <p>
      <a href={href} target="_blank" rel="noopener noreferrer">
        {t("openOriginal")}
        <span className="visually-hidden"> {t("opensNewTab")}</span>
      </a>
    </p>
  );
}

function ReaderBody() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const textLang = useTextLang();
  const url = params.get("url") ?? "";
  useTitle(t("readerTitle"));
  const { state, reload } = useApi(
    (signal) => (url ? api.read(url, signal) : Promise.reject(new ApiError(0, null))),
    `read-${url}`,
  );

  if (!url) return <h1 className="page-title">{t("readerMissing")}</h1>;
  if (state.status === "loading") {
    return (
      <>
        <h1 className="visually-hidden">{t("readerTitle")}</h1>
        <p className="state" role="status">
          {t("loading")}
        </p>
      </>
    );
  }
  if (state.status === "error") {
    const refused = state.error instanceof ApiError && state.error.status === 403;
    // only a refusal carries the stored article's URL; a 400 or 404 means `url` is not ours to link
    const detail = state.error instanceof ApiError ? (state.error.detail as { original_url?: unknown } | null) : null;
    const original = refused ? safeHttpUrl(detail?.original_url) : null;
    return (
      <div role="alert">
        <h1 className={refused ? "page-title" : "page-title error-title"}>
          {refused ? t("readerRefused") : t("readerFailed")}
        </h1>
        <div className="gap-above actions">
          <OriginalLink href={original} />
          {!refused && (
            <button type="button" onClick={(e) => retryKeepingFocus(e, reload)}>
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
        <h1 className="page-title" lang={textLang}>
          {page.title ?? t("readerTitle")}
        </h1>
        <p className="meta gap-small">
          {t("readerNote")}
        </p>
      </div>
      <div className="reader-text read" lang={textLang}>
        {paragraphs(page.text).map((p, i) => (
          <p key={i}>{p}</p>
        ))}
      </div>
      <OriginalLink href={safeHttpUrl(page.url)} />
    </>
  );
}

/** A build with no reader (features.ts): an old link lands here. Nothing is asked and nothing linked. */
function ReaderPaused() {
  const { t } = useI18n();
  useTitle(t("readerTitle"));
  return <h1 className="page-title">{t("readerPaused")}</h1>;
}

export function ReaderPage() {
  return (
    <>
      <BackLink fallback="/digest" />
      {READER ? <ReaderBody /> : <ReaderPaused />}
    </>
  );
}
