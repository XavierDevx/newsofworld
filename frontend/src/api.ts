import type { ReaderPage, SourceList, StoryDetail, StoryList } from "./types";

// No /api prefix on the server: the dev server and the production proxy add and strip it.
const BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(`HTTP ${status}`);
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${BASE}${path}`, { signal, headers: { accept: "application/json" } });
  if (!response.ok) {
    let detail: unknown = null;
    try {
      detail = (await response.json())?.detail ?? null;
    } catch {
      /* the body is not JSON: the status is enough */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export const api = {
  digest: (signal?: AbortSignal) => getJson<StoryList>("/digest", signal),
  stories: (signal?: AbortSignal) => getJson<StoryList>("/stories", signal),
  story: (id: string, signal?: AbortSignal) =>
    getJson<StoryDetail>(`/stories/${encodeURIComponent(id)}`, signal),
  sources: (signal?: AbortSignal) => getJson<SourceList>("/sources?limit=500", signal),
  read: (url: string, signal?: AbortSignal) =>
    getJson<ReaderPage>(`/read?url=${encodeURIComponent(url)}`, signal),
};
