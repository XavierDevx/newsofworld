import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

export type Remote<T> =
  | { status: "loading" }
  | { status: "ok"; data: T }
  | { status: "error"; error: ApiError | Error };

/** Data older than this is loaded again when the page comes back into view. */
const REFRESH_AFTER_MS = 15 * 60_000;
/** How often the ages on screen ("2 hours ago") are recomputed. */
const TICK_MS = 60_000;

/**
 * Load once per key; `reload` tries again. Requests are aborted when the page changes.
 * With `refresh`, a tab left open stays honest: its ages are recomputed every minute and on return,
 * and old data is loaded again, quietly (a failure keeps what was on screen).
 */
export function useApi<T>(load: (signal: AbortSignal) => Promise<T>, key: string, { refresh = false } = {}) {
  const [state, setState] = useState<Remote<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [, setTick] = useState(0);
  const loadedAt = useRef(0);
  const latest = useRef(load);
  latest.current = load;

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    load(controller.signal)
      .then((data) => {
        loadedAt.current = Date.now();
        setState({ status: "ok", data });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ status: "error", error: error instanceof Error ? error : new Error(String(error)) });
      });
    return () => controller.abort();
    // `load` is recreated on every render; the key says when the request really changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt]);

  const shown = state.status === "ok";
  useEffect(() => {
    if (!refresh || !shown) return;
    let pending: AbortController | null = null;
    const tick = () => setTick((n) => n + 1);
    const onReturn = () => {
      if (document.visibilityState !== "visible") return;
      tick();
      if (pending || Date.now() - loadedAt.current < REFRESH_AFTER_MS) return;
      const controller = (pending = new AbortController());
      latest
        .current(controller.signal)
        .then((data) => {
          if (controller.signal.aborted) return;
          loadedAt.current = Date.now();
          setState({ status: "ok", data });
        })
        .catch(() => undefined)
        .finally(() => (pending = null));
    };
    document.addEventListener("visibilitychange", onReturn);
    window.addEventListener("pageshow", onReturn); // back from the browser's page cache
    const timer = setInterval(() => document.visibilityState === "visible" && tick(), TICK_MS);
    return () => {
      document.removeEventListener("visibilitychange", onReturn);
      window.removeEventListener("pageshow", onReturn);
      clearInterval(timer);
      pending?.abort();
    };
  }, [key, refresh, shown]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { state, reload };
}
