import { useI18n } from "../i18n";

/** The interface language, one press away: it shows the language it switches to, in that language. */
export function LangButton() {
  const { lang, setLang } = useI18n();
  const other = lang === "es" ? "en" : "es";
  return (
    <button
      type="button"
      className="lang-button"
      lang={other}
      aria-label={other === "es" ? "ES: cambiar a español" : "EN: switch to English"}
      onClick={() => setLang(other)}
    >
      {other.toUpperCase()}
    </button>
  );
}
