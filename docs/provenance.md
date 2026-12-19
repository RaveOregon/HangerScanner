# AI tools and provenance

This records which AI tools helped build the project, and what was not copied.

## AI tools used

| Use | Tools | Details |
|---|---|---|
| Research | Claude and ChatGPT deep research | Reports on the hardware catalog, continuous vs stop-and-go scanning, and world-frame registration. Saved in `docs/design/external_reports/`. |
| Build | Kiro Crew, with a mix of three models: Amazon Ergo, Claude Opus and Astra | Ergo drove the Kiro Crew build at first. The owner then switched to Claude Opus to drive Kiro Crew (the main conductor chat and the parallel worker agents). Ergo underperformed on this work despite strong benchmarks and low cost. |
| Side tools | Claude Code and Codex, running Opus and Astra | Code fixes and reviews. |

The owner (Steve Burns) set the goals, reviewed the work and made the design decisions. AI output was accepted only after tests or review.

## Public repositories

Public entries from other participants in the challenge were studied for ideas only. Their code was not copied, adapted or vendored. Most have no clear license, so they are treated as learn-only. Clones sit outside this repo, in a separate research folder with a RESEARCH_ONLY style notice. Findings are in `docs/homework/`.

## Open-source libraries

Used as dependencies, not copied. See `THIRD_PARTY.md`.
