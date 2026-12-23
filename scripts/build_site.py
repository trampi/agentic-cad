#!/usr/bin/env python3
"""
Static Web Gallery & Parametric Customizer Site Builder.

Scans all projects under `projects/<name>/`, extracts parameter schemas from
`Config`, builds lightweight default tessellated meshes + isometric SVG
thumbnails via `build123d`, and bundles them with `web/` into a self-contained
static site (`_site/` by default) suitable for GitHub Pages or local serving.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import argparse
import base64
import functools
import hashlib
import http.server
import importlib.metadata
import importlib.util
import io
import json
import lzma
import math
import os
import re
import shutil
import socketserver
import struct
import sys
import tarfile
import urllib.request
import zipfile
import zlib
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT_DIR / "projects"
WEB_DIR = ROOT_DIR / "web"
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".avif"}
PHOTO_MAX_PX = 1600
PHOTO_THUMB_PX = 640


def _clean_markdown_text(text: str) -> str:
    """Strip basic markdown links, bold/italic markers, inline code, and LaTeX degrees for UI display."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\$([0-9.]+)\^\\circ\$", r"\1°", text)
    text = text.replace("`", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_project_docs(project_dir: Path) -> Dict[str, str]:
    """Extract display title, short summary, and creation date from README.md / SPEC.md."""
    slug = project_dir.name
    title = slug.replace("_", " ").title()
    summary = "Parametric build123d CAD project."
    created_at = ""

    spec_path = project_dir / "SPEC.md"
    if spec_path.is_file():
        m_date = re.search(
            r"\*\*Created\*\*:\s*`?(\d{4}-\d{2}-\d{2})`?",
            spec_path.read_text(encoding="utf-8"),
        )
        if m_date:
            created_at = m_date.group(1)

    for doc_name in ("README.md", "SPEC.md"):
        doc_path = project_dir / doc_name
        if not doc_path.is_file():
            continue
        lines = doc_path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            if line.startswith("# "):
                raw_title = line[2:].strip()
                raw_title = re.sub(r"^Project Specification:\s*", "", raw_title)
                title = _clean_markdown_text(raw_title)
                break
        for line in lines:
            s = line.strip()
            if (
                not s
                or s.startswith("#")
                or s.startswith(">")
                or s.startswith("---")
                or s.startswith("|")
                or s.startswith("```")
                or s.startswith("-")
            ):
                continue
            summary = _clean_markdown_text(s)
            break
        if summary:
            break

    return {"title": title, "summary": summary, "created_at": created_at}


def estimate_print_metrics(metrics: List[Dict[str, Any]], density_g_cm3: float = 1.24) -> Dict[str, Any]:
    """Estimate realistic FDM filament usage & print time (15% rectilinear infill, 2 perimeters, 0.2 mm layers)."""
    total_grams = 0.0
    total_seconds = 0.0
    has_volume = False

    for m in metrics:
        vol = max(0.0, float(m.get("volume_mm3", 0.0) or 0.0))
        if vol <= 0.0:
            continue
        has_volume = True
        b = m.get("bbox") or {}
        dx = max(0.0, float(b.get("size_x", 0.0) or 0.0))
        dy = max(0.0, float(b.get("size_y", 0.0) or 0.0))
        dz = max(0.0, float(b.get("size_z", 0.0) or 0.0))
        area = float(m.get("area_mm2", 0.0) or 0.0)
        if area <= 0.0:
            area = 2.0 * (dx * dy + dy * dz + dx * dz)

        v_shell = min(vol, 0.85 * area * 0.84)
        v_infill = 0.15 * max(0.0, vol - v_shell)
        v_extruded = v_shell + v_infill
        total_grams += (v_extruded / 1000.0) * density_g_cm3
        total_seconds += (v_shell / 5.5) + (v_infill / 9.0) + (dz / 0.2) * 0.45

    total_minutes = int(round((total_seconds + 240.0) / 60.0)) if has_volume else 0
    return {
        "est_grams": round(total_grams, 1),
        "est_minutes": total_minutes,
    }


def _truncate_recipe_text(text: str, max_len: int = 130) -> str:
    cleaned = _clean_markdown_text(text)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    if len(cleaned) <= max_len:
        return cleaned
    clipped = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{clipped}…"


def extract_print_recipe(project_dir: Path, metrics: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Parse print settings & required hardware notes from SPEC.md with clean fallbacks."""
    spec_path = project_dir / "SPEC.md"
    text = spec_path.read_text(encoding="utf-8") if spec_path.is_file() else ""
    lower = text.lower()

    # Supports
    if "optional support" in lower or "optional tree/" in lower or re.search(r"support\s*\(optional\)", lower):
        supports = "None / optional on small overhangs"
    elif "support-free" in lower or "zero unsupported overhang" in lower or "zero supports" in lower or "requiring zero supports" in lower:
        supports = "None (support-free ≤ 45°)"
    else:
        supports = "None (verify overhangs ≤ 45°)"

    # Orientation
    orientation = "Flat on Z = 0"
    for raw_line in text.splitlines():
        s = raw_line.strip()
        if re.search(r"(Print-Bed Adhesion|Print Orientation)", s, re.IGNORECASE) and ":" in s:
            val = s.split(":", 1)[1].strip()
            if val:
                orientation = _truncate_recipe_text(val, 130)
                break

    # Material
    if "wood-filled pla" in lower:
        material = "Wood-filled PLA"
    elif "petg" in lower and "pla" in lower:
        material = "PLA / PETG"
    elif "petg" in lower:
        material = "PETG"
    elif "asa" in lower:
        material = "ASA"
    elif "pla" in lower:
        material = "PLA"
    else:
        material = "PLA / PETG"

    # Layer height
    m_layer = re.search(r"`?(0\.\d{2}(?:\s*[–-]\s*0\.\d{2})?\s*mm)`?\s*(?:FDM\s*)?layer\s+height", text, re.IGNORECASE)
    if m_layer:
        layer_height = re.sub(r"\s+", " ", m_layer.group(1)).strip()
    elif "0.2 mm" in lower or "0.20 mm" in lower:
        layer_height = "0.20 mm"
    else:
        layer_height = "0.20 mm"

    # Infill & walls
    if "lightning" in lower and "infill" in lower:
        infill_walls = "Lightning infill 5–10%, 2 wall loops"
    elif "3–4 wall loops" in lower:
        infill_walls = "3–4 wall loops, minimal infill"
    elif "solid perimeters" in lower or "solid shells" in lower or "zero-infill" in lower or "zero infill" in lower:
        infill_walls = "Solid perimeters (0.4 mm nozzle, low infill)"
    else:
        infill_walls = "15% rectilinear, 2 perimeters"

    # Hardware / mounting extras
    hardware: List[str] = []
    if re.search(r"\b2\s*(?:recessed\s+|×\s*|x\s*)?m4\s+countersunk", lower) or ("m4 countersunk" in lower and "two" in lower):
        hardware.append("2× M4 countersunk screws")
    elif re.search(r"\bm([23456])\s+(?:countersunk|screw|bolt|nut)", lower):
        m_sc = re.search(r"\bm([23456])\s+(countersunk|screw|bolt|nut)", lower)
        if m_sc:
            hardware.append(f"M{m_sc.group(1)} {m_sc.group(2)}s")
    if "heat-set insert" in lower or "brass insert" in lower:
        hardware.append("Heat-set inserts")
    if "magnet" in lower:
        hardware.append("Magnets")
    if "washi" in lower and "double-sided" in lower:
        hardware.append("Washi + double-sided tape")
    elif "double-sided" in lower and "tape" in lower:
        hardware.append("Double-sided tape")
    if "helmet hanger" in lower or ("helmet" in lower and "hanger" in lower):
        hardware.append("HSW cycling helmet hanger")
    elif "honeycomb storage wall" in lower or "rostap" in lower:
        hardware.append("Honeycomb Storage Wall (HSW)")
    if not hardware:
        hardware.append("None (print-only)")

    # Key mating clearance
    clearance = ""
    for raw_line in text.splitlines():
        s = raw_line.strip()
        if s.startswith("|") and any(k in s.lower() for k in ("sliding clearance", "sliding tolerance", "dovetail clearance", "friction clearance", "prong clearance", "hole clearance", "slip-fit clearance", "pocket clearance")):
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) >= 3:
                label = _clean_markdown_text(cols[0])
                val = _clean_markdown_text(cols[2])
                if val and val != "—":
                    clearance = f"{val} {label.lower()}"
                    break

    return {
        "supports": supports,
        "orientation": orientation,
        "material": material,
        "layer_height": layer_height,
        "infill_walls": infill_walls,
        "hardware": hardware,
        "clearance": clearance,
    }


def load_project_module(model_path: Path):
    """Import a project's model.py in isolation."""
    module_name = f"cad_project_{model_path.parent.name}"
    spec = importlib.util.spec_from_file_location(module_name, model_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module from {model_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def extract_param_schema(config_cls: Any) -> List[Dict[str, Any]]:
    """
    Build UI control schema from dataclass fields on `Config`.
    Fields annotated with `metadata` take priority; if no fields have UI
    metadata, numeric/bool fields are auto-exposed with safe bounds.
    """
    if not is_dataclass(config_cls):
        return []

    all_fields = list(fields(config_cls))
    has_explicit_meta = any(bool(f.metadata) for f in all_fields)
    schema: List[Dict[str, Any]] = []

    for f in all_fields:
        meta = dict(f.metadata) if f.metadata else {}
        if has_explicit_meta and not meta:
            continue

        default_val = f.default
        if isinstance(default_val, bool):
            ctrl_type = "boolean"
        elif "choices" in meta:
            ctrl_type = "select"
        elif isinstance(default_val, int):
            ctrl_type = "integer"
        elif isinstance(default_val, float):
            ctrl_type = "number"
        else:
            continue

        entry: Dict[str, Any] = {
            "key": f.name,
            "label": meta.get("label", f.name.replace("_", " ").title()),
            "type": ctrl_type,
            "default": default_val,
            "group": meta.get("group", "Parameters"),
        }
        if "unit" in meta:
            entry["unit"] = meta["unit"]
        if "cli" in meta:
            entry["cli"] = meta["cli"]

        if ctrl_type == "select":
            entry["choices"] = list(meta["choices"])
        elif ctrl_type in ("number", "integer"):
            span = abs(default_val) if abs(default_val) > 1e-6 else 10.0
            default_min = 0.0 if default_val >= 0 else round(default_val * 2.0, 2)
            default_max = round(max(span * 2.0, default_val + 20.0), 2)
            entry["min"] = meta.get("min", default_min)
            entry["max"] = meta.get("max", default_max)
            entry["step"] = meta.get("step", 1 if ctrl_type == "integer" else 0.5)

        schema.append(entry)

    return schema


def fallback_web_parts(module: Any, cfg: Any) -> List[Dict[str, Any]]:
    """Fallback builder if a model.py has not defined `build_web_parts` yet."""
    if hasattr(module, "build_web_parts"):
        return module.build_web_parts(cfg)

    parts = []
    for attr in dir(module):
        if attr.startswith("create_") and callable(getattr(module, attr)):
            part_name = attr.removeprefix("create_")
            try:
                res = getattr(module, attr)(cfg)
            except TypeError:
                continue
            if hasattr(res, "tessellate"):
                parts.append(
                    {
                        "name": part_name,
                        "shape": res,
                        "color": (0.25, 0.45, 0.75),
                        "opacity": 1.0,
                        "printable": True,
                        "assembly_offset": (0.0, 0.0, 0.0),
                        "exploded_offset": (0.0, 0.0, 0.0),
                    }
                )
    return parts


def tessellate_parts_to_binary(
    parts: List[Dict[str, Any]], tolerance: float = 0.2
) -> Tuple[bytes, List[Dict[str, Any]], List[Tuple[List[Tuple[float, float, float]], List[Tuple[int, int, int]], Tuple[float, float, float], float]]]:
    """
    Tessellate all parts into a single packed little-endian binary stream
    (Float32 positions + Uint32 indices per part) and return metadata + raw tris.
    """
    chunks: List[bytes] = []
    part_metas: List[Dict[str, Any]] = []
    render_inputs = []

    for item in parts:
        shape = item.get("assembly_shape", item["shape"])
        verts, tris = shape.tessellate(tolerance)
        flat_verts = [coord for v in verts for coord in (float(v.X), float(v.Y), float(v.Z))]
        flat_tris = [idx for tri in tris for idx in (int(tri[0]), int(tri[1]), int(tri[2]))]

        chunks.append(struct.pack(f"<{len(flat_verts)}f", *flat_verts))
        chunks.append(struct.pack(f"<{len(flat_tris)}I", *flat_tris))

        asm_off = [float(x) for x in item.get("assembly_offset", (0.0, 0.0, 0.0))]
        exp_off = [float(x) for x in item.get("exploded_offset", asm_off)]
        color = [float(c) for c in item.get("color", (0.25, 0.45, 0.75))]
        opacity = float(item.get("opacity", 1.0))

        part_metas.append(
            {
                "name": item["name"],
                "color": color,
                "opacity": opacity,
                "printable": bool(item.get("printable", True)),
                "assembly_offset": asm_off,
                "exploded_offset": exp_off,
                "vertex_count": len(verts),
                "index_count": len(flat_tris),
            }
        )

        shifted_verts = [(v.X + asm_off[0], v.Y + asm_off[1], v.Z + asm_off[2]) for v in verts]
        render_inputs.append((shifted_verts, tris, tuple(color), opacity))

    return b"".join(chunks), part_metas, render_inputs


def _encode_png_rgb(width: int, height: int, rgb_bytes: bytearray) -> bytes:
    """Encode an RGB byte buffer (width * height * 3) as a standard PNG."""
    stride = width * 3
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        start = y * stride
        raw_rows.extend(rgb_bytes[start : start + stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def render_isometric_png(
    render_inputs: List[Tuple[List[Tuple[float, float, float]], List[Tuple[int, int, int]], Tuple[float, float, float], float]],
    width: int = 480,
    height: int = 340,
) -> bytes:
    """
    Render a lightweight shaded isometric PNG thumbnail directly from tessellated
    triangles using a pure-Python Z-buffer (zero external binary dependencies).
    """
    # Subtle dark radial gradient background matching web gallery cards
    rgb = bytearray(width * height * 3)
    cx_bg, cy_bg = width * 0.5, height * 0.45
    max_r = math.hypot(width * 0.65, height * 0.65)
    for y in range(height):
        dy = y - cy_bg
        row_off = y * width * 3
        for x in range(width):
            t = min(1.0, math.hypot(x - cx_bg, dy) / max_r)
            idx = row_off + x * 3
            rgb[idx] = int(30 - 15 * t)
            rgb[idx + 1] = int(41 - 18 * t)
            rgb[idx + 2] = int(59 - 17 * t)

    zbuf = [-1e30] * (width * height)

    az = math.radians(36.0)
    el = math.radians(28.0)
    cos_a, sin_a = math.cos(az), math.sin(az)
    cos_e, sin_e = math.cos(el), math.sin(el)

    right = (cos_a, sin_a, 0.0)
    to_cam = (sin_a * cos_e, -cos_a * cos_e, sin_e)
    up = (
        to_cam[1] * right[2] - to_cam[2] * right[1],
        to_cam[2] * right[0] - to_cam[0] * right[2],
        to_cam[0] * right[1] - to_cam[1] * right[0],
    )

    lx, ly, lz = -0.35, 0.55, 0.76
    l_norm = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_norm, ly / l_norm, lz / l_norm

    def project(pt: Tuple[float, float, float]) -> Tuple[float, float, float]:
        x, y, z = pt
        return (
            x * right[0] + y * right[1] + z * right[2],
            x * up[0] + y * up[1] + z * up[2],
            x * to_cam[0] + y * to_cam[1] + z * to_cam[2],
        )

    min_x = float("inf")
    max_x = float("-inf")
    min_y = float("inf")
    max_y = float("-inf")

    projected_parts = []
    for verts, tris, color, opacity in render_inputs:
        pverts = [project(v) for v in verts]
        for px, py, _ in pverts:
            if px < min_x: min_x = px
            if px > max_x: max_x = px
            if py < min_y: min_y = py
            if py > max_y: max_y = py
        projected_parts.append((pverts, tris, color, opacity))

    if max_x <= min_x or max_y <= min_y:
        return _encode_png_rgb(width, height, rgb)

    pad = 28.0
    scale = min((width - 2 * pad) / (max_x - min_x), (height - 2 * pad) / (max_y - min_y))
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    def to_screen(p: Tuple[float, float, float]) -> Tuple[float, float, float]:
        return (
            width * 0.5 + (p[0] - cx) * scale,
            height * 0.5 - (p[1] - cy) * scale,
            p[2],
        )

    def raster_tri(s0, s1, s2, cr, cg, cb, alpha, seen_mask=None):
        x0, y0, z0 = s0
        x1, y1, z1 = s1
        x2, y2, z2 = s2
        # Screen-space area (y points down, so front-facing has negative 2D signed area)
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if area >= -1e-5:
            return
        inv_area = 1.0 / area
        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(width - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(height - 1, int(math.ceil(max(y0, y1, y2))))
        if bx1 < bx0 or by1 < by0:
            return

        for py in range(by0, by1 + 1):
            cy_px = py + 0.5
            row_idx = py * width
            for px in range(bx0, bx1 + 1):
                cx_px = px + 0.5
                w0 = ((x1 - cx_px) * (y2 - cy_px) - (y1 - cy_px) * (x2 - cx_px)) * inv_area
                w1 = ((x2 - cx_px) * (y0 - cy_px) - (y2 - cy_px) * (x0 - cx_px)) * inv_area
                w2 = 1.0 - w0 - w1
                if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6:
                    continue
                pz = w0 * z0 + w1 * z1 + w2 * z2
                pidx = row_idx + px
                if pz > zbuf[pidx]:
                    off = pidx * 3
                    if alpha >= 0.99:
                        zbuf[pidx] = pz
                        rgb[off] = cr
                        rgb[off + 1] = cg
                        rgb[off + 2] = cb
                    else:
                        if seen_mask is not None:
                            if seen_mask[pidx]:
                                continue
                            seen_mask[pidx] = 1
                        inv_a = 1.0 - alpha
                        rgb[off] = int(rgb[off] * inv_a + cr * alpha)
                        rgb[off + 1] = int(rgb[off + 1] * inv_a + cg * alpha)
                        rgb[off + 2] = int(rgb[off + 2] * inv_a + cb * alpha)

    # Render opaque solids first, then translucent overlays sorted back-to-front
    opaque_parts = [p for p in projected_parts if p[3] >= 0.99]
    trans_parts = [p for p in projected_parts if p[3] < 0.99]

    for pverts, tris, color, opacity in opaque_parts:
        sverts = [to_screen(p) for p in pverts]
        for i0, i1, i2 in tris:
            p0, p1, p2 = pverts[i0], pverts[i1], pverts[i2]
            ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            if nz <= 1e-6:
                continue
            n_len = math.sqrt(nx * nx + ny * ny + nz * nz)
            if n_len <= 1e-9:
                continue
            diffuse = max(0.0, (nx * lx + ny * ly + nz * lz) / n_len)
            shade = 0.36 + 0.64 * diffuse
            cr = min(255, max(0, int(color[0] * 255 * shade)))
            cg = min(255, max(0, int(color[1] * 255 * shade)))
            cb = min(255, max(0, int(color[2] * 255 * shade)))
            raster_tri(sverts[i0], sverts[i1], sverts[i2], cr, cg, cb, 1.0)

    trans_tris = []
    trans_masks = [bytearray(width * height) for _ in trans_parts]
    for part_idx, (pverts, tris, color, opacity) in enumerate(trans_parts):
        sverts = [to_screen(p) for p in pverts]
        mask = trans_masks[part_idx]
        for i0, i1, i2 in tris:
            p0, p1, p2 = pverts[i0], pverts[i1], pverts[i2]
            ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            if nz <= 1e-6:
                continue
            n_len = math.sqrt(nx * nx + ny * ny + nz * nz)
            if n_len <= 1e-9:
                continue
            diffuse = max(0.0, (nx * lx + ny * ly + nz * lz) / n_len)
            shade = 0.42 + 0.58 * diffuse
            cr = min(255, max(0, int(color[0] * 255 * shade)))
            cg = min(255, max(0, int(color[1] * 255 * shade)))
            cb = min(255, max(0, int(color[2] * 255 * shade)))
            depth = (p0[2] + p1[2] + p2[2]) / 3.0
            trans_tris.append((depth, sverts[i0], sverts[i1], sverts[i2], cr, cg, cb, opacity, mask))

    trans_tris.sort(key=lambda t: t[0])
    for _, s0, s1, s2, cr, cg, cb, opacity, mask in trans_tris:
        raster_tri(s0, s1, s2, cr, cg, cb, opacity, seen_mask=mask)

    return _encode_png_rgb(width, height, rgb)


def _humanize_photo_caption(filename: str) -> str:
    """Derive a clean fallback caption from a photo filename."""
    stem = Path(filename).stem
    stem = re.sub(r"^\d+[_-]+", "", stem)
    text = re.sub(r"[_-]+", " ", stem).strip()
    if not text:
        return Path(filename).stem
    return text[0].upper() + text[1:]


def _load_photo_captions(photos_dir: Path) -> Dict[str, str]:
    """Load optional captions mapping from photos/captions.json."""
    captions_path = photos_dir / "captions.json"
    if not captions_path.is_file():
        return {}
    try:
        data = json.loads(captions_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if isinstance(v, str)}
    except (OSError, json.JSONDecodeError) as exc:
        print(f"  ! Warning: ignoring invalid {captions_path.name}: {exc}")
    return {}


def _strip_and_resize_photo(
    src_path: Path,
    out_photos: Path,
    base_stem: str,
) -> Tuple[str, str]:
    """
    EXIF-transpose, strip all metadata, convert to sRGB, and emit web-sized
    full (`<= PHOTO_MAX_PX`) and thumbnail (`<= PHOTO_THUMB_PX`) images.
    Falls back to copying verbatim when Pillow cannot decode the file.
    """
    try:
        from PIL import Image, ImageCms, ImageOps
    except ImportError:
        dest = out_photos / src_path.name
        shutil.copy2(src_path, dest)
        return src_path.name, src_path.name

    try:
        with Image.open(src_path) as im:
            im = ImageOps.exif_transpose(im)
            has_alpha = im.mode in ("RGBA", "LA") or (
                im.mode == "P" and "transparency" in im.info
            )
            src_ext = src_path.suffix.lower()

            if has_alpha:
                clean = Image.frombytes("RGBA", im.size, im.convert("RGBA").tobytes())
                out_ext = ".webp" if src_ext == ".webp" else ".png"
                save_fmt = "WEBP" if out_ext == ".webp" else "PNG"
            else:
                rgb = im.convert("RGB")
                icc = im.info.get("icc_profile")
                if icc:
                    try:
                        src_prof = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                        srgb_prof = ImageCms.createProfile("sRGB")
                        rgb = ImageCms.profileToProfile(
                            rgb, src_prof, srgb_prof, outputMode="RGB"
                        )
                    except Exception:
                        pass
                clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())
                out_ext = ".webp" if src_ext == ".webp" else ".jpg"
                save_fmt = "WEBP" if out_ext == ".webp" else "JPEG"

            resample = getattr(Image, "Resampling", Image).LANCZOS

            def _save(img: Any, dest: Path, quality: int):
                if save_fmt == "JPEG":
                    img.save(dest, format="JPEG", quality=quality, optimize=True, progressive=True)
                elif save_fmt == "WEBP":
                    img.save(dest, format="WEBP", quality=quality, method=4)
                else:
                    img.save(dest, format="PNG", optimize=True)

            full_name = f"{base_stem}{out_ext}"
            full_img = clean.copy()
            if max(full_img.size) > PHOTO_MAX_PX:
                full_img.thumbnail((PHOTO_MAX_PX, PHOTO_MAX_PX), resample)
            _save(full_img, out_photos / full_name, quality=88)

            if max(full_img.size) > PHOTO_THUMB_PX:
                thumb_name = f"{base_stem}_thumb{out_ext}"
                thumb_img = full_img.copy()
                thumb_img.thumbnail((PHOTO_THUMB_PX, PHOTO_THUMB_PX), resample)
                _save(thumb_img, out_photos / thumb_name, quality=82)
            else:
                thumb_name = full_name

            return full_name, thumb_name
    except Exception as exc:
        print(f"  ! Warning: could not optimize photo '{src_path.name}' ({exc}); copying raw file.")
        dest = out_photos / src_path.name
        shutil.copy2(src_path, dest)
        return src_path.name, src_path.name


def discover_and_bundle_photos(project_dir: Path, proj_out: Path) -> List[Dict[str, str]]:
    """Discover real-life photos under `projects/<slug>/photos/` and bundle them."""
    photos_dir = project_dir / "photos"
    if not photos_dir.is_dir():
        return []

    photo_files = sorted(
        (p for p in photos_dir.iterdir() if p.is_file() and p.suffix.lower() in PHOTO_EXTENSIONS),
        key=lambda p: p.name.lower(),
    )
    if not photo_files:
        return []

    slug = project_dir.name
    captions = _load_photo_captions(photos_dir)
    out_photos = proj_out / "photos"
    out_photos.mkdir(parents=True, exist_ok=True)

    used_stems: set[str] = set()
    bundled: List[Dict[str, str]] = []
    for src_path in photo_files:
        base_stem = src_path.stem
        if base_stem in used_stems:
            idx = 2
            while f"{base_stem}_{idx}" in used_stems:
                idx += 1
            base_stem = f"{base_stem}_{idx}"
        used_stems.add(base_stem)

        full_name, thumb_name = _strip_and_resize_photo(src_path, out_photos, base_stem)
        caption = captions.get(src_path.name, _humanize_photo_caption(src_path.name))
        bundled.append(
            {
                "url": f"projects/{slug}/photos/{full_name}",
                "thumb_url": f"projects/{slug}/photos/{thumb_name}",
                "caption": caption,
            }
        )

    return bundled


def _build_card_from_manifest(slug: str, docs: Dict[str, str], thumb_rel: str, photos: List[Dict[str, str]], geom_meta: Dict[str, Any]) -> Dict[str, Any]:
    part_metas = geom_meta["parts"]
    metrics = geom_meta["metrics"]
    printable_count = sum(1 for p in part_metas if p["printable"])
    total_vol_cm3 = round(sum(m.get("volume_mm3", 0.0) for m in metrics) / 1000.0, 1)
    est = estimate_print_metrics(metrics)
    primary_bbox = metrics[0]["bbox"] if metrics else {}
    return {
        "slug": slug,
        "title": docs["title"],
        "summary": docs["summary"],
        "created_at": docs.get("created_at", ""),
        "thumb": thumb_rel,
        "photos": photos,
        "printable_parts": printable_count,
        "param_count": len(geom_meta["schema"]),
        "volume_cm3": total_vol_cm3,
        "est_grams": est["est_grams"],
        "est_minutes": est["est_minutes"],
        "bbox": primary_bbox,
    }


def _write_project_metadata(project_dir: Path, proj_out: Path, geom_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Refresh SPEC.md, photos, and manifest.json using already-built geometry metadata."""
    slug = project_dir.name
    docs = extract_project_docs(project_dir)

    spec_src = project_dir / "SPEC.md"
    spec_dst = proj_out / "SPEC.md"
    has_spec = spec_src.is_file()
    if has_spec:
        shutil.copy2(spec_src, spec_dst)
    elif spec_dst.exists():
        spec_dst.unlink()

    out_photos = proj_out / "photos"
    if out_photos.exists():
        shutil.rmtree(out_photos)
    photos = discover_and_bundle_photos(project_dir, proj_out)

    thumb_rel = f"projects/{slug}/thumb.png"
    print_recipe = extract_print_recipe(project_dir, geom_meta["metrics"])
    project_manifest = {
        "slug": slug,
        "title": docs["title"],
        "summary": docs["summary"],
        "created_at": docs.get("created_at", ""),
        "has_spec": has_spec,
        "thumb": thumb_rel,
        "photos": photos,
        "model_url": f"projects/{slug}/model.py?v={geom_meta['model_hash']}",
        "mesh_url": f"projects/{slug}/default_mesh.bin?v={geom_meta['mesh_hash']}",
        "schema": geom_meta["schema"],
        "default_config": geom_meta["default_config"],
        "parts": geom_meta["parts"],
        "metrics": geom_meta["metrics"],
        "param_dimensions": geom_meta.get("param_dimensions", {}),
        "print_recipe": print_recipe,
        "extra_deps": geom_meta["extra_deps"],
    }
    (proj_out / "manifest.json").write_text(
        json.dumps(project_manifest, indent=2), encoding="utf-8"
    )
    return _build_card_from_manifest(slug, docs, thumb_rel, photos, geom_meta)


def build_project_bundle(project_dir: Path, out_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Generate static viewer assets and default mesh data for one project."""
    slug = project_dir.name
    model_path = project_dir / "model.py"
    proj_out = out_dir / "projects" / slug
    proj_out.mkdir(parents=True, exist_ok=True)

    module = load_project_module(model_path)
    cfg = module.Config()
    schema = extract_param_schema(module.Config)

    parts = fallback_web_parts(module, cfg)
    mesh_bytes, part_metas, svg_inputs = tessellate_parts_to_binary(parts, tolerance=0.2)

    metrics = []
    if hasattr(module, "analyze_part_geometry"):
        for item in parts:
            if item.get("printable", True):
                m = module.analyze_part_geometry(item["name"], item["shape"])
                m.setdefault("area_mm2", round(float(item["shape"].area), 1))
                metrics.append(m)

    param_dimensions = (
        module.build_web_dimensions(cfg)
        if hasattr(module, "build_web_dimensions")
        else {}
    )

    # Write static geometry files into project output folder
    shutil.copy2(model_path, proj_out / "model.py")
    (proj_out / "default_mesh.bin").write_bytes(mesh_bytes)
    mesh_hash = hashlib.sha256(mesh_bytes).hexdigest()[:10]
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()[:10]
    (proj_out / "thumb.png").write_bytes(render_isometric_png(svg_inputs))

    geom_meta = {
        "schema": schema,
        "default_config": asdict(cfg),
        "parts": part_metas,
        "metrics": metrics,
        "param_dimensions": param_dimensions,
        "extra_deps": list(getattr(module, "WEB_EXTRA_DEPS", [])),
        "model_hash": model_hash,
        "mesh_hash": mesh_hash,
    }
    card = _write_project_metadata(project_dir, proj_out, geom_meta)
    return card, geom_meta


def _short_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def load_pinned_runtime_deps(requirements_path: Path | None = None) -> Dict[str, Any]:
    """
    Parse root `requirements.txt` as the single source of truth for CAD dependency
    pins shared across local installs, CI, and the browser Pyodide worker.
    """
    req_path = requirements_path or (ROOT_DIR / "requirements.txt")
    if not req_path.is_file():
        raise FileNotFoundError(f"Missing dependency file: {req_path}")

    parsed: Dict[str, str] = {}
    for raw_line in req_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)(.+)$", line)
        if not m:
            raise ValueError(f"Invalid requirement line in {req_path}: {raw_line!r}")
        pkg = m.group(1).lower().replace("-", "_")
        spec = m.group(2).strip()
        parsed[pkg] = spec

    required = ("build123d", "nanocct", "anytree", "typing_extensions")
    missing = [pkg for pkg in required if pkg not in parsed]
    if missing:
        raise ValueError(f"Missing required pinned package(s) in {req_path}: {', '.join(missing)}")

    build123d_spec = f"build123d{parsed['build123d']}"
    nanocct_spec = f"nanocct{parsed['nanocct']}"
    anytree_spec = f"anytree{parsed['anytree']}"
    typing_extensions_spec = f"typing_extensions{parsed['typing_extensions']}"

    return {
        "build123d": build123d_spec,
        "nanocct": nanocct_spec,
        "anytree": anytree_spec,
        "typing_extensions": typing_extensions_spec,
    }


def stamp_worker_runtime_deps(
    worker_path: Path,
    runtime_deps: Dict[str, Any],
    wasm_wheels: Optional[Dict[str, str]] = None,
) -> None:
    """Stamp pinned dependency constants from `requirements.txt` into emitted cad-worker.js."""
    if not worker_path.is_file():
        raise FileNotFoundError(f"Missing emitted worker file: {worker_path}")

    wheels = wasm_wheels or {}
    replacements = {
        "BUILD123D_SPEC": json.dumps(runtime_deps["build123d"]),
        "NANOCCT_SPEC": json.dumps(runtime_deps["nanocct"]),
        "NANOCCT_CORE_WHEEL_URL": json.dumps(wheels.get("core_wheel", "")),
        "NANOCCT_STEP_WHEEL_URL": json.dumps(wheels.get("step_wheel", "")),
        "PURE_PY_BUNDLE_URL": json.dumps(wheels.get("pure_py_bundle", "")),
        "ANYTREE_SPEC": json.dumps(runtime_deps["anytree"]),
        "TYPING_EXTENSIONS_SPEC": json.dumps(runtime_deps["typing_extensions"]),
    }

    text = worker_path.read_text(encoding="utf-8")
    for const_name, js_literal in replacements.items():
        pattern = rf"^const {const_name} = .*;$"
        new_text, count = re.subn(
            pattern,
            f"const {const_name} = {js_literal};",
            text,
            flags=re.MULTILINE,
        )
        if count != 1:
            raise RuntimeError(
                f"Expected exactly 1 declaration for '{const_name}' in {worker_path}, found {count}"
            )
        text = new_text

    worker_path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Trimmed nanocct WASM wheel builder (Core geometry + lazy STEP addon)
# ---------------------------------------------------------------------------

WHEEL_CACHE_DIR = ROOT_DIR / ".cache" / "wheels"
WHEEL_TRIM_SCHEMA = 5
PURE_PY_BUNDLE_DISTS = ("build123d", "anytree", "typing_extensions")
_FIXED_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

NANOCCT_CORE_TOOLKITS = frozenset({
    "_AddOns",
    "_TKBO", "_TKBRep", "_TKBool", "_TKFeat", "_TKFillet", "_TKG2d", "_TKG3d",
    "_TKGeomAlgo", "_TKGeomBase", "_TKMath", "_TKMesh", "_TKOffset", "_TKPrim",
    "_TKShHealing", "_TKTopAlgo", "_TKernel",
})

NANOCCT_STEP_TOOLKITS = frozenset({
    "_TKDESTEP", "_TKXCAF", "_TKLCAF", "_TKXSBase", "_TKDE", "_TKCAF", "_TKCDF",
    "_TKVCAF", "_TKV3d", "_TKService", "_TKHLR", "_TKBinL", "_TKDEIGES",
})


def _read_uleb128(buf: bytes, pos: int) -> Tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _wasm_needed_dynlibs(data: bytes) -> List[str]:
    """Parse WASM `dylink.0` section (sub-section 2 = WASM_DYLINK_NEEDED)."""
    if data[:4] != b"\x00asm":
        return []
    pos = 8
    length = len(data)
    while pos < length:
        sec_id = data[pos]
        pos += 1
        sec_len, pos = _read_uleb128(data, pos)
        sec_end = pos + sec_len
        if sec_id == 0:
            name_len, p = _read_uleb128(data, pos)
            name = data[p : p + name_len].decode("utf-8", "replace")
            p += name_len
            if name == "dylink.0":
                needed: List[str] = []
                while p < sec_end:
                    sub_id = data[p]
                    p += 1
                    sub_len, p = _read_uleb128(data, p)
                    sub_end = p + sub_len
                    if sub_id == 2:
                        cnt, q = _read_uleb128(data, p)
                        for _ in range(cnt):
                            slen, q = _read_uleb128(data, q)
                            needed.append(data[q : q + slen].decode("utf-8", "replace"))
                            q += slen
                    p = sub_end
                return needed
        pos = sec_end
    return []


def _rewrite_ncollection_init(source: str) -> str:
    """Make nanocct/NCollection/__init__.py resilient to stripped & lazy-loaded toolkits."""
    out: List[str] = []
    in_instances = False
    for line in source.splitlines():
        if not in_instances:
            m_tk = re.match(r"^(import nanocct\._TK\w+.*)$", line)
            if m_tk:
                out.append("try:")
                out.append(f"    {m_tk.group(1)}")
                out.append("except ImportError:")
                out.append("    pass")
                continue
            m_pkg = re.match(r"^(import nanocct\.([A-Za-z0-9_]+) as (_m_[A-Za-z0-9_]+).*)$", line)
            if m_pkg:
                out.append("try:")
                out.append(f"    {m_pkg.group(1)}")
                out.append("except ImportError:")
                out.append(f"    {m_pkg.group(3)} = None")
                continue
            if line.strip() == "_instances = {":
                in_instances = True
                out.append("    _instances = {}")
                continue
            out.append(line)
        else:
            if line.strip() == "}":
                in_instances = False
                continue
            m_entry = re.match(r"^\s+(.+?):\s*([A-Za-z0-9_]+),\s*$", line)
            if m_entry:
                k_expr, v_name = m_entry.group(1), m_entry.group(2)
                out.append("    try:")
                out.append(f"        _instances[{k_expr}] = {v_name}")
                out.append("    except Exception:")
                out.append("        pass")
                continue
            out.append(line)
    return "\n".join(out) + "\n"


def _record_line(arcname: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    return f"{arcname},sha256={digest},{len(data)}"


def _fetch_upstream_nanocct_wasm_wheel(version: str, cache_dir: Path) -> Optional[Path]:
    """Return path to cached upstream `nanocct` WASM wheel, downloading from PyPI if needed."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = sorted(cache_dir.glob(f"nanocct-{version}-*pyemscripten*_wasm32.whl"))
    if cached:
        return cached[-1]

    meta_url = f"https://pypi.org/pypi/nanocct/{version}/json"
    try:
        with urllib.request.urlopen(meta_url, timeout=30) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
        wasm_entry = next(
            (u for u in meta.get("urls", []) if "pyemscripten" in u.get("filename", "") and u.get("filename", "").endswith(".whl")),
            None,
        )
        if not wasm_entry:
            print(f"  ! Warning: no pyemscripten WASM wheel found on PyPI for nanocct=={version}")
            return None
        dest = cache_dir / wasm_entry["filename"]
        tmp = dest.with_suffix(".whl.tmp")
        print(f"• Downloading upstream {wasm_entry['filename']} ({wasm_entry['size'] / 1048576:.1f} MB) for wheel trimming...")
        with urllib.request.urlopen(wasm_entry["url"], timeout=120) as resp:
            tmp.write_bytes(resp.read())
        tmp.replace(dest)
        return dest
    except Exception as exc:
        print(f"  ! Warning: could not fetch upstream nanocct WASM wheel ({exc}); browser will fall back to PyPI.")
        return None


def _wheel_entry_sort_key(name: str) -> Tuple[int, str]:
    """Group C++ shared libs, then nanobind extensions, then Python shims/metadata for max solid LZMA ratio."""
    if name.startswith("nanocct.libs/") and name.endswith(".so"):
        return (0, name)
    if name.endswith(".abi3.so"):
        return (1, name)
    return (2, name)


def _write_solid_whl_xz(entries: List[Tuple[str, bytes]], dest_path: Path) -> None:
    """Pack entries into a deterministic ZIP_STORED wheel and compress as a single solid .whl.xz stream."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as out_zf:
        for arcname, data in entries:
            zinfo = zipfile.ZipInfo(arcname, date_time=_FIXED_ZIP_DATE)
            zinfo.compress_type = zipfile.ZIP_STORED
            out_zf.writestr(zinfo, data)
    compressed = lzma.compress(buf.getvalue(), preset=6)
    tmp = dest_path.with_suffix(".xz.tmp")
    tmp.write_bytes(compressed)
    tmp.replace(dest_path)


def build_pure_python_bundle(
    out_dir: Path,
    runtime_deps: Dict[str, Any],
    wheel_cache_dir: Path = WHEEL_CACHE_DIR,
) -> str:
    """
    Bundle pinned pure-Python distributions (`build123d`, `anytree`, `typing_extensions`)
    into a single solid `.tar.xz` archive so cold browser boot skips `micropip` and PyPI.
    """
    collected_dists: List[Tuple[str, importlib.metadata.Distribution]] = []
    for dist_name in PURE_PY_BUNDLE_DISTS:
        spec = runtime_deps.get(dist_name, "")
        m_ver = re.search(r"==\s*([0-9A-Za-z._+-]+)", spec)
        want_ver = m_ver.group(1) if m_ver else ""
        try:
            dist = importlib.metadata.distribution(dist_name)
        except importlib.metadata.PackageNotFoundError as exc:
            print(f"  ! Warning: could not locate installed '{dist_name}' ({exc}); skipping pure_py_deps bundle.")
            return ""
        if want_ver and dist.version != want_ver:
            print(
                f"  ! Warning: local {dist_name}=={dist.version} != pinned {want_ver}; "
                "skipping pure_py_deps bundle."
            )
            return ""
        collected_dists.append((dist_name, dist))

    key_hash = hashlib.sha256(
        json.dumps(
            {
                "schema": WHEEL_TRIM_SCHEMA,
                "deps": {d: runtime_deps.get(d, "") for d in PURE_PY_BUNDLE_DISTS},
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:12]
    bundle_name = "pure_py_deps.tar.xz"
    cache_path = wheel_cache_dir / "pure_py" / f"s{WHEEL_TRIM_SCHEMA}_{key_hash}" / bundle_name

    if not cache_path.is_file():
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tar_buf = io.BytesIO()
        seen_names: set[str] = set()
        with tarfile.open(fileobj=tar_buf, mode="w") as tf:
            for dist_name, dist in sorted(collected_dists, key=lambda pair: pair[0]):
                files = sorted(dist.files or [], key=lambda p: p.as_posix())
                for f in files:
                    rel_posix = f.as_posix()
                    if (
                        "__pycache__" in rel_posix.split("/")
                        or rel_posix.startswith("..")
                        or rel_posix.startswith("/")
                        or rel_posix.endswith((".pyc", ".pyo", ".pyi"))
                        or rel_posix in seen_names
                    ):
                        continue
                    full_path = Path(str(dist.locate_file(f)))
                    if not full_path.is_file():
                        continue
                    data = full_path.read_bytes()
                    ti = tarfile.TarInfo(rel_posix)
                    ti.size = len(data)
                    ti.mtime = 0
                    ti.uid = 0
                    ti.gid = 0
                    ti.uname = ""
                    ti.gname = ""
                    ti.mode = 0o644
                    tf.addfile(ti, io.BytesIO(data))
                    seen_names.add(rel_posix)

        compressed = lzma.compress(tar_buf.getvalue(), preset=6)
        tmp = cache_path.with_suffix(".xz.tmp")
        tmp.write_bytes(compressed)
        tmp.replace(cache_path)

    wheels_out = out_dir / "wheels"
    wheels_out.mkdir(parents=True, exist_ok=True)
    dst = wheels_out / bundle_name
    shutil.copy2(cache_path, dst)
    bundle_hash = _short_sha256(dst)
    print(f"• Emitted pure-Python bundle: {bundle_name}={dst.stat().st_size / 1048576:.2f} MB")
    return f"./wheels/{bundle_name}?v={bundle_hash}"


def build_trimmed_nanocct_wheels(
    out_dir: Path,
    runtime_deps: Dict[str, Any],
    wheel_cache_dir: Path = WHEEL_CACHE_DIR,
) -> Dict[str, str]:
    """
    Split the upstream `nanocct` WASM wheel into solid LZMA-compressed `ZIP_STORED` archives:
      1. Core geometry wheel (`_site/wheels/nanocct-<ver>-...whl.xz`): 16 modeling toolkits,
         zero `.pyi` stubs, resilient `NCollection/__init__.py` (~8.9 MB vs ~28.4 MB upstream).
      2. Lazy STEP addon wheel (`_site/wheels/nanocct_step-<ver>-...whl.xz`): STEP/XCAF toolkits
         loaded on demand only when the user exports a `.step` file (~5.4 MB).
    """
    spec = runtime_deps.get("nanocct", "")
    m_ver = re.search(r"==\s*([0-9A-Za-z._+-]+)", spec)
    if not m_ver:
        return {}
    version = m_ver.group(1)

    upstream_whl = _fetch_upstream_nanocct_wasm_wheel(version, wheel_cache_dir)
    if upstream_whl is None or not upstream_whl.is_file():
        return {}

    upstream_sha = _short_sha256(upstream_whl)
    core_name = f"{upstream_whl.name}.xz"
    step_name = f"{re.sub(r'^nanocct-', 'nanocct_step-', upstream_whl.name)}.xz"

    trim_key = f"s{WHEEL_TRIM_SCHEMA}_{upstream_sha}"
    trimmed_cache = wheel_cache_dir / "trimmed" / trim_key
    cached_core = trimmed_cache / core_name
    cached_step = trimmed_cache / step_name

    if not (cached_core.is_file() and cached_step.is_file()):
        trimmed_cache.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(upstream_whl, "r") as zf:
            names = sorted(zf.namelist(), key=_wheel_entry_sort_key)
            lib_by_base = {
                n.rsplit("/", 1)[-1]: n for n in names if n.startswith("nanocct.libs/") and n.endswith(".so")
            }
            deps_map: Dict[str, List[str]] = {}
            for n in names:
                if n.endswith(".so"):
                    deps_map[n] = [
                        lib_by_base[d] for d in _wasm_needed_dynlibs(zf.read(n)) if d in lib_by_base
                    ]

            def _closure(toolkits: frozenset[str]) -> set[str]:
                files: set[str] = set()
                stack = [f"nanocct/{tk}.abi3.so" for tk in toolkits if f"nanocct/{tk}.abi3.so" in deps_map]
                while stack:
                    cur = stack.pop()
                    if cur in files:
                        continue
                    files.add(cur)
                    for dep in deps_map.get(cur, ()):
                        if dep not in files:
                            stack.append(dep)
                return files

            core_sos = _closure(NANOCCT_CORE_TOOLKITS)
            step_sos = _closure(NANOCCT_CORE_TOOLKITS | NANOCCT_STEP_TOOLKITS) - core_sos

            # Map OCCT subpackage/module -> toolkit by scanning shim .py imports
            # Handles both package dirs (`nanocct/<Pkg>/__init__.py`) and single-file shims (`nanocct/<Pkg>.py`).
            TOP_LEVEL_CORE_PY = {"__init__.py", "_templates.py", "all.py"}
            pkg_to_tk: Dict[str, str] = {}
            for n in names:
                if n.startswith("nanocct/") and n.endswith(".py"):
                    parts = n.split("/")
                    if len(parts) == 2 and parts[1] in TOP_LEVEL_CORE_PY:
                        continue
                    pkg = parts[1][:-3] if len(parts) == 2 else parts[1]
                    if pkg == "NCollection":
                        continue
                    if pkg not in pkg_to_tk:
                        m_tk = re.search(r"from nanocct\.(_[A-Za-z0-9_]+)", zf.read(n).decode("utf-8", "replace"))
                        if m_tk:
                            pkg_to_tk[pkg] = m_tk.group(1)

            dist_info_prefix = next((n.split("/", 1)[0] for n in names if ".dist-info/" in n), f"nanocct-{version}.dist-info")
            wheel_meta_text = zf.read(f"{dist_info_prefix}/WHEEL").decode("utf-8")

            # 1. Write trimmed core wheel (.whl.xz)
            core_entries: List[Tuple[str, bytes]] = []
            core_records: List[str] = []
            for n in names:
                if n.endswith(".pyi") or n == f"{dist_info_prefix}/RECORD":
                    continue
                if n.endswith(".so"):
                    if n not in core_sos:
                        continue
                    data = zf.read(n)
                elif n == "nanocct/NCollection/__init__.py":
                    data = _rewrite_ncollection_init(zf.read(n).decode("utf-8")).encode("utf-8")
                elif n.startswith("nanocct/") and n.endswith(".py"):
                    parts = n.split("/")
                    if not (len(parts) == 2 and parts[1] in TOP_LEVEL_CORE_PY):
                        pkg = parts[1][:-3] if len(parts) == 2 else parts[1]
                        if pkg != "NCollection":
                            tk = pkg_to_tk.get(pkg)
                            if tk and tk not in NANOCCT_CORE_TOOLKITS:
                                continue
                    data = zf.read(n)
                elif n.startswith(f"{dist_info_prefix}/") or n == "nanocct/py.typed":
                    data = zf.read(n)
                else:
                    continue
                core_entries.append((n, data))
                core_records.append(_record_line(n, data))
            rec_name = f"{dist_info_prefix}/RECORD"
            core_records.append(f"{rec_name},,")
            core_entries.append((rec_name, ("\n".join(core_records) + "\n").encode("utf-8")))
            _write_solid_whl_xz(core_entries, cached_core)

            # 2. Write lazy STEP addon wheel (.whl.xz)
            step_dist = f"nanocct_step-{version}.dist-info"
            step_entries: List[Tuple[str, bytes]] = []
            step_records: List[str] = []
            for n in names:
                if n.endswith(".pyi"):
                    continue
                if n.endswith(".so"):
                    if n not in step_sos:
                        continue
                    data = zf.read(n)
                elif n.startswith("nanocct/") and n.endswith(".py"):
                    parts = n.split("/")
                    if len(parts) == 2 and parts[1] in TOP_LEVEL_CORE_PY:
                        continue
                    pkg = parts[1][:-3] if len(parts) == 2 else parts[1]
                    if pkg == "NCollection":
                        continue
                    tk = pkg_to_tk.get(pkg)
                    if tk not in NANOCCT_STEP_TOOLKITS:
                        continue
                    data = zf.read(n)
                else:
                    continue
                step_entries.append((n, data))
                step_records.append(_record_line(n, data))

            step_metadata = (
                "Metadata-Version: 2.1\n"
                "Name: nanocct-step\n"
                f"Version: {version}\n"
                "Summary: Lazy-loaded STEP/XCAF toolkits split from nanocct for browser WASM.\n"
            ).encode("utf-8")
            step_wheel_bytes = wheel_meta_text.encode("utf-8")
            for meta_name, meta_bytes in (
                (f"{step_dist}/METADATA", step_metadata),
                (f"{step_dist}/WHEEL", step_wheel_bytes),
            ):
                step_entries.append((meta_name, meta_bytes))
                step_records.append(_record_line(meta_name, meta_bytes))

            step_rec_name = f"{step_dist}/RECORD"
            step_records.append(f"{step_rec_name},,")
            step_entries.append((step_rec_name, ("\n".join(step_records) + "\n").encode("utf-8")))
            _write_solid_whl_xz(step_entries, cached_step)

    wheels_out = out_dir / "wheels"
    wheels_out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached_core, wheels_out / core_name)
    shutil.copy2(cached_step, wheels_out / step_name)

    core_hash = _short_sha256(wheels_out / core_name)
    step_hash = _short_sha256(wheels_out / step_name)
    orig_mb = upstream_whl.stat().st_size / 1048576
    core_mb = (wheels_out / core_name).stat().st_size / 1048576
    step_mb = (wheels_out / step_name).stat().st_size / 1048576
    print(
        f"• Emitted trimmed WASM wheels (.whl.xz): core={core_mb:.2f} MB (was {orig_mb:.2f} MB, "
        f"-{(1 - core_mb / orig_mb) * 100:.0f}%), lazy STEP addon={step_mb:.2f} MB"
    )
    return {
        "core_wheel": f"./wheels/{core_name}?v={core_hash}",
        "step_wheel": f"./wheels/{step_name}?v={step_hash}",
    }


def load_default_pyodide_version(runtime_config_path: Path | None = None) -> str:
    """Read `DEFAULT_PYODIDE_VERSION` from `web/runtime-config.js`."""
    rc_path = runtime_config_path or (WEB_DIR / "runtime-config.js")
    if not rc_path.is_file():
        raise FileNotFoundError(f"Missing runtime config file: {rc_path}")
    text = rc_path.read_text(encoding="utf-8")
    m = re.search(
        r'^export\s+const\s+DEFAULT_PYODIDE_VERSION\s*=\s*["\']([^"\']+)["\']\s*;',
        text,
        flags=re.MULTILINE,
    )
    if not m:
        raise ValueError(f"Could not locate DEFAULT_PYODIDE_VERSION in {rc_path}")
    return m.group(1)


def stamp_frontend_asset_hashes(out_dir: Path) -> None:
    """Stamp content-hash query parameters onto emitted frontend JS/CSS assets."""
    runtime_config_path = out_dir / "runtime-config.js"
    styles_path = out_dir / "styles.css"
    viewer_path = out_dir / "viewer.js"
    worker_path = out_dir / "cad-worker.js"
    app_path = out_dir / "app.js"
    index_path = out_dir / "index.html"

    rc_hash = _short_sha256(runtime_config_path) if runtime_config_path.is_file() else None

    if worker_path.is_file() and rc_hash:
        worker_text = worker_path.read_text(encoding="utf-8")
        worker_text = re.sub(
            r'(["\'])\./runtime-config\.js(?:\?v=[^"\']+)?\1',
            f'"./runtime-config.js?v={rc_hash}"',
            worker_text,
        )
        worker_path.write_text(worker_text, encoding="utf-8")

    if app_path.is_file():
        app_text = app_path.read_text(encoding="utf-8")
        if rc_hash:
            app_text = re.sub(
                r'(["\'])\./runtime-config\.js(?:\?v=[^"\']+)?\1',
                f'"./runtime-config.js?v={rc_hash}"',
                app_text,
            )
        if viewer_path.is_file():
            v_hash = _short_sha256(viewer_path)
            app_text = re.sub(
                r'(["\'])\./viewer\.js(?:\?v=[^"\']+)?\1',
                f'"./viewer.js?v={v_hash}"',
                app_text,
            )
        if worker_path.is_file():
            w_hash = _short_sha256(worker_path)
            app_text = re.sub(
                r'(["\'])\./cad-worker\.js(?:\?v=[^"\']+)?\1',
                f'"./cad-worker.js?v={w_hash}"',
                app_text,
            )
        app_path.write_text(app_text, encoding="utf-8")

    if index_path.is_file():
        index_text = index_path.read_text(encoding="utf-8")
        if styles_path.is_file():
            s_hash = _short_sha256(styles_path)
            index_text = re.sub(
                r'(["\'])\./styles\.css(?:\?v=[^"\']+)?\1',
                f'"./styles.css?v={s_hash}"',
                index_text,
            )
        if app_path.is_file():
            a_hash = _short_sha256(app_path)
            index_text = re.sub(
                r'(["\'])\./app\.js(?:\?v=[^"\']+)?\1',
                f'"./app.js?v={a_hash}"',
                index_text,
            )
        index_path.write_text(index_text, encoding="utf-8")


DEFAULT_CACHE_DIR = ROOT_DIR / ".cache" / "site_build"
CACHE_FORMAT_VERSION = 5


def compute_project_hashes(project_dir: Path, runtime_deps: Dict[str, str]) -> Tuple[str, str]:
    """Compute separate (geom_hash, meta_hash) SHA-256 digests for one project.

    - geom_hash covers model.py, runtime_deps, and CACHE_FORMAT_VERSION (triggers build123d).
    - meta_hash covers README.md, SPEC.md, and photos/* (metadata/photos refresh only).
    """
    gh = hashlib.sha256()
    gh.update(f"cache_format={CACHE_FORMAT_VERSION}\n".encode("utf-8"))
    gh.update(f"slug={project_dir.name}\n".encode("utf-8"))
    gh.update(json.dumps(runtime_deps, sort_keys=True).encode("utf-8"))
    gh.update((project_dir / "model.py").read_bytes())

    mh = hashlib.sha256()
    for rel_name in ("README.md", "SPEC.md"):
        fp = project_dir / rel_name
        mh.update(f"\n--file:{rel_name}--\n".encode("utf-8"))
        mh.update(fp.read_bytes() if fp.is_file() else b"<missing>")

    photos_dir = project_dir / "photos"
    mh.update(b"\n--photos--\n")
    if photos_dir.is_dir():
        for pf in sorted(p for p in photos_dir.iterdir() if p.is_file()):
            mh.update(f"{pf.name}\0".encode("utf-8"))
            mh.update(pf.read_bytes())

    return gh.hexdigest(), mh.hexdigest()


def _read_cached_hashes(entry_dir: Path) -> Optional[Dict[str, str]]:
    hash_file = entry_dir / "input_hash"
    if not hash_file.is_file():
        return None
    try:
        data = json.loads(hash_file.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "geom_hash" in data and "meta_hash" in data:
            return data
    except Exception:
        return None
    return None


def _save_cached_project(
    cache_dir: Path,
    slug: str,
    geom_hash: str,
    meta_hash: str,
    out_dir: Path,
    card: Dict[str, Any],
    geom_meta: Dict[str, Any],
) -> None:
    """Replace any existing cache entry for `slug` with a single fresh entry."""
    entry_dir = cache_dir / slug
    if entry_dir.exists():
        shutil.rmtree(entry_dir)
    entry_dir.mkdir(parents=True, exist_ok=True)

    shutil.copytree(out_dir / "projects" / slug, entry_dir / "bundle")
    (entry_dir / "geom_meta.json").write_text(json.dumps(geom_meta, indent=2), encoding="utf-8")
    (entry_dir / "card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    # Write input_hash last so a partial write can never appear valid
    (entry_dir / "input_hash").write_text(
        json.dumps({"geom_hash": geom_hash, "meta_hash": meta_hash}),
        encoding="utf-8",
    )


def _copy_bundle(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.parent.mkdir(parents=True, exist_ok=True)
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)


def _build_project_worker(args: Tuple[str, str]) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """Top-level worker function for ProcessPoolExecutor cold/miss rebuilds."""
    project_dir_str, out_dir_str = args
    project_dir = Path(project_dir_str)
    out_dir = Path(out_dir_str)
    card, geom_meta = build_project_bundle(project_dir, out_dir)
    return project_dir.name, card, geom_meta


def build_site(out_dir: Path, cache_dir: Optional[Path] = DEFAULT_CACHE_DIR, use_cache: bool = True) -> Path:
    """Build the complete static site into `out_dir` with split geom/meta caching & parallel rebuilds."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    runtime_deps = load_pinned_runtime_deps()
    runtime_deps["pyodide"] = load_default_pyodide_version()

    wasm_wheels = build_trimmed_nanocct_wheels(out_dir, runtime_deps)
    pure_py_bundle = build_pure_python_bundle(out_dir, runtime_deps)
    if pure_py_bundle:
        wasm_wheels["pure_py_bundle"] = pure_py_bundle

    # Copy shared web frontend
    if not WEB_DIR.is_dir():
        raise FileNotFoundError(f"Missing shared web frontend directory: {WEB_DIR}")
    for item in WEB_DIR.iterdir():
        target = out_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
    stamp_worker_runtime_deps(out_dir / "cad-worker.js", runtime_deps, wasm_wheels=wasm_wheels)
    stamp_frontend_asset_hashes(out_dir)

    if use_cache and cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)

    cards_by_slug: Dict[str, Dict[str, Any]] = {}
    ordered_slugs: List[str] = []
    geom_misses: List[Tuple[Path, Optional[str], Optional[str]]] = []
    hits = 0
    meta_refreshes = 0

    for project_dir in sorted(PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir():
            continue
        model_path = project_dir / "model.py"
        if not model_path.is_file():
            continue
        if re.search(r"^WEB_HIDDEN\s*=\s*True\b", model_path.read_text(encoding="utf-8"), re.MULTILINE):
            print(f"• Skipping hidden project '{project_dir.name}' (WEB_HIDDEN = True)")
            continue

        slug = project_dir.name
        ordered_slugs.append(slug)

        if not (use_cache and cache_dir is not None):
            geom_misses.append((project_dir, None, None))
            continue

        geom_hash, meta_hash = compute_project_hashes(project_dir, runtime_deps)
        entry_dir = cache_dir / slug
        cached_hashes = _read_cached_hashes(entry_dir)
        bundle_dir = entry_dir / "bundle"
        card_file = entry_dir / "card.json"
        geom_meta_file = entry_dir / "geom_meta.json"

        if (
            cached_hashes is not None
            and bundle_dir.is_dir()
            and card_file.is_file()
            and geom_meta_file.is_file()
            and cached_hashes["geom_hash"] == geom_hash
        ):
            proj_out = out_dir / "projects" / slug
            _copy_bundle(bundle_dir, proj_out)

            if cached_hashes["meta_hash"] == meta_hash:
                hits += 1
                cards_by_slug[slug] = json.loads(card_file.read_text(encoding="utf-8"))
                print(f"• Reused cached bundle for '{slug}' (geom={geom_hash[:10]}, meta={meta_hash[:10]})")
            else:
                meta_refreshes += 1
                geom_meta = json.loads(geom_meta_file.read_text(encoding="utf-8"))
                card = _write_project_metadata(project_dir, proj_out, geom_meta)
                _save_cached_project(cache_dir, slug, geom_hash, meta_hash, out_dir, card, geom_meta)
                cards_by_slug[slug] = card
                print(f"• Refreshed metadata/photos for '{slug}' (reused cached geometry)")
            continue

        if entry_dir.exists():
            shutil.rmtree(entry_dir)
            print(f"• Cache invalidated for '{slug}' (geometry hash changed -> rebuilding)")
        geom_misses.append((project_dir, geom_hash, meta_hash))

    # Build geometry misses (in parallel when >= 2 projects miss)
    rebuilds = len(geom_misses)
    if rebuilds == 1:
        project_dir, geom_hash, meta_hash = geom_misses[0]
        slug = project_dir.name
        print(f"• Building static bundle for project '{slug}'...")
        card, geom_meta = build_project_bundle(project_dir, out_dir)
        cards_by_slug[slug] = card
        if use_cache and cache_dir is not None and geom_hash and meta_hash:
            _save_cached_project(cache_dir, slug, geom_hash, meta_hash, out_dir, card, geom_meta)
        print(
            f"  ✓ {card['slug']}: {card['param_count']} controls, "
            f"{card['printable_parts']} printable part(s), {card['volume_cm3']} cm³, "
            f"{len(card['photos'])} photo(s)"
        )
    elif rebuilds > 1:
        max_workers = max(1, min(rebuilds, os.cpu_count() or 2))
        print(f"• Building {rebuilds} project(s) in parallel (workers={max_workers})...")
        hash_map = {p.name: (gh, mh) for p, gh, mh in geom_misses}
        tasks = [(str(p), str(out_dir)) for p, _, _ in geom_misses]
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            for slug, card, geom_meta in pool.map(_build_project_worker, tasks):
                cards_by_slug[slug] = card
                gh, mh = hash_map[slug]
                if use_cache and cache_dir is not None and gh and mh:
                    _save_cached_project(cache_dir, slug, gh, mh, out_dir, card, geom_meta)
                print(
                    f"  ✓ {card['slug']}: {card['param_count']} controls, "
                    f"{card['printable_parts']} printable part(s), {card['volume_cm3']} cm³, "
                    f"{len(card['photos'])} photo(s)"
                )

    project_cards = sorted(
        (cards_by_slug[s] for s in ordered_slugs),
        key=lambda c: (c.get("created_at", ""), c["slug"]),
        reverse=True,
    )

    # Prune cache entries for deleted or hidden projects
    active_slugs = set(ordered_slugs)
    if use_cache and cache_dir is not None and cache_dir.is_dir():
        for entry in list(cache_dir.iterdir()):
            if entry.is_dir() and entry.name not in active_slugs:
                shutil.rmtree(entry)
                print(f"• Pruned stale cache entry '{entry.name}'")

    site_manifest = {
        "repo_title": "Parametric CAD Showcase",
        "repo_subtitle": "Single-source Python (build123d) models — instant 3D preview & client-side WASM customizer.",
        "runtime_deps": runtime_deps,
        "wasm_wheels": wasm_wheels,
        "projects": project_cards,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(site_manifest, indent=2), encoding="utf-8"
    )
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    cache_summary = (
        f" (cache: {hits} hit, {meta_refreshes} meta-only, {rebuilds} rebuilt)"
        if use_cache
        else " (cache disabled)"
    )
    print(f"\n✔ Static site built in '{out_dir}/' ({len(project_cards)} projects){cache_summary}")
    return out_dir


def serve_directory(directory: Path, port: int):
    """Serve the built static site over local HTTP for previewing."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Serving '{directory}/' at http://localhost:{port}/ (or http://127.0.0.1:{port}/) (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped server.")


def main():
    parser = argparse.ArgumentParser(
        description="Build static GitHub Pages gallery & parametric 3D viewer."
    )
    parser.add_argument("--out", default="_site", help="Output directory (default: _site)")
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR), help="Per-project cache directory (default: .cache/site_build)")
    parser.add_argument("--no-cache", action="store_true", help="Disable per-project build cache")
    parser.add_argument("--serve", action="store_true", help="Start local HTTP server after build")
    parser.add_argument("--port", type=int, default=8000, help="HTTP server port (default: 8000)")
    args = parser.parse_args()

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = ROOT_DIR / out_dir

    cache_dir = Path(args.cache_dir)
    if not cache_dir.is_absolute():
        cache_dir = ROOT_DIR / cache_dir

    build_site(out_dir, cache_dir=cache_dir, use_cache=not args.no_cache)
    if args.serve:
        serve_directory(out_dir, args.port)


if __name__ == "__main__":
    main()
