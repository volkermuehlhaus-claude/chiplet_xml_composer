#!/usr/bin/env python
"""Write the layouts of the examples (examples/*/layout.gds) with gdstk.

A die with pads (01), a chip-to-interposer (02) and a chip-to-chip (03) connection in
ground-signal-ground form, on the GDS layers that the examples' combined.xml expects. The figures in the documentation are made from
these layouts (make_3d_images.py, make_sketches.py).

  python tools/make_example_layouts.py
"""

import datetime
import math
import os

import gdstk

EXAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")

# GDS layers: see "Prepare the layout" in doc/USAGE.md
OUTLINE, TOPMETAL2 = 39, 134
PILLAR, CAP, BUMP_DATATYPE = 500, 501, 35
GSG_Y = (185, 260, 335)      # ground, signal, ground: 75 um bump pitch


def rectangle(cell, layer, x1, y1, x2, y2):
  cell.add(gdstk.rectangle((min(x1, x2), y1), (max(x1, x2), y2), layer=layer))


def octagon(cell, layer, x, y, diameter, datatype=0):
  r = diameter / 2 / math.cos(math.pi / 8)
  cell.add(gdstk.Polygon([(x + r * math.cos(math.pi / 8 + k * math.pi / 4),
                           y + r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)],
                         layer=layer, datatype=datatype))


def add_die(cell, number, underfill, port, x1, x2, side):
  """One 420 x 400 um die: outline, underfill outline, bumps with pads on both sides, a short line
     to the port. side: +1 if its signal bumps are on the right, -1 if on the left."""
  base = 1000 * number                      # GDS layer offset of this die in combined.xml
  rectangle(cell, base + OUTLINE, x1, 60, x2, 460)
  rectangle(cell, underfill, x1, 60, x2, 460)
  x_signal, x_support = (x2 - 50, x1 + 50) if side > 0 else (x1 + 50, x2 - 50)
  for x, y in [(x_signal, y) for y in GSG_Y] + [(x_support, 110), (x_support, 410)]:
    octagon(cell, PILLAR, x, y, 44, BUMP_DATATYPE)
    octagon(cell, CAP, x, y, 44, BUMP_DATATYPE)
    octagon(cell, TOPMETAL2, x, y, 60)
    octagon(cell, base + TOPMETAL2, x, y, 60)
  # on the die's TopMetal2: signal line, two ground lines, joined behind the port
  x_port = x_signal - side * 110
  x_end = x_port - side * 60
  rectangle(cell, base + TOPMETAL2, x_signal, 250, x_port, 270)
  for y in (GSG_Y[0], GSG_Y[2]):
    rectangle(cell, base + TOPMETAL2, x_signal, y - 20, x_end, y + 20)
  rectangle(cell, base + TOPMETAL2, x_port - side * 20, GSG_Y[0], x_end, GSG_Y[2])
  rectangle(cell, port, x_port, 250, x_port - side * 20, 270)
  return x_signal


def interposer_line(cell, x1, x2):
  rectangle(cell, TOPMETAL2, x1, 250, x2, 270)
  for y in (GSG_Y[0], GSG_Y[2]):
    rectangle(cell, TOPMETAL2, x1, y - 20, x2, y + 20)


def write(folder, build):
  library = gdstk.Library("chiplet_example", unit=1e-6, precision=1e-9)
  build(library.new_cell("ASSEMBLY"))
  path = os.path.join(EXAMPLES, folder, "layout.gds")
  library.write_gds(path, timestamp=datetime.datetime(2026, 12, 11))
  print("wrote", os.path.normpath(path))


def one_die(cell):
  rectangle(cell, OUTLINE, 0, 0, 800, 520)
  x = add_die(cell, 1, 900, 201, 60, 480, +1)
  # on the interposer's TopMetal2: to a port 250 um outside the die, grounds joined behind it
  interposer_line(cell, x, 680)
  for y in (GSG_Y[0], GSG_Y[2]):
    rectangle(cell, TOPMETAL2, 680, y - 20, 740, y + 20)
  rectangle(cell, TOPMETAL2, 700, GSG_Y[0], 740, GSG_Y[2])
  rectangle(cell, 202, 680, 250, 700, 270)


def face_up(cell):
  rectangle(cell, OUTLINE, 0, 0, 800, 520)
  rectangle(cell, 1000 + OUTLINE, 190, 60, 610, 460)
  for k in range(4):                       # pads on the die's top side, and on the interposer
    for x in (215, 535):
      rectangle(cell, 1000 + TOPMETAL2, x, 95 + 90 * k, x + 50, 145 + 90 * k)
    for x in (60, 690):
      rectangle(cell, TOPMETAL2, x, 95 + 90 * k, x + 50, 145 + 90 * k)


def two_dies(cell):
  rectangle(cell, OUTLINE, 0, 0, 1180, 520)
  x_left = add_die(cell, 1, 900, 201, 60, 480, +1)
  x_right = add_die(cell, 2, 901, 202, 700, 1120, -1)
  interposer_line(cell, x_left, x_right)


if __name__ == "__main__":
  write("01_direct_bond", face_up)
  write("02_flip_chip_cupillar", one_die)
  write("03_two_dies", two_dies)
