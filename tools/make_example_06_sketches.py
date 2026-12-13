"""The sketches of examples/06_em_split (images/*.svg), with the helpers of make_sketches.py.

  python tools/make_example_06_sketches.py

ports.svg is drawn from the two pieces of the split (finished/t582_assembly_split_pieces/interposer.gds and U1.gds),
so run make_example_06.py first if they have changed.
"""
import os
import sys

import gdstk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_sketches as sk
from make_sketches import BLUE, GREY, LINE, METAL, PILLAR, PORT, TEXT, Sketch

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
EXAMPLE = os.path.join(ROOT, "examples", "06_em_split")
OUT = os.path.join(EXAMPLE, "images")
INTERPOSER = os.path.join(EXAMPLE, "finished", "t582_assembly_split_pieces", "interposer.gds")
DIE = os.path.join(EXAMPLE, "finished", "t582_assembly_split_pieces", "U1.gds")
GROUND = "#e3ead9"
TOPMETAL2, DIE_OUTLINE, PILLARS = 134, 900, 500
PROBE_PORTS, TUBE_PORTS = (201, 202, 203, 204), (205, 206)
# the die piece: its TopMetal2 and Metal1, the REF patch, the rsil's ports (piece ports 1 and 2: PLUS, MINUS)
DIE_TOPMETAL2, DIE_METAL1, DIE_REF, DEVICE_PORTS = 1134, 1008, 1300, (201, 202)
DIE_METAL = "#f6d7a8"


def save(sketch, name):
  sk.OUT = OUT
  sketch.save(name)


def shapes(path=INTERPOSER):
  """{layer: [polygon points]} of a piece of the split, the halves of round shapes joined"""
  cell = gdstk.read_gds(path).top_level()[0]
  by_layer = {}
  for p in cell.get_polygons():
    by_layer.setdefault(p.layer, []).append(p)
  return {layer: [q.points for q in gdstk.boolean(polys, [], "or")] for layer, polys in by_layer.items()}


def device_ports(path=DIE):
  """{layer: (x, y1, y2)} of the die piece's device ports: zero-width lines across the Metal1 ends"""
  cell = gdstk.read_gds(path).top_level()[0]
  found = {}
  for p in cell.get_polygons():
    if p.layer in DEVICE_PORTS:
      (a, b), (c, d) = p.bounding_box()
      found[p.layer] = ((a + c) / 2, b, d)
  return found


def box_of(points):
  xs, ys = [x for x, _ in points], [y for _, y in points]
  return min(xs), min(ys), max(xs), max(ys)


def ports():
  """Top view of the assembly with the six ports of its export, the GSG probe end and the rsil enlarged"""
  geo, die, dev = shapes(), shapes(DIE), device_ports()
  s = Sketch(1180, 800)

  # --- top view: the interposer piece, and the die's line seen through the die ---
  x0, y0, scale = 20, 66, 0.98          # 1 um = 0.98 px; layout y up, SVG y down

  def at(x, y):
    return x0 + (x + 10) * scale, y0 + (230 - y) * scale

  s.text(20, 30, "The assembly from above: the six ports of its export", 17, TEXT, bold=True)
  s.text(20, 52, "four probe ports on the interposer, drawn in KLayout, and the rsil's two ports in the die, from the "
                 "die's own EM export", 13, GREY)
  left, top = at(-10, 230)
  s.box(left, top, 1150 * scale, 240 * scale, GROUND, "#b9c4a8")
  for points in geo.get(DIE_OUTLINE, []):
    a, b, c, d = box_of(points)
    (px, py), (qx, qy) = at(a, d), at(c, b)
    s.box(px, py, qx - px, qy - py, "none", BLUE, dash="7,5", stroke_width=1.6)
    s.text((px + qx) / 2, qy - 8, "the die U1, upside down", 13, BLUE, "middle")
  for points in geo.get(TOPMETAL2, []):
    s.polygon([at(x, y) for x, y in points], METAL, "#b8741a")
  for points in die.get(DIE_TOPMETAL2, []):
    s.polygon([at(x, y) for x, y in points], DIE_METAL, BLUE, opacity=0.75)
  for points in geo.get(PILLARS, []):
    s.polygon([at(x, y) for x, y in points], PILLAR, "#7d3a17", opacity=0.85)
  for layer in PROBE_PORTS:
    for points in geo.get(layer, []):
      a, b, c, d = box_of(points)
      (px, py), (qx, qy) = at(a, d), at(c, b)
      s.box(px, py, qx - px, qy - py, PORT, "#8a0a3a", stroke_width=1)
      outside = px < 300
      s.text(qx + 6 if outside else px - 6, (py + qy) / 2 + 5, f"P{layer - 200}", 15, PORT,
             "start" if outside else "end", bold=True)
  for layer in TUBE_PORTS:              # made by the split, joined again: not ports of the result
    for points in geo.get(layer, []):
      a, b, c, d = box_of(points)
      (px, py), (qx, qy) = at(a, d), at(c, b)
      s.box(px, py, qx - px, qy - py, "none", PORT, dash="3,3", stroke_width=1.4)
      s.text((px + qx) / 2, qy + 16, "tube port", 12, PORT, "middle")
  # the rsil's two ports: too close for this scale, marked and enlarged below
  cx, cy = at(565, 110)
  s.box(cx - 14, cy - 14, 28, 28, "none", PORT, radius=14, stroke_width=2)
  for x, _, _ in dev.values():
    px, _ = at(x, 110)
    s.line(px, cy - 6, px, cy + 6, PORT, 2.5)
  s.text(cx, cy - 22, "P5, P6: the rsil", 15, PORT, "middle", bold=True)
  bottom = at(0, -10)[1]
  s.text(at(40, 0)[0], bottom + 22, "GSG probe pads", 13, TEXT, "middle")
  s.text(at(1090, 0)[0], bottom + 22, "GSG probe pads", 13, TEXT, "middle")
  s.text(at(390, 0)[0], bottom + 22, "bump group, left", 13, TEXT, "middle")
  s.text(at(740, 0)[0], bottom + 22, "bump group, right", 13, TEXT, "middle")

  # legend
  ly = bottom + 50
  for i, (fill, stroke, text) in enumerate(((METAL, "#b8741a", "interposer TopMetal2"),
                                            (DIE_METAL, BLUE, "die's TopMetal2, seen through the die"),
                                            (PILLAR, "#7d3a17", "ground pillars"),
                                            (PORT, "#8a0a3a", "port"),
                                            (GROUND, "#b9c4a8", "ground planes Metal4, Metal5"))):
    x = 20 + i * 205 + (60 if i > 1 else 0)
    s.box(x, ly, 18, 14, fill, stroke)
    s.text(x + 26, ly + 12, text, 13, TEXT)

  # --- the GSG probe end, enlarged ---
  zx, zy, zscale = 40, 480, 1.9       # window x 0..120, y 50..170 (um)
  s.text(20, 456, "One GSG probe end", 16, TEXT, bold=True)

  def zat(x, y):
    return zx + x * zscale, zy + (170 - y) * zscale

  s.box(zx, zy, 120 * zscale, 120 * zscale, GROUND, "#b9c4a8")
  window = gdstk.rectangle((0, 50), (120, 170))
  for points in geo.get(TOPMETAL2, []):
    for part in gdstk.boolean(gdstk.Polygon(points), window, "and"):
      s.polygon([zat(x, y) for x, y in part.points], METAL, "#b8741a")
  centers = {}
  for layer in (201, 202):
    for points in geo.get(layer, []):
      a, b, c, d = box_of(points)
      (px, py), (qx, qy) = zat(a, d), zat(c, b)
      s.box(px, py, qx - px, qy - py, PORT, "#8a0a3a", stroke_width=1)
      centers[layer] = ((px + qx) / 2, py, qy)
  s.text(zat(40, 160)[0], zat(40, 160)[1] + 5, "G", 18, TEXT, "middle", bold=True)
  s.text(zat(40, 110)[0], zat(40, 110)[1] + 6, "S", 18, TEXT, "middle", bold=True)
  s.text(zat(40, 60)[0], zat(40, 60)[1] + 5, "G", 18, TEXT, "middle", bold=True)
  cx, py, qy = centers[201]
  s.arrow(cx + 30, qy - 4, cx + 30, py + 4, PORT, 2.2, 9)
  s.text(cx + 38, (py + qy) / 2 + 5, "P1, y", 14, PORT, bold=True)
  cx, py, qy = centers[202]
  s.arrow(cx + 30, py + 4, cx + 30, qy - 4, PORT, 2.2, 9)
  s.text(cx + 38, (py + qy) / 2 + 5, "P2, -y", 14, PORT, bold=True)

  # --- the rsil, enlarged: the die's EM export around it ---
  rx, ry, rscale = 300, 480, 9.5      # window x 552..578, y 101..125 (um)
  s.text(290, 456, "The rsil in the die", 16, TEXT, bold=True)

  def rat(x, y):
    return rx + (x - 552) * rscale, ry + (125 - y) * rscale

  s.box(rx, ry, 26 * rscale, 24 * rscale, "#f4f4f4", "#c8c8c8")
  rwindow = gdstk.rectangle((552, 101), (578, 125))
  for layer, fill, stroke, opacity in ((DIE_TOPMETAL2, DIE_METAL, BLUE, 0.75), (DIE_METAL1, "#c9d6ea", "#6f8db8", 1),
                                       (DIE_REF, "#e9e9e9", "#8a8a8a", 1)):
    for points in die.get(layer, []):
      for part in gdstk.boolean(gdstk.Polygon(points), rwindow, "and"):
        s.polygon([rat(x, y) for x, y in part.points], fill, stroke, opacity=opacity,
                  dash="5,3" if layer == DIE_REF else None)
  (px, py), (qx, qy) = rat(560.47, 114.18), rat(569.53, 105.82)
  s.text((px + qx) / 2, (py + qy) / 2 - 4, "REF", 14, GREY, "middle", bold=True)
  s.text((px + qx) / 2, (py + qy) / 2 + 14, "patch", 13, GREY, "middle")
  for layer, (x, y1, y2) in sorted(dev.items()):
    (px, py), (_, qy) = rat(x, y2), rat(x, y1)
    s.line(px, py, px, qy, PORT, 4)
  (px, _), (qx, _) = rat(dev[DEVICE_PORTS[0]][0], 0), rat(dev[DEVICE_PORTS[1]][0], 0)
  s.text(px - 8, rat(0, 116.5)[1], "P5 PLUS", 14, PORT, "end", bold=True)
  s.text(qx + 8, rat(0, 116.5)[1], "P6 MINUS", 14, PORT, "start", bold=True)
  for x, text, color in ((558.0, "Metal1", "#4d6a94"), (575.0, "TopMetal2", BLUE)):
    (lx, ly1), (_, ly2) = rat(x, 106.0), rat(x, 103.6)
    s.line(lx, ly1, lx, ly2, color, 1)
    s.text(lx, rat(0, 102.4)[1], text, 12, color, "middle")

  # what the ports are
  tx = 580
  s.text(tx, 470, "Two gap ports per probe end", 15, TEXT, bold=True)
  s.text(tx, 492, "P1 and P2 are two 50 ohm lumped ports, in the gaps between the signal pad and each\n"
                  "ground pad, on TopMetal2. Both point from S to a G. The same at the other end: P3, P4.", 13, TEXT)
  s.text(tx, 546, "One GSG probe from them, in the circuit", 15, TEXT, bold=True)
  s.text(tx, 568, "A GSG probe drives both gaps at once. So the ngspice testbench joins P1 with P2 and P3\n"
                  "with P4, and drives each pair with one 50 ohm port.", 13, TEXT)
  s.text(tx, 622, "P5 and P6: the rsil's ports, in the die", 15, TEXT, bold=True)
  s.text(tx, 644, "Replace All took the rsil out of the die's own layout. A port runs from each end of its\n"
                  "Metal1 down to the REF patch in its place. They come with the die's EM export; Create\n"
                  "Circuit puts the PDK's rsil between them.", 13, TEXT)
  s.text(tx, 716, "Tube ports at the signal bumps", 15, TEXT, bold=True)
  s.text(tx, 738, "Made by Split at the bumps, one in each piece at the same bump. The join connects them\n"
                  "again, so they are not ports of the result.", 13, TEXT)
  save(s, "ports.svg")


def challenges():
  """Side view of the whole signal path, probe to probe, with the three things that make it hard to simulate"""
  s = Sketch(1180, 600)
  s.text(20, 30, "From probe to probe: what makes this assembly hard to simulate", 17, TEXT, bold=True)
  s.text(20, 52, "a cut along the signal line, not to scale", 13, GREY)

  def number(x, y, n):
    s.box(x - 13, y - 13, 26, 26, BLUE, None, radius=13)
    s.text(x, y + 6, str(n), 16, "#ffffff", "middle", bold=True)

  # the interposer, with its line and the probe pads at both ends
  left, right = 60, 1120
  ip_top = 300
  s.box(left, ip_top, right - left, 6, sk.PASSIVE)
  s.box(left, ip_top + 6, right - left, 34, sk.OXIDE)
  s.box(left, ip_top + 40, right - left, 50, sk.SILICON)
  s.text(left + 14, ip_top + 74, "interposer: long lines, a few thick metals", 14, GREY)
  pads = (110, 1070)
  pillars = (470, 710)
  s.box(pads[0] - 40, ip_top + 4, 40 + pillars[0] - pads[0] + 23, 7, METAL, None)
  s.box(pillars[1] - 23, ip_top + 4, pads[1] + 40 - pillars[1] + 23, 7, METAL, None)
  for x in pads:                              # the probe tips: a needle down onto each signal pad
    s.polygon([(x - 26, ip_top - 88), (x + 26, ip_top - 88), (x + 4, ip_top - 2), (x - 4, ip_top - 2)],
              "#d5d9de", LINE)
    s.text(x, ip_top - 96, "GSG probe", 14, TEXT, "middle", bold=True)

  # the die, face down, on two signal pillars; its line with the resistor in the middle
  d_left, d_right, d_top = 380, 800, 120
  s.box(d_left, d_top, d_right - d_left, 52, sk.SILICON)
  s.box(d_left, d_top + 52, d_right - d_left, 46, sk.OXIDE)
  s.box(d_left, d_top + 98, d_right - d_left, 6, sk.PASSIVE)
  s.text((d_left + d_right) / 2, d_top + 32, "die U1, upside down: thin metals, vias, devices", 14, GREY, "middle")
  die_face = d_top + 104
  s.box(d_left, die_face, d_right - d_left, ip_top - die_face, sk.UNDERFILL)
  line_y = d_top + 84
  rsil = (560, 620)
  s.box(pillars[0] - 23, line_y, rsil[0] - pillars[0] + 23, 7, METAL, None)
  s.box(rsil[1], line_y, pillars[1] + 23 - rsil[1], 7, METAL, None)
  zig = [(rsil[0], line_y + 3.5)]
  for k in range(6):
    zig.append((rsil[0] + 6 + k * 9.6, line_y + 3.5 + (-6 if k % 2 == 0 else 6)))
  zig.append((rsil[1], line_y + 3.5))
  for (x1, y1), (x2, y2) in zip(zig, zig[1:]):
    s.line(x1, y1, x2, y2, PORT, 2.5)
  s.text((rsil[0] + rsil[1]) / 2, line_y - 14, "rsil", 14, PORT, "middle", bold=True)
  for x in pillars:
    s.box(x - 4, line_y + 7, 8, die_face - line_y - 7, METAL, None)        # the via stack down to the pad
    s.box(x - 23, die_face, 46, 22, sk.SOLDER, None)
    s.box(x - 23, die_face + 22, 46, ip_top + 4 - die_face - 22, PILLAR, None)

  # the signal's way, as a dashed line along the metal
  path = [(pads[0], ip_top + 7.5), (pillars[0], ip_top + 7.5), (pillars[0], line_y + 3.5), (pillars[1], line_y + 3.5),
          (pillars[1], ip_top + 7.5), (pads[1], ip_top + 7.5)]
  for (x1, y1), (x2, y2) in zip(path, path[1:]):
    s.line(x1, y1, x2, y2, BLUE, 1.6, "6 4")
  s.text(260, ip_top - 8, "signal", 13, BLUE, "middle")

  # the numbers on the drawing
  number(pillars[0] - 46, die_face + 46, 1)
  number(pillars[1] + 46, die_face + 46, 1)
  number(d_right + 30, d_top + 26, 2)
  number(right - 30, ip_top + 64, 2)
  number(rsil[1] + 26, line_y - 19, 3)

  # what they mean, and the answer of this example
  columns = (
      (1, "The signal crosses two chips",
       "From the probe pad on the interposer, up a\npillar into the die, and down another pillar\nback. "
       "The bumps are part of the path.",
       "Here: cut in the middle of the bumps,\nthe halves joined again by setupEM."),
      (2, "Two kinds of detail",
       "The die needs a fine mesh, the interposer a\ncoarse one. In one model, each change in the\n"
       "die means simulating everything again.",
       "Here: two models, each with its own mesh.\nA changed die is simulated again alone."),
      (3, "A PDK device in the die",
       "The EM solver sees only the resistor's drawn\nlayers. The PDK model knows more: contacts,\n"
       "width correction, temperature.",
       "Here: the resistor becomes two ports, and\nCreate Circuit puts the PDK model back."),
  )
  for i, (n, title, text, answer) in enumerate(columns):
    x = 40 + i * 380
    number(x + 13, 450, n)
    s.text(x + 36, 456, title, 15, TEXT, bold=True)
    s.text(x, 486, text, 13, TEXT)
    s.text(x, 552, answer, 13, BLUE)
  save(s, "challenges.svg")


def cut():
  """Side view of one bump group (ground, signal, ground): the assembly, and the two models split at the bumps"""
  s = Sketch(1180, 630)
  CUT = "#1f2933"
  pillar_w, pad_w = 46, 70

  def chip_die(x, w, top, pads, label="die U1, upside down"):
    """the die, face down: silicon on top, its oxide and pads below; returns the bottom of its pads"""
    s.box(x, top, w, 60, sk.SILICON)
    s.box(x, top + 60, w, 44, sk.OXIDE)
    s.box(x, top + 104, w, 8, sk.PASSIVE)
    for c in pads:
      s.box(c - pad_w / 2, top + 92, pad_w, 12, METAL, None)
    s.text(x + w / 2, top + 36, label, 14, GREY, "middle")
    return top + 104

  def chip_interposer(x, w, top, pads):
    """the interposer: its pads on top, oxide, silicon; returns the top of its pads"""
    s.box(x, top, w, 8, sk.PASSIVE)
    s.box(x, top + 8, w, 40, sk.OXIDE)
    s.box(x, top + 48, w, 56, sk.SILICON)
    for c in pads:
      s.box(c - pad_w / 2, top + 8, pad_w, 12, METAL, None)
    s.text(x + w / 2, top + 84, "interposer", 14, GREY, "middle")
    return top + 8

  def pillar(c, top, bottom, cap=26):
    """a copper pillar with its SnAg cap on top (at the die); the parts between top and bottom"""
    s.box(c - pillar_w / 2, top, pillar_w, min(cap, bottom - top), sk.SOLDER, None)
    if bottom - top > cap:
      s.box(c - pillar_w / 2, top + cap, pillar_w, bottom - top - cap, PILLAR, None)

  def pillar_part(c, top, bottom, full_top, cap=26):
    """the part of a pillar between top and bottom, the pillar going from full_top down"""
    cap_end = full_top + cap
    if top < cap_end:
      s.box(c - pillar_w / 2, top, pillar_w, min(cap_end, bottom) - top, sk.SOLDER, None)
    if bottom > cap_end:
      start = max(top, cap_end)
      s.box(c - pillar_w / 2, start, pillar_w, bottom - start, PILLAR, None)

  def cut_plane(x, w, y, label):
    s.box(x, y - 2.5, w, 5, CUT, None)
    s.text(x + w + 8, y + 5, label, 13, TEXT)

  def tube(c, top, bottom, up, label, side=1):
    """a tube port in side view: two of its four walls, an arrow for its direction"""
    half = pillar_w * 0.7 / 2
    for dx in (-half, half):
      s.box(c + dx - 2, top, 4, bottom - top, PORT, None)
    s.box(c - half, top, 2 * half, bottom - top, PORT, None)
    s.parts[-1] = s.parts[-1].replace("/>", ' fill-opacity="0.18"/>')
    if up:
      s.arrow(c, bottom - 4, c, top + 6, PORT, 2, 8)
    else:
      s.arrow(c, top + 4, c, bottom - 6, PORT, 2, 8)
    s.text(c + side * (half + 10), (top + bottom) / 2 + 5, label, 14, PORT, "start" if side > 0 else "end", bold=True)

  # --- left: the assembly as it is built ---
  x, w = 30, 400
  centers = [x + 65, x + 200, x + 335]
  s.text(x + w / 2, 36, "The assembly", 18, TEXT, "middle", bold=True)
  s.text(x + w / 2, 58, "a cut through one bump group", 13, GREY, "middle")
  die_bottom = chip_die(x, w, 90, centers)
  ip_top = 340
  s.box(x, die_bottom + 8, w, ip_top - die_bottom - 8, sk.UNDERFILL)
  interposer_pads = chip_interposer(x, w, ip_top, centers)
  for c in centers:
    pillar(c, die_bottom, interposer_pads)
  mid = (die_bottom + interposer_pads) / 2
  s.line(x - 10, mid, x + w + 10, mid, CUT, 1.5, "7 5")
  s.text(x + w + 14, mid + 5, "the cut", 13, TEXT)
  for c, name in zip(centers, ("G", "S", "G")):
    s.text(c, ip_top + 140, name, 18, TEXT, "middle", bold=True)
  s.text(x + w / 2, ip_top + 166, "ground, signal, ground", 13, GREY, "middle")

  s.arrow(500, 300, 556, 300, LINE, 2.5, 11)
  s.text(528, 286, "split", 14, LINE, "middle")

  # --- right: the two models ---
  x = 600
  centers = [x + 65, x + 200, x + 335]
  s.text(x + w / 2, 36, "Two models", 18, TEXT, "middle", bold=True)
  s.text(x + w / 2, 58, "each with a ground plane at the cut", 13, GREY, "middle")
  # the die piece: the die, the upper half of the ground pillars, the cut plane below
  half = (interposer_pads - die_bottom) / 2
  die_bottom2 = chip_die(x, w, 80, centers)
  cut_die = die_bottom2 + half
  s.box(x, die_bottom2 + 8, w, cut_die - die_bottom2 - 8, sk.UNDERFILL)
  for c in (centers[0], centers[2]):
    pillar_part(c, die_bottom2, cut_die, die_bottom2)
  tube(centers[1], die_bottom2, cut_die, False, "port 3")
  cut_plane(x, w, cut_die, "CUT_U1")
  s.text(x - 14, 150, "piece U1", 15, BLUE, "end", bold=True)
  # the interposer piece: the cut plane on top, the lower half of the ground pillars, the interposer
  cut_ip = cut_die + 56
  ip_pads2 = cut_ip + half
  s.box(x, cut_ip, w, ip_pads2 - cut_ip, sk.UNDERFILL)
  chip_interposer(x, w, ip_pads2 - 8, centers)
  for c in (centers[0], centers[2]):
    pillar_part(c, cut_ip, ip_pads2, die_bottom2 + (cut_ip - cut_die))
  tube(centers[1], cut_ip, ip_pads2, True, "port 5")
  cut_plane(x, w, cut_ip, "CUT_U1")
  s.text(x - 14, ip_pads2 + 50, "piece\ninterposer", 15, BLUE, "end", bold=True)
  # the join
  jx = centers[1] - 42
  s.arrow(jx, cut_die + 8, jx, cut_ip - 8, BLUE, 1.8, 8, both=True)
  s.text(jx - 8, (cut_die + cut_ip) / 2 + 5, "joined", 13, BLUE, "end", bold=True)

  # what is what
  ty = 560
  s.text(30, ty, "Ground bumps stay copper, from each chip up to the cut, where they end on the ground plane.", 13,
         TEXT)
  s.text(30, ty + 22, "Each signal bump is taken out. In its place, each model has a tube port (red): the four side "
                      "walls of a square, from the chip's metal to the cut, 70 % as wide as the bump.", 13, TEXT)
  s.text(30, ty + 44, "setupEM simulates the two models one after another and joins each tube port of the interposer "
                      "with the die's tube port at the same bump. Not to scale.", 13, TEXT)
  save(s, "cut.svg")


def circuit():
  """What Create Circuit does in step 7: its three inputs, the fit and the wiring, the circuit it writes; step 8"""
  s = Sketch(1180, 600)
  INPUT, TOOL, OUTPUT = "#eef3fa", "#fdf3e3", "#eef7ee"
  s.text(20, 30, "Step 7, Create Circuit: the resistor back into the EM result", 17, TEXT, bold=True)
  s.text(20, 52, "ngspice can't read an S-parameter file, so the EM result first becomes an equivalent circuit", 13,
         GREY)

  # inputs
  s.text(20, 88, "In", 15, GREY, bold=True)
  inputs = (("The joined EM result (step 6)", "t582_assembly_split_dc_deembedded.s6p",
             "6 ports: P1 to P4 at the probes,\nP5 and P6 at the resistor's ends"),
            ("The split's port map (step 5)", "t582_assembly_split_portmap.json",
             "P5 is PLUS, P6 MINUS of an rsil,\nw = 8 um, l = 8 um"),
            ("IHP's PDK", "ihp-sg13g2/libs.tech/ngspice",
             "the rsil's ngspice model"))
  centers = []
  for i, (title, name, text) in enumerate(inputs):
    y = 100 + i * 112
    s.box(20, y, 310, 98, INPUT, BLUE, radius=6)
    s.text(32, y + 22, title, 14, TEXT, bold=True)
    s.text(32, y + 42, name, 12, BLUE, mono=True)
    s.text(32, y + 63, text, 13, TEXT)
    centers.append(y + 49)

  # Create Circuit
  s.text(400, 88, "Create Circuit (KLayout)", 15, GREY, bold=True)
  s.box(400, 100, 330, 322, TOOL, "#c98a2b", radius=6)
  s.box(414, 114, 302, 132, "#ffffff", "#c98a2b", radius=4)
  s.text(426, 138, "1. Fit", 14, TEXT, bold=True)
  s.text(426, 160, "snp2le turns the six ports' S-parameters\ninto an equivalent circuit: resistors,\n"
                   "inductors, capacitors and controlled\nsources. It raises the order until the fit\n"
                   "is close (here order 10).", 13, TEXT)
  s.box(414, 262, 302, 146, "#ffffff", "#c98a2b", radius=4)
  s.text(426, 286, "2. Wire", 14, TEXT, bold=True)
  s.text(426, 308, "One subcircuit: the fitted EM model, the\nPDK's rsil between P5 and P6, and 1 mH\n"
                   "ties that carry DC along each net. Its pins\nare the ports that are no device ports:\n"
                   "the four probe ports.", 13, TEXT)
  s.arrow(330, centers[0], 414, 180, LINE, 1.8, 8)
  s.arrow(330, centers[1], 414, 318, LINE, 1.8, 8)
  s.arrow(330, centers[2], 414, 352, LINE, 1.8, 8)
  s.arrow(565, 246, 565, 262, LINE, 1.8, 7)

  # the circuit
  s.text(800, 88, "Out: the circuit", 15, GREY, bold=True)
  s.box(800, 100, 360, 322, OUTPUT, "#4f8a4f", radius=6)
  s.text(812, 122, "..._dc_deembedded_ngspice.cir", 12, "#2f6b2f", mono=True)
  s.text(812, 140, "..._dc_deembedded_ngspice_le.cir  (the fit)", 12, "#2f6b2f", mono=True)
  s.arrow(730, 261, 800, 261, LINE, 1.8, 8)
  bx, by, bw, bh = 885, 170, 190, 110
  s.box(bx, by, bw, bh, "#ffffff", LINE, radius=3)
  s.text(bx + bw / 2, by + 48, "EM model", 14, TEXT, "middle", bold=True)
  s.text(bx + bw / 2, by + 68, "(the snp2le fit)", 12, GREY, "middle")
  for y, name, number in ((by + 28, "port1", "1"), (by + 82, "port2", "2")):
    s.line(bx - 34, y, bx, y, LINE, 1.6)
    s.text(bx - 38, y + 4, name, 12, PORT, "end", bold=True)
    s.text(bx + 6, y + 4, number, 11, GREY)
  for y, name, number in ((by + 28, "port3", "3"), (by + 82, "port4", "4")):
    s.line(bx + bw, y, bx + bw + 34, y, LINE, 1.6)
    s.text(bx + bw + 38, y + 4, name, 12, PORT, bold=True)
    s.text(bx + bw - 6, y + 4, number, 11, GREY, "end")
  p5, p6, ry = bx + 55, bx + bw - 55, by + bh + 42
  for x, number in ((p5, "5"), (p6, "6")):
    s.line(x, by + bh, x, ry, LINE, 1.6)
    s.text(x, by + bh - 6, number, 11, GREY, "middle")
  zig = [(p5, ry), (p5 + 14, ry)]
  step = (p6 - p5 - 28) / 8
  for k in range(8):
    zig.append((p5 + 14 + step * (k + 0.5), ry + (-7 if k % 2 == 0 else 7)))
  zig += [(p6 - 14, ry), (p6, ry)]
  for (x1, y1), (x2, y2) in zip(zig, zig[1:]):
    s.line(x1, y1, x2, y2, PORT, 2)
  s.text((p5 + p6) / 2, ry + 26, "rsil, the PDK's model", 13, PORT, "middle", bold=True)
  s.text((p5 + p6) / 2, ry + 44, "w = 8 um, l = 8 um", 12, PORT, "middle")
  s.text(812, 402, "Pins: the four probe ports. The resistor is inside.", 13, TEXT)

  # step 8
  s.text(20, 468, "Step 8", 15, GREY, bold=True)
  row = (("tb_gsg_ngspice.cir", "the testbench: joins port1 with port2\nand port3 with port4, one 50 ohm\n"
                                "port at each probe end"),
         ("ngspice -b tb_gsg_ngspice.cir", "with the PDK's .spiceinit in\nthe same folder"),
         ("t582_gsg_ngspice.s2p", "the S-parameters from probe\nto probe, 1 to 110 GHz"))
  xs = (20, 430, 800)
  widths = (330, 300, 360)
  for (name, text), x, w in zip(row, xs, widths):
    s.box(x, 480, w, 100, "#ffffff", LINE, radius=6)
    s.text(x + 12, 504, name, 12, BLUE, mono=True)
    s.text(x + 12, 526, text, 13, TEXT)
  s.arrow(350, 530, 430, 530, LINE, 1.8, 8)
  s.arrow(730, 530, 800, 530, LINE, 1.8, 8)
  s.arrow(980, 422, 980, 446, LINE, 1.8, 8)
  s.line(980, 446, 175, 446, LINE, 1.8)
  s.arrow(175, 446, 175, 480, LINE, 1.8, 8)
  s.text(580, 440, "included by the testbench", 12, GREY, "middle")
  save(s, "circuit.svg")


def main():
  challenges()
  ports()
  cut()
  circuit()


if __name__ == "__main__":
  main()
