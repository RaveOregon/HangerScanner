# Hanger Scanner Viewer (prototype)

Static Three.js page (v0.160.0 via jsDelivr CDN, no build step). It loads no data on its own: pick `cloud.ply` and `run_log.json` with the file inputs.

## Run

From `C:\Users\steve\Documents\hangerscanner\prototype\viewer`:

```
python -m http.server 8000 --bind 127.0.0.1
```

Open http://127.0.0.1:8000/index.html. The page needs internet access once to fetch Three.js from the CDN.

## Features

- PLY: ascii, binary little/big endian; needs `x`, `y`, `z`.
- Sensor-id coloring: uses the first vertex property named `sensor_id`, `sensor`, `scanner_id`, `device_id`, or `camera_id`. Without one, it uses `red/green/blue` or gray.
- Orbit controls (drag to rotate, wheel to zoom, right-drag to pan) and a point-size slider.
- Stats panel: points, coverage, RMS, captures, time. These are read from `run_log.json` by key-name match (`coverage*`, `*rms*`, `captures`/`num_captures` or the length of a `captures`/`frames` array, `elapsed`/`duration`/`total_time`/`seconds` or start/end timestamps). Nested objects are searched. Unmatched fields show `-`. The real run_log schema was not available, so adjust the matching in `index.html` if it differs.

## Run folder, telemetry, playback (added)

- `index.html?run=../outputs/smoke_787` loads `run_log.json` and `score.json` from that same-origin relative folder. The text box and "Load run" button do the same. Add `&ply=1` or press "Load cloud.ply" to load `cloud.ply`; any PLY over 60 MB (HEAD content-length or file size) is refused, never auto-loaded.
- Panel shows coverage 3 mm and 100 mm, RMS mm, captured / planned, crane / ground sensor counts, time, object and mode.
- A PARTIAL RUN banner shows when: no `done` event, plan views > `max_views`, captured < planned, `time_is_full_path` is false, or a log flag (partial/capped/truncated/hit_cap/timeout) is true.
- Playback needs positions in the log (`capture`/`view` events with `position`, or `path`/`poses`/`captures` arrays of xyz). Current logs have counts only, so the slider is disabled with a note.
- Summary logic is in `summary.mjs` (tested by `_t.mjs` with `node _t.mjs`). `_synth_partial/run_log.json` is a synthetic capped log.

## Playback (rule 16)
See prototype/experiments/results/viewer_r16.json. Serve the repo root, open index.html?run=../outputs/playback_demo&pb=1. playback.json comes from prototype/playback_export.py (hook: experiments/results/playback_hook.patch). Test: node _playback_test.mjs.
