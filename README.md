# Parametric CAD & 3D-Printing Workspace (`build123d`)

**[Live 3D Showcase & Parametric Customizer →](https://trampi.github.io/agentic-cad/)**

A generalized multi-project CAD workspace engineered for **Agentic Coding**, **support-free FDM 3D printing**, and **Autodesk Fusion STEP exchange**. Every project lives under `projects/<name>/` with its own living specification (`SPEC.md`), parametric Python model (`model.py`), build scripts (`generate.sh`, `clean.sh`), and generated artifacts (`build/`, `preview/`).

---

## Prerequisites

- Python 3.11–3.14
- Pinned CAD & site dependencies in [`requirements.txt`](requirements.txt) (`build123d==0.15.0`, `nanocct==8.0.2.2`, `anytree==2.13.0`, `typing_extensions==4.16.0`, `pillow==13.0.0`) — shared across local, CI, and the browser Pyodide worker
- `openscad` (optional, used strictly as a headless renderer for multi-view preview PNGs)

```bash
pip install -r requirements.txt
```

---

## Repository Structure

- [`AGENTS.md`](AGENTS.md): Workspace guidelines, `SPEC.md`-synchronized iteration loop, and `build123d` modeling standards.
- [`template/`](template/): Canonical project template (`generate.sh`, `clean.sh`, `model.py`, `SPEC.md`, `README.md`).
- [`web/`](web/): Static Three.js + Pyodide (`OCP.wasm`) gallery & parametric 3D customizer frontend.
- [`scripts/build_site.py`](scripts/build_site.py): Static site builder emitting `_site/` for local preview (`--serve`) or GitHub Pages ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)).
- [`scripts/test_web_ui.py`](scripts/test_web_ui.py): Automated worker contract & Playwright headless Chromium E2E test verifying live WASM slider rebuilds and `CacheStorage` reloads.
- [`.agents/skills/new-project/SKILL.md`](.agents/skills/new-project/SKILL.md): Skill for scaffolding and implementing new CAD projects from `template/`.
- `projects/`: Individual parametric CAD projects (newest first):
  - [`projects/toothbrush_holder/`](projects/toothbrush_holder/): Minimal-filament U-shaped holder for two upright toothbrushes.
  - [`projects/sliding_box_optimized/`](projects/sliding_box_optimized/): Lightweight low-infill sliding dovetail storage box with slim lid.
  - [`projects/sliding_box/`](projects/sliding_box/): Stackable sliding dovetail box (hidden reference superseded by `sliding_box_optimized`).
  - [`projects/hsw_ruler_pocket/`](projects/hsw_ruler_pocket/): Support-free HSW dual folding-ruler pocket and inserts.
  - [`projects/hsw_cycling_shelf/`](projects/hsw_cycling_shelf/): Friction-fit honeycomb shelf for HSW cycling helmet hangers.
  - [`projects/ssd_cradle/`](projects/ssd_cradle/): Vertical 3.5"/2.5" SSD cradle with Pi 3B and breadboard tray.
  - [`projects/window_hook/`](projects/window_hook/): U-shaped spring-clip decoration hook for 17 mm window frames.
  - [`projects/floor_cable_channel/`](projects/floor_cable_channel/): Low-profile segmented floor cable cover with dovetail joints.
  - [`projects/keyboard_foot/`](projects/keyboard_foot/): Parametric replacement flip-out keyboard tilt foot.
  - [`projects/remote_stand/`](projects/remote_stand/): Sculptural 4-slot stepped couch-table remote stand.
  - [`projects/hose_hook/`](projects/hose_hook/): Reference project — universal wall mount and quick-release hose hook.

---

## Quickstart

### Build & Serve the Static Web Showcase (Gallery + Live 3D Customizer)

Live preview: <https://trampi.github.io/agentic-cad/>

```bash
# Build static gallery, default meshes, thumbnails, and parameter schemas into _site/
python3 scripts/build_site.py --out _site --serve
# Open http://127.0.0.1:8000/ in your browser

# Run automated web customizer & Playwright E2E slider tests (use --skip-browser for fast offline checks)
# Requires: pip install -r requirements-ci.txt && python3 -m playwright install chromium
python3 scripts/test_web_ui.py --site-dir _site
```

To include real-life photos of printed parts in the web showcase, add `.jpg`/`.png`/`.webp` images (plus an optional `captions.json` mapping filenames to captions) under `projects/<name>/photos/`. Keep raw photos stripped of EXIF metadata before committing; `build_site.py` also strips EXIF, auto-orients, and generates web thumbnails during the site build.

### Build an Existing Project (`projects/hose_hook`)
```bash
cd projects/hose_hook

# Full release build: STEP for Autodesk Fusion, STL for 3D printing, metrics.json & all previews
./generate.sh

# Fast iteration (STLs & Quad-Views in ~2-3s, skips STEP export)
./generate.sh --fast --part hose_hook --views quad

# Clean generated artifacts
./clean.sh
```

### Start a New Project
- **With an AI Agent**: Ask to create a new CAD project (triggers the `new-project` skill in `.agents/skills/new-project/SKILL.md`), which gathers requirements, copies `template/` into `projects/<new_name>/`, writes `SPEC.md`, implements `model.py`, and verifies the initial build.
- **Manually**:
  ```bash
  cp -r template projects/my_project
  cd projects/my_project
  ./generate.sh --fast --views quad
  ```
