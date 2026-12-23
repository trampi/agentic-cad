#!/usr/bin/env python3
"""
Vertical 3.5"/2.5" SSD Anti-Tip Cradle + Raspberry Pi 3B & Breadboard Tray (build123d)
Engineered for Autodesk Fusion STEP exchange and support-free FDM 3D printing.

Holds a stripped 3.5" external drive sled (metal U-frame + black rear SATA/USB
bridge endcap) containing a 2.5" SSD upright against a cable-management box wall,
while integrating recessed pockets for a Raspberry Pi 3B (85.6 x 56.0 mm) and a
solderless breadboard (400-point half-size default) on the anti-tip baseplate.
"""

import argparse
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
    # 3.5" sled & drop-in channel (mm)
    sled_width: float = field(
        default=30.0,
        metadata={"label": "3.5\" Sled Width", "min": 24.0, "max": 45.0, "step": 0.5, "unit": "mm", "group": "Sled Channel", "cli": "--sled-width"},
    )
    clearance: float = field(
        default=0.4,
        metadata={"label": "Slip-Fit Clearance", "min": 0.1, "max": 1.5, "step": 0.05, "unit": "mm", "group": "Sled Channel", "cli": "--clearance"},
    )
    cradle_length: float = field(
        default=150.0,
        metadata={"label": "Drive Cradle Length", "min": 80.0, "max": 200.0, "step": 1.0, "unit": "mm", "group": "Sled Channel", "cli": "--length"},
    )
    metal_frame_length: float = field(
        default=95.0,
        metadata={"label": "Metal Frame Length", "min": 50.0, "max": 195.0, "step": 1.0, "unit": "mm", "group": "Sled Channel", "cli": "--metal-length"},
    )

    # Cradle structure & walls (mm)
    base_thickness: float = field(
        default=1.6,
        metadata={"label": "Base Thickness", "min": 1.2, "max": 10.0, "step": 0.2, "unit": "mm", "group": "Structure", "cli": "--base-thickness"},
    )
    wall_height: float = field(
        default=36.0,
        metadata={"label": "Drive Wall Height", "min": 15.0, "max": 60.0, "step": 1.0, "unit": "mm", "group": "Structure", "cli": "--wall-height"},
    )
    wall_thickness: float = field(
        default=2.4,
        metadata={"label": "Drive Wall Thickness", "min": 1.6, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Structure", "cli": "--wall-thickness"},
    )
    front_stop_height: float = field(
        default=18.0,
        metadata={"label": "Front Stop Height", "min": 0.0, "max": 40.0, "step": 1.0, "unit": "mm", "group": "Structure"},
    )
    rear_lip_height: float = field(
        default=6.0,
        metadata={"label": "Rear Lip Height", "min": 0.0, "max": 25.0, "step": 1.0, "unit": "mm", "group": "Structure", "cli": "--rear-lip"},
    )
    lead_in_chamfer: float = field(
        default=1.0,
        metadata={"label": "Top Lead-In Chamfer", "min": 0.0, "max": 3.0, "step": 0.25, "unit": "mm", "group": "Structure"},
    )
    corner_radius: float = field(
        default=4.0,
        metadata={"label": "Outer Corner Radius", "min": 0.0, "max": 12.0, "step": 0.5, "unit": "mm", "group": "Structure"},
    )

    # Cable channel & drive-wall gussets (mm)
    pi_cable_gap: float = field(
        default=15.0,
        metadata={"label": "Drive-to-Pi Cable Gap", "min": 8.0, "max": 45.0, "step": 1.0, "unit": "mm", "group": "Tray Layout", "cli": "--pi-gap"},
    )
    gusset_height: float = field(
        default=20.0,
        metadata={"label": "Gusset Height", "min": 0.0, "max": 35.0, "step": 1.0, "unit": "mm", "group": "Tray Layout"},
    )
    gusset_thickness: float = field(
        default=2.4,
        metadata={"label": "Gusset Thickness", "min": 1.6, "max": 8.0, "step": 0.2, "unit": "mm", "group": "Tray Layout"},
    )

    # Front 2.5" SSD guide slot (mm)
    ssd_thickness: float = field(
        default=7.0,
        metadata={"label": "2.5\" SSD Thickness", "min": 5.0, "max": 15.0, "step": 0.5, "unit": "mm", "group": "2.5\" SSD Guide", "cli": "--ssd-thickness"},
    )
    ssd_spine_gap: float = field(
        default=2.0,
        metadata={"label": "SSD Gap from Spine", "min": 0.0, "max": 12.0, "step": 0.5, "unit": "mm", "group": "2.5\" SSD Guide", "cli": "--ssd-spine-gap"},
    )
    ssd_support_height: float = field(
        default=28.0,
        metadata={"label": "SSD Guide Height", "min": 10.0, "max": 40.0, "step": 1.0, "unit": "mm", "group": "2.5\" SSD Guide"},
    )

    # Raspberry Pi 3B pocket (mm)
    pi_length: float = field(
        default=85.6,
        metadata={"label": "Pi Length (Y)", "min": 50.0, "max": 110.0, "step": 0.2, "unit": "mm", "group": "Pi 3B Pocket", "cli": "--pi-length"},
    )
    pi_width: float = field(
        default=56.0,
        metadata={"label": "Pi Width (X)", "min": 30.0, "max": 80.0, "step": 0.2, "unit": "mm", "group": "Pi 3B Pocket", "cli": "--pi-width"},
    )
    pi_clearance: float = field(
        default=0.8,
        metadata={"label": "Pi Pocket Clearance", "min": 0.2, "max": 4.0, "step": 0.1, "unit": "mm", "group": "Pi 3B Pocket", "cli": "--pi-clearance"},
    )

    # Breadboard pocket (rotated 90°: long axis along X, short axis along Y)
    breadboard_length: float = field(
        default=83.0,
        metadata={"label": "Breadboard Length (X)", "min": 40.0, "max": 170.0, "step": 0.5, "unit": "mm", "group": "Breadboard Pocket", "cli": "--bb-length"},
    )
    breadboard_width: float = field(
        default=55.0,
        metadata={"label": "Breadboard Width (Y)", "min": 30.0, "max": 90.0, "step": 0.5, "unit": "mm", "group": "Breadboard Pocket", "cli": "--bb-width"},
    )
    breadboard_clearance: float = field(
        default=0.8,
        metadata={"label": "Breadboard Clearance", "min": 0.2, "max": 3.0, "step": 0.1, "unit": "mm", "group": "Breadboard Pocket", "cli": "--bb-clearance"},
    )
    bb_ssd_margin: float = field(
        default=15.0,
        metadata={"label": "Breadboard-to-SSD Margin", "min": 8.0, "max": 50.0, "step": 1.0, "unit": "mm", "group": "Breadboard Pocket", "cli": "--bb-ssd-margin"},
    )
    pi_bb_gap: float = field(
        default=12.0,
        metadata={"label": "Pi-to-Breadboard Gap", "min": 4.0, "max": 30.0, "step": 1.0, "unit": "mm", "group": "Breadboard Pocket", "cli": "--pi-bb-gap"},
    )
    pocket_rim_height: float = field(
        default=6.0,
        metadata={"label": "Pocket Rim Height", "min": 3.0, "max": 15.0, "step": 0.5, "unit": "mm", "group": "Breadboard Pocket", "cli": "--pocket-height"},
    )
    pocket_wall_thickness: float = field(
        default=2.4,
        metadata={"label": "Pocket Wall Thickness", "min": 1.6, "max": 6.0, "step": 0.2, "unit": "mm", "group": "Breadboard Pocket"},
    )
    lightweight: bool = field(
        default=False,
        metadata={"label": "Lightweight Cutouts", "group": "Optimization", "cli": "--lightweight"},
    )

    @property
    def channel_width(self) -> float:
        """Clear X width of the 3.5\" sled channel."""
        return self.sled_width + 2.0 * self.clearance

    @property
    def inner_wall_outer_x(self) -> float:
        """X coordinate where the inward drive channel wall meets the cable channel."""
        return 2.0 * self.wall_thickness + self.channel_width

    @property
    def spine_inner_x(self) -> float:
        """X coordinate of the +X inner drive channel face (solid metal spine side)."""
        return self.wall_thickness + self.channel_width

    @property
    def pi_inner_x(self) -> float:
        """Clear X width of the Raspberry Pi 3B pocket."""
        return self.pi_width + 2.0 * self.pi_clearance

    @property
    def pi_inner_y(self) -> float:
        """Clear Y length of the Raspberry Pi 3B pocket."""
        return self.pi_length + 2.0 * self.pi_clearance

    @property
    def pi_outer_x(self) -> float:
        return self.pi_inner_x + 2.0 * self.pocket_wall_thickness

    @property
    def pi_outer_y(self) -> float:
        """Outer Y span of the Pi pocket (open rear edge + front rim)."""
        return self.pi_inner_y + self.pocket_wall_thickness

    @property
    def bb_inner_x(self) -> float:
        """Clear X length of the 90°-rotated breadboard pocket."""
        return self.breadboard_length + 2.0 * self.breadboard_clearance

    @property
    def bb_inner_y(self) -> float:
        """Clear Y width of the 90°-rotated breadboard pocket."""
        return self.breadboard_width + 2.0 * self.breadboard_clearance

    @property
    def bb_outer_x(self) -> float:
        return self.bb_inner_x + 2.0 * self.pocket_wall_thickness

    @property
    def bb_outer_y(self) -> float:
        return self.bb_inner_y + 2.0 * self.pocket_wall_thickness

    @property
    def bb_x_min(self) -> float:
        """Start X coordinate of the breadboard pocket, guaranteeing margin from SSD cage."""
        return self.inner_wall_outer_x + max(self.pi_cable_gap, self.bb_ssd_margin)

    @property
    def pi_x_min(self) -> float:
        """Start X coordinate of the Raspberry Pi 3B pocket, centered on the breadboard."""
        centered_x = self.bb_x_min + (self.bb_outer_x - self.pi_outer_x) / 2.0
        return max(self.inner_wall_outer_x + self.pi_cable_gap, centered_x)

    @property
    def bb_actual_ssd_margin(self) -> float:
        """Actual X margin between SSD cage outer wall and breadboard pocket."""
        return self.bb_x_min - self.inner_wall_outer_x

    @property
    def total_width(self) -> float:
        """Overall X footprint of the integrated tray."""
        return max(self.pi_x_min + self.pi_outer_x, self.bb_x_min + self.bb_outer_x)

    @property
    def bb_start_y(self) -> float:
        """Y coordinate where the breadboard pocket outer rim begins."""
        return self.pi_outer_y + self.pi_bb_gap

    @property
    def tray_length(self) -> float:
        """Overall Y footprint of the integrated tray."""
        return max(self.cradle_length, self.bb_start_y + self.bb_outer_y)

    @property
    def total_height(self) -> float:
        """Overall Z height from print bed to flat top of drive side walls."""
        return self.base_thickness + self.wall_height

    @property
    def rear_wall_len(self) -> float:
        """Y thickness occupied by the optional low rear stop lip."""
        return self.wall_thickness if self.rear_lip_height > 0.0 else 0.0

    @property
    def ssd_slot_width(self) -> float:
        """Clear X width of the front 2.5\" SSD guide slot."""
        return self.ssd_thickness + 2.0 * self.clearance

    @property
    def ssd_guide_start_y(self) -> float:
        """Y coordinate where the front 2.5\" SSD guide zone begins."""
        return self.rear_wall_len + self.metal_frame_length

    @property
    def ssd_guide_length(self) -> float:
        """Y length of the front 2.5\" SSD guide zone before the front stop wall."""
        front_inner_y = self.cradle_length - self.wall_thickness
        return max(0.0, front_inner_y - self.ssd_guide_start_y)

    @property
    def inward_lever_arm(self) -> float:
        """Horizontal distance from sled centerline to inward tray edge."""
        return self.total_width - (self.wall_thickness + self.channel_width / 2.0)


# ====================================================================
# PART BUILDERS (2D BEFORE 3D)
# ====================================================================

def create_ssd_cradle(cfg: Config) -> Part:
    """
    Create the single-piece vertical SSD anti-tip cradle integrated with
    recessed pockets for a Raspberry Pi 3B and a solderless breadboard.

    Coordinate convention:
      - X = 0             : Box-wall outer face (open SSD side)
      - +X                : Cable channel -> Pi 3B & breadboard pockets
      - Y = 0             : Rear cable end (drive power/USB & Pi Ethernet/USB-A)
      - Y = tray_length   : Front edge (breadboard pocket)
      - Z = 0             : Flat print-bed contact face
    """
    w_t = cfg.wall_thickness
    b_t = cfg.base_thickness
    p_wt = cfg.pocket_wall_thickness
    z_top = cfg.total_height
    x_ch_min = w_t
    x_ch_max = cfg.spine_inner_x
    x_wall_out = cfg.inner_wall_outer_x
    x_total = cfg.total_width
    y_cradle = cfg.cradle_length
    y_tray = cfg.tray_length

    c_lead = min(cfg.lead_in_chamfer, w_t * 0.45, cfg.wall_height * 0.25)
    r_outer = min(cfg.corner_radius, cfg.bb_outer_x * 0.2, y_tray * 0.1)

    # Plane.XZ has x_dir=(1,0,0), y_dir=(0,0,1), z_dir=(0,-1,0).
    # Offsetting by -y places the sketch at global Y = +y, and extruding +L goes toward -Y.
    xz_cradle_front = Plane.XZ.offset(-y_cradle)

    with BuildPart() as cradle_bp:
        # 1. Contour-Fitted Baseplate (Z = 0 -> base_thickness)
        # Trims away both the unused +X side next to the Pi AND the dead flap in front of the SSD cage.
        x_pi_out_max = cfg.pi_x_min + cfg.pi_outer_x
        x_bb_out_max = cfg.bb_x_min + cfg.bb_outer_x
        y_step = cfg.bb_start_y
        with BuildSketch(Plane.XY) as base_sk:
            if (
                x_bb_out_max > x_pi_out_max + 2.0 * r_outer + 1.0
                and y_step > 2.0 * r_outer + 1.0
                and y_tray > y_cradle + 4.0
            ):
                with BuildLine():
                    Polyline(
                        (0.0, 0.0),
                        (x_pi_out_max, 0.0),
                        (x_pi_out_max, y_step),
                        (x_bb_out_max, y_step),
                        (x_bb_out_max, y_tray),
                        (cfg.bb_x_min, y_tray),
                        (cfg.bb_x_min, y_cradle),
                        (0.0, y_cradle),
                        close=True,
                    )
                make_face()
                if r_outer > 0.2:
                    right_step_verts = [v for v in base_sk.vertices() if v.X > cfg.bb_x_min + 1.0]
                    fillet(right_step_verts, radius=r_outer)
                    bb_fl_vert = [
                        v for v in base_sk.vertices()
                        if abs(v.X - cfg.bb_x_min) < 0.1 and abs(v.Y - y_tray) < 0.1
                    ]
                    if bb_fl_vert:
                        fillet(bb_fl_vert, radius=min(r_outer, p_wt + 0.4))
                    inner_front_vert = [
                        v for v in base_sk.vertices()
                        if abs(v.X - cfg.bb_x_min) < 0.1 and abs(v.Y - y_cradle) < 0.1
                    ]
                    if inner_front_vert:
                        fillet(inner_front_vert, radius=min(r_outer, (y_tray - y_cradle) * 0.45))
            elif x_bb_out_max > x_pi_out_max + 2.0 * r_outer + 1.0 and y_step > 2.0 * r_outer + 1.0:
                with BuildLine():
                    Polyline(
                        (0.0, 0.0),
                        (x_pi_out_max, 0.0),
                        (x_pi_out_max, y_step),
                        (x_bb_out_max, y_step),
                        (x_bb_out_max, y_tray),
                        (0.0, y_tray),
                        close=True,
                    )
                make_face()
                if r_outer > 0.2:
                    step_verts = [v for v in base_sk.vertices() if v.X > 1.0]
                    fillet(step_verts, radius=r_outer)
            else:
                Rectangle(x_total, y_tray, align=(Align.MIN, Align.MIN))
                if r_outer > 0.2:
                    outer_verts = base_sk.vertices().sort_by(Axis.X)[-2:]
                    fillet(outer_verts, radius=r_outer)

            if cfg.lightweight:
                ledge = 7.0
                # Pi 3B pocket floor cooling/push-out window + underside micro-SD slot relief
                pi_win_w = cfg.pi_inner_x - 2.0 * ledge
                pi_win_l = cfg.pi_inner_y - 2.0 * ledge
                if pi_win_w > 10.0 and pi_win_l > 10.0:
                    pi_cx = cfg.pi_x_min + p_wt + cfg.pi_inner_x / 2.0
                    pi_cy = cfg.pi_inner_y / 2.0
                    with Locations((pi_cx, pi_cy)):
                        RectangleRounded(pi_win_w, pi_win_l, min(6.0, pi_win_w * 0.25), mode=Mode.SUBTRACT)
                    sd_w = min(22.0, cfg.pi_inner_x * 0.4)
                    with Locations((pi_cx, cfg.pi_inner_y - ledge / 2.0)):
                        Rectangle(sd_w, ledge + 4.0, mode=Mode.SUBTRACT)

                # Breadboard pocket floor window
                bb_win_w = cfg.bb_inner_x - 2.0 * ledge
                bb_win_l = cfg.bb_inner_y - 2.0 * ledge
                if bb_win_w > 10.0 and bb_win_l > 10.0:
                    bb_cx = cfg.bb_x_min + p_wt + cfg.bb_inner_x / 2.0
                    bb_cy = cfg.bb_start_y + p_wt + cfg.bb_inner_y / 2.0
                    with Locations((bb_cx, bb_cy)):
                        RectangleRounded(bb_win_w, bb_win_l, min(6.0, bb_win_w * 0.25), mode=Mode.SUBTRACT)

                # Cable-channel floor windows between the three gussets
                y_mid_g = min(
                    y_cradle - cfg.gusset_thickness - 4.0,
                    max(cfg.gusset_thickness + 4.0, cfg.pi_outer_y + (cfg.pi_bb_gap - cfg.gusset_thickness) / 2.0),
                )
                rear_gap = cfg.pi_x_min - x_wall_out
                front_gap = cfg.bb_x_min - x_wall_out
                slot_specs = [
                    (rear_gap - 7.0, x_wall_out + rear_gap / 2.0, cfg.gusset_thickness + 5.0, y_mid_g - 5.0),
                    (front_gap - 7.0, x_wall_out + front_gap / 2.0, y_mid_g + cfg.gusset_thickness + 5.0, y_cradle - cfg.gusset_thickness - 5.0),
                ]
                for sw, scx, sy0, sy1 in slot_specs:
                    slen = sy1 - sy0
                    if sw >= 6.0 and slen >= 16.0:
                        with Locations((scx, (sy0 + sy1) / 2.0)):
                            RectangleRounded(sw, slen, min(3.5, sw * 0.35), mode=Mode.SUBTRACT)
        extrude(amount=b_t)

        # 2. Drive Cradle Left & Right Side Walls with 45° inner top lead-in chamfers
        with BuildSketch(xz_cradle_front):
            # Box-wall side (-X) wall
            with BuildLine():
                pts_left = [
                    (0.0, b_t),
                    (x_ch_min, b_t),
                    (x_ch_min, z_top - c_lead),
                ]
                if c_lead > 0.0:
                    pts_left.append((x_ch_min - c_lead, z_top))
                pts_left.append((0.0, z_top))
                Polyline(*pts_left, close=True)
            make_face()

            # Inward (+X, solid metal spine side) wall
            with BuildLine():
                pts_right = [
                    (x_ch_max, b_t),
                    (x_wall_out, b_t),
                    (x_wall_out, z_top),
                ]
                if c_lead > 0.0:
                    pts_right.append((x_ch_max + c_lead, z_top))
                pts_right.append((x_ch_max, z_top - c_lead))
                Polyline(*pts_right, close=True)
            make_face()
        extrude(amount=y_cradle)

        # 3. Drive Front End-Stop Wall & Optional Low Rear Lip
        front_h = min(cfg.front_stop_height, cfg.wall_height)
        if front_h > 0.0:
            with BuildSketch(Plane.XY.offset(b_t)):
                with Locations((x_ch_min, y_cradle - w_t)):
                    Rectangle(cfg.channel_width, w_t, align=(Align.MIN, Align.MIN))
            extrude(amount=front_h)

        rear_h = min(cfg.rear_lip_height, cfg.wall_height)
        if rear_h > 0.0:
            with BuildSketch(Plane.XY.offset(b_t)):
                with Locations((x_ch_min, 0.0)):
                    Rectangle(cfg.channel_width, w_t, align=(Align.MIN, Align.MIN))
            extrude(amount=rear_h)

        # 4. Three Triangular Stiffener Gussets in the Drive-to-Pi Cable Channel
        # Middle gusset sits in the Pi-to-breadboard gap; front gusset leaves >= 4 mm to breadboard.
        g_h = min(cfg.gusset_height, cfg.wall_height - 2.0)
        g_t = cfg.gusset_thickness
        g_run = min(cfg.pi_cable_gap - 4.0, cfg.bb_actual_ssd_margin - 4.0, g_h * 1.1)
        if g_run > 3.0 and g_h > 2.0:
            y_mid_gusset = min(
                y_cradle - g_t - 4.0,
                max(g_t + 4.0, cfg.pi_outer_y + (cfg.pi_bb_gap - g_t) / 2.0),
            )
            gusset_y_starts = [
                0.0,
                y_mid_gusset,
                y_cradle - g_t,
            ]
            for gy in gusset_y_starts:
                with BuildSketch(Plane.XZ.offset(-(gy + g_t))):
                    with BuildLine():
                        Polyline(
                            (x_wall_out, b_t),
                            (x_wall_out + g_run, b_t),
                            (x_wall_out, b_t + g_h),
                            close=True,
                        )
                    make_face()
                extrude(amount=g_t)

        # 5. Front 2.5" SSD Guide Slot (non-interfering with 3.5" metal U-frame drop-in)
        ssd_len = cfg.ssd_guide_length
        ssd_h = min(cfg.ssd_support_height, cfg.wall_height - 2.0)
        if ssd_len >= 4.0 and ssd_h > 2.0:
            x_ssd_max = x_ch_max - cfg.ssd_spine_gap
            x_ssd_min = x_ssd_max - cfg.ssd_slot_width
            guide_wall_t = min(4.0, max(2.0, x_ssd_min - x_ch_min))
            c_ssd = min(c_lead, guide_wall_t * 0.4, ssd_h * 0.25)

            if x_ssd_min > x_ch_min + 0.5:
                x_gw_min = max(x_ch_min, x_ssd_min - guide_wall_t)
                with BuildSketch(Plane.XZ.offset(-(cfg.ssd_guide_start_y + ssd_len))):
                    with BuildLine():
                        pts_gw = [
                            (x_gw_min, b_t),
                            (x_ssd_min, b_t),
                            (x_ssd_min, b_t + ssd_h - c_ssd),
                        ]
                        if c_ssd > 0.0:
                            pts_gw.append((x_ssd_min - c_ssd, b_t + ssd_h))
                        pts_gw.append((x_gw_min, b_t + ssd_h))
                        Polyline(*pts_gw, close=True)
                    make_face()
                extrude(amount=ssd_len)

                rib_span = x_gw_min - x_ch_min
                if rib_span > 0.5:
                    rib_t = min(w_t, ssd_len * 0.4)
                    rib_h = min(ssd_h * 0.6, front_h if front_h > 0.0 else ssd_h * 0.6)
                    with BuildSketch(Plane.XY.offset(b_t)):
                        with Locations((x_ch_min, cfg.ssd_guide_start_y)):
                            Rectangle(rib_span, rib_t, align=(Align.MIN, Align.MIN))
                    extrude(amount=rib_h)

            if cfg.ssd_spine_gap >= 0.8:
                c_sp = min(c_lead, cfg.ssd_spine_gap * 0.4, ssd_h * 0.25)
                with BuildSketch(Plane.XZ.offset(-(cfg.ssd_guide_start_y + ssd_len))):
                    with BuildLine():
                        pts_sp = [
                            (x_ssd_max, b_t),
                            (x_ch_max, b_t),
                            (x_ch_max, b_t + ssd_h),
                        ]
                        if c_sp > 0.0:
                            pts_sp.append((x_ssd_max + c_sp, b_t + ssd_h))
                        pts_sp.append((x_ssd_max, b_t + ssd_h - c_sp))
                        Polyline(*pts_sp, close=True)
                    make_face()
                extrude(amount=ssd_len)

        # 6. Raspberry Pi 3B Pocket (open rear Ethernet/USB-A, side micro-USB/HDMI cutout, front SD notch)
        rim_h = cfg.pocket_rim_height
        if rim_h > 0.0:
            x_pi_min = cfg.pi_x_min
            y_pi_end = cfg.pi_outer_y

            with BuildSketch(Plane.XY.offset(b_t)) as pi_sk:
                with Locations((x_pi_min, 0.0)):
                    Rectangle(cfg.pi_outer_x, y_pi_end, align=(Align.MIN, Align.MIN))
                # Round the (+X, Y=0) outer corner to match the stepped baseplate
                if r_outer > 0.2:
                    br_vert = pi_sk.vertices().sort_by(Axis.X)[-2:].sort_by(Axis.Y)[0]
                    fillet(br_vert, radius=r_outer)

                # Inner Pi cavity (open all the way to Y = 0 for rear Ethernet & 4x USB-A, 1.5 mm inner corner fillets)
                with Locations((x_pi_min + p_wt, -2.0)):
                    RectangleRounded(cfg.pi_inner_x, cfg.pi_inner_y + 2.0, 1.5, align=(Align.MIN, Align.MIN), mode=Mode.SUBTRACT)

                # Drive-side (-X) cutout for micro-USB power, HDMI, and 3.5 mm audio jack
                side_cut_y0 = 14.0
                side_cut_y1 = max(side_cut_y0 + 10.0, cfg.pi_inner_y - 10.0)
                with Locations((x_pi_min, side_cut_y0)):
                    Rectangle(p_wt + 0.5, side_cut_y1 - side_cut_y0, align=(Align.MIN, Align.MIN), mode=Mode.SUBTRACT)

                # Front (+Y) micro-SD access notch
                sd_notch_w = min(22.0, cfg.pi_inner_x * 0.4)
                sd_notch_x = x_pi_min + (cfg.pi_outer_x - sd_notch_w) / 2.0
                with Locations((sd_notch_x, cfg.pi_inner_y)):
                    Rectangle(sd_notch_w, p_wt + 0.5, align=(Align.MIN, Align.MIN), mode=Mode.SUBTRACT)
            extrude(amount=rim_h)

            # 7. Breadboard Pocket (rotated 90°: long axis along X, with margin from SSD cage)
            x_bb_min = cfg.bb_x_min
            y_bb_min = cfg.bb_start_y

            with BuildSketch(Plane.XY.offset(b_t)) as bb_sk:
                with Locations((x_bb_min, y_bb_min)):
                    Rectangle(cfg.bb_outer_x, cfg.bb_outer_y, align=(Align.MIN, Align.MIN))
                # Round the (+X, Y_min), (+X, Y_max), and (-X, Y_max) outer corners to match baseplate
                if r_outer > 0.2:
                    if abs((x_bb_min + cfg.bb_outer_x) - x_total) < 0.1:
                        right_verts = bb_sk.vertices().sort_by(Axis.X)[-2:]
                        fillet(right_verts, radius=r_outer)
                    fl_vert = bb_sk.vertices().sort_by(Axis.X)[:2].sort_by(Axis.Y)[-1]
                    fillet(fl_vert, radius=min(r_outer, p_wt + 0.4))

                # Inner breadboard cavity with 1.5 mm corner fillets for smooth nozzle pathing
                with Locations((x_bb_min + p_wt, y_bb_min + p_wt)):
                    RectangleRounded(cfg.bb_inner_x, cfg.bb_inner_y, 1.5, align=(Align.MIN, Align.MIN), mode=Mode.SUBTRACT)

                # Front (+Y) finger-lift notch for easy breadboard removal
                lift_w = min(28.0, cfg.bb_inner_x * 0.35)
                lift_x = x_bb_min + (cfg.bb_outer_x - lift_w) / 2.0
                with Locations((lift_x, y_bb_min + cfg.bb_outer_y - p_wt - 0.5)):
                    Rectangle(lift_w, p_wt + 1.0, align=(Align.MIN, Align.MIN), mode=Mode.SUBTRACT)
            extrude(amount=rim_h)

        # 8. Optional Lightweight 45°-Peaked Truss Windows in Drive Side Walls (zero bridging)
        if cfg.lightweight and cfg.wall_height >= 26.0:
            z_w_bot = b_t + 6.0
            z_w_top = z_top - 7.0
            h_win = z_w_top - z_w_bot
            win_w = 28.0
            dz_ch = min(win_w / 2.0, h_win * 0.65)
            z_w_sh = z_w_top - dz_ch
            y_mid_g = min(
                y_cradle - cfg.gusset_thickness - 4.0,
                max(cfg.gusset_thickness + 4.0, cfg.pi_outer_y + (cfg.pi_bb_gap - cfg.gusset_thickness) / 2.0),
            )
            # Place up to 2 windows inside the solid wall span before the middle gusset
            y_avail_end = min(y_cradle - w_t - 10.0, cfg.ssd_guide_start_y - 8.0, y_mid_g - 6.0)
            y_avail_start = max(w_t + 10.0, 14.0)
            if y_avail_end - y_avail_start >= win_w:
                centers = (
                    [y_avail_start + win_w / 2.0 + 2.0, y_avail_end - win_w / 2.0 - 2.0]
                    if (y_avail_end - y_avail_start) >= 2.0 * win_w + 10.0
                    else [(y_avail_start + y_avail_end) / 2.0]
                )
                with BuildSketch(Plane.YZ):
                    for yc in centers:
                        y0, y1 = yc - win_w / 2.0, yc + win_w / 2.0
                        with BuildLine():
                            pts_win = [
                                (y0, z_w_bot),
                                (y1, z_w_bot),
                                (y1, z_w_sh),
                            ]
                            if y1 - dz_ch > y0 + dz_ch + 0.1:
                                pts_win.append((y1 - dz_ch, z_w_top))
                                pts_win.append((y0 + dz_ch, z_w_top))
                            else:
                                pts_win.append((yc, z_w_top))
                            pts_win.append((y0, z_w_sh))
                            Polyline(*pts_win, close=True)
                        make_face()
                extrude(amount=x_wall_out, mode=Mode.SUBTRACT)

        # 9. Round the two outer (-X) vertical corners of the SSD cage to prevent bed warping
        r_cage = min(w_t, 2.4)
        if r_cage >= 0.8:
            outer_cage_edges = [
                e for e in cradle_bp.edges().filter_by(Axis.Z)
                if e.center().X < 0.1 and (e.center().Y < 0.1 or e.center().Y > y_cradle - 0.1)
            ]
            if outer_cage_edges:
                fillet(outer_cage_edges, radius=r_cage)

    part = cradle_bp.part
    part.label = "SSDCradleTray"
    return part


def build_web_parts(cfg: Config) -> List[Dict[str, Any]]:
    """Return structured part definitions for static & interactive web previews."""
    cradle = create_ssd_cradle(cfg)
    bb = cradle.bounding_box()
    dx = -(bb.min.X + bb.size.X / 2.0)
    dy = -(bb.min.Y + bb.size.Y / 2.0)
    return [
        {
            "name": "ssd_cradle",
            "shape": cradle,
            "color": (0.20, 0.45, 0.72),
            "opacity": 1.0,
            "printable": True,
            "assembly_offset": (dx, dy, 0.0),
            "exploded_offset": (dx, dy, 0.0),
        }
    ]


def build_web_dimensions(cfg: Config) -> Dict[str, Dict[str, Any]]:
    """Return one representative 3D dimension callout per Config slider in local cradle coordinates."""
    wt = cfg.wall_thickness
    bt = cfg.base_thickness
    pwt = cfg.pocket_wall_thickness
    ch_w = cfg.channel_width
    spine_x = cfg.spine_inner_x
    wall_out = cfg.inner_wall_outer_x
    z_top = cfg.total_height
    y_cradle = cfg.cradle_length
    y_tray = cfg.tray_length
    rim_z = bt + cfg.pocket_rim_height
    pi_x0 = cfg.pi_x_min
    pi_x1 = pi_x0 + cfg.pi_outer_x
    bb_x0 = cfg.bb_x_min
    bb_x1 = bb_x0 + cfg.bb_outer_x
    bb_y0 = cfg.bb_start_y
    bb_y1 = bb_y0 + cfg.bb_outer_y
    r_out = min(cfg.corner_radius, cfg.bb_outer_x * 0.2, y_tray * 0.1)
    ssd_y0 = cfg.ssd_guide_start_y
    ssd_x0 = spine_x - cfg.ssd_spine_gap - cfg.ssd_slot_width

    return {
        "sled_width": {"type": "linear", "part": "ssd_cradle", "p1": [wt + cfg.clearance, y_cradle * 0.4, z_top], "p2": [wt + cfg.clearance + cfg.sled_width, y_cradle * 0.4, z_top], "offset": [0.0, 0.0, 10.0]},
        "clearance": {"type": "linear", "part": "ssd_cradle", "p1": [wt, y_cradle * 0.4, z_top], "p2": [wt + cfg.clearance, y_cradle * 0.4, z_top], "offset": [-8.0, 0.0, 8.0]},
        "cradle_length": {"type": "linear", "part": "ssd_cradle", "p1": [0.0, 0.0, z_top], "p2": [0.0, y_cradle, z_top], "offset": [-14.0, 0.0, 0.0]},
        "metal_frame_length": {"type": "linear", "part": "ssd_cradle", "p1": [spine_x, cfg.rear_wall_len, z_top], "p2": [spine_x, ssd_y0, z_top], "offset": [0.0, 0.0, 12.0]},
        "base_thickness": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x1, bb_y1, 0.0], "p2": [bb_x1, bb_y1, bt], "offset": [10.0, 0.0, 0.0]},
        "wall_height": {"type": "linear", "part": "ssd_cradle", "p1": [0.0, y_cradle * 0.5, bt], "p2": [0.0, y_cradle * 0.5, z_top], "offset": [-12.0, 0.0, 0.0]},
        "wall_thickness": {"type": "linear", "part": "ssd_cradle", "p1": [0.0, y_cradle * 0.5, z_top], "p2": [wt, y_cradle * 0.5, z_top], "offset": [-8.0, 0.0, 8.0]},
        "front_stop_height": {"type": "linear", "part": "ssd_cradle", "p1": [wt + ch_w / 2.0, y_cradle, bt], "p2": [wt + ch_w / 2.0, y_cradle, bt + cfg.front_stop_height], "offset": [0.0, 12.0, 0.0]},
        "rear_lip_height": {"type": "linear", "part": "ssd_cradle", "p1": [wt + ch_w / 2.0, 0.0, bt], "p2": [wt + ch_w / 2.0, 0.0, bt + cfg.rear_lip_height], "offset": [0.0, -12.0, 0.0]},
        "lead_in_chamfer": {"type": "linear", "part": "ssd_cradle", "p1": [wt, y_cradle * 0.5, z_top], "p2": [wt + min(cfg.lead_in_chamfer, wt * 0.45), y_cradle * 0.5, z_top], "offset": [0.0, 8.0, 8.0]},
        "corner_radius": {"type": "radius", "part": "ssd_cradle", "center": [bb_x1 - r_out, bb_y1 - r_out, bt], "edge": [bb_x1, bb_y1 - r_out, bt], "normal": [0.0, 0.0, 1.0], "offset": [8.0, 8.0, 5.0]},
        "pi_cable_gap": {"type": "linear", "part": "ssd_cradle", "p1": [wall_out, cfg.pi_outer_y * 0.5, bt], "p2": [pi_x0, cfg.pi_outer_y * 0.5, bt], "offset": [0.0, 0.0, 12.0]},
        "gusset_height": {"type": "linear", "part": "ssd_cradle", "p1": [wall_out, y_cradle * 0.5, bt], "p2": [wall_out, y_cradle * 0.5, bt + cfg.gusset_height], "offset": [10.0, 0.0, 0.0]},
        "gusset_thickness": {"type": "linear", "part": "ssd_cradle", "p1": [wall_out + 4.0, y_cradle * 0.5 - cfg.gusset_thickness / 2.0, bt + 6.0], "p2": [wall_out + 4.0, y_cradle * 0.5 + cfg.gusset_thickness / 2.0, bt + 6.0], "offset": [8.0, 0.0, 8.0]},
        "ssd_thickness": {"type": "linear", "part": "ssd_cradle", "p1": [ssd_x0 + cfg.clearance, ssd_y0 + 10.0, bt + cfg.ssd_support_height], "p2": [ssd_x0 + cfg.clearance + cfg.ssd_thickness, ssd_y0 + 10.0, bt + cfg.ssd_support_height], "offset": [0.0, 0.0, 10.0]},
        "ssd_spine_gap": {"type": "linear", "part": "ssd_cradle", "p1": [spine_x - cfg.ssd_spine_gap, ssd_y0 + 10.0, bt + cfg.ssd_support_height], "p2": [spine_x, ssd_y0 + 10.0, bt + cfg.ssd_support_height], "offset": [8.0, 0.0, 10.0]},
        "ssd_support_height": {"type": "linear", "part": "ssd_cradle", "p1": [ssd_x0, ssd_y0 + 10.0, bt], "p2": [ssd_x0, ssd_y0 + 10.0, bt + cfg.ssd_support_height], "offset": [-8.0, 0.0, 0.0]},
        "pi_length": {"type": "linear", "part": "ssd_cradle", "p1": [pi_x0 + pwt + cfg.pi_inner_x / 2.0, 0.0, rim_z], "p2": [pi_x0 + pwt + cfg.pi_inner_x / 2.0, cfg.pi_length, rim_z], "offset": [0.0, 0.0, 12.0]},
        "pi_width": {"type": "linear", "part": "ssd_cradle", "p1": [pi_x0 + pwt, cfg.pi_inner_y * 0.5, rim_z], "p2": [pi_x0 + pwt + cfg.pi_width, cfg.pi_inner_y * 0.5, rim_z], "offset": [0.0, 0.0, 12.0]},
        "pi_clearance": {"type": "linear", "part": "ssd_cradle", "p1": [pi_x0 + pwt, cfg.pi_inner_y * 0.5, rim_z], "p2": [pi_x0 + pwt + cfg.pi_clearance, cfg.pi_inner_y * 0.5, rim_z], "offset": [-8.0, 0.0, 8.0]},
        "breadboard_length": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x0 + pwt, bb_y0 + pwt + cfg.bb_inner_y * 0.5, rim_z], "p2": [bb_x0 + pwt + cfg.breadboard_length, bb_y0 + pwt + cfg.bb_inner_y * 0.5, rim_z], "offset": [0.0, 0.0, 12.0]},
        "breadboard_width": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x0 + pwt + cfg.bb_inner_x * 0.5, bb_y0 + pwt, rim_z], "p2": [bb_x0 + pwt + cfg.bb_inner_x * 0.5, bb_y0 + pwt + cfg.breadboard_width, rim_z], "offset": [0.0, 0.0, 12.0]},
        "breadboard_clearance": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x0 + pwt, bb_y0 + pwt + cfg.bb_inner_y * 0.5, rim_z], "p2": [bb_x0 + pwt + cfg.breadboard_clearance, bb_y0 + pwt + cfg.bb_inner_y * 0.5, rim_z], "offset": [-8.0, 0.0, 8.0]},
        "bb_ssd_margin": {"type": "linear", "part": "ssd_cradle", "p1": [wall_out, bb_y0 + cfg.bb_outer_y * 0.5, bt], "p2": [bb_x0, bb_y0 + cfg.bb_outer_y * 0.5, bt], "offset": [0.0, 0.0, 12.0]},
        "pi_bb_gap": {"type": "linear", "part": "ssd_cradle", "p1": [pi_x0 + cfg.pi_outer_x * 0.5, cfg.pi_outer_y, bt], "p2": [pi_x0 + cfg.pi_outer_x * 0.5, bb_y0, bt], "offset": [0.0, 0.0, 12.0]},
        "pocket_rim_height": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x1, bb_y0 + cfg.bb_outer_y * 0.5, bt], "p2": [bb_x1, bb_y0 + cfg.bb_outer_y * 0.5, rim_z], "offset": [10.0, 0.0, 0.0]},
        "pocket_wall_thickness": {"type": "linear", "part": "ssd_cradle", "p1": [bb_x1 - pwt, bb_y0 + cfg.bb_outer_y * 0.5, rim_z], "p2": [bb_x1, bb_y0 + cfg.bb_outer_y * 0.5, rim_z], "offset": [8.0, 0.0, 6.0]},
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

    ratio = cfg.total_width / cfg.sled_width if cfg.sled_width > 0 else 0.0
    print("[FIT, STABILITY & FDM PRINTABILITY]")
    print(f"  • 3.5\" Sled Channel : {cfg.channel_width:.2f} mm (sled {cfg.sled_width:.2f} + 2×{cfg.clearance:.2f} mm clearance)")
    if cfg.ssd_guide_length >= 4.0:
        print(f"  • 2.5\" SSD Guide    : {cfg.ssd_slot_width:.2f} mm slot over front {cfg.ssd_guide_length:.2f} mm (spine gap {cfg.ssd_spine_gap:.2f} mm)")
    else:
        print("  • 2.5\" SSD Guide    : Disabled (metal_frame_length fills full cradle)")
    print(f"  • Cable Channel Gap : {cfg.pi_x_min - cfg.inner_wall_outer_x:.2f} mm to Pi pocket ({cfg.bb_actual_ssd_margin:.2f} mm to breadboard)")
    print(f"  • Pi 3B Pocket      : {cfg.pi_inner_x:.2f} x {cfg.pi_inner_y:.2f} mm clear (board {cfg.pi_width:.1f} x {cfg.pi_length:.1f} + 2×{cfg.pi_clearance:.1f} mm)")
    print(f"  • Breadboard Pocket : {cfg.bb_inner_x:.2f} x {cfg.bb_inner_y:.2f} mm clear (90° rotated: {cfg.breadboard_length:.1f} x {cfg.breadboard_width:.1f} + 2×{cfg.breadboard_clearance:.1f} mm)")
    print(f"  • BB-to-SSD Margin  : {cfg.bb_actual_ssd_margin:.2f} mm from SSD cage wall")
    print(f"  • Anti-Tip Stability: {cfg.inward_lever_arm:.2f} mm inward lever arm ({ratio:.2f}× sled width)")
    print(f"  • Lightweight Mode  : {'Enabled (floor & 45° wall cutouts)' if cfg.lightweight else 'Disabled (solid base & walls)'}")
    print("=" * 65)


# ====================================================================
# SCREENSHOT & MULTI-VIEW RENDERING (OPENSCAD + PILLOW)
# ====================================================================

CAMERAS = {
    "iso":   {"cam": "0,0,0,55,0,35,320", "proj": "p", "label": "1. ISOMETRIC (3D)"},
    "top":   {"cam": "0,0,0,0,0,0,300",   "proj": "o", "label": "2. TOP (Z-View)"},
    "front": {"cam": "0,0,0,90,0,0,260",  "proj": "o", "label": "3. FRONT (X-View)"},
    "side":  {"cam": "0,0,0,90,0,90,300", "proj": "o", "label": "4. SIDE (Y-Profile)"},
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


def _load_stl_triangles(stl_path: Path):
    """Parse binary or ASCII STL into (N, 3, 3) float64 vertices and (N, 3) normals."""
    import struct
    import numpy as np

    data = stl_path.read_bytes()
    if len(data) >= 84:
        n_tris = struct.unpack_from("<I", data, 80)[0]
        if 84 + n_tris * 50 == len(data):
            dt = np.dtype([("n", "<3f4"), ("v", "<9f4"), ("attr", "<u2")])
            arr = np.frombuffer(data, dtype=dt, offset=84, count=n_tris)
            verts = arr["v"].reshape(-1, 3, 3).astype(np.float64)
            norms = arr["n"].astype(np.float64)
            return verts, norms

    verts_list, norms_list = [], []
    cur_n = [0.0, 0.0, 1.0]
    cur_v = []
    for line in data.decode("utf-8", errors="ignore").splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        if parts[0] == "facet" and len(parts) >= 5:
            cur_n = [float(parts[2]), float(parts[3]), float(parts[4])]
            cur_v = []
        elif parts[0] == "vertex" and len(parts) >= 4:
            cur_v.append([float(parts[1]), float(parts[2]), float(parts[3])])
            if len(cur_v) == 3:
                verts_list.append(cur_v)
                norms_list.append(cur_n)
                cur_v = []
    return np.array(verts_list, dtype=np.float64), np.array(norms_list, dtype=np.float64)


def _render_software_view(
    stl_path: Path,
    out_png: Path,
    view_key: str,
    base_color=(0.20, 0.45, 0.72),
) -> bool:
    """Headless software-shaded fallback renderer (numpy + Pillow) when OpenSCAD lacks X11."""
    try:
        import math
        import numpy as np
        from PIL import Image, ImageDraw

        verts, _ = _load_stl_triangles(stl_path)
        if len(verts) == 0:
            return False

        e1 = verts[:, 1] - verts[:, 0]
        e2 = verts[:, 2] - verts[:, 0]
        norms = np.cross(e1, e2)
        n_len = np.linalg.norm(norms, axis=1, keepdims=True)
        norms = np.divide(norms, np.maximum(n_len, 1e-12))

        vmin = verts.reshape(-1, 3).min(axis=0)
        vmax = verts.reshape(-1, 3).max(axis=0)
        center = (vmin + vmax) / 2.0
        pts = verts - center

        if view_key == "top":
            right = np.array([1.0, 0.0, 0.0])
            up = np.array([0.0, 1.0, 0.0])
            fwd = np.array([0.0, 0.0, 1.0])
        elif view_key == "front":
            right = np.array([1.0, 0.0, 0.0])
            up = np.array([0.0, 0.0, 1.0])
            fwd = np.array([0.0, -1.0, 0.0])
        elif view_key == "side":
            right = np.array([0.0, 1.0, 0.0])
            up = np.array([0.0, 0.0, 1.0])
            fwd = np.array([1.0, 0.0, 0.0])
        else:  # iso (from +X, -Y, +Z looking at pockets, gussets & drive channel)
            az = math.radians(38.0)
            el = math.radians(34.0)
            fwd = np.array([
                math.cos(el) * math.sin(az),
                -math.cos(el) * math.cos(az),
                math.sin(el),
            ])
            world_up = np.array([0.0, 0.0, 1.0])
            right = np.cross(world_up, fwd)
            right /= np.linalg.norm(right)
            up = np.cross(fwd, right)

        R = np.vstack([right, up, fwd])
        cam_pts = np.einsum("ij,nkj->nki", R, pts)
        cam_norms = np.einsum("ij,nj->ni", R, norms)

        facing = cam_norms[:, 2] > -1e-4
        cam_pts = cam_pts[facing]
        cam_norms = cam_norms[facing]

        depths = cam_pts[:, :, 2].mean(axis=1)
        order = np.argsort(depths)
        cam_pts = cam_pts[order]
        cam_norms = cam_norms[order]

        w, h = 800, 600
        xs = cam_pts[:, :, 0]
        ys = cam_pts[:, :, 1]
        span_x = max(float(xs.max() - xs.min()), 1e-3)
        span_y = max(float(ys.max() - ys.min()), 1e-3)
        margin = 65.0
        scale = min((w - 2 * margin) / span_x, (h - 2 * margin) / span_y)
        cx = (float(xs.max() + xs.min())) / 2.0
        cy = (float(ys.max() + ys.min())) / 2.0

        px = (xs - cx) * scale + w / 2.0
        py = h / 2.0 - (ys - cy) * scale

        light1 = np.array([0.35, 0.55, 0.76])
        light1 /= np.linalg.norm(light1)
        light2 = np.array([-0.55, -0.25, 0.79])
        light2 /= np.linalg.norm(light2)
        d1 = np.clip(cam_norms @ light1, 0.0, 1.0)
        d2 = np.clip(cam_norms @ light2, 0.0, 1.0)
        intensity = 0.28 + 0.56 * d1 + 0.22 * d2

        img = Image.new("RGB", (w, h), (248, 246, 238))
        draw = ImageDraw.Draw(img)
        r0, g0, b0 = [c * 255.0 for c in base_color]
        for i in range(len(cam_pts)):
            k = float(intensity[i])
            col = (
                int(min(255, r0 * k)),
                int(min(255, g0 * k)),
                int(min(255, b0 * k)),
            )
            poly = [
                (float(px[i, 0]), float(py[i, 0])),
                (float(px[i, 1]), float(py[i, 1])),
                (float(px[i, 2]), float(py[i, 2])),
            ]
            draw.polygon(poly, fill=col)

        img.save(out_png)
        return True
    except Exception as e:
        print(f"Warning in software fallback renderer: {e}", file=sys.stderr)
        return False


def render_all_views_for_model(
    model_name: str,
    csg_text: str,
    preview_dir: Path,
    mode: str = "all",
    stl_path: Path | None = None,
    base_color=(0.20, 0.45, 0.72),
):
    """Render views according to the selected mode ('all', 'quad', 'iso', 'none')."""
    if mode == "none":
        return

    def _render_one(key: str, out_png: Path) -> bool:
        cfg_cam = CAMERAS[key]
        if render_single_view(csg_text, out_png, cfg_cam["cam"], cfg_cam["proj"]):
            return True
        if stl_path is not None and stl_path.exists():
            return _render_software_view(stl_path, out_png, key, base_color=base_color)
        return False

    if mode == "iso":
        iso_path = preview_dir / f"{model_name}.png"
        if _render_one("iso", iso_path):
            print(f"  ✓ Screenshot ({model_name}): {iso_path}")
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        temp_views = {}
        for key in CAMERAS:
            t_path = tmp_p / f"{key}.png"
            _render_one(key, t_path)
            temp_views[key] = t_path

        quad_path = preview_dir / f"{model_name}_quad.png"
        build_quad_collage(temp_views, quad_path)
        print(f"  ✓ Quad-View (4-in-1 collage): {quad_path}")

        if mode == "all":
            for key, t_path in temp_views.items():
                target = preview_dir / f"{model_name}_{key}.png"
                if t_path.exists():
                    shutil.copy(t_path, target)
            print(f"  ✓ Individual views saved: {preview_dir}/{model_name}_[iso|top|front|side].png")


# ====================================================================
# MAIN CLI ENTRYPOINT
# ====================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Vertical 3.5\"/2.5\" SSD Cradle + Pi 3B & Breadboard Tray Generator (build123d)"
    )
    parser.add_argument(
        "--part",
        choices=["all", "ssd_cradle"],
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
    parser.add_argument("--sled-width", type=float, default=None, help="3.5\" sled outer width in mm")
    parser.add_argument("--clearance", type=float, default=None, help="Per-side drop-in clearance in mm")
    parser.add_argument("--length", type=float, default=None, help="Drive cradle length (Y) in mm")
    parser.add_argument("--metal-length", type=float, default=None, help="Unobstructed 3.5\" metal frame length in mm")
    parser.add_argument("--base-thickness", type=float, default=None, help="Base floor thickness in mm")
    parser.add_argument("--wall-height", type=float, default=None, help="Drive wall height above floor in mm")
    parser.add_argument("--wall-thickness", type=float, default=None, help="Drive wall thickness in mm")
    parser.add_argument("--rear-lip", type=float, default=None, help="Rear stop lip height in mm (0 = open)")
    parser.add_argument("--ssd-thickness", type=float, default=None, help="2.5\" SSD thickness in mm")
    parser.add_argument("--ssd-spine-gap", type=float, default=None, help="Gap between solid metal spine and 2.5\" SSD in mm")
    parser.add_argument("--pi-gap", type=float, default=None, help="Cable channel gap between drive wall and Pi pocket in mm")
    parser.add_argument("--pi-length", type=float, default=None, help="Raspberry Pi board length (Y) in mm")
    parser.add_argument("--pi-width", type=float, default=None, help="Raspberry Pi board width (X) in mm")
    parser.add_argument("--pi-clearance", type=float, default=None, help="Per-side Pi pocket clearance in mm")
    parser.add_argument("--bb-length", type=float, default=None, help="Breadboard length (Y) in mm")
    parser.add_argument("--bb-width", type=float, default=None, help="Breadboard width (X) in mm")
    parser.add_argument("--bb-clearance", type=float, default=None, help="Per-side breadboard pocket clearance in mm")
    parser.add_argument("--bb-ssd-margin", type=float, default=None, help="Minimum X margin between SSD cage and breadboard pocket in mm")
    parser.add_argument("--pi-bb-gap", type=float, default=None, help="Y gap between Pi and breadboard pockets in mm")
    parser.add_argument("--pocket-height", type=float, default=None, help="Pi & breadboard pocket rim height in mm")
    parser.add_argument("--lightweight", action="store_true", help="Enable filament-saving floor windows & 45° wall cutouts")

    args = parser.parse_args()

    cfg = Config()
    cli_map = {
        "sled_width": args.sled_width,
        "clearance": args.clearance,
        "cradle_length": args.length,
        "metal_frame_length": args.metal_length,
        "base_thickness": args.base_thickness,
        "wall_height": args.wall_height,
        "wall_thickness": args.wall_thickness,
        "rear_lip_height": args.rear_lip,
        "ssd_thickness": args.ssd_thickness,
        "ssd_spine_gap": args.ssd_spine_gap,
        "pi_cable_gap": args.pi_gap,
        "pi_length": args.pi_length,
        "pi_width": args.pi_width,
        "pi_clearance": args.pi_clearance,
        "breadboard_length": args.bb_length,
        "breadboard_width": args.bb_width,
        "breadboard_clearance": args.bb_clearance,
        "bb_ssd_margin": args.bb_ssd_margin,
        "pi_bb_gap": args.pi_bb_gap,
        "pocket_rim_height": args.pocket_height,
    }
    for attr, val in cli_map.items():
        if val is not None:
            setattr(cfg, attr, val)
    if args.lightweight:
        cfg.lightweight = True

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

    if args.part in ("all", "ssd_cradle"):
        print("\n[1/1] Building ssd_cradle...")
        cradle = create_ssd_cradle(cfg)
        stl_path = b_dir / "ssd_cradle.stl"
        export_stl(cradle, str(stl_path))
        print(f"  ✓ STL : {stl_path}")

        if not args.fast:
            step_path = b_dir / "ssd_cradle.step"
            export_step(cradle, str(step_path))
            print(f"  ✓ STEP: {step_path}")

        metrics_list.append(analyze_part_geometry("ssd_cradle", cradle))

        csg_text = f'color([0.20, 0.45, 0.72]) import("{stl_path.resolve()}");'
        render_all_views_for_model("ssd_cradle", csg_text, p_dir, mode=args.views, stl_path=stl_path)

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
