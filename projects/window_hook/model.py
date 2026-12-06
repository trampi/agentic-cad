#!/usr/bin/env python3
"""
Parametric Window Hook & L-Bracket Project (build123d)
Engineered for Autodesk Fusion STEP exchange and support-free FDM 3D printing.

Parts:
  - window_clip : U-shaped spring-clip holder for a 17 mm window frame with an
                  enlarged C-hook (16 mm OD, 6 mm tall) for Christmas decorations.
  - l_bracket   : Faithful parametric re-creation of the reference L-bracket
                  corner hook (obj_1_Zusammenbau.stl).
"""

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List

from build123d import *
from build123d import Shape


# ====================================================================
# CONFIGURATION & DEFAULT PARAMETERS
# ====================================================================

@dataclass
class Config:
    # U-clip (17 mm window holder) parameters
    window_width: float = field(
        default=17.0,
        metadata={"label": "Window Width", "min": 8.0, "max": 40.0, "step": 0.5, "unit": "mm", "group": "Window Clip", "cli": "--window-width"},
    )
    mouth_pinch: float = field(
        default=0.3,
        metadata={"label": "Mouth Spring Pinch", "min": 0.0, "max": 1.5, "step": 0.05, "unit": "mm", "group": "Window Clip", "cli": "--mouth-pinch"},
    )
    clip_depth: float = field(
        default=22.0,
        metadata={"label": "Clip Leg Depth", "min": 10.0, "max": 40.0, "step": 1.0, "unit": "mm", "group": "Window Clip", "cli": "--clip-depth"},
    )
    wall_thickness: float = field(
        default=2.4,
        metadata={"label": "Wall Thickness", "min": 1.5, "max": 5.0, "step": 0.1, "unit": "mm", "group": "Window Clip", "cli": "--wall"},
    )
    height: float = field(
        default=20.0,
        metadata={"label": "Clip / Bracket Height", "min": 8.0, "max": 40.0, "step": 1.0, "unit": "mm", "group": "General", "cli": "--height"},
    )

    # Enlarged C-hook for Christmas decorations (window_clip)
    hook_od: float = field(
        default=16.0,
        metadata={"label": "Hook Outer Diameter", "min": 10.0, "max": 28.0, "step": 0.5, "unit": "mm", "group": "Decoration Hook", "cli": "--hook-od"},
    )
    hook_wall: float = field(
        default=2.2,
        metadata={"label": "Hook Wall Thickness", "min": 1.5, "max": 4.5, "step": 0.1, "unit": "mm", "group": "Decoration Hook"},
    )
    hook_height: float = field(
        default=6.0,
        metadata={"label": "Hook Height", "min": 3.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Decoration Hook", "cli": "--hook-height"},
    )
    hook_sweep_deg: float = field(
        default=220.0,
        metadata={"label": "Hook Sweep Angle", "min": 160.0, "max": 250.0, "step": 5.0, "unit": "deg", "group": "Decoration Hook"},
    )

    # Re-created reference L-bracket parameters (obj_1_Zusammenbau.stl)
    l_leg_x: float = field(
        default=21.0,
        metadata={"label": "L-Bracket Leg X", "min": 10.0, "max": 40.0, "step": 0.5, "unit": "mm", "group": "Reference L-Bracket"},
    )
    l_leg_y: float = field(
        default=15.7,
        metadata={"label": "L-Bracket Leg Y", "min": 10.0, "max": 40.0, "step": 0.5, "unit": "mm", "group": "Reference L-Bracket"},
    )
    l_wall: float = field(
        default=1.9,
        metadata={"label": "L-Bracket Wall", "min": 1.2, "max": 4.0, "step": 0.1, "unit": "mm", "group": "Reference L-Bracket"},
    )
    l_hook_od: float = field(
        default=11.4,
        metadata={"label": "L-Bracket Hook OD", "min": 8.0, "max": 20.0, "step": 0.2, "unit": "mm", "group": "Reference L-Bracket"},
    )
    l_hook_height: float = field(
        default=4.0,
        metadata={"label": "L-Bracket Hook Height", "min": 2.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Reference L-Bracket"},
    )

    @property
    def mouth_width(self) -> float:
        """Effective U-clip opening width at the tips."""
        return max(1.0, self.window_width - self.mouth_pinch)

    @property
    def hook_id(self) -> float:
        """Inner diameter of the window_clip C-hook."""
        return max(1.0, self.hook_od - 2.0 * self.hook_wall)


# ====================================================================
# 2D SKETCH HELPERS & PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def _make_c_hook_sketch(
    x_wall: float,
    cy: float,
    r_out: float,
    r_in: float,
    sweep_deg: float,
) -> Sketch:
    """Create a 2D C-hook annular sector sketch tangent to the outer wall x=x_wall."""
    cx = x_wall - r_in
    theta_start = 0.0
    theta_end = sweep_deg

    def pt(r: float, deg: float) -> tuple[float, float]:
        rad = math.radians(deg)
        return (cx + r * math.cos(rad), cy + r * math.sin(rad))

    theta_mid = 0.5 * (theta_start + theta_end)
    p_out_start = pt(r_out, theta_start)
    p_out_mid = pt(r_out, theta_mid)
    p_out_end = pt(r_out, theta_end)
    p_in_end = pt(r_in, theta_end)
    p_in_mid = pt(r_in, theta_mid)
    p_in_start = pt(r_in, theta_start)

    with BuildSketch() as hook_sk:
        with BuildLine():
            ThreePointArc(p_out_start, p_out_mid, p_out_end)
            Line(p_out_end, p_in_end)
            ThreePointArc(p_in_end, p_in_mid, p_in_start)
            Line(p_in_start, p_out_start)
        make_face()
    return hook_sk.sketch


def create_window_clip(cfg: Config) -> Part:
    """Create the 17 mm U-shaped spring-clip holder with enlarged Christmas decoration C-hook."""
    w_wall = cfg.wall_thickness
    w_in = cfg.window_width
    pinch_half = cfg.mouth_pinch / 2.0
    y_top = w_wall + cfg.clip_depth
    x_outer_right = 2.0 * w_wall + w_in

    with BuildPart() as part_bp:
        # 1. U-shaped spring-clip body
        with BuildSketch(Plane.XY) as u_sk:
            with BuildLine():
                Polyline(
                    (0.0, 0.0),
                    (x_outer_right, 0.0),
                    (x_outer_right, y_top),
                    (w_wall + w_in - pinch_half, y_top),
                    (w_wall + w_in, w_wall),
                    (w_wall, w_wall),
                    (w_wall + pinch_half, y_top),
                    (0.0, y_top),
                    close=True,
                )
            make_face()
            # Round the mouth tips for smooth window insertion
            top_verts = [v for v in u_sk.vertices() if abs(v.Y - y_top) < 1e-3]
            if top_verts:
                fillet(top_verts, radius=min(0.6, w_wall * 0.3))
        extrude(amount=cfg.height)

        # 2. Enlarged C-hook on the left outer leg at Z = 0..hook_height
        r_out = cfg.hook_od / 2.0
        r_in = max(1.0, r_out - min(cfg.hook_wall, w_wall - 0.15))
        cy = y_top - r_out * 0.70
        with BuildSketch(Plane.XY):
            insert(_make_c_hook_sketch(
                x_wall=0.0,
                cy=cy,
                r_out=r_out,
                r_in=r_in,
                sweep_deg=cfg.hook_sweep_deg,
            ))
        extrude(amount=min(cfg.hook_height, cfg.height))

    part = part_bp.part
    part.label = "WindowClip"
    return part


def create_l_bracket(cfg: Config) -> Part:
    """Re-create the reference L-shaped corner bracket with C-hook (obj_1_Zusammenbau.stl)."""
    w = cfg.l_wall
    lx = cfg.l_leg_x
    ly = cfg.l_leg_y

    with BuildPart() as part_bp:
        # 1. L-shaped bracket wall
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(
                    (0.0, 0.0),
                    (lx, 0.0),
                    (lx, w),
                    (w, w),
                    (w, ly),
                    (0.0, ly),
                    close=True,
                )
            make_face()
        extrude(amount=cfg.height)

        # 2. Compact C-hook at Z = 0..l_hook_height
        r_out = cfg.l_hook_od / 2.0
        r_in = max(1.0, r_out - min(w - 0.15, w))
        cy = ly - r_out * 0.45
        with BuildSketch(Plane.XY):
            insert(_make_c_hook_sketch(
                x_wall=0.0,
                cy=cy,
                r_out=r_out,
                r_in=r_in,
                sweep_deg=215.0,
            ))
        extrude(amount=min(cfg.l_hook_height, cfg.height))

    part = part_bp.part
    part.label = "LBracket"
    return part


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    return [
        {
            "name": "window_clip",
            "shape": create_window_clip(cfg),
            "color": (0.20, 0.55, 0.45),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (0.0, 0.0, 0.0),
            "exploded_offset": (0.0, 0.0, 0.0),
        },
        {
            "name": "l_bracket",
            "shape": create_l_bracket(cfg),
            "color": (0.35, 0.50, 0.75),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (45.0, 0.0, 0.0),
            "exploded_offset": (55.0, 0.0, 0.0),
        },
    ]


# ====================================================================
# SANITY CHECKS & GEOMETRIC METRICS (AGENTIC FEEDBACK)
# ====================================================================

def analyze_part_geometry(name: str, solid: Shape) -> Dict[str, Any]:
    """Compute machine-readable geometric metrics via topology selectors."""
    bbox = solid.bounding_box()
    vol = solid.volume

    bottom_face: Face = solid.faces().sort_by(Axis.Z)[0]
    bed_flat = (
        abs(bbox.min.Z) < 1e-3
        and bottom_face.geom_type == GeomType.PLANE
        and abs(bottom_face.normal_at().Z + 1.0) < 1e-2
    )

    top_face: Face = solid.faces().sort_by(Axis.Z)[-1]
    norm = top_face.normal_at()
    top_normal = [
        round(norm.X, 3) + 0.0,
        round(norm.Y, 3) + 0.0,
        round(norm.Z, 3) + 0.0,
    ]
    top_planar = top_face.geom_type == GeomType.PLANE and abs(norm.Z - 1.0) < 1e-2

    return {
        "name": name,
        "bbox": {
            "size_x": round(bbox.size.X, 2),
            "size_y": round(bbox.size.Y, 2),
            "size_z": round(bbox.size.Z, 2),
            "min_z": round(bbox.min.Z, 4) + 0.0,
            "max_z": round(bbox.max.Z, 2),
        },
        "volume_mm3": round(vol, 1),
        "bed_flat": bed_flat,
        "top_planar": top_planar,
        "top_normal": top_normal,
    }


def print_metrics_report(metrics_list: List[Dict[str, Any]], cfg: Config):
    """Print a structured geometric verification report to stdout."""
    print("\n" + "=" * 65)
    print("  GEOMETRIC METRICS & SANITY CHECKS (AGENTIC FEEDBACK)")
    print("=" * 65)

    for m in metrics_list:
        name = m["name"].upper()
        b = m["bbox"]
        print(f"[{name}]")
        print(f"  • Bounding Box    : {b['size_x']} mm (X) x {b['size_y']} mm (Y) x {b['size_z']} mm (Z)")
        bed_status = "✔ OK (flat on bed)" if m["bed_flat"] else "⚠ WARNING: Not flat on print bed"
        print(f"  • Print Bed (Z_min): {b['min_z']} mm -> {bed_status}")
        if m["top_normal"]:
            top_status = "✔ OK (horizontal, parallel to bed)" if m["top_planar"] else "⚠ Tilted / non-planar"
            print(f"  • Top Face (Z_max) : {b['max_z']} mm, Normal={m['top_normal']} -> {top_status}")
        print(f"  • Volume          : {m['volume_mm3'] / 1000.0:.2f} cm³")
        print()

    print("[FIT & FDM PRINTABILITY]")
    print(f"  • Window Clip Gap : {cfg.window_width:.2f} mm (base) -> {cfg.mouth_width:.2f} mm (mouth)")
    print(f"  • Decoration Hook : Ø{cfg.hook_od:.2f} mm OD / Ø{cfg.hook_id:.2f} mm ID, H={cfg.hook_height:.2f} mm")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PURE-PYTHON FALLBACK)
# ====================================================================

CAMERAS = {
    "iso":   {"cam": "0,0,0,55,0,35,140", "proj": "p", "label": "1. ISOMETRIC (3D)"},
    "top":   {"cam": "0,0,0,0,0,0,100",   "proj": "o", "label": "2. TOP (Z-View)"},
    "front": {"cam": "0,0,0,90,0,0,100",  "proj": "o", "label": "3. FRONT (X-View)"},
    "side":  {"cam": "0,0,0,90,0,90,100", "proj": "o", "label": "4. SIDE (Y-Profile)"},
}


def render_single_view(csg_text: str, out_png: Path, camera: str, projection: str = "p") -> bool:
    """Render a single view via headless OpenSCAD."""
    if not shutil.which("openscad"):
        return False
    cmd = [
        "openscad",
        "-o", str(out_png),
        "-",
        "--autocenter", "--viewall",
        f"--camera={camera}",
        f"--projection={projection}",
        "--imgsize=800,600",
        "--colorscheme=Cornfield",
    ]
    try:
        proc = subprocess.run(cmd, input=csg_text, text=True, capture_output=True)
        return proc.returncode == 0 and out_png.exists()
    except Exception:
        return False


def _render_stl_fallback(stl_path: Path, view_key: str, out_png: Path, color=(0.25, 0.55, 0.45)) -> bool:
    """Pure-Python Z-buffer STL rasterizer fallback when OpenSCAD lacks an X server."""
    try:
        import struct
        import numpy as np
        from PIL import Image

        with open(stl_path, "rb") as f:
            f.read(80)
            n = struct.unpack("<I", f.read(4))[0]
            dt = np.dtype([("n", "<3f"), ("v0", "<3f"), ("v1", "<3f"), ("v2", "<3f"), ("attr", "<H")])
            data = np.fromfile(f, dtype=dt, count=n)

        tris = np.stack([data["v0"], data["v1"], data["v2"]], axis=1)
        center = (tris.min(axis=(0, 1)) + tris.max(axis=(0, 1))) / 2.0
        tris_c = tris - center

        def rot_z(a):
            c, s = np.cos(a), np.sin(a)
            return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

        def rot_x(a):
            c, s = np.cos(a), np.sin(a)
            return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])

        rots = {
            "iso": rot_x(-np.radians(55)) @ rot_z(np.radians(35)),
            "top": np.eye(3),
            "front": rot_x(-np.pi / 2),
            "side": rot_x(-np.pi / 2) @ rot_z(np.pi / 2),
        }
        R = rots[view_key]
        t = tris_c @ R.T
        e1 = t[:, 1] - t[:, 0]
        e2 = t[:, 2] - t[:, 0]
        fn = np.cross(e1, e2)
        ln = np.linalg.norm(fn, axis=1, keepdims=True)
        fn = np.divide(fn, ln, out=np.zeros_like(fn), where=ln > 1e-9)
        L = np.array([0.4, 0.5, 0.8])
        L /= np.linalg.norm(L)
        shade = np.clip(0.30 + 0.70 * np.abs(fn @ L), 0, 1)

        W, H = 800, 600
        xs, ys, zs = t[:, :, 0], t[:, :, 1], t[:, :, 2]
        span = max(xs.max() - xs.min(), ys.max() - ys.min(), 1e-6)
        scale = 0.78 * min(W, H) / span
        px = (xs - (xs.max() + xs.min()) / 2) * scale + W / 2
        py = H / 2 - (ys - (ys.max() + ys.min()) / 2) * scale

        zbuf = np.full((H, W), -1e9, dtype=np.float32)
        img = np.full((H, W, 3), 245, dtype=np.uint8)
        base_rgb = np.array([color[0] * 255, color[1] * 255, color[2] * 255])

        for i in range(len(t)):
            x0, x1, x2 = px[i]
            y0, y1, y2 = py[i]
            z0, z1, z2 = zs[i]
            minx = max(0, int(np.floor(min(x0, x1, x2))))
            maxx = min(W - 1, int(np.ceil(max(x0, x1, x2))))
            miny = max(0, int(np.floor(min(y0, y1, y2))))
            maxy = min(H - 1, int(np.ceil(max(y0, y1, y2))))
            if minx > maxx or miny > maxy:
                continue
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-6:
                continue
            gx, gy = np.meshgrid(np.arange(minx, maxx + 1) + 0.5, np.arange(miny, maxy + 1) + 0.5)
            w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / denom
            w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / denom
            w2 = 1.0 - w0 - w1
            mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not mask.any():
                continue
            zz = w0 * z0 + w1 * z1 + w2 * z2
            sub_z = zbuf[miny:maxy + 1, minx:maxx + 1]
            upd = mask & (zz > sub_z)
            if upd.any():
                sub_z[upd] = zz[upd]
                col = np.clip(shade[i] * base_rgb, 0, 255).astype(np.uint8)
                img[miny:maxy + 1, minx:maxx + 1][upd] = col

        Image.fromarray(img).save(out_png)
        return True
    except Exception as e:
        print(f"Warning in fallback renderer: {e}", file=sys.stderr)
        return False


def build_quad_collage(view_paths: Dict[str, Path], out_quad_png: Path):
    """Combine 4 views into a 2x2 contact sheet collage (Quad-View)."""
    try:
        from PIL import Image, ImageDraw

        iso = Image.open(view_paths["iso"])
        top = Image.open(view_paths["top"])
        front = Image.open(view_paths["front"])
        side = Image.open(view_paths["side"])

        w, h = 1600, 1200
        canvas = Image.new("RGB", (w, h), (242, 242, 242))
        canvas.paste(iso, (0, 0))
        canvas.paste(top, (800, 0))
        canvas.paste(front, (0, 600))
        canvas.paste(side, (800, 600))

        draw = ImageDraw.Draw(canvas)

        def badge(x: int, y: int, text: str):
            draw.rectangle([x, y, x + 230, y + 26], fill=(30, 32, 38))
            draw.text((x + 10, y + 6), text, fill=(255, 255, 255))

        badge(15, 15, CAMERAS["iso"]["label"])
        badge(815, 15, CAMERAS["top"]["label"])
        badge(15, 615, CAMERAS["front"]["label"])
        badge(815, 615, CAMERAS["side"]["label"])

        canvas.save(out_quad_png)
    except Exception as e:
        print(f"Warning while building quad collage: {e}", file=sys.stderr)


def render_all_views_for_model(
    model_name: str,
    stl_path: Path,
    color: tuple,
    preview_dir: Path,
    mode: str = "all",
):
    """Render views via OpenSCAD, falling back to pure-Python STL rasterizer if headless."""
    if mode == "none":
        return

    csg_text = f'color([{color[0]}, {color[1]}, {color[2]}]) import("{stl_path.resolve()}");'

    if mode == "iso":
        iso_path = preview_dir / f"{model_name}.png"
        ok = render_single_view(csg_text, iso_path, CAMERAS["iso"]["cam"], CAMERAS["iso"]["proj"])
        if not ok:
            ok = _render_stl_fallback(stl_path, "iso", iso_path, color=color)
        if ok:
            print(f"  ✓ Screenshot ({model_name}): {iso_path}")
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        temp_views = {}
        for key, cfg_cam in CAMERAS.items():
            t_path = tmp_p / f"{key}.png"
            ok = render_single_view(csg_text, t_path, cfg_cam["cam"], cfg_cam["proj"])
            if not ok:
                _render_stl_fallback(stl_path, key, t_path, color=color)
            temp_views[key] = t_path

        quad_path = preview_dir / f"{model_name}_quad.png"
        build_quad_collage(temp_views, quad_path)
        print(f"  ✓ Quad-View (4-in-1 collage): {quad_path}")

        if mode == "all":
            for key, t_path in temp_views.items():
                if t_path.exists():
                    target = preview_dir / f"{model_name}_{key}.png"
                    shutil.copy(t_path, target)
            print(f"  ✓ Individual views saved: {preview_dir}/{model_name}_[iso|top|front|side].png")


# ====================================================================
# MAIN CLI ENTRYPOINT
# ====================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Parametric 17 mm Window Clip & L-Bracket Hook Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "window_clip", "l_bracket"],
        default="all",
        help="Build only a specific part (default: all)",
    )
    parser.add_argument(
        "--fast", "--no-step",
        dest="fast",
        action="store_true",
        help="Fast iteration: skip STEP export (STL & previews only)",
    )
    parser.add_argument(
        "--views",
        choices=["all", "quad", "iso", "none"],
        default="all",
        help="Rendering mode: 'all' (Quad + single views), 'quad' (4-in-1 only), 'iso', 'none'",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Write structured geometric metrics to build/metrics.json",
    )
    parser.add_argument("--build-dir", default="build", help="Output directory for CAD artifacts")
    parser.add_argument("--preview-dir", default="preview", help="Output directory for preview images")

    # Geometry parameter overrides
    parser.add_argument("--window-width", type=float, default=None, help="Window thickness / inner U width in mm")
    parser.add_argument("--mouth-pinch", type=float, default=None, help="Total spring-clip pinch at U mouth in mm")
    parser.add_argument("--clip-depth", type=float, default=None, help="U-clip inner leg depth in mm")
    parser.add_argument("--wall", type=float, default=None, help="U-clip wall thickness in mm")
    parser.add_argument("--height", type=float, default=None, help="Extruded Z height in mm")
    parser.add_argument("--hook-od", type=float, default=None, help="Decoration C-hook outer diameter in mm")
    parser.add_argument("--hook-height", type=float, default=None, help="Decoration C-hook height in mm")

    args = parser.parse_args()

    cfg = Config()
    if args.window_width is not None:
        cfg.window_width = args.window_width
    if args.mouth_pinch is not None:
        cfg.mouth_pinch = args.mouth_pinch
    if args.clip_depth is not None:
        cfg.clip_depth = args.clip_depth
    if args.wall is not None:
        cfg.wall_thickness = args.wall
    if args.height is not None:
        cfg.height = args.height
    if args.hook_od is not None:
        cfg.hook_od = args.hook_od
    if args.hook_height is not None:
        cfg.hook_height = args.hook_height

    b_dir = Path(args.build_dir)
    p_dir = Path(args.preview_dir)
    b_dir.mkdir(parents=True, exist_ok=True)
    p_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 65)
    print(f"CAD BUILD (build123d) -> Part: {args.part.upper()}")
    print(f"  • Build Dir   : '{b_dir}/'")
    print(f"  • Preview Dir : '{p_dir}/'")
    print(f"  • STEP Export : {'Disabled (--fast)' if args.fast else 'Enabled'}")
    print(f"  • Views Mode  : {args.views}")
    print("=" * 65)

    metrics_list: List[Dict[str, Any]] = []

    parts_to_build = []
    if args.part in ("all", "window_clip"):
        parts_to_build.append(("window_clip", create_window_clip, (0.20, 0.55, 0.45)))
    if args.part in ("all", "l_bracket"):
        parts_to_build.append(("l_bracket", create_l_bracket, (0.35, 0.50, 0.75)))

    for idx, (name, builder, color) in enumerate(parts_to_build, start=1):
        print(f"\n[{idx}/{len(parts_to_build)}] Building {name}...")
        part = builder(cfg)
        stl_path = b_dir / f"{name}.stl"
        export_stl(part, str(stl_path))
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / f"{name}.step"
            export_step(part, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry(name, part))
        render_all_views_for_model(name, stl_path, color, p_dir, mode=args.views)

    print_metrics_report(metrics_list, cfg)

    json_path = b_dir / "metrics.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "config": asdict(cfg),
                "parts": metrics_list,
            },
            f,
            indent=2,
        )
    print(f"✔ Structured metrics saved to '{json_path}'")

    print("\n" + "=" * 65)
    print("✔ Build completed successfully!")
    print("=" * 65)


if __name__ == "__main__":
    main()
