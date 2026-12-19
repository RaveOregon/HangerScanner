# Tracker in motion: can H's crane scan continuously?

Labels: [V] vendor/datasheet, [C] calculated from repo numbers, [E] our estimate (no source). No simulation was run.

## Verdict (short)

**Allowed, with a cap of 0.5 m/s and three conditions.** The stop rule is right for the 3-SMR tracker model (P2). It is wrong for a 6DoF target (Leica T-Mac) on the crane head. Conditions: (1) hardware-timestamped 6DoF with camera trigger skew <= 0.4 ms; (2) dynamic tracker error <= 1.5x static (unverified, needs a bench test); (3) the tracker keeps lock on the crane head. If (1) fails the cap falls to 0.2 m/s (software sync, 1 ms). With NTP-class sync (10 ms) it is not allowed.

## 1. Why the code requires a stop

- `integration.py:1408-1409` raises when mode is `continuous` and either carrier is `P2_tracker_stop_and_go`. `tracker_stop_overhead_s` (line 367) adds 20 s per crane stop for P2, and only in stop_and_go mode (line 468-469).
- Origin, from `docs/design/pose_options.md` Option 2: the platform carries **3 SMRs (0.8 m baseline)**, and a single tracker measures them **one after another**. The assumption list says "the platform does not move between SMR measurement and scan". A moving head would give three SMR positions taken at three different times. The pose is then wrong by speed x gap. At 0.5 m/s with about 1 s to re-aim between SMRs [E], that is 0.5 m. So the stop is real physics for a 3-SMR frame.
- The P2 noise formula (`0.35 + 0.01 d` mm, 0.01 deg) and the 10-30 s overhead come from the same 3-SMR model (`world_frame_tracking.md`, `pose_options.md`).
- The same config note says "Active 6DoF target extra, not counted" (`medium_h.json`, `pose_assignment.note`). So H already assumes a T-Mac-class target exists but models it as a 3-SMR scenario. The rule was inherited from the 3-SMR scenario, not from a measurement of 6DoF dynamics.
- Git history cannot confirm intent: the repo has no commits yet.
- Option 4 in `pose_options.md` (7 trackers, continuous 6DoF) already treats continuous as possible. It lists "dynamic 6DoF error above 1 mm p95 at 0.2 m/s" as its kill criterion. That is the open question, and it still applies.

## 2. What dynamic 6DoF tracking gives

Facts:

- AT960 outputs up to 1000 Hz [V] ([Hexagon AT960 page](https://nexus.hexagon.com/home/product/laser-trackers-at960/)). The page lists 6DoF range 1.2-30 m. Another Hexagon page says a 60 m diameter volume, so the range is unresolved (already open in `pose_options.md`).
- The optional Real-Time Feature Pack gives 6DoF with "accurate timestamps" at 1000 Hz over EtherCAT [V] ([Hexagon automated production](https://hexagon.com/products/laser-tracker-automation/absolute-tracker-automated-production), [Metrology World](https://www.metrologyworld.com/doc/leica-absolute-tracker-at-offers-speed-accuracy-and-portability-0001)). The `world_frame_tracking.md` report gives timestamps under 5 us [V, vendor claim, no independent latency figure].
- Static accuracy: 15 um + 6 um/m [V]; T-Mac rotation about 0.01 deg [V, `world_frame_tracking.md`]. Hexagon calls the AT960 a dynamic 6DoF system [V] ([brochure](https://www.exactmachineservice.com/assets/pdfs/hexagon-at960-tracker-brochure.pdf)). The spec table lists "Continuous" mode for a reflector and "Stationary" for T-Probe. T-Mac dynamic accuracy is not published in anything I could retrieve. **Dynamic 6DoF accuracy is unverified.**
- I could not fetch the PDF datasheets (the fetch tool takes text only), so the figures above are from the HTML product page and search snippets.

Error sources at crane speed (head speed v = 0.5 m/s, base in `medium_h.json`):

| Term | Formula | Value | Note |
|---|---|---|---|
| Position from clock skew | e = v x dt | hw sync 1 us: 0.0005 mm. Software 1 ms: 0.5 mm. NTP 10 ms: 5 mm | [C] using `noise.timestamp_error_s` values 1e-6 / 1e-3 / 1e-2 |
| Sample spacing | v / 1000 Hz | 0.5 mm | interpolation error is below 0.001 mm for smooth motion [E] |
| Angular from clock skew | e = omega x dt x L | see below | |
| Camera exposure smear | v x t_exp | 5 mm at 10 ms | a sensor issue, same as ground continuous; handled by the sensor's frame timestamp |
| Dynamic tracker degrade | k_dyn x static | k_dyn 1.5 base, 3 stress | [E], unverified |

Angular term: crane vibration is 2.5-2.8 Hz (`continuous_scanning.md`). Assume 0.02 deg amplitude [E] = 0.35 mrad. Peak rate omega = 2 pi x 2.7 x 0.35e-3 = 5.9 mrad/s [E]. Lever arm L = 3 m (T-Mac to surface, 1 m mount + 2 m stand-off) [E]:

- hardware sync (1 us): 5.9e-3 x 1e-6 x 3 = 0.00002 mm
- software (1 ms): 0.018 mm
- NTP (10 ms): 0.18 mm

The angular sync term is small at every level. Linear skew dominates, so the speed cap comes from v x dt.

Static pose error to compare against (P2 formula, d = 20 m, stand-off 2.5 m) [C]:

- position sigma 0.35 + 0.01 x 20 = 0.55 mm
- orientation 0.01 deg = 0.175 mrad x 2.5 m = 0.44 mm
- combined about 0.70 mm, inside the 1.05 mm pose budget (`medium_h.json` `tolerances_mm.budget_pose_sigma`)

Dynamic case with k_dyn = 1.5 on position and 0.015 deg orientation [E]:

- position 0.83 mm, orientation 0.66 mm, combined about 1.05 mm. That is exactly the pose budget, so there is no margin. A k_dyn of 2 on both gives about 1.4 mm and fails.
- The decision therefore rests on the dynamic degrade factor, not on speed. Bench-test it before building H around it.

## 3. Verdict and speed cap

Skew cap: keep v x dt at or below 0.2 mm (4% of the pose variance budget) [C].

| Sync quality (dt) | Max speed for 0.2 mm | Crane base speed 0.5 m/s? | Status |
|---|---|---|---|
| Hardware trigger/PTP, 1 us - 0.1 ms | 200 - 2 m/s | yes | allowed, cap 0.5 m/s |
| 0.4 ms | 0.5 m/s | yes, just | allowed, limit |
| Software, 1 ms | 0.2 m/s | no | allowed at 0.2 m/s only |
| NTP, 10 ms | 0.02 m/s | no | not allowed |

Cap = 0.5 m/s (the config base). Do not run 0.67 m/s: vibration and dynamic accuracy are unmeasured there.

Crane time effect (from the numbers you gave: stop-and-go about 170 min, continuous 37-47 min at 0.5 m/s). Time is scaled by 0.5/v. Turns (25 s each) do not scale, so these are upper bounds [E]:

| Crane speed | Crane time |
|---|---|
| 0.5 m/s (hw sync) | 37-47 min |
| 0.35 m/s | up to 53-67 min |
| 0.2 m/s (software sync) | up to 93-118 min |
| stop-and-go P2 | about 170 min |

Continuous with the T-Mac removes the per-stop tracker overhead (20 s x number of stops). Even at 0.2 m/s it is about 30-45% faster than P2.

Risks not covered by the cap:

- Lock loss. A T-Mac needs line of sight and an acceptance cone (AT960 +/-55 deg [V, `pose_options.md`]). Under a wing or behind a tail, lock breaks mid-sweep. In stop-and-go the planner can skip a stop. In continuous, the swept segment is lost and must be rescanned. `pose_options.md` Option 4 flags captures without lock and repeats them. That repeat logic does not exist in the prototype.
- One tracker serves one target. H has one tracker (`tracker_count: 1`), so ground robots stay on TLS (P1). That matches `pose_assignment`.
- Tracker aiming rate: at 20 m and 0.5 m/s the head moves about 1.4 deg/s as seen from the tracker [C]. Slew rate limits are not a concern at this level [E].

## 4. Proposed scenario `P5_tracker_continuous`

`P3` is already taken (`P3_dead_reckoning_icp_only`, a negative control). `P5` is the next free name.

Config snippet for `prototype/config/medium_h.json`, under `pose_scenarios`, plus a `pose_assignment` switch:

```json
"P5_tracker_continuous": {
  "desc": "laser tracker + 6DoF active target (T-Mac class) on the crane head, scanning while moving; hardware-timestamped 1 kHz stream",
  "anchor_normal_sigma_mm_at_dist_m": "(0.35 + 0.01 * d) * dynamic_factor",
  "anchor_lateral_sigma_mm_at_dist_m": "(0.35 + 0.01 * d) * dynamic_factor",
  "dynamic_factor": 1.5,
  "dynamic_factor_stress": 3.0,
  "dist_to_tracker_m": {"values": [10, 20, 30], "base": 20},
  "orientation_deg": 0.015,
  "orientation_deg_stress": 0.03,
  "max_speed_mps": 0.5,
  "sync_error_s_required": 0.0004,
  "per_stop_overhead_s": {"base": 0},
  "needs_los": true,
  "lock_loss": {"note": "views without lock must be rescanned; not modelled yet"},
  "basis": "P2 static formula scaled by an assumed dynamic degrade; dynamic T-Mac accuracy is unverified [E]; sync skew is applied by noise.timestamp_error_s, not here"
}
```

To use it: `"pose_assignment": {"ground": "P1_tls_targets", "crane_head": "P5_tracker_continuous"}`, with `noise.timestamp_error_s.base` at 1e-6 (hardware) and `crane.speed_mps.base` at 0.5.

Patch: `C:\Users\steve\Documents\HangerScanner\prototype\experiments\results\p3_tracker_continuous.patch` (`git apply --check` passes against the current `integration.py`; nothing was applied). It touches only `pose_sigmas` and the `--pose-scenario` choices.

- `pose_sigmas` gets a `P5_tracker_continuous` branch: same `0.35 + 0.01 d` base as P2, multiplied by `dynamic_factor`, with the scenario's own `orientation_deg`.
- The P2 continuous guard at line 1408 stays. It only matches P2, so P5 passes it.
- `tracker_stop_overhead_s` already returns 0 for anything but P2. No change needed.
- The sync term v x dt is not added in `pose_sigmas`. `integration.py:84` already feeds `noise.timestamp_error_s.base` to the sensor model as `timestamp_offset_s`, so adding it again would double count.

Limits of the patch (shortcut): the P5 sigma is isotropic and per-capture i.i.d., like P1 and P2 (`pose_sigmas` docstring). It has no lock-loss model, no time-correlated error along the sweep, and no speed check against `max_speed_mps` or `sync_error_s_required`. Those two keys are documentation only. Add a guard that raises when `crane.speed_mps.base` exceeds `max_speed_mps` once the owner of `integration.py` agrees.

## 5. What to do next

1. Bench test, before relying on 37-47 min: T-Mac on a moving stage at 0, 0.2, 0.5 m/s, 20 m from the tracker, against a stopped reference. Pass: p95 <= 1 mm (the Option 4 kill criterion) and dynamic/static ratio <= 1.5.
2. Ask Hexagon in writing: T-Mac dynamic 6DoF accuracy versus speed; the real 6DoF range (30 m or 60 m); whether the Real-Time Feature Pack is required; timestamp-to-trigger skew.
3. Once the owner of `integration.py` applies the patch, run P5 against P2 on the same seeds. This is the T4 experiment in `medium_h.json`, with P5 added.
4. Update the H time claim: "37-47 min" is valid only under P5 with hardware sync. Under P2 as configured, the claim is about 170 min.

Not checked: PDF datasheets (fetch tool is text-only); the T-Mac dynamic accuracy (not published in what I found); the 0.02 deg vibration amplitude, the 3 m lever arm and the 1.5x factor are estimates [E]; no code was run.
