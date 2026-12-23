# Minimal-Filament U-Shaped Toothbrush Holder (`toothbrush_holder`)

Parametric CAD and 3D-printing project modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and support-free FDM 3D printing.

Holds two upright toothbrushes:
- **Hydrophil wooden toothbrush** (`12 mm` max handle thickness $\rightarrow$ `14 mm` hole)
- **Oral-B manual toothbrush** (`15 mm` max handle thickness $\rightarrow$ `17 mm` hole)

Optimized for minimal filament usage with thin perimeter-friendly walls, a lightweight back-spine cutout window, rounded arm corners, and low locator rings with central drainage holes. Prints flat on its back spine with **zero supports**.

---

## Quickstart

### Build Commands
```bash
# Full release build (STEP, STL, metrics.json, and all preview renderings)
./generate.sh

# Fast iteration build (STLs, metrics.json, and Quad-View previews only)
./generate.sh --fast --views quad

# Customize dimensions
./generate.sh --oralb-d 15.5 --wood-d 12.5 --height 65 --clearance 1.2

# Disable spine cutout window or reference brushes
./generate.sh --no-window --no-brushes

# Show all project-specific CLI options & parts
./generate.sh --help

# Clean generated artifacts
./clean.sh
```

---

## Project Files

- [`SPEC.md`](SPEC.md): Living specification synchronized with user requirements, dimensions, and verification criteria.
- [`model.py`](model.py): Main parametric `build123d` CAD model and verification harness.
- [`generate.sh`](generate.sh): Project build wrapper forwarding options to `model.py`.
- [`clean.sh`](clean.sh): Cleanup script (`--keep-step`, `--keep-preview`).
- `build/`: Generated `.step`, `.stl`, and `metrics.json`.
- `preview/`: Generated renderings and 2x2 Quad-View collages `.png`.
