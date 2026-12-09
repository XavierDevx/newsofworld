import { useEffect, useRef, useState, type FormEvent } from "react";
import { useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { currentPosition, nameOfPosition, searchPlaces, type FoundPlace } from "../weather";
import { useWeather } from "../weatherContext";

type Message = { kind: "status" | "error"; text: string } | null;

/** Choosing the place the header shows the weather of (DESIGN.md 5.17): by name, or by the browser's position. */
export function WeatherSettings() {
  const { t, lang } = useI18n();
  const { place, choose, remove } = useWeather();
  const { hash } = useLocation();
  const section = useRef<HTMLElement>(null);
  const [text, setText] = useState("");
  const [results, setResults] = useState<FoundPlace[]>([]);
  const [message, setMessage] = useState<Message>(null);
  const [busy, setBusy] = useState(false);

  // the header's link lands here
  useEffect(() => {
    if (hash === "#weather") section.current?.scrollIntoView();
  }, [hash]);

  const picked = (found: { name: string; lat: number; lon: number }) => {
    choose({ name: found.name, lat: found.lat, lon: found.lon });
    setResults([]);
    setText("");
    setMessage({ kind: "status", text: t("weatherSaved", { place: found.name }) });
  };

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (text.trim().length < 2 || busy) return;
    setBusy(true);
    setResults([]);
    setMessage(null);
    try {
      const found = await searchPlaces(text, lang);
      setResults(found);
      setMessage(found.length === 0 ? { kind: "status", text: t("weatherNoResults") } : null);
    } catch {
      setMessage({ kind: "error", text: t("weatherSearchFailed") });
    } finally {
      setBusy(false);
    }
  };

  const useLocation_ = async () => {
    if (busy) return;
    setBusy(true);
    setResults([]);
    setMessage({ kind: "status", text: t("weatherLocating") });
    try {
      const position = await currentPosition();
      // the weather does not need a name: if the second service fails, the place is still usable
      const name = await nameOfPosition(position.lat, position.lon, lang).catch(() => null);
      picked({ name: name ?? t("weatherHere"), ...position });
    } catch (error) {
      setMessage({ kind: "error", text: t(error === "denied" ? "weatherDenied" : "weatherLocationFailed") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="weather" ref={section} className="weather-settings" aria-labelledby="weather-h" tabIndex={-1}>
      <h2 id="weather-h">{t("weatherTitle")}</h2>
      <p>{place ? t("weatherShowing", { place: place.name }) : t("weatherNone")}</p>
      {place && (
        <p>
          <button
            type="button"
            onClick={() => {
              remove();
              setMessage({ kind: "status", text: t("weatherRemoved") });
            }}
          >
            {t("weatherRemove")}
          </button>
        </p>
      )}
      <form className="weather-search" onSubmit={search}>
        <label htmlFor="weather-q">{t("weatherSearchLabel")}</label>
        <div className="row">
          <input id="weather-q" type="search" value={text} maxLength={80} autoComplete="off" onChange={(e) => setText(e.target.value)} />
          <button type="submit" disabled={busy || text.trim().length < 2}>
            {t("weatherSearch")}
          </button>
        </div>
      </form>
      {results.length > 0 && (
        <ul className="weather-results" aria-label={t("weatherPick")}>
          {results.map((found) => (
            <li key={`${found.lat},${found.lon}`}>
              <button type="button" onClick={() => picked(found)}>
                {found.detail}
              </button>
            </li>
          ))}
        </ul>
      )}
      <p>
        <button type="button" onClick={useLocation_} disabled={busy}>
          {t("weatherUseLocation")}
        </button>
      </p>
      <div role={message?.kind === "error" ? "alert" : "status"} className={message?.kind === "error" ? "state error" : "meta"}>
        {message?.text}
      </div>
      <p className="meta">{t("weatherPrivacy")}</p>
    </section>
  );
}
