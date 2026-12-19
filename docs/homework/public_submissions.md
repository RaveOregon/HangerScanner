# Public Hangar Scan Challenge submissions: survey

Date of survey: 2026-12-18. Method: public GitHub search/API, public README text and file trees only. No credentials, no private resources. No code, mesh or text copied. Participant repos carry no license (see below), so treat them as all-rights-reserved ideas to study, not reusable code. Structured data: `public_submissions.csv` (same folder).

## Searches run (exact)

GitHub repository search API (`https://api.github.com/search/repositories?q=...`):
- `hangar scan challenge` (2 hits), `"hangar scan" GMR` (2 hits), `hangar scan challenge in:readme` (several hits, 10 relevant), `"hangar scan" lidar aircraft` (1), `gmr hangar scan` (2), `hangar scan aircraft registration icp` (0), `graymatter hangar` (2), `hanger scan challenge` (2, the misspelling), `hangar_scan stl ply lidar` (0), `hangar-scan gmr`, `hangar scan gray matter` (0).
- GitHub code search needs authentication (HTTP 401), so it was not used.
- GitLab projects API: `hangar-scan`, `hangar scan challenge`, `hangar scan gmr`: 0 results.
- Hugging Face Spaces API: `hangar scan challenge` found `swward/hangar-scan-challenge`; `graymatter hangar` 0.
- Web search: "GrayMatter Robotics Hangar Scan Challenge rules code similarity duplicate submissions compared" and "Hangar Scan Challenge GMR write-up blog submission lidar crane": nothing relevant (unrelated pages only).
- Limits: the unauthenticated GitHub API was rate-limited partway (HTTP 403), so repo creation dates for S8 to S12 and S13's contents were not read. READMEs for S8 to S12 were read via raw.githubusercontent.com.

## What is public

Thirteen public repos exist, all created or pushed between 2026-12-02 and 2026-12-18, mostly Python. No blog or write-up outside the repos was found. Every repo's license field is empty except PalmCoast's Hugging Face card (MIT). Several include third-party meshes under BSD-3 (Clearpath, DFKI mir_robot) with licenses alongside; those are separate from the participants' code.

| ID | Repo | Hardware class | Headline claim (from README) |
|---|---|---|---|
| S1 | [mikiye2k/hangar-scan](https://github.com/mikiye2k/hangar-scan) | 13 fixed FARO + 1 Husky | 98.4% within 10 mm, 56.9% within 3 mm, 24.4 min, ~$510k |
| S2 | [revanthavulapati1-wq/hangar-scan](https://github.com/revanthavulapati1-wq/hangar-scan) | 2 Husky+FARO mast, crane FARO | 88.1% within 3 mm, 76.5 min, ~$275.6k |
| S3 | [xylosedai/hangar_scan_challenge](https://github.com/xylosedai/hangar_scan_challenge) | 4 Husky+FARO, 8 fixed FARO | no numbers in README |
| S4 | [YogeshGutta01/hangar-scan](https://github.com/YogeshGutta01/hangar-scan) | 6 Livox search, 3 Leica RTC360 | 78.1% within 3 mm, 30.4 min, $319.8k |
| S5 | [dzavrack/graymatter-hangar-scan](https://github.com/dzavrack/graymatter-hangar-scan) | 10 Livox, 2 Zivid on arms (floor + crane), 2 laser trackers | 90.1% within 3 mm, 5 h 27 min |
| S6 | [PalmCoast/Gray-Matter-Challenge](https://github.com/PalmCoast/Gray-Matter-Challenge) | 5 to 11 Leica RTC360 (catwalk, crane, 2 MiR250) | no numbers in README |
| S7 | [abdullah50053/gmr-challenge](https://github.com/abdullah50053/gmr-challenge) | Livox + FARO + Zivid arm + Jackal + drone | $629k, 18 sensors |
| S8 | [DJH333/hangar-scan](https://github.com/DJH333/hangar-scan) | 10 Leica BLK360 + Hesai lidars + 2 Husky | 99.63% within 100 mm, 18.4 mm RMS |
| S9 | [Vjkg-07/Hanger-Scan-Challenge](https://github.com/Vjkg-07/Hanger-Scan-Challenge) | gantry-style crane + 2 MiR250, Leica RTC300 | 72.4% within 3 mm, 10.3 min, $345k |
| S10 | [obiedeh/hangar-scan](https://github.com/obiedeh/hangar-scan) | 7 sensors | 78.9% within 3 mm, 20.4 min |
| S11 | [lchin10/hangar-scan](https://github.com/lchin10/hangar-scan) | 11 low-cost lidars, $93k | 99.4 to 99.8% within 100 mm, ~3 to 4 min |
| S12 | [TechIntegrationLabs/graymatter-hangar-scan](https://github.com/TechIntegrationLabs/graymatter-hangar-scan) | rovers + crane cluster, 7 sensors | 94.8% within 3 mm, 0.55 mm RMS |
| S13 | [swward/hanger-scan-challenge](https://github.com/swward/hanger-scan-challenge), [HF Space](https://huggingface.co/spaces/swward/hangar-scan-challenge) | unknown | not reviewed |

Per-entry detail (author, license, search, sensor simulation, pose estimation, registration, stack, ideas) is in the CSV. Caution: all results are self-reported in each README, simulated, on the organizers' sample 787-10, and not independently reproduced here. Metrics differ (3 mm vs 10 mm vs 100 mm coverage), so rows are not directly comparable.

Provenance notes: S8 states that an AI assistant wrote its code under human direction and cites Rule 14 as permitting AI tools ([README](https://github.com/DJH333/hangar-scan)). S12 names its candidate and a unique ID ([README](https://github.com/TechIntegrationLabs/graymatter-hangar-scan)). S5 says it is an interview take-home ([README](https://github.com/dzavrack/graymatter-hangar-scan)). Our workspace holds no copy of the rules; rule numbers cited here (7, 8, 12, 14, 17) come from those READMEs.

## Organizers' duplicate-code comparison

I found no public statement of it. Neither web search nor the repos mention how or whether organizers compare submissions. The task brief says organizers do this; I could not verify its mechanism, scope or threshold from public sources. Practical consequence: the public repos above are visible to the organizers' tooling and to us, so anything resembling their structure, naming or text would be a risk. Several READMEs share near-identical architecture phrasing around "truth / pipeline separation" (Rules 7, 8, 12), which is likely driven by the challenge rules, not copying; do not mirror those folder names or wording beyond what the rules require.

## Comparison and patterns

- Hardware: nearly everyone mixes fixed catwalk/wall sensors for search, ground robots (Husky A300 or MiR250 with mast or lift) for undersides, and a crane-mounted head for tops. Only S5 and S7 use Zivid-class structured-light cameras on arms; S5 pairs them with laser trackers, S7 adds a drone and a Jackal for undersides. None uses a ring of cameras on the crane like our plan, so that part is not matched in public.
- Search: fixed-lidar background subtraction against the published hangar model (S1, S2, S4, S11). Cheap and fast; S11 reports about 4 s.
- Pose: two schools. Survey-sphere or target resection (S1, S2, S7, S9, S12) and ICP to the hangar STL (S2, S4). S2 combines both with an accept gate.
- Planning: greedy next-best-view by new surface per unit time (S2, S4, S6). Unknown space treated as occupied for ground driving (S2, S4).
- Presentation: three.js replays with URDF models, live and background run modes, fast-forward, and a hosted link (S1, S2, S4, S5, S9, S10, S11).
- Score spread (self-reported, 3 mm coverage on the 787): 56.9% to 94.8%, time 10 min to 5.5 h, cost $93k to $629k. The entries with the highest 3 mm coverage are slow: S12 (94.8%, 122 min) and S5 (90.1%, 327 min). Among entries with a 3 mm figure, S1 (56.9%, 24.4 min), S9 (72.4%, 10.3 min) and S10 (78.9%, 20.4 min) are fast but lower, so high 3 mm coverage in under about 30 minutes is not claimed by any entry read.

## Design lessons (to reimplement independently)

1. Gate every registration: accept a scan only if map fit is good, several surveyed fiducials agree, and the result is near the robot's own prior (idea from S2).
2. Use fiducials plus hangar ICP together; fiducials remove drift, ICP covers views with few targets.
3. Build an edge-case object suite early: objects near walls or under the crane, low floor clutter, overhangs, thin parts (S1, S12). Add an ablation per sensor so each BOM line is justified (S1 removed roof scanners to show effect).
4. Report a "most possible" visibility ceiling per object next to coverage so floor-contact faces do not look like failures (S11, S12).
5. Reproduce the organizers' sample score with our own scorer as a calibration check (S7).
6. Run each case over several seeds and report spread (S8); publish wall time and peak memory per environment (S10), since long runs and memory are common failure risks (S12 took 369 min wall clock).
7. Plan a second round from first-round coverage gaps for undersides (S4) and keep a battery return-to-dock reserve (S1).
8. Make long runs resumable with checkpoints (S8) and stream large point clouds to disk in tiles (S4, S7).
9. Provide both hosted and local routes with a downloadable run report, collision log and replay (S1, S9).
10. Disclose authorship and AI use plainly, as S8 does, in line with Rule 14 as cited there.

Not found: any other write-ups, forks with distinct work, GitLab entries, or public statements from the organizers.
