# Autonomous aircraft scanning

**Interview opening**  
“The hardest part is keeping enough useful viewpoints after checking whether the scanner can reach them. On Small, the accepted routes had zero detected collisions, but only 587 of 3,600 planned views survived. That’s why I’d test reachability and coverage together before drawing conclusions from Medium’s runtime estimates.”

## 1. Architecture and scan strategy

Python runs the simulator and planner. Trimesh and Open3D handle geometry. FastAPI provides the upload service, and a Three.js viewer lets us inspect the scene. Small is the test rig. The 13-unit Medium configuration is the candidate for the next run.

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
| Evaluate a plan | Freeze the plan, then compare it with the reference mesh for collision checks and coverage scoring. If a reference check removes views or changes a route, label the result as filtered using ground truth. |

**Unknown** — The supplied evidence does not establish which steps accessed the STL in each run. I would trace the planner inputs and replay the same observations with the reference mesh unavailable to the planner. Until verified, I would describe the route result as a checked subset and make no claim of independent obstacle avoidance.

## 3. Measured versus estimated results

| Evidence | Scope | Result | What it supports |
| --- | --- | --- | --- |
| Recorded simulation score | Older full Small attempt, incomplete | **0.28%** coverage at 3 mm and **0.52%** at 100 mm | Both scores belong to the same incomplete attempt. Completed Small coverage is unknown. |
| Recorded route check | Small, accepted routes only | **0 collisions detected** and **587 of 3,600 views retained** (16.3%) | The check applied to the retained subset. The percentage counts views, not surface area. |
| Geometric upper bound | Small, retained views | **6.65%** footprint bound | A ceiling on potential coverage for those views. Achieved coverage for this subset is unknown. |
| Browser verification | Three.js viewer | **Passed** in real Edge | Viewer behavior only. |
| Physical clearance checks | Cable, chassis, wheels | Gaps found. Fixes are partially integrated or pending. | Full equipment clearance remains unverified. |
| Model estimate | Medium, continuous in the dark | **37 min** | Predicted duration only. |
| Model estimate | Medium, continuous at 750 lux | **42 min** | Predicted duration only. |
| Model estimate | Medium, stop-and-go | **170 min** | Lighting condition unspecified. |
| Real mission | Medium, 13 units | **No mission has run** | Actual runtime, coverage, and safety performance are unknown. |

The older scores and the route bound answer different questions. A change from 0.28% to 6.65% would be an invalid comparison.

## 4. Three-minute demo

Pre-open the linked files in order. Use the saved viewer image with blank score fields. Leave the clearance audit on screen for the close. The Medium estimates are spoken only.

| Time | Show and do | Say |
| --- | --- | --- |
| 0:00–0:25 | Open the [saved viewer scene](../prototype/experiments/results/model_viewer_browser_14_models_on_empty_view.png). Point to the fields of view, then show the [Edge check log](../prototype/experiments/results/model_viewer_browser_tests.json). | “This is the Three.js viewer. The labels illustrate candidate hardware. We haven’t picked products. The viewer passed checks in Edge. The engineering question is how many useful views the equipment can reach.” |
| 0:25–0:55 | Return to the scene. Point to a field of view and describe the proposed scan sequence. | “I’d start with a search scan, then plan detailed views from the crane and ground. The simulator can use the aircraft STL to generate observations. To demonstrate autonomy, I’d need to show that the planner chose those views without looking up the aircraft’s true shape.” |
| 0:55–1:25 | Open the [older Small score](../prototype/outputs/small_full_stop/score.json#L5). Point to `coverage_3mm` and `coverage_100mm`. Read the fractions as percentages. | “This was an incomplete Small attempt. At three millimeters the score was 0.28 percent. Even at the looser 100-millimeter tolerance it was only 0.52 percent. These are the scores we have for that attempt.” |
| 1:25–2:05 | In the [Small route results](../prototype/experiments/results/safe_paths.json#L12), show `views_planned`, `views_accepted`, and `accepted_colliding_segments`. Scroll to `coverage_footprint_upper_bound`. | “This is a separate route check. Look at the denominator first. We planned 3,600 views and kept 587, about one in six. The accepted routes had zero detected collisions. The 6.65 percent figure is a footprint ceiling. To report coverage for those views, I’d still need to score the scan.” |
| 2:05–2:35 | Open the [clearance audit](../prototype/experiments/results/body_clearance_audit.json#L829). Point to the cable and ground-body findings. | “A route can pass the checks we ran and still leave physical questions open. The cable, chassis, and wheels all need clearance. We found gaps there, and the fixes aren’t fully integrated. That limits what I can claim from the zero.” |
| 2:35–3:00 | Keep the audit visible. Close with the decision it informs. | “Medium is the 13-unit candidate. The model estimates 37 minutes continuous in the dark, 42 at 750 lux, and 170 stop-and-go. No real Medium mission has run. I’d finish the clearance work and rescore Small before testing whether Medium can deliver useful coverage in the predicted time.” |

## 5. Ten likely technical questions

1. **What part of the system is autonomous today?**  
   The prototype includes Python simulation and planning. The evidence covers Small runs and route checks. How much of a physical mission can run without intervention remains unknown.

2. **Why combine TLS with structured light?**  
   I’d use TLS for the initial search and structured light for detailed follow-up views. The reason to try both crane and ground positions is to reach surfaces from different directions. Their incremental coverage still needs measurement.

3. **How would you align crane and ground scans?**  
   I’d use the candidate tracker as a common reference, calibrate each sensor relative to it, and test agreement on overlapping observations. The calibration procedure and achieved alignment error are unknown.

4. **Could the planner be getting answers from the STL?**  
   That has to be checked. I’d replay fixed observations with planner access to the STL disabled and compare the planned views and routes. I’d report any later ground-truth filtering separately.

5. **Why was the older Small coverage so low?**  
   The run was incomplete. We don’t know how much each failure mode contributed. I’d compare planned views, accepted views, and actual captures from the same run before assigning a cause.

6. **Does 0.28% at 3 mm mean the scanner is accurate to 3 mm?**  
   No. The 3 mm value is the tolerance used to score coverage. The result says how little surface met that criterion in the incomplete run. Sensor accuracy remains unknown.

7. **What do 16.3% and 6.65% tell you?**  
   The first is the fraction of planned views retained. The second bounds the surface footprint of those views. Views can overlap, and a potential footprint doesn’t establish that a usable measurement was captured.

8. **How can there be zero collisions and unresolved clearance gaps?**  
   Zero describes what the route check detected on accepted Small routes. The physical checks identified gaps involving the cable, chassis, and wheels. I’d integrate those checks and repeat the evaluation before making a broader safety claim.

9. **Why does continuous scanning look faster, and what explains the lighting difference?**  
   Avoiding repeated stops is a plausible time saving. The model predicts five more minutes at 750 lux than in the dark. The source of that difference and the effect on scan quality are unverified. I’d compare timed runs at matched coverage criteria.

10. **What would convince you to move to Medium?**  
    I’d first integrate the clearance fixes, verify the STL boundary, and score a complete Small run alongside its route checks. I’d agree on acceptance thresholds before the 13-unit test and record elapsed time, coverage at both tolerances, and clearance findings together.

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
