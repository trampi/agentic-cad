# `hsw_ruler_pocket` — Honeycomb Storage Wall Dual Meter Ruler Pocket

A compact, slim, **100% support-free 2-piece Honeycomb Storage Wall (HSW)** vertical drop-in pocket for storing two meter rulers side by side (`35 × 17 × 240 mm` and `25 × 13 × 130 mm`).

## Features

- **100% Support-Free 2-Piece Dovetail Design**:
  - **`hsw_plug`** prints flat on its `45°` dovetail base (`0°` overhang), allowing the RostaP-spec `19.70 mm` hex barrel, 6× `0.80 mm` compliant flex beams, `0.80 mm` air gaps, and `20.75 mm` snap detents to print vertically with continuous perimeters and maximum strength.
  - **`ruler_pocket`** prints upright on its flat floor (`0°` overhang) with a recessed bottom-entry `45°` dovetail slot (`45°` self-supporting roof stop) so it slides down onto the mounted plug and sits flush against the HSW wall.
- **Dual Divided Compartments**: Side-by-side `36 × 18 mm` and `26 × 18 mm` pockets (`1.0 mm` drop-in clearance) separated by a `2.0 mm` internal divider.
- **Low-Profile Slim Front**: `65.0 mm` tall pocket with a flush `26.2 mm` outer depth so both the `240 mm` and `130 mm` rulers remain easy to grab.

## Usage

```bash
cd projects/hsw_ruler_pocket

# Fast iteration on a single part (STL + Quad-View)
./generate.sh --fast --part hsw_plug --views quad
./generate.sh --fast --part ruler_pocket --views quad

# Full release build (all STLs + STEPs + assembly.step)
./generate.sh

# Customize pocket height or dovetail clearance
./generate.sh --height 75 --dovetail-clearance 0.35
```

See [SPEC.md](SPEC.md) for the full parametric specification and verification criteria.
