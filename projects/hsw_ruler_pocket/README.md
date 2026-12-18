# `hsw_ruler_pocket` — Honeycomb Storage Wall Dual Meter Ruler Pocket

A compact, slim, **100% support-free 2-piece Honeycomb Storage Wall (HSW)** vertical drop-in pocket for storing two meter rulers side by side (`35 × 17 × 240 mm` and `25 × 13 × 130 mm`).

## Features

- **4 Printable Parts**:
  - **`ruler_pocket`**: Dual-compartment slim pocket (`36 × 18 mm` and `26 × 18 mm` slots, `65.0 mm` tall) with a recessed bottom-entry `45°` dovetail slot (`20.2 → 27.2 mm`).
  - **`hsw_plug`**: Single flat-top RostaP-spec compliant snap-fit HSW hex plug (`19.70 mm` barrel, `20.75 mm` snap detents, solid core) on a `25.0 mm` tall `45°` dovetail slider.
  - **`hsw_single_insert`**: Standalone single solid-filled flat-top HSW insert (`22.50 mm` flange, solid hex center, no dovetails).
  - **`hsw_double_insert`**: Standalone double flat-top HSW insert (`2×` solid-core hex cells at `23.6 mm` pitch, `2.5 mm` flange, no dovetails).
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
