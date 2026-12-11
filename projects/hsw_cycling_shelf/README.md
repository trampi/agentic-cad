# HSW Cycling Shelf (`hsw_cycling_shelf`)

Parametric friction-fit shelf for the Honeycomb Storage Wall (HSW) cycling helmet hanger (`hanger_h045mm_w050mm_d020mm.stl`), modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and support-free FDM 3D printing.

---

## Features

- **Friction-Fit Hex Sockets**: Two `26.0 mm` deep blind hexagonal sockets (`0.15 mm` per-side clearance) that slide snugly onto the hanger's `8.0 mm` flat-to-flat hexagonal prongs (`50.0 mm` inner spacing).
- **Low Lever-Arm Layout**: Compact `140 × 95 mm` footprint shifted `30.0 mm` backward toward the wall (only `57.0 mm` forward cantilever beyond the prongs).
- **Ventilated Tray & Raised Lip**: `8.0 mm` perimeter lip keeps cycling gloves, a buff, and a cycling cap in place, while `5` diamond-ended slots ventilate damp gear.
- **100% Support-Free Printing**: Stands on its rear edge (`Z = 0`) with `45°` socket gussets and a `45°` front lip bevel.

---

## Quickstart

### Prerequisites
- Python 3.10+
- `build123d` and `Pillow`
- `openscad` (optional, for automated multi-view preview renderings)

### Build Commands
```bash
# Full release build (STEP, STL, metrics.json, and all preview renderings)
./generate.sh

# Fast iteration build (STLs, metrics.json, and Quad-View previews only)
./generate.sh --fast --views quad

# Build only the minimal friction-fit test coupon
./generate.sh --part fit_test --views none

# Override key dimensions
./generate.sh --fast --views quad --clearance 0.20 --width 150 --depth 100

# Show all project-specific CLI options & parts
./generate.sh --help

# Clean generated artifacts
./clean.sh

# Preview in the static web gallery & 3D customizer (from repo root)
python3 ../../scripts/build_site.py --out ../../_site --serve
```

---

## Project Files

- [`SPEC.md`](SPEC.md): Living specification synchronized with user requirements, dimensions, and verification criteria.
- [`model.py`](model.py): Main parametric `build123d` CAD model and verification harness.
- [`generate.sh`](generate.sh): Project build wrapper forwarding options to `model.py`.
- [`clean.sh`](clean.sh): Cleanup script (`--keep-step`, `--keep-preview`).
- `build/`: Generated `.step`, `.stl`, and `metrics.json`.
- `preview/`: Generated renderings and 2x2 Quad-View collages `.png`.
