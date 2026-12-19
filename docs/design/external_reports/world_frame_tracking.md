# Millimetre-Level World-Frame Registration in an 80 × 72 × 31 m Hangar: Method Comparison and Three Architectures

Laser trackers are the only method we found that can credibly hold p95 ≤ 2 mm world-frame error over 30–60 m lines of sight while moving sensors are tracked. That holds only if three conditions are met. First, tracker-to-target lines are kept to about 30 m or less. Second, scanner stand-off is kept short (about 2–5 m), because 6DoF orientation error is multiplied by that lever arm. Third, refraction and thermal drift are actively managed. Offline photogrammetry (V-STARS-class) and a tracker-bundled reference network are the best way to set up the world frame itself. Every other method is either centimetre-class or unproven at this scale, so it can only help with initialisation, safety or local refinement. That covers UWB/ultrasound, visual/lidar SLAM, AprilTag/ArUco networks, ICP to hangar geometry and motion capture. iGPS sits in between: sub-millimetre static performance has been shown, but it is millimetre-class when moving and its orientation is weak.

## TL;DR
- **Only laser-tracker-referenced registration fits the 2 mm p95 budget.** Use AT960/Vantage/Radian-class trackers on a tracker-bundled network of drift nests, with lines of sight of about 30 m or less. UWB (10–50 cm), SLAM (0.9–17.8 cm RMSE for the top Hilti 2022 teams) and AprilTags (~1 cm at 10 m) miss by one to two orders of magnitude.
- **Orientation, not position, is the binding constraint.** A 0.01° vendor-typical 6DoF orientation error becomes 0.35 mm of surface error at 2 m stand-off but 5.2 mm at 30 m. Scanners must therefore work close to the surface, or the pose must be constrained by wide-baseline multi-reflector targets or scanned reference spheres. One secondary citation of an independent Bath study gives 0.03° for the T-Mac, which would break the budget even at 2 m.
- **Three architectures.**
  - Lowest cost: 2 leapfrogging trackers in stop-and-go, with 3-SMR poses on each platform. Estimated $0.2–0.35M for metrology hardware.
  - Lowest risk: 4 trackers, a photogrammetry-plus-tracker reference network and stop-and-scan. Estimated $0.5–1.0M.
  - Fastest: 7 trackers with continuous 1 kHz 6DoF tracking of every moving sensor. Estimated $1.0–2.0M.
  - All three fit within 20 perception sensors, and all should be validated on site against the ISO 10360-10 / ASME B89.4.19 interim tests.

## Key Findings

1. **Vendor specs vs independent evidence differ sharply in scale.**
   - Tracker MPEs are certified to ASME B89.4.19 / ISO 10360-10 using reflectors at up to 60 m. These specs are standard-traceable and NIST has independently tested trackers against them. [tsapps.nist.gov](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=936157) [nist](https://www.nist.gov/publications/laser-tracker-interim-testing-asme-b89419-2021-and-iso-10360-102021-standards)
   - Photogrammetry, iGPS and motion capture rely mainly on vendor claims or small-volume studies.
   - UWB, ultrasound, SLAM and fiducials have plenty of independent evidence, and all of it is centimetre-class.
2. **The hangar volume (~178,560 m³) is more than 1,000 times larger than the biggest independently mapped motion-capture volume we found (135 m³).** Nobody has demonstrated MoCap accuracy at this scale. Plastropoulos, Avdelidis & Zolotas (Cranfield; Aeronautical Journal, Dec 2025), who benchmarked MoCap, UWB and ceiling cameras for a 40 × 50 m hangar bay, state plainly that "few papers rigorously evaluate their use in truly large-scale or industrially challenging environments."
3. **A laser tracker follows one target at a time.** Continuous tracking of 1 crane head plus 6 robots therefore needs about 7 trackers. Otherwise the system must time-share trackers in stop-and-go mode. This one fact drives the cost-versus-scan-time trade-off.
4. **Environmental effects are millimetre-scale at this size and must be in the budget.** By our first-order estimate, air refraction from vertical temperature gradients displaces a horizontal 60 m sight line by about 0.5–1.7 mm. Thermal expansion of an 80 m steel or concrete structure is about 0.8–1 mm per kelvin. Both are comparable to the whole 2 mm budget.

## Details: Method-by-Method Comparison

### Accuracy summary at 10 / 30 / 60 m

| Method | 10 m | 30 m | 60 m | Basis |
|---|---|---|---|---|
| Leica AT960 (reflector, MPE 15 µm + 6 µm/m) | 0.075 mm | 0.195 mm | 0.375 mm | Vendor MPE per ASME B89.4.19/ISO 10360-10; "typical results are half of MPE" [naic.nrao.edu](https://naic.nrao.edu/arecibo/phil/hardware/lasertracker/Hexagon_MI_AT960_Brochure_EN.pdf.pdf) |
| FARO Vantage (angular MPE 20 µm + 5 µm/m) | 0.070 mm | 0.170 mm | 0.320 mm | Vendor MPE; 80 m range needs 10–35 °C [3dscannertech](https://3dscannertech.com/files/faro-vantage-laser-tracker-brochure.pdf) |
| API Radian (volumetric MPE 10 µm + 5 µm/m, IFM model) | 0.060 mm | 0.160 mm | 0.310 mm | Vendor MPE; "variation in air temperature is not included" [or3d](https://www.or3d.co.uk/wp-content/uploads/2024/07/API_Radian_Laser_Tracker_Brochure_EN_230405.pdf) [pdf.directindustry.com](https://pdf.directindustry.com/pdf/api-metrology/radian-3d-laser-tracker-series/4606497-1100942.html) |
| Leica TS60 robotic total station (0.5″, 0.6 mm + 1 ppm) | ~0.61 mm (distance-dominated) | ~0.63 mm | ~0.66 mm | Vendor 1σ-type spec; lateral angle term 0.024/0.073/0.145 mm (our arithmetic) [leica-geosystems](https://leica-geosystems.com/products/total-stations/robotic-total-stations/leica-nova-ts60) |
| V-STARS photogrammetry (M-mode 9 µm + 9 µm/m; S-mode 4.5 + 4.5) | 0.10 / 0.05 mm | 0.28 / 0.14 mm | 0.55 / 0.27 mm | Vendor; the scaling is by object size, not camera distance [geoworks](https://www.geoworks.co.th/products/photogrammetry-systems/single-camera/) |
| iGPS (now 7D Kinematic) | 0.15 mm static (vendor) | ~1 mm 95% (independent, 10×10 m) | ~2 mm 95% (independent, production hall) | See iGPS section [espace.etsmtl.ca](https://espace.etsmtl.ca/id/eprint/3878/1/Babin_William_M%C3%A9moire%20%28ID%201568353%29.pdf) [muelaner](https://www.muelaner.com/measurement/igps/) [researchgate](https://www.researchgate.net/publication/238068443_EXPERIMENTAL_DEPLOYMENT_OF_THE_INDOOR_GPS_LARGE_VOLUME_METROLOGY_SYSTEM_IN_A_LARGE_SCALE_PRODUCTION_FACILITY) |
| Motion capture (Vicon/OptiTrack/Qualisys) | ~0.15–0.2 mm in lab volumes | No evidence | No evidence | Independent, but only up to 135 m³ [spine.osu.edu](https://spine.osu.edu/sites/default/files/uploads/Publications/2017/journalofbiomechanics_58_2017_237-240_2017.pdf) [doi](https://doi.org/10.3390/s17071591) |
| AprilTag/ArUco (camera) | ~10 mm, 1° (90 mm tag, 12 mm lens) | No evidence | No evidence | Independent 2026 study [sciencedirect](https://www.sciencedirect.com/science/article/abs/pii/S0031320326006485) |
| UWB (Pozyx, Nooploop, Zebra) | 10–50 cm | 10–50 cm | 10–50 cm | Vendor 10–30 cm; independent 15–50 cm [ceur-ws](https://ceur-ws.org/Vol-2498/short30.pdf) [pozyx](https://www.pozyx.io/technology/uwb-technology) |
| Ultrasound (Marvelmind) | ±2 cm (vendor) | ±2 cm claimed in "30m range" demo | Unknown | Vendor only [marvelmind](https://marvelmind.com/video/precise-indoor-positioning-beacon-navigation-demo/) |
| Lidar/visual SLAM | ~1–2 cm best case | Drift-dependent | Drift-dependent | Independent (Hilti challenge) [semanticscholar](https://www.semanticscholar.org/paper/Hilti-Oxford-Dataset:-A-Millimeter-Accurate-for-and-Zhang-Helmberger/af4a61c2a6d3c3baab4daa44dc4fdb92db600225) |
| ICP to hangar geometry | Unknown (no source) | Unknown | Unknown | Limited by as-built model accuracy; see below |

### 1. Laser trackers (Leica/Hexagon AT960, FARO Vantage, API Radian) with 6DoF targets

**Vendor specifications**
- **Leica AT960**
  - Position: U(x,y,z) MPE ±15 µm + 6 µm/m, "using precision Leica 1.5" Red Ring Reflectors up to 60 m distance". Typical results are stated as half the MPE. [pdf.directindustry.com](https://pdf.directindustry.com/pdf/hexagon-manufacturing-intelligence/leica-absolute-tracker-at960-brochure/5623-584803.html)
  - Output: 1,000 points/s. With the Real-Time Feature Pack it delivers timestamped 6DoF data over EtherCAT at up to 1,000 Hz, with timestamp accuracy under 5 µs. [naic.nrao.edu](https://naic.nrao.edu/arecibo/phil/hardware/lasertracker/Hexagon_MI_AT960_Brochure_EN.pdf.pdf) [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960)
  - T-Mac: position 15 µm + 6 µm/m; typical rotation accuracy ±0.01°. [nms-int](https://www.nms-int.com/leicaat960)
  - Measurement volume: up to 160 m diameter in 3D. [echosurveying](https://echosurveying.com/laser-tracker/leica-absolute-tracker-at960)
  - 6DoF range: sources conflict. Hexagon's product page says "From 1.2 to 30 m (6D)". A reseller table lists the T-Mac at a 60 m diameter for the XR model and says "T-Probe, T-Scan and T-Mac measurement at 50 m are within the guaranteed accuracy." [nexus.hexagon.com](https://nexus.hexagon.com/home/product/laser-trackers-at960/) [echosurveying](https://echosurveying.com/laser-tracker/leica-absolute-tracker-at960) Confirm with Hexagon for the exact model.
- **FARO Vantage**
  - Accuracy: MPE 16 µm + 0.8 µm/m; angular MPE 20 µm + 5 µm/m; per ISO 10360-10:2016. [media.faro.com](https://media.faro.com/-/media/Project/FARO/FARO/FARO/Resources/2_TECH-SHEET/FARO-Vantage-Laser-Trackers/TechSheet_Vantage_ENG.pdf?rev=87d764d742b849658d6122d81cee1cbf)
  - Range: up to 80 m "with select targets", 60 m with 1.5 in SMRs. The 80 m range needs 10–35 °C. [3dscannertech](https://3dscannertech.com/files/faro-vantage-laser-tracker-brochure.pdf)
  - Super 6DoF claims a reach of up to 4 m off line of sight. [foxvalleymetrology](https://www.foxvalleymetrology.com/wp-content/uploads/2025/01/faro-vantages6-e6-tech-sheet.pdf) We found no independent orientation figures for it.
- **API Radian**
  - Accuracy: volumetric MPE 15 µm + 5 µm/m (ADM), or 10 µm + 5 µm/m for the ADM/IFM model; IFM 0.5 µm/m. [or3d](https://www.or3d.co.uk/wp-content/uploads/2024/07/API_Radian_Laser_Tracker_Brochure_EN_230405.pdf) [nm3diberica](https://nm3diberica.com/en_GB/blog/news-1/api-radian-laser-tracker-precision-and-innovation-in-industrial-metrology-26)
  - Range and rate: up to 80 m; 1,000 points/s. [or3d](https://www.or3d.co.uk/wp-content/uploads/2024/07/API_Radian_Laser_Tracker_Brochure_EN_230405.pdf)
  - Its 6DoF options are Active Target and SmartTrack. [or3d](https://www.or3d.co.uk/wp-content/uploads/2024/07/API_Radian_Laser_Tracker_Brochure_EN_230405.pdf)
  - API's brochure states that "Variation in air temperature is not included" in its specs. [pdf.directindustry.com](https://pdf.directindustry.com/pdf/api-metrology/radian-3d-laser-tracker-series/4606497-1100942.html)

**Independent evidence**
- **NIST field testing.** NIST IR 8469 (2023) documents interim testing under the revised ASME B89.4.19-2021 and ISO 10360-10:2021. [nist](https://www.nist.gov/publications/laser-tracker-interim-testing-asme-b89419-2021-and-iso-10360-102021-standards) A NIST-JRES study of a commercial tracker found it failed its two-face spec until it had an extended warm-up. [nlm.nih.gov](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11374359/) Warm-up and interim checks are therefore operational requirements, not optional.
- **6DoF orientation.**
  - NIST (Marvel et al., 2012) measured the API Active Target statically at about 2 m. Position repeatability was about 0.002 mm (1σ) and angular repeatability 0.0001–0.0012°. The vendor spec cited was ±3″. [tsapps.nist.gov](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=910646) This is static and short-range only.
  - A University of Bath study (Zheng Wang & Patrick Keogh, "Experimental Evaluation of Leica T-Mac Angular Accuracy", J. CMSC 13(2):28–32, Autumn 2018) evaluated T-Mac angular accuracy against a precision rotary table. We could not retrieve its numbers. A 2024 Robotica paper (42:3019–3043) cites it as "Leica T-Mac, with orientational accuracy of 0.03°", which we could not verify against the original. That figure is three times the vendor's typical ±0.01°, and if it holds it decides which architectures work (see error budgets).
  - We found no independent range-dependent (10–50 m) orientation data for T-Mac, Active Target, SmartTrack or Super 6DoF. Treat long-range 6DoF orientation as **unverified**.
- **Large-scale and aerospace evidence.**
  - A 2025 Sensors study (robot-assisted laser scanning on an AGV plus industrial robot, globally referenced by a multi-station laser-tracker field) verified a maximum error of 0.117 mm over 14 m. [nlm.nih.gov](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12736898/)
  - Hexagon reports (vendor/trade press) that ATS800 trackers mounted on Omron AMRs reach "underneath a fuselage", and that a ~40 m direct-scanning tracker is used for fuselage inspection. [aero-mag](https://www.aero-mag.com/hexagon-laser-technologies-help-manufacturers-automate-high-mix-large-scale-quality-inspection) [engineerlive](https://www.engineerlive.com/content/how-new-metrology-and-digitalisation-technologies-are-redefining-aerospace)
  - Laser trackers are routinely used as ground truth for mobile robots, e.g. tracker-assisted camera-to-robot calibration of the RITA mobile robot (2026). [arxiv](https://arxiv.org/pdf/2609.27006) A University of Strathclyde study used an AT901 plus T-Mac as robot ground truth. [strathprints.strath.ac.uk](https://strathprints.strath.ac.uk/57784/14/Morozov_etal_MFI_2016_Assessing_the_accuracy_of_industrial_robots_through_metrology_for_the_enhancement.pdf)

**Operational characteristics**
- **Orientation over long baselines.** The best figure is the vendor's ±0.01° (≈175 µrad), equal to 0.17 mm per metre of lever arm. You can build your own orientation from 3+ SMRs on the platform: with ~0.1 mm position error and a 1 m baseline, orientation is ≈0.14 mrad (0.008°). That is our estimate, but each SMR can be verified independently.
- **Rate and latency.** 1 kHz, with timestamps under 5 µs (vendor). We found no independent latency figure for 6DoF probes.
- **Line of sight.** A strict optical line is needed to the target. The 6DoF probes have a limited acceptance angle: the AT960 manual lists "6DoF: +55°/-55°". [metrica](https://www.metrica.gr/wp-content/uploads/Leica-AT-AT930-AT960-Man.-1.2.pdf)
- **Drift and calibration.** Warm-up is needed (see NIST-JRES). Run interim tests per ISO 10360-10:2021 / NIST IR 8016/8469. [tsapps.nist.gov](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=936157) [nlm.nih.gov](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11374359/) Use drift nests to check station stability.
- **Dynamic tracking.** Yes, of both the crane head and robots, but **one target per tracker**.
- **Units needed (estimate).** To keep lines ≤30 m around an aircraft-sized occluder, assume about 4–6 station positions for floor coverage and 1–2 for the crane head. This is a geometric estimate: 30 m radii over an 80 × 72 m floor, doubled for occlusion.
- **Price.**
  - New AT960: listed at $74,900 (dotsurveying), $75,000 (echosurveying) and $140,000 (Exact Metrology). [Wikipedia](https://en.wikipedia.org/wiki/Laser_tracker) [exactmetrology](https://www.exactmetrology.com/product-category/laser-scanning/) [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960) [echosurveying](https://echosurveying.com/laser-tracker/leica-absolute-tracker-at960) The configuration behind each listing is unclear.
  - Used AT960 MR + LAS: $29,900. [dotsurveying](https://dotsurveying.com/laser-tracker/used-leica-at960-absolute-laser-tracker)
  - Some web listings at $5,840–$17,000 are implausible and should be treated as unreliable. [karyaaabadi](https://karyaaabadi.com/product/leica-absolute-tracker-at960-laser/) [geomedresolve](https://geomedresolve.com/product/leica-absolute-tracker-at960/) [geomedresolve](https://geomedresolve.com/product/leica-at960-laser-tracker/)
  - T-Mac, the RT Feature Pack, and FARO/API pricing: **unknown**.
- **APIs and ROS.** Vendor SDKs exist; metrology software such as Verisurf integrates the Leica AT960/AT930 SDK, the API SDK and FARO tracker drivers. [verisurf](https://www.verisurf.com/hardware/version/) The RT Feature Pack uses EtherCAT. [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960) We found **no official ROS/ROS 2 driver** for any tracker. A ROS 2 bridge to the SDK or EtherCAT stream must be built.
- **Sensor count.** Each tracker counts as 1 perception sensor. SMRs and 6DoF targets are passive or active targets, not sensors. T-Mac contains cameras/LEDs, so check whether your rule counts it.
- **Failure modes.** The aircraft breaks the beam, so lock is lost and must be re-acquired (PowerLock/ActiveSeek). Glints from polished or painted skins may confuse the camera-based target search; this is plausible but we found no source. Refraction along beams that graze warm aircraft skin or the floor is another risk.

### 2. Robotic total stations (e.g., Leica Nova TS60)
- **Vendor specs.** 0.5″ angular accuracy (ATRplus aiming also 0.5″). Distance 0.6 mm + 1 ppm to a prism, typically 2.4 s per precise measurement. DynamicLock locks onto moving prisms. Prism range runs to 3,500 m. [sccssurvey](https://www.sccssurvey.co.uk/leica-nova-ts60-total-station.html) [amerisurv](https://amerisurv.com/2020/02/19/leica-geosystems-announces-new-most-accurate-total-station/) [rise-geo](https://rise-geo.com/product/leica-nova-ts60-total-station/)
- **Accuracy.** About 0.6–0.7 mm (1σ) at 10–60 m, dominated by distance (our arithmetic from the specs). That is roughly 3–10 times worse than a tracker at 10–30 m. p95 3D comes to about 1.3–1.9 mm, which consumes the whole budget before orientation.
- **Orientation.** Only via multiple prisms. With 2 prisms on a 1 m baseline, ~0.6 mm error gives ≈0.6 mrad (0.035°) — our estimate, unusable at stand-offs over 1 m.
- **Dynamic.** Tracking-mode accuracy and rate are **not verified** in what we retrieved.
- **Other notes.**
  - 360° prisms have direction-dependent centring errors. We did not source a figure, so verify it.
  - A community ROS interface exists (GitHub "leica_ros"); official ROS support is not verified. [github](https://github.com/mcguire-steve/leica_ros)
  - Count: 1 sensor per instrument.
  - Price: not retrieved.
- **Best use.** Establishing and re-checking coarse control. It is not the primary 2 mm tracker.

### 3. Indoor photogrammetry and iGPS-style systems
- **V-STARS (Geodetic Systems).**
  - Relative accuracy is "about 1:200,000", which the vendor illustrates as 0.025 mm on 5 m and 0.1 mm on 10 m. [geodetic](https://www.geodetic.com/v-stars/glossary/) By extension, about 0.4 mm over 80 m (our extrapolation).
  - S-mode (single camera, offline) is 4.5 µm + 4.5 µm/m; M-mode (multi-camera, real-time) is 9 µm + 9 µm/m. Fixed-focus range is 0.5–60 m. [geodetic](https://www.geodetic.com/v-stars/glossary/) [geoworks](https://www.geoworks.co.th/products/photogrammetry-systems/single-camera/)
  - The vendor says it was "fully tested and validated in accordance with the VDI/VDE 2634 standard". [directindustry](https://www.directindustry.com/prod/geodetic-systems-inc/product-4602326-2709694.html)
  - Independent example: a 12 m antenna measured with V-STARS gave about 100 µm rms. [arxiv](https://arxiv.org/pdf/0905.1252)
  - Best use: **static reference-network survey**, combined with tracker distances for scale. It does not track moving sensors at 30–60 m.
  - Counts as 1 sensor (1 offline camera). Price and ROS support: unknown.
- **Hexagon/Aicon MoveInspect XR8.** A dual 8 MP camera bar. A paper citing the manual gives 40 µm accuracy. It is aimed at objects "from one up to several meters", with 6DoF and "Dynamic Referencing". [hexagonmi](https://www.hexagonmi.com/products/white-light-scanner-systems/aicon-moveinspect-xr8) [researchgate](https://www.researchgate.net/figure/3D-diagram-of-the-extendable-rod_fig3_376103961) [expo21xx](https://www.expo21xx.com/news/hexagons-coordinate-measuring-machine/) It is not suited to 30–60 m ranges. Price and ROS support: unknown.
- **Metronor.** We retrieved no specifications or evidence, so it is **unknown**.
- **iGPS.**
  - Nikon sold the iGPS business to 7D Kinematic Metrology (Canada) in 2019 and it is still sold there (G6 transmitter, I6 probe). [qualitydigest](https://www.qualitydigest.com/inside/cmsc-news/7d-kinematic-metrology-acquires-nikon-s-igps-dynamic-tracking-business-042319.html) [7dkmetrology](https://7dkmetrology.com/)
  - Vendor claims: static 0.15 mm; dynamic 0.25 mm at ≤0.5 m/s; angular 0.90 mrad (95%) in a 10 × 20 m space with 8 transmitters. [espace.etsmtl.ca](https://espace.etsmtl.ca/id/eprint/3878/1/Babin_William_M%C3%A9moire%20%28ID%201568353%29.pdf)
  - Independent results:
    - Bath (Muelaner et al., J. Intelligent Manufacturing): about ±1 mm (95%) throughout 10 × 10 × 1.5 m with 4 transmitters; a "highly optimized" iGPS reached 0.25 mm (95%).
    - The paper "Experimental Deployment of the Indoor GPS Large Volume Metrology System in a Large Scale Production Facility" (4-transmitter rectangular setup) estimated "2 mm or better (at 95% confidence level)".
    - Wang et al. (2011): mean error under 1 mm below about 0.1 m/s, rising to about 3–4 mm at 1 m/s (from secondary citations). [pubs.aip.org](https://pubs.aip.org/aip/adv/article/15/11/115208/3371095/A-distance-constrained-adjustment-method-for)
    - Depenthal (KIT): under 0.5 mm at 0.36 m/s; tangential lag of -1.3 mm (-0.6 ms) at about 3 m/s. [gispoint](https://gispoint.de/index.php?eID=dumpFile&t=f&f=12196&token=ac8b3123614b6943e3bb5a93c24a11ffacafb32d) [fig](http://www.fig.net/resources/proceedings/fig_proceedings/fig2010/papers/ts02c/ts02c_depenthal_4587.pdf)
  - Rate and coverage: NIST cites 40 Hz and a typical 1,200 m² volume for 4–8 transmitters. [openaccess.thecvf.com](https://openaccess.thecvf.com/content_cvpr_workshops_2013/W21/papers/Godil_3D_Ground-Truth_Systems_2013_CVPR_paper.pdf) Scaling to this hangar suggests **about 20–40 transmitters** (our estimate).
  - Strength: unlimited receivers can track in parallel. [7dkmetrology](https://7dkmetrology.com/faqs/)
  - Weakness: 0.9 mrad orientation is 0.9 mm per metre of stand-off, which is disqualifying for orientation.
  - Counting: transmitters are emitters, so whether they count toward the sensor cap is ambiguous and needs clarifying. Price and ROS support: unknown.

### 4. Surveyed AprilTag / ArUco / sphere / checkerboard networks
- **Independent evidence.**
  - AprilTag pose error grows with distance. One study found 12–16 mm intrinsic error at 1.5–3 m (orientation 3.4–8.8°), plus a 46 mm calibration offset before alignment, and detection gaps under fast yaw and "specular glare". [arxiv](https://arxiv.org/html/2610.06215) [arxiv](https://arxiv.org/pdf/2610.06215)
  - The best long-range result we found was 10 mm and 1° for a 90 mm tag at about 10 m with a 12 mm lens (2026). [sciencedirect](https://www.sciencedirect.com/science/article/abs/pii/S0031320326006485)
  - A lidar-fiducial thesis reports AprilTag3 errors of 16–34 mm at 2 m and 44–124 mm at 3 m. [arxiv](https://arxiv.org/pdf/2502.03510)
- **Verdict.** Unusable as a 2 mm world-frame reference at 30–60 m.
- **Spheres and tracker-measured targets scanned by the scanner itself** are a different matter. Their world coordinates come from the tracker network, so the error depends on the scanner's sphere-fitting accuracy at short range. We found no source for that here, so **measure it on site**. This is the most useful software complement: it constrains orientation and catches pose errors.
- **ROS.** Fiducial detectors are widely available in ROS (general knowledge; not separately verified here). Counting: targets are passive, so 0 sensors.

### 5. UWB and other indoor positioning
- **Vendor claims.** Pozyx 10–30 cm; Nooploop "up to 10 cm" 3D and up to 200 Hz; Marvelmind (ultrasound) ±2 cm at up to 16 Hz. [pozyx](https://www.pozyx.io/uwb-location-tracking) [nooploop](https://www.nooploop.com/) [marvelmind](https://marvelmind.com/video/indoor-gps-autonomous-robots-2cm-precision-demo/)
- **Independent results.** Politecnico di Torino tests (Di Pietra et al., CEUR-WS Vol-2498) found Pozyx "better than 50 cm" in the harshest conditions and 15 cm at best (RMSE 10 cm). A multi-robot Nooploop study reached 40–50 cm and confirmed a steady 50 Hz and an out-of-the-box ROS driver. The Cranfield hangar study flags multipath in metal-rich hangars. [arxiv](https://arxiv.org/pdf/2509.20229)
- **Orientation.** Negligible at robot-scale baselines.
- **Verdict.** Two orders of magnitude too coarse. Use it only for coarse initialisation, fleet safety and recovery after a tracker loses lock.
- **Other notes.** Zebra: specs not retrieved. Airbus's "Hangar of the Future" chose UWB for its cost/accuracy balance, but for asset tracking, not metrology. [arxiv](https://arxiv.org/pdf/2509.20229) Counting: anchors and tags arguably are not perception sensors; clarify.

### 6. Visual SLAM and lidar SLAM
- **Independent evidence.** In the Hilti-Oxford benchmark (Zhang et al., IEEE RA-L 2023; 42 submissions to the 2022 challenge), with millimetre-accurate sparse ground truth, "the top three teams could achieve an accuracy of 2 cm or better for some sequences" and performance "dropped off in more difficult sequences"; the top three teams' RMSE ATE ranged from 0.9 cm up to 17.8 cm on hard sequences. Its scoring gives full marks for errors under 1 cm. [arxiv](https://arxiv.org/pdf/2403.02280)
- **Limitations.** Drift grows with trajectory length. Large specular, featureless aircraft skins and moving occluders degrade both modalities.
- **Verdict.** Useful for local odometry and overlap seeding. **Not** a world-frame mm solution. It is ROS-native.

### 7. ICP registration to known hangar geometry
- **What limits it.** We found no published accuracy figure for this. The limit is the reference model. Building as-built tolerances are not mm-grade. An 80 m structure moves by about 0.8–1 mm per kelvin (our estimate from typical expansion coefficients of 10–12 µm/m/K for steel and concrete). Walls and the roof are mostly far from the scan targets, and the aircraft occludes them.
- **Verdict.** Use it only as a consistency check, or to refine scans against **tracker-surveyed** features (spheres and planes measured by the tracker). It cannot be the primary reference.

### 8. Fixed cameras tracking targets on moving sensors (outside-in, including Vicon/OptiTrack/Qualisys)
- **Independent evidence.**
  - Vicon showed 25 µm worst-case static accuracy in a small volume. [doi](https://doi.org/10.3390/s17071591)
  - OptiTrack with 42 Prime 41 cameras covering 135 m³ (10.4 × 6.5 × 2 m) kept 97% of the capture area below 200 µm error, and 91% with only 21 cameras (Aurand, Dufour & Marras, J. Biomech. 2017); no location had a mean error exceeding 1 mm.
  - The Cranfield review cites about 0.15 mm static and under 2 mm dynamic in controlled settings, and stresses that these "stem from experiments not explicitly conducted in large-scale industrial settings". [arxiv](https://arxiv.org/pdf/2509.20229) It lists MoCap's limits as "very expensive", "needs clear line-of-sight to ≥ 2 cameras per marker", and calibration/occlusion that is "challenging in hangars". [arxiv](https://arxiv.org/pdf/2509.20229)
- **Scaling estimate.** A 4,000-pixel camera with a 60° view at 40 m sees a ~46 m footprint, so each pixel is about 11.5 mm. Reaching ≤0.5 mm per ray needs about 1/25-pixel centroiding of large markers. With aircraft-scale occlusion and ≥2–3 views per marker, coverage would plausibly need **more than 20 cameras**, which on its own exceeds the sensor cap.
- **Verdict.** Not recommended here. ROS integration is routine (Cranfield). [arxiv](https://arxiv.org/pdf/2509.20229)

### 9. Sensor-mounted retroreflectors, LEDs and active targets
These are targets that work with the methods above: SMRs for trackers, T-Mac/Active Target LEDs, iGPS receivers, retro dots for photogrammetry.
- **Recommendation.** Fit every platform with **3–4 SMR nests on a rigid frame with ≥0.8–1 m baseline**, plus a 6DoF target where continuous tracking is needed. Wide-baseline SMRs give verifiable orientation and redundancy if the 6DoF target's orientation proves worse than spec.
- **Counting.** Passive targets count as 0 sensors. Active LED 6DoF targets may count depending on your rules.

### Environmental effects and standards
- **Refraction.**
  - INRIM calls the vertical temperature gradient "the main error source in triangulation measurements when using laser trackers". For 10⁻⁷ distance accuracy, air temperature must be known to about 0.1 °C. [nlm.nih.gov](https://pmc.ncbi.nlm.nih.gov/articles/PMC9921958/)
  - A Zaragoza thesis quotes about 50 µm of error for a 1 °C/m gradient over its test path. [zaguan.unizar.es](https://zaguan.unizar.es/record/99373/files/TESIS-2021-053.pdf)
  - Our first-order estimate for a horizontal sight line, using dn/dT ≈ −0.95 ppm/K: lateral displacement ≈ ½·(0.95×10⁻⁶·G)·L².
    - At G = 0.3 K/m: 0.13 mm at 30 m and 0.51 mm at 60 m.
    - At G = 1 K/m: 0.43 mm and 1.7 mm.
  - Steep (near-vertical) lines from trackers to the crane head suffer much less sideways bending from vertical stratification. A 31 m-high hangar is likely to stratify; measure it, as the gradient values are assumptions.
- **Distance.** Roughly 1 ppm/K. A 1 K error over 60 m is ≈60 µm — minor.
- **Structure.**
  - The floor-anchored reference network expands by about 0.8 mm per kelvin over 80 m (estimate).
  - Re-bundle the network or apply a temperature-normalised scale each session. Monitor drift nests at least hourly (assumption).
  - Floor loading by aircraft and jacks may move local nests. Place nests away from load paths.
- **Crane.**
  - Deflection doesn't matter if the head itself is tracked.
  - What matters is vibration above the tracking bandwidth and any compliance between the 6DoF target and the scanner. Rigidly co-mount them and use synchronised timestamps: at 0.2 m/s, 1 ms of skew equals 0.2 mm.
- **Standards.**
  - ISO 10360-10:2021 and ASME B89.4.19-2021 (trackers, including the new interim test; NIST IR 8469). [tsapps.nist.gov](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=936157)
  - VDI/VDE 2634 (optical 3D systems; V-STARS claims conformance). [directindustry](https://www.directindustry.com/prod/geodetic-systems-inc/product-4602326-2709694.html)
  - VDI/VDE 2617-10. [brunson](http://www.brunson.us/media/assets/product/documents/pdf-Manual-KinAiry.pdf)
  - Total stations are conventionally tested to ISO 17123 (not separately verified here).

## Architectures and Error Budgets

**How the budgets work.** Each term below is a standard-uncertainty-like 1σ (vendor MPE ≈ 2σ, consistent with Leica's "typical = half MPE"). Terms are combined by RSS. We take p95 ≈ 2.8 × the combined value, a conservative 3D factor. "Surface" means the world-frame error of a scanned point at the stated stand-off. The 3 mm coverage check is sqrt(registration_p95² + scanner_p95²) ≤ 3 mm. All terms marked (est.) are engineering assumptions to be replaced by on-site measurements.

### Architecture 1: Lowest-cost credible option
**Design.**
- 2 laser trackers (3D-only or 6DoF-capable; used units are possible) leapfrog over a permanent network of 12–20 floor and wall drift nests. The network is bundled from multiple tracker stations.
- Every robot and the crane head carries a rigid 3-SMR frame with a 0.8 m baseline.
- Workflow is stop-and-go: a platform parks, the tracker measures its 3 SMRs, then the scanner captures. Tracker lines are kept ≤30 m by relocating stations.
- Tracker-measured reference spheres near the aircraft check the scans.

**Error budget at 30 m range, 2 m stand-off.**

| Term | 1σ (mm) | Basis |
|---|---|---|
| Reference network / station transform | 0.10 | est., multi-station bundle |
| SMR position at 30 m | 0.10 | Vendor MPE 0.195 mm ≈ 2σ |
| Refraction (0.3 K/m, horizontal) | 0.13 | Our estimate |
| Orientation from 3 SMRs (0.8 m baseline) | 0.35 | ≈1.4×0.1/800 = 0.175 mrad × 2 m |
| Hand-eye (SMR frame → scanner) | 0.17 | est. |
| Thermal/structural drift between checks | 0.20 | est., ≈0.25 K uncorrected over 80 m |
| **Combined** | **0.48** | RSS |
| **p95 (×2.8)** | **≈1.34 mm ✔** | ≤2 mm |

- **At 60 m:** position 0.19, refraction 0.51 and orientation 0.67 mm push p95 to about 2.5 mm, which **fails**. That is why the 30 m rule is mandatory.
- **3 mm coverage:** the scanner may contribute up to sqrt(9 − 1.34²) ≈ 2.7 mm p95.

**Sensor count.** 2 trackers + 7 scanners (6 robots + crane) = **9**. If robot navigation/safety lidars count, add 6, for 15.

**Estimated cost.** About $0.2–0.35M for metrology hardware:
- 2 trackers at $75–140k each (list-price range above, or less used).
- Nests, SMRs and software: unknown, assumed $20–60k.
- Excludes robots, scanners and integration labour.

**Main failure modes.**
- Throughput: platforms queue for the 2 trackers.
- Errors setting up stations during leapfrogging.
- Bumping SMR frames.
- Refraction near the roof and in HVAC plumes.
- Scan-to-scan inconsistency if the platform settles after SMR measurement. Mitigate by re-measuring one SMR after the scan.

### Architecture 2: Lowest-risk option for achieving 3 mm coverage
**Design.**
- 4 trackers with 6DoF targets (AT960 + T-Mac class or equivalent), in fixed elevated and floor positions chosen by occlusion simulation around the aircraft.
- A world frame built once per campaign from a **V-STARS S-mode survey plus tracker distances**, with 20–30 drift nests, re-checked every session.
- A distributed network of air-temperature sensors (vertical profiles) feeding refraction and scale corrections.
- Every platform has **both** a 6DoF target and a 3-SMR wide-baseline frame. The SMRs independently verify 6DoF orientation each time the platform stops.
- Stop-and-scan, with scanner stand-off ≤2–3 m.
- Each scan is also registered to tracker-surveyed spheres where visible.
- NIST IR 8016/8469 interim tests at the start of each campaign, plus a verified warm-up.

**Error budget at ≤30 m, 2 m stand-off.**

| Term | 1σ (mm) | Basis |
|---|---|---|
| Reference network (photogrammetry + tracker) | 0.075 | est. from 1:200k vendor + tracker scale |
| 6DoF target position at 30 m | 0.10 | Vendor MPE |
| Refraction, measured and corrected (residual) | 0.07 | est., half of uncorrected |
| Orientation: T-Mac 0.01° checked against 3-SMR | 0.35 | Vendor typical ±0.01° × 2 m |
| Hand-eye calibration | 0.12 | est., tracker-assisted calibration |
| Drift between nest checks | 0.10 | est. |
| **Combined** | **0.42** | RSS |
| **p95** | **≈1.2 mm ✔** | |

- **Sensitivity:** if the independent 0.03° figure is correct, the orientation term becomes 1.05 mm and p95 rises to about 3.0 mm, which **fails**. In that case the 3-SMR frame (0.35 mm) or a sphere constraint must replace 6DoF orientation. Designing in both is what makes this the lowest-risk option.
- **3 mm coverage:** the scanner may use up to about 2.75 mm p95.

**Sensor count.** 4 trackers + 7 scanners + 1 photogrammetry camera (setup only) = **12**. Add robot navigation lidars if they count: 18 with 6.

**Estimated cost.** About $0.5–1.0M:
- Trackers at $0.3–0.56M.
- 6DoF targets, RT packs, photogrammetry system, temperature network and software: prices unknown, assumed at $0.2–0.45M.

**Main failure modes.**
- Line-of-sight gaps under the wings and fuselage. Some platform positions may be visible to no tracker.
- 6DoF acceptance-angle limits (±55° on the AT960).
- Slower than continuous tracking.
- Disagreement between the 3-SMR and 6DoF readings needs a defined arbitration rule.

### Architecture 3: Best option if scan time matters most
**Design.**
- **7 trackers**, one per moving sensor (crane head + 6 robots), continuously tracking 6DoF targets at 1 kHz with hardware-timestamped EtherCAT (RT Feature Pack class; timestamps under 5 µs, vendor).
- Scanners hardware-triggered and time-synchronised to the tracker clock.
- Robots plan routes that keep their tracker's line of sight ≤30 m and inside the 6DoF acceptance cone. UWB/odometry bridges brief dropouts, but scans taken without lock are flagged.
- Scans are refined afterwards against tracker-surveyed spheres and overlaps.

**Error budget at ≤30 m, 2 m stand-off, 0.2 m/s.**

| Term | 1σ (mm) | Basis |
|---|---|---|
| Reference network | 0.075 | est. |
| 6DoF position at 30 m (dynamic) | 0.10 | Vendor MPE; dynamic performance not independently verified |
| Refraction (residual) | 0.10 | est. |
| Orientation 0.01° × 2 m | 0.35 | Vendor typical |
| Time sync / latency (≤0.5 ms at 0.2 m/s) | 0.10 | est. |
| Crane and mount vibration not captured | 0.10 | est.; requires rigid co-mount |
| Hand-eye | 0.15 | est. |
| Drift | 0.10 | est. |
| **Combined** | **0.45** | RSS |
| **p95** | **≈1.27 mm ✔** (≈2.9 mm ✘ if orientation is 0.03°) | |

**Sensor count.** 7 trackers + 7 scanners = **14**. If 6 robot safety lidars count, the total is exactly 20, leaving no margin.

**Estimated cost.** About $1.0–2.0M:
- 7 trackers at $0.53–0.98M.
- 7 6DoF targets, RT packs and integration: prices unknown, assumed at $0.4–1.0M.

**Main failure modes.**
- Lock loss mid-scan when the aircraft occludes.
- Orientation error during motion, which is unverified independently.
- Timing errors.
- Interference between adjacent trackers' lock-on search cameras: plausible, unverified.
- Heavy dependence on custom ROS 2 integration, since no official drivers exist.

## Recommendations
1. **Adopt Architecture 2 as the baseline,** and design the platforms so it can be upgraded to Architecture 3 by adding trackers. It is the only option whose budget survives the pessimistic 0.03° orientation scenario, thanks to the 3-SMR and sphere fallbacks.
2. **Make stand-off a hard requirement.** Keep scanner-to-surface distance ≤2–3 m for the tracked sensor. At 30 m stand-off, even 0.01° gives 5.2 mm. If long-range scanning is unavoidable, register those scans to tracker-surveyed spheres instead of the pose.
3. **Limit tracker range to about 30 m.** Prefer steep sight lines to the crane head, and log vertical temperature profiles.
4. **Validate before committing capital.** Rent 2 trackers with a T-Mac/Active Target. Run NIST IR 8016/8469 interim tests in the hangar. Measure the 6DoF orientation error at 10, 20 and 30 m against a 3-SMR frame. Measure the vertical temperature gradient across a day.
5. **Use UWB, SLAM and AprilTags only as aiding layers** for initialisation, safety and recovery after lock loss. Do not use iGPS or motion capture for this requirement.
6. **Budget for ROS 2 integration effort.** No official ROS drivers were found for trackers, iGPS or V-STARS.

## Caveats
- Most tracker accuracy figures are vendor MPEs. They are standard-traceable, but the vendors exclude air-temperature variation. [pdf.directindustry.com](https://pdf.directindustry.com/pdf/api-metrology/radian-3d-laser-tracker-series/4606497-1100942.html) Independent long-range 6DoF orientation data was **not found**, and the 0.03° T-Mac figure is a secondary citation we could not verify.
- Prices come from reseller listings and vary twofold. Accessory and software prices are unknown. All cost totals are estimates.
- The refraction and thermal magnitudes are our first-order physics estimates under assumed gradients. The error-budget terms marked "est." are assumptions to be replaced by site measurements.
- The 6DoF range spec for the AT960 conflicts between sources (30 m vs 50–60 m). Confirm per model.
- Whether trackers, iGPS transmitters, UWB anchors, active LED targets and robot navigation lidars count as "perception sensors" depends on how the programme defines the limit. Counts are given both ways.