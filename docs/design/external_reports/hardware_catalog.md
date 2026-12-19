# Commercial Hardware for an Autonomous Aircraft-Scanning System in an 80 × 72 m Hangar (December 2026)

The best value design for a 3 mm stitched cloud is one or two terrestrial laser scanners (TLS) for search and as a global reference frame, plus 10–16 structured-light 3D cameras for the final cloud. The cameras are Zivid 2+ R-series or Photoneo MotionCam-3D, on a crane head and on low-deck AMRs (autonomous mobile robots). A laser tracker with a 6DoF (six degrees of freedom) target is worth adding only for the crane head. Spinning lidars (Ouster, Hesai, Livox) and consumer depth cameras (RealSense, Orbbec, ZED) have 1–2 cm-class noise. They suit search and safety only and should be kept out of the scored cloud.

## TL;DR
- **Fine scanning:** structured-light cameras clearly win on accuracy per sensor slot.
  - Zivid 2+ MR130: 0.21 mm point precision and 0.32 mm spacing at 1.3 m. [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid)
  - Photoneo MotionCam-3D Color S+/M: 0.52/0.37 mm point spacing, single-frame capture while moving, distributor prices of $15,150–$19,404. [graftek](https://graftek.com/product/motioncam-3d-color-m-blue/) [graftek](https://graftek.com/product/motioncam-3d-color-s/) [qviro](https://qviro.com/product/photoneo/motioncam-3d-color-photoneo) [oem](https://www.oem.co.uk/products/machine-vision/3d-cameras/structured-light-3d-scanners-_-C393772/photoneo-motioncam-3d-colour-_-P1907387)
  - Line profilers (Gocator, Keyence) need precisely known motion, so they do not fit a system with no ground-truth poses.
- **Search and pose:** a Leica RTC360-class TLS is the best search-plus-pose sensor per dollar.
  - Specs per Leica's datasheet: 2 Mpts/s, 1.9 mm 3D point accuracy at 10 m and 0.4 mm range noise at 10 m (68 % confidence).
  - Its own points may also pass the 3 mm test on large upper surfaces.
  - A Leica AT960-XR with T-Mac (MPE, maximum permissible error, of 15 µm + 6 µm/m; 6DoF volume 60 m in diameter) is the metrology-grade option for the crane head. [naic.nrao.edu](https://naic.nrao.edu/arecibo/phil/hardware/lasertracker/Hexagon_MI_AT960_Brochure_EN.pdf.pdf) [globus](https://www.globus.co.il/wp-content/uploads/2022/01/505_prd_ifile_heb.pdf) It still needs several stations to cover a 108 m hangar diagonal.
  - Optical mocap is ruled out by the 20-sensor cap, because every camera counts.
- **Budget:** estimated sensor-only BOMs (bill of materials) are about $134k–$151k for Small (7 sensors), $218k–$303k for Medium (13) and $337k–$435k for Large (19).
  - These use verified distributor and used prices, but several key items (Zivid, Ensenso, T-Mac, new TLS) are quote-only.
  - For carriers, MiR250 (300 mm deck, 250 kg, up to 13 h) and OTTO 100 (308 mm, 150 kg, 18 min charge) are the best low-profile industrial bases. AgileX Ranger Mini 3.0 is the cheapest omnidirectional option.

## Key Findings

1. **Only active structured light reliably meets the 3 mm test at practical standoffs.**
   - Zivid 2+ MR130 lists 210 µm point precision, <0.24 mm global planarity error and <0.35 % dimension trueness error at its 1300 mm focus distance. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
   - Photoneo PhoXi L lists 0.2 mm calibration accuracy and 0.19 mm temporal noise (1σ). [photoneo](https://www.photoneo.com/products/phoxi-scan-l/) [photoneo](https://photoneo.com/wp-content/uploads/datasheets/PhoXi3DScannerL-Datasheet-08_2020.pdf)
   - All are well inside 3 mm, so pose and registration error, not sensor noise, will dominate the RMS (root-mean-square) error.
2. **Dimension trueness is the hidden budget item.**
   - A 0.35–0.60 % scale error (the Zivid 70th-percentile figure, rising to 0.60 % over the full temperature range) on a 0.5 m baseline is 1.75–3 mm. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
   - That alone can consume the 3 mm budget at frame edges unless in-field correction is applied, the 10-minute warm-up that the Zivid MR130 datasheet recommends is respected (Zivid warns that trueness can shift during warm-up) and overlap-based bundle adjustment is used.
3. **Spinning lidars cannot contribute final points.**
   - Ouster Rev8 OS0 lists ±0.25–1.5 cm range precision (1σ) and ±1.25 cm accuracy on Lambertian (matte) targets. [data.ouster.io](https://data.ouster.io/downloads/datasheets/datasheet-rev8-v4p0-os0.pdf)
   - Hesai XT32 lists 0.5 cm precision (1σ) and ±1 cm accuracy. [www2.hesaitech.com](https://www2.hesaitech.com/product/xt32-xt32m-xt16/)
   - They are excellent for search, safety and coarse SLAM (simultaneous localization and mapping).
4. **Several requested products are discontinued or superseded:**
   - Livox Avia: discontinued and out of stock at the DJI store. [github](https://github.com/Livox-SDK/Livox-SDK2/issues/10) [store.dji.com](https://store.dji.com/product/livox-avia?vid=99381)
   - Livox HAP: discontinued per distributors. [sachtleben-technology](https://www.sachtleben-technology.com/handelswaren/)
   - Livox Mid-360: superseded by the Mid-360S at $899. [robotopian](https://robotopian.com/products/livox-mid-360-lidar)
   - Ouster Rev7: superseded by the Rev8 family, which Ouster's May 4, 2026 press release announced as available to order and shipping that quarter.
   - Zivid 2+ M60/M130/L110: now "Legacy", replaced by the R-series MR60/MR130/LR110, which Zivid announced as immediately available on December 5, 2024.
   - Husky A200: superseded by the A300. [clearpathrobotics](https://clearpathrobotics.com/husky-spec-comparison/)
   - Intel RealSense: spun out of Intel in 2025. Cognex announced on September 22, 2026 that it would acquire RealSense for about $500 million, and its SEC 8-K filing reports the deal completed on December 1, 2026. The D455 is still listed at $499 but shown as backordered.
5. **World pose is the hardest problem, and the sensor-count rule shapes it.**
   - Every mocap camera counts as a sensor, so OptiTrack/Vicon arrays covering a hangar are infeasible under the 20-sensor cap.
   - The FARO Vantage 6Probe reaches only 2.5–15 m in 6DoF. [foxvalleymetrology](https://www.foxvalleymetrology.com/wp-content/uploads/2025/01/faro-vantages6-e6-tech-sheet.pdf) [media.faro.com](https://media.faro.com/-/media/Project/FARO/FARO/FARO/Resources/2_TECH-SHEET/TechSheet_Vantage-with-6Probe/TechSheet_Vantage_6Probe_ENG.pdf?rev=9474399463d34e088ed8b38a1820ae28)
   - The practical options are TLS-anchored registration or a laser tracker with an active 6DoF target. Whether active 6DoF targets such as T-Mac or STS count as sensors needs organizer clarification.

## Details

### 1. Sensor table (CSV-ready, one row per sensor)

Conventions:
- "calc" = derived by me from native resolution and FOV (field of view) or from the vendor's spacing-per-distance factor.
- "n/a" = outside the stated working range.
- "NV" = not verified from a primary source in this research pass; check the datasheet.
- Prices are USD unless noted.
- Point spacing is the lateral sample pitch, not accuracy.

```csv
manufacturer,model,sensor_type,role,status_dec2026,sensing_elements,count_under_rule,hfov_deg,vfov_deg,min_range_m,optimal_range_m,max_range_m,native_resolution,spacing_0.7m_mm,spacing_1.0m_mm,spacing_1.5m_mm,spacing_2.0m_mm,spacing_3.0m_mm,spacing_basis,accuracy_noise_realistic,capture_time_rate,size_weight_power_interface,price_low_usd,price_high_usd,price_type,price_source,datasheet_url,cad_urdf,main_limitation_for_3mm
Zivid,2+ MR130 (ZVD2P-MR130),structured light (fringe projection) + 2D color,crane fine / ground fine,Current (R-series Dec 2024; replaces legacy M130),1 camera + 1 projector,1,33.8 (calc from 790 mm @1.3 m),28.1 (calc 650 mm @1.3 m),0.8,1.0-1.6,2.7,2448x2048 (5.0 MP),n/a,0.25,0.37,0.50,n/a,calc: 2.49e-4 x z (datasheet),"Point precision 210 µm 1σ @1.3 m; local planarity 300 µm; global planarity <0.24 mm; dimension trueness <0.35% @focus, <0.40% over optimal range, <0.60% full temp range (datasheet typical, 0 lux ambient)",Acquisition 15-800 ms; capture 25-1500 ms,"169x124x56 mm; 1.0 kg; 15 W idle / 45 W TDP / 100-120 W peak; 24 V; 10GigE M12-X",Quote,Quote,quote required,No public price found,https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf,"STEP/STL with FOV on zivid.com/downloads (license not stated); ROS driver NV",Ambient light raises noise; specular aluminium; projector cross-talk between heads; scale error at frame edges
Zivid,2+ LR110 (ZVD2P-LR110),structured light + 2D color,ground fine (wide shots),Current (R-series),1 camera + 1 projector,1,52.7 (calc 1090 mm @1.1 m),42.2 (calc),0.7 (FOV table) / 0.8 optimal,0.8-1.4,1.7,2448x2048,0.28,0.41,0.61,n/a,n/a,calc: 4.07e-4 x z (datasheet),"Point precision 260 µm; local planarity 350 µm (datasheet typical)",25 ms-s class (same family),"169x124x56 mm; ~1 kg (family); 10GigE",Quote,Quote,quote required,No public price found,https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20LR110%20Datasheet.pdf,STEP/STL on zivid.com/downloads,Coarser spacing; short max range 1.7 m
Zivid,2+ MR60 (legacy M60),structured light + 2D color,ground fine (tight clearance),MR60 current; M60 legacy,1 camera + 1 projector,1,50.8 (calc 570 mm @0.6 m),41.9 (calc),0.35,0.35-0.9,1.1,2448x2048,0.28,0.41,n/a,n/a,n/a,calc: ~4.0e-4 x z (0.24 mm @600),"Point precision 80 µm (MR60) / 71 µm (M60); global planarity <0.10 mm (M60 datasheet)",25 ms-s class,"169x124x56 mm; 10GigE",Quote,Quote,quote required,No public price found,https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20M60%20Datasheet.pdf,STEP/STL on zivid.com/downloads,Small footprint per shot (0.57x0.46 m) means many shots
Zivid,3 XL250,structured light + 2D color (8 MP),crane fine at long standoff / search-adjacent,Current (launched Nov 4 2025),1 camera + 1 projector,1,39,39,1.5,2.5 (focus),4.0-4.5,2816x2816 (8 MP),n/a,n/a,0.37,0.50,0.74,calc: 0.62 mm @2.5 m,"Point precision 250 µm @2.5 m (vendor compare page)",≥25 ms capture,"336x133x70 mm; 2.7 kg; IP65",Quote,Quote,quote required,No public price found,https://www.zivid.com/en/compare-and-select-3d,NV,Heavy; precision at 3 m worse than at focus; check trueness spec
Photoneo,MotionCam-3D Color M (Blue or Red),parallel structured light + color,ground fine (close underside),Current,1 camera + 1 laser projector + color,1,49.3 (calc 862 mm @0.939 m),33.6 (calc),0.497,0.65,0.939,1680x1200 static / 1120x800 dynamic,0.40,n/a,n/a,n/a,n/a,calc: 0.37 mm @0.65 m scanner mode,"Calibration accuracy 0.5 mm 1σ; temporal noise 0.1 mm 1σ (distributor table); vendor: 0.3 mm @1 m static, 0.6 mm @1 m dynamic",10 ms acquisition; up to 20 fps; motion up to 40 m/s,"428 mm wide; 1050 g; PoE/24 V; GigE",16270,19404,distributor list,Graftek (Red $16,270; Blue $19,404),https://www.photoneo.com/motioncam-3d-color/,NV,Very short range band (0.5-0.94 m); wide 350 mm baseline body
Photoneo,MotionCam-3D Color S+,parallel structured light + color,crane fine / ground fine,Current,1 camera + 1 laser projector + color,1,46.4 (calc 1349 mm @1.574 m),34.2 (calc),0.63,0.9,1.574,1680x1200 static,0.40,0.58,0.87,n/a,n/a,calc: 0.52 mm @0.9 m scanner mode,"Calibration accuracy 1 mm 1σ; temporal noise 0.15 mm 1σ (distributor table)",10 ms acquisition; 20 fps; 15 Mpts/s,"308 mm wide; 1300 g; PoE/24 V; GigE",15540,16050,distributor list,Graftek (Red $15,540; Blue $16,050),https://www.photoneo.com/motioncam-3d-color/,NV,1 mm 1σ calibration accuracy eats a third of the 3 mm budget
Photoneo,MotionCam-3D Color L / L+,parallel structured light + color,crane fine at 1-3 m,Current,1 camera + 1 laser projector + color,1,44.7 (calc 2495 mm @3.034 m),33.7 (calc),0.778 (L) / 1.3 (L+),~1.5,3.034 (L) / 3.78 (L+),1680x1200,n/a,0.49,0.73,0.98,1.47 (L),calc from scanning area at max range,"L: calibration accuracy 1.25 mm, noise 0.15 mm; L+: 2.05 mm / 0.55 mm 1σ (distributor table)",20 ms,"628 mm wide; 1150 g",Quote,Quote,quote required,Distributor lists without price,https://www.photoneo.com/motioncam-3d-color/,NV,Calibration accuracy approaches 3 mm budget at long range
Photoneo,PhoXi 3D Scanner L (Gen2/Gen3),sequential structured light (laser),crane fine (static stops),Current (Gen3 Blue listed by distributors),1 camera + 1 projector,1,47.2 (calc 1082 mm @1.239 m),34.6 (calc),0.87,1.239,2.15,up to 3.2 MP (2064x1544),n/a,0.42,0.63,0.85,n/a,calc: 0.524 mm @1.239 m,"Calibration accuracy 0.2 mm 1σ; temporal noise 0.19 mm 1σ (vendor datasheet)",250-2750 ms per scan; 16 Mpts/s,"86x68x616 mm; 1100 g; PoE/24 V; GigE",Quote,Quote,quote required,No public USD price found,https://www.photoneo.com/products/phoxi-scan-l/,NV,Must be static during scan; 616 mm long body
Photoneo,PhoXi 3D Scanner XL,sequential structured light (laser),crane fine at 2-3.5 m,Current,1 camera + 1 projector,1,45.6 (calc),34.8 (calc),1.68,2.326,3.78,up to 3.2 MP,n/a,n/a,n/a,0.81,1.22,calc: 0.947 mm @2.326 m,"Calibration accuracy 0.5 mm 1σ; temporal noise 0.4 mm 1σ (vendor)",250-3000 ms,"86x68x941 mm; 1200 g",Quote,Quote,quote required,machinevisionstore lists without visible price,https://www.photoneo.com/products/phoxi-scan-xl/,NV,941 mm long body; static only
IDS/Ensenso,N46 (e.g. N46-804-16),active stereo + projector (FlexView),ground fine (budget),Current,2 mono cameras + projector,1,43.9 (calc 564 mm @0.7 m),28.9 (calc),0.33,0.7 (this config),3.0 (series),2x 1936x1216 (2.3 MP),0.29,0.42,0.62,0.83,1.25,calc: pixel footprint; true stereo resolution coarser,"Z accuracy ~0.26 mm @0.7 m for N46-804-16 (distributor example)",up to 10 fps full res,"GigE/PoE; 12-24 V; plastic composite housing",Quote,Quote,quote required,No public price found,https://www.ids-imaging.us/ensenso-3d-camera-n-series.html,NV,Stereo noise grows ~z²; config-specific optics
IDS/Ensenso,C67 (e.g. C67-8/16/2200-M),active stereo 5 MP + 8 MP RGB,crane fine / ground fine,Current,2 stereo cams + RGB + projector,1,NV (1200x1000 mm @1.8 m per distributor),NV,NV,0.9-1.8 (configs),5.0,5 MP stereo,NV,NV,NV,~0.5 @1.8 m (calc assuming ~2450 px width),NV,calc with assumption,NV - request datasheet,NV,"5GigE",Quote,Quote,quote required,VA Imaging lists configs without price,https://va-imaging.com/en-us/products/c67-8-16-2200-m-7-3d-camera,NV,Accuracy not verified; large housing
LMI,Gocator 2490,laser line profiler,not recommended (needs known motion),Marketed (2024 wood-series datasheet),1 camera + 1 laser,1,line 390-2000 mm,line (profile),0.35 (clearance),~1.0,1.875,1920 pts/profile,0.40 (X calc),0.56 (X calc),0.84 (X calc),n/a,n/a,calc: linear FOV interpolation; Y depends on motion,"Repeatability Z 12 µm; linearity ±0.04% of 1525 mm MR = ±0.61 mm",370 Hz full / 800 Hz / up to 5 kHz,"49x85x272 mm; 1.5 kg; 24-48 V; GigE",Quote,Quote,quote required,No public price found,https://lmi3d.com/wp-content/uploads/2020/02/DATASHEET_Gocator_2490_US_WEB.pdf,NV,Needs encoder-grade motion/pose per profile; unknown pose breaks it
LMI,Gocator 2500 series (2510-2550),laser line profiler,not recommended,Current,1 camera + 1 laser,1,line 13-518 mm,profile,mm-scale,NV,~0.6 m max,up to ~1920 pts/profile,n/a,n/a,n/a,n/a,n/a,FOV max 518 mm (2550),µm-class (vendor),up to 10 kHz,NV,Quote,Quote,quote required,none,https://am.lmi3d.com/manuals/gopxl/gopxl-1.0/G2/Content/Specs/G2/Gocator2500Series/Gocator2500Series.htm,NV,FOV far too small for an aircraft
Keyence,LJ-X8000 series,laser line profiler,not recommended,NV,1 head,1,NV (short-range heads),profile,NV,NV,NV,NV,NV,NV,NV,NV,NV,not verified,NV,NV,NV,Quote,Quote,quote required,none,NV,NV,Same motion-dependency problem as Gocator; tiny FOV
Leica Geosystems,RTC360,phase/WFD TLS + HDR cameras + VIS,search + global reference + pose anchor (possibly final points),Current,1 scanner + cameras + IMU (one product),1,360,~300 (NV),0.5,2-40,130,"3/6/12 mm @10 m settings",0.21,0.30,0.45,0.60,0.90,calc at 3 mm@10 m setting (0.3 mrad),"3D point accuracy 1.9 mm @10 m, 2.9 mm @20 m, 5.3 mm @40 m; range noise 0.4 mm @10 m (Leica datasheet; 68% confidence)",<2 min full dome incl. HDR; 2 Mpts/s,"5.35 kg; battery",38273,41568,used/dealer,Machinio listings (2024-2025 units); new list quote (Aniwaa indicative ~$80k),https://www.thefuture3d.com/equipment/compare/leica-blk360-vs-blk2go-vs-rtc360/,NV,Mixed pixels on edges; specular skins; stationary only
Leica Geosystems,BLK360 G2,TLS + 4x13 MP cameras + VIS,search / budget reference,Current,1 scanner + cameras,1,360,270,0.5,1-20,45,"6/12/25/50 mm @10 m",0.42,0.60,0.90,1.20,1.80,calc at 6 mm@10 m (0.6 mrad),"4 mm @10 m, 7-8 mm @20 m (78% albedo); range noise ~1 mm (reseller)","Scans 7/13/30/75 s; 680k pts/s","155x80 mm dia; 0.85 kg; Wi-Fi/USB-C",28665,28665,list,FLT Geosystems list $28,665 (used $7,200 Greentech),https://secure.fltgeosystems.com/laser-scanners-3d/leica-blk360-g2-laser-scanner-w-rcs-blk360-g2/,NV,4 mm @10 m exceeds 3 mm unless used at <5 m
Leica Geosystems,BLK2GO,handheld SLAM lidar,search (manual only),Current,lidar + cameras,1,NV,NV,0.5,NV,25,420k pts/s,n/a,n/a,n/a,n/a,n/a,n/a,"6-15 mm relative; ~20 mm absolute indoor (secondary)",continuous,0.775 kg,Quote,Quote,quote required (web 'sale' prices unreliable),none reliable,NV,NV,Handheld; not autonomous; too noisy
FARO,Focus Premium Max (400 m),phase-shift TLS,search / reference,Current (Premium Max 400 / Premium 200 / Core 100),1,1,360,300,0.5,1-50,400 (90%) / 150 (10%),"step 0.009° (40,960 pts/360°)",0.11,0.16,0.24,0.31,0.47,calc at finest step (0.157 mrad),"3D accuracy 2 mm @10 m / 3.5 mm @25 m; range noise 0.1 mm @10 m (90%, at 122k pts/s - best case)",up to 2 Mpts/s; Flash ~28 s scans,"4.4 kg; IP54",Quote,Quote,quote required,Web listings $22k-$44k from unverified resellers,https://www.geosense.gr/wp-content/uploads/2022/01/Faro-Focus-Premium-Max-Core-Datasheet.pdf,NV,Same as RTC360; noise figure is best case
Trimble,X7,TLS (auto-calibrating),search / reference,Current (X9/X12 also sold),1,1,360,NV,NV,NV,80,500k pts/s,NV,NV,NV,NV,NV,NV,"±2.4 mm @10 m (secondary)",NV,5.8 kg,35000,35000,estimate,Aniwaa indicative starting price,NV,NV,Accuracy marginal vs 3 mm
Ouster,OS0 Rev8 (128 ch),digital spinning lidar + native color,search / safety / SLAM,Current (Rev8 shipping since Q2 2026; Rev7 superseded),1 lidar + IMU + color,1,360,90,0.0,0.5-20,35 (10%) / 75 (80%),128 x 512-4096,1.08 H / 8.7 V,1.54 H / 12.4 V,2.3 H / 18.6 V,3.1 H / 24.7 V,4.6 H / 37.1 V,calc: 0.088° H (4096 mode); 0.71° V,"Range precision ±0.25-1.5 cm 1σ; accuracy ±1.25 cm Lambertian (datasheet)",5-40 Hz; up to 10.49 Mpts/s,"87 mm dia x 58-74 mm; 500-580 g; 10-20 W; 9-58 V; GigE",~16000 (calc from CHF 13,100),~16000,distributor guide price (CHF),brevity.ch CHF 13,100 (Oct 2026),https://data.ouster.io/downloads/datasheets/datasheet-rev8-v4p0-os0.pdf,ROS/ROS2 drivers; CAD NV,cm-level noise; exclude from final cloud
Ouster,OS1 Rev8 / OS1 Max,digital spinning lidar + color,search (long range),Current,1,1,360,~44-45,0.0,NV,90 (10%) / Max 200 (10%),up to 128 (OS1) / 256 (Max),NV,NV,NV,NV,NV,calc not done (FOV per catalog),"Precision up to ±0.5 cm (catalog)",10.4 Mpts/s class,NV,Quote,Quote,quote required,none,https://data.ouster.io/downloads/product-catalog/product-catalog-rev8.pdf,ROS drivers,Same as OS0
Livox,Mid-360 / Mid-360S,non-repetitive scanning lidar,search / SLAM (cheap),Mid-360 discontinued; Mid-360S current,1,1,360,59 (-7 to +52),NV,NV,NV,non-repetitive,n/a,n/a,n/a,n/a,n/a,n/a,NV (cm-class),10 Hz typical,"265 g; 6.5 W; 9-27 V",899,1019,distributor list,Robotopian (Mid-360S $899; $1,019 with connector),NV,Livox SDK2/ROS driver,cm-class noise
Livox,Avia,non-repetitive lidar,search,Discontinued (confirmed 2023; DJI store out of stock),1,1,70.4,77.2,NV,NV,450,240k pts/s,n/a,n/a,n/a,n/a,n/a,n/a,NV,NV,498 g,2079,2079,former list (out of stock),DJI store,NV,SDK1 only,Not procurable new
Livox,HAP,automotive lidar,search,Discontinued (distributor notice),1,1,NV,NV,NV,NV,NV,NV,n/a,n/a,n/a,n/a,n/a,n/a,NV,NV,NV,n/a,n/a,n/a,Sachtleben Technology notice,NV,SDK2,Not procurable new
Hesai,XT32 (XT32M1X / M2X variants),spinning lidar 32 ch,search / safety,Current,1,1,360,31 (XT32) / 40.3 (M2X),0.05,1-50,120,32 ch; 0.18° H x 1° V,2.2 H / 12.2 V,3.1 H / 17.5 V,4.7 H / 26.2 V,6.3 H / 34.9 V,9.4 H / 52.4 V,calc from angular resolution,"Precision 0.5 cm 1σ; accuracy ±1 cm (vendor)",640k pts/s single return; 10 Hz,"Ø76x103 mm; 0.5-0.8 kg (sources differ); ≤12 W; Ethernet",3500,6250,distributor list,Kartaview store $3,500; Cratus $6,250 (M1X),https://www2.hesaitech.com/product/xt32-xt32m-xt16/,ROS driver NV,cm-class noise; 1° vertical gaps
SICK,picoScan150 / multiScan100,2D safety-class / multi-layer lidar,safety / localization,NV,1,1,NV,NV,NV,NV,NV,NV,n/a,n/a,n/a,n/a,n/a,n/a,NV,NV,NV,Quote,Quote,quote required,not retrieved,NV,NV,Not a 3 mm sensor
RealSense (Cognex),D455,active IR stereo + RGB + IMU,proximity / safety only,Listed but backordered; RealSense acquired by Cognex 2026,2 IR + RGB + IMU,1,87,58,0.52 (min-Z),0.6-6,6,1280x720 depth,1.04,1.48,2.22,2.96,4.45,calc from FOV/pixels,"<2% @4 m (≈80 mm); ~5 mm @1 m (calc, z² scaling)",up to 90 fps,"124x26x29 mm; USB-C",499,665,list / distributor,RealSense store $499 (backorder); AIFitLab $665,https://store.realsenseai.com/buy-realsense-depth-camera-d455.html,URDF in realsense-ros (NV),Noise far above 3 mm
Orbbec,Femto Bolt,ToF depth + RGB,proximity only,NV,1,1,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,Quote,Quote,not retrieved,none,NV,NV,mm-to-cm ToF noise; multipath on curved skins
Stereolabs,ZED 2i,passive stereo + IMU,proximity only,NV,2 cams + IMU,1,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,NV,Quote,Quote,not retrieved,none,NV,NV,Passive stereo fails on uniform paint
Leica (Hexagon),AT960-XR (+ T-Mac 6DoF),absolute laser tracker,world pose (crane head),Current (marketed on Hexagon Nexus),1 tracker (T-Mac active target - count TBD),1 (+T-Mac TBD),360,NV,NV,NV,"3D 160 m dia; 6DoF 60 m dia (brochure)",1000 Hz 6DoF output (RT pack),n/a,n/a,n/a,n/a,n/a,n/a,"T-Mac position MPE ±15 µm + 6 µm/m; rotation ±0.01° typical; typical = half MPE",up to 1000 Hz,"<14 kg system",16900,74900,used to dealer,Used AT960-LR $16,900 / dealer listing $74,900 (DOT Surveying); T-Mac quote,https://www.exactmachineservice.com/assets/pdfs/hexagon-at960-tracker-brochure.pdf,NV,Line-of-sight; ~30 m 6DoF radius means multiple stations
API,Radian Pro + Smart Track Sensor (STS),laser tracker + active 6DoF target,world pose,Current (Core/Plus/Pro),1 tracker (+STS TBD),1 (+STS TBD),360,NV,2 (acq.),NV,"STS 50 m radius; tracker 50/80 m",NV,n/a,n/a,n/a,n/a,n/a,n/a,"STS pitch/yaw/roll accuracy 0.005°; ±12.5 µm stated",NV,"Pro 9.0 kg; STS 1.4 kg",Quote,Quote,quote required,none public,https://apimetrology.com/radian-laser-tracker/,NV,Range figures ambiguous (diameter vs radius)
FARO,Vantage S6 Max / E6 Max + 6Probe,laser tracker + 6DoF probe,not recommended for pose,Current (Max variants),1,1,360,NV,2.5 (6DoF),NV,"6DoF 15 m; 3D 80 m (S6 Max)",NV,n/a,n/a,n/a,n/a,n/a,n/a,"Probing MPE 50 µm + 5 µm/m",1000 pts/s (distributor),NV,Quote,Quote,quote required (used 2012 non-6DoF $9,500),3dscannertech used listing,https∶//media.faro.com/-/media/Project/FARO/FARO/FARO/Resources/2_TECH-SHEET/Techsheet_Vantage_Max_6Probe/4862_TechSheet_Vantage_Max_6Probe_LT_ENG.pdf,NV,6DoF range only 15 m
OptiTrack,PrimeX 41 (per camera),optical mocap camera,rejected (each camera counts),Current,1 per camera,1 each,51,51,NV,NV,30 passive / 45 active,2048x2048 @180 Hz,n/a,n/a,n/a,n/a,n/a,n/a,"±0.1 mm typical in 9x9 m area",180 Hz native,NV,4556,6499,used open-box / aggregator list,eBay open-box; robotxyz aggregator,https://optitrack.com/cameras/primex-41/specs.html,n/a,Dozens of cameras needed for hangar; breaks 20-sensor cap
```

### 2. Carrier table (CSV-ready)

```csv
manufacturer,model,status,payload_kg,dimensions_LxWxH_mm,deck_or_body_height_mm,ground_clearance_mm,max_speed_mps,runtime,charge_time,price_usd_low,price_usd_high,price_type_source,can_carry_proposed_sensors,underside_and_tight_clearance_suitability
MiR (Teradyne),MiR250,Current,250,800x580x300,300,25-28,2.0,"Up to 13 h at max payload; 17.5 h empty",10-90% in 52 min (MiR Charge 48V); 10 min = 2 h 40 min,Quote,Quote,quote required (no public price),"Yes - 2-3 Zivid/Photoneo heads + mast + compute easily","Best industrial low deck; needs flat floor (±5% incline); 1350 mm operational corridor; omni-direction not available"
MiR (Teradyne),MiR600,Current,600,NV,~320 (NV),NV,2.0,"Up to 8.5 h at max payload / 11 h empty (secondary)",15 min = 2 h 45 min runtime,Quote,Quote,quote required,"Yes (oversized for task)","Larger footprint; little benefit over MiR250"
OTTO (Rockwell),OTTO 100,Current,150,740x550x308,308,NV,2.0,6 h (90-10%),18 min (10-90%),Quote,Quote,quote required,"Yes","Low deck plus 62 mm integrated lift (fine height adjust); compact footprint"
OTTO (Rockwell),OTTO 600,Current,600,1050x700x320,320,16,1.4 (official page),NV (48 V 21 Ah ≈ 1.0 kWh calc),30 min (10-90%),Quote,Quote,quote required,"Yes (oversized)","16 mm clearance - floor must be clean and flat"
Clearpath (Rockwell),Husky A300,Current (A200 superseded),100 (50 all-terrain),990x698x372-381,372-381,130,2.0,"4 / 8 / 12 h (40/80/120 Ah)","3-4 / 7-8 / 8-10 h",19000,29325,"distributor: Generation Robots €17,472-€22,500 excl. VAT; Robotics Center $29,325",Yes,"ROS 2 Jazzy native; tallest body here; skid-steer scuffs; slow charging"
Clearpath,Husky A200,Superseded,75,NV,NV,NV,1.0,SLA 20 Ah,NV,n/a,n/a,legacy,Yes,Buy A300 instead
AgileX,Ranger Mini 3.0,Current,100 (manual) / 120 (marketing),720x500x345 (RobotLAB per AgileX; other figures conflict),~345,NV,1.5-2.0 (sources differ),"3 h full load (AgileX page) to ~7-8 h (resellers)",~1.5 h,10800,17500,"RobotLAB $10,800; Trossen $13,696; Robots International $17,500",Yes,"Four-wheel independent steering allows crab motion along fuselage - very useful under wings; research-grade safety"
AgileX,Scout Mini,Current,10 rated / 20 max,612x580x245,245,NV,2.78,3 h (no load),NV,4500,7000,aggregator (robozaps),"Marginal - one 1 kg camera + light compute only","Lowest profile found; payload/runtime limit; skid-steer"
AgileX,Tracer / Tracer 2.0,Current,150 (Tracer 2.0 per reseller),NV,NV,NV,2.0,NV,NV,7590,8500,aggregator (robozaps),Yes,"Indoor differential drive; low cost; verify height"
Clearpath,Jackal / Ridgeback,NV,NV,NV,NV,NV,NV,NV,NV,Quote,Quote,not retrieved,NV,"Ridgeback is omnidirectional; verify current status with Clearpath/Rockwell"
Boston Dynamics,Spot,NV,NV,NV,variable (legged),NV,NV,NV,NV,Quote,Quote,not retrieved,NV,"Can crouch and step over cables/chocks; short runtime and high price expected - verify"
```

Carrier interpretation:
- **Height.** For underside views, the sensor's minimum height is the deck height plus the camera's thickness. That is about 0.36 m on a MiR250 or OTTO 100 with a Zivid (56 mm thick) mounted face-up. [ottomotors](https://ottomotors.com/100/) [mobile-industrial-robots](https://mobile-industrial-robots.com/products/robots/mir250/specifications) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [stemmer-imaging](https://www.stemmer-imaging.com/en/series-zivid-2-plus-r)
  - A Zivid MR130 needs 0.8 m of standoff, so it only reaches surfaces higher than about 1.2 m. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid)
  - For lower bellies, nacelles and gear bays, use MR60 or MotionCam-3D Color M heads (0.35–0.5 m minimum range). [graftek](https://graftek.com/product/motioncam-3d-color-m/) [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid)
- **Payload.** It is not the constraint: a camera weighs 1–1.3 kg.
- **Choosing a base.** Floor quality, runtime and the ability to crab sideways matter most.
  - MiR250 and OTTO 100 are the most production-ready.
  - Ranger Mini 3.0 gives the best manoeuvrability per dollar but has less mature safety certification.
- **Kiva-style lift.** OTTO 100's 62 mm lift is the closest commercial analogue to a Kiva-style platform. [ottomotors](https://ottomotors.com/100/)

### 3. Comparison of sensor classes

| Class | Examples | Realistic error vs 3 mm | Coverage per shot | Coverage per $ | Coverage per minute | Verdict |
|---|---|---|---|---|---|---|
| Fringe/structured light (static) | Zivid 2+ MR130/LR110/MR60, PhoXi L/XL | 0.07–0.5 mm noise; 0.2–0.6 % scale error | 0.26–0.93 m² (MR60 @0.6 m to LR110 @1.1 m) | Medium (Zivid price via quote) | High if robot settle time is short (25 ms–1.5 s capture) | **Primary final-cloud sensor** |
| One-shot structured light (in motion) | MotionCam-3D Color M/S+/L | 0.1–0.55 mm noise; 0.5–2 mm calibration accuracy | ~0.5 m² at 1 m (calc, S+) | ~$16k per head (verified) | Highest: scan while moving, 20 fps | **Primary for moving crane and robots** |
| Active stereo | Ensenso N46/C67 | ~0.26 mm at 0.7 m (one config) | config-dependent | Unknown (quote) | High | Viable alternate; verify with demo |
| Laser line profilers | Gocator 2490/2500, Keyence LJ-X | µm-level repeatability | One line; needs motion | Poor for this task | Depends on motion knowledge | **Reject**: needs known motion per profile |
| TLS | RTC360, Focus Premium Max, BLK360 G2, X7 | 1.9–4 mm at 10 m 3D accuracy | Whole hangar sector per <2 min dome | **Best** | **Best** for global coverage | Search + reference frame; possibly final points within ~10 m |
| Spinning/solid-state lidar | Ouster Rev8, Hesai XT32, Livox | ±1–2.5 cm | 360° | Cheap ($0.9k–$16k) | Real-time | Search/safety/SLAM only |
| Consumer depth | RealSense D455, Femto Bolt, ZED 2i | ~5 mm at 1 m rising with z² | wide | Very cheap | Real-time | Proximity only |
| Laser tracker 6DoF | AT960+T-Mac, Radian+STS, Vantage+6Probe | 10–100 µm pose | n/a | Expensive | Real-time | Crane-head pose; ground robots only with many stations |
| Optical mocap | OptiTrack, Vicon | ±0.1 mm in 9×9 m | n/a | Moderate per camera | Real-time | **Reject** under 20-sensor cap |

**What this means for scoring:**
- **Coverage within 3 mm.** This is limited mainly by reach (occlusion and standoff) and by registration, not by native precision. So the cheapest gain is more fine-sensor viewpoints, not costlier sensors.
- **Best coverage per dollar:** MotionCam-3D Color S+ at about $15.5k, with a verified price, motion capture and 0.58 mm spacing at 1 m. [graftek](https://graftek.com/product/motioncam-3d-color-splus/)
- **Best coverage per minute:** TLS for everything visible from the floor, then MotionCam heads that capture while moving.
- **Zivid** is the precision and trueness leader in a 1 kg body, but you must get a quote before it can be ranked per dollar.

### 4. Recommendations by role (2–3 each)

**Search (wide sensors, 2–3 slots)**
1. **Leica RTC360.**
   - Covers the hangar from a few setups (<2 min per dome). [martojal](https://martojal.com/product/leica-rtc360-3d-laser-scanner/)
   - Gives a mm-class reference cloud (1.9 mm at 10 m) that every fine cloud can be registered to. [stratosprecision](https://stratosprecision.com/products/Leica-RTC360-3D-Laser-Scanner-Kit.html)
   - Used units cost $38k–$42k. [machinio](https://www.machinio.com/models/leica/rtc360)
   - Test whether its points inside about 10 m pass the 3 mm test on painted skin. If they do, it adds "free" coverage of upper surfaces.
2. **Hesai XT32** ($3.5k–$6.25k) on the crane head for collision safety and coarse localization. It offers 0.5 cm precision and zero minimum range. [store.kartaview.org](https://store.kartaview.org/products/hesai-xt32) [cratustech](https://www.cratustech.com/product/hesai-xt32m1x/)
3. **Ouster OS0 Rev8** (about CHF 13,100) on one or two robots. Its 90° vertical FOV and zero minimum range give near-field safety under wings. It also has native color and functional-safety certifications pending. [brevity](https://brevity.ch/en/robotics/ai-hardware/ouster-os-rev8) [data.ouster.io](https://data.ouster.io/downloads/datasheets/datasheet-rev8-v4p0-os0.pdf) [ouster](https://ouster.com/insights/blog/introducing-rev8-os-family)
- **Budget alternative:** BLK360 G2 at a $28,665 list price, but its 4 mm at 10 m accuracy makes it search-only. [thefuture3d](https://www.thefuture3d.com/equipment/leica-blk360-g2/) [secure.fltgeosystems.com](https://secure.fltgeosystems.com/laser-scanners-3d/leica-blk360-g2-laser-scanner-w-rcs-blk360-g2/)

**Crane fine scanning (3–7 slots)**
1. **Zivid 2+ MR130.**
   - 0.25 mm spacing and 0.21 mm precision at 1.0–1.6 m. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf) [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid)
   - 1 kg and 10GigE. Best trueness of the group. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
   - Requires stop-and-shoot (25 ms–1.5 s), so crane settling sets throughput. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
2. **Photoneo MotionCam-3D Color S+.**
   - Scans in motion (10 ms acquisition, up to 40 m/s), which removes crane settle time. [graftek](https://graftek.com/product/motioncam-3d-color-s-blue/)
   - Verified $15,540–$16,050. [graftek](https://graftek.com/product/motioncam-3d-color-s-blue/) [graftek](https://graftek.com/product/motioncam-3d-color-splus/)
   - Its 1 mm (1σ) calibration accuracy needs overlap-based refinement. [oem](https://www.oem.co.uk/products/machine-vision/3d-cameras/structured-light-3d-scanners-_-C393772/photoneo-motioncam-3d-colour-_-P1907387)
3. **Zivid 3 XL250** where the crane cannot approach closer than 1.5 m. It gives 0.37–0.74 mm spacing over 1.5–3 m and 250 µm precision at 2.5 m, but is 2.7 kg and quote-only. [vision-systems](https://www.vision-systems.com/cameras-accessories/product/55328178/zivid-launches-new-2d3d-camera-line) [zivid](https://www.zivid.com/en/compare-and-select-3d)

**Ground fine scanning (6–10 slots on 4–6 robots)**
1. **Photoneo MotionCam-3D Color M** for close belly and gear-bay work (0.50–0.94 m, 0.37 mm spacing at 0.65 m), at $16,270–$19,404. [graftek](https://graftek.com/product/motioncam-3d-color-m-blue/) [graftek](https://graftek.com/product/motioncam-3d-color-m/)
2. **Zivid 2+ MR60** for the tightest clearances (0.35–1.1 m, 80 µm precision). [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid) [zivid](https://www.zivid.com/en/compare-and-select-3d)
3. **Zivid 2+ LR110** for the widest area per shot at 0.8–1.4 m (1.09 × 0.85 m at 1.1 m), on robots driving open floor beside the fuselage. [Wikipedia](https://en.m.wikipedia.org/wiki/Zivid) [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20LR110%20Datasheet.pdf)
- Ensenso N46/C67 is the alternate if quotes come in well below Zivid and Photoneo.

**World-pose tracking**
1. **TLS-anchored registration, which adds no extra sensors.**
   - Scan the hangar and object with the RTC360, then register every fine patch to that reference using ICP (iterative closest point) or feature matching.
   - Use passive spheres or coded targets on stands and floor; these do not count as sensors.
   - This gives the best pose per dollar. The weakness is featureless skin areas, which need overlap chains.
2. **Leica AT960-XR + T-Mac on the crane head.**
   - MPE 15 µm + 6 µm/m with ±0.01° rotation. [exactmachineservice](https://www.exactmachineservice.com/assets/pdfs/hexagon-at960-tracker-brochure.pdf)
   - A 0.01° rotation error at a 1.5 m sensor lever arm is about 0.26 mm (calc), which fits easily in the 3 mm budget.
   - The 6DoF volume is 60 m in diameter, so plan 2–3 tracker stations to cover a 108 m diagonal. [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960) [naic.nrao.edu](https://naic.nrao.edu/arecibo/phil/hardware/lasertracker/Hexagon_MI_AT960_Brochure_EN.pdf.pdf)
   - Used trackers cost $16.9k–$74.9k; the T-Mac price is quote-only. [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960) [dotsurveying](https://dotsurveying.com/laser-tracker) [ec21](https://www.ec21.com/product-details/Used-Leica-Absolute-Tracker-AT960--11606805.html)
3. **API Radian Pro + Smart Track Sensor.**
   - 50 m operating radius; 0.005° angular accuracy. [services.apimetrology.com](https://services.apimetrology.com/measurement/smart-track-sensor/)
   - All prices are quote-only.
- **Reject:** FARO Vantage 6Probe (6DoF only to 15 m) [media.faro.com](https://media.faro.com/-/media/Project/FARO/FARO/FARO/Resources/2_TECH-SHEET/TechSheet_Vantage-with-6Probe/TechSheet_Vantage_6Probe_ENG.pdf?rev=9474399463d34e088ed8b38a1820ae28) and mocap arrays (every camera counts).
- **Offline option:** ZEISS TRITOP photogrammetry (offline, 0.2 mm in 10 × 5 × 5 m on legacy specs) is useful for surveying a passive target network beforehand, but it cannot give live pose. [mcae](https://www.mcae.cz/wp-content/uploads/2020/10/TRITOP_EN_RevH.pdf)

### 5. Estimated sensor-only BOMs

These use verified distributor, list or used prices. Zivid units are shown as alternatives at quote. Tracker 6DoF targets (T-Mac/STS) are excluded and quote-only. All totals are estimates.

**Small — 7 sensors**

| Qty | Item | Role | Unit $ (low–high) | Subtotal $ |
|---|---|---|---|---|
| 1 | Leica RTC360 (used/dealer) | Search + reference + pose anchor | 38,273–41,568 | 38,273–41,568 |
| 2 | Photoneo MotionCam-3D Color S+ (or Zivid 2+ MR130 at quote) | Crane fine | 15,540–16,050 | 31,080–32,100 |
| 4 | Photoneo MotionCam-3D Color M (one per robot) | Ground fine | 16,270–19,404 | 65,080–77,616 |
| **7** | | | | **≈134,400–151,300** |

With a new RTC360 (indicative ~$80k, quote required), the total rises to about $176k–$190k. [aniwaa](https://www.aniwaa.com/buyers-guide/3d-scanners/terrestrial-laser-scanners-long-range/)

**Medium — 13 sensors**

| Qty | Item | Role | Subtotal $ |
|---|---|---|---|
| 1 | Leica RTC360 | Search/reference | 38,273–41,568 |
| 1 | Hesai XT32 | Crane safety/search | 3,500–6,250 |
| 1 | Leica AT960-XR (used to dealer; + T-Mac quote) | Crane pose | 16,900–74,900 |
| 4 | MotionCam-3D Color S+ (or Zivid MR130) | Crane fine | 62,160–64,200 |
| 6 | MotionCam-3D Color M (5 robots; one carries 2) | Ground fine | 97,620–116,424 |
| **13** | | | **≈218,500–303,300 + T-Mac** |

**Large — 19 sensors (1 slot spare)**

| Qty | Item | Role | Subtotal $ |
|---|---|---|---|
| 2 | Leica RTC360 (or 1 × RTC360 + 1 × BLK360 G2 at $28,665 list) | Search/reference, both hangar halves | 76,546–83,136 |
| 1 | Hesai XT32 | Crane safety | 3,500–6,250 |
| 1 | Leica AT960-XR (+ T-Mac quote) | Crane pose | 16,900–74,900 |
| 6 | MotionCam-3D Color S+ / Zivid MR130 / Zivid 3 XL250 mix | Crane fine | 93,240–96,300 |
| 9 | MotionCam-3D Color M / Zivid MR60 mix (6 robots) | Ground fine | 146,430–174,636 |
| **19** | | | **≈336,600–435,200 + T-Mac** |

Carriers are extra. Using the low-to-high distributor prices for Husky A300 ($19k–$29k) or Ranger Mini 3.0 ($10.8k–$17.5k), 4–6 bases add roughly $43k–$176k. [robofy](https://robofy.world/robots/clearpath-robotics-husky-a300) [roboticscenter](https://www.roboticscenter.ai/store/product/clearpath-robotics-clearpath-husky-a300) [robotlab](https://www.robotlab.com/store/ranger-mini-for-research/) [robotsinternational](https://www.robotsinternational.com/Agilex-RANGER-MINI-3.htm) MiR and OTTO are quote-only.

**Scan-time illustration (assumption-driven, not measured):**
- If the object has about 1,000 m² of surface, each shot nets about 0.4 m² after 30 % overlap, and each stop-and-shoot cycle takes about 5 s, then 10 parallel fine heads need about 21 min.
- MotionCam heads scanning in motion could cut this substantially.
- The TLS search adds about 2 min per setup.

### 6. Unknowns needing vendor quotes or organizer clarification

**Vendor quotes**
1. Zivid 2+ MR130/LR110/MR60 and Zivid 3 XL250 unit prices, multi-camera triggering and projector interference handling. No public price was found.
2. Ensenso N46 and C67 prices and accuracy specs for configurations at a 1–2 m working distance.
3. Leica T-Mac, API STS and FARO 6Probe prices, plus confirmed 6DoF range, since the diameter-versus-radius wording differs across sources.
4. New-unit pricing for Leica RTC360 and FARO Focus Premium Max. Several web listings ($17k–$22k "new") look unreliable. [stratosprecision](https://stratosprecision.com/products/Leica-RTC360-3D-Laser-Scanner-Kit.html) [globalcapitalpower](https://www.globalcapitalpower.com/product/faro-focus-premium-max-400m/)
5. MiR250, MiR600, OTTO 100 and Boston Dynamics Spot pricing. Current Jackal/Ridgeback availability under Rockwell.
6. Keyence LJ-X8000, SICK picoScan150/multiScan100, Orbbec Femto Bolt and ZED 2i specs. These were not verified in this pass.
7. URDF/CAD licenses. Zivid publishes STEP/STL with FOV, but no license was stated; others were not verified. [zivid](https://www.zivid.com/downloads)

**Organizer clarification**
1. Does an active 6DoF target (T-Mac, STS, 6Probe), which has LEDs or sensors inside, count as a perception sensor, or only the tracker?
2. Can TLS points count in the final cloud if they fall within 3 mm, and are mixed-pixel outliers within 100 mm penalized through RMS?
3. Aircraft surface finish (bare metal, gloss paint), hangar ambient lighting and floor flatness. These drive structured-light noise and AMR choice.
4. Minimum ground clearance under the object and whether robots may pass beneath it.
5. Whether passive targets may be placed on the object itself or only in the hangar.
6. How scan time is counted (setup, warm-up, TLS setups) and whether crane motion limits are given.

## Caveats
- **Unverified spec sources.** Several specs come from distributors or secondary sites rather than primary datasheets, and are flagged in the tables. Examples are the Trimble X7 accuracy and the Photoneo MotionCam accuracy tables.
  - Vendor noise figures are typical values at 0 lux or on 90 % reflectivity targets. Expect worse on glossy aircraft skin and under hangar lighting; Zivid publishes precision-versus-ambient-light curves for this reason. [zivid](https://www.zivid.com/hubfs/User%20guides%20and%20datasheets/Zivid%202+%20MR130%20Datasheet.pdf)
- **Price conflicts.**
  - Husky A300 is listed at $19k–$30k depending on source. [robofy](https://robofy.world/robots/clearpath-robotics-husky-a300) [robotomated](https://robotomated.com/explore/construction/clearpath-husky-a300)
  - Ranger Mini 3.0 is listed at $10.8k–$31k. One listing pairs $31,000 with an implausible 10 kg payload. [robotlab](https://www.robotlab.com/store/ranger-mini-for-research/) [roboticscenter](https://www.roboticscenter.ai/hardware/agilex-ranger)
  - Laser tracker listings range from $3.7k (likely scams) to $74.9k. [dotsurveying](https://dotsurveying.com/laser-tracker/leica-absolute-tracker-at960) [superindotech](https://www.superindotech.com/leica-geosystem) [dotsurveying](https://dotsurveying.com/laser-tracker) [superindotech](https://www.superindotech.com/laser-tracker)
  - I used only plausible dealer and distributor figures and labelled them.
- **Range-definition conflict.** AT960 6DoF range is given as 60 m diameter in the brochure but 25 m in a user manual. [naic.nrao.edu](https://naic.nrao.edu/arecibo/phil/hardware/lasertracker/Hexagon_MI_AT960_Brochure_EN.pdf.pdf) [metrica](https://www.metrica.gr/wp-content/uploads/Leica-AT-AT930-AT960-Man.-1.2.pdf) Confirm with Hexagon before planning station counts.
- **Calculated values.** Point-spacing values marked "calc" are geometric pixel footprints. Effective resolution after filtering, especially for stereo, is coarser.