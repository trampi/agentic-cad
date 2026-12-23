#!/usr/bin/env python3
"""
Parametric Keyboard Foot (build123d)
Reverse-engineered from reference keyboard_foot.stl with parameterizable
width, height (foot length / keyboard lift), thickness, and hinge pins.

Engineered for Autodesk Fusion STEP exchange and FDM 3D printing.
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
from typing import Any, Dict, List, Tuple

from build123d import *
from build123d import Shape


# ====================================================================
# CONFIGURATION & DEFAULT PARAMETERS
# ====================================================================

@dataclass
class Config:
    # Primary user-customizable dimensions (mm)
    width: float = field(
        default=15.0,
        metadata={"label": "Foot Width", "min": 10.0, "max": 45.0, "step": 0.5, "unit": "mm", "group": "Envelope", "cli": "--width"},
    )
    height: float = field(
        default=24.5,
        metadata={"label": "Foot Height (Length)", "min": 14.0, "max": 60.0, "step": 0.5, "unit": "mm", "group": "Envelope", "cli": "--height"},
    )
    thickness: float = field(
        default=4.0,
        metadata={"label": "Body Thickness", "min": 3.0, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Envelope", "cli": "--thickness"},
    )

    # Structural profile dimensions (mm)
    deck_thickness: float = 2.0
    rail_width: float = 2.0
    slot_width: float = 1.5
    slot_length: float = 9.5

    # Hinge pins & detent lobes
    pin_diameter: float = 2.0
    left_pin_length: float = field(
        default=2.5,
        metadata={"label": "Left Pin Length", "min": 1.0, "max": 5.0, "step": 0.1, "unit": "mm", "group": "Hinge Pins", "cli": "--left-pin"},
    )
    right_pin_length: float = field(
        default=2.0,
        metadata={"label": "Right Pin Length", "min": 1.0, "max": 5.0, "step": 0.1, "unit": "mm", "group": "Hinge Pins", "cli": "--right-pin"},
    )
    pin_bevel_deg: float = 35.0
    pin_bevel_dx: float = 0.70
    detent_width: float = 0.50
    detent_height: float = 1.00

    # Rear heel, step wall & stop ridge
    rear_arc_radius: float = 5.0
    rear_wall_inset: float = 1.25
    ridge_inset: float = 5.45
    ridge_width: float = 0.50
    ridge_height: float = 3.20

    # Surface dimples & edge fillets
    include_dimples: bool = field(
        default=True,
        metadata={"label": "Include Top Dimples", "group": "Details"},
    )
    dimple_depth: float = 0.20
    edge_fillet: float = 0.25

    # ----------------------------------------------------------------
    # Derived geometry properties
    # ----------------------------------------------------------------
    @property
    def hinge_radius(self) -> float:
        """Radius and (Y, Z) center coordinate of the front hinge barrel and pins."""
        return self.thickness / 2.0

    @property
    def inner_width(self) -> float:
        """Clear X width between the two outer side rails."""
        return max(2.0, self.width - 2.0 * self.rail_width)

    @property
    def tongue_width(self) -> float:
        """X width of the center hinge tongue between the twin flexure slots."""
        return max(1.0, self.inner_width - 2.0 * self.slot_width)

    @property
    def effective_slot_length(self) -> float:
        """Slot length clamped to stay clear of the rear ridge on short heights."""
        return min(self.slot_length, max(3.5, self.y_ridge_center - 2.0))

    @property
    def y_rear_arc_start(self) -> float:
        """Y coordinate where the flat top rail meets the rear heel circular arc."""
        dz = self.thickness - self.rear_arc_radius
        span = math.sqrt(max(0.0, self.rear_arc_radius**2 - dz**2))
        return max(self.hinge_radius + 1.0, self.height - span)

    @property
    def y_rear_wall(self) -> float:
        """Y coordinate where the recessed deck meets the curved rear lip."""
        return self.height - self.rear_wall_inset

    @property
    def y_ridge_center(self) -> float:
        """Y center coordinate of the transverse rear stop ridge."""
        return self.height - self.ridge_inset

    @property
    def y_rear_dimple(self) -> float:
        """Y midpoint between the rear ridge and rear wall for rear dimples."""
        return 0.5 * ((self.y_ridge_center + self.ridge_width / 2.0) + self.y_rear_wall)


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def _build_hinge_pin(cfg: Config, side: int, pin_length: float) -> Part:
    """
    Build one beveled cylindrical hinge pin with its forward-facing detent lobe.
    `side` is -1 for left (-X) or +1 for right (+X).
    Built on the +X side (Plane.YZ) and mirrored across Plane.YZ when side == -1
    so the local (Y, Z) frame always stays right-handed with +Z upward.
    """
    r_pin = cfg.pin_diameter / 2.0
    hy = cfg.hinge_radius
    hz = cfg.hinge_radius
    x_root = cfg.width / 2.0

    with BuildPart() as pin_bp:
        # 1. Main cylindrical hinge pin along +X
        pin_plane = Plane(origin=(x_root, hy, hz), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
        with BuildSketch(pin_plane):
            Circle(radius=r_pin)
        extrude(amount=pin_length)

        # 2. Apply 35-degree lead-in bevel at the front-outer pin tip via Plane split
        if cfg.pin_bevel_dx > 0.0 and pin_length > cfg.pin_bevel_dx:
            bevel_rad = math.radians(cfg.pin_bevel_deg)
            x_tip = x_root + pin_length
            nx = math.cos(bevel_rad)
            ny = -math.sin(bevel_rad)
            bevel_plane = Plane(origin=(x_tip, hy, hz), z_dir=(nx, ny, 0.0))
            split(bisect_by=bevel_plane, keep=Keep.BOTTOM)

        # 3. Forward-facing detent lobe at pin root (0.5 mm axial width)
        detent_w = min(cfg.detent_width, pin_length)
        if detent_w > 0.0:
            detent_plane = Plane(origin=(x_root, 0.0, 0.0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
            half_dh = cfg.detent_height / 2.0
            r_nose = min(0.25, half_dh - 1e-3)
            with BuildSketch(detent_plane):
                with BuildLine():
                    Polyline(
                        (0.0, hz - half_dh),
                        (hy, hz - half_dh),
                        (hy, hz + half_dh),
                        (0.0, hz + half_dh),
                        close=True,
                    )
                face = make_face()
                front_verts = [v for v in face.vertices() if v.X < 0.1]
                if front_verts and r_nose > 0.0:
                    fillet(front_verts, radius=r_nose)
            extrude(amount=detent_w)

    part = pin_bp.part
    if side < 0:
        part = mirror(part, about=Plane.YZ)
    return part


def _create_dimple_cutter(radius: float, depth: float, fillet_r: float) -> Part:
    """
    Create an axisymmetric dimple cutter solid via 2D half-profile revolve.
    Reproduces the exact curved bottom transition (R=0.25 mm when depth=0.20 mm).
    """
    r_arc = max(fillet_r, depth + 1e-3)
    dx = math.sqrt(max(0.0, r_arc**2 - (r_arc - depth) ** 2))
    r_flat = max(0.05, radius - dx)
    # Midpoint of the bottom fillet arc between (r_flat, -depth) and (radius, 0)
    z_center = r_arc - depth
    ang_mid = math.atan2(-depth / 2.0 - z_center, (r_flat + radius) / 2.0 - r_flat)
    arc_mid_r = r_flat + r_arc * math.cos(ang_mid)
    arc_mid_z = z_center + r_arc * math.sin(ang_mid)

    with BuildPart() as cutter_bp:
        with BuildSketch(Plane.XZ):
            with BuildLine():
                l1 = Line((0.0, 0.2), (radius + 0.05, 0.2))
                l2 = Line((radius + 0.05, 0.2), (radius, 0.0))
                arc = ThreePointArc((radius, 0.0), (arc_mid_r, arc_mid_z), (r_flat, -depth))
                l3 = Line((r_flat, -depth), (0.0, -depth))
                Line((0.0, -depth), (0.0, 0.2))
            make_face()
        revolve(axis=Axis.Z, revolution_arc=360.0)
    return cutter_bp.part


def _dimple_positions(cfg: Config) -> List[Tuple[float, float, float]]:
    """Compute valid (x, y, radius) positions for the 5 recessed deck dimples."""
    if not cfg.include_dimples or cfg.dimple_depth <= 0.0:
        return []

    dims: List[Tuple[float, float, float]] = []
    half_inner = cfg.inner_width / 2.0
    slot_len = cfg.effective_slot_length

    # 1. Front tongue center dimple (Ø3.0 mm)
    r_large = 1.5
    y_front = cfg.hinge_radius + (slot_len - cfg.hinge_radius) * 0.4
    if cfg.tongue_width >= 2.0 * r_large + 1.0 and y_front - r_large > cfg.hinge_radius + 0.3:
        dims.append((0.0, y_front, r_large))

    # 2. Middle deck pair (Ø3.0 mm)
    x_mid = cfg.inner_width * (3.0 / 11.0)
    y_mid = slot_len + (cfg.y_ridge_center - slot_len) * (3.0 / 9.55)
    if (
        x_mid - r_large >= 0.4
        and x_mid + r_large <= half_inner - 0.3
        and y_mid - r_large > slot_len + 0.3
        and y_mid + r_large < cfg.y_ridge_center - cfg.ridge_width / 2.0 - 0.3
    ):
        dims.append((-x_mid, y_mid, r_large))
        dims.append((x_mid, y_mid, r_large))

    # 3. Rear deck pair (Ø2.0 mm)
    r_small = 1.0
    x_rear = cfg.inner_width * (3.5 / 11.0)
    y_rear = cfg.y_rear_dimple
    if (
        x_rear - r_small >= 0.4
        and x_rear + r_small <= half_inner - 0.3
        and y_rear - r_small > cfg.y_ridge_center + cfg.ridge_width / 2.0 + 0.3
        and y_rear + r_small < cfg.y_rear_wall - 0.3
    ):
        dims.append((-x_rear, y_rear, r_small))
        dims.append((x_rear, y_rear, r_small))

    return dims


def create_keyboard_foot(cfg: Config) -> Part:
    """Create the parametric keyboard foot using pure 2D-before-3D build123d operations."""
    hy = cfg.hinge_radius
    hz = cfg.hinge_radius
    half_inner = cfg.inner_width / 2.0

    # Rear circular arc parameters in (Y, Z)
    yc = cfg.y_rear_arc_start
    zc = cfg.thickness - cfg.rear_arc_radius
    theta_top = math.pi / 2.0
    theta_bot = math.atan2(0.0 - zc, cfg.height - yc)
    theta_mid = 0.5 * (theta_top + theta_bot)
    arc_mid_y = yc + cfg.rear_arc_radius * math.cos(theta_mid)
    arc_mid_z = zc + cfg.rear_arc_radius * math.sin(theta_mid)

    with BuildPart() as foot_bp:
        # ------------------------------------------------------------
        # 1. Outer envelope extruded across [-width/2, +width/2]
        # ------------------------------------------------------------
        side_plane = Plane(origin=(-cfg.width / 2.0, 0.0, 0.0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
        with BuildSketch(side_plane):
            with BuildLine():
                Line((hy, 0.0), (cfg.height, 0.0))
                ThreePointArc((cfg.height, 0.0), (arc_mid_y, arc_mid_z), (yc, cfg.thickness))
                Line((yc, cfg.thickness), (hy, cfg.thickness))
                ThreePointArc((hy, cfg.thickness), (0.0, hz), (hy, 0.0))
            make_face()
        extrude(amount=cfg.width)

        # ------------------------------------------------------------
        # 2. Recessed inner deck cut (Z = deck_thickness .. thickness)
        # ------------------------------------------------------------
        cut_len = max(1.0, cfg.y_rear_wall - hy)
        deck_cut_plane = Plane(origin=(0.0, hy + cut_len / 2.0, cfg.deck_thickness))
        with BuildSketch(deck_cut_plane):
            Rectangle(cfg.inner_width, cut_len)
        extrude(amount=cfg.thickness - cfg.deck_thickness, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------
        # 3. Twin U-shaped flexure slots from front edge
        # ------------------------------------------------------------
        slot_len = cfg.effective_slot_length
        r_slot = cfg.slot_width / 2.0
        y_slot_arc_c = slot_len - r_slot
        x_slot_offset = half_inner - r_slot
        with BuildSketch(Plane.XY):
            for sign in (-1.0, 1.0):
                xc = sign * x_slot_offset
                with Locations((xc, 0.0)):
                    with BuildLine():
                        Line((-r_slot, -0.5), (-r_slot, y_slot_arc_c))
                        ThreePointArc((-r_slot, y_slot_arc_c), (0.0, slot_len), (r_slot, y_slot_arc_c))
                        Line((r_slot, y_slot_arc_c), (r_slot, -0.5))
                        Line((r_slot, -0.5), (-r_slot, -0.5))
                    make_face()
        extrude(amount=cfg.thickness, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------
        # 4. Transverse rear stop ridge (rounded top)
        # ------------------------------------------------------------
        r_ridge = cfg.ridge_width / 2.0
        y_r0 = cfg.y_ridge_center - r_ridge
        y_r1 = cfg.y_ridge_center + r_ridge
        z_r_arc = cfg.ridge_height - r_ridge
        ridge_plane = Plane(origin=(-half_inner, 0.0, 0.0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
        with BuildSketch(ridge_plane):
            with BuildLine():
                Line((y_r0, cfg.deck_thickness), (y_r1, cfg.deck_thickness))
                Line((y_r1, cfg.deck_thickness), (y_r1, z_r_arc))
                ThreePointArc((y_r1, z_r_arc), (cfg.y_ridge_center, cfg.ridge_height), (y_r0, z_r_arc))
                Line((y_r0, z_r_arc), (y_r0, cfg.deck_thickness))
            make_face()
        extrude(amount=cfg.inner_width)

        # ------------------------------------------------------------
        # 5. Global body edge fillets (applied before pins & dimples)
        # ------------------------------------------------------------
        if cfg.edge_fillet > 0.0:
            # Fillet all sharp edges except the curved front hinge barrel tangencies
            # that are already smooth; try full edge fillet first, then fallback by group.
            try:
                fillet(foot_bp.edges(), radius=cfg.edge_fillet)
            except Exception:
                # Fallback: fillet sharp perimeter & slot/ridge edges selectively
                for edge in list(foot_bp.edges()):
                    try:
                        fillet([edge], radius=cfg.edge_fillet)
                    except Exception:
                        pass

        # ------------------------------------------------------------
        # 6. Shallow circular deck dimples (pre-filleted revolve cutters)
        # ------------------------------------------------------------
        dimple_specs = _dimple_positions(cfg)
        if dimple_specs:
            cutter_cache: Dict[float, Part] = {}
            for dx, dy, dr in dimple_specs:
                if dr not in cutter_cache:
                    cutter_cache[dr] = _create_dimple_cutter(dr, cfg.dimple_depth, cfg.edge_fillet)
                with Locations((dx, dy, cfg.deck_thickness)):
                    insert(cutter_cache[dr], mode=Mode.SUBTRACT)

        # ------------------------------------------------------------
        # 7. Side hinge pins + root detent lobes
        # ------------------------------------------------------------
        left_pin = _build_hinge_pin(cfg, side=-1, pin_length=cfg.left_pin_length)
        right_pin = _build_hinge_pin(cfg, side=1, pin_length=cfg.right_pin_length)
        insert(left_pin)
        insert(right_pin)

        # Fillet the pin outer-end & root-detent edges where geometry allows
        if cfg.edge_fillet > 0.0:
            pin_edges = [
                e for e in foot_bp.edges()
                if abs(e.center().X) > cfg.width / 2.0 + 0.05
            ]
            if pin_edges:
                try:
                    fillet(pin_edges, radius=min(cfg.edge_fillet, 0.20))
                except Exception:
                    pass

    part = foot_bp.part
    part.label = "KeyboardFoot"
    return part


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    foot = create_keyboard_foot(cfg)
    bb = foot.bounding_box()
    dx = -(bb.min.X + bb.size.X / 2.0)
    dy = -(bb.min.Y + bb.size.Y / 2.0)
    return [
        {
            "name": "keyboard_foot",
            "shape": foot,
            "color": (0.25, 0.45, 0.75),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx, dy, 0.0),
            "exploded_offset": (dx, dy, 0.0),
        }
    ]


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local part coordinates."""
    hw = cfg.width / 2.0
    h = cfg.height
    t = cfg.thickness
    hy = cfg.hinge_radius
    hz = cfg.hinge_radius
    return {
        "width": {"type": "linear", "part": "keyboard_foot", "p1": [-hw, h * 0.5, t], "p2": [hw, h * 0.5, t], "offset": [0.0, 0.0, 5.0]},
        "height": {"type": "linear", "part": "keyboard_foot", "p1": [hw, 0.0, t], "p2": [hw, h, t], "offset": [6.0, 0.0, 0.0]},
        "thickness": {"type": "linear", "part": "keyboard_foot", "p1": [hw, h * 0.5, 0.0], "p2": [hw, h * 0.5, t], "offset": [5.0, 0.0, 0.0]},
        "left_pin_length": {"type": "linear", "part": "keyboard_foot", "p1": [-hw - cfg.left_pin_length, hy, hz], "p2": [-hw, hy, hz], "offset": [0.0, -5.0, 4.0]},
        "right_pin_length": {"type": "linear", "part": "keyboard_foot", "p1": [hw, hy, hz], "p2": [hw + cfg.right_pin_length, hy, hz], "offset": [0.0, -5.0, 4.0]},
    }


# ====================================================================
# SANITY CHECKS & GEOMETRIC METRICS (AGENTIC FEEDBACK)
# ====================================================================

def analyze_part_geometry(name: str, solid: Shape) -> Dict[str, Any]:
    """Compute machine-readable geometric metrics via topology selectors."""
    bbox = solid.bounding_box()
    vol = solid.volume

    # Verify print-bed contact (lowest face at Z_min == 0.0, planar, normal (0, 0, -1))
    bottom_face: Face = solid.faces().sort_by(Axis.Z)[0]
    bed_flat = (
        abs(bbox.min.Z) < 1e-3
        and bottom_face.geom_type == GeomType.PLANE
        and abs(bottom_face.normal_at().Z + 1.0) < 1e-2
    )

    # Verify top face planarity & normal vector Z = (0, 0, 1)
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

    print("[FIT & PARAMETRIC DIMENSIONS]")
    print(f"  • Body Width      : {cfg.width:.2f} mm (total w/ pins: {cfg.width + cfg.left_pin_length + cfg.right_pin_length:.2f} mm)")
    print(f"  • Foot Height (Y) : {cfg.height:.2f} mm nominal (inner deck: {cfg.inner_width:.2f} mm, tongue: {cfg.tongue_width:.2f} mm)")
    print(f"  • Hinge Pins (Ø{cfg.pin_diameter:.1f}): Left={cfg.left_pin_length:.2f} mm, Right={cfg.right_pin_length:.2f} mm (bevel {cfg.pin_bevel_deg:.0f}°)")
    print(f"  • Flexure Slots   : {cfg.slot_width:.2f} mm x {cfg.effective_slot_length:.2f} mm")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PILLOW)
# ====================================================================

CAMERAS = {
    "iso":   {"cam": "0,0,0,55,0,35,80", "proj": "p", "label": "1. ISOMETRIC (3D)"},
    "top":   {"cam": "0,0,0,0,0,0,65",   "proj": "o", "label": "2. TOP (Z-View)"},
    "front": {"cam": "0,0,0,90,0,0,65",  "proj": "o", "label": "3. FRONT (X-View)"},
    "side":  {"cam": "0,0,0,90,0,90,65", "proj": "o", "label": "4. SIDE (Y-Profile)"},
}


def _render_stl_fallback(stl_path: Path, color_rgb: Tuple[float, float, float], out_png: Path, camera: str) -> bool:
    """
    Pure-Python (numpy + Pillow) fallback STL rasterizer when OpenSCAD is absent.
    Imports numpy/PIL lazily so browser Pyodide environments stay dependency-free.
    """
    try:
        import re
        import struct
        import numpy as np
        from PIL import Image
    except ImportError:
        return False

    # Parse OpenSCAD camera string "tx,ty,tz,rx,ry,rz,dist" -> (rx, ry, rz)
    parts = [float(x) for x in camera.split(",")]
    rx_deg, ry_deg, rz_deg = parts[3], parts[4], parts[5]

    with open(stl_path, "rb") as f:
        f.read(80)
        count = struct.unpack("<I", f.read(4))[0]
        data = f.read(count * 50)

    tris = np.empty((count, 3, 3), dtype=np.float64)
    for i in range(count):
        vals = struct.unpack_from("<12fH", data, i * 50)
        tris[i, 0] = vals[3:6]
        tris[i, 1] = vals[6:9]
        tris[i, 2] = vals[9:12]

    e1 = tris[:, 1] - tris[:, 0]
    e2 = tris[:, 2] - tris[:, 0]
    n = np.cross(e1, e2)
    lens = np.linalg.norm(n, axis=1, keepdims=True)
    normals = n / np.maximum(lens, 1e-12)

    # Match OpenSCAD Euler camera convention: view vector starts at (0,0,1), rotated by rz, rx
    rx = math.radians(rx_deg)
    rz = math.radians(rz_deg)
    # Camera looks from view_dir toward origin; OpenSCAD rx=90, rz=0 looks from -Y toward +Y
    vx = math.sin(rx) * math.sin(rz)
    vy = -math.sin(rx) * math.cos(rz)
    vz = math.cos(rx)
    z_axis = np.array([vx, vy, vz], dtype=np.float64)
    z_axis /= np.linalg.norm(z_axis)

    if abs(z_axis[2]) > 0.99:
        up_hint = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    else:
        up_hint = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    x_axis = np.cross(up_hint, z_axis)
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(z_axis, x_axis)

    center = 0.5 * (tris.reshape(-1, 3).min(axis=0) + tris.reshape(-1, 3).max(axis=0))
    rel = tris - center
    px = np.einsum("ijk,k->ij", rel, x_axis)
    py = np.einsum("ijk,k->ij", rel, y_axis)
    pz = np.einsum("ijk,k->ij", rel, z_axis)

    w, h = 800, 600
    minx, maxx = float(px.min()), float(px.max())
    miny, maxy = float(py.min()), float(py.max())
    span_x = max(1e-6, maxx - minx)
    span_y = max(1e-6, maxy - miny)
    scale = min((w * 0.72) / span_x, (h * 0.72) / span_y)
    cx, cy = 0.5 * (minx + maxx), 0.5 * (miny + maxy)

    sx = (px - cx) * scale + w * 0.5
    sy = h * 0.5 - (py - cy) * scale

    # Cornfield background (#ffffe5)
    img = np.full((h, w, 3), (255, 255, 229), dtype=np.uint8)
    zbuf = np.full((h, w), -1e18, dtype=np.float64)

    base_col = np.array(color_rgb, dtype=np.float64) * 255.0
    l1 = 0.4 * x_axis + 0.5 * y_axis + 0.8 * z_axis
    l1 /= np.linalg.norm(l1)
    l2 = -0.6 * x_axis - 0.3 * y_axis + 0.5 * z_axis
    l2 /= np.linalg.norm(l2)

    facing = np.einsum("ij,j->i", normals, z_axis) > 0.0
    vis_idx = np.nonzero(facing)[0]

    for i in vis_idx:
        x0, x1, x2 = sx[i]
        y0, y1, y2 = sy[i]
        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(w - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(h - 1, int(math.ceil(max(y0, y1, y2))))
        if bx0 > bx1 or by0 > by1:
            continue
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-8:
            continue

        ni = normals[i]
        intensity = min(1.15, 0.32 + 0.62 * max(0.0, float(np.dot(ni, l1))) + 0.22 * max(0.0, float(np.dot(ni, l2))))
        col = np.clip(base_col * intensity, 0, 255).astype(np.uint8)

        gx = np.arange(bx0, bx1 + 1, dtype=np.float64) + 0.5
        gy = np.arange(by0, by1 + 1, dtype=np.float64) + 0.5
        XX, YY = np.meshgrid(gx, gy)
        w0 = ((x1 - XX) * (y2 - YY) - (x2 - XX) * (y1 - YY)) / area
        w1 = ((x2 - XX) * (y0 - YY) - (x0 - XX) * (y2 - YY)) / area
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(mask):
            continue
        zz = w0 * pz[i, 0] + w1 * pz[i, 1] + w2 * pz[i, 2]
        sub_z = zbuf[by0 : by1 + 1, bx0 : bx1 + 1]
        upd = mask & (zz > sub_z)
        if np.any(upd):
            sub_z[upd] = zz[upd]
            img[by0 : by1 + 1, bx0 : bx1 + 1][upd] = col

    Image.fromarray(img, mode="RGB").save(out_png)
    return True


def render_single_view(csg_text: str, out_png: Path, camera: str, projection: str = "p") -> bool:
    """Render a single view via headless OpenSCAD, falling back to Python STL rasterizer if needed."""
    if shutil.which("openscad"):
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
            if proc.returncode == 0:
                return True
        except Exception:
            pass

    import re
    m_stl = re.search(r'import\("([^"]+)"\)', csg_text)
    if not m_stl:
        return False
    m_col = re.search(r'color\(\[([0-9.,\s]+)\]\)', csg_text)
    if m_col:
        rgb = tuple(float(c.strip()) for c in m_col.group(1).split(",")[:3])
    else:
        rgb = (0.25, 0.45, 0.75)
    return _render_stl_fallback(Path(m_stl.group(1)), rgb, out_png, camera)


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
    """Render views according to the selected mode ('all', 'quad', 'iso', 'none')."""
    if mode == "none":
        return

    if mode == "iso":
        iso_path = preview_dir / f"{model_name}.png"
        if render_single_view(csg_text, iso_path, CAMERAS["iso"]["cam"], CAMERAS["iso"]["proj"]):
            print(f"  ✓ Screenshot ({model_name}): {iso_path}")
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        temp_views = {}
        for key, cfg_cam in CAMERAS.items():
            t_path = tmp_p / f"{key}.png"
            if not render_single_view(csg_text, t_path, cfg_cam["cam"], cfg_cam["proj"]):
                return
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
        description="Parametric Keyboard Foot CAD Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "keyboard_foot"],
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
    parser.add_argument("--width", type=float, default=None, help="Main body width in mm (default: 15.0)")
    parser.add_argument("--height", type=float, default=None, help="Foot length / keyboard lift height in mm (default: 24.5)")
    parser.add_argument("--thickness", type=float, default=None, help="Body Z thickness in mm (default: 4.0)")
    parser.add_argument("--left-pin", type=float, default=None, help="Left hinge pin protrusion in mm (default: 2.5)")
    parser.add_argument("--right-pin", type=float, default=None, help="Right hinge pin protrusion in mm (default: 2.0)")
    parser.add_argument("--no-dimples", action="store_true", help="Omit the 5 shallow deck dimples")

    args = parser.parse_args()

    cfg = Config()
    if args.width is not None:
        cfg.width = args.width
    if args.height is not None:
        cfg.height = args.height
    if args.thickness is not None:
        cfg.thickness = args.thickness
    if args.left_pin is not None:
        cfg.left_pin_length = args.left_pin
    if args.right_pin is not None:
        cfg.right_pin_length = args.right_pin
    if args.no_dimples:
        cfg.include_dimples = False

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

    if args.part in ("all", "keyboard_foot"):
        print("\n[1/1] Building keyboard_foot...")
        keyboard_foot = create_keyboard_foot(cfg)
        stl_path = b_dir / "keyboard_foot.stl"
        export_stl(keyboard_foot, str(stl_path), tolerance=0.005, angular_tolerance=0.15)
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / "keyboard_foot.step"
            export_step(keyboard_foot, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry("keyboard_foot", keyboard_foot))

        csg_text = f'color([0.25, 0.45, 0.75]) import("{stl_path.resolve()}");'
        render_all_views_for_model("keyboard_foot", csg_text, p_dir, mode=args.views)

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
