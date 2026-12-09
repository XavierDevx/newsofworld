import { WeatherSettings } from "../components/WeatherSettings";
import { useI18n } from "../i18n";
import type { Lang } from "../lib";
import { useTitle } from "../useTitle";

const CHOICES: { value: Lang; name: string }[] = [
  { value: "en", name: "English" },
  { value: "es", name: "Español" },
];

export function SettingsPage() {
  const { t, lang, setLang, summaryLang, setSummaryLang } = useI18n();
  useTitle(t("settingsTitle"));
  return (
    <>
      <h1 className="page-title">{t("settingsTitle")}</h1>
      <fieldset>
        <legend>{t("interfaceLanguage")}</legend>
        {CHOICES.map((choice) => (
          <label className="choice" key={choice.value}>
            <input
              type="radio"
              name="interface-language"
              value={choice.value}
              checked={lang === choice.value}
              onChange={() => setLang(choice.value)}
            />
            <span lang={choice.value}>{choice.name}</span>
          </label>
        ))}
      </fieldset>
      <p className="meta">{t("settingsNote")}</p>
      <fieldset>
        <legend>{t("summaryLanguage")}</legend>
        {CHOICES.map((choice) => (
          <label className="choice" key={choice.value}>
            <input
              type="radio"
              name="summary-language"
              value={choice.value}
              checked={summaryLang === choice.value}
              onChange={() => setSummaryLang(choice.value)}
            />
            <span lang={choice.value}>{choice.name}</span>
          </label>
        ))}
      </fieldset>
      <p className="meta">{t("settingsSummaryNote")}</p>
      <WeatherSettings />
    </>
  );
}
