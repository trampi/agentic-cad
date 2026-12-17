# Project Specification: `hsw_ruler_pocket`

> **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A compact, slim, **100% support-free 2-piece Honeycomb Storage Wall (HSW)** vertical drop-in pocket for storing two folding/meter rulers side by side:
- **Ruler 1 (Left)**: `35.0 mm` wide × `17.0 mm` deep × `240.0 mm` high
- **Ruler 2 (Right)**: `25.0 mm` wide × `13.0 mm` deep × `130.0 mm` high

To guarantee **zero supports** and **optimal layer-line strength** on the compliant HSW snap beams, the design splits into two printable parts joined by a flush `45°` sliding dovetail:
1. **`hsw_plug`**: Prints flat on its dovetail base (`Z = 0`) so the RostaP-spec `19.70 mm` hex barrel, `0.80 mm` compliant flex beams, `0.80 mm` air gaps, and `20.75 mm` snap detents extrude vertically with continuous perimeter loops (`0°` overhang).
2. **`ruler_pocket`**: Prints upright on its flat floor (`Z = 0`) with a recessed bottom-entry `45°` dovetail slot (`45°` roof chamfer) in the back wall so the pocket slides down onto the mounted HSW plug and sits flush against the wall.

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `ruler_pocket` | `build/ruler_pocket.stl`, `build/ruler_pocket.step` | Dual-compartment slim pocket (`65.0 mm` tall, `2.0 mm` divider, `3.0 mm` floor) with a flush recessed `45°` blind dovetail slot in its `5.8 mm` back wall (`45°` support-free roof stop). |
| `hsw_plug` | `build/hsw_plug.stl`, `build/hsw_plug.step` | RostaP-spec compliant snap-fit flat-top HSW hex plug (`19.70 mm` flat-to-flat, `22.75 mm` point-to-point, `7.50 mm` depth, 6 flex beams + `20.75 mm` snap detents) integrated onto a `3.5 mm` thick `45°` dovetail slider base. |
| `assembly` | `build/assembly.step` | Combined mated assembly (`Assembly_HSW_RulerPocket`) for Autodesk Fusion inspection. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Ruler 1 Width | `ruler1_width` | `35.0 mm` | `--r1-w` | Width of the larger meter ruler |
| Ruler 1 Depth | `ruler1_depth` | `17.0 mm` | `--r1-d` | Depth/thickness of the larger meter ruler |
| Ruler 2 Width | `ruler2_width` | `25.0 mm` | `--r2-w` | Width of the smaller meter ruler |
| Ruler 2 Depth | `ruler2_depth` | `13.0 mm` | `--r2-d` | Depth/thickness of the smaller meter ruler |
| Pocket Clearance | `pocket_clearance` | `1.0 mm` | `--clearance` | Total drop-in clearance added to slot width & depth (`0.5 mm`/side) |
| Pocket Height | `pocket_height` | `65.0 mm` | `--height` | Overall Z height of the slim pocket |
| Wall Thickness | `wall_thickness` | `2.4 mm` | `--wall-t` | Front & side perimeter wall thickness |
| Back Wall Thickness | `back_wall_thickness` | `5.8 mm` | — | Rear wall thickness (`3.8 mm` dovetail slot + `2.0 mm` solid backing) |
| Divider Thickness | `divider_thickness` | `2.0 mm` | `--div-t` | Internal divider wall thickness between the two slots |
| Floor Thickness | `floor_thickness` | `3.0 mm` | `--floor-t` | Bottom floor thickness |
| Outer Corner Radius | `corner_radius` | `2.0 mm` | `--corner-r` | 2D fillet radius on the 4 vertical outer corners |
| Dovetail Neck Width | `dovetail_neck_width` | `20.2 mm` | — | Narrower width of the `45°` dovetail slider (compatible with original `20.2 -> 27.2 mm` holder slot) |
| Dovetail Depth | `dovetail_depth` | `3.5 mm` | — | Thickness of the dovetail slider tongue |
| Dovetail Height | `dovetail_height` | `25.0 mm` | — | Vertical span of the dovetail slider (contains `22.75 mm` hex point-to-point) |
| Dovetail Clearance | `dovetail_clearance` | `0.30 mm` | `--dovetail-clearance` | Horizontal/depth sliding clearance between dovetail slider and pocket slot (`0.21 mm` normal to `45°` faces) |
| HSW Cell Size | `hsw_cell_size` | `20.0 mm` | — | Standard HSW cell interior flat-to-flat dimension |
| Plug Clearance | `plug_clearance` | `0.15 mm` | `--plug-clearance` | Per-side radial clearance on the HSW hex barrel (`19.70 mm` flat-to-flat) |
| Plug Depth | `plug_depth` | `7.5 mm` | — | RostaP HSW insert barrel engagement depth |
| Plug Snap Protrusion | `plug_snap_protrusion` | `0.525 mm` | — | Outward snap detent height above the `9.85 mm` barrel apothem (`10.375 mm` peak = `20.75 mm` flat-to-flat) |
| Plug Center Z | `plug_center_z` | `42.0 mm` | `--plug-z` | Z height of the HSW plug & dovetail stop center in the assembled pocket |

### Derived Properties (`@property` on `Config`)
- `slot1_width`: `ruler1_width + pocket_clearance` (`36.0 mm`)
- `slot2_width`: `ruler2_width + pocket_clearance` (`26.0 mm`)
- `slot_depth`: `max(ruler1_depth, ruler2_depth) + pocket_clearance` (`18.0 mm`) — flush slim front across both compartments
- `total_width`: `2 * wall_thickness + slot1_width + divider_thickness + slot2_width` (`68.8 mm`)
- `pocket_outer_depth`: `back_wall_thickness + slot_depth + wall_thickness` (`26.2 mm`)
- `dovetail_base_width`: `dovetail_neck_width + 2 * dovetail_depth` (`27.2 mm` at `45°`)
- `dovetail_slot_depth`: `dovetail_depth + dovetail_clearance` (`3.8 mm`)
- `dovetail_stop_z`: `plug_center_z + dovetail_height / 2.0` (`54.5 mm`)
- `plug_apothem`: `hsw_cell_size / 2.0 - plug_clearance` (`9.85 mm`, `19.70 mm` flat-to-flat)
- `plug_snap_peak_apothem`: `plug_apothem + plug_snap_protrusion` (`10.375 mm`, `20.75 mm` flat-to-flat)
- `plug_total_height`: `dovetail_depth + plug_depth` (`11.0 mm`)

---

## 4. Functional & FDM Printability Constraints

1. **100% Support-Free Printability (`≤ 45°` overhangs)**:
   - **`ruler_pocket`**: Printed upright on its flat floor (`Z_min == 0.0 mm`, `bed_flat == true`). Outer walls, divider, and `45°` dovetail walls extrude vertically (`0°` overhang); the blind top stop of the dovetail slot tapers at `45°` (`Z = 54.5 → 58.3 mm`) so it prints cleanly with zero bridging or supports.
   - **`hsw_plug`**: Printed flat on its `27.2 × 25.0 mm` dovetail face (`Z_min == 0.0 mm`, `bed_flat == true`). The dovetail tapers inward at `45°` (`0°` overhang) up to `20.2 × 25.0 mm` at `Z = 3.5 mm`; the left and right tips of the `22.75 mm` point-to-point flat-top hex extend `1.27 mm` per side past the neck at `Z = 3.5 mm`, while all 6 compliant `0.80 mm` flex beams and air gaps print vertically with continuous perimeters.
2. **Top Surface Planarity**: Both `ruler_pocket` (`Z_max = 65.0 mm`) and `hsw_plug` (`Z_max = 11.0 mm`) have planar horizontal top faces (`top_normal == [0.0, 0.0, 1.0]`).
3. **Clearances & Tolerances**:
   - `1.0 mm` total drop-in ruler clearance (`0.5 mm`/side).
   - `0.30 mm` horizontal/depth dovetail sliding clearance (`0.21 mm` perpendicular to `45°` faces).
   - `0.15 mm`/side HSW barrel clearance (`19.70 mm` flat-to-flat) with `0.75 mm` snap detent interference (`20.75 mm` peak).
4. **CAD Exchange**: Clean analytical B-Rep surfaces exported as individual STEP files plus `build/assembly.step` (`AP214`) for Autodesk Fusion.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `ruler_pocket`: `size_x == 68.8`, `size_y == 26.2`, `size_z == 65.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `hsw_plug`: `size_x == 27.2`, `size_y == 25.0`, `size_z == 11.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
- **Assembly Fit**:
  - `hsw_plug` slides cleanly into `ruler_pocket`'s blind dovetail slot up to `Z = 54.5 mm` with zero solid intersection (`clearance = 0.30 mm` horizontal / `0.21 mm` normal) and sits flush with the pocket's rear face (`Y = 0.0`).
