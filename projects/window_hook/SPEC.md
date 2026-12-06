# Project Specification: `window_hook` (17 mm Window Clip & L-Bracket Hook)

> **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

This project provides two FDM-printable hanging hooks modeled in pure Python (`build123d`):
1. **`window_clip`** *(Primary)*: A U-shaped spring-clip holder designed to clip onto a **17.0 mm** wide window frame/sash to hang Christmas decorations (ornaments, garlands, ribbons, fairy lights). It features a slight spring-clip taper (`17.0 mm` at the base narrowing to `16.7 mm` at the mouth) and an enlarged C-hook (`16.0 mm` OD, `6.0 mm` tall) on the outer leg.
2. **`l_bracket`**: A faithful parametric re-creation of the reference L-shaped corner bracket with a compact C-hook (`obj_1_Zusammenbau.stl`).

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `window_clip` | `build/window_clip.stl`, `build/window_clip.step` | 17 mm U-shaped spring clip (`16.7 mm` mouth) with `16 mm` OD, `6 mm` tall C-hook. |
| `l_bracket` | `build/l_bracket.stl`, `build/l_bracket.step` | Re-created L-shaped corner bracket (`21.0 x 15.7 x 20.0 mm`) with `11.4 mm` OD, `4.0 mm` tall C-hook. |

*(Each part is independently printable flat on the bed at `Z = 0`.)*

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Window Width | `window_width` | `17.0 mm` | `--window-width` | Inner U-clip width at the base |
| Mouth Pinch | `mouth_pinch` | `0.3 mm` | `--mouth-pinch` | Total inward taper at the U-clip mouth (`16.7 mm` opening) |
| Clip Depth | `clip_depth` | `22.0 mm` | `--clip-depth` | Inner leg engagement depth along the window |
| Wall Thickness | `wall_thickness` | `2.4 mm` | `--wall` | Wall thickness of the U-clip legs and back |
| Clip Height | `height` | `20.0 mm` | `--height` | Extruded Z height of the bracket/clip |
| Hook Outer Diameter | `hook_od` | `16.0 mm` | `--hook-od` | Outer diameter of the `window_clip` C-hook |
| Hook Wall Thickness | `hook_wall` | `2.2 mm` | — | Radial wall thickness of the `window_clip` C-hook |
| Hook Height | `hook_height` | `6.0 mm` | `--hook-height` | Extruded Z height of the `window_clip` C-hook |
| Hook Sweep Angle | `hook_sweep_deg` | `220.0 deg` | — | Angular span of the C-hook arc |
| L-Bracket Leg X | `l_leg_x` | `21.0 mm` | — | X leg length of the re-created `l_bracket` |
| L-Bracket Leg Y | `l_leg_y` | `15.7 mm` | — | Y leg length of the re-created `l_bracket` |
| L-Bracket Wall | `l_wall` | `1.9 mm` | — | Wall thickness of `l_bracket` |
| L-Bracket Hook OD | `l_hook_od` | `11.4 mm` | — | Outer diameter of `l_bracket` C-hook |
| L-Bracket Hook Height | `l_hook_height` | `4.0 mm` | — | Extruded Z height of `l_bracket` C-hook |

### Derived Properties (`@property` on `Config`)
- `mouth_width`: `max(1.0, self.window_width - self.mouth_pinch)` — Effective U-clip opening width at the tips (`16.70 mm`).
- `hook_id`: `max(1.0, self.hook_od - 2.0 * self.hook_wall)` — Inner diameter of the `window_clip` C-hook (`11.60 mm`).

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: Both `window_clip` and `l_bracket` rest flat on `Z_min == 0.0 mm` (`bed_flat == true`).
2. **Support-Free FDM Overhangs**: All features are vertical 2D-to-3D extrusions (`0°` overhang), requiring zero supports.
3. **Top Surface Planarity**: Both parts have flat horizontal top faces at `Z_max == 20.0 mm` (`top_normal == [0.0, 0.0, 1.0]`).
4. **Spring-Clip Fit**: `window_width = 17.0 mm` with `mouth_pinch = 0.3 mm` provides a `16.7 mm` mouth opening that gently flexes open to grip a `17.0 mm` window frame without slipping.
5. **CAD Exchange**: Clean analytical B-Rep surfaces exported as STEP (`AP214`) for Autodesk Fusion compatibility.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `window_clip`: `min_z == 0.0`, `bed_flat == true`, `top_planar == true`, `size_z == 20.0`, inner U-gap `17.0 mm` at base / `16.7 mm` at mouth.
  - `l_bracket`: `min_z == 0.0`, `bed_flat == true`, `top_planar == true`, `size_z == 20.0`.
- **Visual Inspection (`preview/*_quad.png`)**:
  - **Isometric**: Verify U-clip proportions, C-hook attachment, and rounded tips.
  - **Top**: Verify `17.0 mm` -> `16.7 mm` U-channel taper, wall thickness, and C-hook opening.
  - **Front / Side**: Verify flat bed contact at `Z = 0` and `6.0 mm` / `4.0 mm` hook heights.
