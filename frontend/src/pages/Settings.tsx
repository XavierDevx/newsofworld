import { WeatherProvider } from "../weatherContext";
import { Link } from "react-router-dom";
import { WeatherChip } from "../components/WeatherChip";
import { WeatherSettings } from "../components/WeatherSettings";
import { useI18n } from "../i18n";
import type { Lang } from "../lib";
import { useTitle } from "../useTitle";

const CHOICES: { value: Lang; name: string }[] = [
  { value: "en", name: "English" },
  { value: "es", name: "Español" },
];

function Settings() {
  const { t, lang, setLang } = useI18n();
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
      <WeatherChip />
      <WeatherSettings />
      <section className="section" aria-labelledby="about">
        <h2 id="about">{t("aboutHeading")}</h2>
        <p>{t("about1")}</p>
        <p>{t("about2")}</p>
        <p>
          <Link to="/sources">{t("homeSourcesAll")}</Link>
        </p>
      </section>
    </>
  );
}

/** The weather is asked for only here, where it is shown. */
export function SettingsPage() {
  return (
    <WeatherProvider>
      <Settings />
    </WeatherProvider>
  );
}
