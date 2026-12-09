import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../api";
import { Show } from "../components/Remote";
import { useI18n } from "../i18n";
import { safeDecode } from "../lib";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

/** The source registry is written in English. */
const REGISTRY_LANG = "en";

export function SourcesPage() {
  const { t, label } = useI18n();
  useTitle(t("sourcesTitle"));
  const { state, reload } = useApi((signal) => api.sources(signal), "sources");

  const { hash } = useLocation();
  useEffect(() => {
    if (state.status !== "ok" || !hash) return;
    document.getElementById(safeDecode(hash.slice(1)))?.scrollIntoView();
  }, [state, hash]);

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
                    <dd lang={REGISTRY_LANG}>{source.ownership}</dd>
                    <dt>{t("editorialLine")}</dt>
                    <dd lang={REGISTRY_LANG}>{source.editorial_line}</dd>
                    <dt>{t("quality")}</dt>
                    <dd>{label("quality", source.quality)}</dd>
                    <dt>{t("provenance")}</dt>
                    <dd lang={REGISTRY_LANG}>{source.provenance}</dd>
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
