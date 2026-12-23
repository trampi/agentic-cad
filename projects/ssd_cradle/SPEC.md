# Project Specification: Vertical 3.5"/2.5" SSD Cradle + Pi 3B & Breadboard Tray (`ssd_cradle`)

> **Created**: `2026-12-09` · **Living Specification**: Keep this document synchronized with all user requirements, parametric dimensions, design constraints, and verification criteria before and after every CAD iteration.

---

## 1. Overview & Purpose

This project provides a single-piece, 3D-printable **vertical anti-tip cradle and organizer tray** for a stripped 3.5" external hard drive sled (metal U-frame + black rear SATA-to-USB bridge endcap holding a 2.5" Crucial SSD), a **Raspberry Pi 3B** (`85.6 × 56.0 mm`), and a **400-point half-size breadboard** (`83.0 × 55.0 mm` default) inside a cable-management box.

**Problem Solved**:
- Standing the narrow 3.5" metal sled upright on its ~30 mm edge makes it unstable; when it tips inward, it falls onto the Raspberry Pi and breadboard, bending GPIO pins and disconnecting jumper wires.
- Inside the wider 3.5" metal U-frame, the 7 mm-thick 2.5" SSD cantilevers and leans sideways, putting mechanical strain on the SATA connector.
- Integrating pockets for the Raspberry Pi 3B and breadboard directly into the inward anti-tip base uses their weight as a counterweight and locks all three components into fixed relative positions so jumper wires stay intact.

**Design Strategy**:
- **Asymmetric wall-hugging drive cradle**: Minimal outer wall (`2.4 mm`, 3 solid perimeters with zero infill) on the box-wall side (`-X`, open SSD side) with tall (`36.0 mm`) gravity drop-in walls, 45° chamfered top lead-ins (`1.0 mm`), a low rear stop lip (`6.0 mm`) for cable clearance, and a non-interfering front 2.5" SSD guide slot (`7.8 mm`) on a slim `1.6 mm` shell-only baseplate.
- **Contour-fitted baseplate (< 150 mm box width)**: Total width is `140.0 mm` (`10.0 mm` clearance inside a `150 mm` cable box). The Pi 3B pocket is centered in X on the breadboard pocket (`X = 64.1..126.5 mm`), and both the unused `+X` area beside the Pi (`126.5..140.0 mm`) and the unused area in front of the SSD cage (`Y = 150.0..163.0 mm`, `X = 0..50.6 mm`) are trimmed away to save filament.
- **Clear cable channel & smart gusset placement**: Centering the Pi on the breadboard opens a `28.5 mm` gap between the drive cradle and the Pi pocket (`15.0 mm` minimum to the breadboard) for the Pi's micro-USB power plug. The three reinforcing gussets sit at the rear (`Y = 0`), in the gap between the Pi and breadboard, and at the front of the drive cradle—leaving the Pi's side-port zone unobstructed.
- **Raspberry Pi 3B pocket**: `85.6 × 56.0 mm` nominal (+ `0.8 mm` clearance per side) with low `6.0 mm` perimeter walls (`2.4 mm` thick) and cutouts for the rear Ethernet/USB-A ports, side micro-USB/HDMI ports, and front micro-SD card.
- **Breadboard pocket (rotated 90°)**: Positioned in front of the Pi pocket with its long axis along `X` (`83.0 × 55.0 mm` default for a standard 400-point half-size breadboard, + `0.8 mm` clearance per side), `6.0 mm` rim, front finger-lift notch, and a guaranteed `15.0 mm` margin (`bb_ssd_margin`) from the SSD cage wall (`4.0 mm` clear past the front gusset tip).

---

## 2. Parts & Assembly Architecture

| Part / Assembly | Output Files | Role & Key Features |
| :--- | :--- | :--- |
| `ssd_cradle` | `build/ssd_cradle.stl`, `build/ssd_cradle.step` | Single-piece vertical SSD anti-tip cradle integrated with a Raspberry Pi 3B pocket and breadboard pocket on a flat `Z = 0` baseplate. |

---

## 3. Parametric Dimensions & Configuration

All primary parameters are stored in `Config` inside [`model.py`](model.py) and exposed to both the CLI and static web customizer.

### Coordinate Convention
- **X-axis (Width)**: `X = 0` is the outer face on the **box-wall side** (open SSD side). `+X` extends inward across the cable channel to the **Raspberry Pi 3B & breadboard pockets**.
- **Y-axis (Length)**: `Y = 0` is the **rear** (drive power/USB cables and Pi Ethernet/USB-A ports). `+Y` extends forward toward the front of the SSD and the breadboard pocket.
- **Z-axis (Height)**: `Z = 0` is the flat bottom resting on the print bed and cable-box floor.

### Primary Parameters

| Parameter | `Config` Field | Default | CLI Flag | Description |
| :--- | :--- | :--- | :--- | :--- |
| Sled Width | `sled_width` | `30.0 mm` | `--sled-width` | Outer thickness of the 3.5" metal sled / rear endcap |
| Slip-Fit Clearance | `clearance` | `0.4 mm` | `--clearance` | Per-side drop-in clearance for sled and SSD slot |
| Cradle Length | `cradle_length` | `150.0 mm` | `--length` | Front-to-back length of the drive cradle walls (Y) |
| Metal Frame Length | `metal_frame_length` | `95.0 mm` | `--metal-length` | Unobstructed 3.5" sled zone before front 2.5" SSD guide |
| Base Thickness | `base_thickness` | `1.6 mm` | `--base-thickness` | Solid shell-only floor thickness on print bed (`Z = 0`) |
| Wall Height | `wall_height` | `36.0 mm` | `--wall-height` | Drive cradle side wall height above base floor |
| Wall Thickness | `wall_thickness` | `2.4 mm` | `--wall-thickness` | Zero-infill (3-perimeter) drive channel walls and end stops |
| Front Stop Height | `front_stop_height` | `18.0 mm` | — | Front end-stop height above cradle floor |
| Rear Lip Height | `rear_lip_height` | `6.0 mm` | `--rear-lip` | Low rear stop lip height above floor (`0.0` = open rear) |
| Lead-In Chamfer | `lead_in_chamfer` | `1.0 mm` | — | 45° chamfer along inner top edges of drive walls |
| Corner Radius | `corner_radius` | `4.0 mm` | — | Outer `+X` baseplate corner fillet radius |
| Cable Channel Gap | `pi_cable_gap` | `15.0 mm` | `--pi-gap` | Clear X gap between drive cradle wall and Pi pocket |
| Gusset Height | `gusset_height` | `20.0 mm` | — | Height of triangular drive-wall stiffener gussets above base |
| Gusset Thickness | `gusset_thickness` | `2.4 mm` | — | Thickness of each reinforcing gusset rib |
| 2.5" SSD Thickness | `ssd_thickness` | `7.0 mm` | `--ssd-thickness` | Thickness of the 2.5" SSD |
| SSD-to-Spine Gap | `ssd_spine_gap` | `2.0 mm` | `--ssd-spine-gap` | Gap between the solid metal spine (`+X` inner wall) and 2.5" SSD |
| SSD Support Height | `ssd_support_height` | `28.0 mm` | — | Height of the front 2.5" SSD guide blocks above base floor |
| Pi Length | `pi_length` | `85.6 mm` | `--pi-length` | Raspberry Pi 3B board length along Y |
| Pi Width | `pi_width` | `56.0 mm` | `--pi-width` | Raspberry Pi 3B board width along X |
| Pi Clearance | `pi_clearance` | `0.8 mm` | `--pi-clearance` | Per-side clearance inside the Pi pocket |
| Breadboard Length | `breadboard_length` | `83.0 mm` | `--bb-length` | Breadboard long dimension along X (rotated 90°, default: 400-pt half-size) |
| Breadboard Width | `breadboard_width` | `55.0 mm` | `--bb-width` | Breadboard short dimension along Y (rotated 90°, default: 400-pt half-size) |
| Breadboard Clearance | `breadboard_clearance` | `0.8 mm` | `--bb-clearance` | Per-side clearance inside the breadboard pocket |
| Breadboard-to-SSD Margin | `bb_ssd_margin` | `15.0 mm` | `--bb-ssd-margin` | Minimum X margin between SSD cage wall and breadboard pocket |
| Pi-to-Breadboard Gap | `pi_bb_gap` | `12.0 mm` | `--pi-bb-gap` | Y spacing between the Pi pocket and breadboard pocket |
| Pocket Rim Height | `pocket_rim_height` | `6.0 mm` | `--pocket-height` | Retaining wall height above base floor for Pi & breadboard |
| Pocket Wall Thickness | `pocket_wall_thickness` | `2.4 mm` | — | Zero-infill (3-perimeter) wall thickness of Pi & breadboard pocket rims |
| Lightweight Cutouts | `lightweight` | `False` | `--lightweight` | Optional floor cooling/truss windows & 45°-chamfered SSD wall cutouts |

### Derived Properties (`@property` on `Config`)
- `channel_width`: `sled_width + 2.0 * clearance` (`30.8 mm`)
- `pi_inner_x` / `pi_inner_y`: `pi_width + 2 * pi_clearance` (`57.6 mm`) × `pi_length + 2 * pi_clearance` (`87.2 mm`)
- `bb_inner_x` / `bb_inner_y`: `breadboard_length + 2 * breadboard_clearance` (`84.6 mm`) × `breadboard_width + 2 * breadboard_clearance` (`56.6 mm`)
- `bb_x_min`: `inner_wall_outer_x + max(pi_cable_gap, bb_ssd_margin)` (`50.6 mm`)
- `pi_x_min`: `max(inner_wall_outer_x + pi_cable_gap, bb_x_min + (bb_outer_x - pi_outer_x) / 2.0)` (`64.1 mm`, centered on breadboard)
- `total_width`: `max(pi_x_min + pi_outer_x, bb_x_min + bb_outer_x)` (`140.0 mm` — `< 150.0 mm` box width)
- `tray_length`: `max(cradle_length, bb_start_y + bb_outer_y)` (`163.0 mm`)
- `total_height`: `base_thickness + wall_height` (`37.6 mm`)
- `ssd_slot_width`: `ssd_thickness + 2.0 * clearance` (`7.8 mm`)

---

## 4. Functional & FDM Printability Constraints

1. **Print-Bed Adhesion**: Flat bottom face at `Z_min == 0.0 mm` (`bed_flat == true`) across the L-shaped `140.0 × 163.0 mm` tray footprint.
2. **Support-Free FDM Geometry**: Zero unsupported overhangs; all walls and pocket rims are vertical, drive top lead-ins are 45° chamfers, and gussets taper cleanly from the base plate.
3. **Top Surface Planarity**: Drive cradle side walls terminate in a horizontal planar face (`Z_max == 37.6 mm`, `top_normal == [0.0, 0.0, 1.0]`, `top_planar == true`).
4. **Printer & Box Envelope**: Fits comfortably inside the `150 mm`-wide cable box (`140.0 mm` width) and prints in one piece on standard ≥ 220×220 mm print beds (`140.0 × 163.0 × 37.6 mm`) in PLA or PETG (0.4 mm nozzle, 3-perimeter zero-infill walls).
5. **CAD Exchange**: Pure `build123d` analytical B-Rep geometry exported as STEP (`AP214`) for Autodesk Fusion compatibility.

---

## 5. Verification & Acceptance Criteria

- **Automated Metrics (`build/metrics.json`)**:
  - `ssd_cradle`: `size_x == 140.0` (`< 150.0 mm`), `size_y == 163.0`, `size_z == 37.6`, `min_z == 0.0`, `bed_flat == true`, `top_planar == true`.
  - 3.5" sled channel: `30.80 mm`; front 2.5" SSD guide slot: `7.80 mm` over `50.20 mm`.
  - Pi 3B pocket: `57.60 × 87.20 mm` clear; Breadboard pocket (rotated 90°): `84.60 × 56.60 mm` clear, `15.00 mm` from SSD cage wall.
- **Visual Inspection (`preview/ssd_cradle_quad.png`)**:
  - **Isometric**: Verify drive cradle, 3 gussets (with middle gusset clear of Pi side ports), Pi pocket with port cutouts, and front breadboard pocket with lift notch.
  - **Top**: Verify clear cable channel between drive and Pi, rear Ethernet/USB-A opening, side micro-USB/HDMI opening, and aligned Pi + breadboard column.
  - **Front / Side**: Verify flat bed contact (`Z = 0`), pocket rim heights (`6.0 mm`), and flat horizontal drive wall tops (`37.6 mm`).
