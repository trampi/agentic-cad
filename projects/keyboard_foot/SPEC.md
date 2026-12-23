# Project Specification: `Keyboard Foot`

> **Created**: `2026-12-03` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A parametric replacement **flip-out keyboard tilt foot / leg** (`keyboard_foot`) reverse-engineered from a reference STL (`15.0 mm × 24.43 mm × 4.0 mm` main body) for FDM 3D printing and Autodesk Fusion STEP exchange.

The part hinges into a keyboard housing via two side-mounted cylindrical pivot pins (with $35^\circ$ lead-in bevels and root detent lobes), features two flexure slots flanking a central hinge barrel so the outer arms can flex slightly during snap-in installation, and lifts the rear of the keyboard by its parametric length (`height`).

---

## 2. Parts & Assembly Architecture

Single printable part (`keyboard_foot`):

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `keyboard_foot` | `build/keyboard_foot.stl`, `build/keyboard_foot.step` | Parametric keyboard tilt foot with hinge barrel, twin flexure slots, side rails, beveled pivot pins with detent lobes, rear stop ridge, curved rear heel, and 5 recessed surface dimples. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`. Default values reproduce the reference STL geometry.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Foot Width | `width` | `15.0 mm` | `--width` | Main body X width (excluding side hinge pins) |
| Foot Height (Length) | `height` | `24.5 mm` | `--height` | Y foot length / keyboard lift height |
| Body Thickness | `thickness` | `4.0 mm` | `--thickness` | Z thickness of side rails and front hinge barrel |
| Deck Thickness | `deck_thickness` | `2.0 mm` | — | Z thickness of recessed inner web |
| Side Rail Width | `rail_width` | `2.0 mm` | — | Width of each outer side arm |
| Flexure Slot Width | `slot_width` | `1.5 mm` | — | Width of each U-shaped snap-in flexure slot |
| Flexure Slot Length | `slot_length` | `9.5 mm` | — | Y length of slots from front edge (semicircular end) |
| Hinge Pin Diameter | `pin_diameter` | `2.0 mm` | — | Diameter of side pivot pins (centered at `Y = thickness/2, Z = thickness/2`) |
| Left Pin Length | `left_pin_length` | `2.5 mm` | `--left-pin` | Protrusion of left pivot pin beyond `-width/2` |
| Right Pin Length | `right_pin_length` | `2.0 mm` | `--right-pin` | Protrusion of right pivot pin beyond `+width/2` |
| Pin Tip Bevel Angle | `pin_bevel_deg` | `35.0°` | — | Lead-in bevel angle on front-outer pin tips |
| Pin Tip Bevel Length | `pin_bevel_dx` | `0.70 mm` | — | Axial X extent of the pin tip bevel |
| Detent Lobe Width | `detent_width` | `0.50 mm` | — | Axial X width of the forward-facing detent cam at each pin root |
| Rear Arc Radius | `rear_arc_radius` | `5.0 mm` | — | Side-profile rounding radius at rear heel |
| Rear Wall Offset | `rear_wall_inset` | `1.25 mm` | — | Distance from nominal rear tip to inner deck step wall |
| Ridge Center Offset | `ridge_inset` | `5.45 mm` | — | Distance from nominal rear tip to transverse rear ridge center |
| Ridge Width | `ridge_width` | `0.50 mm` | — | Y width of transverse rear ridge |
| Ridge Top Height | `ridge_height` | `3.20 mm` | — | Absolute Z height of transverse rear ridge |
| Include Dimples | `include_dimples` | `True` | — | Include the 5 shallow (`0.20 mm` deep) top-deck circular dimples |
| Dimple Depth | `dimple_depth` | `0.20 mm` | — | Depth of circular recesses below `deck_thickness` |
| Edge Fillet Radius | `edge_fillet` | `0.25 mm` | — | Fillet radius on body edges, rails, slots, ridge, and dimples |

### Derived Properties (`@property` on `Config`)
- `hinge_radius`: `thickness / 2.0` — Center `Y` and `Z` coordinate of the front hinge barrel and side pins (`2.0 mm` default).
- `inner_width`: `max(2.0, width - 2.0 * rail_width)` — Clear width between the two side rails (`11.0 mm` default).
- `tongue_width`: `max(1.0, inner_width - 2.0 * slot_width)` — Width of the center hinge tongue between flexure slots (`8.0 mm` default).
- `effective_slot_length`: `min(slot_length, max(3.0, height - 8.5))` — Clamped slot length so slots never collide with the rear ridge on short custom heights.
- `y_rear_arc_start`: `height - math.sqrt(max(0.0, rear_arc_radius**2 - (thickness - rear_arc_radius)**2))` — Y coordinate where the `Z = thickness` top rail transitions into the `R = 5.0 mm` rear heel arc (`19.601 mm` at `height = 24.5`).
- `y_rear_wall`: `height - rear_wall_inset` — Y coordinate where the recessed inner deck meets the curved rear lip (`23.25 mm` default).
- `y_ridge_center`: `height - ridge_inset` — Y center of the transverse rear ridge (`19.05 mm` default).
- `y_rear_dimple`: `0.5 * ((y_ridge_center + ridge_width / 2.0) + y_rear_wall)` — Midpoint Y coordinate for the rear pair of `Ø2.0 mm` dimples (`21.275 mm` default).

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: Flat bottom face rests cleanly at `Z_min == 0.0 mm` (`bed_flat == true`).
2. **Support-Free / Minimal Overhangs**:
   - Body lies flat on `Z = 0` with vertical walls and small `0.25 mm` edge fillets.
   - Side hinge pins (`Ø2.0 mm`, `2.0–2.5 mm` overhang at `Z = 1.0–3.0 mm`) bridge/cantilever cleanly with standard `0.12–0.16 mm` FDM layer heights (or optional tree/touching-bed support under the pin tips).
3. **Top Surface Planarity**: Side rail tops (`Z = 4.0 mm`) and inner deck (`Z = 2.0 mm`) are horizontal planar surfaces (`top_normal == [0.0, 0.0, 1.0]`).
4. **CAD Exchange**: Analytical B-Rep surfaces (`PLANE`, `CYLINDRICAL_SURFACE`) exported cleanly to `build/keyboard_foot.step` (`AP214`) for Autodesk Fusion.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)** at default config (`width=15.0`, `height=24.5`):
  - `keyboard_foot`:
    - `size_x == 19.50 mm` (`15.0 + 2.5 + 2.0`)
    - `size_y == 24.50 mm`
    - `size_z == 4.00 mm`
    - `min_z == 0.0`, `bed_flat == true`, `top_planar == true`
- **Parametric Scaling Checks**:
  - Verify clean builds at non-default sizes (e.g., `--width 12 --height 18` and `--width 25 --height 35`) with `bed_flat == true` and no broken fillets or self-intersections.
- **Visual Inspection (`preview/keyboard_foot_quad.png`)**:
  - Match all 4 quadrants (Isometric, Top, Front, Side) against the reference `keyboard_foot.stl`.
