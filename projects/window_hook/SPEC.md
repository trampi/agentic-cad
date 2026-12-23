# Project Specification: `window_hook` (17 mm Window Clip)

> **Created**: `2026-12-06` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

This project provides an FDM-printable U-shaped spring-clip holder (`window_clip`) modeled in pure Python (`build123d`), designed to clip onto a **17.0 mm** wide window frame/sash to hang lightweight Christmas decorations (LED star curtains, ornaments, ribbons). It features a slight spring-clip taper (`17.0 mm` at the base narrowing to `16.7 mm` at the mouth), a `1.7 mm` solid-perimeter wall, a `12.0 mm` tall clip body (`17.0 mm` leg depth), and a `6.0 mm` tall C-hook (`16.0 mm` OD) on the outer leg.

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `window_clip` | `build/window_clip.stl`, `build/window_clip.step` | 17 mm U-shaped spring clip (`16.7 mm` mouth, `12 mm` tall, `17 mm` leg depth) with `16 mm` OD, `6 mm` tall C-hook. |

*(Independently printable flat on the bed at `Z = 0`.)*

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside `model.py`.

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Window Width | `window_width` | `17.0 mm` | `--window-width` | Inner U-clip width at the base |
| Mouth Pinch | `mouth_pinch` | `0.3 mm` | `--mouth-pinch` | Total inward taper at the U-clip mouth (`16.7 mm` opening) |
| Clip Depth | `clip_depth` | `17.0 mm` | `--clip-depth` | Inner leg engagement depth along the window |
| Wall Thickness | `wall_thickness` | `1.7 mm` | `--wall` | Solid-perimeter wall thickness of the U-clip legs and back |
| Clip Height | `height` | `12.0 mm` | `--height` | Extruded Z height of the U-clip body |
| Hook Outer Diameter | `hook_od` | `16.0 mm` | `--hook-od` | Outer diameter of the `window_clip` C-hook |
| Hook Wall Thickness | `hook_wall` | `1.7 mm` | — | Radial wall thickness of the `window_clip` C-hook (matches clip wall) |
| Hook Height | `hook_height` | `6.0 mm` | `--hook-height` | Extruded Z height of the `window_clip` C-hook |
| Hook Sweep Angle | `hook_sweep_deg` | `220.0 deg` | — | Angular span of the C-hook arc |

### Derived Properties (`@property` on `Config`)
- `mouth_width`: `max(1.0, self.window_width - self.mouth_pinch)` — Effective U-clip opening width at the tips (`16.70 mm`).
- `hook_id`: `max(1.0, self.hook_od - 2.0 * self.hook_wall)` — Inner diameter of the `window_clip` C-hook (`12.60 mm`).

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: `window_clip` rests flat on `Z_min == 0.0 mm` (`bed_flat == true`).
2. **Support-Free FDM Overhangs**: All features are vertical 2D-to-3D extrusions (`0°` overhang), requiring zero supports.
3. **Top Surface Planarity**: The clip has a flat horizontal top face at `Z_max == 12.0 mm` (`top_normal == [0.0, 0.0, 1.0]`).
4. **Spring-Clip Fit**: `window_width = 17.0 mm` with `mouth_pinch = 0.3 mm` provides a `16.7 mm` mouth opening that gently flexes open to grip a `17.0 mm` window frame without slipping.
5. **CAD Exchange**: Clean analytical B-Rep surfaces exported as STEP (`AP214`) for Autodesk Fusion compatibility.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `window_clip`: `min_z == 0.0`, `bed_flat == true`, `top_planar == true`, `size_z == 12.0`, inner U-gap `17.0 mm` at base / `16.7 mm` at mouth.
- **Visual Inspection (`preview/window_clip_quad.png`)**:
  - **Isometric**: Verify U-clip proportions, C-hook attachment, and rounded tips.
  - **Top**: Verify `17.0 mm` -> `16.7 mm` U-channel taper, wall thickness, and C-hook opening.
  - **Front / Side**: Verify flat bed contact at `Z = 0` and `6.0 mm` hook height.
