import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { readStored, resolveLanguage, resolveSummaryLanguage, writeStored, type Lang } from "./lib";

const en = {
  skip: "Skip to content",
  navHome: "Home",
  navDigest: "Digest",
  navSettings: "Settings",
  navLabel: "Main",
  back: "Back",
  digestTitle: "Digest",
  digestIntro: "The last 24 hours, ranked by how widely and how recently each story is reported.",
  introLatest: "The last 24 hours, the newest report first.",
  introWeek: "The last 7 days, ranked by how widely and how recently each story is reported.",
  endDigest: "That is everything for the last 24 hours.",
  endWeek: "That is everything for the last 7 days.",
  viewsLabel: "View",
  view_today: "Today",
  view_latest: "Latest",
  view_week: "Week",
  coveredBy: "Covered by",
  moreOutlets: "{n} more",
  countriesMany: "{n}\u00a0countries",
  empty: "No stories in this period. Check again later.",
  emptySection: "No stories in {section} for this period. Try another section or check again later.",
  sectionsLabel: "Sections",
  section_world: "World",
  section_chile: "Chile",
  section_business: "Business",
  section_tech: "Technology",
  section_health: "Health & Science",
  section_screen: "Film & TV",
  section_sport: "Sports",
  themeButton: "Theme: {current}. Switch to {next}",
  themeIs: "Theme: {current}",
  theme_system: "system",
  theme_light: "light",
  theme_dark: "dark",
  footerCode: "Code:",
  footerDocs: "Documentation and source registry:",
  opensNewTab: "(opens in a new tab)",
  timelineHeading: "How the coverage spread",
  timelineSummary: "{outlets} outlets reported it over {span}.",
  firstReport: "first report",
  articlesCount: "{n} articles",
  timelineMore: "and {n} more outlets",
  timelineKey: "A hollow dot is an article credited to a wire agency.",
  loading: "Loading…",
  homeTitle: "One story, every source.",
  manifesto1:
    "The same event reaches you through dozens of outlets, in several languages, often from a single wire. NOW lines them up so you can see who reported it, in what order and from where.",
  manifesto2: "We count distinct sources, not copies. A wire republished by thirty outlets counts once.",
  manifesto3:
    "Every claim in a summary links to the article that supports it. When we cannot point to one, the summary says “no source”.",
  manifesto4:
    "We do not place outlets on a left-right scale. Each one has a profile that says who owns it, how we describe its editorial line and where that description comes from.",
  manifesto5: "We link, we do not copy. The articles stay with the people who wrote them.",
  homeCta: "Read today's digest",
  homeStoriesHeading: "Top stories today",
  homeStoriesAll: "All of today's stories",
  homeSourcesHeading: "Where it comes from",
  homeSourcesSummary: "{outlets} outlets in {countries} countries, in {languages} languages.",
  homeSourcesAll: "All sources and their profiles",
  loadError: "Could not load this page. Try again.",
  homeStoriesError: "Could not load today's stories. Check your connection, then try again.",
  homeSourcesError: "Could not load the sources summary. Check your connection, then try again.",
  retry: "Try again",
  notFound: "This page does not exist.",
  notFoundTitle: "Page not found",
  notFoundHint: "The address may be mistyped, or the page may have moved.",
  storyNotFound: "This story does not exist.",
  storyNotFoundTitle: "Story not found",
  storyNotFoundHint: "The address may be wrong, or the story may have been removed.",
  goHome: "Go to Home",
  distinctOne: "1 distinct source",
  distinctMany: "{n} distinct sources",
  storyUpdated: "updated {time}",
  outletOne: "1 outlet",
  outletMany: "{n} outlets",
  outletsIn: "{outlets} in {place}",
  storyFirstReported: "first reported {moment}",
  storyRepublished: "{distinct}: {n} republished a wire",
  storyRepublishedOne: "{distinct}: 1 republished a wire",
  noSummary: "No summary yet. The articles of this story are listed below.",
  noSource: "no source",
  sourcesHeading: "Sources",
  otherCoverage: "Other coverage",
  coverage: "Coverage",
  markerLabel: "Source {n}: {outlet}, {title}",
  readHere: "Read here",
  openOriginal: "Open the original",
  readerTitle: "Reader",
  readerNote: "Shown on demand and not stored.",
  readerRefused: "This source does not allow reading here.",
  readerFailed: "The article could not be loaded.",
  readerMissing: "Choose an article from a story to read it here.",
  sourcesTitle: "Sources",
  sourcesIntro: "Who publishes what we read, described with where each label comes from. There is no left-right rating.",
  country: "Country",
  language: "Language",
  type: "Type",
  ownership: "Ownership",
  editorialLine: "Editorial line",
  quality: "Quality",
  provenance: "Where this comes from",
  noProfile: "No editorial profile yet.",
  settingsTitle: "Settings",
  interfaceLanguage: "Interface language",
  settingsNote: "This changes the labels and messages of the app, not the news you receive.",
  summaryFallback: "This summary is not available in Spanish yet, so it is shown in English.",
  summaryLanguage: "Summary language",
  settingsSummaryNote: "A story with no summary in this language yet is shown in English.",
  weatherAdd: "Add weather",
  weatherUnavailable: "weather unavailable",
  weatherLoading: "loading the weather",
  weatherRange: "minimum {min}, maximum {max}",
  sky_clear: "Clear",
  sky_partly: "Partly cloudy",
  sky_cloudy: "Cloudy",
  sky_fog: "Fog",
  sky_drizzle: "Drizzle",
  sky_rain: "Rain",
  sky_snow: "Snow",
  sky_thunder: "Thunderstorm",
  sky_unknown: "Weather",
  weatherTitle: "Weather",
  weatherShowing: "The header shows the weather in {place}.",
  weatherNone: "No place chosen: the header offers to add one.",
  weatherRemove: "Remove place",
  weatherSearchLabel: "Search for a city",
  weatherSearch: "Search",
  weatherNoResults: "No city found with that name.",
  weatherSearchFailed: "The search failed. Try again.",
  weatherPick: "Choose a place",
  weatherUseLocation: "Use my location",
  weatherLocating: "Looking for your location…",
  weatherDenied: "The browser did not share your location. Search for a city instead.",
  weatherLocationFailed: "Your location could not be found. Search for a city instead.",
  weatherHere: "Your location",
  weatherSaved: "Weather set to {place}.",
  weatherRemoved: "Place removed.",
  weatherPrivacy: "The place is kept only in this browser. To show the weather, the browser asks Open-Meteo directly, and BigDataCloud to name your city when you use your location. They receive your IP address and the coordinates; this site never does.",
  type_agency: "Agency",
  type_state: "State",
  type_public: "Public",
  type_private: "Private",
  type_partisan: "Partisan",
  type_tabloid: "Tabloid",
  type_independent: "Independent",
  type_specialized: "Specialized",
  quality_high: "High",
  quality_medium: "Medium",
  quality_low: "Low",
};

export type Key = keyof typeof en;

const es: Record<Key, string> = {
  skip: "Saltar al contenido",
  navHome: "Inicio",
  navDigest: "Resumen",
  navSettings: "Ajustes",
  navLabel: "Principal",
  back: "Volver",
  digestTitle: "Resumen",
  digestIntro: "Las últimas 24 horas, ordenadas por cuán ampliamente y cuán recientemente se cubre cada historia.",
  introLatest: "Las últimas 24 horas, lo más reciente primero.",
  introWeek: "Los últimos 7 días, ordenados por cuán ampliamente y cuán recientemente se cubre cada historia.",
  endDigest: "Eso es todo lo de las últimas 24 horas.",
  endWeek: "Eso es todo lo de los últimos 7 días.",
  viewsLabel: "Vista",
  view_today: "Hoy",
  view_latest: "Últimas",
  view_week: "Semana",
  coveredBy: "Cubierta por",
  moreOutlets: "{n} más",
  countriesMany: "{n}\u00a0países",
  empty: "No hay historias en este periodo. Vuelve a mirar más tarde.",
  emptySection: "No hay historias en {section} para este periodo. Prueba otra sección o vuelve a mirar más tarde.",
  sectionsLabel: "Secciones",
  section_world: "Mundo",
  section_chile: "Chile",
  section_business: "Negocios",
  section_tech: "Tecnología",
  section_health: "Salud y ciencia",
  section_screen: "Cine y TV",
  section_sport: "Deportes",
  themeButton: "Tema: {current}. Cambiar a {next}",
  themeIs: "Tema: {current}",
  theme_system: "sistema",
  theme_light: "claro",
  theme_dark: "oscuro",
  footerCode: "Código:",
  footerDocs: "Documentación y registro de fuentes:",
  opensNewTab: "(se abre en una pestaña nueva)",
  timelineHeading: "Cómo se propagó la cobertura",
  timelineSummary: "{outlets} medios la informaron en {span}.",
  firstReport: "primer reporte",
  articlesCount: "{n} artículos",
  timelineMore: "y {n} medios más",
  timelineKey: "Un punto hueco es un artículo atribuido a una agencia de noticias.",
  loading: "Cargando…",
  homeTitle: "Una historia, todas las fuentes.",
  manifesto1:
    "Un mismo hecho te llega por decenas de medios, en varios idiomas y muchas veces desde una sola agencia. NOW los ordena para que veas quién lo contó, en qué orden y desde dónde.",
  manifesto2: "Contamos fuentes distintas, no copias. Un cable republicado por treinta medios cuenta una vez.",
  manifesto3:
    "Cada afirmación de un resumen enlaza al artículo que la respalda. Cuando no podemos señalar uno, el resumen dice «sin fuente».",
  manifesto4:
    "No ponemos a los medios en una escala de izquierda a derecha. Cada uno tiene un perfil que dice quién es su dueño, cómo describimos su línea editorial y de dónde sale esa descripción.",
  manifesto5: "Enlazamos, no copiamos. Los artículos quedan con quienes los escribieron.",
  homeCta: "Leer el resumen de hoy",
  homeStoriesHeading: "Historias destacadas de hoy",
  homeStoriesAll: "Todas las historias de hoy",
  homeSourcesHeading: "De dónde viene",
  homeSourcesSummary: "{outlets} medios en {countries} países, en {languages} idiomas.",
  homeSourcesAll: "Todas las fuentes y sus perfiles",
  loadError: "No se pudo cargar esta página. Inténtalo de nuevo.",
  homeStoriesError: "No se pudieron cargar las historias de hoy. Revisa tu conexión y vuelve a intentarlo.",
  homeSourcesError: "No se pudo cargar el resumen de fuentes. Revisa tu conexión y vuelve a intentarlo.",
  retry: "Reintentar",
  notFound: "Esta página no existe.",
  notFoundTitle: "Página no encontrada",
  notFoundHint: "Puede que la dirección esté mal escrita o que la página se haya movido.",
  storyNotFound: "Esta historia no existe.",
  storyNotFoundTitle: "Historia no encontrada",
  storyNotFoundHint: "Puede que la dirección esté mal o que la historia se haya eliminado.",
  goHome: "Ir al inicio",
  distinctOne: "1 fuente distinta",
  distinctMany: "{n} fuentes distintas",
  storyUpdated: "actualizada {time}",
  outletOne: "1 medio",
  outletMany: "{n} medios",
  outletsIn: "{outlets} en {place}",
  storyFirstReported: "primer reporte {moment}",
  storyRepublished: "{distinct}: {n} republicaron un cable",
  storyRepublishedOne: "{distinct}: 1 republicó un cable",
  noSummary: "Aún no hay resumen. Los artículos de esta historia están más abajo.",
  noSource: "sin fuente",
  sourcesHeading: "Fuentes",
  otherCoverage: "Otra cobertura",
  coverage: "Cobertura",
  markerLabel: "Fuente {n}: {outlet}, {title}",
  readHere: "Leer aquí",
  openOriginal: "Abrir el original",
  readerTitle: "Lector",
  readerNote: "Se muestra a petición y no se guarda.",
  readerRefused: "Esta fuente no permite leerla aquí.",
  readerFailed: "No se pudo cargar el artículo.",
  readerMissing: "Elige un artículo de una historia para leerlo aquí.",
  sourcesTitle: "Fuentes",
  sourcesIntro: "Quién publica lo que leemos, descrito con el origen de cada dato. No hay ninguna escala izquierda-derecha.",
  country: "País",
  language: "Idioma",
  type: "Tipo",
  ownership: "Propiedad",
  editorialLine: "Línea editorial",
  quality: "Calidad",
  provenance: "De dónde sale esto",
  noProfile: "Aún no hay perfil editorial.",
  settingsTitle: "Ajustes",
  interfaceLanguage: "Idioma de la interfaz",
  settingsNote: "Cambia las etiquetas y los mensajes de la app, no las noticias que recibes.",
  summaryFallback: "Este resumen aún no está disponible en español, por eso se muestra en inglés.",
  summaryLanguage: "Idioma de los resúmenes",
  settingsSummaryNote: "Una historia que aún no tiene resumen en este idioma se muestra en inglés.",
  weatherAdd: "Añadir clima",
  weatherUnavailable: "clima no disponible",
  weatherLoading: "cargando el clima",
  weatherRange: "mínima {min}, máxima {max}",
  sky_clear: "Despejado",
  sky_partly: "Parcialmente nublado",
  sky_cloudy: "Nublado",
  sky_fog: "Niebla",
  sky_drizzle: "Llovizna",
  sky_rain: "Lluvia",
  sky_snow: "Nieve",
  sky_thunder: "Tormenta",
  sky_unknown: "Clima",
  weatherTitle: "Clima",
  weatherShowing: "La cabecera muestra el clima de {place}.",
  weatherNone: "Sin lugar elegido: la cabecera ofrece añadir uno.",
  weatherRemove: "Quitar el lugar",
  weatherSearchLabel: "Buscar una ciudad",
  weatherSearch: "Buscar",
  weatherNoResults: "No se encontró ninguna ciudad con ese nombre.",
  weatherSearchFailed: "La búsqueda falló. Inténtalo de nuevo.",
  weatherPick: "Elige un lugar",
  weatherUseLocation: "Usar mi ubicación",
  weatherLocating: "Buscando tu ubicación…",
  weatherDenied: "El navegador no compartió tu ubicación. Busca una ciudad.",
  weatherLocationFailed: "No se pudo encontrar tu ubicación. Busca una ciudad.",
  weatherHere: "Tu ubicación",
  weatherSaved: "Clima de {place} activado.",
  weatherRemoved: "Lugar quitado.",
  weatherPrivacy: "El lugar se guarda solo en este navegador. Para mostrar el clima, el navegador consulta directamente a Open-Meteo, y a BigDataCloud para nombrar tu ciudad cuando usas tu ubicación. Ellos reciben tu dirección IP y las coordenadas; este sitio nunca.",
  type_agency: "Agencia",
  type_state: "Estatal",
  type_public: "Público",
  type_private: "Privado",
  type_partisan: "Partidista",
  type_tabloid: "Sensacionalista",
  type_independent: "Independiente",
  type_specialized: "Especializado",
  quality_high: "Alta",
  quality_medium: "Media",
  quality_low: "Baja",
};

const catalogues: Record<Lang, Record<Key, string>> = { en, es };
const STORAGE_KEY = "now.interfaceLanguage";
const SUMMARY_KEY = "now.summaryLanguage";

interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** The language of the summaries (Task 16): its own setting, which follows the interface language until chosen. */
  summaryLang: Lang;
  setSummaryLang: (lang: Lang) => void;
  t: (key: Key, values?: Record<string, string | number>) => string;
  /** Translate a registry value (type, quality) when there is a translation, else show it as is. */
  label: (prefix: "type" | "quality", value: string | null | undefined) => string;
}

const Context = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() =>
    resolveLanguage(readStored(STORAGE_KEY), navigator.language),
  );

  const [summaryChoice, setSummaryChoice] = useState<string | null>(() => readStored(SUMMARY_KEY));
  const setSummaryLang = useCallback((next: Lang) => {
    writeStored(SUMMARY_KEY, next);
    setSummaryChoice(next);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    writeStored(STORAGE_KEY, next);
    setLangState(next);
  }, []);

  const value = useMemo<I18n>(() => {
    const t: I18n["t"] = (key, values = {}) =>
      catalogues[lang][key].replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
    const label: I18n["label"] = (prefix, value) => {
      if (!value) return "";
      const key = `${prefix}_${value}` as Key;
      return key in en ? catalogues[lang][key] : value;
    };
    const summaryLang = resolveSummaryLanguage(summaryChoice, lang);
    return { lang, setLang, summaryLang, setSummaryLang, t, label };
  }, [lang, setLang, summaryChoice, setSummaryLang]);

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useI18n(): I18n {
  const value = useContext(Context);
  if (!value) throw new Error("useI18n outside I18nProvider");
  return value;
}
