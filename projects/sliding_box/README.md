# Sliding Box

FDM-refined, stackable, support-free sliding dovetail box modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and STL export. Based on [Parametric Sliding Lid Box](https://www.printables.com/model/425966-parametric-sliding-lid-box) on Printables.

- **Strict `≤ 45°` double-bevel dovetail** (capped offset)
- **`0.25 mm` default sliding tolerance**
- **Durable `Ø1.5 mm` / `Ø1.8 mm` detent latches**
- **Stronger top rim** (top chamfer capped at `min(0.4 × wall, 1.2 mm)`)
- **Stackable lid** with recessed capsule finger scoops by default (`--grip-style raised` available)
- **Scoopable internal bottom fillet** (`--inner-fillet`, default `1.5 mm`)
- **Optional recessed text label** and separate multi-material inlay (`--label`, `--multi-material`)

---

## Quickstart

### Build Commands
```bash
# Full release build (STEP, STL, metrics.json, and all preview renderings)
./generate.sh

# Fast iteration build (STLs, metrics.json, and Quad-View previews only)
./generate.sh --fast --views quad

# Classic raised thumb grips instead of stackable recessed scoops
./generate.sh --grip-style raised

# Internal dimensions with a custom label & multi-material inlay
./generate.sh --dimension-type internal --width 60 --depth 45 --height 25 --label "M3" --multi-material

# Show all project-specific CLI options & parts
./generate.sh --help

# Clean generated artifacts
./clean.sh
```

---

## Project Files

- [`SPEC.md`](SPEC.md): Living specification synchronized with requirements, dimensions, and verification criteria.
- [`model.py`](model.py): Main parametric `build123d` CAD model and verification harness.
- [`generate.sh`](generate.sh): Project build wrapper forwarding options to `model.py`.
- [`clean.sh`](clean.sh): Cleanup script (`--keep-step`, `--keep-preview`).
- `build/`: Generated `.step`, `.stl`, and `metrics.json`.
- `preview/`: Generated renderings, `exploded.png`, and 2x2 Quad-View collages `.png`.
