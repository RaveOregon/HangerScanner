# Corner search: fixed upper-corner camera(s) to find the object at t=0

Date: 2026-12-19. Verdict: **NO-GO for this submission. Future work.** Wrap-up written on the owner's order to submit
tonight. Almost nothing was run: one camera simulation (cube only) and arithmetic. No integration.py patch exists, and
none is needed for tonight.

## 1. Idea
A cheap fixed 4K camera in 1 or 2 upper corners takes one image at t=0. Subtract the stored empty-hangar image. The
changed pixels give a rough box (the object's place). The TLS search and the second sweep then work in that box only.

## 2. Camera and price
| Item | Value | Source |
|---|---|---|
| Camera (industrial, PoE) | Basler ace 2 a2A3840-13gcPRO, GigE with PoE, 3840 x 2160 (8.3 MP), 2 um pixel, 7.7 x 4.3 mm sensor, 13 fps, 3.3 W | [Edmund Optics listing](http://www.edmundoptics.com/p/basler-ace2-a2a3840-13gcpro-color-gige-pro-camera/44080/?PrintPDF=true) |
| Camera price | **$610** each | same listing |
| Lens for 90 deg HFOV | f = 3.85 mm on this sensor (a 4 mm C-mount lens gives about 87 deg). **$150-300, my estimate, no quote** | not sourced |
| Cheap alternative | Hikvision DS-2CD2386G2-IU, 4K (8 MP) PoE turret, 2.8 mm lens, seller lists 111 deg HFOV. Price **not sourced** (roughly $200-400, my guess) | [seller listing](https://www.amazon.com/318netech-DS-2CD2386G2-IU-AcuSense-Darkfighter-Compatible/dp/B0BN1Q9FL2), [Hikvision](https://www.hikvision.com/europe/products/IP-Products/Network-Cameras/Pro-Series-EasyIP-/ds-2cd2386g2-i-u-/) |

BOM lines per camera (all but the camera are estimates, no quotes): camera $610, lens $150-300, IP housing $150-400,
PoE injector or switch port $100-300, Cat6 run and mount $100-300, one-time lift rental for the install. About
**$1.1k-1.9k per camera, $2.2k-3.8k for two**. Sensor count: 13 now, **14 with one camera, 15 with two** (cap 20, and
R4 counts physical products). The mount point must keep 1 m free of hangar structure: (-38.5, -34.5, 22 m) and
(38.5, 34.5, 22 m) have 1.24 and 1.28 m clearance on the official map (eave about 24.7 m). Spots at 20 m and 24 m
height at the same corners are blocked by structure.

## 3. Method (what the code does)
`prototype/experiments/corner_search_cam.py`:
1. Pinhole camera 3840 x 2160, 90 deg HFOV, at each corner, aimed at the floor centre.
2. Raycast a whole frame from the hangar mesh plus the object mesh. Lambert shading (ambient 0.3 + one tilted light
   0.7), object-cast shadows, hangar albedo 0.5, object albedo set per run, pixel noise 3 grey levels, a global gain
   change of 0.93.
3. The background is the same render without the object (the known map).
4. Detect: divide out the median gain, then mark pixels off by more than 4 sigma + 3%. Open, keep blobs of 5 px or more.
5. Backproject: a 0.5 m voxel grid (then 0.1 m around the hit). A voxel stays if, in every camera that sees it, it falls
   in a blob and lies in front of the empty-hangar depth. Box = AABB of the largest hull cluster + 0.5 m margin.
6. Truth is used only to render the image and to score the box afterwards. It never picks the box.

## 4. What was measured (one run, cube only)
`prototype/experiments/results/corner_search_cam_test.json`; object albedo 0.2 (dark), gain 0.93.

| Item | Result |
|---|---|
| Pixel on the floor at hangar centre | 29 mm across, 75 mm along the ray (range 56 m, elevation 23 deg) |
| Floor seen (2 m grid) | cam 1: 93%, cam 2: 94%, either: 100%, both: 87% |
| Cube, 2 cameras | detected, box 1.9 x 1.8 x 1.0 m, **contains the cube**, 27x the cube volume, centre error 0.65 m, 8 hull clusters (7 are ghosts) |
| Cube, 1 camera | box 20 m off, does not contain the cube. One camera gives no depth, so a ghost cluster won |

Not run: flat plate, table, L-shape, pole, cave; the same-albedo case; real lighting. Arithmetic for the flat plate
(1 m x 1 m x 2 cm), not a measurement: it spans about 460 pixels, so size is fine. It is seen only if it differs in
brightness from the floor. At the same albedo its top shades like the floor and its shadow is about 6 mm wide, so it is
invisible. With these thresholds a brightness difference of about 13% or more is needed (4 x 3 + 3% of about 120 grey
levels is about 16 levels). Treat the plate as the failure case until a run says otherwise.

## 5. Time saved: arithmetic
Pivot review (`docs/handoff/codex_pivot_review.md`): T = S + max(crane, slowest ground route).
Today S = 180 s plan + 543 s second sweep + search. Search = 3 stops x (30 + 60 + 8 + 10) s = 324 s, plus 178 m of
travel at 2 s/m = 356 s, so 680 s. S = 1,403 s = 23.4 min. Crane 38.1 min, ground 58-70 min, so T = 81-93 min.

| Step | Today | With a box | Saved |
|---|---|---|---|
| TLS search | 680 s (3 blind stops) | 1 stop 108 s, or 2 stops 108 x 2 + 76 m x 2 = 368 s | 312-572 s |
| Second sweep (543 s) | whole hangar | box only. On a 787 the aircraft box is about 68 x 60 x 17 m, 47% of the hangar volume | about 0-250 s on a 787, my guess |
| Ground bots pre-stage during the TLS scan | start after search | the planner still needs the search points before it plans, so little | about 0 |
| Planner work skipped | none counted | none counted | 0 |

New S = 831-1,091 s (13.9-18.2 min) with the sweep unchanged. T = 72-88 min. **Saves about 5-10 min of 81-93.** The
slowest ground route (58-70 min) is still the longest and still sets the total. The crane has 38 min, so a faster
search cannot move the bottleneck. The box is worth more on small objects than on a 787, which fills the hangar and is
found anyway.

## 6. Risks
- **Lighting:** a global change is divided out by the median gain. A local change (a door opens, a sun patch) makes
  false blobs. Shadows from the object itself add true pixels, so the box grows.
- **Crane or robots in view:** they change the image. Take the t=0 image with them parked, or mask their known pose.
- **Thin flat object, low contrast:** missed (section 4).
- **Single camera:** no depth. Two cameras give ghost clusters (7 for the cube). Pick the cluster nearest a floor point
  and keep all of them if unsure.
- **Wrong box:** fall back to today's full 3-station search. Check the TLS dome inside the box. If it finds nothing, run
  the full search. The cost is the camera time plus the full search, so the downside is small.
- **Blind zone:** a 90 deg x 58 deg view aimed at the centre misses the floor within about 18 m of the camera's own
  corner. The other corner covers it, with no hull there (87% of the floor is seen by both).

## 7. Eave-laser arithmetic: can an upper RTC360 credit the ground bots' 3 mm area?
Reach for 3 mm credit (`docs/design/crane_tls.md`): 8.67 m at the 6 mm @ 10 m setting, 17.3 m at the 3 mm @ 10 m
setting. The 787 mesh measures 68.3 x 60.1 x 17.0 m, centred on the origin, so its box spans x +-34.2, y +-30.1, z 0-17.
Corner at (-38.5, -34.5, 22):
- Nearest corner of the aircraft box (-34.2, -30.1, 17): sqrt(4.3^2 + 4.4^2 + 5^2) = 8 m. That point is empty air, not
  the aircraft.
- Wing tip (about x = -1, y = -30, z = 3.4): sqrt(37.5^2 + 4.5^2 + 18.6^2) = 42 m.
- Fin top (about x = -25, y = 0, z = 13): sqrt(13.5^2 + 34.5^2 + 9^2) = 38 m.
- Belly and the undersides: farther than 38 m, and the wings and body block the line.

The nearest real surface is about 35-40 m away, against a reach of 17.3 m. **The answer is no, and it is stronger than
expected: a corner laser reaches none of the aircraft at 3 mm**, not just the undersides. At 40 m the pitch at 3 mm @ 10
m is 0.3 mrad x 40 m = 12 mm. The ground bots' work (undersides, low sides) is lower and farther still. A corner laser can
do search and free-space only. `prototype/experiments/corner_search_laser_reach.py` repeats this on the aircraft proxy.
It was **not run**.

Corner-laser bracket and cabling (rough, no quotes): a wall or truss bracket plus a lift install is about $1k-3k per
corner. It needs mains power and Ethernet (or Wi-Fi) up at 22 m. Battery life of the RTC360 on a fixed mount was not
checked. A fixed RTC360 adds a unit ($73k-87k at dealers). It is not worth it for a search that costs 5-10 min.

## 8. Verdict
- **This entry: NO-GO.** Gain 5-10 min of about 85, the ground route still decides the total, and only the cube was
  tested. No code goes into integration.py or the planner.
- **Future work: GO as a small experiment.** Two $1.1k-1.9k cameras (about $2-4k) are the cheapest way to cut the blind
  search, and they help most on small objects. First steps: run the other five shapes at same and darker albedo,
  test the flat plate, add a fall-back switch to the full search.
- **Corner laser: NO-GO.** It does not reach the surfaces that cost time.

## 9. Files
- `prototype/experiments/corner_search_cam.py` (camera sim; run once, cube only)
- `prototype/experiments/results/corner_search_cam_test.json`
- `prototype/experiments/corner_search_laser_reach.py` (written, never run)

Not checked: five of six shapes, the flat plate, real camera noise and lenses, the 787 mesh, any BOM quote except the
$610 Basler camera.
