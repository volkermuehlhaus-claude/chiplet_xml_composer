#!/usr/bin/env python
"""Draw the sketches in the documentation (doc/images/*.svg).

Plain SVG, written with the few helpers below. layer_numbers.svg is drawn from the layout of
example 03, so run make_example_layouts.py first if that has changed.

  python tools/make_sketches.py
"""

import os
from html import escape

import gdstk

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "doc", "images")

SILICON, OXIDE, PASSIVE, UNDERFILL = "#c3d2e6", "#e6f0f5", "#bfe3ea", "#f7e6ae"
METAL, PILLAR, SOLDER, PORT = "#f0a132", "#c8622f", "#c9ced6", "#e0115f"
LINE, TEXT, GREY, BLUE = "#5a6b85", "#1f2933", "#6b7785", "#1f5fae"
FONT = "Segoe UI, Helvetica, Arial, sans-serif"


class Sketch:
  def __init__(self, width, height):
    self.width, self.height, self.parts = width, height, []
    self.box(0, 0, width, height, "#ffffff", None)

  def box(self, x, y, w, h, fill, stroke=LINE, radius=0, dash=None, stroke_width=1):
    self.parts.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"'
                      + (f' stroke="{stroke}" stroke-width="{stroke_width:g}"' if stroke else "")
                      + (f' rx="{radius}"' if radius else "")
                      + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

  def polygon(self, points, fill, stroke=None, opacity=1, dash=None):
    self.parts.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in points) + f'" fill="{fill}"'
                      + (f' stroke="{stroke}"' if stroke else "") + (f' fill-opacity="{opacity}"' if opacity < 1 else "")
                      + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

  def line(self, x1, y1, x2, y2, color=LINE, width=1.5, dash=None):
    self.parts.append(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{color}" stroke-width="{width:g}"'
                      + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

  def text(self, x, y, text, size=15, color=TEXT, anchor="start", bold=False, mono=False):
    for i, row in enumerate(text.split("\n")):
      self.parts.append(f'<text x="{x:g}" y="{y + i * size * 1.3:g}" font-family="'
                        + ("Consolas, Menlo, monospace" if mono else FONT)
                        + f'" font-size="{size:g}" fill="{color}" text-anchor="{anchor}"'
                        + (' font-weight="bold"' if bold else "") + f">{escape(row)}</text>")

  def arrow(self, x1, y1, x2, y2, color=LINE, width=2, head=9, both=False):
    self.line(x1, y1, x2, y2, color, width)
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    for x, y, s in [(x2, y2, 1)] + ([(x1, y1, -1)] if both else []):
      bx, by = x - s * ux * head, y - s * uy * head
      self.polygon([(x, y), (bx - uy * head / 2, by + ux * head / 2), (bx + uy * head / 2, by - ux * head / 2)], color)

  def callout(self, x, y, text, to_x, to_y, size=14, color=BLUE, anchor="start", mono=True):
    """text with a line to a dot at (to_x, to_y)"""
    self.line(x - 6 if anchor == "start" else x + 6, y - size * 0.35, to_x, to_y, color, 1.3)
    self.parts.append(f'<circle cx="{to_x:g}" cy="{to_y:g}" r="3.5" fill="{color}"/>')
    self.text(x, y, text, size, color, anchor, mono=mono)

  def dimension(self, x, y1, y2, text, side=1, color=TEXT, size=14):
    """vertical dimension arrow between two heights, text to the right (side 1) or left (-1)"""
    if abs(y2 - y1) > 14:
      self.arrow(x, y1, x, y2, color, 1.3, 7, both=True)
    else:
      self.line(x, y1, x, y2, color, 3)
    for y in (y1, y2):
      self.line(x - 7, y, x + 7, y, color, 1.3)
    self.text(x + side * 11, (y1 + y2) / 2 + size * 0.35, text, size, color, "start" if side > 0 else "end")

  def save(self, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
      f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
              f'width="{self.width}" height="{self.height}">\n' + "\n".join(self.parts) + "\n</svg>\n")
    print("wrote", os.path.normpath(path))


def die(s, x, y, w, flipped, h_si=70, h_ox=46, h_pas=9, label=True, size=14):
  """Cross section of a die, (x, y) its top left corner; returns its height."""
  order = [(h_pas, PASSIVE), (h_ox, OXIDE), (h_si, SILICON)]
  if flipped:
    tops = [y + h_si + h_ox, y + h_si, y]
    metal_y = [y + h_si + 5, y + h_si + 18, y + h_si + h_ox - 12]
  else:
    tops = [y, y + h_pas, y + h_pas + h_ox]
    metal_y = [y + h_pas + h_ox - 9, y + h_pas + h_ox - 23, y + h_pas + 4]
  for (h, fill), top in zip(order, tops):
    s.box(x, top, w, h, fill)
  s.box(x + w * 0.18, metal_y[0], w * 0.22, 4, METAL, None)
  s.box(x + w * 0.5, metal_y[0], w * 0.30, 4, METAL, None)
  s.box(x + w * 0.3, metal_y[1], w * 0.35, 5, METAL, None)
  for at in (0.12, 0.43, 0.74):
    s.box(x + w * at, metal_y[2], w * 0.14, 8, METAL, None)
  if label:
    s.text(x + w / 2, tops[2] + h_si / 2 + 5, "silicon", size, GREY, "middle")
  return h_pas + h_ox + h_si


def interposer(s, x, y, w, h_si=60, h_ox=36, h_pas=9, label="interposer", pads=()):
  s.box(x, y, w, h_pas, PASSIVE)
  s.box(x, y + h_pas, w, h_ox, OXIDE)
  s.box(x, y + h_pas + h_ox, w, h_si, SILICON)
  for px, pw in pads:
    s.box(px, y + h_pas + 4, pw, 8, METAL, None)
  s.text(x + w / 2, y + h_pas + h_ox + h_si / 2 + 5, label, 14, GREY, "middle")


def flip_chip_on(s, x, y, w, die_y, die_w, die_x):
  """interposer at y, die (flipped) with its bottom at y - gap; bumps between; die_y its top"""
  height = 70 + 46 + 9
  gap_top = die_y + height
  s.box(die_x, gap_top, die_w, y - gap_top, UNDERFILL)
  centers = [die_x + die_w * (at + 0.07) for at in (0.12, 0.43, 0.74)]
  interposer(s, x, y, w, pads=[(c - die_w * 0.07, die_w * 0.14) for c in centers])
  die(s, die_x, die_y, die_w, True)
  for c in centers:
    pw = die_w * 0.10
    top, bottom = die_y + 70 + 46 - 12 + 8, y + 9 + 4
    split = top + (bottom - top) * 0.40
    s.box(c - pw / 2, top, pw, split - top, SOLDER, None)
    s.box(c - pw / 2, split, pw, bottom - split, PILLAR, None)


# ---------------------------------------------------------------------------------------------

def overview():
  s = Sketch(1000, 480)
  rows = ((20, 90, "Interposer stackup", "the XML of this technology"),
          (124, 90, "Die stackup", "the XML of each die technology"),
          (228, 84, "Assembly (.chiplet)", "which dies, and how mounted"),
          (326, 84, "Bumps", "heights and materials"))
  for y, h, title, detail in rows:
    s.box(20, y, 290, h, "#f5f8fb", LINE, 8)
    s.text(106, y + h / 2 - 3, title, 16, bold=True)
    s.text(106, y + h / 2 + 18, detail, 13, GREY)
    s.arrow(312, y + h / 2, 378, 215 + (y + h / 2 - 215) * 0.22, LINE, 1.6)
  for y in (34, 138):                       # two small stackups
    s.box(36, y, 54, 7, PASSIVE), s.box(36, y + 7, 54, 20, OXIDE), s.box(36, y + 27, 54, 34, SILICON)
  s.box(45, 45, 36, 5, METAL, None)
  s.box(43, 149, 16, 5, METAL, None), s.box(67, 149, 16, 5, METAL, None)
  s.box(36, 280, 54, 14, SILICON)           # a small assembly
  for x in (39, 67):
    s.box(x, 250, 20, 18, SILICON)
    for dx in (4, 13):
      s.box(x + dx, 268, 4, 12, PILLAR, None)
  s.box(52, 340, 24, 18, SOLDER, None), s.box(52, 358, 24, 36, PILLAR, None)      # a bump

  s.box(380, 165, 170, 100, BLUE, None, 10)
  s.text(465, 208, "chiplet_xml_\ncomposer", 19, "#ffffff", "middle", True)
  s.arrow(553, 215, 606, 215, LINE, 2.5, 11)

  s.box(610, 20, 370, 330, "#f5f8fb", LINE, 8)
  s.text(795, 50, "One combined stackup (XML)", 17, anchor="middle", bold=True)
  flip_chip_on(s, 640, 232, 310, 68, 190, 700)
  s.arrow(795, 352, 795, 388, LINE, 2.5, 11)
  s.box(610, 392, 370, 70, "#eef6ee", LINE, 8)
  s.text(795, 421, "EM or thermal simulation", 16, anchor="middle", bold=True)
  s.text(795, 443, "with setupEM or gds2palace, and your layout (GDS)", 13, GREY, "middle")
  s.save("overview.svg")


def orientation():
  s = Sketch(900, 408)
  for x, title, value, flipped in ((30, "Face up", "orientation: face_up", False),
                                   (480, "Flip chip", "orientation: flip_chip", True)):
    s.text(x + 195, 32, title, 18, anchor="middle", bold=True)
    s.text(x + 195, 56, value, 14, BLUE, "middle", mono=True)
    if flipped:
      flip_chip_on(s, x, 270, 390, 85, 230, x + 80)
      s.text(x + 195, 393, "The die's metals face the interposer.", 14, GREY, "middle")
    else:
      interposer(s, x, 270, 390, pads=[(x + 40, 60), (x + 290, 60)])
      die(s, x + 80, 145, 230, False)
      s.text(x + 195, 393, "The die's silicon sits on the interposer.", 14, GREY, "middle")
  s.save("orientation.svg")


# One flip-chip connection, enlarged (not to scale). Heights as in example 02.
def connection(s, x, w):
  y = dict(die_top=30, die_metal=150, die_pad=168, body=206, mid=271, attach=346, pad=384, pad_bottom=404,
           ox=430, bottom=500)
  s.box(x, y["die_top"], w, 60, SILICON)
  s.box(x, y["die_top"] + 60, w, y["body"] - 12 - y["die_top"] - 60, OXIDE)
  s.box(x, y["body"] - 12, w, 12, PASSIVE)
  s.box(x, y["body"], w, y["attach"] - y["body"], UNDERFILL)
  s.box(x, y["attach"], w, 12, PASSIVE)
  s.box(x, y["attach"] + 12, w, y["ox"] - y["attach"] - 12, OXIDE)
  s.box(x, y["ox"], w, y["bottom"] - y["ox"], SILICON)
  cx = x + w / 2
  s.box(cx - 85, y["die_metal"], 170, 18, METAL, None)
  s.box(cx - 85, y["pad"], 170, 20, METAL, None)
  s.box(cx - 48, y["die_pad"], 96, y["mid"] - y["die_pad"], SOLDER, None)
  s.box(cx - 48, y["mid"], 96, y["pad"] - y["mid"], PILLAR, None)
  s.text(cx, y["die_top"] + 35, "silicon of the die", 14, GREY, "middle")
  s.text(cx, y["die_top"] + 82, "oxide and metals of the die", 14, GREY, "middle")
  s.text(cx, y["die_metal"] + 14, "TopMetal2 of the die", 13, TEXT, "middle")
  s.text(cx, y["pad"] + 15, "TopMetal2 of the interposer", 13, TEXT, "middle")
  s.text(cx, 250, "SnAg cap", 14, TEXT, "middle")
  s.text(cx, 340, "Cu pillar", 14, "#ffffff", "middle")
  s.text(x + 12, 300, "underfill", 14, TEXT)
  s.text(cx, y["ox"] + 42, "silicon of the interposer", 14, GREY, "middle")
  return y, cx


def bump_height():
  s = Sketch(900, 530)
  x, w = 190, 420
  y, cx = connection(s, x, w)
  right = x + w
  s.line(right, y["body"], right + 250, y["body"], GREY, 1, "5 4")
  s.line(cx + 85, y["pad"], right + 250, y["pad"], GREY, 1, "5 4")
  s.dimension(right + 40, y["body"], y["pad"], "", 1)
  s.text(right + 55, (y["body"] + y["pad"]) / 2 - 8, "bump height\n28 + 16 = 44 \u00b5m", 16, bold=True)
  s.text(right + 14, y["body"] - 10, "bottom of the die", 13, GREY)
  s.text(right + 14, y["pad"] + 20, "top metal of the interposer", 13, GREY)
  s.dimension(x - 30, y["body"], y["attach"], "underfill\n", -1)
  s.text(x - 41, (y["body"] + y["attach"]) / 2 + 22, "42.1 \u00b5m", 14, anchor="end")
  s.dimension(x - 30, y["attach"], y["pad"], "1.9 \u00b5m", -1)
  s.save("bump_height.svg")


def options():
  s = Sketch(1000, 530)
  x, w = 250, 330
  y, cx = connection(s, x, w)
  s.callout(640, 62, "--stackup sg13g2=SG13G2_die.xml", x + w - 20, 62)
  s.callout(640, 206, "--interconnect-methods ...json", cx + 47, 240)
  s.text(640, 224, "height and GDS layer of each bump part", 13, GREY)
  s.callout(640, 282, "--connection-materials ...json", cx + 47, 305)
  s.text(640, 300, "copper, solder and underfill properties", 13, GREY)
  s.callout(640, 364, "--attach die1=Passive", x + w - 14, y["attach"] + 6)
  s.text(640, 382, "the die goes on top of this dielectric", 13, GREY)
  s.callout(640, 472, "--stackup intm4tm2=interposer.xml", x + w - 20, 472)
  s.callout(232, 272, "--boundary-layer\ndie1=900", x + 3, 290, anchor="end")
  s.text(232, 310, "GDS layer with the\noutline of the underfill", 13, GREY, "end")
  s.text(232, 60, "assembly.chiplet", 14, BLUE, "end", mono=True)
  s.text(232, 79, "die1 is flipped and uses\nthe bump cupillar_opt1", 13, GREY, "end")
  s.save("options.svg")


def two_dies():
  s = Sketch(980, 360)
  y_ip, gap, x0 = 210, 40, 180
  top = y_ip - gap - 125
  for k, x in enumerate((x0 + 40, x0 + 360)):
    s.box(x, y_ip - gap, 240, gap, UNDERFILL)
    die(s, x, top, 240, True)
    s.text(x + 120, top - 14, f"die{k + 1}", 17, anchor="middle", bold=True)
  pads = [(x0 + 40 + 240 * at + dx, 34) for dx in (0, 320) for at in (0.12, 0.43, 0.74)]
  interposer(s, x0, y_ip, 640, pads=pads)
  s.box(pads[2][0], y_ip + 13, pads[3][0] - pads[2][0] + 34, 8, METAL, None)       # line between the dies
  for x, w in pads:
    s.box(x + w / 2 - 12, top + 112, 24, 26, SOLDER, None)
    s.box(x + w / 2 - 12, top + 138, 24, y_ip + 13 - top - 138, PILLAR, None)
  # names and layer numbers
  for x, anchor, to_x, name, number in ((x0 - 12, "end", pads[0][0] + 4, "TopMetal2_2", "GDS layer 1134"),
                                        (x0 + 652, "start", pads[5][0] + 30, "TopMetal2_3", "GDS layer 2134")):
    s.callout(x, y_ip - 74, name, to_x, top + 108, 15, anchor=anchor)
    s.text(x, y_ip - 55, number, 14, GREY, anchor)
  s.callout(x0 - 12, y_ip + 46, "TopMetal2", pads[0][0] + 6, y_ip + 17, 15, anchor="end")
  s.text(x0 - 12, y_ip + 65, "GDS layer 134", 14, GREY, "end")
  s.save("two_dies.svg")


def direct_bond():
  s = Sketch(820, 330)
  interposer(s, 60, 180, 520)
  die(s, 180, 55, 280, False)
  s.text(320, 38, "die1, face up", 16, anchor="middle", bold=True)
  s.callout(610, 120, "Substrate", 440, 140, 15)
  s.text(610, 139, "bottom of the die", 13, GREY)
  s.callout(610, 184, "Passive", 560, 184, 15)
  s.text(610, 203, "--attach die1=Passive", 13, GREY, mono=True)
  s.callout(610, 70, "TopMetal2_2", 420, 72, 15)
  s.text(610, 89, "pads on the top side", 13, GREY)
  s.save("direct_bond.svg")


def mirror():
  s = Sketch(900, 330)

  def chip(x, mirrored):
    w, h = 250, 190
    s.box(x, 70, w, h, "#eef3f8", LINE, 0, None, 2)
    place = (lambda px, pw: x + w - px - pw) if mirrored else (lambda px, pw: x + px)
    for px, py, pw, ph in ((20, 20, 36, 36), (20, 77, 36, 36), (20, 134, 36, 36), (194, 20, 36, 36), (90, 45, 18, 100),
                           (90, 45, 70, 18), (90, 88, 50, 16)):
      s.box(place(px, pw), 70 + py, pw, ph, METAL, None)

  chip(60, False)
  chip(560, True)
  s.text(185, 48, "Die layout, as designed", 16, anchor="middle", bold=True)
  s.text(685, 48, "Die in the assembly layout", 16, anchor="middle", bold=True)
  s.arrow(335, 165, 535, 165, BLUE, 3, 13)
  s.text(435, 148, "mirror left / right", 16, BLUE, "middle")
  s.text(435, 195, "and move all GDS layers\nby +1000", 14, GREY, "middle")
  s.text(450, 305, "A flipped die is seen through its back side, so left and right change places.", 15, TEXT, "middle")
  s.save("mirror.svg")


def files():
  """Which program makes which file"""
  s = Sketch(1180, 430)
  top, row, w = 118, 84, 210
  xs = (22, 345, 640, 935)
  s.box(8, 50, 233, 372, "#f1f3f6", "#c5ccd6", radius=10)
  s.text(124, 76, "What you start with", 16, TEXT, "middle", bold=True)
  s.text(124, 97, "never changed", 14, GREY, "middle")
  s.box(325, 50, 847, 372, "#eef5fc", "#a9c6e6", radius=10)
  s.text(748, 76, "Your folder", 16, BLUE, "middle", bold=True)

  def card(column, line, name, text, color):
    x, y = xs[column], top + line * row
    s.box(x, y, w, 64, "#ffffff", "#b5bfcc", radius=6)
    s.box(x, y, 7, 64, color, None)
    s.text(x + 17, y + 27, name, 15, TEXT, bold=True)
    s.text(x + 17, y + 49, text, 14, GREY)

  def program(x1, x2, line, number, name):
    y = top + line * row + 32
    s.arrow(x1, y, x2, y, BLUE, 3, 12)
    middle = (x1 + x2) / 2
    s.parts.append(f'<circle cx="{middle:g}" cy="26" r="15" fill="{BLUE}"/>')
    s.text(middle, 31, str(number), 16, "#ffffff", "middle", bold=True)
    s.text(middle + 23, 31, name, 16, BLUE, bold=True)
    s.line(middle, 41, middle, y - 4, BLUE, 1.3, dash="4 4")

  stackup, layout, other = "#4f9d69", METAL, "#9aa7b8"
  card(0, 0, "demo.chiplet", "from KiCad: places of chips", other)
  card(0, 1, "chip layouts .gds", "from KiCad, one per chip", layout)
  card(0, 2, "chip stackups .xml", "one per chip", stackup)
  s.text(124, top + 3 * row + 22, "+ bump file .json,\nif a chip needs it", 14, GREY, "middle")

  card(1, 0, "demo_layout.gds", "layout, all chips in one", layout)
  card(1, 1, "demo_layout.lyp", "layer names", other)
  card(1, 2, "demo_layout.xml", "stackup, all chips in one", stackup)
  card(2, 0, "demo_layout_em.gds", "layout with ports", layout)
  card(2, 1, "demo_layout_em.simcfg", "ports, frequencies, ...", other)
  card(3, 0, "palace_model", "folder: mesh, from setupEM", other)
  card(3, 1, "*.s2p", "in there: the result", PORT)

  program(245, 339, 0, 1, "Composer")
  program(xs[1] + w + 4, xs[2] - 5, 0, 2, "KLayout")
  program(xs[2] + w + 4, xs[3] - 5, 0, 3, "setupEM, Palace")
  y = top + 2 * row + 32
  s.line(xs[1] + w + 4, y, 890, y, stackup, 3)
  s.arrow(890, y, 890, top + 44, stackup, 3, 12)
  s.text(742, y + 24, "the stackup goes directly to setupEM", 14, stackup, "middle")
  y = top + 3 * row + 22
  for column, text in ((1, "_layout: made by the Composer"), (2, "_layout_em: made by KLayout")):
    s.text(xs[column] + w / 2, y, text, 14, GREY, "middle")
  s.save("files.svg")


def layer_numbers():
  polygons = {}
  for polygon in gdstk.read_gds(os.path.join(ROOT, "examples", "03_two_dies", "layout.gds")).top_level()[0].get_polygons():
    polygons.setdefault(polygon.layer, []).append(polygon.points)
  scale, x0, y0 = 0.68, 30, 400
  s = Sketch(1100, 440)
  shape = lambda points: [(x0 + px * scale, y0 - py * scale) for px, py in points]
  styles = ((39, "#eef1f5", LINE, 1), (900, UNDERFILL, None, 0.55), (901, UNDERFILL, None, 0.55), (134, METAL, None, 1),
            (1134, "#6a9ad2", None, 1), (2134, "#6a9ad2", None, 1), (500, PILLAR, None, 1),
            (201, PORT, None, 1), (202, PORT, None, 1))
  for layer, fill, stroke, opacity in styles:
    for points in polygons[layer]:
      s.polygon(shape(points), fill, stroke, opacity)
  for layer in (1039, 2039):
    for points in polygons[layer]:
      s.polygon(shape(points), "none", "#1f5fae", 1, "7 5")
  s.text(x0, 22, "Layout of example 03, seen from the top", 17, bold=True)
  at = lambda px, py: (x0 + px * scale, y0 - py * scale)
  for px, name in ((270, "die1"), (910, "die2")):
    s.text(*at(px, 470), name, 15, BLUE, "middle", True)
  s.text(*at(590, 30), "interposer", 15, GREY, "middle", True)
  # legend
  x = 860
  for y, fill, stroke, dash, title, detail in (
      (64, "#eef1f5", LINE, None, "39", "interposer outline"),
      (106, METAL, None, None, "134", "TopMetal2 of the interposer"),
      (164, "none", "#1f5fae", "5 4", "1039, 2039", "outline of die1, die2"),
      (206, "#6a9ad2", None, None, "1134, 2134", "TopMetal2 of die1, die2"),
      (264, PILLAR, None, None, "500 and 501", "bumps: Cu pillar and SnAg cap"),
      (306, UNDERFILL, LINE, None, "900, 901", "underfill of die1, die2"),
      (364, PORT, None, None, "201, 202", "ports")):
    s.box(x, y, 26, 18, fill, stroke, 0, dash)
    s.text(x + 38, y + 9, title, 15, bold=True)
    s.text(x + 38, y + 27, detail, 13, GREY)
  s.text(x, 46, "GDS layer", 14, GREY)
  s.save("layer_numbers.svg")


if __name__ == "__main__":
  overview()
  orientation()
  bump_height()
  options()
  two_dies()
  direct_bond()
  mirror()
  files()
  layer_numbers()
