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
}

export interface StoryCard {
  id: number;
  /** business, tech, health, screen, sport or null: set by the worker (Task 13) */
  topic?: string | null;
  title: string;
  primary_article: Article;
  independent_sources: number;
  article_count: number;
  first_published_at: string | null;
  last_published_at: string | null;
  summary: Summary | null;
}

export interface StoryDetail extends StoryCard {
  articles: Article[];
}

export interface StoryList {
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
