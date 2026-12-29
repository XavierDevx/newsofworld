import { Link } from "react-router-dom";
import { Show } from "../components/Remote";
import { formatEventDate, loadIndex } from "../context";
import { useI18n } from "../i18n";
import { useApi } from "../useApi";
import { useTitle } from "../useTitle";

export function ContextList() {
  const { t, lang } = useI18n();
  useTitle(t("contextTitle"));
  const { state, reload } = useApi(loadIndex, "context");
  return (
    <>
      <h1 className="page-title">{t("contextTitle")}</h1>
      <p className="page-intro">{t("contextIntro")}</p>
      <Show state={state} retry={reload}>
        {(dossiers) =>
          dossiers.length === 0 ? (
            <p className="state">{t("contextEmpty")}</p>
          ) : (
            <ul className="context-list">
              {dossiers.map((d) => (
                <li key={d.id}>
                  <Link to={`/context/${d.id}`}>{d.title[lang]}</Link>
                  <p className="context-outlet">
                    {t("contextAsOf", { date: formatEventDate(d.as_of, lang) })}
                  </p>
                  {d.draft ? <p className="context-draft">{t("contextDraft")}</p> : null}
                </li>
              ))}
            </ul>
          )
        }
      </Show>
    </>
  );
}
