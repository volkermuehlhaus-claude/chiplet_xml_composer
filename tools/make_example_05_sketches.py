"""The sketches of examples/05_thermal (images/*.svg), with the helpers of make_sketches.py.

  python tools/make_example_05_sketches.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_sketches as sk
from make_sketches import BLUE, GREY, LINE, METAL, PILLAR, PORT, SILICON, TEXT, Sketch

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "examples", "05_thermal", "images")
HOT = "#d7301f"
GREEN = "#4f9d69"


def save (sketch, name):
  sk.OUT = OUT
  sketch.save(name)


def files ():
  """Which program makes which file, from the die and the KiCad export to the temperatures"""
  s = Sketch(1180, 560)
  w, h = 236, 60

  def card (x, y, name, text, color):
    s.box(x, y, w, h, "#ffffff", "#b5bfcc", radius=6)
    s.box(x, y, 7, h, color, None)
    s.text(x + 17, y + 25, name, 14, TEXT, bold=True)
    s.text(x + 17, y + 46, text, 13, GREY)

  def program (x, y, number, name):
    s.parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="14" fill="{BLUE}"/>')
    s.text(x, y + 5, str(number), 15, "#ffffff", "middle", bold=True)
    s.text(x + 22, y + 5, name, 15, BLUE, bold=True)

  layout, stackup, heat, other = METAL, GREEN, HOT, "#9aa7b8"
  # the die, in KLayout
  s.box(10, 10, 540, 250, "#f1f3f6", "#c5ccd6", radius=10)
  s.text(24, 36, "The die, on its own", 16, TEXT, bold=True)
  card(24, 52, "T582_die.gds", "layout with 8 npn13G2 pcells", layout)
  card(24, 122, "SG13G2_die.xml", "the die's stackup", stackup)
  card(24, 192, "T582_die_powers.csv", "power per transistor", other)
  program(296, 66, 1, "KLayout: Export for Thermal")
  card(296, 88, "T582_die_thermal.gds", "a heat source per transistor", layout)
  card(296, 158, "..._thermalmap.json", "which source is which device", heat)
  s.text(296, 240, "+ .tsimcfg with the powers", 13, GREY)
  s.arrow(262, 82, 290, 112, BLUE, 2.5, 10)
  s.arrow(262, 222, 290, 196, BLUE, 2.5, 10)
  # the assembly, from KiCad
  s.box(10, 280, 540, 270, "#f1f3f6", "#c5ccd6", radius=10)
  s.text(24, 306, "The assembly, from KiCad", 16, TEXT, bold=True)
  card(24, 322, "t582_assembly.chiplet", "where the die sits, which bumps", other)
  card(24, 392, "..._interposer.gds", "interposer layout with the pillars", layout)
  card(24, 462, "interposer_IntM4TM2.xml", "the interposer's stackup", stackup)
  card(296, 392, "bump_materials_thermal.json", "thermal conductivity of bumps", other)
  # the composer
  s.box(600, 10, 570, 540, "#eef5fc", "#a9c6e6", radius=10)
  program(624, 40, 2, "Composer: Save layout, for thermal")
  for i, (name, text, color) in enumerate((("t582_assembly_thermal.gds", "die and interposer, one layout", layout),
                                          ("t582_assembly_thermal.xml", "one stackup for all", stackup),
                                          ("..._thermalmap.json", "the die's devices, renamed", heat),
                                          ("t582_assembly_thermal.tsimcfg", "heat sources with powers", other))):
    card(624, 66 + i * 70, name, text, color)
  s.arrow(555, 190, 618, 190, BLUE, 3, 12)
  s.arrow(555, 420, 590, 420, BLUE, 3, 12)
  s.line(590, 420, 590, 220, BLUE, 3)
  s.arrow(590, 220, 618, 220, BLUE, 3, 12)
  program(624, 370, 3, "setupThermal, Elmer")
  s.arrow(742, 346, 742, 400, BLUE, 3, 12)
  card(624, 404, "..._temperatures.csv", "temperature of each transistor", heat)
  s.text(624, 500, "setupThermal: choose the heat sink, then run.", 14, GREY)
  s.text(624, 522, "The temperature table names the devices: U1.npn13G2@...", 14, GREY)
  save(s, "files.svg")


def frames ():
  """One transistor on its way from the die's export into the assembly"""
  s = Sketch(1100, 380)
  s.text(250, 34, "In the die's export", 17, TEXT, "middle", bold=True)
  s.text(850, 34, "In the assembly", 17, TEXT, "middle", bold=True)

  def chip (x, mirrored, fill):
    w, h = 300, 200
    s.box(x, 60, w, h, fill, LINE, 0, None, 2)
    tx = x + (w - 115 - 26 if mirrored else 115)
    s.box(tx, 120, 26, 16, HOT, None)
    s.text(x + w / 2, 250, "seen through its back side" if mirrored else "face up, as designed", 13, GREY, "middle")
    return tx + 13, 128

  a = chip(100, False, "#eef3f8")
  b = chip(700, True, "#eef3f8")
  s.arrow(420, 160, 680, 160, BLUE, 3, 13)
  s.text(550, 140, "placed like the die's layout", 15, BLUE, "middle")
  s.text(550, 186, "mirrored, turned, moved", 14, GREY, "middle")
  rows = (("device", "npn13G2@236350,149330", "U1.npn13G2@236350,149330"),
          ("heat source layer", "202", "3202"),
          ("silicon (Activ)", "layer 1", "layer 1001, Activ of U1"),
          ("position (µm)", "233 .. 245", "535 .. 547"),
          ("power", "12.5 mW", "12.5 mW"))
  for i, (what, before, after) in enumerate(rows):
    y = 292 + i * 18
    s.text(20, y, what, 13, GREY)
    s.text(250, y, before, 13, TEXT, "middle", mono=True)
    s.text(850, y, after, 13, TEXT, "middle", mono=True)
  for at in (a, b):
    s.parts.append(f'<circle cx="{at[0]:g}" cy="{at[1]:g}" r="3" fill="#ffffff"/>')
  save(s, "frames.svg")


def heat_path ():
  """Cross section: where the heat of the transistors goes"""
  s = Sketch(1000, 500)
  x, w = 60, 880
  ip_y = 300
  die_x, die_w, die_y = 270, 460, 70
  sk.flip_chip_on(s, x, ip_y, w, die_y, die_w, die_x)
  bottom = ip_y + 9 + 36 + 60
  s.box(x - 10, bottom, w + 20, 8, BLUE, None)
  s.text(x + w / 2, bottom + 32, "heat sink: the interposer's back side at 300 K (BACKSIDEGND)", 15, BLUE, "middle")
  # the transistors: at the surface of the die's silicon, which faces down
  surface = die_y + 70
  for i in range(4):
    s.box(die_x + 200 + i * 14, surface - 7, 10, 7, HOT, None)
  s.callout(die_x + die_w + 40, die_y + 30, "transistors, at the\nsilicon surface\n(facing down)", die_x + 240, surface - 4,
            14, HOT, mono=False)
  # heat: spreads in the die's silicon, then down
  for dx in (-150, -60, 60, 150):
    s.arrow(die_x + 228 + dx * 0.15, surface - 14, die_x + 228 + dx, surface - 40, HOT, 2, 8)
  for at in (0.08, 0.3, 0.55, 0.92):
    s.arrow(die_x + die_w * at, surface + 8, die_x + die_w * at, ip_y + 20, HOT, 2.5, 10)
  s.text(die_x - 20, die_y + 40, "die silicon:\nspreads the heat", 14, GREY, "end")
  s.text(die_x - 20, surface + 30, "wiring, underfill\nand pillars:\nthe heat crosses here", 14, GREY, "end")
  save(s, "heat_path.svg")


def main ():
  files()
  frames()
  heat_path()


if __name__ == "__main__":
  main()
