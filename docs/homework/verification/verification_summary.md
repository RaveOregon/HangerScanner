# Independent verification: consolidated result

Date: 2026-12-18. All seven checks are complete. Public-repository deep runs
were stopped when their remaining value dropped below their time and token
cost. Leftover background processes were terminated.

## Sample scorer

The fast independent scorer reproduced the official sample:

- 297,459 points, matching the published count.
- 0.134-0.137% coverage at 3 mm, against 0.13% published.
- 10.84-10.86% at 100 mm, against 10.9% published.
- 20.4 mm median spacing, against 20 mm published.

The scorer is suitable for our own runs. The published roughly 20 mm figure
is pose alignment error. A separate 20,000-point exact point-to-mesh sample
gave 3.45 mm RMS. Future reports must keep point-to-mesh RMS and pose
alignment error separate.

## Public repositories

- S02: The committed report and BOM are internally consistent. The C build
  could not be reproduced on this host. Its 88.1% at 3 mm and 76.5-minute
  result remain unverified. Its collision model checks wireframe segments,
  not swept bodies, so its zero-collision claim is weak evidence.
- S04: The run was stopped before producing a result. The $319,839 BOM and
  $205,762 two-scanner variant arithmetic match. The 78.1% at 3 mm and
  30.4-minute claims remain unverified.
- S09: JS seed 7 exactly reproduced 71.5% at 3 mm, 0.95 mm RMS, and 10.4
  minutes. The five-seed headline was not reproduced. JS and Python use
  different plans. Its independent per-scan Gaussian registration error is
  optimistic and is not a model for our pipeline.
- S10: The 99.3% coverage at 100 mm and $376,842 lean BOM were reproduced.
  The committed cloud is decimated to 30 mm, so it cannot verify the claimed
  78.9% at 3 mm. The full run was not repeated.

No participant code is reused. These repositories remain design references
only.

## Design audit

The independent audit found that the main risk is not sensor count. It is the
3 mm error budget and world-frame pose accuracy. Other major gaps are
underside access under an unknown-as-occupied policy, fine-only scan time,
multi-carrier safety, and point-cloud memory.

The design now has explicit gates: sample scoring, error allocation, sensor
noise and spacing, fine-only time, carrier visibility, world alignment,
staged underside entry, and runtime. Ground carriers must add at least five
coverage points over crane plus fixed sensing or be removed.

## Licenses

The permissive baseline is trimesh, Open3D, small_gicp, TEASER++, Pinocchio,
Coal, OMPL, three.js, urdf-loaders, OctoMap's library, UFOMap, PyBullet code,
MuJoCo code, and Gazebo as an external tool. Ship notices and pin versions.
Avoid octovis, unreviewed Extras and examples, and unreviewed model assets.
Robot meshes, sensor models, transitive dependencies, and NOTICE files still
need checks when specific assets are selected.

## Decision

Stop public-repository research. Keep the sample scorer and design-audit
findings. Compare Small and Medium sensor layouts using our own error,
visibility, pose, and time models. Hardware remains unselected.
