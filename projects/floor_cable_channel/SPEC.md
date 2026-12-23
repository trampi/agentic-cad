# Project Specification: `floor_cable_channel`

> **Created**: `2026-12-06` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A low-profile, segmented **floor cable cover** ("speed-bump" channel) for a flat 5.0 × 2.5 mm cable that runs diagonally (≈ 1270 mm) across a hallway parquet floor from a wall socket to a dresser.

Goals:
- **Hide** the cable and make it **foot-friendly**: as flat as possible with gentle side ramps so nobody trips or hurts their feet.
- **Reduce cable strain**: the cable can no longer be hooked by a foot; pinch ribs inside the segments and end caps grip it so a kick on the exposed ends can't drag it through the channel.
- **Floor-safe attachment**: "sandwich" method — low-tack painter's/washi tape on the parquet, thin double-sided tape on top bonding the flat underside of the part. Removal = peel the washi tape, no residue.
- **3D-printable in pieces** (Prusa Core One, 250 × 220 mm bed) in **wood-filled PLA**, joined by a single wide, drop-in filleted dovetail.

The route is a single straight diagonal line: only straight segments plus two tapered end caps that sit on open floor; the cable exits through the top of each end cap where the taper breaks through the groove roof.

---

## 2. Parts & Assembly Architecture

Coordinate system: run direction = **X**, channel width = **Y**, height = **Z** (bed at `Z = 0`).

| Part / Assembly | Output Files | Qty | Role & Key Features |
| :--- | :--- | :--- | :--- |
| `segment` | `build/segment.stl`, `build/segment.step` | 5 | Straight 230 mm channel. Single wide female dovetail socket at `X = 0`, male dovetail protruding past `X = L`. Pinch ribs inside the groove; flat underside. |
| `end_cap_male` | `build/end_cap_male.stl`, `build/end_cap_male.step` | 1 | 60 mm start cap (`X ∈ [-60, 0]`) with male dovetail at `X = 0` plugging into the first segment. Lengthwise taper to the floor; groove opens through the top so the cable exits. Pinch ribs grip the cable. |
| `end_cap_female` | `build/end_cap_female.stl`, `build/end_cap_female.step` | 1 | 60 mm end cap with female dovetail socket receiving the last segment's dovetail. Same taper, cable exit slot and pinch ribs. |
| `assembly` | `build/assembly.step`, `preview/assembly_*.png`, `preview/exploded.png`, `preview/underside.png` | — | Full 1270 mm run: male cap + 5 segments + female cap (`Assembly_FloorCableChannel`). `exploded.png` shows a demo chain (cap + 1 segment + cap); `underside.png` shows the female cap flipped (groove, pinch ribs, flat underside). |

Each printable part is exported as its own STL (no combined print beds).

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Cable Width | `cable_width` | `5.0 mm` | `--cable-width` | Flat cable width |
| Cable Height | `cable_height` | `2.5 mm` | `--cable-height` | Flat cable thickness |
| Groove Width Clearance | `groove_clearance_w` | `0.4 mm` | — | Total extra groove width (loose fit) |
| Groove Height Clearance | `groove_clearance_h` | `0.3 mm` | — | Extra groove height above cable |
| Roof Thickness | `roof_thickness` | `1.6 mm` | `--roof` | Material over the groove (bridged) |
| Shoulder Width | `shoulder_width` | `2.0 mm` | — | Full-height wall beside groove before ramp starts |
| Total Width | `total_width` | `45.0 mm` | `--width` | Overall Y width |
| Edge Height | `edge_height` | `0.6 mm` | — | Feathered outer edge thickness |
| Crest Fillet Radius | `crest_radius` | `10.0 mm` | — | 2D fillet softening the crest (shoulder/ramp corner) |
| Edge Fillet Radius | `edge_radius` | `0.5 mm` | — | 2D fillet on the outer top edge |
| Segment Length | `segment_length` | `230.0 mm` | `--segment-length` | Body length of a segment (excl. tabs) |
| Segment Count | `segment_count` | `5` | `--segments` | Segments in the run |
| End Cap Length | `cap_length` | `60.0 mm` | `--cap-length` | End cap body length |
| Cap Taper Length | `cap_taper_length` | `18.0 mm` | — | Lengthwise ramp at cap tip |
| Cap Tip Corner Radius | `cap_corner_radius` | `6.0 mm` | — | Plan-view rounding of cap tip corners |
| Dovetail Neck Width | `tab_neck_width` | `20.0 mm` | — | Central dovetail narrowest width at the root |
| Dovetail Head Width | `tab_head_width` | `25.0 mm` | — | Central dovetail widest width at the tip |
| Dovetail Reach | `tab_reach` | `9.0 mm` | — | Dovetail protrusion past end face |
| Dovetail Fillet Radius | `tab_fillet_radius` | `1.5 mm` | — | Corner fillet radius on dovetail tips (root `1.0 mm`) |
| Dovetail Clearance | `tab_clearance` | `0.2 mm` | `--tab-clearance` | Per-side clearance in socket |
| Cap Rib Count | `rib_count` | `2` | — | Pinch-rib pairs per end cap |
| Segment Rib Count | `segment_rib_count` | `4` | — | Pinch-rib pairs per segment |
| Rib Depth | `rib_depth` | `0.3 mm` | — | Per-side rib protrusion into groove |
| Rib Length | `rib_length` | `2.0 mm` | — | Rib length along X |

### Derived Properties (`@property` on `Config`)
- `groove_width = cable_width + groove_clearance_w` → `5.4 mm`
- `groove_height = cable_height + groove_clearance_h` → `2.8 mm`
- `height = groove_height + roof_thickness` → `4.4 mm`
- `shoulder_y = groove_width / 2 + shoulder_width` → `4.7 mm`
- `ramp_angle = atan((height − edge_height) / (total_width / 2 − shoulder_y))` → `≈ 12.0°`
- `dovetail_angle = atan((tab_head_width − tab_neck_width) / (2 · tab_reach))` → `≈ 15.5°` per side
- `pinch_width = groove_width − 2 · rib_depth` → `4.8 mm`
- `run_length = 2 · cap_length + segment_count · segment_length` → `1270 mm`
- `segment_print_length = segment_length + tab_reach` → `239 mm` (must be ≤ 250 mm bed X)
- `cable_exit_length` = length of open slot at each cap tip where the taper is below the groove height (≈ 7.6 mm-into-taper breakthrough → ≈ 10.4 mm slot)

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: All parts print with a completely flat underside at `Z_min == 0.0 mm` (`bed_flat == true`); only the cable groove opens downward.
2. **Support-Free**: Groove roof is a 5.4 mm bridge. Ramps are upward-facing slopes (no overhangs). Dovetail sockets are vertical through-cuts.
3. **Top Surface**: Flat crest at `Z = height` (`top_planar == true`) blending via 10 mm fillets into ≈ 12° ramps; outer edges feather to 0.6 mm with a 0.5 mm fillet.
4. **Joints**: Single wide central filleted dovetail (`20 → 25 mm` wide, `9 mm` reach, `Y ∈ [-12.5, +12.5]`) spanning the thickest central zone (wings remain `9.8–12.3 mm` wide on the female side), drops in from above, 0.2 mm clearance per side. Rounded corners (`R = 1.5 mm` tip, `1.0 mm` root) avoid stress concentrations in brittle wood-PLA. Not glued; floor tape holds the pieces down.
5. **Cable Retention**: 5.4 × 2.8 mm groove with pinch ribs narrowing it to 4.8 mm inside both segments (4 pairs) and end caps (2 pairs) — 0.2 mm interference on a 5.0 mm cable.
6. **Bed Fit**: `segment_print_length ≤ 250 mm` (Prusa Core One 250 × 220 mm).
7. **Material**: Wood-filled PLA (brittle): no thin cantilevered features; wide 20 mm central dovetail neck with filleted corners.
8. **CAD Exchange**: Clean analytical B-Rep surfaces exported as STEP (`AP214`).

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `segment`: `size_x == 239.0`, `size_y == 45.0`, `size_z == 4.4`, `bed_flat == true`, `top_planar == true`.
  - `end_cap_male`: `size_x == 69.0`, `size_y == 45.0`, `size_z == 4.4`, `bed_flat == true`.
  - `end_cap_female`: `size_x == 60.0`, `size_y == 45.0`, `size_z == 4.4`, `bed_flat == true`.
  - Derived: `ramp_angle ≈ 12°`, `run_length == 1270`, segment fits bed.
- **Visual Inspection (`preview/*_quad.png`)**:
  - **Isometric**: Smooth crest, filleted dovetail tabs/sockets, cap taper with open cable-exit slot.
  - **Top**: Tab/socket symmetry, groove centred.
  - **Front / Side**: Flat bed contact, 4.4 mm height, gentle ramps, cap lengthwise taper.
  - **Underside (`preview/underside.png`)**: Pinch ribs in the cap groove, completely flat underside (no tape cutouts).
