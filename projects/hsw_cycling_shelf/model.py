#!/usr/bin/env python3
"""
Parametric HSW Cycling Shelf (build123d)
Friction-fit shelf for the Honeycomb Storage Wall (HSW) cycling helmet hanger.
Engineered for Autodesk Fusion STEP exchange and 100% support-free FDM 3D printing.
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
    # Tray dimensions (mm)
    width: float = field(
        default=230.0,
        metadata={"label": "Shelf Width", "min": 90.0, "max": 280.0, "step": 5.0, "unit": "mm", "group": "Tray", "cli": "--width"},
    )
    depth: float = field(
        default=95.0,
        metadata={"label": "Shelf Depth", "min": 70.0, "max": 150.0, "step": 5.0, "unit": "mm", "group": "Tray", "cli": "--depth"},
    )
    rear_extension: float = field(
        default=30.0,
        metadata={"label": "Rear Extension", "min": 10.0, "max": 34.0, "step": 1.0, "unit": "mm", "group": "Tray", "cli": "--rear-ext"},
    )
    floor_thickness: float = field(
        default=4.0,
        metadata={"label": "Floor Thickness", "min": 2.5, "max": 8.0, "step": 0.5, "unit": "mm", "group": "Tray", "cli": "--floor-t"},
    )
    lip_height: float = field(
        default=8.0,
        metadata={"label": "Lip Height", "min": 0.0, "max": 20.0, "step": 1.0, "unit": "mm", "group": "Tray", "cli": "--lip-h"},
    )
    lip_thickness: float = field(
        default=3.0,
        metadata={"label": "Lip Thickness", "min": 2.0, "max": 6.0, "step": 0.5, "unit": "mm", "group": "Tray", "cli": "--lip-t"},
    )
    corner_radius: float = field(
        default=2.5,
        metadata={"label": "Outer Corner Radius", "min": 0.0, "max": 5.0, "step": 0.5, "unit": "mm", "group": "Tray", "cli": "--corner-radius"},
    )

    # Hanger prong & friction-fit socket dimensions (mm)
    prong_inner_gap: float = field(
        default=50.0,
        metadata={"label": "Prong Inner Gap", "min": 20.0, "max": 100.0, "step": 0.5, "unit": "mm", "group": "Hanger Fit"},
    )
    prong_flat_width: float = field(
        default=8.0,
        metadata={"label": "Prong Flat Width", "min": 4.0, "max": 16.0, "step": 0.2, "unit": "mm", "group": "Hanger Fit"},
    )
    clearance: float = field(
        default=0.15,
        metadata={"label": "Friction Clearance", "min": 0.05, "max": 0.40, "step": 0.05, "unit": "mm", "group": "Hanger Fit", "cli": "--clearance"},
    )
    socket_depth: float = field(
        default=26.0,
        metadata={"label": "Socket Depth", "min": 12.0, "max": 34.0, "step": 1.0, "unit": "mm", "group": "Hanger Fit", "cli": "--socket-depth"},
    )
    socket_wall: float = field(
        default=3.0,
        metadata={"label": "Socket Wall", "min": 2.0, "max": 6.0, "step": 0.5, "unit": "mm", "group": "Hanger Fit"},
    )

    # Honeycomb ventilation pattern
    hex_size: float = field(
        default=11.0,
        metadata={"label": "Honeycomb Cell Size", "min": 0.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Ventilation", "cli": "--hex-size"},
    )
    hex_rib: float = field(
        default=3.0,
        metadata={"label": "Honeycomb Rib Width", "min": 1.5, "max": 8.0, "step": 0.5, "unit": "mm", "group": "Ventilation", "cli": "--hex-rib"},
    )

    @property
    def prong_point_width(self) -> float:
        """Point-to-point width of a regular hexagonal prong."""
        return self.prong_flat_width / math.cos(math.radians(30.0))

    @property
    def prong_center_x(self) -> float:
        """X offset of each symmetric prong/socket center."""
        return self.prong_inner_gap / 2.0 + self.prong_point_width / 2.0

    @property
    def prong_center_z(self) -> float:
        """Z coordinate of prong centers in print orientation (from rear edge)."""
        return self.rear_extension + self.prong_flat_width / 2.0

    @property
    def forward_cantilever(self) -> float:
        """Distance the shelf protrudes forward beyond the prongs."""
        return max(0.0, self.depth - self.rear_extension - self.prong_flat_width)

    @property
    def socket_apothem(self) -> float:
        """Inner hex apothem (flat half-width) of each friction-fit socket."""
        return self.prong_flat_width / 2.0 + self.clearance

    @property
    def socket_outer_apothem(self) -> float:
        """Outer hex apothem of each socket sleeve."""
        return self.socket_apothem + self.socket_wall


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def _add_hex_sockets(cfg: Config, sock_z: float):
    """Add the two blind hexagonal friction-fit sockets and 45 deg gussets inside an active BuildPart."""
    outer_r = cfg.socket_outer_apothem
    inner_r = cfg.socket_apothem
    gusset_half_w = outer_r
    socket_z_bottom = sock_z - outer_r
    gusset_z_start = max(0.0, socket_z_bottom - cfg.socket_depth)

    for sign in (-1.0, 1.0):
        cx = sign * cfg.prong_center_x

        with BuildSketch(Plane.XZ) as sk_outer:
            with Locations((cx, sock_z)):
                RegularPolygon(
                    radius=outer_r,
                    side_count=6,
                    major_radius=False,
                    rotation=0,
                )
        extrude(sk_outer.sketch, amount=cfg.socket_depth)

        with BuildSketch(Plane.YZ.offset(cx - gusset_half_w)) as sk_gusset:
            with BuildLine():
                Polyline(
                    (0.0, gusset_z_start),
                    (-cfg.socket_depth, socket_z_bottom),
                    (-cfg.socket_depth, sock_z),
                    (0.0, sock_z),
                    close=True,
                )
            make_face()
        extrude(sk_gusset.sketch, amount=2.0 * gusset_half_w)

    for sign in (-1.0, 1.0):
        cx = sign * cfg.prong_center_x
        with BuildSketch(Plane.XZ) as sk_inner:
            with Locations((cx, sock_z)):
                RegularPolygon(
                    radius=inner_r,
                    side_count=6,
                    major_radius=False,
                    rotation=0,
                )
        extrude(sk_inner.sketch, amount=cfg.socket_depth, mode=Mode.SUBTRACT)


def create_shelf(cfg: Config) -> Part:
    """
    Create the support-free friction-fit cycling shelf.
    Print orientation: standing on its rear wall-facing edge (Z = 0).
      - X: Left-to-Right width
      - Y: Vertical in use (0..floor_thickness = floor, >floor_thickness = lip, <0 = sockets)
      - Z: Rear-to-Front depth (0 = rear edge near wall, depth = front edge)
    """
    hw = cfg.width / 2.0
    ft = cfg.floor_thickness
    lh = cfg.lip_height
    lt = cfg.lip_thickness
    r_eff = max(0.0, min(cfg.corner_radius, ft - 0.5, lt - 0.5 if lh > 0.0 else ft - 0.5))

    with BuildPart() as part_bp:
        # 1. Tray floor + left/right side lips (extruded along +Z, zero overhang)
        with BuildSketch(Plane.XY) as sk_tray:
            with BuildLine():
                if lh > 0.0:
                    Polyline(
                        (-hw, 0.0),
                        (hw, 0.0),
                        (hw, ft + lh),
                        (hw - lt, ft + lh),
                        (hw - lt, ft),
                        (-hw + lt, ft),
                        (-hw + lt, ft + lh),
                        (-hw, ft + lh),
                        close=True,
                    )
                else:
                    Polyline(
                        (-hw, 0.0),
                        (hw, 0.0),
                        (hw, ft),
                        (-hw, ft),
                        close=True,
                    )
            make_face()
            if r_eff > 0.0:
                outer_verts = sk_tray.vertices().filter_by(lambda v: abs(abs(v.X) - hw) < 1e-3)
                fillet(outer_verts, radius=r_eff)
        extrude(amount=cfg.depth)

        # 2. Rear lip (sits on Z = 0 print bed) and Front lip (45 deg support-free inner bevel)
        if lh > 0.0:
            with BuildSketch(Plane.XY) as sk_rear:
                with Locations((0.0, ft + lh / 2.0)):
                    Rectangle(cfg.width, lh)
                if r_eff > 0.0:
                    top_outer = sk_rear.vertices().filter_by(lambda v: v.Y > ft + lh / 2.0)
                    fillet(top_outer, radius=r_eff)
            extrude(amount=lt)

            inner_w = cfg.width - 2.0 * lt
            bevel_z = max(lt + 1.0, cfg.depth - lt - lh)
            with BuildSketch(Plane.YZ.offset(-inner_w / 2.0)):
                with BuildLine():
                    Polyline(
                        (ft, bevel_z),
                        (ft, cfg.depth),
                        (ft + lh, cfg.depth),
                        (ft + lh, cfg.depth - lt),
                        close=True,
                    )
                make_face()
            extrude(amount=inner_w)

        # 3. Friction-fit hexagonal sockets + 45 deg support-free gussets on underside (Y < 0)
        sock_z = cfg.prong_center_z
        outer_r = cfg.socket_outer_apothem
        _add_hex_sockets(cfg, sock_z)

        # 4. Full-tray flat-top honeycomb grid (rotation=0, 30 deg walls + taut 6.35 mm bridges, clipped side half-hexes, gusset-safe)
        if cfg.hex_size > 0.0:
            z_start = lt + 3.0
            z_end = cfg.depth - lt - lh - 2.5
            usable_w = cfg.width - 2.0 * lt - 6.0
            r_flat = cfg.hex_size / 2.0
            r_point = r_flat / math.cos(math.radians(30.0))
            pitch_z = cfg.hex_size + cfg.hex_rib
            pitch_x = pitch_z * math.cos(math.radians(30.0))

            socket_z_bottom = sock_z - outer_r
            gusset_z_start = max(0.0, socket_z_bottom - cfg.socket_depth)
            excl_rx = outer_r / math.cos(math.radians(30.0)) + 2.5
            excl_z_min = max(0.0, gusset_z_start - 2.0)
            excl_z_max = sock_z + outer_r + 2.5

            if (z_end - z_start) >= cfg.hex_size and usable_w >= 2.0 * r_point:
                z_mid = (z_start + z_end) / 2.0
                max_col = int((usable_w / 2.0) // pitch_x) + 1
                max_row = int(((z_end - z_start) / 2.0 - r_flat) // pitch_z) + 1

                centers = []
                for col in range(-max_col, max_col + 1):
                    cx = col * pitch_x
                    z_shift = (pitch_z / 2.0) if (col % 2 != 0) else 0.0
                    for row in range(-max_row, max_row + 1):
                        cz = z_mid + row * pitch_z + z_shift
                        in_x = abs(cx) - r_point <= usable_w / 2.0 - 4.0
                        in_z = (cz - r_flat >= z_start - 1e-6) and (cz + r_flat <= z_end + 1e-6)
                        overlaps_gusset_or_socket = (
                            abs(abs(cx) - cfg.prong_center_x) < (excl_rx + r_point)
                            and (cz + r_flat) > excl_z_min
                            and (cz - r_flat) < excl_z_max
                        )
                        if in_x and in_z and not overlaps_gusset_or_socket:
                            centers.append((cx, cz))

                if centers:
                    with BuildSketch(Plane.XZ):
                        with Locations(*centers):
                            RegularPolygon(
                                radius=r_flat,
                                side_count=6,
                                major_radius=False,
                                rotation=0,
                            )
                        with Locations((0.0, z_mid)):
                            Rectangle(usable_w, z_end - z_start + 2.0, mode=Mode.INTERSECT)
                    extrude(amount=-ft, mode=Mode.SUBTRACT)

    part = part_bp.part
    part.label = "HSWCyclingShelf"
    return part


def create_fit_test(cfg: Config) -> Part:
    """
    Minimalist prototype coupon containing only the two friction-fit hex sockets,
    45 deg support-free gussets, and a 4.0 mm bridging strip in the exact same print orientation.
    """
    outer_r = cfg.socket_outer_apothem
    test_w = 2.0 * (cfg.prong_center_x + outer_r + 4.0)
    sock_z = cfg.socket_depth + outer_r
    test_d = sock_z + outer_r + 2.0

    with BuildPart() as test_bp:
        with BuildSketch(Plane.XY):
            with Locations((0.0, cfg.floor_thickness / 2.0)):
                Rectangle(test_w, cfg.floor_thickness)
        extrude(amount=test_d)

        _add_hex_sockets(cfg, sock_z)

    part = test_bp.part
    part.label = "HSWFitTest"
    return part


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    shelf = create_shelf(cfg)
    bb = shelf.bounding_box()
    dx = -(bb.min.X + bb.size.X / 2.0)
    dy = -(bb.min.Y + bb.size.Y / 2.0)
    return [
        {
            "name": "shelf",
            "shape": shelf,
            "color": (0.90, 0.90, 0.92),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx, dy, 0.0),
            "exploded_offset": (dx, dy, 0.0),
        },
        {
            "name": "fit_test",
            "shape": create_fit_test(cfg),
            "color": (0.30, 0.65, 0.90),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx + cfg.width / 2.0 + 60.0, dy, 0.0),
            "exploded_offset": (dx + cfg.width / 2.0 + 80.0, dy, 0.0),
        },
    ]


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local part coordinates."""
    hw = cfg.width / 2.0
    d = cfg.depth
    ft = cfg.floor_thickness
    lh = cfg.lip_height
    lt = cfg.lip_thickness
    r_eff = max(0.0, min(cfg.corner_radius, ft - 0.5, lt - 0.5 if lh > 0.0 else ft - 0.5))
    px = cfg.prong_center_x
    pz = cfg.prong_center_z
    in_a = cfg.socket_apothem
    out_a = cfg.socket_outer_apothem
    r_hex = cfg.hex_size / 2.0
    pitch_z = cfg.hex_size + cfg.hex_rib

    return {
        "width": {"type": "linear", "part": "shelf", "p1": [-hw, ft, d], "p2": [hw, ft, d], "offset": [0.0, 12.0, 12.0]},
        "depth": {"type": "linear", "part": "shelf", "p1": [hw, 0.0, 0.0], "p2": [hw, 0.0, d], "offset": [16.0, 0.0, 0.0]},
        "rear_extension": {"type": "linear", "part": "shelf", "p1": [px, -cfg.socket_depth, 0.0], "p2": [px, -cfg.socket_depth, cfg.rear_extension], "offset": [14.0, -10.0, 0.0]},
        "floor_thickness": {"type": "linear", "part": "shelf", "p1": [hw, 0.0, d], "p2": [hw, ft, d], "offset": [12.0, 0.0, 8.0]},
        "lip_height": {"type": "linear", "part": "shelf", "p1": [hw, ft, d], "p2": [hw, ft + lh, d], "offset": [12.0, 0.0, 6.0]},
        "lip_thickness": {"type": "linear", "part": "shelf", "p1": [hw - lt, ft + lh, d], "p2": [hw, ft + lh, d], "offset": [8.0, 10.0, 8.0]},
        "corner_radius": {"type": "radius", "part": "shelf", "center": [hw - r_eff, r_eff, d], "edge": [hw, r_eff, d], "normal": [0.0, 0.0, 1.0], "offset": [10.0, -10.0, 6.0]},
        "prong_inner_gap": {"type": "linear", "part": "shelf", "p1": [-cfg.prong_inner_gap / 2.0, -cfg.socket_depth, pz], "p2": [cfg.prong_inner_gap / 2.0, -cfg.socket_depth, pz], "offset": [0.0, -14.0, 0.0]},
        "prong_flat_width": {"type": "linear", "part": "shelf", "p1": [px, -cfg.socket_depth, pz - cfg.prong_flat_width / 2.0], "p2": [px, -cfg.socket_depth, pz + cfg.prong_flat_width / 2.0], "offset": [16.0, -10.0, 0.0]},
        "clearance": {"type": "linear", "part": "shelf", "p1": [px, -cfg.socket_depth, pz + cfg.prong_flat_width / 2.0], "p2": [px, -cfg.socket_depth, pz + in_a], "offset": [12.0, -8.0, 4.0]},
        "socket_depth": {"type": "linear", "part": "shelf", "p1": [px, -cfg.socket_depth, pz], "p2": [px, 0.0, pz], "offset": [16.0, 0.0, -10.0]},
        "socket_wall": {"type": "linear", "part": "shelf", "p1": [px, -cfg.socket_depth, pz + in_a], "p2": [px, -cfg.socket_depth, pz + out_a], "offset": [12.0, -8.0, 4.0]},
        "hex_size": {"type": "linear", "part": "shelf", "p1": [0.0, ft, d * 0.68 - r_hex], "p2": [0.0, ft, d * 0.68 + r_hex], "offset": [14.0, 10.0, 0.0]},
        "hex_rib": {"type": "linear", "part": "shelf", "p1": [0.0, ft, d * 0.5 + r_hex], "p2": [0.0, ft, d * 0.5 + pitch_z - r_hex], "offset": [14.0, 10.0, 0.0]},
    }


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
    print(f"  • Tray Footprint  : {cfg.width:.1f} x {cfg.depth:.1f} mm (Rear Ext: {cfg.rear_extension:.1f} mm, Forward: {cfg.forward_cantilever:.1f} mm)")
    print(f"  • Hex Sockets     : X = ±{cfg.prong_center_x:.2f} mm, Z = {cfg.prong_center_z:.2f} mm, Depth = {cfg.socket_depth:.1f} mm")
    print(f"  • Friction Fit    : {cfg.clearance:.2f} mm/side clearance (inner apothem {cfg.socket_apothem:.2f} mm)")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PILLOW)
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
        return proc.returncode == 0
    except Exception:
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
    csg_text: str,
    preview_dir: Path,
    mode: str = "all",
):
    """Render views according to the selected mode."""
    if mode == "none" or not shutil.which("openscad"):
        return

    if mode == "iso":
        iso_path = preview_dir / f"{model_name}.png"
        render_single_view(csg_text, iso_path, CAMERAS["iso"]["cam"], CAMERAS["iso"]["proj"])
        print(f"  ✓ Screenshot ({model_name}): {iso_path}")
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        temp_views = {}
        for key, cfg_cam in CAMERAS.items():
            t_path = tmp_p / f"{key}.png"
            render_single_view(csg_text, t_path, cfg_cam["cam"], cfg_cam["proj"])
            temp_views[key] = t_path

        quad_path = preview_dir / f"{model_name}_quad.png"
        build_quad_collage(temp_views, quad_path)
        print(f"  ✓ Quad-View (4-in-1 collage): {quad_path}")

        if mode == "all":
            for key, t_path in temp_views.items():
                target = preview_dir / f"{model_name}_{key}.png"
                shutil.copy(t_path, target)
            print(f"  ✓ Individual views saved: {preview_dir}/{model_name}_[iso|top|front|side].png")


# ====================================================================
# MAIN CLI ENTRYPOINT
# ====================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Parametric HSW Cycling Shelf Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "shelf", "fit_test"],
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
    parser.add_argument("--width", type=float, default=None, help="Shelf width in mm")
    parser.add_argument("--depth", type=float, default=None, help="Shelf depth in mm")
    parser.add_argument("--rear-ext", type=float, default=None, help="Rear extension behind prongs in mm")
    parser.add_argument("--floor-t", type=float, default=None, help="Tray floor thickness in mm")
    parser.add_argument("--lip-h", type=float, default=None, help="Perimeter lip height in mm")
    parser.add_argument("--lip-t", type=float, default=None, help="Perimeter lip thickness in mm")
    parser.add_argument("--corner-radius", type=float, default=None, help="Outer vertical corner fillet radius in mm")
    parser.add_argument("--clearance", type=float, default=None, help="Friction-fit per-side clearance in mm")
    parser.add_argument("--socket-depth", type=float, default=None, help="Socket engagement depth in mm")
    parser.add_argument("--hex-size", type=float, default=None, help="Honeycomb cell flat-to-flat size in mm")
    parser.add_argument("--hex-rib", type=float, default=None, help="Honeycomb rib width in mm")

    args = parser.parse_args()

    cfg = Config()
    if args.width is not None:
        cfg.width = args.width
    if args.depth is not None:
        cfg.depth = args.depth
    if args.rear_ext is not None:
        cfg.rear_extension = args.rear_ext
    if args.floor_t is not None:
        cfg.floor_thickness = args.floor_t
    if args.lip_h is not None:
        cfg.lip_height = args.lip_h
    if args.lip_t is not None:
        cfg.lip_thickness = args.lip_t
    if args.corner_radius is not None:
        cfg.corner_radius = args.corner_radius
    if args.clearance is not None:
        cfg.clearance = args.clearance
    if args.socket_depth is not None:
        cfg.socket_depth = args.socket_depth
    if args.hex_size is not None:
        cfg.hex_size = args.hex_size
    if args.hex_rib is not None:
        cfg.hex_rib = args.hex_rib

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

    if args.part in ("all", "shelf"):
        print("\n[1] Building shelf...")
        shelf = create_shelf(cfg)
        stl_path = b_dir / "shelf.stl"
        export_stl(shelf, str(stl_path))
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / "shelf.step"
            export_step(shelf, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry("shelf", shelf))

        csg_text = f'color([0.90, 0.90, 0.92]) import("{stl_path.resolve()}");'
        render_all_views_for_model("shelf", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "fit_test"):
        print("\n[2] Building fit_test...")
        fit_test = create_fit_test(cfg)
        stl_path = b_dir / "fit_test.stl"
        export_stl(fit_test, str(stl_path))
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / "fit_test.step"
            export_step(fit_test, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry("fit_test", fit_test))

        csg_text = f'color([0.30, 0.65, 0.90]) import("{stl_path.resolve()}");'
        render_all_views_for_model("fit_test", csg_text, p_dir, mode=args.views)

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
