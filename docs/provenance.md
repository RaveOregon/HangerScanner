# AI tools and provenance

This records which AI tools helped build the project, and what was not copied.

## AI tools used

| Tool | Models | Used for |
|---|---|---|
| Kiro (Kiro Crew agents) | Amazon Ergo, and Claude models | Main build chat and parallel worker agents: prototype code under `prototype/`, tests, run scripts, the viewer, the web app, design notes in `docs/design/`, audits, and drafts of the README and BOM. |
| Claude Code | Claude | Code fixes and reviews in this repo, such as clearance and boundary changes, run by the owner. |
| ChatGPT (deep research) | OpenAI models | Side research and write-up help: hardware catalog, scanning and registration background, BOM text. Output was read and checked by the owner. |
| Claude (research reports) | Claude | Three research reports: continuous vs stop-and-go scanning, world-frame registration, commercial hardware. Saved in `docs/design/external_reports/`. |

The owner (Steve Burns) set the goals, reviewed the work and made the design decisions. AI output was not accepted without tests or review. Code is checked by the tests under `prototype/tests/`.

## Public repositories

Public entries from other participants in the challenge were studied for ideas only. Their code was not copied, adapted or vendored. Most have no clear license, so they are treated as learn-only. Clones sit outside this repo, in a separate research folder with a RESEARCH_ONLY style notice. Findings are in `docs/homework/`.

## Open-source libraries

Used as dependencies, not copied. See `THIRD_PARTY.md`.
