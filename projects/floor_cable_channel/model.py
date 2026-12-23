#!/usr/bin/env python3
"""
Floor Cable Channel (build123d)

Low-profile, segmented floor cable cover for a flat 5.0 x 2.5 mm cable.
  - Open-bottom "speed-bump" profile (cable lies in a groove on the floor)
  - Filleted drop-in dovetail joints between segments
  - Tapered end caps with a top cable-exit slot
  - Pinch ribs inside both segments and end caps to grip the cable
  - Flat underside for residue-free washi + double-sided tape mounting

Engineered for Autodesk Fusion STEP exchange and support-free FDM printing
(Prusa Core One, wood-filled PLA).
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
from typing import Any, Dict, List

from build123d import *
from build123d import Shape


# ====================================================================
# CONFIGURATION & DEFAULT PARAMETERS
# ====================================================================

BED_X = 250.0
BED_Y = 220.0


@dataclass
class Config:
    # --- Cable & groove ---
    cable_width: float = field(
        default=5.0,
        metadata={"label": "Cable Width", "min": 2.0, "max": 15.0, "step": 0.1, "unit": "mm", "group": "Cable", "cli": "--cable-width"},
    )
    cable_height: float = field(
        default=2.5,
        metadata={"label": "Cable Height", "min": 1.0, "max": 8.0, "step": 0.1, "unit": "mm", "group": "Cable", "cli": "--cable-height"},
    )
    groove_clearance_w: float = field(
        default=0.4,
        metadata={"label": "Groove Width Clearance (total)", "min": 0.0, "max": 2.0, "step": 0.05, "unit": "mm", "group": "Cable"},
    )
    groove_clearance_h: float = field(
        default=0.3,
        metadata={"label": "Groove Height Clearance", "min": 0.0, "max": 1.5, "step": 0.05, "unit": "mm", "group": "Cable"},
    )

    # --- Cross-section profile ---
    roof_thickness: float = field(
        default=1.6,
        metadata={"label": "Roof Thickness", "min": 0.8, "max": 4.0, "step": 0.1, "unit": "mm", "group": "Profile", "cli": "--roof"},
    )
    shoulder_width: float = field(
        default=2.0,
        metadata={"label": "Shoulder Width", "min": 0.5, "max": 10.0, "step": 0.1, "unit": "mm", "group": "Profile"},
    )
    total_width: float = field(
        default=45.0,
        metadata={"label": "Total Width", "min": 20.0, "max": 100.0, "step": 1.0, "unit": "mm", "group": "Profile", "cli": "--width"},
    )
    edge_height: float = field(
        default=0.6,
        metadata={"label": "Edge Height", "min": 0.4, "max": 2.0, "step": 0.05, "unit": "mm", "group": "Profile"},
    )
    crest_radius: float = field(
        default=10.0,
        metadata={"label": "Crest Fillet Radius", "min": 0.0, "max": 30.0, "step": 0.5, "unit": "mm", "group": "Profile"},
    )
    edge_radius: float = field(
        default=0.5,
        metadata={"label": "Edge Fillet Radius", "min": 0.0, "max": 1.0, "step": 0.05, "unit": "mm", "group": "Profile"},
    )

    # --- Segmentation ---
    segment_length: float = field(
        default=230.0,
        metadata={"label": "Segment Length", "min": 50.0, "max": 240.0, "step": 1.0, "unit": "mm", "group": "Layout", "cli": "--segment-length"},
    )
    segment_count: int = field(
        default=5,
        metadata={"label": "Segment Count", "min": 0, "max": 20, "step": 1, "unit": "", "group": "Layout", "cli": "--segments"},
    )
    cap_length: float = field(
        default=60.0,
        metadata={"label": "End Cap Length", "min": 30.0, "max": 150.0, "step": 1.0, "unit": "mm", "group": "Layout", "cli": "--cap-length"},
    )
    cap_taper_length: float = field(
        default=18.0,
        metadata={"label": "Cap Taper Length", "min": 5.0, "max": 60.0, "step": 0.5, "unit": "mm", "group": "Layout"},
    )
    cap_corner_radius: float = field(
        default=6.0,
        metadata={"label": "Cap Tip Corner Radius", "min": 0.0, "max": 20.0, "step": 0.5, "unit": "mm", "group": "Layout"},
    )

    # --- Central filleted dovetail joint ---
    tab_neck_width: float = field(
        default=20.0,
        metadata={"label": "Dovetail Neck Width", "min": 10.0, "max": 30.0, "step": 0.5, "unit": "mm", "group": "Joint"},
    )
    tab_head_width: float = field(
        default=25.0,
        metadata={"label": "Dovetail Head Width", "min": 12.0, "max": 36.0, "step": 0.5, "unit": "mm", "group": "Joint"},
    )
    tab_reach: float = field(
        default=9.0,
        metadata={"label": "Dovetail Reach", "min": 4.0, "max": 18.0, "step": 0.5, "unit": "mm", "group": "Joint"},
    )
    tab_fillet_radius: float = field(
        default=1.5,
        metadata={"label": "Dovetail Fillet Radius", "min": 0.0, "max": 3.0, "step": 0.1, "unit": "mm", "group": "Joint"},
    )
    tab_clearance: float = field(
        default=0.2,
        metadata={"label": "Dovetail Clearance (per side)", "min": 0.0, "max": 0.6, "step": 0.05, "unit": "mm", "group": "Joint", "cli": "--tab-clearance"},
    )

    # --- Pinch ribs (segments & end caps) ---
    rib_count: int = field(
        default=2,
        metadata={"label": "Pinch Rib Pairs per Cap", "min": 0, "max": 6, "step": 1, "unit": "", "group": "Strain Relief"},
    )
    segment_rib_count: int = field(
        default=4,
        metadata={"label": "Pinch Rib Pairs per Segment", "min": 0, "max": 12, "step": 1, "unit": "", "group": "Strain Relief"},
    )
    rib_depth: float = field(
        default=0.3,
        metadata={"label": "Rib Depth (per side)", "min": 0.0, "max": 1.0, "step": 0.05, "unit": "mm", "group": "Strain Relief"},
    )
    rib_length: float = field(
        default=2.0,
        metadata={"label": "Rib Length", "min": 0.5, "max": 6.0, "step": 0.1, "unit": "mm", "group": "Strain Relief"},
    )

    # ---------------- Derived properties ----------------
    @property
    def groove_width(self) -> float:
        return self.cable_width + self.groove_clearance_w

    @property
    def groove_height(self) -> float:
        return self.cable_height + self.groove_clearance_h

    @property
    def height(self) -> float:
        return self.groove_height + self.roof_thickness

    @property
    def shoulder_y(self) -> float:
        return self.groove_width / 2.0 + self.shoulder_width

    @property
    def ramp_slope(self) -> float:
        return (self.height - self.edge_height) / (self.total_width / 2.0 - self.shoulder_y)

    @property
    def ramp_angle(self) -> float:
        return math.degrees(math.atan(self.ramp_slope))

    @property
    def dovetail_angle(self) -> float:
        """Per-side flare angle of the dovetail in degrees."""
        return math.degrees(math.atan((self.tab_head_width - self.tab_neck_width) / (2.0 * self.tab_reach)))

    @property
    def socket_reach(self) -> float:
        return self.tab_reach + self.tab_clearance

    @property
    def pinch_width(self) -> float:
        return self.groove_width - 2.0 * self.rib_depth

    @property
    def run_length(self) -> float:
        return 2.0 * self.cap_length + self.segment_count * self.segment_length

    @property
    def segment_print_length(self) -> float:
        return self.segment_length + self.tab_reach

    @property
    def cap_full_length(self) -> float:
        """Full-height portion of an end cap before the lengthwise taper."""
        return self.cap_length - self.cap_taper_length

    @property
    def cap_taper_slope(self) -> float:
        return (self.height - self.edge_height) / self.cap_taper_length

    @property
    def cable_exit_length(self) -> float:
        """Length of the open slot at the cap tip (taper top below groove height)."""
        drop = self.height - self.groove_height
        return max(0.0, self.cap_taper_length - drop / self.cap_taper_slope)


# ====================================================================
# 2D PROFILE HELPERS
# ====================================================================

def _draw_channel_profile(cfg: Config, sk: BuildSketch):
    """Emit the open-bottom channel cross-section (local X = width, local Y = height)."""
    hw = cfg.total_width / 2.0
    gw = cfg.groove_width / 2.0
    gh = cfg.groove_height
    s = cfg.shoulder_y
    h = cfg.height
    e = cfg.edge_height
    # BuildLine created here does not auto-register with the caller's sketch,
    # so its edges are passed explicitly to make_face().
    with BuildLine() as outline:
        Polyline(
            (-hw, 0.0), (-gw, 0.0), (-gw, gh), (gw, gh), (gw, 0.0), (hw, 0.0),
            (hw, e), (s, h), (-s, h), (-hw, e),
            close=True,
        )
    make_face(outline.edges())
    if cfg.crest_radius > 0.0:
        fillet(sk.vertices().filter_by(lambda v: abs(v.Y - h) < 1e-6), radius=cfg.crest_radius)
    if cfg.edge_radius > 0.0:
        fillet(
            sk.vertices().filter_by(lambda v: abs(v.Y - e) < 1e-6 and abs(abs(v.X) - hw) < 1e-6),
            radius=cfg.edge_radius,
        )


def _draw_dovetail_tabs(
    cfg: Config, sk: BuildSketch, x_face: float, direction: float, grow: float, mode: Mode
):
    """Emit a single central filleted dovetail tab/socket centered on Y = 0.

    direction = +1 -> dovetail points toward +X, -1 -> toward -X.
    grow      = outward offset (clearance) for socket cut-outs.
    """
    half_neck = cfg.tab_neck_width / 2.0 + grow
    half_head = cfg.tab_head_width / 2.0 + grow
    x_tip = x_face + direction * (cfg.tab_reach + grow)
    with BuildLine() as dl:
        Polyline(
            (x_face, -half_neck),
            (x_tip, -half_head),
            (x_tip, half_head),
            (x_face, half_neck),
            close=True,
        )
    make_face(dl.edges(), mode=mode)

    if cfg.tab_fillet_radius > 0.0:
        tip_r = cfg.tab_fillet_radius + grow
        root_r = min(cfg.tab_fillet_radius, 1.0) + grow
        fillet(sk.vertices().filter_by(lambda v: abs(v.X - x_tip) < 1e-5), radius=tip_r)
        fillet(
            sk.vertices().filter_by(
                lambda v: abs(v.X - x_face) < 1e-5 and abs(v.Y) < cfg.total_width / 2.0 - 0.5
            ),
            radius=root_r,
        )


def _draw_pinch_ribs(cfg: Config, x0: float, x1: float, count: int):
    """Emit symmetric pinch-rib rectangles inside an active BuildSketch."""
    xs = [x0 + (x1 - x0) * (i + 1) / (count + 1) for i in range(count)]
    yr = cfg.groove_width / 2.0 - cfg.rib_depth / 2.0
    with Locations(*[(x, sy * yr) for x in xs for sy in (1.0, -1.0)]):
        Rectangle(cfg.rib_length, cfg.rib_depth + 0.01)


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def create_segment(cfg: Config) -> Part:
    """Straight channel segment: female sockets at X = 0, male tabs beyond X = L."""
    L = cfg.segment_length
    with BuildPart() as bp:
        # 1. Cross-section prism covering body + male tab reach
        with BuildSketch(Plane.YZ) as sk:
            _draw_channel_profile(cfg, sk)
        extrude(amount=L + cfg.tab_reach)

        # 2. Plan-view footprint (body + male dovetails - female sockets), intersected
        with BuildSketch(Plane.XY) as fp:
            with Locations((L / 2.0, 0.0)):
                Rectangle(L, cfg.total_width)
            _draw_dovetail_tabs(cfg, fp, L, +1.0, 0.0, Mode.ADD)
            _draw_dovetail_tabs(cfg, fp, 0.0, +1.0, cfg.tab_clearance, Mode.SUBTRACT)
        extrude(amount=cfg.height, mode=Mode.INTERSECT)

        # 3. Pinch ribs inside the groove
        if cfg.segment_rib_count > 0 and cfg.rib_depth > 0.0:
            with BuildSketch(Plane.XY):
                _draw_pinch_ribs(cfg, cfg.socket_reach + 3.0, L - 3.0, cfg.segment_rib_count)
            extrude(amount=cfg.groove_height)

    part = bp.part
    part.label = "Segment"
    return part


def create_end_cap(cfg: Config, male: bool) -> Part:
    """Tapered end cap.

    Built in a canonical frame with the joint at X = 0 and the body over
    X in [0, cap_length] (taper at the far end). The male variant is then
    rotated 180 deg about Z so it sits at X in [-cap_length, 0] with its tabs
    pointing toward +X -- i.e. directly in assembly position.
    """
    Lc = cfg.cap_length
    x_start = -cfg.tab_reach if male else 0.0
    with BuildPart() as bp:
        # 1. Cross-section prism
        with BuildSketch(Plane.YZ.offset(x_start)) as sk:
            _draw_channel_profile(cfg, sk)
        extrude(amount=Lc - x_start)

        # 2. Plan-view footprint with rounded tip corners + joint features
        with BuildSketch(Plane.XY) as fp:
            with Locations((Lc / 2.0, 0.0)):
                Rectangle(Lc, cfg.total_width)
            if cfg.cap_corner_radius > 0.0:
                fillet(
                    fp.vertices().filter_by(lambda v: v.X > Lc - 1e-6),
                    radius=min(cfg.cap_corner_radius, cfg.total_width / 2.0 - 0.1),
                )
            if male:
                _draw_dovetail_tabs(cfg, fp, 0.0, -1.0, 0.0, Mode.ADD)
            else:
                _draw_dovetail_tabs(cfg, fp, 0.0, +1.0, cfg.tab_clearance, Mode.SUBTRACT)
        extrude(amount=cfg.height, mode=Mode.INTERSECT)

        # 3. Side-view lengthwise taper (XZ profile extruded across the width)
        with BuildSketch(Plane.XZ) as side:
            with BuildLine():
                Polyline(
                    (x_start - 1.0, 0.0),
                    (Lc, 0.0),
                    (Lc, cfg.edge_height),
                    (cfg.cap_full_length, cfg.height),
                    (x_start - 1.0, cfg.height),
                    close=True,
                )
            make_face()
            if cfg.crest_radius > 0.0:
                fillet(
                    side.vertices().filter_by(
                        lambda v: abs(v.X - cfg.cap_full_length) < 1e-6 and abs(v.Y - cfg.height) < 1e-6
                    ),
                    radius=cfg.crest_radius,
                )
        extrude(amount=cfg.total_width, both=True, mode=Mode.INTERSECT)

        # 4. Pinch ribs inside the groove (full-height zone only)
        if cfg.rib_count > 0 and cfg.rib_depth > 0.0 and cfg.cap_full_length - 3.0 > cfg.socket_reach + 3.0:
            with BuildSketch(Plane.XY):
                _draw_pinch_ribs(cfg, cfg.socket_reach + 3.0, cfg.cap_full_length - 3.0, cfg.rib_count)
            extrude(amount=cfg.groove_height)

    part = bp.part
    if male:
        part = part.rotate(Axis.Z, 180)
        part.label = "EndCapMale"
    else:
        part.label = "EndCapFemale"
    return part


def segment_positions(cfg: Config) -> List[float]:
    return [i * cfg.segment_length for i in range(cfg.segment_count)]


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews.

    Shows a short demo chain: male cap + one segment + female cap.
    """
    seg = create_segment(cfg)
    cap_m = create_end_cap(cfg, male=True)
    cap_f = create_end_cap(cfg, male=False)
    L = cfg.segment_length
    cx = -L / 2.0
    gap = 20.0
    return [
        {
            "name": "end_cap_male",
            "shape": cap_m,
            "color": (0.55, 0.38, 0.22),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (cx, 0.0, 0.0),
            "exploded_offset": (cx - gap, 0.0, 0.0),
        },
        {
            "name": "segment",
            "shape": seg,
            "color": (0.76, 0.58, 0.38),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (cx, 0.0, 0.0),
            "exploded_offset": (cx, 0.0, 0.0),
        },
        {
            "name": "end_cap_female",
            "shape": cap_f,
            "color": (0.55, 0.38, 0.22),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (cx + L, 0.0, 0.0),
            "exploded_offset": (cx + L + gap, 0.0, 0.0),
        },
    ]


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local part coordinates."""
    L = cfg.segment_length
    hw = cfg.total_width / 2.0
    gw = cfg.groove_width / 2.0
    gh = cfg.groove_height
    h = cfg.height
    e = cfg.edge_height
    s = cfg.shoulder_y
    xm = L / 2.0
    Lc = cfg.cap_length
    cr = min(cfg.cap_corner_radius, hw - 0.1)
    tip_r = cfg.tab_fillet_radius

    return {
        "cable_width": {"type": "linear", "part": "segment", "p1": [0.0, -cfg.cable_width / 2.0, 0.0], "p2": [0.0, cfg.cable_width / 2.0, 0.0], "offset": [-10.0, 0.0, 0.0]},
        "cable_height": {"type": "linear", "part": "segment", "p1": [0.0, gw, 0.0], "p2": [0.0, gw, cfg.cable_height], "offset": [-8.0, 0.0, 0.0]},
        "groove_clearance_w": {"type": "linear", "part": "segment", "p1": [0.0, cfg.cable_width / 2.0, 0.0], "p2": [0.0, gw, 0.0], "offset": [-6.0, 6.0, 2.0]},
        "groove_clearance_h": {"type": "linear", "part": "segment", "p1": [0.0, -gw, cfg.cable_height], "p2": [0.0, -gw, gh], "offset": [-6.0, -6.0, 2.0]},
        "roof_thickness": {"type": "linear", "part": "segment", "p1": [xm, 0.0, gh], "p2": [xm, 0.0, h], "offset": [0.0, 12.0, 4.0]},
        "shoulder_width": {"type": "linear", "part": "segment", "p1": [xm, gw, h], "p2": [xm, s, h], "offset": [0.0, 0.0, 6.0]},
        "total_width": {"type": "linear", "part": "segment", "p1": [xm, -hw, h], "p2": [xm, hw, h], "offset": [0.0, 0.0, 10.0]},
        "edge_height": {"type": "linear", "part": "segment", "p1": [xm, hw, 0.0], "p2": [xm, hw, e], "offset": [0.0, 8.0, 3.0]},
        "crest_radius": {"type": "radius", "part": "segment", "center": [xm, s - cfg.crest_radius * 0.2, h - cfg.crest_radius * 0.2], "edge": [xm, s, h], "normal": [1.0, 0.0, 0.0], "offset": [0.0, 6.0, 6.0]},
        "edge_radius": {"type": "radius", "part": "segment", "center": [xm, hw - cfg.edge_radius, e - cfg.edge_radius * 0.2], "edge": [xm, hw, e], "normal": [1.0, 0.0, 0.0], "offset": [0.0, 8.0, 4.0]},
        "segment_length": {"type": "linear", "part": "segment", "p1": [0.0, hw, 0.0], "p2": [L, hw, 0.0], "offset": [0.0, 14.0, 0.0]},
        "segment_count": {"type": "point", "part": "segment", "p1": [xm, 0.0, h], "offset": [0.0, 0.0, 12.0]},
        "cap_length": {"type": "linear", "part": "end_cap_male", "p1": [-Lc, -hw, 0.0], "p2": [0.0, -hw, 0.0], "offset": [0.0, -12.0, 0.0]},
        "cap_taper_length": {"type": "linear", "part": "end_cap_male", "p1": [-Lc, -hw, h], "p2": [-cfg.cap_full_length, -hw, h], "offset": [0.0, -8.0, 5.0]},
        "cap_corner_radius": {"type": "radius", "part": "end_cap_male", "center": [-Lc + cr, hw - cr, e], "edge": [-Lc, hw - cr, e], "normal": [0.0, 0.0, 1.0], "offset": [-8.0, 8.0, 4.0]},
        "tab_neck_width": {"type": "linear", "part": "segment", "p1": [L, -cfg.tab_neck_width / 2.0, h], "p2": [L, cfg.tab_neck_width / 2.0, h], "offset": [-8.0, 0.0, 6.0]},
        "tab_head_width": {"type": "linear", "part": "segment", "p1": [L + cfg.tab_reach, -cfg.tab_head_width / 2.0, h], "p2": [L + cfg.tab_reach, cfg.tab_head_width / 2.0, h], "offset": [8.0, 0.0, 6.0]},
        "tab_reach": {"type": "linear", "part": "segment", "p1": [L, 0.0, h], "p2": [L + cfg.tab_reach, 0.0, h], "offset": [0.0, -16.0, 5.0]},
        "tab_fillet_radius": {"type": "radius", "part": "segment", "center": [L + cfg.tab_reach - tip_r, cfg.tab_head_width / 2.0 - tip_r, h], "edge": [L + cfg.tab_reach, cfg.tab_head_width / 2.0 - tip_r, h], "normal": [0.0, 0.0, 1.0], "offset": [6.0, 8.0, 4.0]},
        "tab_clearance": {"type": "linear", "part": "segment", "p1": [cfg.tab_reach, cfg.tab_head_width / 2.0, h], "p2": [cfg.socket_reach, cfg.tab_head_width / 2.0, h], "offset": [0.0, 8.0, 5.0]},
        "rib_count": {"type": "point", "part": "end_cap_male", "p1": [-cfg.socket_reach - 10.0, gw, gh / 2.0], "offset": [0.0, 12.0, 8.0]},
        "segment_rib_count": {"type": "point", "part": "segment", "p1": [xm, gw, gh / 2.0], "offset": [0.0, 12.0, 8.0]},
        "rib_depth": {"type": "linear", "part": "segment", "p1": [xm, gw - cfg.rib_depth, gh / 2.0], "p2": [xm, gw, gh / 2.0], "offset": [0.0, 8.0, 6.0]},
        "rib_length": {"type": "linear", "part": "segment", "p1": [L / 3.0 - cfg.rib_length / 2.0, gw, gh / 2.0], "p2": [L / 3.0 + cfg.rib_length / 2.0, gw, gh / 2.0], "offset": [0.0, 8.0, 6.0]},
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
            "min_x": round(bbox.min.X, 2) + 0.0,
            "max_x": round(bbox.max.X, 2) + 0.0,
            "min_z": round(bbox.min.Z, 4) + 0.0,
            "max_z": round(bbox.max.Z, 2),
        },
        "volume_mm3": round(vol, 1),
        "solids": len(solid.solids()),
        "valid": bool(solid.is_valid),
        "bed_flat": bed_flat,
        "top_planar": top_planar,
        "top_normal": top_normal,
    }


def derived_metrics(cfg: Config) -> Dict[str, Any]:
    return {
        "groove_width": round(cfg.groove_width, 3),
        "groove_height": round(cfg.groove_height, 3),
        "height": round(cfg.height, 3),
        "ramp_angle_deg": round(cfg.ramp_angle, 2),
        "tab_reach": round(cfg.tab_reach, 3),
        "dovetail_angle_deg": round(cfg.dovetail_angle, 2),
        "pinch_width": round(cfg.pinch_width, 3),
        "run_length": round(cfg.run_length, 2),
        "segment_print_length": round(cfg.segment_print_length, 2),
        "segment_fits_bed": cfg.segment_print_length <= BED_X and cfg.total_width <= BED_Y,
        "cable_exit_length": round(cfg.cable_exit_length, 2),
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
        print(f"  • X Range         : {b['min_x']} .. {b['max_x']} mm")
        bed_status = "✔ OK (flat on bed)" if m["bed_flat"] else "⚠ WARNING: Not flat on print bed"
        print(f"  • Print Bed (Z_min): {b['min_z']} mm -> {bed_status}")
        if m["top_normal"]:
            top_status = "✔ OK (horizontal, parallel to bed)" if m["top_planar"] else "⚠ Tilted / non-planar"
            print(f"  • Top Face (Z_max) : {b['max_z']} mm, Normal={m['top_normal']} -> {top_status}")
        print(f"  • Solids / Valid  : {m['solids']} / {m['valid']}")
        print(f"  • Volume          : {m['volume_mm3'] / 1000.0:.2f} cm³")
        print()

    d = derived_metrics(cfg)
    ok = lambda f: "✔" if f else "⚠"
    print("[FIT & FDM PRINTABILITY]")
    print(f"  • Groove           : {d['groove_width']:.2f} x {d['groove_height']:.2f} mm (cable {cfg.cable_width} x {cfg.cable_height})")
    print(f"  • Profile          : {cfg.total_width:.1f} mm wide x {d['height']:.2f} mm high, ramp {d['ramp_angle_deg']:.1f}°")
    print(f"  • Pinch Ribs       : groove narrowed to {d['pinch_width']:.2f} mm ({cfg.segment_rib_count} seg / {cfg.rib_count} cap pairs)")
    print(f"  • Dovetail Tabs    : reach {d['tab_reach']:.2f} mm, angle {d['dovetail_angle_deg']:.1f}°/side, clearance {cfg.tab_clearance:.2f} mm/side")
    print(f"  • Run Length       : {d['run_length']:.1f} mm (2 x {cfg.cap_length} cap + {cfg.segment_count} x {cfg.segment_length} seg)")
    print(f"  • Segment on Bed   : {d['segment_print_length']:.1f} x {cfg.total_width:.1f} mm vs {BED_X:.0f} x {BED_Y:.0f} -> {ok(d['segment_fits_bed'])}")
    print(f"  • Cable Exit Slot  : {d['cable_exit_length']:.1f} mm open at each cap tip")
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
    """
    Render views according to the selected mode:
      - 'all' : Quad-View collage + 4 individual views
      - 'quad': Only the 2x2 Quad-View collage (compact)
      - 'iso' : Only the 3D isometric view
      - 'none': No renderings
    """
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

PART_COLORS = {
    "segment": "[0.76, 0.58, 0.38]",
    "end_cap_male": "[0.55, 0.38, 0.22]",
    "end_cap_female": "[0.55, 0.38, 0.22]",
}


def _export_part(name: str, part: Part, b_dir: Path, fast: bool) -> Path:
    stl_path = b_dir / f"{name}.stl"
    export_stl(part, str(stl_path))
    print(f"  ✓ STL : {stl_path}")
    if not fast:
        step_path = b_dir / f"{name}.step"
        export_step(part, str(step_path))
        print(f"  ✓ STEP: {step_path}")
    return stl_path


def main():
    parser = argparse.ArgumentParser(description="Floor Cable Channel Generator (build123d)")
    parser.add_argument(
        "--part",
        choices=["all", "segment", "end_cap_male", "end_cap_female", "assembly"],
        default="all",
        help="Build only a specific part (default: all)",
    )
    parser.add_argument("--fast", "--no-step", dest="fast", action="store_true",
                        help="Fast iteration: skip STEP export (STL & previews only)")
    parser.add_argument("--views", choices=["all", "quad", "iso", "none"], default="all",
                        help="Rendering mode: 'all' (Quad + single views), 'quad' (4-in-1 only), 'iso', 'none'")
    parser.add_argument("--json", action="store_true", help="Write structured metrics to build/metrics.json (always on)")
    parser.add_argument("--build-dir", default="build", help="Output directory for CAD artifacts")
    parser.add_argument("--preview-dir", default="preview", help="Output directory for preview images")

    # Geometry parameter overrides
    parser.add_argument("--cable-width", type=float, default=None, help="Cable width in mm (default 5.0)")
    parser.add_argument("--cable-height", type=float, default=None, help="Cable height in mm (default 2.5)")
    parser.add_argument("--roof", type=float, default=None, help="Roof thickness over groove in mm (default 1.6)")
    parser.add_argument("--width", type=float, default=None, help="Total channel width in mm (default 45)")
    parser.add_argument("--segment-length", type=float, default=None, help="Segment body length in mm (default 230)")
    parser.add_argument("--segments", type=int, default=None, help="Number of segments (default 5)")
    parser.add_argument("--cap-length", type=float, default=None, help="End cap length in mm (default 60)")
    parser.add_argument("--tab-clearance", type=float, default=None, help="Dovetail clearance per side in mm (default 0.2)")

    args = parser.parse_args()

    cfg = Config()
    overrides = {
        "cable_width": args.cable_width,
        "cable_height": args.cable_height,
        "roof_thickness": args.roof,
        "total_width": args.width,
        "segment_length": args.segment_length,
        "segment_count": args.segments,
        "cap_length": args.cap_length,
        "tab_clearance": args.tab_clearance,
    }
    for key, val in overrides.items():
        if val is not None:
            setattr(cfg, key, val)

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
    parts: Dict[str, Part] = {}
    builders = {
        "segment": lambda: create_segment(cfg),
        "end_cap_male": lambda: create_end_cap(cfg, male=True),
        "end_cap_female": lambda: create_end_cap(cfg, male=False),
    }

    for idx, (name, builder) in enumerate(builders.items(), start=1):
        if args.part not in ("all", name, "assembly"):
            continue
        print(f"\n[{idx}/4] Building {name}...")
        part = builder()
        parts[name] = part
        stl_path = _export_part(name, part, b_dir, args.fast)
        metrics_list.append(analyze_part_geometry(name, part))
        if args.part in ("all", name):
            csg = f'color({PART_COLORS[name]}) import("{stl_path.resolve()}");'
            render_all_views_for_model(name, csg, p_dir, mode=args.views)

    if args.part in ("all", "assembly") and len(parts) == 3:
        print("\n[4/4] Building assembly & exploded views...")
        L = cfg.segment_length
        x_female = cfg.segment_count * L
        if not args.fast:
            children = [parts["end_cap_male"]]
            for x in segment_positions(cfg):
                children.append(copy.copy(parts["segment"]).move(Location((x, 0, 0))))
            children.append(copy.copy(parts["end_cap_female"]).move(Location((x_female, 0, 0))))
            assembly = Compound(children, label="Assembly_FloorCableChannel")
            step_assy = b_dir / "assembly.step"
            export_step(assembly, str(step_assy))
            print(f"  ✓ STEP (Assembly): {step_assy}")

        def stl(n: str) -> str:
            return str((b_dir / f"{n}.stl").resolve())

        def chain_csg(gap: float) -> str:
            lines = [f'color({PART_COLORS["end_cap_male"]}) translate([{-gap}, 0, 0]) import("{stl("end_cap_male")}");']
            for i, x in enumerate(segment_positions(cfg)):
                lines.append(f'color({PART_COLORS["segment"]}) translate([{x + i * gap}, 0, 0]) import("{stl("segment")}");')
            xf = x_female + cfg.segment_count * gap
            lines.append(f'color({PART_COLORS["end_cap_female"]}) translate([{xf}, 0, 0]) import("{stl("end_cap_female")}");')
            return "\n".join(lines)

        render_all_views_for_model("assembly", chain_csg(0.0), p_dir, mode=args.views)

        if args.views != "none" and shutil.which("openscad"):
            # Exploded demo chain: male cap + one segment + female cap
            gap = 20.0
            demo = f'''
            color({PART_COLORS["end_cap_male"]}) translate([{-gap}, 0, 0]) import("{stl("end_cap_male")}");
            color({PART_COLORS["segment"]}) import("{stl("segment")}");
            color({PART_COLORS["end_cap_female"]}) translate([{L + gap}, 0, 0]) import("{stl("end_cap_female")}");
            '''
            p_exploded = p_dir / "exploded.png"
            render_single_view(demo, p_exploded, camera="0,0,0,55,0,25,500", projection="p")
            print(f"  ✓ Exploded view: {p_exploded}")

            # Underside detail of the female cap (groove, pinch ribs, tape pockets)
            p_under = p_dir / "underside.png"
            csg_under = f'mirror([0, 0, 1]) color({PART_COLORS["end_cap_female"]}) import("{stl("end_cap_female")}");'
            render_single_view(csg_under, p_under, camera="0,0,0,50,0,30,150", projection="p")
            print(f"  ✓ Underside view: {p_under}")

    print_metrics_report(metrics_list, cfg)

    json_path = b_dir / "metrics.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {"config": asdict(cfg), "derived": derived_metrics(cfg), "parts": metrics_list},
            f,
            indent=2,
        )
    print(f"✔ Structured metrics saved to '{json_path}'")

    print("\n" + "=" * 65)
    print("✔ Build completed successfully!")
    print("=" * 65)


if __name__ == "__main__":
    main()
