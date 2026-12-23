# Project Specification: Sliding Box Optimized

> **Created**: `2026-12-22` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

**Sliding Box Optimized** is a lightweight, low-infill, slim-lid evolution of [`sliding_box`](../sliding_box/) (originally based on [Parametric Sliding Lid Box](https://www.printables.com/model/425966-parametric-sliding-lid-box) on Printables).

It is tuned so a standard `0.4 mm` nozzle prints walls almost entirely as **solid perimeters with minimal/zero infill**, and cuts lid height nearly in half while keeping full support-free (`≤ 45°`), stackable usability:

- **Perimeter-optimized walls (`wall_thickness = 2.0 mm` default)** — 5 clean perimeters on a `0.4 mm` nozzle instead of `3.0 mm` infill-heavy walls.
- **Independent floor thickness (`floor_thickness = 1.6 mm` default)** — 8 layers at `0.2 mm`, flat and rigid without wasted mass.
- **Slim lid (`lid_thickness = 2.6 mm` default, `2.35 mm` actual height)** — decoupled from `wall_thickness` so you don't pay for a `4.5 mm`-thick solid top slab.
- **Strict `≤ 45°` double-bevel dovetail** scaled cleanly to the slim lid.
- **Scaled detent latches** (`Ø1.2 mm` bump / `Ø1.4 mm` pocket) sized to sit safely inside `2.0 mm` walls.
- **Stackable recessed thumb scoops** (`0.5 mm` deep) with plenty of remaining floor under the groove.
- **Scoopable internal bottom fillet** (`inner_fillet = 1.2 mm` default).

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `box` | `build/box.stl`, `build/box.step` | Lightweight enclosure with `2.0 mm` walls, `1.6 mm` floor, rounded vertical corners, capped top chamfer, bottom chamfer, scoopable internal fillet, `≤ 45°` dovetail groove, and dual `Ø1.2 mm` latch bumps. |
| `lid` | `build/lid.stl`, `build/lid.step` | Slim stackable sliding lid (`2.35 mm` thick) oriented flat on `Z = 0`, with `≤ 45°` double-bevel tongue, clean front stop, `Ø1.4 mm` latch recesses, `0.5 mm`-deep recessed (or raised) thumb grips, and optional recessed text label. |
| `lid_text` *(optional)* | `build/lid_text.stl`, `build/lid_text.step` | Separate text inlay solid generated only when `--label` is non-empty and `--multi-material` is enabled. |
| `assembly` | `build/assembly.step` | Combined closed assembly (`Assembly_SlidingBoxOptimized`) with `lid` mated inside `box`. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | Range / Choices | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Dimension Type | `dimension_type` | `"external"` | `"external"`, `"internal"` | `--dimension-type` | Interpret `width`/`depth`/`height` as outer envelope or usable interior volume |
| Width | `width` | `50.0 mm` | `30–200 mm` | `--width` | X dimension |
| Depth | `depth` | `35.0 mm` | `20–200 mm` | `--depth` | Y dimension (sliding direction) |
| Height | `height` | `25.0 mm` | `15–200 mm` | `--height` | Z dimension |
| Corner Radius | `radius` | `5.0 mm` | `0–20 mm` | `--radius` | Outer vertical corner fillet radius |
| Wall Thickness | `wall_thickness` | `2.0 mm` | `1.6–8.0 mm` | `--wall-thickness` | Side/front/back wall thickness (`t`) |
| Floor Thickness | `floor_thickness` | `1.6 mm` | `1.0–6.0 mm` | `--floor-thickness` | Bottom floor thickness (independent of wall thickness) |
| Lid Thickness | `lid_thickness` | `2.6 mm` | `2.0–6.0 mm` | `--lid-thickness` | Nominal lid groove height (actual lid height is `lid_thickness - tol`) |
| Inner Floor Fillet | `inner_fillet` | `1.2 mm` | `0–5 mm` | `--inner-fillet` | Fillet radius along interior bottom perimeter |
| Sliding Tolerance | `tolerance` | `0.20 mm` | `0.05–0.6 mm` | `--tolerance` | Clearance between sliding lid and box groove (`tol`) |
| Grip Style | `grip_style` | `"recessed"` | `"recessed"`, `"raised"` | `--grip-style` | Stackable recessed capsule grooves or classic raised ridges |
| Lid Label | `label` | `""` | text string | `--label` | Optional recessed text on lid top surface |
| Multi-Material Text | `multi_material` | `False` | `bool` | `--multi-material` | Export text as a separate `lid_text` inlay part |

### Derived Properties (`@property` on `Config`)
- `ext_width`: `max(width + 2*t if internal else width, 18.0 + 2*t + tol)`
- `ext_depth`: `depth + 2*t` if `internal` else `depth`
- `ext_height`: `height + floor_thickness + lid_thickness` if `internal` else `height`
- `lid_height`: `lid_thickness` (`2.60 mm` default; lid solid Z height = `lid_height - tol = 2.35 mm`)
- `lid_dovetail_height`: `max(1.6, lid_height - 0.6)` (`2.00 mm` default)
- `box_dovetail_height`: `lid_dovetail_height + tol` (`2.25 mm` default)
- `dovetail_bevel_h`: `(lid_dovetail_height - 0.4) / 2.0` (`0.80 mm` default)
- `dovetail_offset`: `min(t * 0.45, dovetail_bevel_h)` (`0.80 mm` default → exact **`45.0°`** bevel)
- `latch_bump_radius`: `min(0.75, max(0.45, t * 0.30))` (`0.60 mm` / `Ø1.20 mm` at `t = 2.0`)
- `latch_recess_radius`: `latch_bump_radius + 0.08` (`0.68 mm` / `Ø1.36 mm` at `t = 2.0`)
- `latch_engagement`: `0.25 mm` protrusion into the actual lid dovetail edge (`latch_x_left = (t + tol/2 - dovetail_offset) + 0.25 - latch_bump_radius`)
- `eff_top_chamfer`: `min(raw, wall_thickness * 0.4)` (`0.80 mm` default)
- `eff_bottom_chamfer`: `min(raw, 0.8)` (`0.80 mm` default)

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: Both `box` and `lid` rest flat at `Z_min == 0.0 mm` (`bed_flat == true`).
2. **Strict Support-Free Overhangs (`≤ 45°`)**: Dovetail bevel offset is capped at `bevel_h` so overhang never exceeds `45.0°`.
3. **Top Planarity & Stackability**: Both `box` and default `recessed` `lid` have flat horizontal top faces (`top_planar == true`).
4. **Minimal Infill**: `2.0 mm` walls and `1.6 mm` floor print cleanly as solid shells with a `0.4 mm` nozzle, eliminating internal infill waste.
5. **Material Savings Target**: Substantially lower combined volume than `sliding_box` (`20.35 cm³` default) while keeping the exact same `50 × 35 × 25 mm` outer footprint.

---

## 5. Verification & Acceptance Criteria

- Default external config (`50 × 35 × 25 mm`, `r = 5`, `t = 2.0`, `floor = 1.6`, `lid = 2.6`, `tol = 0.25`, `recessed`):
  - `box`: `50.0 × 35.0 × 25.0 mm`, `bed_flat == true`, `top_planar == true`.
  - `lid`: `Z_max == 2.35 mm`, `bed_flat == true`, `top_planar == true`.
  - Dovetail bevel angle `≤ 45.0°`.
- Verify all variants: `raised`, `internal`, `r = 0`, `r = 3`, thicker walls (`t = 4`), and `label = "M3"` with `multi_material = True`.
