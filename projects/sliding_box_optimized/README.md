# Sliding Box Optimized

Lightweight, low-infill, slim-lid evolution of [`sliding_box`](../sliding_box/) modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d). Based on [Parametric Sliding Lid Box](https://www.printables.com/model/425966-parametric-sliding-lid-box) on Printables.

Optimizations over standard `sliding_box`:
- **`2.0 mm` perimeter-friendly walls** (5 × `0.4 mm` nozzle lines — prints solid with virtually zero infill)
- **`1.6 mm` independent floor** (8 × `0.2 mm` layers)
- **`2.6 mm` slim lid** (`2.35 mm` actual height, down from `4.25 mm`!)
- **Strict `≤ 45°` double-bevel dovetail** scaled cleanly to the slim lid
- **Scaled detent latches** (`Ø1.2 mm` bump / `Ø1.44 mm` pocket)
- **Stackable recessed thumb scoops** (`0.5 mm` deep; `--grip-style raised` available)
- **Scoopable internal bottom fillet** (`1.2 mm` default)

---

## Quickstart

```bash
# Full release build (STEP, STL, metrics.json)
./generate.sh

# Fast iteration build (STLs, metrics.json, and Quad-View previews)
./generate.sh --fast --views quad

# Customize wall, floor, and lid thickness independently
./generate.sh --wall-thickness 1.6 --floor-thickness 1.2 --lid-thickness 2.4

# Internal dimensions + multi-material label
./generate.sh --dimension-type internal --width 60 --depth 45 --height 25 --label "M3" --multi-material

# Show all options
./generate.sh --help
```

---

## Project Files

- [`SPEC.md`](SPEC.md): Living specification synchronized with requirements, dimensions, and verification criteria.
- [`model.py`](model.py): Main parametric `build123d` CAD model and verification harness.
- [`generate.sh`](generate.sh): Project build wrapper forwarding options to `model.py`.
- [`clean.sh`](clean.sh): Cleanup script (`--keep-step`, `--keep-preview`).
- `build/`: Generated `.step`, `.stl`, and `metrics.json`.
- `preview/`: Generated renderings, `exploded.png`, and 2x2 Quad-View collages `.png`.
