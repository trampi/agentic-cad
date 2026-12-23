# Project Specification: `hsw_cycling_shelf`

> **Created**: `2026-12-11` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

A compact, support-free FDM 3D-printable **friction-fit cycling gear shelf** designed to slide onto the two vertical hexagonal prongs of an existing Honeycomb Storage Wall (HSW) hanger (`hanger_h045mm_w050mm_d020mm.stl`).

- **Use Case**: Holds cycling gloves, a neck buff, and a cycling cap right above a hanging helmet without adding a separate HSW wall mount.
- **Low Lever-Arm Geometry**: Extends `30.0 mm` backward toward the wall (utilizing the `~36 mm` clearance between the rear of the hanger prongs and the wall), leaving only `57.0 mm` of forward cantilever beyond the prongs to minimize torque on the HSW hex plug (`230.0 × 95.0 mm` tray).

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `shelf` | `build/shelf.stl`, `build/shelf.step` | Single-part honeycomb-ventilated tray with `8.0 mm` perimeter lip, two `26.0 mm` blind hexagonal friction-fit sockets, and `45°` support-free gussets. |
| `fit_test` | `build/fit_test.stl`, `build/fit_test.step` | Minimalist prototype coupon with just the two blind hex sockets, `45°` gussets, and a `4.0 mm` bridging strip (same print orientation) for quick friction-fit verification. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Shelf Width | `width` | `230.0 mm` | `--width` | Overall X dimension of the tray |
| Shelf Depth | `depth` | `95.0 mm` | `--depth` | Overall Z dimension in print orientation (front-to-back in use) |
| Rear Extension | `rear_extension` | `30.0 mm` | `--rear-ext` | Distance tray extends behind the rear face of the hanger prongs |
| Floor Thickness | `floor_thickness` | `4.0 mm` | `--floor-t` | Tray floor thickness |
| Lip Height | `lip_height` | `8.0 mm` | `--lip-h` | Height of raised perimeter lip above the tray floor |
| Lip Thickness | `lip_thickness` | `3.0 mm` | `--lip-t` | Wall thickness of the perimeter lip |
| Outer Corner Radius | `corner_radius` | `2.5 mm` | `--corner-radius` | 2D fillet radius on the 4 vertical outer corners (reduces warping) |
| Socket Depth | `socket_depth` | `26.0 mm` | `--socket-depth` | Blind hex socket engagement depth along the hanger prongs |
| Socket Wall | `socket_wall` | `3.0 mm` | — | Wall thickness around each hex socket |
| Prong Clearance | `clearance` | `0.15 mm` | `--clearance` | Per-side radial clearance for friction fit on the `8.0 mm` flat-to-flat hex prongs |
| Prong Inner Gap | `prong_inner_gap` | `50.0 mm` | — | Inner spacing between the two hanger prongs (from `hanger_h045mm_w050mm_d020mm.stl`) |
| Prong Flat Width | `prong_flat_width` | `8.0 mm` | — | Flat-to-flat thickness of each hexagonal prong |
| Honeycomb Cell Size | `hex_size` | `11.0 mm` | `--hex-size` | Flat-to-flat diameter of each honeycomb ventilation cutout |
| Honeycomb Rib Width | `hex_rib` | `3.0 mm` | `--hex-rib` | Rib thickness between adjacent honeycomb cutouts |

### Derived Properties (`@property` on `Config`)
- `prong_point_width`: `prong_flat_width / cos(30°)` (`9.238 mm`) — point-to-point width of the hexagonal prong.
- `prong_center_x`: `prong_inner_gap / 2.0 + prong_point_width / 2.0` (`29.619 mm`) — X offset of each prong/socket center.
- `prong_center_z`: `rear_extension + prong_flat_width / 2.0` (`34.0 mm`) — Z offset of prong centers from the rear edge.
- `forward_cantilever`: `depth - rear_extension - prong_flat_width` (`57.0 mm`) — protrusion forward of the prongs.
- `socket_apothem`: `prong_flat_width / 2.0 + clearance` (`4.15 mm`) — inner hex apothem of each socket.

---

## 4. Functional & FDM Printability Constraints

1. **Print Orientation & Bed Adhesion**: Printed standing on its rear wall-facing edge (`Z_min == 0.0 mm`, `bed_flat == true`).
2. **Support-Free FDM Overhangs**:
   - Tray floor, left/right side lips, and rear lip extrude vertically along `+Z` (`0°` overhang).
   - Front lip uses a `45°` internal bevel so it prints cleanly without supports.
   - Sockets are supported from below by full-width `45°` gusset ribs starting near `Z = 0.85 mm`.
   - Honeycomb ventilation cutouts use flat-top (`0°` rotated) `11.0 mm` flat-to-flat cells with `3.0 mm` ribs across the full tray floor (`30°` side overhangs, `6.35 mm` taut top bridges to prevent curling, plus clipped half-hexagons along the left/right edges), automatically excluding a `2.5 mm` structural margin around both hex sockets and their `45°` gussets.
3. **Top Surface Planarity**: Front edge at `Z_max == 95.0 mm` is planar (`top_normal == [0.0, 0.0, 1.0]`).
4. **Friction Fit**: `0.15 mm` per-side clearance on `8.0 mm` flat-to-flat hexagonal sockets provides a snug press/friction fit onto `hanger_h045mm_w050mm_d020mm.stl`.
5. **CAD Exchange**: Clean analytical B-Rep surfaces exported as STEP (`AP214`) for Autodesk Fusion compatibility.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `shelf`: `size_x == 230.0`, `size_y == 38.0` (`12.0` tray+lip + `26.0` sockets), `size_z == 95.0`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - `fit_test`: `min_z == 0.0`, `bed_flat == true`, `top_planar == true`, matching socket spacing (`X = ±29.62 mm`) and `0.15 mm` clearance.
- **Visual Inspection (`preview/shelf_quad.png`)**:
  - **Isometric**: Verify overall proportions, `45°` socket gussets, `45°` front lip bevel, and honeycomb ventilation grid.
  - **Top**: Verify front edge planarity, socket alignment, and lip thickness.
  - **Front / Side**: Verify flat bed contact at `Z = 0`, `45°` gusset angle, and hex socket cavities.
