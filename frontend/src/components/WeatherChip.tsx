import { Link } from "react-router-dom";
import { useI18n, type Key } from "../i18n";
import { degrees, type Sky } from "../weather";
import { useWeather } from "../weatherContext";

const CLOUD = "M6.2 14.2a3.1 3.1 0 0 1-.5-6.15 4.6 4.6 0 0 1 8.8-.7 3.45 3.45 0 0 1 .1 6.85z";

/** One drawing per sky, in the stroke style of the theme button (DESIGN.md 5.17). */
export function SkyIcon({ sky }: { sky: Sky }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      {sky === "clear" && (
        <>
          <circle cx="10" cy="10" r="3.4" />
          <path d="M10 2.2v1.8M10 16v1.8M2.2 10H4M16 10h1.8M4.5 4.5l1.3 1.3M14.2 14.2l1.3 1.3M4.5 15.5l1.3-1.3M14.2 5.8l1.3-1.3" />
        </>
      )}
      {sky === "partly" && (
        <>
          <circle cx="7" cy="7" r="2.6" />
          <path d="M7 2v1M2 7h1M3.5 3.5l.7.7M10.5 3.5l-.7.7" />
          <path d="M7.4 16.2a2.8 2.8 0 0 1-.3-5.55 4 4 0 0 1 7.65.1 3 3 0 0 1 .35 5.45z" />
        </>
      )}
      {(sky === "cloudy" || sky === "unknown") && <path d={CLOUD} />}
      {sky === "fog" && <path d="M3 6.5h14M5 10h12M3 13.5h10M7 17h8" />}
      {sky === "drizzle" && (
        <>
          <path d={CLOUD} transform="translate(0 -2.5)" />
          <path d="M7 15.5v.1M10 17v.1M13 15.5v.1" strokeWidth="2.2" />
        </>
      )}
      {sky === "rain" && (
        <>
          <path d={CLOUD} transform="translate(0 -2.5)" />
          <path d="M6.5 14.5l-1 2.5M10 14.5l-1 2.5M13.5 14.5l-1 2.5" />
        </>
      )}
      {sky === "snow" && (
        <>
          <path d={CLOUD} transform="translate(0 -2.5)" />
          <path d="M6.5 14.6v2.6M5.3 15.9h2.4M10 14.6v2.6M8.8 15.9h2.4M13.5 14.6v2.6M12.3 15.9h2.4" strokeWidth="1.4" />
        </>
      )}
      {sky === "thunder" && (
        <>
          <path d={CLOUD} transform="translate(0 -2.5)" />
          <path d="M10.6 12.2 8.4 15.4h3L9.4 18.4" />
        </>
      )}
    </svg>
  );
}

/**
 * The weather in the header on a wide screen and in a strip under it on a phone (DESIGN.md 5.17); one
 * component, rendered in both places, one of them hidden by CSS. It is a link to the setting, where
 * the place is chosen: there is nothing to configure in the header itself.
 */
export function WeatherChip({ where }: { where: "header" | "strip" }) {
  const { t } = useI18n();
  const { place, forecast } = useWeather();
  const className = `weather at-${where}`;
  if (!place) {
    return (
      <Link className={className} to="/settings#weather">
        <SkyIcon sky="partly" />
        <span>{t("weatherAdd")}</span>
      </Link>
    );
  }
  const today = forecast.status === "ok" ? forecast.today : null;
  // one sentence for assistive technology, built in one piece (a flex item per word would be read with stray spaces);
  // the visible pieces are hidden from it so nothing is read twice
  const spoken = today
    ? `${t(`sky_${today.sky}` as Key)}, ${place.name}, ${t("weatherRange", { min: degrees(today.min), max: degrees(today.max) })}`
    : `${place.name}, ${t(forecast.status === "error" ? "weatherUnavailable" : "weatherLoading")}`;
  return (
    <Link className={className} to="/settings#weather">
      <SkyIcon sky={today?.sky ?? "unknown"} />
      <span className="visually-hidden">{spoken}</span>
      <span className="city" aria-hidden="true">
        {place.name}
      </span>
      <span className="range" aria-hidden="true">
        {today ? `${degrees(today.min)}/${degrees(today.max)}` : forecast.status === "error" ? "—" : "…"}
      </span>
    </Link>
  );
}
