# Questions for the GMR organizers

Status: draft for review. Nothing here has been sent. Ordered by how much the answer changes the design. Sources: `docs/design_decision.md` and the three saved reports in `docs/design/external_reports/`.

Layout names: **Small** (about 7 sensors, crane-led), **Medium** (about 13), **Large** (about 19, crane plus 4-6 ground carriers plus wide search). "Tracked" means laser-tracker-referenced pose (world_frame_tracking.md). "Untracked" means tags, floor, kinematics and ICP only.

## Top questions

### 1. Does an active 6DoF target count as a sensor?
Question: A 6DoF tracker target (Leica T-Mac, API STS, FARO 6Probe) has LEDs or sensors inside. Does the target count toward the 20-sensor limit, or only the tracker?
- Why it matters: Continuous tracking of 1 crane head plus 6 robots needs about 7 trackers. If targets count as well, the Large layout exceeds 20 and the fast tracked option is out.
- Default: Count the target and the tracker as sensors, and budget for both.
- Affects: Tracked vs untracked pose option; Medium and Large sensor counts.

### 2. Do robot navigation and safety lidars count as sensors?
Question: Do lidars used only for robot navigation, safety stops or localization, including those built into commercial AMRs (for example MiR250, OTTO 100), count toward the 20 sensors?
- Why it matters: Each ground carrier carries one or more safety lidars. With 4-6 carriers, this can consume 8-12 of the 20 slots.
- Default: Count every lidar that is not built into an off-the-shelf carrier. Count built-in safety lidars only if the organizers say so, and plan a layout that still works if they count.
- Affects: Number of ground carriers (4-6 vs 2-3); Medium vs Large.

### 3. Can TLS points count in the final cloud?
Question: Can points from a terrestrial laser scanner (for example Leica RTC360, 1.9 mm at 10 m) go into the scored cloud when they are within 3 mm? Are stray points within 100 mm penalized through RMS?
- Why it matters: A TLS could serve as search, pose reference and top-surface scanner in one slot. If not allowed, it is search-only and fine coverage must come from close-range sensors alone.
- Default: Treat TLS as search and pose only. Final cloud comes from close-range structured-light sensors.
- Affects: Wide-search sensor count (2-4); crane sensor count.

### 4. How is the score computed: alignment and RMS?
Question: Does the scorer align our cloud to the reference (ICP or fixed frame)? If aligned, is the transform free (6DoF) or constrained? Is RMS computed over all points or only over inliers within a threshold, and what happens to points beyond 100 mm and to reference areas with no points?
- Why it matters: With a free alignment, only relative accuracy between scans matters and 3 mm becomes much easier. With a fixed world frame, tracker-grade world-frame registration is needed (only trackers fit 2 mm p95).
- Default: Assume a fixed world frame and a hard 3 mm RMS on inliers, with coverage counted within 3 mm.
- Affects: Tracked vs untracked pose option. This is the largest cost driver (about $0.2-2.0M for metrology).

### 5. May passive targets be placed in the hangar?
Question: May we place fixed reference targets (spheres, tags, retroreflector nests) on the floor, walls and ceiling before the run? May we put any on the object, even temporarily? How is their placement time counted?
- Why it matters: A surveyed nest network is the basis of the lowest-cost registration option. Without it, pose depends on SLAM, ICP and tags, which are cm-class.
- Default: Fixed targets on the floor, walls and ceiling only, none on the object, placed during setup time.
- Affects: Tracked vs untracked pose; Small and Medium layouts.

### 6. How much clearance is there around and under the object?
Question: What is the minimum ground clearance under the object, and may a robot go under it? What is the nearest allowed approach distance to any surface? Is a human or the organizers' staff in the hangar during the run?
- Why it matters: A 300 mm deck carrier cannot scan an underside with less clearance, and unknown space under the object is a collision risk. This decides whether the ground layer pays for itself (drop it if it adds fewer than 5 points over crane plus fixed sensing).
- Default: Robots stay outside the footprint unless the underside clearance is at least 1 m. Staged entry with a fast stop. No people in the area.
- Affects: Ground carrier count and height; crane-only vs crane-plus-ground.

### 7. What are the surface finish, ambient light and floor?
Question: What is the object's finish (bare metal, gloss paint, matte, transparent parts)? What is the lighting (windows, sunlight, hangar lamps)? What is the floor (flatness, slope, joints, epoxy, drains)?
- Why it matters: Gloss and bare metal raise structured-light noise and dropouts. Strong ambient light limits the sensor choice. A rough or sloped floor limits carrier choice and floor-based pose.
- Default: Assume satin paint, controlled indoor lighting, a flat floor within 5 mm over 3 m. Choose sensors rated for ambient light and carry a matte spray fallback if allowed.
- Affects: Sensor class; carrier choice; floor-referenced pose.

### 8. Setup time and scan time: what is measured and what is the limit?
Question: Is the time limit counted from the first scan motion or from power-on? Is setup, calibration, target placement or sensor warm-up (about 10 min for some structured-light sensors) outside the clock? Is the 30 min a hard limit or a ranking target?
- Why it matters: Continuous scanning may fit the target on Small or Medium layouts, while stop-and-go may not (estimates: crane-bound about 43 min Medium, 110 min Large, continuous). Setup boundary decides whether stop-and-go with trackers is possible.
- Default: Clock includes everything after the object is placed. Warm-up and calibration are inside it. The target is 30 min.
- Affects: Continuous vs stop-and-go; Medium vs Large.

### 9. What is the maximum object size, and is it known in advance?
Question: What are the maximum length, span, height and weight? Is the object's position and orientation known, or fully unknown? Can there be more than one object, or a non-aircraft shape?
- Why it matters: The crane-bound time grows steeply with area (about 11 min Small, 43 min Medium, 110 min Large). Height sets the standoff, and tracker orientation error grows with distance (0.35 mm at 2 m, 5.2 mm at 30 m).
- Default: Design for the 80 x 72 x 31 m hangar volume with an object up to about 40 m wingspan and 10 m tall, unknown pose.
- Affects: Small vs Medium vs Large layout.

### 10. What can the crane and carriers do?
Question: Is a crane available, with what travel envelope, speed limit, load, and mounting rules? Are there restrictions on robot speed, mass, batteries, wireless network or sensor lasers (eye safety class)?
- Why it matters: The method depends on an overhead carrier for upper surfaces. If it cannot be used, the design becomes ground-only plus TLS.
- Default: A crane or gantry that we provide ourselves, at most 0.5 m/s while scanning, Class 1 or Class 2 lasers only.
- Affects: Crane-plus-ground vs ground-plus-TLS; Small layout.

## Top five (send first)

1. Does an active 6DoF target count as a sensor? (Q1)
2. Do robot navigation and safety lidars count? (Q2)
3. How does the scorer align and compute RMS? (Q4)
4. Can TLS points count in the final cloud? (Q3)
5. May passive targets be placed, and is setup time outside the clock? (Q5, Q8)

## FAQ review (2026-12-18)

The FAQ and brief already cover these points, so they do not need separate
questions:

- One commercial product counts as one sensor. Built-in IMUs, GPS receivers
  and cameras do not add sensors. Fixed survey markers do not count.
- Fiducials and support structures may be added to the scene and listed in
  the BOM. Our default remains hangar-only targets, not targets on the object.
- Object surfaces are plain and matte.
- Any platform combination is allowed, including a crane or gantry. Real
  product models, actual motion limits and collision logging are required.
- Points from any simulated sensor can enter the cloud when they come from
  a configured sensor measurement. TLS points are not excluded by the rules.

## Questions to send

1. Does the scorer align the submitted cloud to the reference, or must it
   already be in the fixed world frame? If it aligns, is the transform free?
   Is RMS computed over all points or only inliers, and how are points beyond
   100 mm treated?
2. What are the maximum object length, span, height and weight? Can the
   object be elevated or hung, and are all surfaces including floor-contact
   faces scored?
3. What minimum clearance exists beneath the object, and may robots enter
   that space? May passive targets be attached to the object, or only to the
   hangar?
4. Does the scan clock include setup, calibration, target placement and
   sensor warm-up, or only scanning motion and capture?
5. What ambient lighting should the sensors expect? The FAQ specifies plain
   matte surfaces but not lighting.
6. Only if we use an active 6DoF target: please confirm that a separately
   purchased active target counts as one commercial product and that the
   tracker counts separately. Built-in AMR safety sensors follow the FAQ's
   installed-component rule unless the organizers say otherwise.
