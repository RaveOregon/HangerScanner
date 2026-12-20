# Design audit: fixed search + crane top + ground underside + gap fill

Date: 2026-12-18. Status: independent audit, no implementation. Auditor read `docs/design_decision.md`, `docs/assumptions.md`, `docs/homework/{requirements,methods,registration,architecture,consolidated_homework}.md` and a private consolidated research note on public entries (not in this repo). Not read: `risk_register.md`, `definition_of_done.md`, the 13 per-repo reports, the official challenge pages. Anything the judges do not state is marked unknown.

Labels used throughout:

- **RULE**: comes from the challenge text as recorded in `requirements.md` (R1-R17, F1-F11, scoring table). Not negotiable.
- **REC**: this audit's recommendation. Negotiable.
- **ARITH**: arithmetic done here from stated numbers. Re-check before use.
- **UNSUPPORTED**: asserted in our docs without evidence.

## 1. Verdict

The hybrid is a reasonable shape for unknown aircraft-scale objects, but as written it is **not yet shown to reach the 3 mm score**. Three claims carry the design and none has evidence: (1) a registered cloud can be accurate to well under 3 mm in the world frame without truth poses, (2) the time estimate is compatible with 3 mm sensing, and (3) the ground side can see undersides safely. The sample submission (crane + ground arm, 0.13% at 3 mm, ground arm added no coverage) is evidence that the pattern alone does not produce coverage. The public 3 mm numbers are self-reported, and the 0.6% (S08) and 23-24 mm RMS (S11) entries show how easily fast runs lose 3 mm coverage.

Recommendation REC: do not commit hardware or build the ground-carrier layer until the experiments in section 6 (E0-E5) have passed or killed their gates. Build a thin crane + fixed-search slice first, as `methods.md` section 9 already suggests.

## 2. Challenge rules that constrain this design (RULE)

| Rule | Consequence for this method |
|---|---|
| Score: coverage = surface with a cloud point within **3 mm**; points 3-100 mm away do not cover and count in RMS (30% + 10%) | Sensor noise, pose error and point spacing all spend the same 3 mm budget. Wide-area units that are "several mm to cm" (methods.md section 2) contribute close to zero coverage. A misregistered but dense cloud scores low on both coverage and RMS. |
| Coverage is judged against ground truth in the **world frame** (inferred: points are compared to the object surface) | Internal consistency is not enough. A rigid 1 cm offset of the whole cloud destroys coverage. World anchoring must be good to about 1 mm. Unknown: whether the judge pre-aligns the cloud. Assume it does not. |
| R2: realistic tolerances, not best-case datasheet | We cannot choose an optimistic noise or tracker model to make 3 mm work. Judges check this. |
| R8: stitching uses estimated poses only | The pose source must be a priced, real sensor. A "tracker" is allowed but counts toward R4 if it is a perception sensor (F10 is ambiguous for trackers; unknown). |
| R4/F10: at most 20 perception sensors; one commercial product = one sensor | Fine-sensor count is the binding resource for time. Fiducial cameras, trackers, search units, and fine units all compete. |
| R7/R12/X7: planner, registration, cloud code never read the object STL | Coverage in the autonomy loop can only be estimated from sensed data. Any "coverage of the true surface" number is offline-only. |
| R1/R13: real commercially available hardware, priced | A crane spanning an 81 x 73 m hangar is a "structure" (tentative price allowed) but its sway, speed and accuracy must still be real. Needs a named real product class. |
| R3: real batteries, charge time in scan time | Ground carriers and any drone pay charging time. |
| R11/R17/F7/F9: no unplanned contact; detect and log collisions | Planning must avoid, not just audit. Planned contact must be declared. |
| R6/D5: same simulator behind the link for 120 h; local run too | Compute and memory targets in section 5.7 apply to the hosted path. |
| F11: time compared with peers and cost; formula unpublished | Peer reference: mean 48.1 min, sd 39.1, 8 entries, 73.8% at 100 mm. 30 min is a REC/our target, not a rule. |

Unknown rules that matter: the exact coverage denominator (full surface including cavities and any face resting on the floor?), the scoring function for time and cost, whether the judge's test objects can be elevated or hung, maximum object size, and whether collisions with fiducials or cables count.

## 3. Fatal or near-fatal gaps

Ordered roughly by how fast each one could kill the method.

### G1. The 3 mm error budget is not allocated, and it conflicts with the time plan

- `methods.md` section 1.6 sets the density target at "1 pt per 5 mm square within **4 mm** range noise [A]". A Gaussian with sigma 4 mm puts only about 55% of points inside 3 mm of the surface (ARITH, erf(3/(4*sqrt2))). The planning target is already below the scoring target before any pose error.
- Coverage by discs of radius 3 mm: a hexagonal grid covers a plane when spacing is <= 5.2 mm. Any normal error e shrinks the lateral radius to sqrt(9 - e^2). At e = 2 mm the spacing must be <= 3.9 mm (ARITH). The sample cloud's 20 mm spacing caps theoretical coverage near 8% even with perfect accuracy (ARITH).
- Total points for a sample-size object at 100% hex coverage: about 90 M (2,128 m2 / 2.34e-5 m2 per point, ARITH). With redundancy 1.5-3, expect roughly 130-270 M raw points. This is the real workload for registration, memory and hosting.
- `methods.md` section 6 makes the hybrid's 35-45 min estimate by covering 70% of ground-arm area and most of the crane area with **wide units**. `design_decision.md` says close-range sensors make the final 3 mm cloud. These cannot both be true. Fine-only time was estimated at about 72 min for 7 fine units (methods.md section 2) and 100+ min for ground arms alone.
- To reach the 30 min design target with fine-only sensing, the same arithmetic needs roughly 2.4x more parallel fine capacity (72/30), about 17 independent fine units, against a 20-sensor cap that must also hold search, localization and any tracker. And the crane ring's 5 units share one carrier, so their footprints overlap and "5 units in parallel" overstates throughput (UNSUPPORTED efficiency).
- The 80% / 30 min / $450k targets in `design_decision.md` are not yet simultaneously feasible on paper. They need a calculation, not a simulation, to find out.

### G2. Pose estimation without truth cannot yet reach about 1 mm world accuracy

- `registration.md` section 2: 0.1 deg heading error is about 5 cm at 30 m. Fiducial pose from a single far tag is cm to dm in rotation. Crane sway is 20-50 mm [A]. The sample submission had 5-15 mm pose error and 1 deg heading error and scored 0.13% at 3 mm.
- ICP delivers **relative** consistency. The world frame, scale, and shape bending along a 60 m object are constrained only by tags, kinematics and the floor. 3 mm over 60 m is about 50 ppm. No document shows a source of metric truth that good (a surveyed tracker or total station class sensor) or a budget for it. S05 and S12, the highest self-reported 3 mm results, both track the sensor. The consolidated review says "track the sensor" but `architecture.md` and `methods.md` do not add one.
- The closed-loop gap detector measures **density**, not accuracy. A region scanned densely but offset by 10 mm looks covered to the planner and scores zero. The stop rule (coverage >= 98% of the coarse hull) therefore has no link to the judged metric. Coarse-hull coverage also cannot be a true surface coverage (methods.md section 1.7 admits the true area is unknown).
- Underside scans have the weakest anchors: tags on the floor/walls are occluded by the object, the floor plane constrains only z/roll/pitch, lidar odometry degenerates on open floor and smooth skin (registration.md sections 3.2, 3.7). Cross-platform alignment between the crane's top cloud and the ground arm's belly cloud depends on overlap at wing and fuselage edges, where there is least normal diversity and the most occlusion.
- The registration gate table is "starting gate [Rec, tune in tests]". None has been run. The test plan exists (`registration_test_plan.md`) but no result.

### G3. Underside and "unknown = occupied" contradict each other

- The planner treats unknown space as occupied for mobile safety (consolidated_homework.md). The underside of a fuselage and wing starts as unknown from every overhead and wall view. A strict planner never enters it; a permissive planner violates the safety rule. The document names no procedure to resolve this (for example a low-angle look from outside before entry).
- Under-wing clearance on a real aircraft is a few metres, at engine nacelles less. With 0.5 m carrier padding and a fine unit that needs about 1-1.2 m stand-off, some surfaces may be unreachable by the sensor at all. `methods.md` claims 35% of area by ground arms and 15% by "oblique/overlap and optional drone" with no raycast evidence. The 90-98% hybrid coverage figure is explicitly unvalidated.
- The official sample evidence points the other way: its ground arm "added no coverage" and cost the most. We have no reason yet to think our ground carriers will do better.
- Test objects are "small part to large structure" with unknown pose. A flat-bottom part sitting on the floor has an underside that nothing can see and the judge may still count it. A small part is lost to a crane at 24 m unless the hoist descends (the plan has stand-off 2-6 m above a 17 m aircraft, which does not transfer to a 0.3 m part). A large structure might fill the floor and prevent ground access.

### G4. Search and separation assumptions are untested for the unknown-object case

- Foreground = range shorter than expected by max(3 sigma, 5 cm) against the hangar mesh. A part under about 5 cm tall, a thin or flat part, or an object close to a wall or column is not guaranteed to be detected. The official mesh also disagrees with its page (34,156 vs 35,794 triangles), so mesh-to-hangar mismatch is a live possibility, not a hypothetical.
- Search uses the largest connected component. Two objects, a tall object with a thin extension, or an object plus cables/cart would break that.
- `methods.md` section 11 lists "test objects resemble a transport aircraft" and "scale 0.2x-1x" as assumptions. Nothing prevents a 0.05x or 1.5x object.

### G5. Collision safety is described but not designed

- The collision rule is a padded occupancy map with fixed margins (0.5 m carrier, 0.15 m tool). Crane sway of 20-50 mm, cable/hoist swept volume, stale height map near the 17 m tail (methods.md section 4), and ground arm reach near wings are all named as failure modes without a mitigation.
- Multi-carrier "swept-volume reservation" is named but not specified (who locks what, deadlock resolution, behaviour when a carrier faults mid-reservation).
- Planned object contact is allowed (F9). The design does not use it. Not a gap, but any contact-based sensing would need a separate declaration.
- A pose-estimation fault (G2) directly causes collisions, because the planner trusts the same estimate. There is no independent safety layer (fixed sensors double as monitors in methods.md section 6, with no spec).

### G6. Sensor count is on the cap with no margin

- The hybrid budget in `methods.md` section 6: 7 crane + 4 arm + 4 fixed wide + 3 fixed low + 2 reserve = 20. A tracker, extra search units or a fiducial-detection camera on each carrier each cost one slot. R4 counts a product once, but each fine ring unit is a product.
- Option removed from consideration without evidence: trade fixed wide units for more fine units, since wide units give little 3 mm value.

### G7. Runtime and hosting are unestimated

- 130-270 M raw points (G1), thousands of pose-graph nodes (7,600 fine views at 0.42 m2 in methods.md section 2), ICP per neighbour pair, in Python. The best-evidence public artifact (S10) needs about 12 GB RAM. No document states a memory or wall-time estimate for our pipeline or the host.
- The local target is <= 30 min wall time (X4, our assumption), the hosted run must survive 5 consecutive judge tests (D5, 120 h). The design has no reduced-fidelity mode if the host is small.
- Ray casting itself is probably affordable with an Embree-backed engine; preprocessing, normals, ICP, pose graph and PLY write of 100+ M points are the unknowns (ARITH only; needs E8).

## 4. Unsupported assumptions (summary)

| Assumption | Where | Status |
|---|---|---|
| Hybrid = "most common pattern among the stronger public designs" | design_decision.md | UNSUPPORTED by consolidated.md. It lists S04 as a "two-round ground plan", S09 as "crane-as-gantry" with 3 sensors, S12 as "track the sensor". Only the sample and a few entries are crane + ground. No count of how many use fixed + crane + ground. |
| Hybrid reaches 90-98% coverage, 35-48 min | methods.md | UNSUPPORTED (labelled unvalidated). Mixes wide-unit time with fine-unit coverage. |
| 4 mm range noise, 5 mm spacing is a workable target | methods.md 1.6 | Contradicts the 3 mm threshold (G1). |
| Crane sway 20-50 mm, speeds 1 m/s, 0.5-1 s capture, 1.5-4 s settle | methods.md | All [A], none from a real product. |
| NBV needs 25-40% fewer views than lawnmower | methods.md | UNSUPPORTED. |
| Ground arm underside coverage 35% | methods.md | UNSUPPORTED. Sample shows no gain. |
| Fiducial + kinematics + floor + ICP gives sub-3 mm absolute accuracy | registration.md | UNSUPPORTED. Gates untuned. No world-metric source. |
| Parallel carriers allowed; a crane exists | methods.md 11 | Sample used a crane-mounted sensor, so a crane is plausible. Parallelism is not stated by the judges (R5 says any combination). |
| Hangar mesh matches the sim hangar to 5 cm | methods.md 11 | Untested, and one known mismatch exists. |
| Public self-reported results (78-95% at 3 mm) | consolidated | Not reproduced. Static review only for S02, S04, S10. |
| Rules count a tracker as 1 sensor or as 0 | requirements.md F10 | Unknown. |

## 5. Dimension-by-dimension challenge

### 5.1 3 mm coverage under realistic noise
See G1. Gap: no noise model chosen, no sensor class shown to meet it. REC: pick the candidate fine-sensor class from real datasheets first, taking noise at working range, and compute the pose budget by subtraction (3 mm minus sensor noise minus spacing effect).

### 5.2 Pose estimation without truth
See G2. REC: model the tracker option explicitly (a real, priced external tracker with its noise) and compare with a tag/ICP-only option. Decide on measured results.

### 5.3 Unknown object size and pose
See G4. REC: define the object family used in testing (at least: tiny, flat, tall, hollow, near-wall, large). The method must degrade gracefully (e.g., crane hoist descends for small parts; ground-only for objects too low).

### 5.4 Underside visibility
See G3. REC: measure a per-carrier visibility ceiling by raycasting (E3) before building any ground logic. Decide whether the ground layer exists from that number.

### 5.5 Collision safety
See G5. REC: require an independent monitor that does not use the same pose estimate (fixed units), define reservation protocol, and run fault injection (E7).

### 5.6 Sensor count
See G6. REC: allocate by role: fine count first (from time), then localization, then search. Wide units are the first to be cut.

### 5.7 Runtime and hosting
See G7. REC: define a memory and wall-time budget per job on the cheapest host that can run 5 jobs in 120 h, and test with a synthetic 150 M point cloud (E8). Hosted mode should offer background mode with email per D5.

### 5.8 Rule-compliance items specific to the hybrid
- R16/F2: a crane/gantry plus ground arms each need a real model with joint motion; a gantry of hangar scale has no off-the-shelf URDF. Budget model work.
- R3: any battery ground base adds charge time to the scan time.
- R17: three-way collision logging (object, hangar, other robot) is more work with 3+ carriers.
- X7: the coverage estimator used by gap fill must not touch the object STL; implement it only from sensed points.

## 6. Prioritized design changes (REC)

| # | Change | Why | Cost |
|---|---|---|---|
| P1 | Write a 3 mm error budget (sensor noise, spacing, per-scan pose, world anchor) before any hardware choice, and size the fine-sensor count from it | G1, G6 | Low (a spreadsheet plus E1) |
| P2 | Drop wide units from the score path. Use them only for search and for safety monitoring. Recompute time with fine-only coverage | G1 | Low |
| P3 | Add an explicit world-metric pose source (real tracker or surveyed multi-target system) and price it, or show by E2/E5 that tags + ICP suffice | G2 | Medium |
| P4 | Replace the coarse-hull coverage stop rule with proxies tied to accuracy: cross-sensor overlap residual, surface-thickness on planar patches, tag/floor residual. Report density coverage separately | G2 | Medium |
| P5 | Run the raycast visibility ceiling (per carrier, with padding and incidence limits) on diverse objects, then decide if ground arms exist and what they add. Treat "ground arm adds under 5% over crane + fixed" as a kill | G3 | Medium |
| P6 | Define a safe underside exploration protocol: low-angle look from outside the padding, then staged entry. State what happens when it cannot be done | G3, G5 | Medium |
| P7 | Define object-size handling (small, flat, tall, huge) and the search detection floor; test against a perturbed hangar mesh | G4 | Medium |
| P8 | Specify the multi-carrier reservation protocol and an independent safety monitor; run fault injection | G5 | Medium-high |
| P9 | Budget points, memory, wall time. Add a decimating "fast mode" with graceful partial PLY | G7 | Medium |
| P10 | Build and score a crane + fixed slice first; keep the ground layer behind a flag until P5 passes. Also score crane-only with a tracked sensor as the cheap competitor | Evidence (S09, S12) | Medium |
| P11 | Reconcile targets: current docs say 30 min (design), 48 min (methods), and a $450k cost; pick one set and flag it as REC, not RULE | Consistency | Low |
| P12 | Replace the "most common pattern" sentence in design_decision.md with the measured count from the 13 reports | Honesty | Low |

## 7. Minimum experiment set (prove or kill before full implementation)

All experiments use the simulator with the object STL on the **sim side only**, the autonomy side blind (R7). Seeds fixed. Report P50 and P95 over at least 20 poses. Kill thresholds are REC and should be agreed before running.

| ID | Experiment | Measures | Pass | Kill / change |
|---|---|---|---|---|
| E0 | Re-implement the scorer (coverage at 3 mm and 100 mm, RMS) and rescore the official `scan.ply` | Does our scorer reproduce the published 0.13% / 10.9% / ~20 mm? | Within a factor of about 1.5 | If not, the scorer's interpretation (denominator, alignment, surface sampling) is wrong. Fix before anything else |
| E1 | Sensor noise x spacing sweep, **truth poses**, ideal path (sigma 0.1-4 mm, spacing 2-10 mm, incidence 0-70 deg), one fine-sensor class | Coverage ceiling vs noise | At least one real sensor class reaches >= 90% of visible area at working range with realistic noise | If no real sensor does, the 3 mm target is unattainable by any method; shift the strategy toward RMS, speed and cost |
| E2 | Pose-error injection: add per-scan translation (0.5-10 mm) and rotation (0.01-0.2 deg), crane sway, then run the truth-free registration | Coverage vs pose error; what registration recovers | Registration restores coverage to within 5 points of E1 at the pose error the chosen anchor can deliver | If recovery fails at the error level the anchor delivers (tags/kinematics only), add the tracker or cut scope to what is achievable |
| E3 | Visibility ceiling by carrier: crane reachable set, fixed sites, ground reach set, with padding, incidence <= 60 deg, stand-off range; on at least 8 shapes (787, box on floor, small part, flat plate, tall tower, hollow shell, nacelle, L-shape) at 3 object scales | Union and per-carrier ceiling, underside-only ceiling | Union >= 85% of the surface on most shapes; ground adds >= 5 points over crane + fixed | If ground adds < 5 points, drop ground arms from the baseline. If the union is < 80%, the hybrid cannot hit the 80% target |
| E4 | Fine-only time model with real sensor specs (view area, capture, settle, carrier speeds, ring overlap) | Time vs number of fine units | 80% coverage in <= the chosen time cap with <= 12 fine units | If it needs more than the sensor cap allows, set a lower coverage target or a longer time cap now |
| E5 | Cross-carrier alignment: a crane scan and a ground scan of the same patch, then a 60 m long-baseline pass; use only estimated poses | Cloud-to-cloud p50/p95 in overlap; end-to-end drift | p95 <= 2 mm in overlap; world offset <= 2 mm after anchoring | If not, no gap-fill carrier can be merged at 3 mm; fix anchoring first |
| E6 | Search and separation on 200 poses, 6+ shapes including 5-10 cm parts and an object near a wall; hangar mesh perturbed by 2-5 cm | Detection rate, hull error | >= 98% detection, hull within 10 cm | If small parts fail, add a lower-threshold or multi-view search |
| E7 | Collision and safety: ground carrier enters under-wing with the unknown-as-occupied policy; inject 5 cm pose error and sway; run two carriers on conflicting plans | Underside views achievable, collisions | 0 collisions in all runs; > 60% of underside views still reachable | If entry is impossible under the policy, define a staged-entry protocol or give up on the underside for that carrier |
| E8 | Runtime and memory: synthetic 150 M-point pipeline (preprocess, normals, ICP, graph, PLY) on the target laptop and the cheapest candidate host; five consecutive jobs | Wall time, peak RAM, failures | Within X4 target and host limits | If not, reduce view count (bigger fine footprint), add a streaming/voxel mode, or change host |
| E9 | Ablation: crane + fixed only vs crane + ground, plus crane-only with a tracked fine sensor | Score per cost and per minute (using our stand-in for F11) | Full hybrid beats the best simpler option on the composite | If a simpler option wins, choose it and say why in the write-up |

Order: E0, E1, E4 first (calculation only, one day). Then E3 and E2. Then E5, E6, E7. Then E8 and E9 on the thin slice. A single kill (E1 or E3 union < 80%) changes the target set, not just the design.

## 8. What would change this audit

- Official scorer details: denominator, alignment, handling of cavities, how time and cost are combined.
- Official max object size and whether objects can be elevated.
- A real fine-sensor datasheet shortlist with noise at range.
- Reproduction of any public result: only S01 and S07 ran at all, and only as smoke tests.

## 9. Limits of this audit

- No code, simulator or numbers were run. ARITH items are back-of-envelope.
- Public-repo figures come from `consolidated.md` and are self-reported.
- Registration literature numbers in `registration.md` are cited from memory by their author and were not re-verified.
- Hardware prices and availability were not checked.
