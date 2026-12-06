# Window Hook (`window_hook`)

Parametric CAD and 3D-printing project modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and STL export for FDM 3D printing.

Includes:
- **`window_clip`**: U-shaped spring-clip holder for a **17 mm** window frame (`16.7 mm` mouth taper) with an enlarged **16 mm OD, 6 mm tall** C-hook for Christmas decorations.
- **`l_bracket`**: Faithful parametric re-creation of the reference L-bracket corner hook (`obj_1_Zusammenbau.stl`).

---

## Quickstart

### Prerequisites
- Python 3.10+
- `build123d` and `Pillow`
- `openscad` (optional, for automated multi-view preview renderings; includes pure-Python fallback renderer)

### Build Commands
```bash
# Full release build (STEP, STL, metrics.json, and all preview renderings)
./generate.sh

# Fast iteration build (STLs, metrics.json, and Quad-View previews only)
./generate.sh --fast --views quad

# Build only the 17 mm window clip with custom dimensions
./generate.sh --part window_clip --window-width 17.0 --mouth-pinch 0.3 --hook-od 16.0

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
