#!/usr/bin/env python3
"""
Parametric Sliding Dovetail Box Optimized (build123d)
Based on: https://www.printables.com/model/425966-parametric-sliding-lid-box
Lightweight, low-infill, slim-lid evolution of sliding_box:
  - Perimeter-friendly 2.0 mm walls (minimal/zero infill with 0.4 mm nozzle)
  - Independent 1.6 mm floor thickness
  - Slim 2.6 mm nominal lid (2.35 mm actual thickness vs 4.25 mm in standard)
  - Strict <= 45 deg double-bevel dovetail scaled to the slim lid
  - Scaled detent latches (Ø1.2 mm bump / Ø1.44 mm pocket at t = 2.0 mm)
  - Stackable recessed capsule thumb scoops (0.5 mm deep) or raised ridges
  - Scoopable internal bottom floor fillet
  - Optional recessed / multi-material lid text label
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
from typing import Any, Dict, List, Optional, Tuple

from build123d import *
from build123d import Shape


# ====================================================================
# CONFIGURATION & DEFAULT PARAMETERS
# ====================================================================

@dataclass
class Config:
    dimension_type: str = field(
        default="external",
        metadata={
            "label": "Dimension Type",
            "choices": ["external", "internal"],
            "group": "Dimensions",
            "cli": "--dimension-type",
        },
    )
    width: float = field(
        default=50.0,
        metadata={"label": "Width", "min": 30.0, "max": 200.0, "step": 1.0, "unit": "mm", "group": "Dimensions", "cli": "--width"},
    )
    depth: float = field(
        default=35.0,
        metadata={"label": "Depth", "min": 20.0, "max": 200.0, "step": 1.0, "unit": "mm", "group": "Dimensions", "cli": "--depth"},
    )
    height: float = field(
        default=25.0,
        metadata={"label": "Height", "min": 15.0, "max": 200.0, "step": 1.0, "unit": "mm", "group": "Dimensions", "cli": "--height"},
    )
    radius: float = field(
        default=5.0,
        metadata={"label": "Corner Radius", "min": 0.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Geometry", "cli": "--radius"},
    )
    wall_thickness: float = field(
        default=2.0,
        metadata={"label": "Wall Thickness", "min": 1.6, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Optimization", "cli": "--wall-thickness"},
    )
    floor_thickness: float = field(
        default=1.6,
        metadata={"label": "Floor Thickness", "min": 1.0, "max": 6.0, "step": 0.2, "unit": "mm", "group": "Optimization", "cli": "--floor-thickness"},
    )
    lid_thickness: float = field(
        default=2.6,
        metadata={"label": "Lid Thickness", "min": 2.0, "max": 6.0, "step": 0.2, "unit": "mm", "group": "Optimization", "cli": "--lid-thickness"},
    )
    inner_fillet: float = field(
        default=1.2,
        metadata={"label": "Inner Floor Fillet", "min": 0.0, "max": 5.0, "step": 0.2, "unit": "mm", "group": "Geometry", "cli": "--inner-fillet"},
    )
    tolerance: float = field(
        default=0.20,
        metadata={"label": "Sliding Tolerance", "min": 0.05, "max": 0.6, "step": 0.05, "unit": "mm", "group": "Fit", "cli": "--tolerance"},
    )
    grip_style: str = field(
        default="recessed",
        metadata={
            "label": "Lid Grip Style",
            "choices": ["recessed", "raised"],
            "group": "Lid",
            "cli": "--grip-style",
        },
    )
    label: str = ""
    multi_material: bool = False

    # ----------------------------------------------------------------
    # Derived geometry properties
    # ----------------------------------------------------------------
    @property
    def is_internal(self) -> bool:
        return self.dimension_type == "internal"

    @property
    def ext_width(self) -> float:
        w = self.width + self.wall_thickness * 2.0 if self.is_internal else self.width
        return max(w, 18.0 + self.wall_thickness * 2.0 + self.tolerance)

    @property
    def ext_depth(self) -> float:
        return self.depth + self.wall_thickness * 2.0 if self.is_internal else self.depth

    @property
    def ext_height(self) -> float:
        if self.is_internal:
            return self.height + self.floor_thickness + self.lid_thickness
        return self.height

    @property
    def eff_radius(self) -> float:
        return max(0.0, min(self.radius, self.ext_width / 2.0 - 0.2, self.ext_depth / 2.0 - 0.2))

    @property
    def lid_height(self) -> float:
        return self.lid_thickness

    @property
    def lid_width(self) -> float:
        return self.ext_width - self.wall_thickness * 2.0 - self.tolerance

    @property
    def lid_depth(self) -> float:
        return self.ext_depth - self.wall_thickness * 2.0 - self.tolerance / 2.0

    @property
    def lid_dovetail_height(self) -> float:
        return max(1.6, self.lid_height - 0.6)

    @property
    def box_dovetail_height(self) -> float:
        return self.lid_dovetail_height + self.tolerance

    @property
    def dovetail_bevel_h(self) -> float:
        return (self.lid_dovetail_height - 0.4) / 2.0

    @property
    def dovetail_offset(self) -> float:
        """Cap offset at bevel_h and 45% of wall so overhang <= 45° and outer wall stays solid."""
        return max(0.4, min(self.wall_thickness * 0.45, self.dovetail_bevel_h))

    @property
    def dovetail_angle_deg(self) -> float:
        if self.dovetail_bevel_h <= 0.0:
            return 0.0
        return math.degrees(math.atan2(self.dovetail_offset, self.dovetail_bevel_h))

    @property
    def latch_y(self) -> float:
        return self.ext_depth - (max(self.eff_radius, self.wall_thickness) + 2.5)

    @property
    def latch_bump_radius(self) -> float:
        return min(0.75, max(0.45, self.wall_thickness * 0.30))

    @property
    def latch_recess_radius(self) -> float:
        return self.latch_bump_radius + 0.08

    @property
    def latch_engagement(self) -> float:
        """How far the positive latch bump protrudes into the lid tongue edge (mm)."""
        return 0.25

    @property
    def latch_x_left(self) -> float:
        """Left latch center X derived from the actual lid dovetail edge for consistent snap."""
        lid_edge_x = self.wall_thickness + self.tolerance / 2.0 - self.dovetail_offset
        return lid_edge_x + self.latch_engagement - self.latch_bump_radius

    @property
    def eff_top_chamfer(self) -> float:
        raw = min(self.eff_radius - 0.02, 1.2) if self.eff_radius > 0.0 else 1.2
        return max(0.0, min(raw, self.wall_thickness * 0.4))

    @property
    def eff_bottom_chamfer(self) -> float:
        raw = min(self.eff_radius - 0.02, 0.8) if self.eff_radius > 0.0 else 0.8
        return max(0.0, raw)

    @property
    def eff_inner_fillet(self) -> float:
        if self.inner_fillet <= 0.0:
            return 0.0
        inner_w = self.ext_width - self.wall_thickness * 2.0
        inner_d = self.ext_depth - self.wall_thickness * 2.0
        inner_h = self.ext_height - self.floor_thickness - self.lid_height
        return max(0.0, min(self.inner_fillet, inner_w / 4.0, inner_d / 4.0, inner_h / 2.0))

    @property
    def adjacent_len(self) -> float:
        return self.eff_radius - self.wall_thickness / 2.0

    @property
    def opposite_len(self) -> float:
        return math.sqrt(max(0.0, self.eff_radius ** 2 - self.adjacent_len ** 2))

    @property
    def available_space_for_cutout(self) -> float:
        return self.wall_thickness / 2.0 - (self.eff_radius - self.opposite_len)

    @property
    def use_narrow_front_stop(self) -> bool:
        return self.eff_radius == 0.0 or self.available_space_for_cutout > 0.5

    @property
    def lid_z_in_assembly(self) -> float:
        return self.ext_height - self.lid_height + self.tolerance


# ====================================================================
# 2D & 3D GEOMETRY HELPERS (2D BEFORE 3D)
# ====================================================================

def _draw_back_rounded_rect(width: float, depth: float, radius: float, x0: float = 0.0, y0: float = 0.0):
    """Emit a 2D rectangle face in the active BuildSketch with rounded back (+Y) corners."""
    r = min(max(0.0, radius), width / 2.0 - 0.01, depth - 0.01)
    with BuildLine() as bl:
        if r > 1e-4:
            Line((x0, y0), (x0 + width, y0))
            Line((x0 + width, y0), (x0 + width, y0 + depth - r))
            CenterArc((x0 + width - r, y0 + depth - r), r, 0, 90)
            Line((x0 + width - r, y0 + depth), (x0 + r, y0 + depth))
            CenterArc((x0 + r, y0 + depth - r), r, 90, 90)
            Line((x0, y0 + depth - r), (x0, y0))
        else:
            Polyline(
                (x0, y0),
                (x0 + width, y0),
                (x0 + width, y0 + depth),
                (x0, y0 + depth),
                close=True,
            )
    make_face(bl.line)


def _build_zero_box(width: float, depth: float, height: float, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> Part:
    """Create an axis-aligned box spanning [x, x+width] x [y, y+depth] x [z, z+height]."""
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z)):
            with Locations((x + width / 2.0, y + depth / 2.0)):
                Rectangle(width, depth)
        extrude(amount=height)
    return bp.part


def _build_dovetail(width: float, depth: float, height: float, offset: float, radius: float = 0.0) -> Part:
    """Create the double-bevel U-shaped dovetail solid extending from Z=0 to Z=-height."""
    bevel_h = (height - 0.4) / 2.0
    outer_r = max(0.0, radius)
    if outer_r > 1e-4:
        inner_r = max(0.01, outer_r - offset)
    else:
        inner_r = 0.0

    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            _draw_back_rounded_rect(width, depth, inner_r, 0.0, 0.0)
        with BuildSketch(Plane.XY.offset(-bevel_h)):
            _draw_back_rounded_rect(width + offset * 2.0, depth + offset, outer_r, -offset, 0.0)
        with BuildSketch(Plane.XY.offset(-bevel_h - 0.4)):
            _draw_back_rounded_rect(width + offset * 2.0, depth + offset, outer_r, -offset, 0.0)
        with BuildSketch(Plane.XY.offset(-height)):
            _draw_back_rounded_rect(width, depth, inner_r, 0.0, 0.0)
        loft(ruled=True)
    return bp.part


def _build_outer_box(cfg: Config) -> Part:
    """Create the filleted and top/bottom chamfered outer envelope."""
    w, d, h, r = cfg.ext_width, cfg.ext_depth, cfg.ext_height, cfg.eff_radius
    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            with Locations((w / 2.0, d / 2.0)):
                if r > 1e-4:
                    RectangleRounded(w, d, r)
                else:
                    Rectangle(w, d)
        extrude(amount=h)

        if cfg.eff_top_chamfer > 0.0:
            top_edges = bp.faces().sort_by(Axis.Z)[-1].edges()
            chamfer(top_edges, length=cfg.eff_top_chamfer)

        if cfg.eff_bottom_chamfer > 0.0:
            bot_edges = bp.faces().sort_by(Axis.Z)[0].edges()
            chamfer(bot_edges, length=cfg.eff_bottom_chamfer)
    return bp.part


def _build_grip(length: float, radius: float) -> Part:
    """Create a horizontal rounded thumb grip (capsule) centered at the origin along X."""
    half_straight = max(0.0, length / 2.0 - radius)
    with BuildPart() as bp:
        with BuildSketch(Plane.XZ):
            with BuildLine():
                CenterArc((-half_straight, 0.0), radius, 90, 90)
                Line((-half_straight - radius, 0.0), (half_straight + radius, 0.0))
                CenterArc((half_straight, 0.0), radius, 0, 90)
                Line((half_straight, radius), (-half_straight, radius))
            make_face()
        revolve(axis=Axis.X)
    return bp.part


def _build_latch_cylinders(cfg: Config, radius: float, x_left: float, x_right: float) -> Part:
    """Create symmetric vertical latch cylinders centered inside the dovetail height."""
    z_base = cfg.lid_z_in_assembly
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_base)):
            with Locations((x_left, cfg.latch_y), (x_right, cfg.latch_y)):
                Circle(radius=radius)
        extrude(amount=cfg.lid_dovetail_height)
    return bp.part


def _build_lid_text(cfg: Config) -> Optional[Part]:
    """Build optional recessed lid label solid in assembly coordinates (Z at top of lid)."""
    if not cfg.label or cfg.ext_depth < 25.0 + cfg.wall_thickness:
        return None

    font_height = 8.0
    font_size = font_height * 1.2
    font_thickness = 0.6
    has_descenders = any(ch in cfg.label for ch in "gjpqyQ")

    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            Text(cfg.label, font_size=font_size, font="Roboto")
        extrude(amount=font_thickness)

    text_part = bp.part
    bbox = text_part.bounding_box()
    tx = cfg.ext_width / 2.0 - (bbox.min.X + bbox.size.X / 2.0)
    ty = (
        13.0
        + (cfg.ext_depth - 13.0 - cfg.wall_thickness) / 2.0
        - (bbox.min.Y + bbox.size.Y / 2.0)
        + (font_height * 0.25 if has_descenders else 0.0)
    )
    tz = cfg.ext_height - font_thickness
    return text_part.move(Location((tx, ty, tz)))


def _center_xy(part: Shape, cfg: Config) -> Part:
    """Translate part from [0..W] x [0..D] into X/Y centered coordinates."""
    return part.move(Location((-cfg.ext_width / 2.0, -cfg.ext_depth / 2.0, 0.0)))


# ====================================================================
# PART BUILDERS
# ====================================================================

def build_sliding_box_parts(cfg: Config) -> Tuple[Part, Part, Optional[Part]]:
    """Build (box, lid, optional lid_text) with box and lid oriented flat on Z = 0."""
    w = cfg.ext_width
    d = cfg.ext_depth
    h = cfg.ext_height
    t = cfg.wall_thickness
    tol = cfg.tolerance
    r = cfg.eff_radius
    lid_h = cfg.lid_height

    outer_box = _build_outer_box(cfg)

    # Front cutout and front stop geometry
    if cfg.use_narrow_front_stop:
        front_stop = _build_zero_box(
            w - t + 0.4,
            t,
            lid_h - tol + 0.8,
            x=t / 2.0 - 0.2,
            y=0.0,
            z=h - lid_h + tol,
        )
        front_cutout = _build_zero_box(
            w - t + 0.4 + tol,
            t + tol / 2.0 + 2.0,
            lid_h - tol / 2.0 + 0.8,
            x=t / 2.0 - 0.2 - tol / 2.0,
            y=-2.0,
            z=h - lid_h + tol / 2.0,
        )
    else:
        stop_depth = r - cfg.opposite_len + 1.0
        front_stop = _build_zero_box(
            w,
            stop_depth,
            lid_h - tol,
            x=0.0,
            y=0.0,
            z=h - lid_h + tol,
        )
        front_cutout = _build_zero_box(
            w,
            stop_depth + 2.0,
            lid_h - tol / 2.0,
            x=0.0,
            y=tol / 2.0 - 2.0,
            z=h - lid_h + tol / 2.0,
        )

    # --- BOX ---
    raw_box = _build_zero_box(w, d, h)
    front_slot = _build_zero_box(
        w - t * 2.0,
        max(r, t),
        lid_h - tol / 2.0,
        x=t,
        y=0.0,
        z=h - lid_h + tol / 2.0,
    )
    box_interior_r = max(0.01, r - t) if r > 0.0 else 0.0
    with BuildPart() as interior_bp:
        with BuildSketch(Plane.XY.offset(cfg.floor_thickness)):
            with Locations((w / 2.0, d / 2.0)):
                if r > 0.0:
                    RectangleRounded(w - t * 2.0, d - t * 2.0, box_interior_r)
                else:
                    Rectangle(w - t * 2.0, d - t * 2.0)
        extrude(amount=h - cfg.floor_thickness)
        if cfg.eff_inner_fillet > 0.0:
            floor_edges = interior_bp.faces().sort_by(Axis.Z)[0].edges()
            fillet(floor_edges, radius=cfg.eff_inner_fillet)
    box_interior = interior_bp.part

    box_dovetail_z = h - (lid_h - tol - cfg.box_dovetail_height) / 2.0
    box_dovetail = _build_dovetail(
        w - t * 2.0,
        d,
        cfg.box_dovetail_height,
        cfg.dovetail_offset + tol / 2.0,
        max(0.0, r - t / 2.0),
    ).move(Location((t, -t, box_dovetail_z)))

    positive_latches = _build_latch_cylinders(
        cfg,
        radius=cfg.latch_bump_radius,
        x_left=cfg.latch_x_left,
        x_right=w - cfg.latch_x_left,
    )
    box_dovetail = box_dovetail - positive_latches

    box = ((raw_box - front_slot) - (box_dovetail + box_interior) - front_cutout) & outer_box
    box = _center_xy(box, cfg)
    box.label = "Box"

    # --- LID ---
    lid_core_r = max(0.0, r - t - tol / 2.0) if r > 0.0 else 0.0
    with BuildPart() as lid_core_bp:
        with BuildSketch(Plane.XY.offset(h - lid_h + tol)):
            _draw_back_rounded_rect(
                cfg.lid_width,
                cfg.lid_depth + t,
                lid_core_r,
                x0=t + tol / 2.0,
                y0=0.0,
            )
        extrude(amount=lid_h - tol)
    lid_core = lid_core_bp.part

    lid_dovetail_z = h - (lid_h - tol - cfg.lid_dovetail_height) / 2.0
    lid_dovetail = _build_dovetail(
        cfg.lid_width,
        cfg.lid_depth + r,
        cfg.lid_dovetail_height,
        cfg.dovetail_offset,
        max(0.0, r - t / 2.0 - tol / 2.0),
    ).move(Location((t + tol / 2.0, t - r, lid_dovetail_z)))

    lid = (lid_core + front_stop + lid_dovetail) & outer_box

    negative_latches = _build_latch_cylinders(
        cfg,
        radius=cfg.latch_recess_radius,
        x_left=cfg.latch_x_left,
        x_right=w - cfg.latch_x_left,
    )
    lid = lid - negative_latches

    text_part = _build_lid_text(cfg)
    if text_part is not None:
        lid = lid - text_part

    if cfg.grip_style == "raised":
        grips = [
            _build_grip(18.0, 1.0).move(Location((w / 2.0, 6.0, h - 0.2))),
            _build_grip(16.0, 1.0).move(Location((w / 2.0, 9.0, h - 0.2))),
            _build_grip(10.0, 1.0).move(Location((w / 2.0, 12.0, h - 0.2))),
        ]
        for g in grips:
            lid = lid + g
    else:
        # Stackable recessed capsule thumb scoops (0.5 mm deep for slim lid strength)
        grips = [
            _build_grip(18.0, 1.0).move(Location((w / 2.0, 6.0, h + 0.5))),
            _build_grip(16.0, 1.0).move(Location((w / 2.0, 9.0, h + 0.5))),
            _build_grip(10.0, 1.0).move(Location((w / 2.0, 12.0, h + 0.5))),
        ]
        for g in grips:
            lid = lid - g

    # Print orientation: place lid flat on Z = 0, centered in X/Y
    lid_z_shift = -cfg.lid_z_in_assembly
    lid = _center_xy(lid.move(Location((0.0, 0.0, lid_z_shift))), cfg)
    lid.label = "Lid"

    lid_text_out: Optional[Part] = None
    if text_part is not None and cfg.multi_material:
        lid_text_out = _center_xy(text_part.move(Location((0.0, 0.0, lid_z_shift))), cfg)
        lid_text_out.label = "LidText"

    return box, lid, lid_text_out


def create_box(cfg: Config) -> Part:
    """Create the sliding box body oriented flat on Z = 0."""
    box, _, _ = build_sliding_box_parts(cfg)
    return box


def create_lid(cfg: Config) -> Part:
    """Create the sliding lid oriented flat on Z = 0."""
    _, lid, _ = build_sliding_box_parts(cfg)
    return lid


def create_assembly(cfg: Config, box: Part, lid: Part, lid_text: Optional[Part] = None) -> Compound:
    """Create the closed mated assembly using shallow copies."""
    children = [
        copy.copy(box),
        copy.copy(lid).move(Location((0.0, 0.0, cfg.lid_z_in_assembly))),
    ]
    if lid_text is not None:
        children.append(copy.copy(lid_text).move(Location((0.0, 0.0, cfg.lid_z_in_assembly))))
    assembly = Compound(children=children)
    assembly.label = "Assembly_SlidingBoxOptimized"
    return assembly


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    box, lid, lid_text = build_sliding_box_parts(cfg)
    parts: List[Dict[str, Any]] = [
        {
            "name": "box",
            "shape": box,
            "color": (0.22, 0.56, 0.42),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (0.0, 0.0, 0.0),
            "exploded_offset": (0.0, 0.0, 0.0),
        },
        {
            "name": "lid",
            "shape": lid,
            "color": (0.94, 0.68, 0.24),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (0.0, 0.0, cfg.lid_z_in_assembly),
            "exploded_offset": (0.0, -cfg.ext_depth * 0.85, cfg.lid_z_in_assembly),
        },
    ]
    if lid_text is not None:
        parts.append(
            {
                "name": "lid_text",
                "shape": lid_text,
                "color": (0.95, 0.95, 0.95),
                "opacity": 1.0,
                "printable": True,
                "assembly_offset": (0.0, 0.0, cfg.lid_z_in_assembly),
                "exploded_offset": (0.0, -cfg.ext_depth * 0.85, cfg.lid_z_in_assembly + 4.0),
            }
        )
    return parts


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local part coordinates."""
    hw = cfg.ext_width / 2.0
    hd = cfg.ext_depth / 2.0
    h = cfg.ext_height
    wt = cfg.wall_thickness
    ft = cfg.floor_thickness
    r_eff = cfg.eff_radius
    if cfg.is_internal:
        w_p1 = [-hw + wt, -hd + wt, h - cfg.lid_height]
        w_p2 = [hw - wt, -hd + wt, h - cfg.lid_height]
        d_p1 = [hw - wt, -hd + wt, h - cfg.lid_height]
        d_p2 = [hw - wt, hd - wt, h - cfg.lid_height]
        h_p1 = [0.0, 0.0, ft]
        h_p2 = [0.0, 0.0, h - cfg.lid_height]
    else:
        w_p1 = [-hw, -hd, h]
        w_p2 = [hw, -hd, h]
        d_p1 = [hw, -hd, h]
        d_p2 = [hw, hd, h]
        h_p1 = [hw, -hd, 0.0]
        h_p2 = [hw, -hd, h]

    return {
        "width": {"type": "linear", "part": "box", "p1": w_p1, "p2": w_p2, "offset": [0.0, -9.0, 0.0]},
        "depth": {"type": "linear", "part": "box", "p1": d_p1, "p2": d_p2, "offset": [9.0, 0.0, 0.0]},
        "height": {"type": "linear", "part": "box", "p1": h_p1, "p2": h_p2, "offset": [9.0, -6.0, 0.0]},
        "radius": {"type": "radius", "part": "box", "center": [hw - r_eff, hd - r_eff, h], "edge": [hw, hd - r_eff, h], "normal": [0.0, 0.0, 1.0], "offset": [7.0, 7.0, 4.0]},
        "wall_thickness": {"type": "linear", "part": "box", "p1": [hw - wt, 0.0, h], "p2": [hw, 0.0, h], "offset": [6.0, 0.0, 5.0]},
        "floor_thickness": {"type": "linear", "part": "box", "p1": [0.0, 0.0, 0.0], "p2": [0.0, 0.0, ft], "offset": [10.0, 0.0, 0.0]},
        "lid_thickness": {"type": "linear", "part": "lid", "p1": [cfg.lid_width / 2.0, -cfg.lid_depth / 2.0, 0.0], "p2": [cfg.lid_width / 2.0, -cfg.lid_depth / 2.0, max(0.2, cfg.lid_height - cfg.tolerance)], "offset": [8.0, -6.0, 0.0]},
        "inner_fillet": {"type": "radius", "part": "box", "center": [hw - wt - cfg.eff_inner_fillet, 0.0, ft + cfg.eff_inner_fillet], "edge": [hw - wt, 0.0, ft + cfg.eff_inner_fillet], "normal": [0.0, 1.0, 0.0], "offset": [-6.0, 6.0, 6.0]},
        "tolerance": {"type": "linear", "part": "box", "p1": [hw - wt - cfg.tolerance, -hd, h - cfg.lid_height], "p2": [hw - wt, -hd, h - cfg.lid_height], "offset": [6.0, -8.0, 4.0]},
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
    print("  GEOMETRIC METRICS & SANITY CHECKS (SLIDING BOX OPTIMIZED)")
    print("=" * 65)

    total_vol = 0.0
    for m in metrics_list:
        name = m["name"].upper()
        b = m["bbox"]
        total_vol += m["volume_mm3"]
        print(f"[{name}]")
        print(f"  • Bounding Box    : {b['size_x']} mm (X) x {b['size_y']} mm (Y) x {b['size_z']} mm (Z)")
        bed_status = "✔ OK (flat on bed)" if m["bed_flat"] else "⚠ WARNING: Not flat on print bed"
        print(f"  • Print Bed (Z_min): {b['min_z']} mm -> {bed_status}")
        if m["top_normal"]:
            top_status = "✔ OK (horizontal / stackable)" if m["top_planar"] else "ℹ Raised grip crest at top"
            print(f"  • Top Face (Z_max) : {b['max_z']} mm, Normal={m['top_normal']} -> {top_status}")
        print(f"  • Volume          : {m['volume_mm3'] / 1000.0:.2f} cm³")
        print()

    overhang_status = "✔ OK (≤ 45°)" if cfg.dovetail_angle_deg <= 45.01 else "⚠ > 45°"
    print("[OPTIMIZATION & FDM PRINTABILITY]")
    print(f"  • Total Volume    : {total_vol / 1000.0:.2f} cm³")
    print(f"  • Dimension Mode  : {cfg.dimension_type}")
    print(f"  • Outer Envelope  : {cfg.ext_width:.2f} x {cfg.ext_depth:.2f} x {cfg.ext_height:.2f} mm (r={cfg.eff_radius:.2f} mm)")
    print(f"  • Wall / Floor    : wall={cfg.wall_thickness:.2f} mm, floor={cfg.floor_thickness:.2f} mm")
    print(f"  • Slim Lid        : lid_h={cfg.lid_height:.2f} mm (actual Z={cfg.lid_height - cfg.tolerance:.2f} mm), tol={cfg.tolerance:.2f} mm")
    print(f"  • Dovetail Bevel  : {cfg.dovetail_angle_deg:.1f}° from vertical (offset={cfg.dovetail_offset:.2f} mm, bevel_h={cfg.dovetail_bevel_h:.2f} mm) -> {overhang_status}")
    print(f"  • Chamfers / Fil. : top={cfg.eff_top_chamfer:.2f} mm, bottom={cfg.eff_bottom_chamfer:.2f} mm, inner_fillet={cfg.eff_inner_fillet:.2f} mm")
    print(f"  • Front Stop Mode : {'narrow' if cfg.use_narrow_front_stop else 'full-width'}")
    print(f"  • Grip Style      : {cfg.grip_style}")
    print(f"  • Latch Position  : Y={cfg.latch_y:.2f} mm (Ø{cfg.latch_bump_radius * 2:.2f} mm bump in Ø{cfg.latch_recess_radius * 2:.2f} mm recess)")
    if cfg.label:
        fits = cfg.ext_depth >= 25.0 + cfg.wall_thickness
        print(f"  • Lid Label       : '{cfg.label}' ({'applied' if fits else 'skipped: depth < 25+t'})")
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
    """Render views according to the selected mode ('all', 'quad', 'iso', 'none')."""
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
        description="Parametric Sliding Dovetail Box Optimized Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "box", "lid", "assembly"],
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
    parser.add_argument("--dimension-type", choices=["external", "internal"], default=None)
    parser.add_argument("--width", type=float, default=None, help="Width in mm (external or internal)")
    parser.add_argument("--depth", type=float, default=None, help="Depth in mm (external or internal)")
    parser.add_argument("--height", type=float, default=None, help="Height in mm (external or internal)")
    parser.add_argument("--radius", type=float, default=None, help="Outer corner fillet radius in mm")
    parser.add_argument("--wall-thickness", type=float, default=None, help="Wall thickness in mm")
    parser.add_argument("--floor-thickness", type=float, default=None, help="Floor thickness in mm")
    parser.add_argument("--lid-thickness", type=float, default=None, help="Nominal lid thickness in mm")
    parser.add_argument("--inner-fillet", type=float, default=None, help="Internal bottom floor fillet in mm")
    parser.add_argument("--tolerance", type=float, default=None, help="Sliding clearance in mm")
    parser.add_argument("--grip-style", choices=["recessed", "raised"], default=None, help="Lid grip style")
    parser.add_argument("--label", type=str, default=None, help="Optional recessed text label on lid")
    parser.add_argument("--multi-material", action="store_true", help="Export lid label as a separate inlay part")

    args = parser.parse_args()

    cfg = Config()
    if args.dimension_type is not None:
        cfg.dimension_type = args.dimension_type
    if args.width is not None:
        cfg.width = args.width
    if args.depth is not None:
        cfg.depth = args.depth
    if args.height is not None:
        cfg.height = args.height
    if args.radius is not None:
        cfg.radius = args.radius
    if args.wall_thickness is not None:
        cfg.wall_thickness = args.wall_thickness
    if args.floor_thickness is not None:
        cfg.floor_thickness = args.floor_thickness
    if args.lid_thickness is not None:
        cfg.lid_thickness = args.lid_thickness
    if args.inner_fillet is not None:
        cfg.inner_fillet = args.inner_fillet
    if args.tolerance is not None:
        cfg.tolerance = args.tolerance
    if args.grip_style is not None:
        cfg.grip_style = args.grip_style
    if args.label is not None:
        cfg.label = args.label
    if args.multi_material:
        cfg.multi_material = True

    b_dir = Path(args.build_dir)
    p_dir = Path(args.preview_dir)
    b_dir.mkdir(parents=True, exist_ok=True)
    p_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 65)
    print(f"SLIDING BOX OPTIMIZED BUILD (build123d) -> Part: {args.part.upper()}")
    print(f"  • Build Dir   : '{b_dir}/'")
    print(f"  • Preview Dir : '{p_dir}/'")
    print(f"  • STEP Export : {'Disabled (--fast)' if args.fast else 'Enabled'}")
    print(f"  • Views Mode  : {args.views}")
    print("=" * 65)

    box, lid, lid_text = build_sliding_box_parts(cfg)
    metrics_list: List[Dict[str, Any]] = []

    box_stl = b_dir / "box.stl"
    lid_stl = b_dir / "lid.stl"
    text_stl = b_dir / "lid_text.stl"

    if args.part in ("all", "box"):
        print("\n[1/3] Building box...")
        export_stl(box, str(box_stl))
        print(f"  ✓ STL : {box_stl}")
        if not args.fast:
            box_step = b_dir / "box.step"
            export_step(box, str(box_step))
            print(f"  ✓ STEP: {box_step}")
        metrics_list.append(analyze_part_geometry("box", box))
        csg_box = f'color([0.22, 0.56, 0.42]) import("{box_stl.resolve()}");'
        render_all_views_for_model("box", csg_box, p_dir, mode=args.views)

    if args.part in ("all", "lid"):
        print("\n[2/3] Building lid...")
        export_stl(lid, str(lid_stl))
        print(f"  ✓ STL : {lid_stl}")
        if not args.fast:
            lid_step = b_dir / "lid.step"
            export_step(lid, str(lid_step))
            print(f"  ✓ STEP: {lid_step}")
        metrics_list.append(analyze_part_geometry("lid", lid))

        csg_lid = f'color([0.94, 0.68, 0.24]) import("{lid_stl.resolve()}");'
        if lid_text is not None:
            export_stl(lid_text, str(text_stl))
            print(f"  ✓ STL : {text_stl}")
            if not args.fast:
                text_step = b_dir / "lid_text.step"
                export_step(lid_text, str(text_step))
                print(f"  ✓ STEP: {text_step}")
            csg_lid += f' color([0.95, 0.95, 0.95]) import("{text_stl.resolve()}");'
        render_all_views_for_model("lid", csg_lid, p_dir, mode=args.views)

    if args.part in ("all", "assembly"):
        print("\n[3/3] Building assembly...")
        if not box_stl.exists():
            export_stl(box, str(box_stl))
        if not lid_stl.exists():
            export_stl(lid, str(lid_stl))
        if lid_text is not None and not text_stl.exists():
            export_stl(lid_text, str(text_stl))

        if not args.fast:
            assembly = create_assembly(cfg, box, lid, lid_text)
            asm_step = b_dir / "assembly.step"
            export_step(assembly, str(asm_step))
            print(f"  ✓ STEP: {asm_step}")

        z_asm = cfg.lid_z_in_assembly
        csg_asm = (
            f'color([0.22, 0.56, 0.42]) import("{box_stl.resolve()}"); '
            f'translate([0, 0, {z_asm}]) color([0.94, 0.68, 0.24]) import("{lid_stl.resolve()}");'
        )
        csg_exp = (
            f'color([0.22, 0.56, 0.42]) import("{box_stl.resolve()}"); '
            f'translate([0, {-cfg.ext_depth * 0.85}, {z_asm}]) color([0.94, 0.68, 0.24]) import("{lid_stl.resolve()}");'
        )
        if lid_text is not None:
            csg_asm += f' translate([0, 0, {z_asm}]) color([0.95, 0.95, 0.95]) import("{text_stl.resolve()}");'
            csg_exp += f' translate([0, {-cfg.ext_depth * 0.85}, {z_asm + 4.0}]) color([0.95, 0.95, 0.95]) import("{text_stl.resolve()}");'

        render_all_views_for_model("assembly", csg_asm, p_dir, mode=args.views)
        if args.views != "none" and shutil.which("openscad"):
            exp_png = p_dir / "exploded.png"
            render_single_view(csg_exp, exp_png, CAMERAS["iso"]["cam"], CAMERAS["iso"]["proj"])
            print(f"  ✓ Exploded view: {exp_png}")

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
