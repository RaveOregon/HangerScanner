# Continuous vs. Stop-Settle-Capture Scanning of a Large Object with Ground Robots and an Overhead Crane

Continuous scanning can remove almost all stops without exceeding a 3 mm error budget, but only with three conditions met: (1) a snapshot-class 3D sensor (parallel structured light or line profiler, not sequential structured light), (2) hardware time synchronization (PTP or trigger/encoder) with per-frame poses refined by cloud-to-cloud registration, and (3) data from acceleration, turn and sway-transient phases discarded. Under explicit assumptions, continuous scanning cuts crane time by roughly 5–7× versus stop-and-go, which makes Small and Medium layouts feasible inside 48 minutes; Large layouts are not feasible inside 48 minutes with one crane and 20 close-range sensors under any mode I could model.

## TL;DR

- **Use continuous constant-velocity scanning for both the crane and the ground robots, and discard acceleration phases.** Snapshot sensors such as Photoneo MotionCam-3D (10 ms acquisition, up to 20 fps, specified for objects moving up to 40 m/s) [www2.photoneo.com](https://www2.photoneo.com/products/motioncam-3d-m/) [oem](https://www.oem.co.uk/products/machine-vision/3d-cameras/structured-light-3d-scanners-_-C393772/photoneo-motioncam-3d-_-P1901683) and encoder-triggered line profilers such as LMI Gocator are built for motion; [lmi3d](https://lmi3d.com/wp-content/uploads/2016-08/15159-3.6.5.121_MANUAL_User_Gocator-2000-2300-Series.pdf) sequential structured light such as Zivid needs the robot stationary during acquisition (15–800 ms), so it belongs only in a stop-and-go role. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
- **The crane, not the ground fleet, is the critical path.** Estimated crane-bound times are ~11 min (Small), ~43 min (Medium) and ~110 min (Large) continuous, versus ~44 min, ~190 min and ~10 h stop-and-go; ground robots finish their 0–3 m band in a few minutes in either mode. Settle time, not travel speed, drives the stop-and-go penalty: crane girder modes of 2–3 Hz were measured to take 4–8 s to decay, and a rope-hung head has a 4.5–10 s pendulum period at 5–25 m rope length.
- **Motion distortion is controllable; pose error is the real risk.** At 0.5 m/s, a 1 ms timestamp error is 0.5 mm, which hardware PTP (sub-microsecond) reduces to negligible; [dl.acm.org](https://dl.acm.org/doi/10.1145/3273905.3273920) but robot navigation alone (MiR250: ±60 mm / ±85 mm, ±4°) cannot place clouds at 3 mm, [mobile-industrial-robots](https://mobile-industrial-robots.com/products/robots/mir250/specifications) so every frame pose must come from registration with high overlap, an IMU-aided continuous-time trajectory, or external tracking.

## Key Findings

1. **Sensor class decides whether continuous motion is possible at all.** Snapshot area sensors and line profilers are designed for motion; sequential-pattern structured light and terrestrial laser scanners are not; spinning lidar and SLAM mobile mappers move well but miss the 3 mm accuracy class.
2. **Exposure blur is negligible for the right sensors; intra-frame timing skew is the larger unknown.** MotionCam-3D Color quotes 10 µs per-pixel exposure (5 µm blur at 0.5 m/s), but its 10 ms acquisition window could produce up to 5 mm of frame skew at 0.5 m/s if pixels are not time-corrected — this needs vendor confirmation. [photoneo](https://www.photoneo.com/motioncam-3d-color/)
3. **Stop-and-go cost is dominated by settle time on the crane.** Even with an optimistic 0.5 s capture, crane stop cycles are ~9 s per view because the move-and-settle overhead is ~8.6 s.
4. **Continuous scanning shifts the bottleneck to swath width × speed.** That is consistent with the early model's finding that view footprint dominates; in continuous mode, footprint and number of crane sensors become the main levers, and turns are the main overhead.
5. **Open-source tools exist for every planning layer** (Fields2Cover with Dubins/Reeds-Shepp/continuous-curvature turns, [sciencedirect](https://www.sciencedirect.com/science/article/pii/S2772375525003880) [scispace](https://scispace.com/pdf/fields2cover-an-open-source-coverage-path-planning-library-1otcwctw.pdf) Nav2 opennav_coverage, DARP for multi-robot area division, KISS-ICP and FAST-LIO2 for deskewing).

## 1. Continuous vs. Stop-and-Go by Sensor Class

| Sensor class (example) | Can scan while moving? | Evidence (specified/measured) | 3 mm suitability | Recommended mode |
|---|---|---|---|---|
| Parallel structured light (Photoneo MotionCam-3D) | Yes — designed for it | Specified: "Parallel Structured Light" snapshot, objects up to 144 km/h (40 m/s); camera mode 10 ms acquisition, up to 20 fps; M model camera-mode accuracy <0.500 mm vs scanner-mode <0.250 mm; M+ <0.600 mm vs <0.300 mm [www2.photoneo.com](https://www2.photoneo.com/products/motioncam-3d-m/) [photoneo](https://www.photoneo.com/products/motioncam-3d-m-plus/) [vision-systems](https://www.vision-systems.com/directory/cameras/3d-cameras/product/14197213/photoneo-motioncam-3d) | Yes, at 0.5–1.6 m range | Continuous (camera mode) |
| Sequential structured light (Zivid 2+) | No during acquisition | Specified: min exposure per pattern 900 µs (MR130/LR110) or 1.677 ms (M130/L110); typical acquisition 15–800 ms, capture 25–1500 ms; [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20LR110%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20M130%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20L110%20Datasheet.pdf) Zivid states the robot "would need to remain stationary" during acquisitions, with transfer allowed during motion (SDK 2.8) [blog.zivid.com](https://blog.zivid.com/sdk-2.8-the-need-for-speed) | Yes (point precision ~80–260 µm) [zivid](https://www.zivid.com/comparison-point-clouds-quality) [support.zivid.com](https://support.zivid.com/en/latest/camera/support/faq.html) | Stop-and-go only |
| Active stereo (Intel RealSense D455) | Yes (global shutter depth and RGB) | Specified: global shutter on both depth and RGB; depth error <2% at 4 m [realsenseai](https://www.realsenseai.com/products/real-sense-depth-camera-d455f/?q=%2Fstereo-depth-cameras%2Freal-sense-depth-camera-d455) | No — 2% at 4 m is ~80 mm; even at 1 m it is far above 3 mm-class | Navigation/obstacle only |
| Laser line profiler (LMI Gocator) | Yes — inherently continuous | Specified: encoder triggering for uniform spacing "independent of conveyor speed"; Gocator 2500 up to 10 kHz; Gocator 2490 scans at 800 Hz and "achieves 2.5 mm XYZ resolutions at conveyor speeds of 2 m/s" [stemmer-imaging](https://www.stemmer-imaging.com/en/series-lmi-gocator-2500) [lmi3d](https://lmi3d.com/wp-content/uploads/2016-08/15159-3.6.5.121_MANUAL_User_Gocator-2000-2300-Series.pdf) [lmi3d](https://lmi3d.com/gocator-2490-3d-laser-line-profiler/) | Yes, if the motion pose is known to sub-mm | Continuous on long straight crane passes |
| Spinning lidar (Ouster OS0/OS1 Rev7) | Yes, with deskewing | Specified: OS0 precision ±0.8–4 cm, accuracy ±2.5 cm (Lambertian); OS1 precision ±0.5–3 cm; timestamp resolution <1 µs; IEEE 1588 PTP [data.ouster.io](https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p0-os1.pdf) [data.ouster.io](https://data.ouster.io/downloads/datasheets/datasheet-rev7p1-os0.pdf) [eos](https://www.eos.com.au/pub/media/doc/lidar/OUSTER_datasheet-rev7-v3p0-os1.pdf) | No — cm-class | Localization/SLAM backbone only |
| Terrestrial laser scanner (Leica RTC360) | No — setup-based | Specified: <2 min full-dome scan + HDR image at 6 mm @ 10 m; 3D point accuracy 1.9 mm @ 10 m, 2.9 mm @ 20 m; measured lab study: ~1 min panorama, specs not exceeded [leica-geosystems](https://leica-geosystems.com/-/media/files/leicageosystems/products/datasheets/leica-rtc360-ds.ashx) [nlm.nih.gov](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207371/) | Yes at ≤10 m | Reference/ground truth or sparse stop-and-go only |
| SLAM mobile mapper (NavVis VLX 3) | Yes | Specified: 5 mm local accuracy (1σ, 500 m² test environment); measured (Marsmann, HafenCity University Hamburg, ISPRS Archives 2025, with control points and a Z+F IMAGER 5016 reference): max spatial-distance deviations −11.7 mm / +7.2 mm (18.9 mm span) | No — 5 mm 1σ | Context/coarse model only |

**Interpretation.** Only two classes combine motion tolerance with 3 mm-class accuracy: snapshot structured light and line profilers. Everything else is either accurate-but-static (Zivid, RTC360) or mobile-but-coarse (RealSense, Ouster, NavVis). The design should therefore pair a snapshot 3D sensor (the surface data) with a lidar/IMU stack (the trajectory backbone).

## 2. Realistic Speed, Acceleration, Exposure and Settle Ranges

### Motion platforms

| Axis | Speed | Acceleration | Source and status |
|---|---|---|---|
| Crane long travel (bridge) | Up to 40 m/min (0.67 m/s) standard; inverter drives up to 80 m/min [demagcranes](https://www.demagcranes.com/sites/default/files/media/documents/StandardCrane.pdf) | 0.15–0.35 m/s² by speed class for inverter-fed Demag travel drives (0.15 at 16–31.5 m/min, 0.20 at 40–63, 0.35 at 160 m/min) [scribd](https://www.scribd.com/document/397253637/Demag) | Specified (Demag Standard Cranes brochure; Demag RS wheel block technical data, third-party copy) |
| Crane cross travel (trolley) | Up to 25–30 m/min (0.42–0.5 m/s) [demagcranes](https://www.demagcranes.com/sites/default/files/media/documents/20855744_110730.pdf) | Same drive-class range; FEM 1.001 low/moderate-speed table: 0.064 m/s² at 0.16 m/s up to 0.22 m/s² at 2.0 m/s (ramp times 2.5–9.1 s) [kupdf](https://kupdf.net/download/fem-1-001-rules-for-the-design-of-hoisting-appliances_59116775dc0d609d41959f0c_pdf) | Specified (Demag); FEM values from an unofficial copy — verify against licensed standard |
| Hoist | Typically 5–12.5 m/min (0.08–0.21 m/s); some hoists to 25 m/min [scribd](https://www.scribd.com/document/345726466/210976355-Demag-SCM-pdf) | Not specified in sources found | Specified (Demag Standard Crane manual) |
| Drive-based sway control limits | ≤4 m/s [industry.siemens.com](https://cache.industry.siemens.com/dl/files/487/109762487/att_968592/v1/SIMOCRANE_Operating_Instructions_Drive-Based_Sway_Control_en_en-US.pdf) | ≤1 m/s² [industry.siemens.com](https://cache.industry.siemens.com/dl/files/487/109762487/att_968592/v1/SIMOCRANE_Operating_Instructions_Drive-Based_Sway_Control_en_en-US.pdf) | Specified limits (Siemens SIMOCRANE Drive-Based Sway Control) |
| Ground AMR (MiR250) | 2.0 m/s max; minimum 9.5 m straight to reach it [ksintralogistics](https://ksintralogistics.com/wp-content/uploads/2024/07/MiR250-Specifications-2.30.pdf) | 0.3 m/s² with payload [ksintralogistics](https://ksintralogistics.com/wp-content/uploads/2024/07/MiR250-Specifications-2.30.pdf) | Specified (MiR250 specifications) |
| AMR position repeatability | Moving to position: ±60 mm (X), ±85 mm (Y), ±4° yaw; docking to VL-marker ±3 mm [spie-automation](https://www.spie-automation.com/wp-content/uploads/MiR250-Specifications-2.96.pdf) | — | Specified (MiR250, controlled conditions) |

### Exposure and acquisition

| Sensor | Exposure / acquisition | Status |
|---|---|---|
| MotionCam-3D (camera mode) | 10 µs per-pixel exposure; 10 ms acquisition (M, S); 20 ms for L in scanner mode [photoneo](https://www.photoneo.com/motioncam-3d-color/) [photoneo](https://www.photoneo.com/products/motioncam-3d-l/) | Specified (Photoneo) |
| MotionCam-3D (scanner mode) | Scanning time from 60 ms [docs.photoneo.com](https://docs.photoneo.com/docs/3d_sensors/1.17/hardware/devices/Datasheets/datasheets.html) | Specified (Photoneo docs) |
| Zivid 2+ | ≥900 µs or ≥1.677 ms per pattern; 15–800 ms acquisition; 25–1500 ms capture [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20L110%20Datasheet.pdf) | Specified (Zivid datasheets) |
| Gocator profilers | 170 Hz to 10 kHz typical; up to 32 kHz scan rate on some models [lmi3d](https://lmi3d.com/wp-content/uploads/2019-12/Brochure_3D_Smart_Sensors_for_Factory_Automation_US_WEB.pdf) [lmi3d](https://lmi3d.com/wp-content/uploads/2026/01/BROCHURE_3D_Smart_Sensors_US_WEB.pdf) | Specified (LMI) |
| Leica RTC360 | <2 min per full-dome setup [leica-geosystems](https://leica-geosystems.com/-/media/files/leicageosystems/products/datasheets/leica-rtc360-ds.ashx) | Specified (Leica) |

### Settle time after a move

| Platform | Physics | Evidence | Working range |
|---|---|---|---|
| Ground AMR | Chassis/mast rocking after braking | No vendor figure found | **Estimate:** 0.3–1.0 s (must be measured) |
| Crane, sensor rigidly on trolley | Girder bending modes | Measured on two overhead cranes ("Dynamic reaction forces of an overhead crane on lifting", journal Transport, Vilnius Tech): 2.5–2.8 Hz structure vibration that "appear[s] and disappear[s] within the period of 7÷8 seconds from the beginning of the lifting process" (measured during hoisting, not after bridge/trolley stops); 2.0–2.2 Hz damping time falls to 4–6 s with a hydraulic damper; FEM model of a crane: first mode 3.28 Hz; box girders often 2–10 Hz (patent background) | **2–8 s** (measured on other cranes; verify on this one) |
| Crane, sensor hung on hoist rope | Pendulum T = 2π√(L/g): 4.5 s at 5 m, 6.3 s at 10 m, 9.0 s at 20 m, 10.0 s at 25 m | Anti-sway settling in published simulations: 2.6–3.5 s (fuzzy LMS), 7.5–14 s (variable rope-length replanning), ~12 s (tuned PID); Siemens demo: 7 m positioning in 32.18 s, 1 mm precision, 0.47 mm residual sway (single demo case) [new.siemens.com](https://assets.new.siemens.com/siemens/assets/api/uuid:29e02289-fcc1-4387-bc4a-e52eedde5f4a/vrtl-b10025-00-7600-simocrane-drivebased-crane-technology.pdf) [link.springer.com](https://link.springer.com/article/10.1007/s40313-026-01329-y) [mdpi](https://www.mdpi.com/2079-9292/15/24/5847) [ucsiuniversity](https://www.ucsiuniversity.edu.my/sites/default/files/jsebe_vol2_p06.pdf) | **5–15 s** (estimate from simulation and vendor demo) |

**Interpretation.** Crane settle time is 5–15× the AMR's, and it is the reason the early model found stop time dominant. A sensor head hung on the rope is the worst case; a rigid mount on the trolley removes the pendulum but not the girder modes.

## 3. Equations

**Stop-and-go scan time (per platform):**

T_stop = N_views × (t_move + t_settle + t_capture) + T_transit

with point-to-point move time on a trapezoidal profile:

- t_move = d/v + v/a if d ≥ v²/a
- t_move = 2√(d/a) if d < v²/a (triangular profile; short steps never reach full speed)

**Continuous scan time (per platform):**

T_cont = L_path / v + N_turns × t_turn + N_segments × (v/a + t_shape) + T_transit

where t_shape is the extra sway-shaping time per stop (a zero-vibration input shaper adds about half a pendulum period, T/2), and data recorded during v/a ramps and t_shape is discarded.

**Coverage rate (sets L_path):** area rate = v × w_swath, where w_swath = (number of sensors across track) × (footprint width) × (1 − overlap).

**Motion blur (in pixels):** b = v × t_exp / GSD (GSD = ground sample distance on the surface). [motioncontrolsrobotics](https://motioncontrolsrobotics.com/resources/tech-talk-articles/snap-in-motion-for-speedy-pick-and-place/) For metric blur: b_mm = v × t_exp.

**Rolling-shutter or sequential-acquisition skew:** s = v × t_readout (or v × t_acquisition for any sensor whose pixels are not sampled simultaneously). Exposure time does not change rolling-shutter skew; readout time does. [wevolver](https://www.wevolver.com/article/global-shutter-vs-rolling-shutter-how-cmos-image-sensors-handle-motion)

**Lidar intra-sweep distortion (undeskewed):** δ ≈ v × T_sweep + ω × R × T_sweep. After constant-velocity deskewing, residual ≈ |Δv| × T_sweep + |Δω| × R × T_sweep, where Δv, Δω are velocity-model errors (zero only if motion is truly constant).

**Pose error from timestamp offset Δt:** e_t = v × Δt (translation) and e_ω = ω × R × Δt (rotation lever arm at range R).

**Line-profile spacing:** Δy = v / f_scan (time trigger) or encoder resolution × ticks per trigger (encoder trigger).

**Pendulum period and settle:** T = 2π√(L/g); exponential settle time t_s ≈ ln(A0/A_tol) / (ζ ω_n) for damping ratio ζ.

### Worked numbers (estimates from the equations)

| Case | Value | Result | vs. 3 mm |
|---|---|---|---|
| Blur, MotionCam pixel exposure 10 µs, v = 0.5 m/s | 0.5 m/s × 10 µs | 0.005 mm | Negligible |
| Frame skew if not time-corrected, 10 ms acquisition, v = 0.5 m/s | 0.5 × 0.010 | 5 mm | **Fails unless corrected — confirm with vendor** |
| Same at v = 0.2 m/s | 0.2 × 0.010 | 2 mm | Marginal |
| Zivid acquisition 100 ms at 0.1 m/s | 0.1 × 0.1 | 10 mm and pattern decoding breaks | Fails → stop-and-go |
| Rolling shutter 10 ms readout at 0.2 m/s | 0.2 × 0.010 | 2 mm | Marginal; use global shutter |
| Timestamp error 10 ms (NTP-class), v = 0.5 m/s | 0.5 × 0.010 | 5 mm | Fails |
| Timestamp error 1 ms (software sync), v = 0.5 m/s | 0.5 × 0.001 | 0.5 mm | Acceptable but uses 1/6 of budget |
| Timestamp error 1 µs (hardware PTP), v = 0.5 m/s | 0.5 × 1e-6 | 0.0005 mm | Negligible |
| Angular: ω = 0.1 rad/s, R = 1.5 m, Δt = 1 ms | 0.1 × 1.5 × 0.001 | 0.15 mm | Acceptable |
| Lidar sweep 10 Hz, v = 0.5 m/s, no deskew | 0.5 × 0.1 | 50 mm | Must deskew (lidar is cm-class anyway) |
| Gocator at 800 Hz, v = 0.5 m/s | 0.5/800 | 0.63 mm profile spacing | Good |

**Synchronization takeaway.** PTP with hardware timestamping achieves sub-microsecond synchronization (Kyriakakis et al., RTNS 2018, measured a 138 ns worst-case offset between two FPGA boards communicating through a commercial switch); software PTP is microsecond-class; NTP is "one millisecond to tens of milliseconds" (USPTO patent background). At scanning speeds of 0.2–0.5 m/s, anything at or below 100 µs is negligible against 3 mm, so hardware PTP (or a shared hardware trigger/PPS) is sufficient and NTP is not. Encoder triggering on line profilers makes sample spacing independent of speed, [lmi3d](https://lmi3d.com/wp-content/uploads/2016-08/15159-3.6.5.121_MANUAL_User_Gocator-2000-2300-Series.pdf) but an encoder only measures one axis — sway, yaw and girder vibration still need an IMU or registration.

## 4. Can You Scan at Constant Velocity and Discard Only the Acceleration Phases?

Yes, and this is the right default. The physics supports it on both platforms:

- **Lidar deskewing already assumes it.** KISS-ICP uses a constant-velocity model for deskewing and reports it performs "on par" with IMU-based compensation (0.49% relative translational error on raw KITTI); its authors note that within one sweep the deviations from constant velocity "are fairly small", while Deschênes et al.'s Stretch-ICP study (Norlab, Université Laval, 2026) found KISS-ICP diverged in all 32 runs of the TIGS tumbling-rig dataset (up to 18.6 rad/s), where the constant-velocity assumption was violated. FAST-LIO2 removes the constant-velocity assumption by back-propagating IMU data to compensate every point's motion. [arxiv](https://arxiv.org/pdf/2107.06829)
- **A pendulum at constant trolley velocity does not swing.** Sway is excited only during acceleration and deceleration; [image-ppubs.uspto.gov](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11987475) if ramps are input-shaped so residual sway is near zero at the end of the ramp, the steady-velocity segment is usable. The Siemens SIMOCRANE demo case reports 0.47 mm residual sway after a shaped 7 m move (vendor demo, not a guarantee). [new.siemens.com](https://assets.new.siemens.com/siemens/assets/api/uuid:29e02289-fcc1-4387-bc4a-e52eedde5f4a/vrtl-b10025-00-7600-simocrane-drivebased-crane-technology.pdf)
- **Discard rule (proposed):** keep frames only when |a| < 0.02 m/s², |ω| below a threshold set from the angular-lever-arm equation, and the head IMU shows sway/vibration amplitude below 0.5 mm. Everything else is overhead in T_cont.

The cost of discarding ramps is small: at 0.5 m/s and 0.3 m/s² (MiR250), each ramp is 1.7 s and 0.42 m; [howtorobot](https://howtorobot.com/sites/default/files/2021-02/MiR250%20_%20Mobile%20Industrial%20Robots.pdf) at 0.5 m/s and 0.2 m/s² on the crane, each ramp is 2.5 s and 0.63 m. Plan path segments so ramps happen off the object (overshoot past edges).

## 5. Trajectory Shapes and Multi-Robot Division

| Pattern | Stops/turns | Best use | Comment |
|---|---|---|---|
| Continuous lawnmower (boustrophedon) with overshoot turns | 1 turn per row | Crane over the top surface | Align rows with the bridge (long-travel) axis: it has the higher speed (up to 0.67 m/s) and long runs |
| Perimeter / orbit (offset contour) | Only at corners | Ground robots on side walls; crane on upper side bands | Constant standoff keeps sensors in their sweet spot; round corners with continuous-curvature arcs |
| Spiral (stacked contours with hoist step) | One hoist step per lap | Crane on tall sides | Hoist is slow (≤0.21 m/s) but steps are short |
| Raster with stops | Every view | Zivid/RTC360 only | Slowest; use only where continuous fails |

**Multi-robot division.** Give each ground robot a contiguous arc of the perimeter (equal-length arcs plus 1–2 m overlap with neighbours for registration tie-ins), all robots moving in the same direction, so nobody reverses or brakes mid-arc. DARP divides an area into equal regions per robot and is designed for "non-backtracking" coverage with paths that "reduce the number of unnecessary turns"; an improved-DARP study (arXiv:2304.09741, 2023) notes that DARP's area division "increases the number of turns of the robot and thus increases the coverage time", so prefer contour-aligned strips over grid cells. Keep the crane on the top and upper sides and the ground fleet below its reach so they never share airspace.

**Open-source tools.**
- **Fields2Cover** (Mier et al., IEEE RA-L 2023): swath generation, boustrophedon/snake route order, Dubins and Reeds-Shepp turns, and continuous-curvature variants. [arxiv](https://arxiv.org/pdf/2501.10636) [arxiv](https://arxiv.org/pdf/2609.01384) [sciencedirect](https://www.sciencedirect.com/science/article/pii/S2772375525003880) [scispace](https://scispace.com/pdf/fields2cover-an-open-source-coverage-path-planning-library-1otcwctw.pdf)
- **Nav2 opennav_coverage**: a Nav2 task server wrapping Fields2Cover, with parameters for minimum turning radius and maximum curvature change, plus a row-coverage server. [navigation.ros.org](https://navigation.ros.org/configuration/packages/configuring-coverage-server.html)
- **DARP** (Kapoutsis et al.) and its optimized mCPP implementations for multi-robot area division. [github](https://github.com/savvas-ap/mCPP-optimized-DARP) [core](https://core.ac.uk/outputs/211816580/)
- **KISS-ICP, FAST-LIO2, LIO-SAM** for deskewing and trajectory; continuous-time ICP (CT-ICP) for elastic intra-scan trajectories. [alphaxiv](https://www.alphaxiv.org/overview/2209.15397v2) [arxiv](https://arxiv.org/pdf/2209.15397v1)

## 6. Small / Medium / Large Layout Time Estimates

**All numbers in this section are estimates built from the equations above, not measurements.**

### Assumptions

- Object modelled as a box; floor face excluded. Small 20 × 15 × 6 m, Medium 40 × 30 × 10 m, Large 60 × 50 × 20 m (all fit the 80 × 72 × 31 m hangar).
- Sensor budget (20): 5 ground robots × 3 snapshot sensors stacked vertically (covering a 0–3 m band in one lap) + 5 sensors on a rigid crane head (4 m effective swath on top surfaces, 3 m band on side passes).
- Effective footprint per frame ≈ 0.9 × 0.65 m after 30% overlap (from MotionCam-3D M+ field of view of 1317 × 951 mm at far range, as listed by a reseller). [oem](https://www.oem.co.uk/products/machine-vision/3d-cameras/structured-light-3d-scanners-_-C393772/photoneo-motioncam-3d-_-P1901683)
- Continuous: ground 0.5 m/s; crane 0.5 m/s; 25 s per crane turn/corner (decel + lateral shift + shaped accel); ramps discarded.
- Stop-and-go: capture 0.5 s; ground step 0.65 m at 0.3 m/s² (t_move 2.9 s) + 1.0 s settle → 4.4 s per stop; crane step 0.65 m at 0.2 m/s² (t_move 3.6 s) + 5 s settle → 9.1 s per stop.
- A complexity factor of 1.3 for occlusions, re-scans and repositioning is applied to the crane totals. Ground robots run in parallel with the crane, so the job time is the crane time.

### Results

| Layout | Crane workload (top + sides above 3 m) | Crane continuous (raw → ×1.3) | Crane stop-and-go (raw → ×1.3) | Ground band 0–3 m (5 robots) | vs. 48 min | vs. 30 min |
|---|---|---|---|---|---|---|
| Small 20×15×6 | 300 m² top + 210 m² sides | ~8.5 min → **~11 min** | ~34 min → **~44 min** | ~1 min continuous / ~2 min stop-and-go | Both pass; continuous has 4× margin | Continuous only |
| Medium 40×30×10 | 1,200 m² top + 980 m² sides | ~33 min → **~43 min** | ~148 min → **~190 min** | ~2 min / ~4 min | Continuous only, small margin | Neither |
| Large 60×50×20 | 3,000 m² top + 3,740 m² sides | ~86 min → **~110 min** | ~7.5 h → **~10 h** | ~3 min / ~6 min | Neither | Neither |

**What the numbers mean.**
- Continuous scanning improves crane throughput from ~0.29 m²/s (stop-and-go) to ~2 m²/s (continuous), about 7× before turn overhead and 4–5× after it.
- The ground fleet is idle most of the time. Reallocating sensors to the crane helps more than faster AMRs: with 4 robots × 3 sensors and 8 crane sensors (7 m top swath, 6 m side band), the Large crane time drops to ~45 min raw (~59 min with the ×1.3 factor) — still above 48 minutes.
- Hitting 30 minutes on Medium, or 48 minutes on Large, needs a second elevated platform (e.g., mast lifts on AMRs covering up to 6–8 m), wider crane swaths, or faster bridge-axis rows (0.67 m/s), not faster ground robots. That matches the early model: footprint and stops dominate; ground and crane speed matter less.

## 7. Recommended Scan Modes

**Crane: continuous constant-velocity scanning, rigid head, shaped ramps.**
- Mount the sensor head rigidly on the trolley (telescoping mast or guided frame), not on the hoist rope. If a rope is unavoidable, use input-shaped ramps and an IMU on the head, and drop data until residual sway is below 0.5 mm.
- Run top surfaces as bridge-axis lawnmower rows with overshoot turns off the object, and upper sides as perimeter laps with hoist steps between laps.
- Sensors: snapshot structured light in camera mode; optionally a Gocator-class line profiler on long straight passes (encoder-triggered, plus IMU for the axes the encoder cannot see).
- Speed: start at 0.2–0.3 m/s until the frame-skew question is answered, then step up to 0.5 m/s.

**Ground robots: continuous perimeter laps at 0.2–0.5 m/s.**
- They are not the bottleneck, so trade speed for quality: run slower, add a second lap at a different height/angle for occlusions, and keep constant standoff.
- Use hardware PTP across all sensors, lidar + IMU (FAST-LIO2-class) for the trajectory backbone, and snapshot-to-snapshot registration for final poses.

**Keep stop-and-go only for:** reference capture (RTC360-class setups at ≤10 m range), Zivid-class sensors on features needing sub-0.3 mm detail, and any region where continuous scans fail the 3 mm score.

## 8. Proposed Experiment

**Goal:** measure 3 mm coverage score and time per m² versus speed, sync quality and mode, on one platform of each type.

1. **Target:** a 6 × 3 m mock-up wall with mixed geometry (planes, 50 mm steps, cylinders, dark and shiny patches) plus coded targets. Reference cloud from an RTC360 at ≤5 m range or photogrammetry; the reference must be clearly better than 3 mm.
2. **Factors:**
   - Speed: 0 (stop-and-go), 0.1, 0.2, 0.35, 0.5, 1.0 m/s
   - Sync: hardware PTP, software timestamps, and deliberately injected offsets of 1, 5 and 10 ms
   - Pose source: odometry only, lidar-inertial (FAST-LIO2), and lidar-inertial plus snapshot-to-snapshot ICP
   - Platform: AMR, and a crane trolley with rigid and rope-hung heads
3. **Measurements:** cloud-to-reference distance (median, 95th percentile), 3 mm coverage score, fraction of frames discarded by the acceleration/sway filter, settle time (IMU on head, time to <0.5 mm amplitude after a stop), and wall-clock time per m².
4. **Analysis:** fit measured error to the model e² = (v·Δt)² + (v·t_skew)² + e_sensor² + e_registration², and solve for the frame-skew term. If e_skew ≈ v × 10 ms, MotionCam frames are not internally time-corrected, and continuous speed must be capped accordingly.
5. **Simulated variant:** replay the same factors in Gazebo or Isaac Sim with a sensor model that time-stamps each pixel/point individually, then validate on 2–3 real runs only.
6. **Decision rule:** adopt continuous mode at the highest speed whose 95th-percentile error stays below 3 mm and whose coverage score matches stop-and-go within 1 percentage point.

## 9. Failure Modes and Claims Needing Vendor Confirmation

### Failure modes

- **Intra-frame time skew** in snapshot sensors that sample pixels over a 10–20 ms window — up to v × t_acq of distortion if uncorrected.
- **Sequential structured light used while moving** — pattern decoding breaks and points are missing or wrong.
- **Pendulum sway on a rope-hung head** — 4.5–10 s periods at 5–25 m rope length, excited by every ramp and by air currents.
- **Girder vibration at 2–3 Hz** when the bridge starts, stops or the hoist moves; measured decay of 4–8 s. [files01.core.ac.uk](https://files01.core.ac.uk/download/pdf/323313165.pdf) [journals.vilniustech.lt](https://journals.vilniustech.lt/index.php/Transport/article/download/5625/4884/12612)
- **Clock drift or a lost PTP grandmaster** — silently converts to v × Δt pose error (5 mm at 10 ms and 0.5 m/s).
- **Registration drift on featureless surfaces** (large flat panels) — continuous frames slide along planes; mitigate with targets or texture projection.
- **Constant-velocity deskew under jerky motion** — KISS-ICP-style deskew diverges under aggressive motion; use IMU-aided deskewing. [onlinelibrary.wiley.com](https://advanced.onlinelibrary.wiley.com/doi/10.1002/aisy.202200459) [norlab.ulaval.ca](https://norlab.ulaval.ca/pdf/Deschenes2026.pdf)
- **AMR localization error** (±60/±85 mm, ±4°) — unusable as a final pose without registration. [mobile-industrial-robots](https://mobile-industrial-robots.com/products/robots/mir250/specifications)
- **Ambient light, shiny or black surfaces** reducing snapshot-sensor fill rate, lowering the coverage score even when geometry is correct.
- **Multi-sensor interference** between projectors pointing at the same surface; Photoneo says blue and red laser units can run together, but same-colour units need scheduling. [photoneo](https://www.photoneo.com/photoneo-launches-motioncam-3d-color-blue/)
- **Data throughput**: 20 sensors at 10–20 fps can exceed network/storage budgets; reduce frame rate to what overlap requires.

### Claims requiring vendor confirmation

| Claim | Vendor | Why it matters |
|---|---|---|
| Whether MotionCam-3D camera-mode points are time-corrected within the 10 ms acquisition window, and what accuracy holds at 0.5–1 m/s sensor (not object) motion | Photoneo | Determines the safe continuous speed |
| MotionCam-3D accuracy in camera mode at the far end of range (M+/L) and the L model's acquisition time (20 ms on Photoneo's page vs 10 ms at a reseller) [photoneo](https://www.photoneo.com/products/motioncam-3d-l/) [sodavision](https://www.sodavision.com/product/photoneo-motioncam-3d-l/) | Photoneo | Footprint vs accuracy trade-off |
| PTP/hardware-trigger support and timestamp latency of each 3D camera | Photoneo, Zivid, LMI | Sync budget |
| Gocator encoder input when the encoder is on a crane wheel or rail tape | LMI | Profile spacing and slip |
| Bridge/trolley acceleration settings, S-curve support and anti-sway residual on this specific crane | Crane OEM (Demag, Konecranes, ABUS) | Ramp length and settle time; the Konecranes ±10 mm and Siemens 0.47 mm figures are from specialised cranes or single demos [konecranes](https://www.konecranes.com/en-sg/industries/automotive/proven-automotive-lifting-equipment/die-gripper-cranes-for-automotive-industry) [new.siemens.com](https://assets.new.siemens.com/siemens/assets/api/uuid:29e02289-fcc1-4387-bc4a-e52eedde5f4a/vrtl-b10025-00-7600-simocrane-drivebased-crane-technology.pdf) |
| Girder natural frequencies and damping of this crane | Crane OEM or on-site measurement | Rigid-head settle time |
| FEM 1.001 and CMAA 70 acceleration tables | Licensed standards | Values here came from unofficial copies |
| AMR behaviour at constant low speed near obstacles (safety-field slowdowns) | MiR or chosen AMR vendor | Unplanned stops break continuous passes |

## Caveats

- Layout times are model estimates; the 1.3 complexity factor, the 25 s turn cost and the 0.5 s capture time are assumptions, not measurements.
- The AMR settle time (0.3–1.0 s) has no vendor source and must be measured.
- Crane settle data come from other cranes (measured vibrations, simulations, one Siemens demo); this crane's girder and sway behaviour must be measured.
- The FEM 1.001 and Demag RS acceleration tables were read from third-party copies; the CMAA 70 values could not be retrieved.
- "3 mm surface-coverage score" was interpreted as "fraction of reference surface within 3 mm of the scan"; if it is a point-density criterion instead, frame rate and overlap rather than accuracy become the binding limits.