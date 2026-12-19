# Handoff for the 787 documentation pass

**84 claim revisions** across the five requested documents, plus 2 cross-reference updates. Each revised claim passage counts once per location, including repeated statements in demo narration and tables. Related qualifications in the same passage count together.

**Submission decision remains NO-GO.** The saved H plan used the object mesh. The sampled coverage and modeled stop-and-go time are diagnostic only. Registration was disabled. Continuous separation, cable clearance during travel and the floor-contact denominator remain unresolved.

## Edited files

- [docs/submission/writeup_draft.md](../../docs/submission/writeup_draft.md) — 21 claim revisions.
- [docs/submission/demo_script.md](../../docs/submission/demo_script.md) — 21 claim revisions.
- [docs/submission/submission_packet.md](../../docs/submission/submission_packet.md) — 15 claim revisions and two cross-reference updates.
- [docs/interview-brief.md](../../docs/interview-brief.md) — 24 claim revisions.
- [README.md](../../README.md) — 3 claim revisions in the results bullets under Known limits.
- [docs/design/docs_claims_pass.md](../design/docs_claims_pass.md) — line-by-line change log.
- `docs/handoff/codex_docs_pass.md` — this handoff.

The README opening, truth-boundary section and earlier timing TODO remain outside the requested edit scope. Review them before publication. No code edits, project runs, tests, PDF rebuilds or commits were made for this pass.

## Pending qualifying 787 fields

The [submission packet](../submission/submission_packet.md#5-complete-qualifying-787-placeholder-register) lists the same 21 keys. Replace each key consistently from the corresponding qualifying artifacts.

- [[787_QUALIFYING: run_folder]] — Folder containing the final run log, score, config, PLY and audit evidence.
- [[787_QUALIFYING: mode]] — Capture mode recorded in the run log.
- [[787_QUALIFYING: coverage_3mm]] — Surface coverage within 3 mm (%) using the documented denominator.
- [[787_QUALIFYING: coverage_100mm]] — Surface coverage within 100 mm (%) using the same denominator.
- [[787_QUALIFYING: floor_denominator]] — Total, floor-contact and included sample counts, with the floor rule and coordinate frame.
- [[787_QUALIFYING: rms_mm]] — Point-to-mesh RMS (mm), with sampling method and outlier cutoff stated.
- [[787_QUALIFYING: views_captured]] — Captured views, counting viewpoints separately from sensor frames.
- [[787_QUALIFYING: views_planned]] — Planned views from the same run, with skipped views accounted for.
- [[787_QUALIFYING: mission_time]] — Modeled mission duration including overhead (h or min).
- [[787_QUALIFYING: wall_time]] — Elapsed local computer time for the full job (min).
- [[787_QUALIFYING: peak_ram]] — Local peak memory (GiB), including measurement method and sampling limits.
- [[787_QUALIFYING: registration]] — Actual registration setting and whether refinement ran.
- [[787_QUALIFYING: overlap_error]] — Crane-to-ground alignment error on shared surfaces (mm), with statistic and sample count.
- [[787_QUALIFYING: unplanned_collisions]] — Unplanned events recorded in the complete contact audit, with the audit scope.
- [[787_QUALIFYING: min_clearance]] — Minimum equipment clearance (m), identifying the parts, time and sampling limits.
- [[787_QUALIFYING: min_separation]] — Minimum inter-unit envelope gap (m), with closest pair, time and checks between samples.
- [[787_QUALIFYING: cable_travel]] — Cable clearance evidence over complete travel legs, including worst location and margin.
- [[787_QUALIFYING: ply_size]] — Size of the scored PLY (bytes) and its point count.
- [[787_QUALIFYING: server_wall_time]] — Elapsed upload-to-completion time (min) for a matching hosted job.
- [[787_QUALIFYING: server_peak_ram]] — Peak hosted job memory (GiB), with method and sampling limits.
- [[787_QUALIFYING: screenshot]] — Path to the screenshot from the qualifying run.

STATUS: DONE
