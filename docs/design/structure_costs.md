# Layout H: Structures Cost Draft

Status: DRAFT. Fills the "Structures allowance: TBD, $0" line in `docs/submission/bom_draft.md` for candidate layout H. **No hardware is selected.** This file does not edit the BOM. Prices are USD.

Layout H: 13 units. 1 TLS, 1 safety lidar, 1 laser tracker + 6DoF target, 4 crane structured-light sensors on one rigid head, 6 ground structured-light sensors on 5 low AMRs.

## Honest limits of this draft

- Almost every price is **[E]**: our estimate, no source. Do not read it as a quote.
- Vendor pages for extrusion, PoE switches, enclosures and AMR docks would not load (404, 403 or timeout) in this session. So no new **[V]** price was seen.
- One fact is sourced: the AT960 6DoF range is 10, 20, 40 and 60 m for SR, MR, LR and XR. Source: [dotsurveying AT960 page](https://www.dotsurveying.com/laser-tracker/leica-absolute-tracker-at960).
- `data/official/sample-bom.pdf` is compressed. It could not be read as text here with the tools at hand. How GMR priced its structures is **not checked**. The only GMR-derived number in our files is the $38,000 crane head allowance, already in the BOM. It is not repeated below.
- Labels: **[V]** seen on a vendor page. **[E]** our estimate. **[Q]** quote only.

## Structures table

| # | Structure | Qty | Unit low | Unit high | Line low | Line high | Basis | Source |
|---|---|---|---|---|---|---|---|---|
| 1 | Crane sensor-head frame: aluminium extrusion (low) or carbon tube and machined plates (high), 4 sensor mounts, dowelled so the sensor poses stay fixed | 1 | 3,000 | 9,000 | 3,000 | 9,000 | Rigid frame under a few metres of span. Carbon and machined plates cost more. Calibration of mount offsets is labour, not counted. | [E] |
| 2 | Hoist / cable interface: swivel, quick-release, load cell, hook adapter | 1 | 1,500 | 5,000 | 1,500 | 5,000 | Standard rigging parts. High means a rated, certified lifting fixture. | [E] |
| 3 | Anti-sway: passive tag lines (low) or active gyro / controlled-moment unit (high) | 1 | 0 | 15,000 | 0 | 15,000 | In H the tracker measures head pose, so sway may be tolerable. Low assumes none is bought. | [E] |
| 4 | Tracker tripod / stand and mount plate, fixed height | 1 | 1,500 | 5,000 | 1,500 | 5,000 | Heavy survey or metrology stand. AT960 is under 14 kg (`hardware_shortlist.md`). | [E] |
| 5 | Surveyed target network: 1.5 in magnetic nests and spheres, 12 to 24 | 12 to 24 | 150 | 200 | 1,800 | 4,800 | Low is 12 at 150. High is 24 at 200. | [E] |
| 5b | Printed fiducial tags and mounts, about 40 | 40 | 5 | 15 | 200 | 600 | Printed and mounted on hangar walls or floor. | [E] |
| 6 | AMR sensor masts and mounts | 5 | 600 | 2,000 | 3,000 | 10,000 | One per AMR. One AMR carries 2 sensors. Height must keep the sensor within the clearance limit (see note below). | [E] |
| 7 | AMR charging docks | 5 | 800 | 2,500 | 4,000 | 12,500 | Ranger Mini 3.0 charges in about 1.5 h (`hardware_shortlist.md`). Dock may be a charger plus contacts. | [E] |
| 8 | Industrial PoE / PTP switch (managed, 10GigE uplink) | 1 | 1,500 | 6,000 | 1,500 | 6,000 | Needed for sensor timing. | [E] |
| 9 | Cabling: crane festoon or drag chain, shielded Ethernet, power, strain relief | 1 | 2,000 | 8,000 | 2,000 | 8,000 | Hangar crane run length is not known. | [E] |
| 10 | Junction boxes and enclosures | 4 | 150 | 500 | 600 | 2,000 | Head, tracker, TLS, charging area. | [E] |
| 11 | Safety lidar mount (Hesai XT32) | 1 | 300 | 1,000 | 300 | 1,000 | Bracket on the head frame. | [E] |
| 12 | DC-DC converters and fusing for AMR sensors | 5 | 100 | 300 | 500 | 1,500 | 24 V sensor feed from the AMR battery. | [E] |
| | **Subtotal without compute** | | | | **19,900** | **80,400** | | |
| 13 | Crane-head edge compute (industrial PC or Jetson-class) | 1 | 2,000 | 6,000 | 2,000 | 6,000 | Runs sensors, timestamps and lidar on the head. | [E] |
| 14 | AMR edge PCs | 5 | 800 | 2,000 | 4,000 | 10,000 | One per AMR for sensor capture. | [E] |
| 15 | Base-station GPU workstation | 1 | 4,000 | 10,000 | 4,000 | 10,000 | Registration and storage. | [E] |
| | **Compute subtotal** | | | | **10,000** | **26,000** | | |
| | **Structures total (with compute)** | | | | **29,900** | **106,400** | | |

The BOM exclusions list compute separately. Use the "without compute" subtotal if compute stays outside the BOM.

## Premium items

- Anti-sway (item 3) is the largest swing: $0 to $15k. H does not need it if tracker pose is good enough. Decide after the pose test.
- Next are AMR docks (item 7) and AMR masts (item 6), at up to $12.5k and $10k. Both scale with the AMR count.

## Crane-head payload effect

All weights are **[E]**. The crane payload limit is not known.

- 4 sensors at 1.0 to 1.3 kg: about 4 to 5 kg (`hardware_shortlist.md`).
- Frame, mounts and rigging: 6 to 15 kg.
- Head compute, switch, cable: 3 to 6 kg.
- Safety lidar and 6DoF target: weights not checked.
- Structure and sensor total: about 15 to 30 kg, before the lidar and target. This comes on top of the crane head carrier in the $38,000 allowance.

Check against the hangar crane rating and the sway limit before freezing H.

## Other notes

- Height conflict: a 0.36 m sensor height is above the 0.3 m clearance assumption (see `hardware_shortlist.md`). The mast design in item 6 must fix this, or the clearance value must be measured.
- Tracker range: the AT960 6DoF range is 20 m for MR and 60 m for XR ([dotsurveying](https://www.dotsurveying.com/laser-tracker/leica-absolute-tracker-at960)). The 80 x 72 m hangar may need the XR or a second station. A second station would add a stand and nests.
- Labour for installation, survey of the target network, and mount calibration is not in this table.

## Effect on the BOM

Replace "TBD, $0" with $19,900 to $80,400 (compute outside the BOM) or $29,900 to $106,400 (compute inside).
