# Autonomous aircraft scanning

**Interview opening**  
“The 787 simulation showed why we have to check how a route was chosen before quoting coverage. Layout H used the aircraft mesh to reject views and routes. That makes it a NO-GO. In an earlier Small check, truth filtering left only 587 of 3,600 views. I’d evaluate reach, clearance and coverage together on a plan chosen from sensor observations.”

## 1. Architecture and scan strategy

Python runs the simulator and planner. Trimesh and Open3D handle geometry. FastAPI provides the upload service, and a Three.js viewer lets us inspect the scene. Small is the test rig. The 13-sensor Layout H is a candidate with one reviewed, nonqualifying 787 simulation.

**Proposed scan sequence**  
Start with a TLS search scan to locate the aircraft and identify surfaces to revisit. Plan complementary structured-light views from the crane and the ground. Use the tracker to relate measurements to a common frame and safety lidar to support obstacle detection. Check whether the equipment can travel between views, then score what the scan actually captured. Compare continuous motion and stop-and-go under matched conditions.

**Unknowns**  
Products have not been selected. The exact sensor allocation, calibration method, and degree of end-to-end autonomy are unconfirmed. The sequence describes the intended roles of the candidate hardware.

## 2. Where the object STL belongs

“The simulator can know the aircraft’s exact shape. The autonomous planner should have to discover it.”

| Use | Proposed rule |
| --- | --- |
| Simulate observations | The simulator may use the object STL as the reference surface to generate synthetic sensor observations. |
| Choose views and routes | Give the planner observations and estimates derived from them. Withhold the object STL and any exact distances, visibility answers, or collision decisions derived directly from it. |
| Evaluate a plan | Freeze the plan before independent mesh checks and scoring. If truth feedback alters the views, routes or captures, the resulting run does not qualify. |

**Reviewed H run.** The [saved-run analysis](design/b787_time_breakdown.md) documents the rejected views. The log in `prototype/outputs/step5_b787_medium_h/` records `oracle: true`. Aircraft geometry affected viewpoint clearance and route acceptance. To verify a replacement, trace planner inputs and replay fixed observations with mesh access disabled. Keep subsequent scoring and collision findings independent of planning.

## 3. Measured versus estimated results

| Evidence | Scope | Result | What it supports |
| --- | --- | --- | --- |
| Sampled, not qualifying | Incomplete Small attempt | **0.28%** coverage at 3 mm and **0.52%** at 100 mm | Both scores belong to the same incomplete attempt. Completed Small coverage is unknown. |
| Sampled, not qualifying | Small, after truth filtering | 0 hits detected on 694 retained segments. **587 of 3,600 views retained** (16.3%). | The percentage counts views. Rejected routes and other equipment are outside this check. |
| Geometric upper bound | Small, retained views, 50,000 surface samples | **6.65%** footprint bound | A sampled ceiling that ignores occlusion. Achieved coverage for this subset is unknown. |
| Browser verification | Three.js viewer | **Passed** in real Edge | Viewer behavior only. |
| Sampled, not qualifying | H, proxy bodies at 0.25 s intervals | 0 flagged samples. Minimum sampled gaps were 0.999 m crane–ground and 2.546 m ground–ground. | Check synchronized travel between samples, cable sweep, chassis and wheel clearance. Continuous separation remains open. |
| Early model estimate | Continuous, dark case | **37 min** | One scenario in the 37–47 min estimate. It assumed sweeps and timed tracking. |
| Early model estimate | Continuous, 750 lux case | **42 min** | A lighting scenario within the same forecast range. |
| Early model estimate | Stop-and-go | **About 170 min** | The saved H path took much longer in the simulation. |
| Later model estimate | Moving along the H view list | **170–174 min** | A [separate forecast](design/b787_time_breakdown.md) without a moving coverage measurement. |
| Sampled, not qualifying | H, 199,694 surface samples | **60.6% at 3 mm, 75.2% at 100 mm** | Truth affected planning. The scorer counted zero floor-contact samples. The denominator remains unresolved. |
| Planner bound | H after filtering | **83.9%** of sensed cells | An upper bound from the planner, distinct from measured surface coverage. |
| Modeled, not qualifying | H, stop-and-go | **26.1 h path, 26.3 h including overhead** | The log models movement and stops. Computer wall time is a separate quantity. |
| Sampled, not qualifying | H, object mesh only | Zero hits detected on 18,054 retained segments. Minimum sampled head clearance 0.309 m at crane viewpoints. | Five rays per segment and a proxy head cannot establish full travel clearance. |
| Qualifying submit run (server run 8); crane routing through unseen space is the open limit (250 of 3,105 views unroutable) | H, registration on in run 8 | 3 mm 16.55%, 100 mm 20.56%, mission duration 1.39 h (83 min) including 300 s serial overhead (path 2258 s) | Report one independently planned run with its scoring and clearance evidence. |

The older scores and the route bound answer different questions. A change from 0.28% to 6.65% would be an invalid comparison.

## 4. Three-minute demo

Pre-open the linked files in order. Use the saved viewer image with blank score fields. Leave the clearance audit on screen for the close. Give the H decision aloud and distinguish the modeled path duration from early estimates.

| Time | Show and do | Say |
| --- | --- | --- |
| 0:00–0:25 | Open the [saved viewer scene](../prototype/experiments/results/model_viewer_browser_14_models_on_empty_view.png). Point to the fields of view, then show the [Edge check log](../prototype/experiments/results/model_viewer_browser_tests.json). | “This is the Three.js viewer. The labels illustrate candidate hardware. We haven’t picked products. The viewer passed checks in Edge. The engineering question is how many useful views the equipment can reach.” |
| 0:25–0:55 | Return to the scene. Point to a field of view and describe the proposed scan sequence. | “I’d start with a search scan, then plan detailed views from the crane and ground. The simulator can use the aircraft STL to generate observations. In the reviewed H run the planner also used the mesh to reject views and routes. That violates the autonomy requirement.” |
| 0:55–1:25 | Open the [older Small score](../prototype/outputs/small_full_stop/score.json#L5). Point to `coverage_3mm` and `coverage_100mm`. Read the fractions as percentages. | “These are sampled scores from an incomplete Small attempt that does not qualify. At three millimeters the score was 0.28 percent. Even at the looser 100-millimeter tolerance it was only 0.52 percent. These are the scores we have for that attempt.” |
| 1:25–2:05 | In the [Small route results](../prototype/experiments/results/safe_paths.json#L12), show `views_planned`, `views_accepted`, and `accepted_colliding_segments`. Scroll to `coverage_footprint_upper_bound`. | “This is a separate route check. Look at the denominator first. We planned 3,600 views and kept 587, about one in six. After truth filtering, the sampled check found zero hits on 694 retained segments. The 6.65 percent figure is a footprint ceiling. To report coverage for those views, I’d still need to score the scan.” |
| 2:05–2:35 | Open the [clearance audit](../prototype/experiments/results/body_clearance_audit.json#L829). Point to the cable and ground-body findings. | “A route can pass the checks we ran and still leave physical questions open. The cable, chassis, and wheels all need clearance. We still need to check the cable along travel legs and verify separation throughout motion. Sampled checks can miss contact.” |
| 2:35–3:00 | Keep the audit visible. Close with the decision it informs. | “Layout H is a NO-GO for the 787. We modeled about 26 hours on the stop-and-go path. The earlier 37–47 minutes moving and about 170 minutes stopped were estimates. We need a new plan based on observations, a verified score denominator and a complete clearance audit.” |

## 5. Ten likely technical questions

1. **What part of the system is autonomous today?**  
   Python simulates the search and plans views. The H planner received mesh-based answers during route selection. The reviewed run cannot demonstrate independent avoidance or end-to-end autonomy.

2. **Why combine TLS with structured light?**  
   I’d use TLS for the initial search and structured light for detailed follow-up views. The reason to try both crane and ground positions is to reach surfaces from different directions. Their incremental coverage still needs measurement.

3. **How would you align crane and ground scans?**  
   H placed scans using simulated tracker and TLS pose estimates. Registration was off. I’d calibrate the camera mounts, tie tracker and TLS observations to the same survey and measure disagreement on shared surfaces. Synthetic ICP results do not establish 787 alignment. The qualifying run 8 did not measure crane-to-ground overlap error.

4. **Could the planner be getting answers from the STL?**  
   Yes. The H planner consulted the object mesh to filter views and routes. I’d replay the same observations with no mesh feedback, freeze the plan and audit it independently. If the audit changes the plan, the run does not qualify.

5. **Why was the older Small coverage so low?**  
   The run was incomplete. We don’t know how much each failure mode contributed. I’d compare planned views, accepted views, and actual captures from the same run before assigning a cause.

6. **Does 0.28% at 3 mm mean the scanner is accurate to 3 mm?**  
   No. The 3 mm value is the tolerance used to score coverage. The result says how little surface met that criterion in the incomplete run. Sensor accuracy remains unknown.

7. **What do 16.3% and 6.65% tell you?**  
   The first is the fraction of planned views retained. The second bounds the surface footprint of those views. Views can overlap, and a potential footprint doesn’t establish that a usable measurement was captured.

8. **How can a check report zero hits while clearance is unresolved?**
   The Small check covered retained segments after truth filtering. H also sampled a filtered path with five rays per segment. Neither establishes continuous clearance for all equipment. The saved H run lacks a full contact log, and unit separation and cable travel remain open.

9. **Why does continuous scanning look faster, and what explains the lighting difference?**  
   Avoiding repeated stops is a plausible time saving. The model predicts five more minutes at 750 lux than in the dark. The source of that difference and the effect on scan quality are unverified. I’d compare timed runs at matched coverage criteria.

10. **What would convince you to move to Medium?**  
    Before accepting H, I’d verify the planner boundary, compare the floor-contact classifications and check the full travel paths. Then I’d ask for an uncapped H run with both coverage tolerances, registration status, alignment error, modeled mission time, computer wall time and a complete contact audit recorded together.

## 6. Premium-hardware justification template

**Decision today** — No product selected. Prices, comparative performance, and acceptance thresholds are unknown. Use one copy per proposed upgrade.

| Decision input | Fill in before recommending purchase |
| --- | --- |
| Role and constraint | [TLS/search, safety lidar, tracker, crane or ground structured light] limits [specific outcome]. Evidence from [run or check] shows [baseline value and units]. |
| Alternatives | Compare [baseline product or configuration] with [premium option]. Can [planning, mounting, or calibration change] address the same constraint? |
| Acceptance criteria | Require [minimum improvement] in [primary metric] while meeting [coverage at each tolerance], [runtime limit], and [required clearance and safety checks]. |
| Controlled trial | Hold [object, route, lighting, motion mode, and scoring method] constant where applicable. Repeat [count] times and report [range and typical value] for both options. Label modeled and measured values separately. |
| Cost | [Quantity] × [unit price difference] + [integration and calibration difference] + [support difference over agreed period] = [incremental cost]. |
| Decision | [Approve, defer, or reject] because [measured benefit versus threshold], [remaining risks], and [incremental cost per verified benefit]. |

**Example interview answer**  
“Before paying for a faster structured-light sensor, I’d check whether capture time is limiting the mission. On Small, only about one in six planned views survived the route checks. If the scanner can’t reach a view, a faster exposure won’t recover it. I’d pay the premium if a controlled comparison showed a worthwhile time saving at the required coverage and all required safety checks passed.”
