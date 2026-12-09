import { useEffect } from "react";
import { api } from "../api";
import { Show } from "../components/Remote";
import { useI18n } from "../i18n";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function SourcesPage() {
  const { t, label } = useI18n();
  useTitle(t("sourcesTitle"));
  const { state, reload } = useApi((signal) => api.sources(signal), "sources");

  useEffect(() => {
    if (state.status !== "ok" || !window.location.hash) return;
    document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView();
  }, [state]);

  return (
    <>
      <div>
        <h1 className="page-title">{t("sourcesTitle")}</h1>
        <p className="page-intro">{t("sourcesIntro")}</p>
      </div>
      <Show state={state} retry={reload}>
        {(data) => (
          <div>
            {data.sources.map((source) => (
              <section className="profile" key={source.id} aria-labelledby={`h-${source.id}`}>
                <h2 id={source.id}>
                  <span id={`h-${source.id}`}>{source.name}</span>
                </h2>
                {source.profile_available ? (
                  <dl>
                    <dt>{t("country")}</dt>
                    <dd>{source.country}</dd>
                    <dt>{t("language")}</dt>
                    <dd>{source.language}</dd>
                    <dt>{t("type")}</dt>
                    <dd>{label("type", source.type)}</dd>
                    <dt>{t("ownership")}</dt>
                    <dd>{source.ownership}</dd>
                    <dt>{t("editorialLine")}</dt>
                    <dd>{source.editorial_line}</dd>
                    <dt>{t("quality")}</dt>
                    <dd>{label("quality", source.quality)}</dd>
                    <dt>{t("provenance")}</dt>
                    <dd>{source.provenance}</dd>
                  </dl>
                ) : (
                  <p className="state" style={{ marginTop: "0.5rem" }}>
                    {t("noProfile")}
                  </p>
                )}
              </section>
            ))}
          </div>
        )}
      </Show>
    </>
  );
}
