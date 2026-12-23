# Project Specification: `hsw_ruler_pocket`

> **Created**: `2026-12-17` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A compact, slim, **100% support-free Honeycomb Storage Wall (HSW)** vertical drop-in pocket system for storing two folding/meter rulers side by side:
- **Ruler 1 (Left)**: `35.0 mm` wide × `17.0 mm` deep × `240.0 mm` high
- **Ruler 2 (Right)**: `25.0 mm` wide × `13.0 mm` deep × `130.0 mm` high

The project produces **4 printable parts** (plus the mated `assembly.step`):
1. **`ruler_pocket`**: Dual-compartment slim pocket (`65.0 mm` tall) with a recessed bottom-entry `45°` dovetail slot (`20.2 → 27.2 mm`).
2. **`hsw_plug`**: Single flat-top RostaP-spec compliant snap-fit HSW hex plug integrated onto a `45°` dovetail slider (`20.2 → 27.2 mm`, `25.0 mm` tall) for the `ruler_pocket` sliding slot.
3. **`hsw_single_insert`**: Standalone single solid-filled flat-top HSW insert (`22.50 mm` flange, solid hex center, **no dovetails**), based on `insert-empty.step`.
4. **`hsw_double_insert`**: Standalone double flat-top HSW insert (`2×` cells at `23.6 mm` pitch, `2.5 mm` flange, solid hexagon centers, **no dovetails**).

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `ruler_pocket` | `build/ruler_pocket.stl`, `build/ruler_pocket.step` | Dual-compartment slim pocket (`65.0 mm` tall, `2.0 mm` divider, `3.0 mm` floor) with a recessed `45°` blind dovetail slot (`5.8 mm` back wall, `45°` support-free roof stop). |
| `hsw_plug` | `build/hsw_plug.stl`, `build/hsw_plug.step` | Single flat-top RostaP-spec compliant snap-fit HSW hex plug (`19.70 mm` barrel, `7.50 mm` depth, solid core, 6 flex beams + `20.75 mm` snap detents) on a `25.0 mm` tall `45°` dovetail slider. |
| `hsw_single_insert` | `build/hsw_single_insert.stl`, `build/hsw_single_insert.step` | Single solid-filled flat-top RostaP-spec HSW insert (`22.50 mm` flange, `25.98 × 22.50 × 10.0 mm`, solid hex center, **no dovetails**). |
| `hsw_double_insert` | `build/hsw_double_insert.stl`, `build/hsw_double_insert.step` | Double flat-top RostaP-spec HSW insert (`2×` solid-core hex barrels at `23.6 mm` pitch, `2.5 mm` connecting flange, `25.98 × 46.10 × 10.0 mm`, **no dovetails**). |
| `assembly` | `build/assembly.step` | Combined mated assembly (`Assembly_HSW_RulerPocket`) of `ruler_pocket` + `hsw_plug` for Autodesk Fusion inspection. |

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
| Dovetail Neck Width | `dovetail_neck_width` | `20.2 mm` | — | Narrower width of the `45°` dovetail slider (`20.2 → 27.2 mm`) |
| Dovetail Depth | `dovetail_depth` | `3.5 mm` | — | Thickness of the dovetail slider tongue |
| Dovetail Height | `dovetail_height` | `25.0 mm` | — | Vertical span of the `hsw_plug` dovetail slider |
| Dovetail Clearance | `dovetail_clearance` | `0.30 mm` | `--dovetail-clearance` | Horizontal/depth sliding clearance (`0.21 mm` normal to `45°` faces) |
| HSW Cell Size | `hsw_cell_size` | `20.0 mm` | — | Standard HSW cell interior flat-to-flat dimension |
| Plug Clearance | `plug_clearance` | `0.15 mm` | `--plug-clearance` | Per-side radial clearance on the HSW hex barrel (`19.70 mm` flat-to-flat) |
| Plug Depth | `plug_depth` | `7.5 mm` | — | RostaP HSW insert barrel engagement depth |
| Plug Snap Protrusion | `plug_snap_protrusion` | `0.525 mm` | — | Outward snap detent height (`10.375 mm` peak = `20.75 mm` flat-to-flat) |
| Plug Center Z | `plug_center_z` | `42.0 mm` | `--plug-z` | Z height of `hsw_plug` center in the assembled `ruler_pocket` |
| Double Insert Pitch | `double_insert_pitch` | `23.6 mm` | — | Center-to-center spacing of the two HSW cells in `hsw_double_insert` |
| Double Insert Flange | `double_insert_flange_thickness` | `2.5 mm` | — | Flange thickness of `hsw_double_insert` (`22.50 mm` hex apothem `11.25 mm`) |

### Derived Properties (`@property` on `Config`)
- `slot1_width`: `ruler1_width + pocket_clearance` (`36.0 mm`)
- `slot2_width`: `ruler2_width + pocket_clearance` (`26.0 mm`)
- `slot_depth`: `max(ruler1_depth, ruler2_depth) + pocket_clearance` (`18.0 mm`)
- `total_width`: `2 * wall_thickness + slot1_width + divider_thickness + slot2_width` (`68.8 mm`)
- `pocket_outer_depth`: `back_wall_thickness + slot_depth + wall_thickness` (`26.2 mm`)
- `dovetail_base_width`: `dovetail_neck_width + 2 * dovetail_depth` (`27.2 mm`)
- `dovetail_slot_depth`: `dovetail_depth + dovetail_clearance` (`3.8 mm`)
- `dovetail_stop_z`: `plug_center_z + dovetail_height / 2.0` (`54.5 mm`)
- `plug_apothem`: `hsw_cell_size / 2.0 - plug_clearance` (`9.85 mm`, `19.70 mm` flat-to-flat)
- `plug_snap_peak_apothem`: `plug_apothem + plug_snap_protrusion` (`10.375 mm`, `20.75 mm` flat-to-flat)

---

## 4. Functional & FDM Printability Constraints

1. **Support-Free Printability (`≤ 45°` overhangs)**:
   - **`ruler_pocket`**: Printed upright on its flat floor (`Z_min == 0.0 mm`, `bed_flat == true`). Vertical walls, divider, and `45°` dovetail roof stop (`Z = 54.5 → 58.3 mm`).
   - **`hsw_plug`**: Printed flat on its `27.2 × 25.0 mm` dovetail face (`Z_min == 0.0 mm`, `bed_flat == true`), with the single flat-top RostaP hex barrel extruding vertically (`Z = 3.5 → 11.0 mm`).
   - **`hsw_single_insert`**: Printed flat on its `2.5 mm` flange (`Z_min == 0.0 mm`, `bed_flat == true`), with the solid-core flat-top RostaP hex barrel extruding vertically (`Z = 2.5 → 10.0 mm`).
   - **`hsw_double_insert`**: Printed flat on its `2.5 mm` flange (`Z_min == 0.0 mm`, `bed_flat == true`), with both solid-core flat-top RostaP hex barrels extruding vertically (`Z = 2.5 → 10.0 mm`).
2. **Top Surface Planarity**: All 4 parts have planar horizontal top faces (`top_normal == [0.0, 0.0, 1.0]`).
3. **CAD Exchange**: Clean analytical B-Rep surfaces exported as individual STEP files plus `build/assembly.step` (`AP214`).

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `ruler_pocket`: `size_x == 68.8`, `size_y == 26.2`, `size_z == 65.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `hsw_plug`: `size_x == 27.2`, `size_y == 25.0`, `size_z == 11.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `hsw_single_insert`: `size_x == 25.98`, `size_y == 22.50`, `size_z == 10.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `hsw_double_insert`: `size_x == 25.98`, `size_y == 46.10`, `size_z == 10.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
- **Assembly Fit**:
  - `hsw_plug` slides cleanly into `ruler_pocket`'s blind dovetail slot up to `Z = 54.5 mm` with `0.000 mm³` solid intersection.
