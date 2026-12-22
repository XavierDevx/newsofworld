export interface SourceProfile {
  id: string;
  name: string;
  country: string | null;
  language: string | null;
  type: string | null;
  ownership?: string;
  editorial_line?: string;
  quality?: string;
  provenance?: string;
  access_policy: string;
  profile_available: boolean;
  /** the id of the outlet's main feed when this feed is one of its sections (Task 27) */
  outlet?: string | null;
}

export interface Article {
  id: number;
  title: string;
  url: string;
  extract: string;
  published_at: string | null;
  agency: string | null;
  source: SourceProfile;
}

export interface Claim {
  text: string;
  article_ids: number[];
  supported: boolean;
  label: string | null;
}

export interface Summary {
  claims: Claim[];
  /** The language the claims are really written in (Task 16); English when an older API omits it. */
  lang?: "en" | "es";
}

/** One mark of a row's coverage bar: 0 to 100 on the story's own time axis (Task 15). */
export interface CoverageMark {
  at: number;
  wire: boolean;
}

export interface StoryCard {
  id: number;
  /** business, tech, health, screen, sport or null: set by the worker (Task 13) */
  topic?: string | null;
  title: string;
  primary_article: Article;
  independent_sources: number;
  /** Task 15: the first three outlets in order of first report, how many there are in all, the
   *  countries they are from and the coverage marks. Optional so an older API still renders. */
  outlets?: { id: string; name: string }[];
  outlet_count?: number;
  countries?: string[];
  /** Outlets that used a wire agency (audit I5); older snapshots lack it. */
  wire_outlet_count?: number;
  coverage?: CoverageMark[] | null;
  article_count: number;
  first_published_at: string | null;
  last_published_at: string | null;
  summary: Summary | null;
}

export interface StoryDetail extends StoryCard {
  articles: Article[];
}

export interface StoryList {
  /** The `X-Snapshot-Published` header, not part of the body: when the snapshot was taken (Task 35). */
  published_at?: string | null;
  stories: StoryCard[];
  end: boolean;
}

export interface SourceList {
  sources: (SourceProfile & { host?: string })[];
  total: number;
}

export interface ReaderPage {
  url: string;
  title: string | null;
  text: string;
  article_id: number;
}
