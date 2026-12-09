# Vertical 3.5"/2.5" SSD Cradle + Pi 3B & Breadboard Tray (`ssd_cradle`)

Parametric vertical anti-tip cradle and electronics organizer tray modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and support-free FDM 3D printing.

Holds a stripped 3.5" external drive sled (metal U-frame + rear SATA-to-USB bridge endcap) with a 2.5" SSD upright against a cable-management box wall, while locking a **Raspberry Pi 3B** (`85.6 × 56.0 mm`) and a **400-point half-size breadboard** (`83.0 × 55.0 mm` default) into dedicated baseplate pockets so nothing tips or pulls GPIO jumper wires loose.

---

## Key Features
- **Integrated Anti-Tip Counterweight Tray**: The Raspberry Pi 3B and breadboard sit in recessed pockets on the inward baseplate, acting as a counterweight that makes tipping impossible.
- **Snug Gravity Drop-In Drive Cradle**: `36.0 mm`-tall walls with `1.5 mm` 45° inner lead-in chamfers, a low rear stop lip (`6.0 mm`) for cables, and a non-interfering front 2.5" SSD guide slot (`7.8 mm`).
- **Raspberry Pi 3B Pocket (`85.6 × 56.0 mm`)**: Low `6.0 mm` retaining rim with open cutouts for rear Ethernet/USB-A, side micro-USB power/HDMI (facing a `15.0 mm` cable channel), and front micro-SD access.
- **Stepped L-Shaped Baseplate (`140.0 mm` wide)**: Fits comfortably inside a `150 mm` cable box with the unused space beside the Pi pocket trimmed away.
- **Breadboard Pocket (`83.0 × 55.0 mm` default)**: Aligned directly in front of the Pi pocket for clean GPIO jumper routing, with an outer finger-lift notch.

---

## Quickstart

### Build Commands
```bash
# Full release build (STEP, STL, metrics.json, and all preview renderings)
./generate.sh

# Fast iteration build with lightweight filament-saving cutouts
./generate.sh --fast --views quad --lightweight

# Fast iteration build (solid base, STL, metrics.json, and Quad-View preview only)
./generate.sh --fast --views quad

# Customize for your exact caliper measurements
./generate.sh --fast --views quad \
  --sled-width 30.0 \
  --length 145.0 \
  --metal-length 110.0 \
  --pi-gap 22.0 \
  --bb-length 83.0 \
  --bb-width 55.0

# Show all project-specific CLI options
./generate.sh --help

# Clean generated artifacts
./clean.sh
```

---

## Project Files

- [`SPEC.md`](SPEC.md): Living specification synchronized with requirements, dimensions, and verification criteria.
- [`model.py`](model.py): Parametric `build123d` CAD model and verification harness.
- [`generate.sh`](generate.sh): Project build wrapper forwarding options to `model.py`.
- [`clean.sh`](clean.sh): Cleanup script (`--keep-step`, `--keep-preview`).
- `build/`: Generated `.step`, `.stl`, and `metrics.json`.
- `preview/`: Generated renderings and 2x2 Quad-View collages (`.png`).
