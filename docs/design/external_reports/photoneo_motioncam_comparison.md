# Photoneo MotionCam-3D Color: M+ values (layout H camera)

Source: owner's ChatGPT research, verified Dec 19, 2026, Photoneo datasheets and Graftek product pages

Decision (provisional, pending spec check): the Color M+ is used for all 10 fine sensors, 4 crane and 6 ground.

## Color M+ values

| Item | Value |
|---|---|
| Range min / optimal / max | 630 / 907 / 1,574 mm |
| Scan area W x H, Red: near / optimal / far | 493 x 432 / 841 x 610 / 1,330 x 1,041 mm |
| Scan area W x H, Blue: near / optimal / far | 493 x 459 / 841 x 649 / 1,330 x 1,107 mm |
| Point spacing near / opt / far, 2 MP | 0.36 / 0.52 / 0.91 mm |
| Point spacing near / opt / far, dynamic (0.9 MP) | 0.54 / 0.78 / 1.36 mm |
| Temporal Z-noise near / opt / far, dynamic | 0.04 / 0.09 / 0.21 mm |
| Temporal Z-noise near / opt / far, static | 0.05 / 0.08 / 0.16 mm |
| Calibration accuracy 1 sigma | dynamic 0.6 mm, static 0.3 mm (earlier datasheet) |
| Relative distance accuracy (current datasheet) | dynamic 2.50 per mille, static 1.75 per mille |
| Dynamic exposure | 10-100 ms, max 20 fps, max speed 40 m/s |
| Resolution | up to 1680 x 1200 |
| Size, mass, baseline | 439 x 68 x 85 mm, 1,050 g, baseline 350 mm |
| Interface | PoE or 24 V DC, 1 GbE, GigE Vision, hardware trigger in/out, PTP |
| Power draw | not published. [E] keep any existing estimate |
| Price (Graftek, Dec 19, 2026) | Red $17,566.50, Blue $19,425.00 |
| 10 units | $175,665 - $194,250 |
| Cross-talk | Overlapping crane heads use a Red/Blue mix, or sequential hardware triggers. Photoneo demonstrates only 2 overlapping projectors; 3 or more is unverified. |

## Other models, for comparison

| Item | S+ | M |
|---|---|---|
| Range | 630 - 1,574 mm (same as M+) | 497 - 939 mm |
| Dynamic Z-noise near / opt / far | 0.06 / 0.12 / 0.27 mm | not given |
| Dynamic calibration accuracy | 1.0 mm | not given |
| Price | $16,317.00 - $16,852.50 | $17,083.50 - $19,404 |
| Size | 319 x 68 x 85 mm | not given |

Expected layout H total without compute: about $366,238 - $596,300.
