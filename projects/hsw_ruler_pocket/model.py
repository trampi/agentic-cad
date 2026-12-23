#!/usr/bin/env python3
"""
Parametric HSW Dual Meter Ruler Pocket (build123d)
100% support-free 2-piece Honeycomb Storage Wall (HSW) compatible slim vertical drop-in pocket:
  - ruler_pocket : Dual-compartment slim pocket with recessed 45 deg blind dovetail slot
  - hsw_plug     : RostaP-spec compliant snap-fit HSW hex plug on a 45 deg dovetail slider
  - assembly     : Mated assembly STEP for Autodesk Fusion
"""

import argparse
import copy
import json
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
    # Ruler dimensions (mm)
    ruler1_width: float = field(
        default=35.0,
        metadata={"label": "Ruler 1 Width", "min": 15.0, "max": 60.0, "step": 0.5, "unit": "mm", "group": "Rulers", "cli": "--r1-w"},
    )
    ruler1_depth: float = field(
        default=17.0,
        metadata={"label": "Ruler 1 Depth", "min": 8.0, "max": 40.0, "step": 0.5, "unit": "mm", "group": "Rulers", "cli": "--r1-d"},
    )
    ruler2_width: float = field(
        default=25.0,
        metadata={"label": "Ruler 2 Width", "min": 15.0, "max": 60.0, "step": 0.5, "unit": "mm", "group": "Rulers", "cli": "--r2-w"},
    )
    ruler2_depth: float = field(
        default=13.0,
        metadata={"label": "Ruler 2 Depth", "min": 8.0, "max": 40.0, "step": 0.5, "unit": "mm", "group": "Rulers", "cli": "--r2-d"},
    )

    # Pocket geometry & clearances (mm)
    pocket_clearance: float = field(
        default=1.0,
        metadata={"label": "Pocket Clearance", "min": 0.4, "max": 3.0, "step": 0.1, "unit": "mm", "group": "Pocket", "cli": "--clearance"},
    )
    pocket_height: float = field(
        default=65.0,
        metadata={"label": "Pocket Height", "min": 45.0, "max": 120.0, "step": 1.0, "unit": "mm", "group": "Pocket", "cli": "--height"},
    )
    wall_thickness: float = field(
        default=2.4,
        metadata={"label": "Wall Thickness", "min": 1.6, "max": 5.0, "step": 0.2, "unit": "mm", "group": "Pocket", "cli": "--wall-t"},
    )
    back_wall_thickness: float = field(
        default=5.8,
        metadata={"label": "Back Wall Thickness", "min": 4.8, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Pocket"},
    )
    divider_thickness: float = field(
        default=2.0,
        metadata={"label": "Divider Thickness", "min": 1.2, "max": 5.0, "step": 0.2, "unit": "mm", "group": "Pocket", "cli": "--div-t"},
    )
    floor_thickness: float = field(
        default=3.0,
        metadata={"label": "Floor Thickness", "min": 2.0, "max": 6.0, "step": 0.5, "unit": "mm", "group": "Pocket", "cli": "--floor-t"},
    )
    corner_radius: float = field(
        default=2.0,
        metadata={"label": "Outer Corner Radius", "min": 0.0, "max": 5.0, "step": 0.5, "unit": "mm", "group": "Pocket", "cli": "--corner-r"},
    )

    # Dovetail coupling parameters (mm)
    dovetail_neck_width: float = field(
        default=20.2,
        metadata={"label": "Dovetail Neck Width", "min": 19.8, "max": 28.0, "step": 0.2, "unit": "mm", "group": "Dovetail"},
    )
    dovetail_depth: float = field(
        default=3.5,
        metadata={"label": "Dovetail Depth", "min": 2.5, "max": 5.0, "step": 0.5, "unit": "mm", "group": "Dovetail"},
    )
    dovetail_height: float = field(
        default=25.0,
        metadata={"label": "Dovetail Height", "min": 23.0, "max": 35.0, "step": 1.0, "unit": "mm", "group": "Dovetail"},
    )
    dovetail_clearance: float = field(
        default=0.30,
        metadata={"label": "Dovetail Clearance", "min": 0.15, "max": 0.50, "step": 0.05, "unit": "mm", "group": "Dovetail", "cli": "--dovetail-clearance"},
    )

    # RostaP HSW compliant snap-fit plug parameters (mm)
    hsw_cell_size: float = field(
        default=20.0,
        metadata={"label": "HSW Cell Size", "min": 18.0, "max": 22.0, "step": 0.5, "unit": "mm", "group": "HSW Mount"},
    )
    plug_clearance: float = field(
        default=0.15,
        metadata={"label": "Plug Clearance", "min": 0.05, "max": 0.40, "step": 0.05, "unit": "mm", "group": "HSW Mount", "cli": "--plug-clearance"},
    )
    plug_depth: float = field(
        default=7.5,
        metadata={"label": "Plug Depth", "min": 6.0, "max": 12.0, "step": 0.5, "unit": "mm", "group": "HSW Mount"},
    )
    plug_snap_protrusion: float = field(
        default=0.525,
        metadata={"label": "Snap Detent Height", "min": 0.20, "max": 0.80, "step": 0.025, "unit": "mm", "group": "HSW Mount"},
    )
    plug_center_z: float = field(
        default=42.0,
        metadata={"label": "Plug Center Z", "min": 20.0, "max": 100.0, "step": 1.0, "unit": "mm", "group": "HSW Mount", "cli": "--plug-z"},
    )
    double_insert_pitch: float = field(
        default=23.6,
        metadata={"label": "Double Insert Pitch", "min": 22.0, "max": 26.0, "step": 0.1, "unit": "mm", "group": "HSW Mount"},
    )
    double_insert_flange_thickness: float = field(
        default=2.5,
        metadata={"label": "Double Insert Flange", "min": 1.5, "max": 4.0, "step": 0.5, "unit": "mm", "group": "HSW Mount"},
    )

    @property
    def slot1_width(self) -> float:
        """Inner X width of Ruler 1 compartment."""
        return self.ruler1_width + self.pocket_clearance

    @property
    def slot2_width(self) -> float:
        """Inner X width of Ruler 2 compartment."""
        return self.ruler2_width + self.pocket_clearance

    @property
    def slot_depth(self) -> float:
        """Shared inner Y depth for flush slim front across both compartments."""
        return max(self.ruler1_depth, self.ruler2_depth) + self.pocket_clearance

    @property
    def total_width(self) -> float:
        """Overall X width of the pocket."""
        return 2.0 * self.wall_thickness + self.slot1_width + self.divider_thickness + self.slot2_width

    @property
    def pocket_outer_depth(self) -> float:
        """Outer Y depth of the pocket body (back wall + slot + front wall)."""
        return self.back_wall_thickness + self.slot_depth + self.wall_thickness

    @property
    def slot1_center_x(self) -> float:
        """X center of Ruler 1 compartment (left)."""
        return -self.total_width / 2.0 + self.wall_thickness + self.slot1_width / 2.0

    @property
    def slot2_center_x(self) -> float:
        """X center of Ruler 2 compartment (right)."""
        return self.total_width / 2.0 - self.wall_thickness - self.slot2_width / 2.0

    @property
    def slot_center_y(self) -> float:
        """Y center of both ruler compartments."""
        return self.back_wall_thickness + self.slot_depth / 2.0

    @property
    def dovetail_base_width(self) -> float:
        """Wider base width of the 45 deg dovetail slider (on bed for hsw_plug)."""
        return self.dovetail_neck_width + 2.0 * self.dovetail_depth

    @property
    def dovetail_slot_depth(self) -> float:
        """Recessed depth of the dovetail slot in ruler_pocket."""
        return self.dovetail_depth + self.dovetail_clearance

    @property
    def dovetail_stop_z(self) -> float:
        """Z height of the blind dovetail stop inside ruler_pocket."""
        return self.plug_center_z + self.dovetail_height / 2.0

    @property
    def plug_apothem(self) -> float:
        """Hex plug barrel apothem (half of flat-to-flat width)."""
        return self.hsw_cell_size / 2.0 - self.plug_clearance

    @property
    def plug_snap_peak_apothem(self) -> float:
        """Peak apothem across opposing HSW snap detent bumps."""
        return self.plug_apothem + self.plug_snap_protrusion

    @property
    def plug_total_height(self) -> float:
        """Total Z height of hsw_plug in print orientation (dovetail + HSW barrel)."""
        return self.dovetail_depth + self.plug_depth


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def _create_hsw_snap_barrel(cfg: Config) -> Part:
    """
    Create the RostaP-spec compliant snap-fit HSW flat-top hex barrel.
    Built in local coordinates with base at Z=0 and tip at Z=cfg.plug_depth.
    Matches insert-empty.step: 19.70 mm flat-to-flat barrel (flat-top along Y/Z),
    0.20x0.40 mm tip bevel, 6x 8.00 mm compliant spring beams (0.80 mm wall + 0.80 mm air gap
    + 1.00 mm relief slot), and 6x 2.00 mm wide outward snap detents peaking at 20.75 mm flat-to-flat.
    """
    L = cfg.plug_depth
    a = cfg.plug_apothem
    tip_bevel_z = 0.40
    tip_bevel_r = 0.20
    beam_len = 2.50
    slot_end = 3.50
    beam_w = 8.00
    wall_t = 0.80
    gap_t = 0.80
    bump_w = 2.00

    with BuildPart() as plug_bp:
        # 1. Main flat-top hex barrel (Z=0 -> L - 0.40) + tapered lead-in tip (Z=L - 0.40 -> L)
        with BuildSketch(Plane.XY):
            RegularPolygon(radius=a, side_count=6, major_radius=False, rotation=0)
        extrude(amount=L - tip_bevel_z)

        with BuildSketch(Plane.XY.offset(L - tip_bevel_z)):
            RegularPolygon(radius=a, side_count=6, major_radius=False, rotation=0)
        with BuildSketch(Plane.XY.offset(L)):
            RegularPolygon(radius=a - tip_bevel_r, side_count=6, major_radius=False, rotation=0)
        loft()

        # 2. Subtract 6x internal flex air gaps behind the 0.80 mm spring beams (d = 0..3.50 mm from tip)
        gap_r_center = a - wall_t - gap_t / 2.0
        with BuildSketch(Plane.XY.offset(L - slot_end)):
            with PolarLocations(0.0, 6, start_angle=30.0):
                with Locations((gap_r_center, 0.0)):
                    Rectangle(gap_t, beam_w)
        extrude(amount=slot_end, mode=Mode.SUBTRACT)

        # 3. Subtract 6x 1.00 mm relief slots separating the flex beams from the main barrel (d = 2.50..3.50 mm)
        slot_r_inner = a - wall_t - gap_t
        slot_r_outer = a + 0.50
        slot_r_w = slot_r_outer - slot_r_inner
        slot_r_center = (slot_r_inner + slot_r_outer) / 2.0
        with BuildSketch(Plane.XY.offset(L - slot_end)):
            with PolarLocations(0.0, 6, start_angle=30.0):
                with Locations((slot_r_center, 0.0)):
                    Rectangle(slot_r_w, beam_w)
        extrude(amount=slot_end - beam_len, mode=Mode.SUBTRACT)

        # 4. Add 6x outward snap detent bumps (2.00 mm wide, centered on each of the 6 flex beams)
        if cfg.plug_snap_protrusion > 0.0:
            p_peak = cfg.plug_snap_peak_apothem
            p_ramp = a + cfg.plug_snap_protrusion * (0.43 / 0.525)
            p_back = a + cfg.plug_snap_protrusion * (0.148 / 0.525)
            r_in = a - wall_t * 0.5

            with BuildPart() as bump_bp:
                with BuildSketch(Plane.XZ):
                    with BuildLine():
                        Polyline(
                            (r_in, L),
                            (a - tip_bevel_r, L),
                            (p_ramp, L - 1.26),
                        )
                        ThreePointArc(
                            (p_ramp, L - 1.26),
                            (p_peak, L - 1.80),
                            (p_back, L - 2.394),
                        )
                        Polyline(
                            (p_back, L - 2.394),
                            (a, L - beam_len),
                            (r_in, L - beam_len),
                            (r_in, L),
                        )
                    make_face()
                extrude(amount=bump_w / 2.0, both=True)

            bump_solid = bump_bp.part
            for i in range(6):
                insert(bump_solid.moved(Location((0.0, 0.0, 0.0), (0.0, 0.0, 30.0 + i * 60.0))))

    return plug_bp.part


def create_hsw_plug(cfg: Config) -> Part:
    """
    Create the standalone support-free single HSW snap-fit plug with integrated 45 deg dovetail base.
    Print orientation: dovetail base flat on Z=0, HSW compliant hex barrel extruding +Z.
    """
    with BuildPart() as part_bp:
        # 1. 45 deg dovetail slider base (wider at Z=0, narrower at Z=dovetail_depth -> 0 deg overhang)
        with BuildSketch(Plane.XY):
            Rectangle(cfg.dovetail_base_width, cfg.dovetail_height)
        with BuildSketch(Plane.XY.offset(cfg.dovetail_depth)):
            Rectangle(cfg.dovetail_neck_width, cfg.dovetail_height)
        loft()

        # 2. Single RostaP compliant snap-fit hex barrel on top
        barrel = _create_hsw_snap_barrel(cfg)
        insert(barrel.moved(Location((0.0, 0.0, cfg.dovetail_depth))))

    part = part_bp.part
    part.label = "HSW_Plug"
    return part


def create_hsw_single_insert(cfg: Config) -> Part:
    """
    Create the standalone single flat-top HSW insert with a solid hexagon center and no dovetails.
    Based on insert-empty.step: 22.50 mm flat-to-flat flange (2.5 mm thick) + 7.5 mm snap barrel.
    Print orientation: 2.5 mm flange flat on Z=0, compliant hex barrel extruding +Z.
    """
    flange_apothem = 11.25
    flange_t = cfg.double_insert_flange_thickness

    with BuildPart() as part_bp:
        with BuildSketch(Plane.XY):
            RegularPolygon(radius=flange_apothem, side_count=6, major_radius=False, rotation=0)
        extrude(amount=flange_t)

        barrel = _create_hsw_snap_barrel(cfg)
        insert(barrel.moved(Location((0.0, 0.0, flange_t))))

    part = part_bp.part
    part.label = "HSW_SingleInsert"
    return part


def create_hsw_double_insert(cfg: Config) -> Part:
    """
    Create the standalone double flat-top HSW insert with solid hexagon centers and no dovetails.
    Print orientation: 2.5 mm connecting flange flat on Z=0, two compliant hex barrels extruding +Z.
    """
    flange_apothem = 11.25
    flange_flat_w = flange_apothem * 2.0 * 0.57735026919  # 22.50 * tan(30 deg) = 12.990 mm
    flange_t = cfg.double_insert_flange_thickness
    half_pitch = cfg.double_insert_pitch / 2.0

    with BuildPart() as part_bp:
        # 1. Connecting dual-hex flange (Z=0 -> flange_t)
        with BuildSketch(Plane.XY):
            with Locations((0.0, -half_pitch), (0.0, half_pitch)):
                RegularPolygon(radius=flange_apothem, side_count=6, major_radius=False, rotation=0)
            Rectangle(flange_flat_w, cfg.double_insert_pitch - 2.0 * flange_apothem + 2.0)
        extrude(amount=flange_t)

        # 2. Two solid-core RostaP compliant snap-fit hex barrels (Z=flange_t -> flange_t + plug_depth)
        barrel = _create_hsw_snap_barrel(cfg)
        for y_off in (-half_pitch, half_pitch):
            insert(copy.copy(barrel).moved(Location((0.0, y_off, flange_t))))

    part = part_bp.part
    part.label = "HSW_DoubleInsert"
    return part


def create_ruler_pocket(cfg: Config) -> Part:
    """
    Create the support-free dual-compartment slim meter ruler pocket with recessed 45 deg dovetail slot.
    Print orientation: flat pocket floor on Z=0, vertical walls extruding +Z, 45 deg dovetail roof stop.
    """
    r_eff = min(cfg.corner_radius, min(cfg.total_width, cfg.pocket_outer_depth) / 2.0 - 0.1)
    y_outer_center = cfg.pocket_outer_depth / 2.0

    with BuildPart() as part_bp:
        # 1. Outer pocket body (rear wall face at Y=0, extending to +Y)
        with BuildSketch(Plane.XY):
            with Locations((0.0, y_outer_center)):
                if r_eff > 0.0:
                    RectangleRounded(cfg.total_width, cfg.pocket_outer_depth, r_eff)
                else:
                    Rectangle(cfg.total_width, cfg.pocket_outer_depth)
        extrude(amount=cfg.pocket_height)

        # 2. Subtract the two vertical ruler compartments above the floor
        cavity_height = cfg.pocket_height - cfg.floor_thickness
        inner_r = min(0.4, cfg.pocket_clearance * 0.4)
        with BuildSketch(Plane.XY.offset(cfg.floor_thickness)):
            with Locations((cfg.slot1_center_x, cfg.slot_center_y)):
                if inner_r > 0.0:
                    RectangleRounded(cfg.slot1_width, cfg.slot_depth, inner_r)
                else:
                    Rectangle(cfg.slot1_width, cfg.slot_depth)
            with Locations((cfg.slot2_center_x, cfg.slot_center_y)):
                if inner_r > 0.0:
                    RectangleRounded(cfg.slot2_width, cfg.slot_depth, inner_r)
                else:
                    Rectangle(cfg.slot2_width, cfg.slot_depth)
        extrude(amount=cavity_height, mode=Mode.SUBTRACT)

        # 3. Subtract bottom-entry 45 deg blind dovetail slot in rear wall (Y=0 -> +slot_d)
        slot_d = cfg.dovetail_slot_depth
        half_neck = cfg.dovetail_neck_width / 2.0 + cfg.dovetail_clearance
        half_base = half_neck + slot_d

        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(
                    (-half_neck, 0.0),
                    (half_neck, 0.0),
                    (half_base, slot_d),
                    (-half_base, slot_d),
                    close=True,
                )
            make_face()
        extrude(amount=cfg.dovetail_stop_z, mode=Mode.SUBTRACT)

        # 4. 45 deg self-supporting roof taper at the blind top of the dovetail slot
        roof_tip_d = 0.05
        roof_z_top = cfg.dovetail_stop_z + (slot_d - roof_tip_d)
        with BuildSketch(Plane.XY.offset(cfg.dovetail_stop_z)):
            with BuildLine():
                Polyline(
                    (-half_neck, 0.0),
                    (half_neck, 0.0),
                    (half_base, slot_d),
                    (-half_base, slot_d),
                    close=True,
                )
            make_face()
        with BuildSketch(Plane.XY.offset(roof_z_top)):
            with BuildLine():
                Polyline(
                    (-half_neck, 0.0),
                    (half_neck, 0.0),
                    (half_neck + roof_tip_d, roof_tip_d),
                    (-(half_neck + roof_tip_d), roof_tip_d),
                    close=True,
                )
            make_face()
        loft(mode=Mode.SUBTRACT)

    part = part_bp.part
    part.label = "HSW_RulerPocket"
    return part


def create_assembly(pocket: Part, plug: Part, cfg: Config) -> Compound:
    """Assemble ruler_pocket and hsw_plug in mated wall-mounted configuration (shallow copies)."""
    pocket_mated = copy.copy(pocket)
    plug_mated = copy.copy(plug).move(
        Location((0.0, cfg.dovetail_depth, cfg.plug_center_z), (90.0, 0.0, 0.0))
    )
    return Compound(label="Assembly_HSW_RulerPocket", children=[pocket_mated, plug_mated])


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    pocket = create_ruler_pocket(cfg)
    plug = create_hsw_plug(cfg)
    single_insert = create_hsw_single_insert(cfg)
    double_insert = create_hsw_double_insert(cfg)
    plug_mated = copy.copy(plug).move(
        Location((0.0, cfg.dovetail_depth, cfg.plug_center_z), (90.0, 0.0, 0.0))
    )
    p_bb = pocket.bounding_box()
    dx = -(p_bb.min.X + p_bb.size.X / 2.0)
    dy = -(p_bb.min.Y + p_bb.size.Y / 2.0)
    return [
        {
            "name": "ruler_pocket",
            "shape": pocket,
            "color": (0.20, 0.50, 0.72),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx, dy, 0.0),
            "exploded_offset": (dx, dy + 12.0, 18.0),
        },
        {
            "name": "hsw_plug",
            "shape": plug,
            "assembly_shape": plug_mated,
            "color": (0.85, 0.45, 0.20),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx, dy, 0.0),
            "exploded_offset": (dx, dy, -28.0),
        },
        {
            "name": "hsw_single_insert",
            "shape": single_insert,
            "color": (0.45, 0.60, 0.75),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx + 55.0, dy - 40.0, 0.0),
            "exploded_offset": (dx + 55.0, dy - 40.0, 0.0),
        },
        {
            "name": "hsw_double_insert",
            "shape": double_insert,
            "color": (0.35, 0.65, 0.45),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx + 55.0, dy, 0.0),
            "exploded_offset": (dx + 55.0, dy, 0.0),
        },
    ]


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local assembly part coordinates."""
    tw = cfg.total_width
    hw = tw / 2.0
    od = cfg.pocket_outer_depth
    ph = cfg.pocket_height
    wt = cfg.wall_thickness
    bwt = cfg.back_wall_thickness
    dt = cfg.divider_thickness
    ft = cfg.floor_thickness
    r_eff = min(cfg.corner_radius, min(tw, od) / 2.0 - 0.1)
    s1_x0 = -hw + wt
    s1_x1 = s1_x0 + cfg.slot1_width
    s2_x0 = s1_x1 + dt
    s2_x1 = s2_x0 + cfg.slot2_width
    sy0 = bwt
    sy1 = bwt + cfg.slot_depth
    pz = cfg.plug_center_z
    dv_d = cfg.dovetail_depth
    dv_h = cfg.dovetail_height
    dv_nw = cfg.dovetail_neck_width
    plug_a = cfg.plug_apothem
    half_pitch = cfg.double_insert_pitch / 2.0

    return {
        "ruler1_width": {"type": "linear", "part": "ruler_pocket", "p1": [s1_x0, cfg.slot_center_y, ph], "p2": [s1_x0 + cfg.ruler1_width, cfg.slot_center_y, ph], "offset": [0.0, 0.0, 7.0]},
        "ruler1_depth": {"type": "linear", "part": "ruler_pocket", "p1": [cfg.slot1_center_x, sy0, ph], "p2": [cfg.slot1_center_x, sy0 + cfg.ruler1_depth, ph], "offset": [0.0, 0.0, 12.0]},
        "ruler2_width": {"type": "linear", "part": "ruler_pocket", "p1": [s2_x0, cfg.slot_center_y, ph], "p2": [s2_x0 + cfg.ruler2_width, cfg.slot_center_y, ph], "offset": [0.0, 0.0, 7.0]},
        "ruler2_depth": {"type": "linear", "part": "ruler_pocket", "p1": [cfg.slot2_center_x, sy0, ph], "p2": [cfg.slot2_center_x, sy0 + cfg.ruler2_depth, ph], "offset": [0.0, 0.0, 12.0]},
        "pocket_clearance": {"type": "linear", "part": "ruler_pocket", "p1": [s1_x0 + cfg.ruler1_width, cfg.slot_center_y, ph], "p2": [s1_x1, cfg.slot_center_y, ph], "offset": [0.0, 7.0, 6.0]},
        "pocket_height": {"type": "linear", "part": "ruler_pocket", "p1": [hw, od, 0.0], "p2": [hw, od, ph], "offset": [10.0, 0.0, 0.0]},
        "wall_thickness": {"type": "linear", "part": "ruler_pocket", "p1": [s2_x1, cfg.slot_center_y, ph], "p2": [hw, cfg.slot_center_y, ph], "offset": [8.0, 0.0, 6.0]},
        "back_wall_thickness": {"type": "linear", "part": "ruler_pocket", "p1": [hw, 0.0, ph], "p2": [hw, bwt, ph], "offset": [8.0, 0.0, 6.0]},
        "divider_thickness": {"type": "linear", "part": "ruler_pocket", "p1": [s1_x1, cfg.slot_center_y, ph], "p2": [s2_x0, cfg.slot_center_y, ph], "offset": [0.0, 9.0, 6.0]},
        "floor_thickness": {"type": "linear", "part": "ruler_pocket", "p1": [hw, od / 2.0, 0.0], "p2": [hw, od / 2.0, ft], "offset": [10.0, 0.0, 0.0]},
        "corner_radius": {"type": "radius", "part": "ruler_pocket", "center": [hw - r_eff, od - r_eff, ph], "edge": [hw, od - r_eff, ph], "normal": [0.0, 0.0, 1.0], "offset": [7.0, 7.0, 4.0]},
        "dovetail_neck_width": {"type": "linear", "part": "ruler_pocket", "p1": [-dv_nw / 2.0, 0.0, pz], "p2": [dv_nw / 2.0, 0.0, pz], "offset": [0.0, -10.0, 0.0]},
        "dovetail_depth": {"type": "linear", "part": "ruler_pocket", "p1": [dv_nw / 2.0, 0.0, pz], "p2": [dv_nw / 2.0, dv_d, pz], "offset": [10.0, 0.0, 0.0]},
        "dovetail_height": {"type": "linear", "part": "ruler_pocket", "p1": [cfg.dovetail_base_width / 2.0, 0.0, pz - dv_h / 2.0], "p2": [cfg.dovetail_base_width / 2.0, 0.0, pz + dv_h / 2.0], "offset": [10.0, -6.0, 0.0]},
        "dovetail_clearance": {"type": "linear", "part": "ruler_pocket", "p1": [dv_nw / 2.0, 0.0, pz - dv_h / 2.0], "p2": [dv_nw / 2.0 + cfg.dovetail_clearance, 0.0, pz - dv_h / 2.0], "offset": [7.0, -7.0, 0.0]},
        "hsw_cell_size": {"type": "linear", "part": "hsw_plug", "p1": [-cfg.hsw_cell_size / 2.0, -cfg.plug_depth, pz], "p2": [cfg.hsw_cell_size / 2.0, -cfg.plug_depth, pz], "offset": [0.0, -10.0, 0.0]},
        "plug_clearance": {"type": "linear", "part": "hsw_plug", "p1": [plug_a, -cfg.plug_depth / 2.0, pz], "p2": [cfg.hsw_cell_size / 2.0, -cfg.plug_depth / 2.0, pz], "offset": [8.0, -6.0, 4.0]},
        "plug_depth": {"type": "linear", "part": "hsw_plug", "p1": [plug_a, -cfg.plug_depth, pz], "p2": [plug_a, 0.0, pz], "offset": [10.0, 0.0, 0.0]},
        "plug_snap_protrusion": {"type": "linear", "part": "hsw_plug", "p1": [plug_a, -cfg.plug_depth + 1.8, pz], "p2": [cfg.plug_snap_peak_apothem, -cfg.plug_depth + 1.8, pz], "offset": [8.0, -5.0, 5.0]},
        "plug_center_z": {"type": "linear", "part": "ruler_pocket", "p1": [0.0, 0.0, 0.0], "p2": [0.0, 0.0, pz], "offset": [-hw - 8.0, -6.0, 0.0]},
        "double_insert_pitch": {"type": "linear", "part": "hsw_double_insert", "p1": [0.0, -half_pitch, cfg.double_insert_flange_thickness + cfg.plug_depth], "p2": [0.0, half_pitch, cfg.double_insert_flange_thickness + cfg.plug_depth], "offset": [14.0, 0.0, 4.0]},
        "double_insert_flange_thickness": {"type": "linear", "part": "hsw_double_insert", "p1": [11.25, -half_pitch, 0.0], "p2": [11.25, -half_pitch, cfg.double_insert_flange_thickness], "offset": [8.0, 0.0, 0.0]},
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

    normal_clr = cfg.dovetail_clearance * 0.7071
    print("[FIT, DOVETAIL & HSW COMPATIBILITY]")
    print(f"  • Slot 1 (Left)   : {cfg.slot1_width:.2f} x {cfg.slot_depth:.2f} mm (Ruler: {cfg.ruler1_width:.1f} x {cfg.ruler1_depth:.1f} mm)")
    print(f"  • Slot 2 (Right)  : {cfg.slot2_width:.2f} x {cfg.slot_depth:.2f} mm (Ruler: {cfg.ruler2_width:.1f} x {cfg.ruler2_depth:.1f} mm)")
    print(f"  • Pocket Envelope : {cfg.total_width:.2f} (W) x {cfg.pocket_outer_depth:.2f} (D) x {cfg.pocket_height:.2f} (H) mm")
    print(f"  • 45° Dovetail    : {cfg.dovetail_neck_width:.1f} -> {cfg.dovetail_base_width:.1f} mm (depth {cfg.dovetail_depth:.1f} mm, clearance {cfg.dovetail_clearance:.2f} mm / {normal_clr:.2f} mm normal)")
    print(f"  • HSW Single Plug : {2.0 * cfg.plug_apothem:.2f} mm barrel, {2.0 * cfg.plug_snap_peak_apothem:.2f} mm snap peak ({cfg.plug_depth:.1f} mm deep @ Z={cfg.plug_center_z:.1f} mm)")
    print(f"  • HSW Single Ins. : {2.0 * cfg.plug_apothem:.2f} mm solid-core barrel, 22.50 mm flange ({cfg.double_insert_flange_thickness:.1f} mm thick, no dovetail)")
    print(f"  • HSW Double Ins. : 2x {2.0 * cfg.plug_apothem:.2f} mm solid-core barrels @ {cfg.double_insert_pitch:.1f} mm pitch, {cfg.double_insert_flange_thickness:.1f} mm flange (no dovetail)")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PILLOW)
# ====================================================================

CAMERAS = {
    "iso":   {"cam": "0,0,0,55,0,35,180", "proj": "p", "label": "1. ISOMETRIC (3D)"},
    "top":   {"cam": "0,0,0,0,0,0,150",   "proj": "o", "label": "2. TOP (Z-View)"},
    "front": {"cam": "0,0,0,90,0,0,150",  "proj": "o", "label": "3. FRONT (X-View)"},
    "side":  {"cam": "0,0,0,90,0,90,150", "proj": "o", "label": "4. SIDE (Y-Profile)"},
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
        description="Parametric 2-Piece HSW Dual Meter Ruler Pocket Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "ruler_pocket", "hsw_plug", "hsw_single_insert", "hsw_double_insert", "assembly"],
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
    parser.add_argument("--r1-w", type=float, default=None, help="Ruler 1 width in mm")
    parser.add_argument("--r1-d", type=float, default=None, help="Ruler 1 depth in mm")
    parser.add_argument("--r2-w", type=float, default=None, help="Ruler 2 width in mm")
    parser.add_argument("--r2-d", type=float, default=None, help="Ruler 2 depth in mm")
    parser.add_argument("--clearance", type=float, default=None, help="Total drop-in pocket clearance in mm")
    parser.add_argument("--height", type=float, default=None, help="Pocket height in mm")
    parser.add_argument("--wall-t", type=float, default=None, help="Outer wall thickness in mm")
    parser.add_argument("--div-t", type=float, default=None, help="Internal divider thickness in mm")
    parser.add_argument("--floor-t", type=float, default=None, help="Bottom floor thickness in mm")
    parser.add_argument("--corner-r", type=float, default=None, help="Outer corner radius in mm")
    parser.add_argument("--dovetail-clearance", type=float, default=None, help="Dovetail sliding clearance in mm")
    parser.add_argument("--plug-clearance", type=float, default=None, help="HSW plug per-side clearance in mm")
    parser.add_argument("--plug-z", type=float, default=None, help="HSW plug center Z height in mm")

    args = parser.parse_args()

    cfg = Config()
    if args.r1_w is not None:
        cfg.ruler1_width = args.r1_w
    if args.r1_d is not None:
        cfg.ruler1_depth = args.r1_d
    if args.r2_w is not None:
        cfg.ruler2_width = args.r2_w
    if args.r2_d is not None:
        cfg.ruler2_depth = args.r2_d
    if args.clearance is not None:
        cfg.pocket_clearance = args.clearance
    if args.height is not None:
        cfg.pocket_height = args.height
    if args.wall_t is not None:
        cfg.wall_thickness = args.wall_t
    if args.div_t is not None:
        cfg.divider_thickness = args.div_t
    if args.floor_t is not None:
        cfg.floor_thickness = args.floor_t
    if args.corner_r is not None:
        cfg.corner_radius = args.corner_r
    if args.dovetail_clearance is not None:
        cfg.dovetail_clearance = args.dovetail_clearance
    if args.plug_clearance is not None:
        cfg.plug_clearance = args.plug_clearance
    if args.plug_z is not None:
        cfg.plug_center_z = args.plug_z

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
    pocket = None
    plug = None
    pocket_stl = b_dir / "ruler_pocket.stl"
    plug_stl = b_dir / "hsw_plug.stl"
    single_stl = b_dir / "hsw_single_insert.stl"
    double_stl = b_dir / "hsw_double_insert.stl"

    if args.part in ("all", "ruler_pocket", "assembly"):
        print("\n[1/5] Building ruler_pocket...")
        pocket = create_ruler_pocket(cfg)
        if args.part in ("all", "ruler_pocket"):
            export_stl(pocket, str(pocket_stl))
            print(f"  ✓ STL : {pocket_stl}")
            if not args.fast:
                step_path = b_dir / "ruler_pocket.step"
                export_step(pocket, str(step_path))
                print(f"  ✓ STEP: {step_path}")
            metrics_list.append(analyze_part_geometry("ruler_pocket", pocket))
            csg_text = f'color([0.20, 0.50, 0.72]) import("{pocket_stl.resolve()}");'
            render_all_views_for_model("ruler_pocket", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "hsw_plug", "assembly"):
        print("\n[2/5] Building hsw_plug...")
        plug = create_hsw_plug(cfg)
        if args.part in ("all", "hsw_plug"):
            export_stl(plug, str(plug_stl))
            print(f"  ✓ STL : {plug_stl}")
            if not args.fast:
                step_path = b_dir / "hsw_plug.step"
                export_step(plug, str(step_path))
                print(f"  ✓ STEP: {step_path}")
            metrics_list.append(analyze_part_geometry("hsw_plug", plug))
            csg_text = f'color([0.85, 0.45, 0.20]) import("{plug_stl.resolve()}");'
            render_all_views_for_model("hsw_plug", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "hsw_single_insert"):
        print("\n[3/5] Building hsw_single_insert...")
        single_insert = create_hsw_single_insert(cfg)
        export_stl(single_insert, str(single_stl))
        print(f"  ✓ STL : {single_stl}")
        if not args.fast:
            step_path = b_dir / "hsw_single_insert.step"
            export_step(single_insert, str(step_path))
            print(f"  ✓ STEP: {step_path}")
        metrics_list.append(analyze_part_geometry("hsw_single_insert", single_insert))
        csg_text = f'color([0.45, 0.60, 0.75]) import("{single_stl.resolve()}");'
        render_all_views_for_model("hsw_single_insert", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "hsw_double_insert"):
        print("\n[4/5] Building hsw_double_insert...")
        double_insert = create_hsw_double_insert(cfg)
        export_stl(double_insert, str(double_stl))
        print(f"  ✓ STL : {double_stl}")
        if not args.fast:
            step_path = b_dir / "hsw_double_insert.step"
            export_step(double_insert, str(step_path))
            print(f"  ✓ STEP: {step_path}")
        metrics_list.append(analyze_part_geometry("hsw_double_insert", double_insert))
        csg_text = f'color([0.35, 0.65, 0.45]) import("{double_stl.resolve()}");'
        render_all_views_for_model("hsw_double_insert", csg_text, p_dir, mode=args.views)

    if args.part in ("all", "assembly"):
        print("\n[5/5] Building assembly...")
        assembly = create_assembly(pocket, plug, cfg)
        if not args.fast:
            asm_step = b_dir / "assembly.step"
            export_step(assembly, str(asm_step))
            print(f"  ✓ STEP: {asm_step}")
        if args.views != "none" and pocket_stl.exists() and plug_stl.exists():
            asm_csg = (
                f'color([0.20, 0.50, 0.72]) import("{pocket_stl.resolve()}");\n'
                f'color([0.85, 0.45, 0.20]) translate([0, {cfg.dovetail_depth}, {cfg.plug_center_z}]) '
                f'rotate([90, 0, 0]) import("{plug_stl.resolve()}");'
            )
            render_all_views_for_model("assembly", asm_csg, p_dir, mode=args.views)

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
