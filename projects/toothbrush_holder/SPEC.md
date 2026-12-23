# Project Specification: Minimal-Filament U-Shaped Toothbrush Holder (`toothbrush_holder`)

> **Created**: `2026-12-23` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A compact, minimal-filament **U-shaped freestanding toothbrush holder** designed for two upright manual toothbrushes:

1. **Hydrophil wooden/bamboo toothbrush** — straight round handle, max thickness **`12.0 mm`**, flat circular bottom end.
2. **Oral-B manual toothbrush** — contoured purple/white ergonomic handle, max thickness **`15.0 mm`**, tapered rounded bottom tip.

When viewed from the side (in use), the holder forms a sleek, open-front **U-shape (`[`)** with a flat bottom base resting on the counter, a lightweight vertical back spine (with an air/weight-saving cutout window), and a top collar arm. From the top, the collar arm presents **two circular holes** sized specifically for each brush with slip-fit clearance, aligned directly over shallow **locator rings with central drainage holes** in the bottom arm so both brushes stand upright, stay centered, and dry quickly.

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `toothbrush_holder` | `build/toothbrush_holder.stl`, `build/toothbrush_holder.step` | Single-piece printable holder oriented **flat on its back spine (`Z = 0`)** for fast, support-free FDM printing (`~29 mm` print height). |
| `reference_brushes` | *(optional preview / assembly only)* | Non-printable translucent reference toothbrushes (`12 mm` wooden, `15 mm` Oral-B) seated upright for fit verification. |
| `assembly` | `build/assembly.step` | Combined `Compound` (`Assembly_ToothbrushHolder`) showing the holder **standing upright** (`Z = 0` = counter) with both reference toothbrushes inside. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside [`model.py`](model.py).

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Oral-B Max Thickness | `oralb_diameter` | `15.0 mm` | `--oralb-d` | Thickest handle measurement of the Oral-B brush |
| Wooden Max Thickness | `wood_diameter` | `12.0 mm` | `--wood-d` | Thickest handle measurement of the Hydrophil brush |
| Hole Clearance | `hole_clearance` | `1.0 mm` | `--clearance` | Per-side slip-fit clearance added to each brush diameter |
| Holder Height | `holder_height` | `62.0 mm` | `--height` | Total upright height of the U-shape |
| Hole Gap | `hole_gap` | `6.0 mm` | `--hole-gap` | Bridge spacing between the two top holes |
| Wall Thickness | `wall_thickness` | `3.0 mm` | `--wall` | Minimum ring wall around holes and outer margins |
| Top Arm Thickness | `top_thickness` | `3.2 mm` | — | Vertical thickness of the upper collar arm |
| Base Arm Thickness | `base_thickness` | `2.8 mm` | — | Vertical thickness of the lower base arm |
| Spine Thickness | `spine_thickness` | `2.8 mm` | — | Thickness of the rear vertical spine |
| Back Clearance | `back_clearance` | `3.2 mm` | — | Clearance between inner spine face and largest hole edge |
| Base Extra Depth | `base_extra_depth` | `3.0 mm` | — | Forward stability toe extension on the bottom arm |
| Outer Corner Radius | `outer_u_radius` | `6.0 mm` | — | Outer U-bend fillet radius at back spine corners |
| Inner Corner Radius | `inner_u_radius` | `3.0 mm` | — | Inner U-bend fillet radius transitioning into arms |
| Front Corner Radius | `front_corner_radius` | `7.0 mm` | — | XY rounding on front corners of top and bottom arms |
| Drain Hole Diameter | `drain_diameter` | `6.0 mm` | — | Central drainage hole inside each bottom locator ring |
| Locator Ring Height | `locator_height` | `2.2 mm` | — | Raised lip height on inner base face to center brush tips |
| Locator Wall Thickness | `locator_wall` | `1.8 mm` | — | Radial thickness of each bottom locator ring |
| Spine Window Cutout | `spine_window` | `True` | `--no-window` | Lightweight air-circulation cutout in the back spine |
| Spine Window Side Margin | `window_side_margin` | `9.0 mm` | — | Structural side rail width flanking the spine cutout |
| Spine Window End Margin | `window_end_margin` | `9.0 mm` | — | Margin between inner U-bend and spine cutout |
| Show Reference Brushes | `show_brushes` | `True` | `--no-brushes` | Include translucent reference brushes in assembly preview |

### Derived Properties (`@property` on `Config`)
- `wood_hole_d`: `wood_diameter + 2.0 * hole_clearance` (`14.0 mm`)
- `oralb_hole_d`: `oralb_diameter + 2.0 * hole_clearance` (`17.0 mm`)
- `total_width`: `wall_thickness + wood_hole_d + hole_gap + oralb_hole_d + wall_thickness` (`43.0 mm`)
- `wood_x`: `-total_width / 2.0 + wall_thickness + wood_hole_d / 2.0` (`-11.5 mm`)
- `oralb_x`: `total_width / 2.0 - wall_thickness - oralb_hole_d / 2.0` (`+10.0 mm`)
- `hole_center_y`: `spine_thickness + back_clearance + oralb_hole_d / 2.0` (`14.5 mm`)
- `top_depth`: `hole_center_y + oralb_hole_d / 2.0 + wall_thickness` (`26.0 mm`)
- `base_depth`: `top_depth + base_extra_depth` (`29.0 mm`)
- `wood_locator_id`: `wood_diameter + 0.8` (`12.8 mm`) — centers flat bottom of wooden brush
- `oralb_locator_id`: `min(oralb_diameter - 3.0, 11.5)` (`11.5 mm`) — centers tapered rounded tip of Oral-B brush
- `spine_window_width`: `max(0.0, total_width - 2.0 * window_side_margin)` (`25.0 mm`)
- `spine_window_height`: `max(0.0, holder_height - base_thickness - top_thickness - 2.0 * window_end_margin)` (`38.0 mm`)

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: `toothbrush_holder` prints **flat on its back spine** (`Z_min == 0.0 mm`, `bed_flat == true`), providing a large contact area with minimal warp and only **`29.0 mm`** total Z print height.
2. **Support-Free Geometry**: Both arms extend straight up along `+Z` during printing, forming zero overhanging cantilevers. Outer and inner U-bends transition smoothly without supports. The small `Ø14 mm` and `Ø17 mm` holes in the `3.2 mm`-thick top collar arm and `Ø6 mm` drain holes in the `2.8 mm` bottom arm bridge cleanly in PLA/PETG.
3. **Filament Optimization**:
   - Thin perimeter-optimized walls (`2.8–3.2 mm`) designed for 3–4 wall loops with minimal/no infill.
   - Central **spine weight-saving cutout window** (`25.0 × 38.0 mm` rounded opening) reduces filament usage while promoting airflow and drying.
   - Raised shallow locator rings (`2.2 mm`) instead of thickening the entire base slab.
   - Target total solid volume: **~9.7 cm³** (~12.0 g of PLA at 100% infill).
4. **Top & Drainage Hygiene**: Open front and sides plus central `Ø6 mm` drain holes under each brush prevent standing water and residue buildup.
5. **CAD Exchange**: Pure `build123d` analytical B-Rep geometry exported as STEP (`AP214`) for Autodesk Fusion compatibility.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `toothbrush_holder` (printable orientation, back spine on `Z = 0`):
    - `size_x == 43.0 mm`, `size_y == 62.0 mm`, `size_z == 29.0 mm`
    - `min_z == 0.0`, `bed_flat == true`, `top_planar == true`
    - Solid volume `< 15.0 cm³` (~18.6 g max PLA at 100% infill; ~14–16 g typical)
  - Clearances verified: Oral-B hole `17.0 mm` (`+2.0 mm` over `15.0 mm`), Wooden hole `14.0 mm` (`+2.0 mm` over `12.0 mm`).
- **Visual Inspection (`preview/*_quad.png`)**:
  - `toothbrush_holder_quad.png`: Verify flat back spine resting on `Z = 0`, spine cutout window, rounded front arm corners, clean circular top holes, and bottom locator rings with drain holes.
  - `assembly_quad.png`: Verify upright **U-shape from the Side**, **two aligned holes from the Top**, and both reference toothbrushes standing upright inside without clipping.
