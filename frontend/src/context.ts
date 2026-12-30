// Context dossiers: static JSON written by `python -m now.context_export`. No API.
import type { Lang } from "./lib";

export type Words = Record<Lang, string>;
export interface Evidence {
  id: string;
  url: string;
  publisher: string;
  title?: string | null;
  checked: "unopened" | "search_summary" | "opened" | "reviewed";
}
export interface ContextEvent {
  id: string;
  date: string;
  line: Words;
  status: "official_act" | "reported" | "alleged";
  evidence: string[];
}
export interface Relation {
  source: string;
  target: string;
  kind: "cause" | "precedent" | "reaction" | "escalation";
  basis: "inferred" | "stated";
  line: Words;
  evidence: string[];
}
export interface DossierRef {
  id: string;
  title: Words;
}
export interface Concept {
  id: string;
  name: Words;
  why: Words;
  evidence: string[];
  other: Words | null;
  also_in: DossierRef[];
}
export interface Dossier extends DossierRef {
  as_of: string;
  draft: boolean;
  licence: string | null;
  evidence: Evidence[];
  events: ContextEvent[];
  now: string[];
  chain: string[];
  relations: Relation[];
  positions: { actor: Words; local: boolean; line: Words; evidence: string[] }[];
  unconfirmed: Words[];
  concepts: Concept[];
  gaps: { after: string; before: string; line: Words }[];
}
export interface DossierSummary extends DossierRef {
  as_of: string;
  draft: boolean;
}

/** The file's content, or null when there is no such file: a static host may answer a missing one
 *  with the app's own page and status 200. */
export async function readJson<T>(path: string, signal: AbortSignal): Promise<T | null> {
  // a connection that never answers is given up on, as the old API calls were (Task 36, I7)
  // by hand: AbortSignal.any is missing in older phones' browsers
  const controller = new AbortController();
  const stop = () => controller.abort(signal.reason);
  signal.addEventListener("abort", stop);
  if (signal.aborted) stop();
  const timer = setTimeout(() => controller.abort(new DOMException("too slow", "TimeoutError")), 15_000);
  try {
    const response = await fetch(path, { signal: controller.signal });
    if (response.status === 404) return null;
    if (!response.ok) {
      const error = new Error(`${path}: ${response.status}`);
      if (response.status >= 500) error.name = "ServiceError";
      throw error;
    }
    if (!(response.headers.get("content-type") ?? "").includes("json")) return null;
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", stop);
  }
}

export async function loadIndex(signal: AbortSignal): Promise<DossierSummary[]> {
  const index = await readJson<DossierSummary[]>("/context/index.json", signal);
  if (!index) throw new Error("/context/index.json is missing");
  return index;
}

export async function loadDossier(id: string, signal: AbortSignal): Promise<Dossier | null> {
  if (!/^[a-z0-9-]+$/.test(id) || id === "index") return null;
  return readJson<Dossier>(`/context/${id}.json`, signal);
}

export type Point =
  | { kind: "event"; event: ContextEvent; now: boolean }
  | { kind: "gap"; line: Words };

/** The antecedents and then what happened, with each gap between its two neighbours. */
export function timeline(d: Dossier): Point[] {
  const events = new Map(d.events.map((e) => [e.id, e]));
  return [...d.chain, ...d.now].flatMap((id) => {
    const event = events.get(id);
    if (!event) return [];
    const point: Point = { kind: "event", event, now: d.now.includes(id) };
    const gap = d.gaps.find((g) => g.after === id);
    return gap ? [point, { kind: "gap", line: gap.line } as Point] : [point];
  });
}

/** A date as precise as it is known: a year, a month or a day. */
export function formatEventDate(date: string, lang: Lang): string {
  const [year, month, day] = date.split("-").map(Number);
  if (!month) return String(year);
  return new Intl.DateTimeFormat(lang === "es" ? "es" : "en-GB", {
    year: "numeric",
    month: "long",
    day: day ? "numeric" : undefined,
    timeZone: "UTC",
  }).format(Date.UTC(year!, month - 1, day || 1));
}

/** The graph's drawing is 720 × 500. Concepts sit above and below the event, four to a row at most;
 *  the event each one leads to sits beyond it. Fixed slots, so boxes never overlap. */
export const CONCEPT_BOX = { width: 160, height: 60 };
export const OTHER_BOX = { width: 150, height: 56 };
export const CENTRE = { x: 270, y: 222, width: 180, height: 56 };

type At = { x: number; y: number };

export function graphLayout(concepts: Concept[]): { concept: At; other: At | null }[] {
  const above = Math.ceil(concepts.length / 2);
  return concepts.map((c, i) => {
    const top = i < above;
    const row = top ? above : concepts.length - above;
    const middle = 360 + ((top ? i : i - above) - (row - 1) / 2) * 180;
    const at = (box: typeof OTHER_BOX, y: number) => ({ x: middle - box.width / 2, y });
    return {
      concept: at(CONCEPT_BOX, top ? 100 : 340),
      other: c.other || c.also_in.length ? at(OTHER_BOX, top ? 8 : 436) : null,
    };
  });
}
