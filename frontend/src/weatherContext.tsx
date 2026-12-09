import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { readStored, writeStored } from "./lib";
import { fetchToday, parseStoredPlace, PLACE_KEY, type Place, type Today } from "./weather";

export type Forecast = { status: "none" } | { status: "loading" } | { status: "ok"; today: Today } | { status: "error" };

interface WeatherState {
  place: Place | null;
  forecast: Forecast;
  choose: (place: Place) => void;
  remove: () => void;
}

const Context = createContext<WeatherState | null>(null);

/** The chosen place (kept in this browser only) and today's forecast for it, fetched once per load and per change. */
export function WeatherProvider({ children }: { children: ReactNode }) {
  const [place, setPlace] = useState<Place | null>(() => parseStoredPlace(readStored(PLACE_KEY)));
  const [forecast, setForecast] = useState<Forecast>(() => (place ? { status: "loading" } : { status: "none" }));
  const { lat, lon } = place ?? { lat: 0, lon: 0 };
  const chosen = place !== null;

  useEffect(() => {
    if (!chosen) {
      setForecast({ status: "none" });
      return;
    }
    const controller = new AbortController();
    setForecast({ status: "loading" });
    fetchToday({ name: "", lat, lon }, controller.signal).then(
      (today) => !controller.signal.aborted && setForecast(today ? { status: "ok", today } : { status: "error" }),
      () => !controller.signal.aborted && setForecast({ status: "error" }),
    );
    return () => controller.abort();
  }, [chosen, lat, lon]);

  const choose = useCallback((next: Place) => {
    writeStored(PLACE_KEY, JSON.stringify(next));
    setPlace(next);
  }, []);
  const remove = useCallback(() => {
    writeStored(PLACE_KEY, ""); // an empty value reads as "no place"
    setPlace(null);
  }, []);

  const value = useMemo(() => ({ place, forecast, choose, remove }), [place, forecast, choose, remove]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useWeather(): WeatherState {
  const value = useContext(Context);
  if (!value) throw new Error("useWeather outside WeatherProvider");
  return value;
}
