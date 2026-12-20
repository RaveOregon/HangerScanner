# README and sensor config update for run 9b

Files: `README.md`, `docs/submission/sensor_config_draft.json` (path kept), this note.

## docs/submission/sensor_config_draft.json

- Title, `status` and `selection_status` are now `final` (were draft / none_selected). Date 2026-12-20. A new `entry` block names run 9b, `prototype/config/medium_h_tls.json`, the BOM and `docs/design/tls_in_cloud.md`.
- New sensor `medium_ground_tls`: 2 x Leica RTC360 on ground carriers (lift column about 2.5 m, 9 extra stations at 1.3 m and 2.5 m, 50 s dome, 3 carriers in parallel). FOV, range, resolution, noise and datasheet URL are the values of the existing RTC360 entry. The 6 mm at 10 m, 0.4 mm range noise and 18 arcsec angle noise come from `medium_h_tls.json` and the run 9b write-up. No new numbers.
- Medium section is now the entry: 15 sensors (16 with the T-Mac target). Sum: 1 search RTC360 + 2 ground RTC360 + 1 XT32 + 1 AT960-XR + 4 crane + 6 ground M+ = 15. Checked by script.
- `candidate_bom_usd` for medium: 422,884 to 665,900 (old 346,338 to 515,900 plus 76,546 and 150,000 for the 2 RTC360, same as the BOM). Lift columns and structures are excluded.
- Small section labelled as the reference layout for the fast demo config.
- Removed "provisional" and "placeholder" wording from the entry sensors, notes and caveat. The `alternates` note now says these products were compared and not used.
- Every medium sensor has fov_deg, range_m, resolution, noise and datasheet_url (script assert). File parses with python `json.load`.

## README.md

- Section 1: crane head has 4 sensors, 5 ground robots carry 6; removed "Hardware products are not final".
- Section 4: the main command is now `run_small.py --stl ... --output-dir out --seed 11 --config prototype/config/medium_h_tls.json --mode continuous` (args of run 9b from its `run_log.json`: continuous, seed 11, second search on). Output is `out/cloud.ply`. Points to run 9b's `config_used.json`, `run_log.json`, `score.json`. Small config kept as the fast demo with the smoke-test flags. Defaults line says "when a flag is left out".
- Section 5: says the live link runs `medium_h_tls.json`, and the child command shows that config and `--mode continuous`.
- Section 7: points to the sensor config file first, then the entry config and the fast demo config. Removed the "selected: false / freeze the choice" TODO.
- Section 8: removed "Hardware is not final" and the stale "hosted link not built" line.
- Paths in the new text were checked with Test-Path (config, outputs, docs, deploy, scripts).

## Not done

- No simulation run (memory). The run 9b command was not re-run here.
- `prototype/web/app.py` still defaults to `medium_h.json` at the time of this edit. The other chat is changing it, so the README describes the intended state.
- `--max-views` and `--max-rays` come from existing README text and were not re-checked against `integration.py`.
