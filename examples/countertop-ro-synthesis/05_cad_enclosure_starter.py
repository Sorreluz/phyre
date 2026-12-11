"""
OpenRO-1 Parametric Layout Starter (CadQuery)
---------------------------------------------
Demonstrates the "Code -> Physical CAD" stage of the Physical RE pipeline.
Generates a clean-room 3D assembly layout (.STEP / .STL) respecting:
  - Footprint: 198 mm (W) x 350 mm (D) x 360 mm (H)  [~7.8" x 13.8" x 14.2"]
  - Dual-chamber rear tank bay (3.5 L Raw + 1.0 L Isolated Concentrate)
  - Acoustic-isolated lower BLDC pump pocket (Shore-40A suspension clearance)
  - Side-accessible open-standard cartridge bay (2x 2.5"x10" + 1x 2012 RO)
  - Open overhanging dispense deck with HX711 load-cell recess (NO docked
    purified receptacle and NO carafe magnetic float -> clean-room FTO layout)

Usage (with cadquery installed):
    pip install cadquery
    python 05_cad_enclosure_starter.py
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class OpenRO1Dims:
    # Overall envelope (mm)
    width: float = 198.0
    depth: float = 350.0
    height: float = 360.0
    wall: float = 3.2

    # Rear dual-chamber tank bay (mm)
    tank_depth: float = 115.0
    tank_height: float = 285.0
    raw_chamber_ratio: float = 0.78  # 3.5L raw / 1.0L concentrate

    # Front open dispense deck (mm) — accommodates 1.9L borosilicate carafe (dia ~135mm, H ~245mm)
    deck_depth: float = 155.0
    deck_height: float = 26.0
    spout_clearance_h: float = 268.0
    carafe_od: float = 136.0
    carafe_h: float = 242.0

    # Lower acoustic pump vault (mm)
    pump_vault_h: float = 108.0


def build_assembly(d: OpenRO1Dims = OpenRO1Dims()):
    import cadquery as cq

    # 1. Base plinth with recessed HX711 load-cell scale pad under open carafe deck
    base = (
        cq.Workplane("XY")
        .box(d.width, d.depth, d.deck_height, centered=(True, False, False))
        .edges("|Z")
        .fillet(12.0)
    )
    # Recessed drip & load-cell weighing pad at the front (Y: 8 .. deck_depth-8)
    scale_pad_pocket = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height - 5.0)
        .center(0, d.deck_depth / 2.0)
        .circle(d.carafe_od / 2.0 + 4.0)
        .extrude(6.0)
    )
    base = base.cut(scale_pad_pocket)

    # 2. Central vertical tower housing filters (upper) + acoustic BLDC pump vault (lower)
    tower_depth = d.depth - d.deck_depth - d.tank_depth
    tower_y0 = d.deck_depth
    tower = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height)
        .center(0, tower_y0 + tower_depth / 2.0)
        .box(d.width, tower_depth, d.height - d.deck_height, centered=(True, True, False))
        .edges("|Z")
        .fillet(10.0)
    )

    # 3. Overhanging dispense head (houses 275nm UV-C LED, OLED + rotary dial, 316L SS spout)
    head_h = d.height - (d.deck_height + d.spout_clearance_h)
    head = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height + d.spout_clearance_h)
        .center(0, d.deck_depth / 2.0)
        .box(d.width, d.deck_depth + 12.0, head_h, centered=(True, True, False))
        .edges("|Z")
        .fillet(10.0)
    )

    # 4. Rear Dual-Chamber Tank (3.5L Raw + 1.0L Isolated Concentrate)
    tank_y0 = d.deck_depth + tower_depth
    raw_w = (d.width - 14.0) * d.raw_chamber_ratio
    waste_w = (d.width - 14.0) * (1.0 - d.raw_chamber_ratio)

    raw_tank = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height + 4.0)
        .center(-(d.width - 14.0) / 2.0 + raw_w / 2.0, tank_y0 + d.tank_depth / 2.0)
        .box(raw_w - 2.0, d.tank_depth - 8.0, d.tank_height, centered=(True, True, False))
        .edges("|Z")
        .fillet(8.0)
    )
    waste_tank = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height + 4.0)
        .center((d.width - 14.0) / 2.0 - waste_w / 2.0, tank_y0 + d.tank_depth / 2.0)
        .box(waste_w - 2.0, d.tank_depth - 8.0, d.tank_height, centered=(True, True, False))
        .edges("|Z")
        .fillet(8.0)
    )

    # 5. Reference 1.9L Borosilicate Glass Carafe (free-standing on load-cell deck)
    carafe = (
        cq.Workplane("XY")
        .workplane(offset=d.deck_height)
        .center(0, d.deck_depth / 2.0)
        .circle(d.carafe_od / 2.0)
        .extrude(d.carafe_h)
        .faces(">Z")
        .shell(-3.0)
    )

    assy = cq.Assembly(name="OpenRO_1_Layout")
    assy.add(base.union(tower).union(head), name="chassis", color=cq.Color("whitesmoke"))
    assy.add(raw_tank, name="raw_tank_3_5L", color=cq.Color(0.70, 0.88, 1.0, 0.45))
    assy.add(waste_tank, name="concentrate_tank_1_0L", color=cq.Color(0.95, 0.72, 0.55, 0.50))
    assy.add(carafe, name="borosilicate_carafe_1_9L", color=cq.Color(0.85, 0.96, 1.0, 0.35))
    return assy


if __name__ == "__main__":
    assembly = build_assembly()
    assembly.save("openro1_layout.step")
    print("Exported openro1_layout.step successfully.")
