# Lessons from the faster and better public entries (S09, S10, S04, S01, S12, S02)

Date: 2026-12-19. Read-only study. No HangerScanner code was edited and no simulation was run. Sources: the clones in `C:\Users\steve\Documents\researchonscanners\S01..S13`, plus the earlier reports in `researchonscanners\reports\` (`S09-deep.md`, `S10-deep.md`, `S04-deep.md`, `S02-deep.md`, `S01.md`, `S12.md`) and `docs/homework/public_submissions.md`.

**Rule 12 (no code sharing; organizers run duplicate-code comparison across all entries).** This document takes ideas only. Nothing here is to be copied: no code, no file or function names, no text, no constants lifted as a block. Every idea below must be reimplemented from our own design, in our own structure and words, inside our own `coverage_planner.py` / `integration.py` / config. Where a number from an entry is quoted, it is evidence for a physical argument, not a value to paste. None of the repos has a license. Do not open them again while coding the changes.

Labels: **[R]** read in code or config, **[M]** a measured number in the entry's own output file, **[E]** my estimate (not simulated here).

## 0. The short answer

1. All six fast or high-3 mm entries do their 3 mm work with **terrestrial laser scanners (TLS) on stop-and-scan stations**, not with structured-light heads. Station counts are small: crane 6 to 26, ground 15 to 28, 44 to 70 scans in total (135 for the 2 h entry). Our plan has 3,374 crane views plus 4,861 ground views [M, our run].
2. They reach 10 to 30 min because a TLS dome at 3 to 18 m covers hundreds of m2 per stop, while our M+ head covers about 0.35 m2 per pose. The 787 has about 2,128 m2 of surface.
3. The most useful single idea for crane time (ours: 120 to 170 min, target 48): **put an RTC360-class TLS on the crane for the broad upper surfaces and keep the M+ head for details.** Rough crane time with 12 to 26 TLS stops is 20 to 45 min [E]. See idea 1.
4. S09 is the fastest (10 min) but its planner reads the object STL. Its numbers are invalid and we must not copy that. S10 and S04 have the cleanest truth boundary and the most useful planning ideas.

## 1. Per-entry findings

### S09 (Vjkg-07, "10.3 min, 72.4% at 3 mm, $345k")

1. **Fine scan.** One Leica "RTC300" hung inverted from the crane hook, plus one per MiR250 mast (1.0 and 1.8 m). All scans are full-dome at 6 mm @ 10 m, modelled as 54 s (about 46 M points at 1 M pts/s, plus 8 s) [R: its sensors.json, sim/tls.py]. Stops: 6 crane and 15 ground (JS model, seed 7), or 8 crane and 18 ground (Python model) [M, S09-deep]. A crane stop is credited only at range at most 20 m and incidence at most 70 degrees. 3 mm "coverage" includes the point-spacing offset (up to half a spacing).
2. **Planning and routing.** Candidates on a 3 m grid, crane at five heights (3 to 12 m), ground at two mast heights. Greedy set cover by new area per minute. Crane route is nearest-neighbour; ground stations split between robots by x-zone.
3. **Pose.** 24 surveyed targets; each scan fits its own pose from them. In the simulator this is only a random draw (0.5 mm, 35 urad per scan), with no target solve. Optimistic.
4. **Safety / truth.** **Truth leak.** The planner samples the uploaded object STL, filters candidates by distance to the object surface and by the object's underside map, and has no search stage [R: `sim/tls.py` `main()` and `candidates()`; `web/src/sim-core.js` `plan(mesh, ...)`; its own write-up says "The planner samples the uploaded STL"]. This is the STL-replaces-search failure. Crane speed is 1.0 m/s with a 0.5 m/s hoist and a 20 s settle [R: sim-core.js ROBOTS]. S10 and S04 use 0.5 m/s bridge, 0.3 m/s trolley and 0.08 to 0.13 m/s hoist.
5. **Assessment: reproduced, but not valid.** Seed 7 reproduced exactly (71.5% / 10.4 min, S09-deep). The 5-seed mean was not reproduced. The design is an oracle plan with optimistic crane speed and a random registration model. Use only the physics (a TLS on the hook and on masts needs few stops).

### S10 (obiedeh, "20.4 min, 78.9%, $377k lean")

1. **Fine scan.** 1 Leica RTC360 on the crane hook (inverted) and 2 on Boston Dynamics Spot (scanner at 1.25 m). 44 scans: crane 12, Spot 15 and 17 [M: report.json]. Per-station choice among 12 mm (26 s), 6 mm (60 s) and 3 mm @ 10 m (150 s) dome settings, plus 8 s overhead [R: sensor_config.yaml]. RTC360 points per second 2 M and noise 0.4 mm at 10 m match the datasheet we already hold in `prototype/config/sensor_models.json`. Crane candidate heights are 1.5 m above, and 4 and 8 m below, the highest sensed point, on a 6 m grid.
2. **Planning and routing.** Next-best-view from sensed data only. A 0.25 m voxel model per side (seen from above or below) with a predicted new-3 mm-coverage gain per second: points per m2 = cos(incidence) / (range x step)^2, chance of a point within 3 mm = 1 - exp(-pi t^2 D). It also assumes the far skin exists where only one side was seen, which sends robots under wings. All three platforms plan in parallel, each picks the best gain over (travel + dome time), and the setting is picked on net value (gain minus price x time). Candidates are ranked by an optimistic bound so few are fully evaluated. A station stops being worth it when gain per second falls below a threshold that rises for small objects. A repeat within 3 m of a previous station is skipped.
3. **Pose.** Robust point-to-plane ICP of each scan against the hangar STL: 66 mm and 0.9 deg prior down to 1.1 mm and 0.001 deg [M]. Merge keeps the best station per 5 cm patch and averages in 4 mm voxels with inverse-variance weights.
4. **Safety / truth.** Clean by structure: the autonomy package never imports the simulator and opens only the hangar STL; a test enforces it [R: tests/test_boundary.py]. Robots and the crane move only through space that a finished scan saw empty. Collision audit is simulator-side against simplified shapes (not re-run).
5. **Assessment: plausible.** 100 mm coverage and the BOM were reproduced (S10-deep). 78.9% is the best of its runs; the README itself reports 70.0% to 78.9% on the 787 across seeds and poses (76.8% on the hosted run). Time is simulator time. It also needs about 12 GB RAM, which is more than we have free. 20 min for 44 scans (about 28 s per scan per platform on three platforms) is consistent with a 26 to 60 s dome plus travel at 0.5 m/s (crane) and 1.2 m/s (Spot).

### S04 (YogeshGutta01, "30.4 min, 78.1%, $320k")

1. **Fine scan.** 3 RTC360: two on MiR600 ground units on a lift column (scanner at 1.4 to 2.8 m) and one hung under the crane trolley. Lidar (6 Livox on the catwalk) does only the search. Settings 6 mm @ 10 m (60 s) and 3 mm @ 10 m (183 s). A target counts as covered by a station only inside the range where spacing stays near 3 mm: 9 m at the 6 mm setting and 18 m at the 3 mm setting [R: `pipeline/plan_tls.py`]. The crane is kept at its highest allowed height, with no hoisting.
2. **Planning and routing.** Targets are occupied and "unknown next to occupied" voxels, thinned to 30 cm. Unknown voxels block sight lines and ground driving. Greedy set cover per second of work, stop at under 0.3% new targets. A second round after the first scans plans the underside. The two ground units share routes and give way.
3. **Pose.** Two-round point-to-plane ICP to the hangar STL (30 cm then 5 cm), accepted only with enough inliers and a move that odometry error can explain, then pairwise ICP on the object anchored to step 1.
4. **Safety / truth.** Only `sim/truth` and `eval` open the object STL; `pipeline` never imports `sim.truth`. Static review found two small surfaces (sensor config read, and collision meshes inside the simulated robot) that I did not trace [S04-deep]. Collision checked in the simulator every step against object, hangar and the other unit.
5. **Assessment: plausible, not reproduced.** Its run was stopped early in S04-deep, so there is no measured coverage or time. BOM sum matches. The range gate is conservative, which makes 78% credible. 3 m crane spacing and no hoisting makes crane time short but cannot reach every area.

### S01 (mikiye2k, "24.4 min, 56.9% at 3 mm, 98.4% within 10 mm, $510k")

1. **Fine scan.** 13 fixed FARO scanners (roof and catwalk) and 1 FARO on a Husky rover. Fixed scanners scan a window sized to the object. High coverage at 10 mm, but only 56.9% at 3 mm.
2. **Planning.** Fixed windows (angular box and step from the sensed object); rover stations chosen by visibility with a battery reserve and a floor no-drive map.
3. **Pose.** Noise-weighted Kabsch fit to surveyed wall targets, with a true-error audit. 4. **Safety.** Explicit truth/pipeline split with one bridge module (convention only); swept collision check with edge-case STLs.
5. **Assessment: claim plausible but 787 numbers unverified**; the design is the worst value ($510k for 56.9%). It confirms that far fixed scanners cannot give 3 mm (S12 says the same at 45 to 60 m). Take only the audit and test ideas.

### S12 (TechIntegrationLabs, "94.8% at 3 mm, 122 min, $1.06M")

1. **Fine scan.** Three "RTC700" TLS side by side on one frame under the hook (0.6 m apart) and four Ranger Mini rovers each with an "RTC500". The RTC500 and RTC700 are not products I could verify; treat them as catalog stand-ins. Finest step 3 mm @ 10 m, about 100 s per dome, range cap 25 m, incidence cap 70 degrees. 135 stations and 2,983 captures on the 787.
2. **Planning.** Surfel model of the object; gain = new well-sampled area visible within range for the finest step; lazy greedy on gain over (capture + travel) with a submodular discount [R: `controller/planning/nbv.py`]. A station is rejected by sight-line tests against the hangar map plus the occupancy built from its own points.
3. **Pose.** 199 surveyed spheres; at each stop the scanner measures them and solves its own pose (closed form, then Gauss-Newton with outlier rejection). No cloud-to-cloud registration.
4. **Safety / truth.** Controller runs in a separate container with no object mount; there is a provenance audit module and CI import-lint. Strongest boundary of the six.
5. **Assessment: reproduced as a design, not as numbers.** Honest labelling, but the run ends at the 2 h cap. Its own coverage-versus-time curve [M, STATUS.md]: 20 min 22.7%, 30 min 35.7%, 45 min 56.3%, 60 min 68.8%, 90 min 86.1%, 120 min 93.9% (3 mm). So **the 3 mm number is mostly paid for with time**, which is the opposite of what we need. Its own comparison says the third hook scanner bought only 1.3 points for $130k, so clustering scanners on one hook has low marginal value.

### S02 (revanthavulapati1-wq, "88.1% at 3 mm, 76.5 min, $276k")

1. **Fine scan.** 1 FARO Focus on the crane (inverted) and 2 on Husky masts (1.4 m). 70 scans: crane 26, AMR 28 and 16, hence 76.5 min. Window of 2.5 mm spacing at half resolution.
2. **Planning.** Voxels (10 cm) store the best effective range R / cos(incidence); a voxel is done when that is at most 8 m (about 2.5 mm spacing). Each unit picks the view that maximises new done surface over (travel + scan time). AMRs drive only through floor seen empty in at least 3 of the 4 layers between 0.5 and 2.5 m; crane head keeps 1.3 m from sensed surfaces and its cable must hang through free space.
3. **Pose.** Projective point-to-plane ICP to the hangar map, then sphere fitting; a scan is accepted only if the map fit is good, at least 3 surveyed spheres agree, and the correction is consistent with the robot's own prior. One crane scan was rejected in the sample run (2 spheres).
4. **Safety / truth.** Truth/pipeline separation claimed and grep-checked. Weak collision model: wire cage for the AMR, crane checked only against the object (no crane-hangar or cable check), one hit logged per move [S02-deep]. "0 collisions" means little.
5. **Assessment: partly inflated.** Numbers match its own report files, but nothing was re-run, README mixes a max over registered scans (1.9 mm) with an all-scan mean, and the collision claim is weak. Gate-on-registration is a good idea. The 70-scan budget is a good lever for time.

## 2. Do the numbers make physical sense?

| Entry | TLS dome time | Crane speeds (bridge / trolley / hoist, m/s) | Settle before scan | Verdict |
|---|---|---|---|---|
| S09 | 54 s at 6 mm @ 10 m | 1.0 / 1.0 / 0.5 [R] | 20 s crane, 5 s AMR | Crane speeds too fast; time understated about 2x [E] |
| S10 | 26 / 60 / 150 s (12 / 6 / 3 mm) + 8 s | 0.5 / 0.33 / 0.13 [R] | 6 s crane, 4 s Spot | Realistic. 150 s for 3 mm @ 10 m is close to the vendor figure of about 3 min |
| S04 | 60 s (6 mm), 183 s (3 mm) | 0.5 / 0.3 / 0.08 [R] | 3 s | Realistic except the 3 s crane settle |
| S12 | about 100 s at 3 mm | assumed, labelled | modelled | Honest, 2 h |
| S02 | FARO full dome, about 52 s at half res | crane sample speeds | modelled | Plausible |
| S01 | fixed windows | n/a | n/a | Plausible, low 3 mm |

Physical check on 3 mm: a TLS point spacing is range x step. At 0.6 mrad that is 3 mm at 5 m and 6 mm at 10 m. A point has to lie within 3 mm of the surface sample, so it fits when range is under about 9 m at 6 mm and about 18 m at 3 mm [R: S04]. Public entries hold 3 mm coverage at 70% to 90% only by standing close (3 to 12 m) with many stations. The RTC360 datasheet we hold gives 1.9 mm 3D accuracy at 10 m and 2.9 mm at 20 m (`sensor_models.json`), so a 3 mm claim beyond about 15 m is not safe.

Our own numbers for comparison: M+ footprint 0.35 m2 per pose, 20 s tracker stop plus 5 s settle per crane view (71.8% + 18.0% of crane time) [`b787_time_breakdown.md`].

## 3. Ranked ideas for the 20 hours left

Ranking is by effect on crane time and risk to a 20 h schedule. Effort: S under 3 h, M 3 to 8 h, L over 8 h. Effects are estimates [E]. None has been simulated.

### 1. Put a TLS on the crane for broad upper surfaces (source: S10, S04, S09, S12; ideas only)
- **Change in our terms.** `config/medium_h.json` layout: one crane-mounted RTC360 pose class (stop-and-scan, 6 mm @ 10 m, about 60 s plus 8 s overhead plus crane settle), registered by surveyed targets and ICP to the hangar (we already have the `P1_tls_targets` pose scenario for ground, so no 20 s tracker stop is needed for a TLS stop). `coverage_planner.py`: a new crane candidate class that credits a cell only when range is at most about 9 m and incidence at most about 70 degrees, so the planner uses a TLS stop where it covers hundreds of cells and an M+ view only for what remains. `integration.py`: capture, cloud and registration for that class. BOM: either one more RTC360 ($38k to $87k; see `hardware_shortlist.md`) or, at no cost, move the existing search RTC360 onto the crane head after search (S10 and S02 search with the scanners they already carry).
- **Expected effect.** Crane time from about 120 to 170 min to about 20 to 45 min for 12 to 26 stops at roughly 100 s each including travel (public entries use 6 to 26 crane stops: S09 6 to 8, S10 12, S02 26). Combined with the ground fleet (about 58 to 70 min in moving mode today), the mission is then set by the ground bots, which also needs idea 3. 3 mm coverage on upward-facing surfaces (80.2% today) should hold or rise; downward faces (31.7% today) are not helped by a crane TLS.
- **Risk.** (a) Open rule question: does a TLS point enter the 3 mm cloud? (`hardware_shortlist.md` lists it as a user decision.) (b) Head payload and a 20 s sway settle assumption. (c) Sensor count goes 13 to 14, inside the 20 cap. (d) Needs new planner credit logic in a safety-gated planner. (e) The TLS cannot reach concave or under-wing areas, so M+ views remain.
- **Effort.** L (10 to 14 h with tests). Highest payoff and the only idea here that plausibly reaches 48 min.

### 2. Plan on gain per second, not on cell count (source: S10, S04, S12, S02)
- **Change.** `coverage_planner._lazy_greedy` picks by plain new-cell count today. Divide the gain by an estimated dwell plus travel time per candidate, per unit (crane 25 s dwell vs ground 0.6 s), and add a lazy-greedy discount as S12 does. `integration.py` keeps the real routing.
- **Effect.** Fewer crane views where a ground view gets the same cells; pushes work to idle ground bots (they finish in 4.5% of the crane's time today). I expect 15% to 30% fewer crane views [E]. Coverage about the same.
- **Risk.** Low (a planner change; safety gates stay). **Effort.** S to M (3 to 4 h).

### 3. Stop on marginal gain per second, with a per-platform cut-off (source: S10, S04, S12 curve)
- **Change.** In `coverage_planner.plan_coverage_views`, replace `min_gain=1` by a rate threshold (new cells per second of unit time) and stop each unit separately. Report the dropped tail in `run_log.json`.
- **Effect.** S12's curve shows the last 30 min buys 8 points of 3 mm (86.1% at 90 min vs 93.9% at 120 min) and the first 20 min buys 22.7%. A cut at the knee of our own gain curve should remove 20% to 40% of the 8,721 views for 2 to 5 points of 3 mm [E, from S12's shape, not our data].
- **Risk.** Low; it trades coverage for time openly. **Effort.** S (2 h). Needs a per-view gain log from one planner run (planning only, no scan).

### 4. Range- and incidence-gated credit (3 mm quality) (source: S04, S02, S12)
- **Change.** Credit a cell only when the pixel/point spacing at that stand-off and incidence is at most about 3 mm (S04 range gates, S02 R / cos(i) at most 8 m, S12 `s_target`). In `coverage_planner._credit` use the sensor spacing from `sensor_models.json` per stand-off (1.0 / 1.25 / 1.5 m).
- **Effect.** Our planner estimated 83.9% but the run measured 60.6% at 3 mm; the gap is credit given for views too coarse to count. Gating closes that gap, so the plan sends views where they count. It will likely raise the view count (honest planning), so pair it with idea 3. 3 mm coverage +3 to +8 points for similar time [E].
- **Risk.** Medium (changes plan size). **Effort.** M (4 to 5 h).

### 5. Use idle platforms and a second round for undersides (source: S04, S10)
- **Change.** After round 1, re-plan only for cells still uncovered, with unknown space counted as occupied (we already freeze plans from sensed data). Our `second_search` and frontier targets already point this way; add a "gap-fill round" in `integration.py` and let ground bots take any cell that a ground pose can reach.
- **Effect.** Raises down-facing coverage (31.7% today) at a small time cost; moves crane work to ground bots. +3 to +10 points on down faces [E].
- **Risk.** Medium. **Effort.** M to L.

### 6. Reduce exit-3 missions on small shapes (source: S10, S02, S04)
I did not run anything, and I did not read the exit-3 reason code for each shape, so this is an inference. From `exit_code_3.md`, exit 3 means truth violation, simulator stop, or unsafe or unseparated mission, and `crane_speed_fix.md` ties it to unit-separation and truth checks.
- **Idea.** S10 never moves a platform that has no worthwhile station and plans against actual platform clocks; S04 shares commanded routes and gives way; S02 uses a free-column rule (at least 3 of 4 layers seen empty) before driving. For us: a unit with zero views stays at its staging point and is excluded from the all-pairs separation test while parked outside the bbox; a unit with unsafe views drops those views and records them instead of failing the whole mission (the plan is already frozen and gated, so this is a policy choice in `integration.py`). Keep the safety rules unchanged; this only changes what is done with an unsafe single view.
- **Effect.** Fewer exit 3 on small shapes. No time effect on the 787. **Risk.** Medium: it touches the safety verdict, so a person must approve the policy. **Effort.** M.

### 7. Accept gate for registration (source: S02, S04)
- **Change.** Accept a station's pose only if the fit inlier fraction is high, at least N surveyed targets agree, and the correction is within the prior's error budget; otherwise re-take the station or drop it. `registration_hardening.md` and the `_CloudSink` registration block already exist; add the accept test.
- **Effect.** Protects 3 mm coverage from single bad stations; no time effect. **Risk.** Low. **Effort.** S to M.

### 8. Spread the head splay (source: S12 lesson; our own measurement)
- **Change.** `medium_h.json` crane head offsets: the four M+ units are splayed 12 deg; our union is 1.43x at 1.0 m and 1.75x at 1.25 m (`crane_speed_fix.md`). A wider splay (for example 25 to 30 deg) raises the union toward 2 to 3x, if holes at 1.0 m stay closed. S12's third hook scanner bought only 1.3 points, a warning that scanners on one hook overlap.
- **Effect.** Maybe 1.3x to 1.8x fewer crane poses [E]. **Risk.** Medium: holes in the centre, longer range at the edge, and incidence limit; needs the existing splay test re-run. **Effort.** S (config) plus a test.

### 9. Lower priority (do not spend the 20 h here)
- Scan-window cropping (S01, S02): limits a dome to the object's angular window. Real RTC360 offers no such window, so it is a hardware-fit risk.
- Collision audit rigor (S02 weak, S01 strong): our audit is already stronger than S02's wire cage. Keep ours.
- A larger fixed-scanner array (S01, S12 ablation): fixed scanners at 45 to 60 m fail 3 mm. Do not add them.

## 4. Recommended order for the 20 hours

1. Idea 3 and idea 2 first (about 5 to 7 h together, low risk, no new hardware). They cut the crane view count and use the idle ground bots.
2. Idea 4 in parallel with a planning-only check (no b787 scan).
3. Decide idea 1 with the owner now (the BOM and rule question), because it is the only route to 48 min. If yes, start it at hour 7 and keep ideas 2 and 3 as the fallback.
4. Ideas 5 to 8 only if time remains.

Check with a small shape run and the planner gain log before any b787 run; memory is tight.

## 5. What this study did not check

- I read code and configs, and did not run any entry. The only reproduced figures are the ones in the earlier S09-deep and S10-deep reports (S09 seed 7; S10 100 mm and BOM). S04, S01, S12 and S02 headline numbers remain self-reported.
- Time and coverage effects in section 3 are estimates, with no simulation of our code.
- "RTC300", "RTC500" and "RTC700" names (S09, S12) were not verified as real products. The RTC360 numbers come from our own `sensor_models.json`.
- Collision logic of S10, S04 and S01 was not traced line by line.
- Rule text: our notes (`requirements.md` R12) say duplicate-code comparison is run; I did not check the official rule page.
