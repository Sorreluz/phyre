"""Zero-dependency parametric 3D mesh generator (binary STL) for PhyRE single-source-of-truth geometry."""

from __future__ import annotations

import math
import struct
from typing import Iterable

from .generators import _detect_cad_features
from .models import PhysicalProject

Vec3 = tuple[float, float, float]
Tri = tuple[Vec3, Vec3, Vec3]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: Vec3) -> Vec3:
    length = math.hypot(v[0], v[1], v[2])
    if length < 1e-9:
        return (0.0, 0.0, 1.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def _rot_x(p: Vec3, rad: float) -> Vec3:
    c = math.cos(rad)
    s = math.sin(rad)
    # Positive rad pitches +Z (front) upward toward +Y
    return (p[0], p[1] * c + p[2] * s, -p[1] * s + p[2] * c)


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _add_box(
    tris: list[Tri],
    cx: float,
    cy: float,
    cz: float,
    sx: float,
    sy: float,
    sz: float,
    tilt_x: float = 0.0,
) -> None:
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    local = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    pts = [_add(_rot_x(p, tilt_x), (cx, cy, cz)) for p in local]
    quads = [
        (4, 5, 6, 7),  # +Z
        (1, 0, 3, 2),  # -Z
        (5, 1, 2, 6),  # +X
        (0, 4, 7, 3),  # -X
        (7, 6, 2, 3),  # +Y
        (0, 1, 5, 4),  # -Y
    ]
    for a, b, c, d in quads:
        tris.append((pts[a], pts[b], pts[c]))
        tris.append((pts[a], pts[c], pts[d]))


def _add_cylinder(
    tris: list[Tri],
    cx: float,
    cy: float,
    cz: float,
    radius: float,
    length: float,
    axis: str = "y",
    tilt_x: float = 0.0,
    segments: int = 28,
) -> None:
    """Append a closed right cylinder aligned to 'y' (vertical) or 'z' (front-back) with optional X tilt."""
    hl = length / 2.0
    ring_a: list[Vec3] = []
    ring_b: list[Vec3] = []
    for i in range(segments):
        ang = (2.0 * math.pi * i) / segments
        ca = math.cos(ang) * radius
        sa = math.sin(ang) * radius
        if axis == "z":
            pa = (ca, sa, -hl)
            pb = (ca, sa, hl)
        elif axis == "x":
            pa = (-hl, ca, sa)
            pb = (hl, ca, sa)
        else:
            pa = (ca, -hl, sa)
            pb = (ca, hl, sa)
        ring_a.append(_add(_rot_x(pa, tilt_x), (cx, cy, cz)))
        ring_b.append(_add(_rot_x(pb, tilt_x), (cx, cy, cz)))

    center_a = _add(
        _rot_x((0.0, 0.0, -hl) if axis == "z" else ((-hl, 0.0, 0.0) if axis == "x" else (0.0, -hl, 0.0)), tilt_x),
        (cx, cy, cz),
    )
    center_b = _add(
        _rot_x((0.0, 0.0, hl) if axis == "z" else ((hl, 0.0, 0.0) if axis == "x" else (0.0, hl, 0.0)), tilt_x),
        (cx, cy, cz),
    )

    for i in range(segments):
        j = (i + 1) % segments
        if axis in ("z", "x"):
            tris.append((ring_a[i], ring_a[j], ring_b[j]))
            tris.append((ring_a[i], ring_b[j], ring_b[i]))
            tris.append((center_a, ring_a[j], ring_a[i]))
            tris.append((center_b, ring_b[i], ring_b[j]))
        else:
            tris.append((ring_a[i], ring_b[j], ring_a[j]))
            tris.append((ring_a[i], ring_b[i], ring_b[j]))
            tris.append((center_a, ring_a[i], ring_a[j]))
            tris.append((center_b, ring_b[j], ring_b[i]))


def encode_binary_stl(tris: Iterable[Tri], header_label: str = "PhyRE Parametric Enclosure") -> bytes:
    """Serialize triangles to standard binary STL format (80-byte header + uint32 count + 50B/tri)."""
    tri_list = list(tris)
    header = header_label.encode("ascii", errors="ignore")[:80].ljust(80, b"\x00")
    out = bytearray(header)
    out.extend(struct.pack("<I", len(tri_list)))
    for v0, v1, v2 in tri_list:
        n = _norm(_cross(_sub(v1, v0), _sub(v2, v0)))
        out.extend(
            struct.pack(
                "<12fH",
                n[0], n[1], n[2],
                v0[0], v0[1], v0[2],
                v1[0], v1[1], v1[2],
                v2[0], v2[1], v2[2],
                0,
            )
        )
    return bytes(out)


def build_parametric_triangles(project: PhysicalProject) -> list[Tri]:
    """Generate parametric 3D triangles matching the project's verified dimensions and archetype.

    If project.geometry_primitives is populated, builds the exact product-agnostic solid assembly
    directly from those primitives (single source of truth for any physical product).
    Coordinate frame (mm): +X right, +Y up, +Z front (matches web_ui.py 3D viewer directly).
    """
    tris: list[Tri] = []

    if project.geometry_primitives:
        for p in project.geometry_primitives:
            tilt = math.radians(float(p.tilt_x_deg))
            if (p.shape or "box").lower() == "cylinder":
                _add_cylinder(
                    tris,
                    float(p.x_mm),
                    float(p.y_mm),
                    float(p.z_mm),
                    radius=max(1.0, float(p.sx_mm) / 2.0),
                    length=max(1.0, float(p.sy_mm)),
                    axis=(p.axis or "y").lower(),
                    tilt_x=tilt,
                )
            else:
                _add_box(
                    tris,
                    float(p.x_mm),
                    float(p.y_mm),
                    float(p.z_mm),
                    max(1.0, float(p.sx_mm)),
                    max(1.0, float(p.sy_mm)),
                    max(1.0, float(p.sz_mm)),
                    tilt_x=tilt,
                )
        return tris

    enc = project.enclosure
    w, d, h = float(enc.width_mm), float(enc.depth_mm), float(enc.height_mm)
    feat = _detect_cad_features(project)
    archetype = str(feat["archetype"])

    if archetype == "rotary_grinder_enclosure":
        tilt = math.radians(15.0)
        base_h = max(36.0, min(48.0, h * 0.145))
        barrel_r = min(w * 0.43, 52.0)
        barrel_len = d * 0.66
        barrel_y = -h / 2.0 + base_h + (h - base_h) * 0.56
        barrel_z = -d * 0.04

        # Weighted low-profile base pedestal + recessed cup ring
        _add_box(tris, 0.0, -h / 2.0 + base_h / 2.0, 0.0, w, base_h, d)
        # Forward-angled monolithic riser column connecting base to barrel
        _add_box(tris, 0.0, -h / 2.0 + base_h + (barrel_y - (-h / 2.0 + base_h)) * 0.46, -d * 0.06, w * 0.54, (barrel_y - (-h / 2.0 + base_h)) * 1.05, d * 0.22, tilt_x=-tilt)
        # 15-degree forward-tilted cylindrical drivetrain barrel
        _add_cylinder(tris, 0.0, barrel_y, barrel_z, barrel_r, barrel_len, axis="z", tilt_x=tilt)
        # Round knurled micrometer collar ring + flush front end-cap
        collar_offset = barrel_len * 0.5 + 11.0
        collar_y = barrel_y + math.sin(tilt) * collar_offset
        collar_z = barrel_z + math.cos(tilt) * collar_offset
        _add_cylinder(tris, 0.0, collar_y, collar_z, barrel_r * 1.06, 22.0, axis="z", tilt_x=tilt)
        # Top single-dose cylindrical bean hopper + flat lid
        hopper_z = barrel_z + barrel_len * 0.14
        hopper_y = barrel_y + barrel_r * 1.08 + 18.0
        _add_cylinder(tris, 0.0, hopper_y, hopper_z, barrel_r * 0.62, 52.0, axis="y")
        # Angled bare stainless cylindrical exit spout below front burr collar (perpendicular to 15-deg barrel)
        spout_offset = barrel_len * 0.36
        spout_y = barrel_y + math.sin(tilt) * spout_offset - barrel_r * 0.96
        spout_z = barrel_z + math.cos(tilt) * spout_offset
        _add_cylinder(tris, 0.0, spout_y, spout_z, 10.5, 42.0, axis="y", tilt_x=tilt)
        # 58mm cylindrical dosing cup seated on front base deck
        cup_r = min(w * 0.28, 30.0)
        cup_h = max(62.0, min(92.0, (spout_y - 26.0) - (-h / 2.0 + base_h)))
        _add_cylinder(tris, 0.0, -h / 2.0 + base_h + cup_h / 2.0, d * 0.25, cup_r, cup_h, axis="y")
        # Front base rotary dial
        _add_cylinder(tris, w * 0.22, -h / 2.0 + base_h * 0.5, d / 2.0 + 7.0, 10.5, 14.0, axis="z")
    elif archetype == "water_dispenser_enclosure":
        rear_d = d * 0.27
        alcove_d = d * 0.34
        tower_d = d - rear_d - alcove_d
        head_h = h * 0.22
        base_h = 26.0
        tower_z = -d / 2.0 + rear_d + tower_d / 2.0
        alcove_z = d / 2.0 - alcove_d / 2.0
        _add_box(tris, 0.0, -h / 2.0 + base_h / 2.0, 0.0, w, base_h, d)
        _add_box(tris, 0.0, 0.0, tower_z, w, h, tower_d)
        _add_box(tris, 0.0, h / 2.0 - head_h / 2.0, (tower_z - tower_d / 2.0 + d / 2.0) / 2.0, w, head_h, d - rear_d)
        _add_box(tris, 0.0, 8.0, -d / 2.0 + rear_d / 2.0, w - 12.0, h - 24.0, rear_d - 8.0)
        carafe_r = min(w * 0.31, alcove_d * 0.38)
        carafe_h = max(80.0, h - head_h - 84.0)
        _add_cylinder(tris, 0.0, -h / 2.0 + base_h + carafe_h / 2.0, alcove_z, carafe_r, carafe_h, axis="y")
    else:
        _add_box(tris, 0.0, 0.0, 0.0, w, h, d)
        _add_cylinder(tris, w * 0.28, h / 2.0 + 6.0, d * 0.32, min(16.0, w * 0.08), 12.0, axis="y")

    return tris


def build_parametric_stl_bytes(project: PhysicalProject) -> bytes:
    """Generate a binary STL mesh directly from the project's parametric dimensions and archetype."""
    tris = build_parametric_triangles(project)
    return encode_binary_stl(tris, header_label=f"PhyRE {project.project_name}")
