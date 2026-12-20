# Run 8 fill (replaces run 6b)

Job `1a8493a12d304b4f98e5906ed45f7649` (image e9595ee). Qualifying: exit 0, 0 unplanned contacts, truth check 0/0, 672 crane views. Files: `prototype/outputs/server_b787_run8/`.

## How it was filled

- `fill_submission.py` only replaces `[[787_QUALIFYING: ...]]` placeholders. The 6b fill (b342201) already wrote values in, so no placeholder was left. I did not run the script on the docs.
- I used the script's own field functions (`load_run`, `compute`) on the 6b folder and the run 8 folder, and replaced each 6b string with the run 8 string in the five docs. Refusal gate `check_qualifies(run8)` returned no reasons.
- PLY size was set by hand: 949,010,000 bytes from the server file size (HEAD returns 405, file not downloaded). Points 67,786,418 from score.json.
- `docs/submission/build_bom_pdf.py` rebuilt `bom_h_draft.pdf` from `bom_h_draft.md` + `writeup_draft.md`.
- No `--allow-gaps`, no network call.

## Before / after

| field | 6b | run 8 |
|---|---|---|
| coverage 3 mm / 100 mm | 2.70% / 4.13% | 16.55% / 20.56% |
| RMS point-to-mesh / sample-to-cloud | 0.92 / 24.12 mm | 0.68 / 19.13 mm |
| views captured / planned | 2281 (11843 frames) / 2281 | 2853 (18675 frames) / 2853, 0 not attempted |
| mission time | 0.75 h (45 min), path 1768 s | 1.39 h (83 min), path 2258 s |
| wall time (server) | 96.2 min | 129.7 min |
| peak RAM | 5.59 GiB | 5.59 GiB (unchanged) |
| registration | on, 11843 blocks, 2 failed | on, 18675 blocks, 4 failed |
| contacts | 0 unplanned, 5 planned | 0 unplanned, 10 planned |
| min clearance (head to object) | 0.503 m | 0.478 m |
| min separation | 0.48 m ground1-ground3 t=1342 s | same value |
| PLY | not downloaded; 7,802,681 points | 949,010,000 bytes (not downloaded); 67,786,418 points |
| run folder | server_b787_final_faee6f0e | server_b787_run8 |
| screenshot | none for 6b | none for run 8 |

## Gaps left

- overlap_error: no run field. Docs say it was not measured in run 8.
- Screenshot: none exists. Docs say "none captured for run 8". A real one is still needed for the demo.
- PLY not downloaded; size is the server file size.
- wall_time / peak_ram rows stay "not used" (hosted run); README and demo_script use hosted values.
- views_planned counts the 2,853 routed views. 250 of the 3,105 were unroutable before capture and are not in that count.
- BOM page 2 still says "37-47 min (estimate)" (`bom_h_draft.md:143`, untouched).
- Min separation 0.48 m is the same as 6b; checked, it is the run 8 value.

## Wording changes (file:line)

- README.md:131 baseline 6b -> submit run 8, 672 crane views, 250 of 3,105 unroutable. :132 values only.
- docs/interview-brief.md:45 baseline 6b -> run 8 with the same limit; "registration on in run 6b" -> run 8. :71 overlap line says run 8.
- docs/submission/demo_script.md:3 beat 7 cites run 8. :77 "server timing remains pending" -> run 8 wall 129.7 min. :38-49 values.
- docs/submission/submission_packet.md:11 baseline sentence -> run 8. :34 PLY sentence. :129-130, :132 run name. :120-140 glossary values.
- docs/submission/writeup_draft.md:4 and :98 baseline 6b -> submit run 8; overlap line.
- Unchanged: older 60.6% / 75.2% non-qualifying H text, and `docs/design/` notes about 6b.
