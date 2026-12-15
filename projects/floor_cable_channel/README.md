# Floor Cable Channel

Low-profile, segmented floor cable cover for a flat 5.0 × 2.5 mm cable running diagonally (≈ 1.27 m) across a parquet floor. Printed in wood-filled PLA, joined with a wide central filleted dovetail, and attached residue-free with a washi-tape + double-sided-tape sandwich.

Modeled in pure Python using [`build123d`](https://github.com/gumyr/build123d) for native STEP export (Autodesk Fusion) and STL export for FDM 3D printing.

## Features
- 45 mm wide, 4.4 mm high "speed-bump" profile with ≈ 12° ramps feathering to 0.6 mm edges.
- Open-bottom 5.4 × 2.8 mm groove (cable lies on the floor, roof bridges over it).
- Wide central filleted dovetail joint (0.2 mm clearance) drops in from above, no added height.
- Tapered end caps; the cable exits through the top of the taper.
- Pinch ribs inside both segments and end caps grip the cable.
- Completely flat underside for residue-free washi-tape + double-sided-tape mounting.

## Print List (Prusa Core One, 250 × 220 bed)
| STL | Qty |
| :--- | :--- |
| `build/segment.stl` | 5 |
| `build/end_cap_male.stl` | 1 |
| `build/end_cap_female.stl` | 1 |

## Installation (floor-safe)
1. Lay the cable in a straight line and mark the route.
2. Stick two strips of low-tack washi/painter's tape (12 mm) along the route, 6–18 mm either side of the cable centreline.
3. Put thin double-sided tape on top of the washi tape (or on the flat underside of the parts).
4. Lay the cable, press `end_cap_male`, the segments and `end_cap_female` over it, dropping the dovetail joints together from above.
5. Removal: lift the parts and peel off the washi tape.

---

## Quickstart

### Build Commands
```bash
./generate.sh                                   # Full release build
./generate.sh --fast --views quad               # Fast iteration
./generate.sh --fast --part segment --views quad
./generate.sh --segment-length 200 --segments 6 # Re-tune run length
./generate.sh --help
./clean.sh
```

---

## Project Files
- [`SPEC.md`](SPEC.md): Living specification.
- [`model.py`](model.py): Parametric `build123d` model and verification harness.
- [`generate.sh`](generate.sh) / [`clean.sh`](clean.sh): Build & cleanup wrappers.
- `build/`: Generated `.step`, `.stl`, `metrics.json`.
- `preview/`: Renderings and Quad-View collages.
