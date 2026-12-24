# Game Preservation Observatory v0.2 — scope-aware data enrichment

22 December 2026. Additive upgrade from v0.1. Open preview.html in a web browser; no Python or network needed for the preview. The v0.1 archive remains separate and unchanged.

## Measured results, revision 969

| Metric | Result |
|---|---:|
| Original source records (all platforms) | 1,225 |
| PC/Windows-related source rows | 845 |
| Provisional release profiles | 845 |
| Direct Steam/GOG URL hints | 78 across 76 source rows |
| Paired baseline titles | 100 |
| v0.1 titles with candidate | 54 |
| v0.2 titles with candidate | 79 |
| v0.2 unique candidates / ambiguous / unmatched | 76 / 3 / 21 |
| Newly matched titles | 25 |
| Titles with Steam ID in candidate metadata | 55 |
| Titles with GOG ID in candidate metadata | 1 |
| Reviewed base-game identity links | 4 |
| Documentary observations | 10 |
| Source profiles with documentary observations | 7 |
| Named release/edition/build scopes documented | 8 |
| Independent hands-on tests | 0 |

Candidate coverage is not identity accuracy. Coverage was measured on the same 100 titles selected in v0.1. The enhanced run unions baseline exact candidates with live Wikidata matches using exact English labels, aliases, scope-qualified variants and identifiers from direct source links. Metadata is fetched separately; candidates are ranked by explainable rules (not calibrated confidence). Unconfirmed candidates do not become confirmed identities. The sample is purposive and not industry-representative.

Examples: the source title "Call of Duty: United Offensive (Online Multiplayer)" links to Steam app 2640 and matches the base game, while its service-specific claims must never be treated as whole-game claims. Modern Warfare 3 remains ambiguous after scope removal. The original source includes spelling/date variants and PC may denote Windows or a broader platform family.

## Documentary evidence and release scopes

The seed (evidence-seed.json) includes independent summaries of public publisher, developer and restoration project documents, accessed December 22, 2026. It is not a copy of their pages. The evidence model records the dimension, value, scope, effective date, precision, reviewed source, publication date where known, retrieval date and rationale. Links, evidence titles and named parties are retained for audit.

Examples:
- The Crew original: publisher-announced digital delisting and service retirement; community project announced a restoration release. The latter is not an independent installation or playtest.
- The Crew 2: publisher reported the Hybrid Mode offline update; not full feature parity or a fresh-install test.
- Anthem: EA lists the EA App service retirement; BioWare documented the online dependency.
- Age of Empires Online: Project Celeste reports its replacement community service.
- Battlefield: Bad Company 2 and Burnout Paradise (2008): the EA register reports PC service retirement, not campaign failure.
- Knockout City: developer-published Steam listing documents the separate Private Server Edition, app 2915930. This is not the original online-only edition.

The original 845 source rows become **provisional PC-scope profiles**, not confirmed unique Windows releases. Eight specific named variants are modeled separately under seven source profiles; the region or store remains unspecified except where documents identify it. All observations are scoped to a variant. Current status in the seven independent dimensions remains unknown until a current, scope-matched assessment is made. Historical claims are not silently promoted to current status. No binary or artwork redistribution.

## Run locally

Python 3.10+ standard library; v0.1 commands remain available in tracker.py.

```sh
python enrich.py stats
python enrich.py export
python build_preview.py
python -m unittest -v
node test_preview.cjs  # optional, requires Node
```

Live refresh (replace placeholder with real project contact):
```sh
python tracker.py ingest --contact "your real contact"
python enrich.py stage
python enrich.py match --contact "your real contact" --count 100
python enrich.py import-evidence --file evidence-seed.json
python enrich.py export
python build_preview.py
```

The evidence seed is pinned to source revision 969; do not silently transfer a reviewed record to a changed upstream revision. Inspect the new revision and explicitly map the old row to the new one. Current snapshot profiles are revision-scoped, not durable game IDs yet. The shipped database includes the evidence and four game-level reviews.

Matching supports expanding to a larger sample (e.g. --count 200) while retaining the original baseline titles for same-title comparison whenever a baseline exists; use bounded batches and a real contact. It can take longer and may hit API limits. Candidate results are stored as a distinct run. Future runs retain the exact query text; the delivered first v0.2 run stores its query hash and actual returned normalized candidates, but the raw API payloads and verbatim query list for that first run were not retained.

## Review workflow

Open export/enrichment_queue.csv or JSON for ranked candidates, source details, IDs, release dates, and the explicit ranking signals. Use title, edition, platform, year, official store IDs and other primary sources to investigate. Confirm a **base-game entity only**:
```sh
python enrich.py decide --release-id pc:969:203 --run 1 --qid Q30715994 --decision confirmed --evidence "https://store.steampowered.com/app/646910/The_Crew_2" --reason "Title, publisher, release year and Steam ID align; base-game identity only."
```
Decisions are append-only and scoped to the profile, run and QID. A conflicting confirmed entity must be rejected before confirming another. This is a local reviewer workflow; no users/authentication or public submission endpoint yet.

## Deliverables
- enrich.py: additive SQLite schema, release/edition scopes, ID hints, alias/scope matching, ranked review queue, documentary observations and export.
- evidence-seed.json: 10 curated documentary observations with source URLs.
- test_enrich.py: 11 additional tests; 24 total with v0.1.
- export/profiles.json: provisional PC profiles, documented variant scopes and reviewed observations.
- export/evidence.json: reviewed dated observations with attribution.
- export/enrichment_queue.csv and .json: separate review data, ranked by explainable score; not verified identity.
- export/v02_stats.json: paired measured matching results.
- data/tracker.sqlite: original and new tables and actual live match results.
- preview.html: offline browser; filter source status or documented evidence and expand records to read citations and source context.
- README.md: original v0.1 documentation and general source attribution.

## Verification
24 Python tests, repeated evidence import (10 then 0), SQLite integrity/foreign-key checks, exact row counts, candidate and evidence exports validation. Preview JS DOM-contract checks cover search, state filter, evidence filter, pagination, reset. No full visual browser check was available (Chromium executable unavailable in the previous environment). No independent game testing. No deployment.

## Licensing
MIT software; SKG adaptation CC BY-SA 4.0 with contributor history and revision, Wikidata CC0. Evidence seed consists of original short factual summaries and public evidence links, not copied articles. The combined adapted export uses CC BY-SA 4.0; linked sites retain their own rights. Do not copy proprietary artwork, articles or unrestricted provider databases.

## Next milestone
Improve joins with stable canonical game/release IDs across revisions, durable evidence history, store/region-specific identifiers, conflicting-observation assessment and automated evidence leads. Expand matching across all PC profiles in controlled batches and use verified identity review before publication. Add PostgreSQL/Alembic, FastAPI, production UI, CI/CD and containerized deployment after this foundation. Hosting is cloud-agnostic.
