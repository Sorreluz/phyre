"""
OpenAir-1 — Parametric CadQuery Enclosure Starter
Generated automatically by PhyRE (PHYsical Reverse Engineering Engine).

Envelope: 340.0 mm (W) x 290.0 mm (D) x 470.0 mm (H)
Wall thickness: 1.2 mm
Notes: Sheet-metal rectilinear dual-intake tower for 2x 305x406x50mm H13 panels and top 2x3 140mm BLDC fan array.

Usage:
    pip install cadquery
    python cad_starter.py
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Envelope:
    width_mm: float = 340.0
    depth_mm: float = 290.0
    height_mm: float = 470.0
    wall_mm: float = 1.2


def build_chassis(e: Envelope = Envelope()):
    import cadquery as cq

    outer = (
        cq.Workplane("XY")
        .box(e.width_mm, e.depth_mm, e.height_mm, centered=(True, True, False))
        .edges("|Z")
        .fillet(10.0)
    )
    shell = outer.faces(">Z").shell(-e.wall_mm)

    # Bottom acoustic mounting bosses (4 corners)
    boss_dx = e.width_mm / 2.0 - 22.0
    boss_dy = e.depth_mm / 2.0 - 22.0
    bosses = (
        cq.Workplane("XY")
        .workplane(offset=e.wall_mm)
        .rect(boss_dx * 2.0, boss_dy * 2.0, forConstruction=True)
        .vertices()
        .circle(6.0)
        .extrude(10.0)
    )
    return shell.union(bosses)


if __name__ == "__main__":
    model = build_chassis()
    import cadquery as cq

    cq.exporters.export(model, "openair_1_enclosure.step")
    print("Exported openair_1_enclosure.step")
