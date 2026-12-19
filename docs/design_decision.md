# Design direction

Date: 2026-12-18. Status: method direction selected; hardware not selected;
implementation not started.

## Goal

Complete a valid submission first, then improve its score. The submission
should support the interview goal through clear engineering, honest evidence,
and reliable operation.

## Selected method direction

Use a crane-plus-ground hybrid:

1. Fixed wide-area sensing finds the unknown object.
2. An overhead carrier scans upper surfaces.
3. Ground carriers scan sides and undersides.
4. A shared coverage map finds gaps and assigns a second pass.
5. Close-range sensors produce the final cloud for the 3 mm score.
6. Fiducials, motion priors, robust ICP, and a pose graph stitch the scans.

Crane-plus-ground is a common public pattern, although the evidence for its
coverage and time claims is mixed. It is a method choice only. Sensor models,
carrier models, and sensor counts remain open.

## Carrier and sensor study

Do not assume that two ground carriers or three sensors are enough. Evaluate
small, medium, and large layouts. One test case is 5-7 fine sensors on the
crane head, 4-6 ground AMRs with 1-2 sensors each, and 2-4 wide search
sensors: roughly 13-17 sensors in total.

The 20-sensor limit is a budget, not a target. More sensors can improve
coverage and parallel scan time, but they add cost, occlusion, collision, and
integration risk. Ground carriers provide independent parallel motion; crane
sensors share one carrier.

Amazon Kiva robots are not commercially available. Use commercial Kiva-style
AMRs in the hardware study. More sensors do not solve world-frame pose error;
sensor tracking and calibration remain separate requirements.

## Evidence and caution

S04, S02, S10, and S09 are useful references, but most of their headline
metrics are self-reported. Deeper checks are running for S04 and S09. S02
could not be rebuilt on this host, but its committed report and
BOM are internally consistent. S10's 100 mm coverage and BOM were reproduced,
but its 3 mm coverage was not. S01 and S07 completed useful smoke runs, but
not full aircraft scans.

## Decision gates before hardware selection

- Reproduce the official sample score with a fast, independently written
  scorer.
- Allocate the 3 mm error budget across sensor noise, point spacing, scan
  pose, and world anchoring. Wide search units do not count as final-cloud
  coverage.
- Show that a real sensor class can reach the density and noise target at its
  working range.
- Model fine-only scan time with real capture, settle, and carrier speeds.
  Reconcile the 30-minute stretch target with the 48-minute peer mean.
- Raycast the visibility ceiling for each carrier on diverse objects. Drop the
  ground layer if it adds less than five points over crane plus fixed sensing.
- Prove cross-carrier and world-frame alignment at 3 mm. Add explicit sensor
  tracking if tags, floor, kinematics, and ICP are not enough.
- Define a staged underside-entry protocol that keeps unknown space safe.
- Measure point count, memory, and wall time before choosing the host.

These gates come from the independent design audit. They can change the
carrier mix or remove the ground layer.

## Design targets

Targets to test, not claims or competition limits: at least 80% coverage
within 3 mm, scan time under 30 minutes, and zero unplanned collisions.
$450k is a working cost target only; hardware choice sets the real cost. Safe completion takes priority over any single score metric.

## Working baseline decision (2026-12-18, later)

Small is the working baseline for simplicity and safe completion. Medium
and Large remain in the trade study. Cost is an output, not a competition
limit. This is a design decision, not a hardware selection.

The Small baseline uses one TLS/search unit, two crane fine sensors, four
ground fine sensors on four bots, and one crane-head tracker candidate. That
is eight units, or nine if the active 6DoF target counts. Passive targets and
TLS anchor the ground patches. The crane tracker candidate is the fallback
for TLS at crane range. No safety lidar is included yet.

Reason: Small is the simplest complete layout and the safest delivery path.
A two-tracker Medium adds metrology and per-stop overhead. Medium and Large
remain options if their measured coverage or time gains justify their actual
hardware cost.

Scan mode remains open. Compare continuous snapshot structured light against
stop-and-go Zivid-class capture. Search lidars stay out of the final cloud.

Organizer answers are needed on scorer alignment, active-target and safety
lidar counting, TLS points in the final cloud, and setup-time boundaries.
The visibility continuation is finishing the final ten cases. Its first 19
cases support ground sensors for aircraft-like objects, but they do not
validate the final sensor count or underside coverage.


## Visibility result (29 of 29 cases)

The ground layer continues. It adds 22.7 points over crane plus fixed on the
787 and passes the five-point gate on 11 of 28 synthetic cases. Crane plus
fixed sees no underside faces in the cases that have them. Ground poses reach
96-100% of those undersides, except the low table gap at scale x2 (24.2%).

Low 0.4 m poses supply most of the gain under objects. Poses at 1-2 m matter
more for tall and cavity objects. Ground needs free floor access beneath the
object and a safe staged-entry protocol, which remains unproven.

This is a visibility ceiling only. It has no sensor noise, density, pose
error or timing, and the fixed-sensor count in the test is not a candidate
layout. The L-shape at scale x2 gains only 3.9 points overall and fails the
gate; compact objects need no ground layer.
