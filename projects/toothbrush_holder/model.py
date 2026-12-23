#!/usr/bin/env python3
"""
Minimal-Filament U-Shaped Toothbrush Holder (build123d)
Engineered for Autodesk Fusion STEP exchange and support-free FDM 3D printing.

Holds two upright manual toothbrushes:
  - Hydrophil wooden/bamboo toothbrush (12.0 mm max thickness -> 14.0 mm hole)
  - Oral-B manual toothbrush (15.0 mm max thickness -> 17.0 mm hole)

Printable part (`toothbrush_holder`) is oriented flat on its back spine (Z = 0)
for fast, zero-support FDM printing (~29 mm Z height, minimal filament).
Assembly (`assembly`) shows the holder standing upright on the counter with
optional translucent reference toothbrushes seated inside.
"""

import argparse
import copy
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from build123d import *
from build123d import Shape


# ====================================================================
# CONFIGURATION & DEFAULT PARAMETERS
# ====================================================================

@dataclass
class Config:
    # Toothbrush dimensions (mm)
    oralb_diameter: float = field(
        default=15.0,
        metadata={"label": "Oral-B Max Thickness", "min": 8.0, "max": 28.0, "step": 0.5, "unit": "mm", "group": "Toothbrushes", "cli": "--oralb-d"},
    )
    wood_diameter: float = field(
        default=12.0,
        metadata={"label": "Wooden Brush Max Thickness", "min": 6.0, "max": 24.0, "step": 0.5, "unit": "mm", "group": "Toothbrushes", "cli": "--wood-d"},
    )
    hole_clearance: float = field(
        default=1.0,
        metadata={"label": "Hole Clearance (per side)", "min": 0.3, "max": 3.0, "step": 0.1, "unit": "mm", "group": "Toothbrushes", "cli": "--clearance"},
    )

    # Overall U-shape envelope (mm)
    holder_height: float = field(
        default=62.0,
        metadata={"label": "Holder Height", "min": 40.0, "max": 100.0, "step": 1.0, "unit": "mm", "group": "Structure", "cli": "--height"},
    )
    hole_gap: float = field(
        default=6.0,
        metadata={"label": "Gap Between Holes", "min": 3.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Structure", "cli": "--hole-gap"},
    )
    wall_thickness: float = field(
        default=3.0,
        metadata={"label": "Ring Wall Thickness", "min": 2.0, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Structure", "cli": "--wall"},
    )
    top_thickness: float = field(
        default=3.2,
        metadata={"label": "Top Arm Thickness", "min": 2.0, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Structure"},
    )
    base_thickness: float = field(
        default=2.8,
        metadata={"label": "Base Arm Thickness", "min": 2.0, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Structure"},
    )
    spine_thickness: float = field(
        default=2.8,
        metadata={"label": "Back Spine Thickness", "min": 2.0, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Structure"},
    )
    back_clearance: float = field(
        default=3.2,
        metadata={"label": "Spine-to-Hole Clearance", "min": 1.5, "max": 12.0, "step": 0.2, "unit": "mm", "group": "Structure"},
    )
    base_extra_depth: float = field(
        default=3.0,
        metadata={"label": "Base Stability Toe", "min": 0.0, "max": 15.0, "step": 0.5, "unit": "mm", "group": "Structure"},
    )

    # Fillets (mm)
    outer_u_radius: float = field(
        default=6.0,
        metadata={"label": "Outer U-Bend Radius", "min": 0.0, "max": 15.0, "step": 0.5, "unit": "mm", "group": "Fillets"},
    )
    inner_u_radius: float = field(
        default=3.0,
        metadata={"label": "Inner U-Bend Radius", "min": 0.0, "max": 10.0, "step": 0.5, "unit": "mm", "group": "Fillets"},
    )
    front_corner_radius: float = field(
        default=7.0,
        metadata={"label": "Front Corner Radius", "min": 0.0, "max": 12.0, "step": 0.5, "unit": "mm", "group": "Fillets"},
    )

    # Drainage & bottom locator rings (mm)
    drain_diameter: float = field(
        default=6.0,
        metadata={"label": "Drain Hole Diameter", "min": 0.0, "max": 10.0, "step": 0.5, "unit": "mm", "group": "Drainage & Fit"},
    )
    locator_height: float = field(
        default=2.2,
        metadata={"label": "Locator Ring Height", "min": 0.0, "max": 6.0, "step": 0.2, "unit": "mm", "group": "Drainage & Fit"},
    )
    locator_wall: float = field(
        default=1.8,
        metadata={"label": "Locator Ring Wall", "min": 1.2, "max": 4.0, "step": 0.2, "unit": "mm", "group": "Drainage & Fit"},
    )

    # Filament optimization cutout
    spine_window: bool = field(
        default=True,
        metadata={"label": "Spine Cutout Window", "group": "Filament Optimization"},
    )
    window_side_margin: float = field(
        default=9.0,
        metadata={"label": "Window Side Margin", "min": 4.0, "max": 16.0, "step": 0.5, "unit": "mm", "group": "Filament Optimization"},
    )
    window_end_margin: float = field(
        default=9.0,
        metadata={"label": "Window End Margin", "min": 5.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Filament Optimization"},
    )

    # Optional reference toothbrushes in assembly/web view
    show_brushes: bool = field(
        default=True,
        metadata={"label": "Show Reference Brushes", "group": "Showcase"},
    )

    # ---- Derived Properties ----

    @property
    def wood_hole_d(self) -> float:
        return self.wood_diameter + 2.0 * self.hole_clearance

    @property
    def oralb_hole_d(self) -> float:
        return self.oralb_diameter + 2.0 * self.hole_clearance

    @property
    def total_width(self) -> float:
        return (
            self.wall_thickness
            + self.wood_hole_d
            + self.hole_gap
            + self.oralb_hole_d
            + self.wall_thickness
        )

    @property
    def wood_x(self) -> float:
        return -self.total_width / 2.0 + self.wall_thickness + self.wood_hole_d / 2.0

    @property
    def oralb_x(self) -> float:
        return self.total_width / 2.0 - self.wall_thickness - self.oralb_hole_d / 2.0

    @property
    def max_hole_d(self) -> float:
        return max(self.wood_hole_d, self.oralb_hole_d)

    @property
    def hole_center_y(self) -> float:
        return self.spine_thickness + self.back_clearance + self.max_hole_d / 2.0

    @property
    def top_depth(self) -> float:
        return self.hole_center_y + self.max_hole_d / 2.0 + self.wall_thickness

    @property
    def base_depth(self) -> float:
        return self.top_depth + self.base_extra_depth

    @property
    def wood_locator_id(self) -> float:
        return self.wood_diameter + 0.8

    @property
    def oralb_locator_id(self) -> float:
        return min(self.oralb_diameter - 3.0, 11.5)

    @property
    def spine_window_width(self) -> float:
        return max(0.0, self.total_width - 2.0 * self.window_side_margin)

    @property
    def spine_window_height(self) -> float:
        inner_h = self.holder_height - self.base_thickness - self.top_thickness
        return max(0.0, inner_h - 2.0 * self.window_end_margin)


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def _build_holder_upright(cfg: Config) -> Part:
    """
    Build the U-shaped toothbrush holder in its upright in-use orientation:
      - X: centered symmetrically around 0 (width = cfg.total_width)
      - Y: 0 at outer face of back spine, +Y forward (depth = cfg.base_depth)
      - Z: 0 at bottom counter face, +Z upward (height = cfg.holder_height)
    """
    h = cfg.holder_height
    bt = cfg.base_thickness
    tt = cfg.top_thickness
    st = cfg.spine_thickness
    td = cfg.top_depth
    bd = cfg.base_depth

    with BuildPart() as holder_bp:
        # 1. Extrude the clean side-view U-profile along X from YZ plane
        #    Note: inside BuildSketch(Plane.YZ), local X -> world Y, local Y -> world Z
        with BuildSketch(Plane.YZ):
            with BuildLine():
                Polyline(
                    (bd, 0.0),
                    (0.0, 0.0),
                    (0.0, h),
                    (td, h),
                    (td, h - tt),
                    (st, h - tt),
                    (st, bt),
                    (bd, bt),
                    close=True,
                )
            make_face()

            # Apply smooth U-bend fillets in 2D before extruding
            if cfg.outer_u_radius > 0.0:
                outer_r = min(cfg.outer_u_radius, td - 0.5, h / 2.0 - 0.5)
                outer_verts = [
                    v for v in sketch_vertices_near(0.0, 0.0)
                ] + [
                    v for v in sketch_vertices_near(0.0, h)
                ]
                if outer_verts:
                    fillet(outer_verts, radius=outer_r)

            if cfg.inner_u_radius > 0.0:
                inner_h = h - bt - tt
                inner_r = min(cfg.inner_u_radius, td - st - 0.5, inner_h / 2.0 - 0.5)
                inner_verts = [
                    v for v in sketch_vertices_near(st, bt)
                ] + [
                    v for v in sketch_vertices_near(st, h - tt)
                ]
                if inner_verts:
                    fillet(inner_verts, radius=inner_r)

        extrude(amount=cfg.total_width / 2.0, both=True)

        # 2. Round vertical front corners of both top and bottom arms
        if cfg.front_corner_radius > 0.0:
            max_r_top = min(cfg.front_corner_radius, cfg.total_width / 2.0 - 0.5, td - st - 1.0)
            if max_r_top > 0.2:
                top_front_edges = (
                    holder_bp.edges()
                    .filter_by(Axis.Z)
                    .filter_by(lambda e: e.center().Z > h - tt - 0.1 and e.center().Y > td - 0.5)
                )
                if top_front_edges:
                    fillet(top_front_edges, radius=max_r_top)

            max_r_base = min(cfg.front_corner_radius, cfg.total_width / 2.0 - 0.5, bd - st - 1.0)
            if max_r_base > 0.2:
                base_front_edges = (
                    holder_bp.edges()
                    .filter_by(Axis.Z)
                    .filter_by(lambda e: e.center().Z < bt + 0.1 and e.center().Y > bd - 0.5)
                )
                if base_front_edges:
                    fillet(base_front_edges, radius=max_r_base)

        # 3. Cut the two vertical toothbrush holes through the top arm ONLY
        with BuildSketch(Plane.XY.offset(h)):
            with Locations((cfg.wood_x, cfg.hole_center_y)):
                Circle(radius=cfg.wood_hole_d / 2.0)
            with Locations((cfg.oralb_x, cfg.hole_center_y)):
                Circle(radius=cfg.oralb_hole_d / 2.0)
        extrude(amount=-tt, mode=Mode.SUBTRACT)

        # 4. Cut central drainage holes through the bottom arm
        if cfg.drain_diameter > 0.0:
            drain_r = min(cfg.drain_diameter / 2.0, cfg.wood_locator_id / 2.0 - 1.0, cfg.oralb_locator_id / 2.0 - 1.0)
            if drain_r > 0.5:
                with BuildSketch(Plane.XY):
                    with Locations((cfg.wood_x, cfg.hole_center_y), (cfg.oralb_x, cfg.hole_center_y)):
                        Circle(radius=drain_r)
                extrude(amount=bt, mode=Mode.SUBTRACT)

        # 5. Add low bottom locator rings on the inner face of the bottom arm
        if cfg.locator_height > 0.0 and cfg.locator_wall > 0.0:
            with BuildSketch(Plane.XY.offset(bt)):
                # Wooden brush locator ring
                with Locations((cfg.wood_x, cfg.hole_center_y)):
                    Circle(radius=cfg.wood_locator_id / 2.0 + cfg.locator_wall)
                    Circle(radius=cfg.wood_locator_id / 2.0, mode=Mode.SUBTRACT)
                # Oral-B tapered tip locator ring
                with Locations((cfg.oralb_x, cfg.hole_center_y)):
                    Circle(radius=cfg.oralb_locator_id / 2.0 + cfg.locator_wall)
                    Circle(radius=cfg.oralb_locator_id / 2.0, mode=Mode.SUBTRACT)
            extrude(amount=cfg.locator_height)

        # 6. Cut lightweight air-circulation window in the back spine
        if cfg.spine_window and cfg.spine_window_width > 4.0 and cfg.spine_window_height > 4.0:
            win_w = cfg.spine_window_width
            win_h = cfg.spine_window_height
            win_r = min(win_w / 2.0 - 0.1, win_h / 2.0 - 0.1, 8.0)
            win_z_center = bt + (h - bt - tt) / 2.0
            with BuildSketch(Plane.XZ.offset(-st)):
                with Locations((0.0, win_z_center)):
                    if win_r > 0.5:
                        RectangleRounded(win_w, win_h, radius=win_r)
                    else:
                        Rectangle(win_w, win_h)
            extrude(amount=st + 1.0, mode=Mode.SUBTRACT)

    part = holder_bp.part
    part.label = "ToothbrushHolder"
    return part


def sketch_vertices_near(x: float, y: float, tol: float = 1e-3):
    """Helper to fetch vertices in the active BuildSketch near local (x, y)."""
    return [
        v for v in BuildSketch._get_context().vertices()
        if abs(v.X - x) < tol and abs(v.Y - y) < tol
    ]


def create_toothbrush_holder(cfg: Config) -> Part:
    """
    Create the printable toothbrush holder oriented flat on its back spine (Z = 0)
    so both arms extend straight up along +Z for zero-support FDM printing.
    """
    upright = _build_holder_upright(cfg)
    # Rotate +90° around X: (x, y, z) -> (x, -z, y)
    # Back spine Y = 0 stays at Z = 0, normal (0, -1, 0) -> (0, 0, -1).
    printable = copy.copy(upright).move(Location((0.0, cfg.holder_height / 2.0, 0.0), (90.0, 0.0, 0.0)))
    printable.label = "ToothbrushHolder"
    return printable


def create_reference_brushes(cfg: Config) -> Compound:
    """
    Create simplified non-printable reference toothbrushes standing upright
    inside the holder (Hydrophil bamboo left, Oral-B manual right).
    """
    z_base = cfg.base_thickness

    # Hydrophil wooden toothbrush (straight round tapered bamboo handle, ~190 mm tall)
    with BuildPart() as wood_bp:
        with BuildSketch(Plane.XY.offset(z_base)):
            with Locations((cfg.wood_x, cfg.hole_center_y)):
                Circle(radius=cfg.wood_diameter / 2.0 * 0.85)
        with BuildSketch(Plane.XY.offset(z_base + 70.0)):
            with Locations((cfg.wood_x, cfg.hole_center_y)):
                Circle(radius=cfg.wood_diameter / 2.0)
        loft()
        with BuildSketch(Plane.XY.offset(z_base + 70.0)):
            with Locations((cfg.wood_x, cfg.hole_center_y)):
                Circle(radius=cfg.wood_diameter / 2.0)
        with BuildSketch(Plane.XY.offset(z_base + 150.0)):
            with Locations((cfg.wood_x, cfg.hole_center_y)):
                Circle(radius=cfg.wood_diameter / 2.0 * 0.65)
        loft()
        # Brush head block
        with BuildSketch(Plane.XY.offset(z_base + 150.0)):
            with Locations((cfg.wood_x, cfg.hole_center_y + 3.0)):
                RectangleRounded(8.0, 12.0, radius=2.5)
        extrude(amount=28.0)

    wood = wood_bp.part
    wood.label = "Ref_HydrophilBrush"

    # Oral-B manual toothbrush (tapered tip, 15 mm max grip, ~195 mm tall)
    with BuildPart() as oralb_bp:
        with BuildSketch(Plane.XY.offset(z_base)):
            with Locations((cfg.oralb_x, cfg.hole_center_y)):
                Circle(radius=3.5)
        with BuildSketch(Plane.XY.offset(z_base + 62.0)):
            with Locations((cfg.oralb_x, cfg.hole_center_y)):
                Circle(radius=cfg.oralb_diameter / 2.0)
        loft()
        with BuildSketch(Plane.XY.offset(z_base + 62.0)):
            with Locations((cfg.oralb_x, cfg.hole_center_y)):
                Circle(radius=cfg.oralb_diameter / 2.0)
        with BuildSketch(Plane.XY.offset(z_base + 155.0)):
            with Locations((cfg.oralb_x, cfg.hole_center_y)):
                Circle(radius=4.5)
        loft()
        # Brush head block
        with BuildSketch(Plane.XY.offset(z_base + 155.0)):
            with Locations((cfg.oralb_x, cfg.hole_center_y + 4.0)):
                RectangleRounded(9.0, 13.0, radius=3.0)
        extrude(amount=30.0)

    oralb = oralb_bp.part
    oralb.label = "Ref_OralBBrush"

    comp = Compound(children=[wood, oralb], label="ReferenceBrushes")
    return comp


def create_assembly(cfg: Config) -> Compound:
    """Create the upright in-use assembly for Autodesk Fusion & visual fit verification."""
    upright = _build_holder_upright(cfg)
    children = [copy.copy(upright)]
    if cfg.show_brushes:
        children.append(create_reference_brushes(cfg))
    return Compound(children=children, label="Assembly_ToothbrushHolder")


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    upright = _build_holder_upright(cfg)
    parts: List[Dict[str, Any]] = [
        {
            "name": "toothbrush_holder",
            "shape": upright,
            "color": (0.20, 0.56, 0.62),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (0.0, 0.0, 0.0),
            "exploded_offset": (0.0, 0.0, 0.0),
        }
    ]
    if cfg.show_brushes:
        parts.append(
            {
                "name": "reference_brushes",
                "shape": create_reference_brushes(cfg),
                "color": (0.68, 0.25, 0.45),
                "opacity": 0.35,
                "printable": False,
                "assembly_offset": (0.0, 0.0, 0.0),
                "exploded_offset": (0.0, 0.0, 35.0),
            }
        )
    return parts


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in upright holder coordinates."""
    hw = cfg.total_width / 2.0
    h = cfg.holder_height
    bt = cfg.base_thickness
    tt = cfg.top_thickness
    st = cfg.spine_thickness
    td = cfg.top_depth
    bd = cfg.base_depth
    hy = cfg.hole_center_y
    ox = cfg.oralb_x
    wx = cfg.wood_x
    o_r = cfg.oralb_hole_d / 2.0
    w_r = cfg.wood_hole_d / 2.0
    outer_r = min(cfg.outer_u_radius, td - 0.5, h / 2.0 - 0.5)
    inner_r = min(cfg.inner_u_radius, td - st - 0.5, (h - bt - tt) / 2.0 - 0.5)
    front_r = min(cfg.front_corner_radius, hw - 0.5, td - st - 1.0)
    win_w = cfg.spine_window_width
    win_h = cfg.spine_window_height
    win_z = bt + (h - bt - tt) / 2.0

    return {
        "oralb_diameter": {"type": "diameter", "part": "toothbrush_holder", "center": [ox, hy, h], "normal": [0.0, 0.0, 1.0], "radius": cfg.oralb_diameter / 2.0, "offset": [10.0, 8.0, 6.0]},
        "wood_diameter": {"type": "diameter", "part": "toothbrush_holder", "center": [wx, hy, h], "normal": [0.0, 0.0, 1.0], "radius": cfg.wood_diameter / 2.0, "offset": [-10.0, 8.0, 6.0]},
        "hole_clearance": {"type": "linear", "part": "toothbrush_holder", "p1": [ox + cfg.oralb_diameter / 2.0, hy, h], "p2": [ox + o_r, hy, h], "offset": [7.0, 6.0, 4.0]},
        "holder_height": {"type": "linear", "part": "toothbrush_holder", "p1": [hw, 0.0, 0.0], "p2": [hw, 0.0, h], "offset": [10.0, -4.0, 0.0]},
        "hole_gap": {"type": "linear", "part": "toothbrush_holder", "p1": [wx + w_r, hy, h], "p2": [ox - o_r, hy, h], "offset": [0.0, 0.0, 8.0]},
        "wall_thickness": {"type": "linear", "part": "toothbrush_holder", "p1": [ox + o_r, hy, h], "p2": [hw, hy, h], "offset": [6.0, 6.0, 4.0]},
        "top_thickness": {"type": "linear", "part": "toothbrush_holder", "p1": [hw, td / 2.0, h - tt], "p2": [hw, td / 2.0, h], "offset": [8.0, 0.0, 0.0]},
        "base_thickness": {"type": "linear", "part": "toothbrush_holder", "p1": [hw, bd / 2.0, 0.0], "p2": [hw, bd / 2.0, bt], "offset": [8.0, 0.0, 0.0]},
        "spine_thickness": {"type": "linear", "part": "toothbrush_holder", "p1": [hw, 0.0, h / 2.0], "p2": [hw, st, h / 2.0], "offset": [8.0, 0.0, 0.0]},
        "back_clearance": {"type": "linear", "part": "toothbrush_holder", "p1": [ox, st, h], "p2": [ox, hy - cfg.max_hole_d / 2.0, h], "offset": [0.0, 0.0, 8.0]},
        "base_extra_depth": {"type": "linear", "part": "toothbrush_holder", "p1": [0.0, td, bt], "p2": [0.0, bd, bt], "offset": [0.0, 6.0, 6.0]},
        "outer_u_radius": {"type": "radius", "part": "toothbrush_holder", "center": [hw, outer_r, outer_r], "edge": [hw, 0.0, outer_r], "normal": [1.0, 0.0, 0.0], "offset": [6.0, -7.0, -6.0]},
        "inner_u_radius": {"type": "radius", "part": "toothbrush_holder", "center": [hw, st + inner_r, bt + inner_r], "edge": [hw, st, bt + inner_r], "normal": [1.0, 0.0, 0.0], "offset": [6.0, 6.0, 6.0]},
        "front_corner_radius": {"type": "radius", "part": "toothbrush_holder", "center": [hw - front_r, td - front_r, h], "edge": [hw, td - front_r, h], "normal": [0.0, 0.0, 1.0], "offset": [6.0, 7.0, 3.0]},
        "drain_diameter": {"type": "diameter", "part": "toothbrush_holder", "center": [ox, hy, bt], "normal": [0.0, 0.0, 1.0], "radius": cfg.drain_diameter / 2.0, "offset": [8.0, 8.0, 5.0]},
        "locator_height": {"type": "linear", "part": "toothbrush_holder", "p1": [ox + cfg.oralb_locator_id / 2.0 + cfg.locator_wall, hy, bt], "p2": [ox + cfg.oralb_locator_id / 2.0 + cfg.locator_wall, hy, bt + cfg.locator_height], "offset": [8.0, 0.0, 0.0]},
        "locator_wall": {"type": "linear", "part": "toothbrush_holder", "p1": [ox + cfg.oralb_locator_id / 2.0, hy, bt + cfg.locator_height], "p2": [ox + cfg.oralb_locator_id / 2.0 + cfg.locator_wall, hy, bt + cfg.locator_height], "offset": [6.0, 6.0, 4.0]},
        "window_side_margin": {"type": "linear", "part": "toothbrush_holder", "p1": [win_w / 2.0, st, win_z], "p2": [hw, st, win_z], "offset": [0.0, 8.0, 0.0]},
        "window_end_margin": {"type": "linear", "part": "toothbrush_holder", "p1": [0.0, st, win_z + win_h / 2.0], "p2": [0.0, st, h - tt], "offset": [8.0, 8.0, 0.0]},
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
        "estimated_pla_g": round(vol / 1000.0 * 1.24, 1),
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
        print(f"  • Volume          : {m['volume_mm3'] / 1000.0:.2f} cm³ (~{m['estimated_pla_g']:.1f} g PLA at 100%)")
        print()

    print("[FIT, CLEARANCE & FILAMENT OPTIMIZATION]")
    print(f"  • In-Use Envelope : {cfg.total_width:.1f} mm (W) x {cfg.base_depth:.1f} mm (D) x {cfg.holder_height:.1f} mm (H)")
    print(f"  • Oral-B Hole     : Ø{cfg.oralb_hole_d:.1f} mm (brush {cfg.oralb_diameter:.1f} mm + {2 * cfg.hole_clearance:.1f} mm total clearance)")
    print(f"  • Wooden Hole     : Ø{cfg.wood_hole_d:.1f} mm (brush {cfg.wood_diameter:.1f} mm + {2 * cfg.hole_clearance:.1f} mm total clearance)")
    print(f"  • Locator Rings   : Oral-B ID Ø{cfg.oralb_locator_id:.1f} mm, Wood ID Ø{cfg.wood_locator_id:.1f} mm, Drain Ø{cfg.drain_diameter:.1f} mm")
    if cfg.spine_window:
        print(f"  • Spine Cutout    : {cfg.spine_window_width:.1f} x {cfg.spine_window_height:.1f} mm (air circulation & weight savings)")
    else:
        print("  • Spine Cutout    : Disabled")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PILLOW)
# ====================================================================

CAMERAS = {
    "iso":   {"cam": "0,0,0,55,0,35,160", "proj": "p", "label": "1. ISOMETRIC (3D)"},
    "top":   {"cam": "0,0,0,0,0,0,120",   "proj": "o", "label": "2. TOP (Z-View)"},
    "front": {"cam": "0,0,0,90,0,0,120",  "proj": "o", "label": "3. FRONT (X-View)"},
    "side":  {"cam": "0,0,0,90,0,90,120", "proj": "o", "label": "4. SIDE (Y-Profile)"},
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
        description="Minimal-Filament U-Shaped Toothbrush Holder Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "toothbrush_holder", "assembly"],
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
    parser.add_argument("--oralb-d", type=float, default=None, help="Oral-B max handle thickness in mm")
    parser.add_argument("--wood-d", type=float, default=None, help="Wooden toothbrush max handle thickness in mm")
    parser.add_argument("--clearance", type=float, default=None, help="Per-side hole clearance in mm")
    parser.add_argument("--height", type=float, default=None, help="Upright holder height in mm")
    parser.add_argument("--hole-gap", type=float, default=None, help="Bridge gap between holes in mm")
    parser.add_argument("--wall", type=float, default=None, help="Minimum ring wall thickness in mm")
    parser.add_argument("--no-window", action="store_true", help="Disable lightweight spine cutout window")
    parser.add_argument("--no-brushes", action="store_true", help="Hide reference toothbrushes in assembly preview")

    args = parser.parse_args()

    cfg = Config()
    if args.oralb_d is not None:
        cfg.oralb_diameter = args.oralb_d
    if args.wood_d is not None:
        cfg.wood_diameter = args.wood_d
    if args.clearance is not None:
        cfg.hole_clearance = args.clearance
    if args.height is not None:
        cfg.holder_height = args.height
    if args.hole_gap is not None:
        cfg.hole_gap = args.hole_gap
    if args.wall is not None:
        cfg.wall_thickness = args.wall
    if args.no_window:
        cfg.spine_window = False
    if args.no_brushes:
        cfg.show_brushes = False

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

    if args.part in ("all", "toothbrush_holder"):
        print("\n[1/2] Building toothbrush_holder (print orientation: flat on back spine)...")
        holder = create_toothbrush_holder(cfg)
        stl_path = b_dir / "toothbrush_holder.stl"
        export_stl(holder, str(stl_path))
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / "toothbrush_holder.step"
            export_step(holder, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry("toothbrush_holder", holder))

        csg_text = f'color([0.20, 0.56, 0.62]) import("{stl_path.resolve()}");'
        render_all_views_for_model("toothbrush_holder", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "assembly"):
        print("\n[2/2] Building upright assembly preview...")
        upright_stl = b_dir / "_upright_holder_tmp.stl"
        upright = _build_holder_upright(cfg)
        export_stl(upright, str(upright_stl))

        csg_parts = [f'color([0.20, 0.56, 0.62]) import("{upright_stl.resolve()}");']
        brushes_stl: Optional[Path] = None
        if cfg.show_brushes:
            brushes_stl = b_dir / "_ref_brushes_tmp.stl"
            brushes = create_reference_brushes(cfg)
            export_stl(brushes, str(brushes_stl))
            csg_parts.append(f'color([0.68, 0.25, 0.45, 0.35]) import("{brushes_stl.resolve()}");')

        render_all_views_for_model("assembly", "\n".join(csg_parts), p_dir, mode=args.views)

        if upright_stl.exists():
            upright_stl.unlink()
        if brushes_stl and brushes_stl.exists():
            brushes_stl.unlink()

        if not args.fast:
            assembly = create_assembly(cfg)
            step_path = b_dir / "assembly.step"
            export_step(assembly, str(step_path))
            print(f"  ✓ STEP: {step_path}")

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
