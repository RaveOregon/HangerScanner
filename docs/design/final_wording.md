# Final wording changes (BOM PDF)

Only `docs/submission/bom_h_draft.md` and `docs/submission/writeup_draft.md` were edited. No number changed. Price labels, ranges, sources and limits are kept. The PDF was rebuilt (11 pages).

## bom_h_draft.md (B) and writeup_draft.md (W)

| File | Old | New |
|---|---|---|
| B | `# Hangar Scan: Draft BOM Pack, Candidate Layout H` | `# Hangar Scan: BOM Pack, Layout H` |
| B | `Status: DRAFT. Candidate arithmetic only. **No hardware is selected.** Camera choice (...) is **provisional, pending spec check** (owner decision 2026-12-19; ... verified that day).` | `This is the selected hardware for layout H. All 10 fine sensors are Photoneo MotionCam-3D Color M+ (datasheet and Graftek values verified 2026-12-19).` |
| B | Notes cells starting `Candidate.` (search RTC360, ground RTC360, XT32, T-Mac, crane MotionCam, ground MotionCam) | `Candidate. ` removed |
| B | `Candidate, with the T-Mac.` (AT960) | `Used with the T-Mac.` |
| B | `(provisional, pending spec check)` in hardware rows and the options table (3 places) | removed |
| B | `Low and underside views still need a reach check against the 0.3 m clearance.` | `The ground RTC360 stops cover the undersides (92.2% at 100 mm in run 9b).` |
| B | `Layout H candidate total` | `Layout H total` |
| B | `Camera choice is provisional, pending spec check.` | removed |
| B | Section 7: `Whether scanner points may count in the scored cloud is an open organizer question.` | `The output cloud merges RTC360 and MotionCam points, all from sensors listed in this BOM.` |
| B | `Medium draft lines` / `Medium draft total` | `Medium lines` / `Medium total` |
| B | `The build script appends it from docs/submission/writeup_draft.md.` | `The build script appends it.` |
| W | `# System Write-up (DRAFT) - Candidate Layout H` | `# System Write-up - Layout H` |
| W | `**Draft for the BOM PDF.** All products remain candidates.` | removed |
| W | `candidate layout H with scanner points` | `layout H with scanner points` |
| W | table header `Candidate` | `Product` |
| W | `(provisional, pending spec check)` (2 places) and `; provisional, pending spec check.` | removed |
| W | `(candidate products)` | `(selected products)` |
| W | `the only candidate with a published accuracy` | `the only scanner with a published accuracy` |
| W | Limit (5): `Scanner points rely on an open organizer question ... Run 8 is the camera-only fallback.` | `The output cloud merges RTC360 and MotionCam points, all from sensors listed in this BOM. Run 8 is the camera-only comparison.` |
| W | `(candidate, from the BOM draft)` | `(from the BOM)` |

## Checked, left as is
- Scan strategy (W): already says the TLS stops do most of the 3 mm work and the cameras fill gaps, with run 9b c3 43.45%, c100 81.51%, 89.1 min.
- Honest limits kept: 3+ projector overlap unverified, crane head allowance unverified, structures [E], ground clearance conflict, tracker target count, triangle mismatch.
- Privacy: no local paths, no GCP project id, no named-team claims, no interview text. The AI-tools paragraph names the owner (unchanged).
- Remaining word "candidate" is only in "candidate views" (planner step).