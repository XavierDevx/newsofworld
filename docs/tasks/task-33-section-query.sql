-- Task 33, step 3: which sections and feeds produce stories that several outlets cover, to decide
-- what to drop (docs/tasks/task-33-free-hosting.md, sections 3 and 8).
--
-- Read-only and cheap: it returns counts only (no title, extract or URL), one row per section and
-- one per feed (under 200 rows, a few kB of transfer). Run it after 2027-01-01, with the direct URL:
--
--   psql "$DATABASE_URL" -X -f docs/tasks/task-33-section-query.sql
--
-- (or paste it in the Neon SQL editor).
--
-- How to read it:
--   * "outlet" is what retention counts: the feeds of one outlet (sources.outlet) are one. Copies
--     of one wire by two outlets count as two, so this is not the site's "distinct sources".
--   * multi = stories with 2 or more outlets; 3plus = with 3 or more.
--   * Stories first reported in the last 72 h are left out: they can still gain outlets.
--   * Sections are the site's: world is every story but sport; chile is the worker's Chile flag and
--     at least half of the articles from Chilean outlets (here over all the story's articles, the
--     site looks only at its window); health includes science. A story can be in world and in
--     others, so the section rows do not add up. "(none)" is a story with no topic.
--   * Echo is not context: gadget blogs repeating one rumour also count as multi.
--   * It describes only what the database holds (retention, purges, feeds added later).

BEGIN TRANSACTION READ ONLY;

-- 1. Per section
WITH s AS (
  SELECT st.id, st.topic, st.chile,
         count(DISTINCT coalesce(src.outlet, src.id)) AS outlets,
         count(*) AS articles,
         count(*) FILTER (WHERE src.country = 'CL') AS cl_articles
  FROM stories st
  JOIN articles a ON a.story_id = st.id
  JOIN sources src ON src.id = a.source_id
  WHERE st.first_published_at < now() - interval '72 hours'
  GROUP BY st.id, st.topic, st.chile),
tagged AS (
  SELECT coalesce(topic, '(none)') AS section, outlets, articles FROM s
  UNION ALL
  SELECT 'world', outlets, articles FROM s WHERE topic IS DISTINCT FROM 'sport'
  UNION ALL
  SELECT 'chile', outlets, articles FROM s WHERE chile AND cl_articles * 2 >= articles)
SELECT section,
       count(*) AS stories,
       count(*) FILTER (WHERE outlets >= 2) AS stories_multi,
       count(*) FILTER (WHERE outlets >= 3) AS stories_3plus,
       round(100.0 * count(*) FILTER (WHERE outlets >= 2) / count(*), 1) AS pct_multi,
       sum(articles) AS articles
FROM tagged
GROUP BY section
ORDER BY pct_multi, section;

-- 2. Per feed: the share of its articles that landed in a story other outlets also cover
WITH s AS (
  SELECT st.id, st.topic, count(DISTINCT coalesce(src.outlet, src.id)) AS outlets
  FROM stories st
  JOIN articles a ON a.story_id = st.id
  JOIN sources src ON src.id = a.source_id
  WHERE st.first_published_at < now() - interval '72 hours'
  GROUP BY st.id, st.topic)
SELECT a.source_id,
       mode() WITHIN GROUP (ORDER BY coalesce(s.topic, '(none)')) AS main_topic,
       count(*) AS articles,
       count(DISTINCT s.id) FILTER (WHERE s.outlets >= 2) AS stories_multi,
       round(100.0 * count(*) FILTER (WHERE s.outlets >= 2) / count(*), 1) AS pct_multi,
       round(100.0 * count(*) FILTER (WHERE s.outlets >= 3) / count(*), 1) AS pct_3plus
FROM articles a
JOIN s ON s.id = a.story_id
GROUP BY a.source_id
ORDER BY pct_multi, articles DESC, a.source_id;

COMMIT;
