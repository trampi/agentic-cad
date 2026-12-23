# Project Specification: Sliding Box

> **Created**: `2026-12-22` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

**Sliding Box** is an FDM-refined, stackable parametric sliding dovetail box modeled in `build123d` (based on [Parametric Sliding Lid Box](https://www.printables.com/model/425966-parametric-sliding-lid-box) on Printables):

- **True `≤ 45°` dovetail bevel**: Caps the double-bevel tongue/groove offset at `min(wall_thickness / 2, bevel_h)` so overhangs never exceed `45°` from vertical.
- **Forgiving sliding tolerance**: Default clearance is **`0.25 mm`**.
- **Durable detent latches**: **`Ø1.5 mm`** (`r = 0.75 mm`) bumps inside **`Ø1.8 mm`** (`r = 0.90 mm`) pockets so they print reliably with a `0.4 mm` nozzle and survive repeated use.
- **Stronger top rim**: Caps top chamfer at **`min(wall_thickness * 0.4, 1.2)`** (`1.2 mm` at `t = 3.0 mm`, leaving `1.8 mm` flat rim).
- **Stackable lid with recessed finger scoop**: Defaults to `grip_style = "recessed"` (3 rounded capsule grooves cut into the flat top surface) so multiple boxes stack cleanly (`top_planar == true`). Toggleable to `"raised"`.
- **Scoopable internal bottom fillet**: Optional `inner_fillet` (default **`1.5 mm`**) rounds the interior cavity floor perimeter for easy retrieval of small parts.
- **Clean front stop**: Avoids thin feathered edges by stopping cleanly inside the straight walls when space allows.

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `box` | `build/box.stl`, `build/box.step` | Hollow outer enclosure with rounded vertical corners, capped top chamfer, `1.0 mm` bottom elephant's-foot chamfer, scoopable internal bottom fillet, `≤ 45°` double-bevel groove, and dual `Ø1.5 mm` latch bumps. |
| `lid` | `build/lid.stl`, `build/lid.step` | Stackable sliding cover oriented flat on `Z = 0` for printing, with `≤ 45°` double-bevel tongue, clean front stop, `Ø1.8 mm` latch recesses, recessed (or raised) thumb grips, and optional recessed text label. |
| `lid_text` *(optional)* | `build/lid_text.stl`, `build/lid_text.step` | Separate text inlay solid generated only when `--label` is non-empty and `--multi-material` is enabled (and `ext_depth >= 25 + wall_thickness`). |
| `assembly` | `build/assembly.step` | Combined closed assembly (`Assembly_SlidingBox`) with `lid` mated inside `box` for Autodesk Fusion inspection. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | Range / Choices | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Dimension Type | `dimension_type` | `"external"` | `"external"`, `"internal"` | `--dimension-type` | Interpret `width`/`depth`/`height` as outer envelope or usable interior volume |
| Width | `width` | `50.0 mm` | `30–200 mm` | `--width` | X dimension (clamped so `ext_width >= 18 + 2*t + tol`) |
| Depth | `depth` | `35.0 mm` | `20–200 mm` | `--depth` | Y dimension (sliding direction) |
| Height | `height` | `25.0 mm` | `15–200 mm` | `--height` | Z dimension |
| Corner Radius | `radius` | `5.0 mm` | `0–20 mm` | `--radius` | Outer vertical corner fillet radius |
| Wall Thickness | `wall_thickness` | `3.0 mm` | `3–10 mm` | `--wall-thickness` | Structural wall thickness (`t`) |
| Inner Floor Fillet | `inner_fillet` | `1.5 mm` | `0–5 mm` | `--inner-fillet` | Fillet radius along the interior bottom perimeter for easy scooping |
| Sliding Tolerance | `tolerance` | `0.20 mm` | `0.05–0.6 mm` | `--tolerance` | Clearance between sliding lid and box groove (`tol`) |
| Grip Style | `grip_style` | `"recessed"` | `"recessed"`, `"raised"` | `--grip-style` | Stackable recessed capsule grooves (`recessed`) or classic protruding ridges (`raised`) |
| Lid Additional Height | `lid_additional_height` | `1.5 mm` | fixed default | — | Extra thickness added above `wall_thickness` for the lid |
| Lid Label | `label` | `""` | text string | `--label` | Optional recessed text on the lid top surface (requires `ext_depth >= 25 + t`) |
| Multi-Material Text | `multi_material` | `False` | `bool` | `--multi-material` | Export text as a separate `lid_text` inlay part when `label` is set |

### Derived Properties (`@property` on `Config`)
- `ext_width`: `max(width + 2*t if internal else width, 18.0 + 2*t + tol)`
- `ext_depth`: `depth + 2*t` if `internal` else `depth`
- `ext_height`: `height + 2*t + lid_additional_height` if `internal` else `height`
- `eff_radius`: `max(0.0, min(radius, ext_width / 2.0 - 0.2, ext_depth / 2.0 - 0.2))`
- `lid_height`: `wall_thickness + lid_additional_height` (`4.5 mm` default)
- `lid_width`: `ext_width - 2*t - tol` (`43.75 mm` default)
- `lid_depth`: `ext_depth - 2*t - tol/2` (`28.88 mm` default)
- `box_dovetail_height`: `t + tol` (`3.25 mm` default)
- `lid_dovetail_height`: `t` (`3.0 mm` default)
- `dovetail_bevel_h`: `(lid_dovetail_height - 0.4) / 2.0` (`1.30 mm` default)
- `dovetail_offset`: `min(t / 2.0, dovetail_bevel_h)` (`1.30 mm` default → exact **`45.0°`** bevel!)
- `latch_y`: `ext_depth - (max(eff_radius, t) + 2.5)` (`27.5 mm` default)
- `latch_bump_radius`: `0.75 mm` (`Ø1.50 mm`)
- `latch_recess_radius`: `0.83 mm` (`Ø1.66 mm`)
- `latch_engagement`: `0.25 mm` protrusion into the actual lid dovetail edge (`latch_x_left = (t + tol/2 - dovetail_offset) + 0.25 - latch_bump_radius`)
- `eff_top_chamfer`: `max(0.0, min(min(eff_radius - 0.02, 1.2) if eff_radius > 0 else 1.2, t * 0.4))` (`1.2 mm` default)
- `eff_bottom_chamfer`: `max(0.0, min(eff_radius - 0.02, 1.0) if eff_radius > 0 else 1.0)` (`1.0 mm` default)
- `eff_inner_fillet`: clamped to keep bottom wall and interior cavity valid
- `lid_z_in_assembly`: `ext_height - lid_height + tol` (`20.75 mm` default)

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: Both `box` and `lid` are exported with flat bottom faces at `Z_min == 0.0 mm` (`bed_flat == true`).
2. **Strict Support-Free Overhangs (`≤ 45°`)**: The double-bevel tongue-and-groove caps bevel offset at `bevel_h`, guaranteeing overhang angle `≤ 45.0°` across all wall thicknesses.
3. **Top Planarity & Stackability**: `box` has a flat top rim at `Z == ext_height` (`1.8 mm` land at `t = 3.0 mm`). In default `recessed` grip mode, `lid` also has a flat top surface (`top_planar == true`) for stacking.
4. **Clearances & Detent Latch**: `0.25 mm` sliding tolerance and `Ø1.5 mm` / `Ø1.8 mm` latches tuned for reliable `0.4 mm`-nozzle FDM printing.
5. **CAD Exchange**: Clean B-Rep geometry exported as STEP (`AP214`) with separate printable STLs and a combined `assembly.step`.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)** for default external config (`50 × 35 × 25 mm`, `r = 5`, `t = 3`, `tol = 0.25`, `recessed`):
  - `box`: `size_x == 50.0`, `size_y == 35.0`, `size_z == 25.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `lid`: `min_z == 0.0`, `bed_flat == true`, `top_planar == true`, `size_z == 4.25` (`lid_height - tol`).
  - Dovetail bevel angle `== 45.0°`.
- **Variant Checks**: Verify `internal` mode, `radius = 0`, `radius = 3`, `grip_style = "raised"`, thicker walls (`t = 6`), and `label = "M3"` with `multi_material = True`.
