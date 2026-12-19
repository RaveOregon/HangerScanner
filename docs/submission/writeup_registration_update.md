# Write-up update: registration (section 4)

Source of truth: `prototype/estimation/registration.py` and `prototype/experiments/results/registration_report.json` (commit 5806d25).

## Changes to `docs/submission/writeup_draft.md`

- Section 4 status: ICP and pose graph changed from "in progress" to "built and tested on synthetic scenes, not wired into the run". The `integration.py` hook is a pending patch.
- Item 2 (ICP): now describes sequential point-to-plane ICP against the merged cloud of earlier blocks plus the known floor plane, with a Gaussian pose prior (1/sigma^2 per axis), 3 cm match distance and a normal gate (cos > 0.8).
- New item 3 (3-sigma gate): reject a refinement past 3 sigma on any axis, overlap under 15 percent, or under 50 matches. The prior pose is kept.
- Item 4 (pose graph): now a joint Gauss-Newton solve over overlapping pairs plus one prior edge per block, with floor residuals, 3 relinearisations, and revert of blocks past the gate.
- New item 5: numpy and scipy only, Open3D not installed, no robust kernel.
- New item 6: synthetic numbers, labelled as synthetic and not 787 results. Mean point RMS 10.7 mm, then 8.3 mm after ICP, then 4.8 mm after the graph (3 seeds, 12 blocks, 0.5 mm noise, 3.0 mm and 0.2 degree prior noise). The text states that the sequential pass alone is not reliably better (seed 3, and seed 1 translation) and that 2 to 8 of 12 blocks kept their prior.
- Items 7 to 9: floor crop, voxel downsample and output, renumbered, text unchanged.
- Closing paragraph: added "Registration has not been run on the 787."
- Section 3 unchanged. It already calls the ground robot's wheel pose a starting guess only, which matches the pose prior.

## Not changed

No code, no runs, no push.