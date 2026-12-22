# Task 36, part 2: how many outlets used a wire (audit finding I5)

A public API change (one added field), approved by Javier on 2026-12-22: "a real 'outlets that used a wire' count". Additive only, covered by the publish snapshots and the Worker conformance test, no schema migration, no meaningful extra Neon transfer. The front end is not part of this task.

## The field

`wire_outlet_count` (integer, 0 or more, never above `outlet_count`) on every story: the cards of `GET /digest` and `GET /stories`, and `GET /stories/{id}`.

It is the number of distinct **outlets** (the sections of one outlet are one) with at least one article that:

- carries an agency credit ("(AFP)", "Según EFE"), or
- is a copy (same syndication key or near-identical text) of an article that carries one.

An agency's own feed is not counted: Xinhua did not take Xinhua from anyone. A copy shared by several outlets with no agency credit anywhere is not a known wire and counts 0.

The number is a lower bound: a credit the normalizer does not recognise is missed. It is **not** `outlet_count - independent_sources` (that is the number of repeats).

## Cost

No new query and no new column: `agency` and `syndication_key` are already read with the articles. Extra Neon transfer: none. Each story gains about 22 bytes of JSON (API answers and D1 rows). The first publish after the deploy rewrites every story page and list once.

## For the front end

- Show it only when the field is present and above 0: "1 outlet used a wire" / "{n} outlets used a wire"; in Spanish "1 medio usó una agencia" / "{n} medios usaron una agencia". Replace today's "N republished a wire", which is computed from the wrong numbers.
- When there are fewer distinct sources than outlets and the field is 0 or missing, say "repeated texts count once", with no mention of a wire.
- Keep the field optional in `types.ts` and check it in `api.ts` only when present (older snapshots lack it).
- `DESIGN.md` §5.2 quotes the old sentence and needs the same change.
