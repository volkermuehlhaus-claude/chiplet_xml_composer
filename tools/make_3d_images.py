#!/usr/bin/env python
"""Render the 3D pictures of the examples (examples/*/model_3d.png, model_exploded.png).

The layout's polygons are extruded to the heights of the combined stackup, true to scale. Needs
gds2palace, gdstk and pyvista; no window is opened.

  python tools/make_3d_images.py
"""

import contextlib
import io
import os

import gdstk
import numpy as np
import pyvista as pv
from PIL import Image, ImageChops, ImageDraw, ImageFont

from gds2palace import stackup_reader

EXAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")
LIFT = 260          # um, exploded view: the dies and bumps are drawn this much higher

# colour, opacity
SILICON_INTERPOSER, SILICON_DIE = ("#b7c4d3", 1.0), ("#6f93c9", 0.10)
OXIDE_INTERPOSER, OXIDE_DIE = ("#e6f0f5", 0.18), ("#7fa6c9", 0.12)
UNDERFILL = ("#f2cf74", 0.22)
METAL, PILLAR, CAP, PORT = ("#f0a132", 1.0), ("#c8622f", 1.0), ("#d9dde3", 1.0), ("#e0115f", 1.0)


def style(kind, name):
  if kind == "dielectric":
    if name.endswith("_bondline"):
      return UNDERFILL
    if name.startswith("Substrate_Interposer"):
      return SILICON_INTERPOSER
    if name.startswith(("Substrate", "EPI")):
      return SILICON_DIE
    return OXIDE_INTERPOSER if name in ("SiO2", "Passive") else OXIDE_DIE
  if "CuPillar" in name:
    return PILLAR
  return CAP if "SnAgCap" in name else METAL


def solids(folder):
  """(name, kind, part, polygon points, zmin, zmax) of everything in the model; part: 0 the
     interposer, 1.. the dies."""
  path = os.path.join(EXAMPLES, folder)
  with contextlib.redirect_stdout(io.StringIO()):
    _, dielectrics, metals = stackup_reader.read_substrate(os.path.join(path, "combined.xml"))
  polygons = {}
  for polygon in gdstk.read_gds(os.path.join(path, "layout.gds")).top_level()[0].get_polygons():
    polygons.setdefault(polygon.layer, []).append(polygon.points)

  def part(layer, name):
    return 1 if name.startswith("die") or layer >= 1000 else 0

  found = []
  for d in dielectrics.dielectrics:
    for points in polygons.get(int(d.gdsboundary), []):
      found.append((d.name, "dielectric", part(int(d.gdsboundary), d.name), points, d.zmin, d.zmax))
  seen = set()
  for m in metals.metals:
    layer = int(m.layernum)
    if m.name.split("_", 1)[-1] in ("CuPillar", "SnAgCap"):
      if layer in seen:        # both dies' bumps are on the same GDS layer: one set of shapes
        continue
      seen.add(layer)
    for points in polygons.get(layer, []):
      found.append((m.name, "metal", part(layer, m.name), points, m.zmin, m.zmax))
  top_metal = next(m for m in metals.metals if m.name == "TopMetal2")
  for layer, points_list in polygons.items():
    if 201 <= layer <= 299:
      for points in points_list:
        die_metal = next((m for m in metals.metals if int(m.layernum) in (1134, 2134)), None)
        on_die = folder.startswith("03") or layer == 201
        z = die_metal.zmin if on_die else top_metal.zmax
        found.append((f"port {layer}", "port", 1 if on_die else 0, points, z, z + 3))
  return found


def prism(points, zmin, zmax):
  n = len(points)
  bottom = np.column_stack([points, np.full(n, zmin)])
  top = np.column_stack([points, np.full(n, zmax)])
  faces = [[n, *range(n - 1, -1, -1)], [n, *range(n, 2 * n)]]
  faces += [[4, i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
  return pv.PolyData(np.vstack([bottom, top]), np.hstack(faces)).triangulate()


def outline(points, zmin, zmax):
  """the edges of a prism, without the triangles"""
  n = len(points)
  vertices = np.vstack([np.column_stack([points, np.full(n, z)]) for z in (zmin, zmax)])
  lines = []
  for i in range(n):
    lines += [[2, i, (i + 1) % n], [2, n + i, n + (i + 1) % n], [2, i, n + i]]
  return pv.PolyData(vertices, lines=np.hstack(lines))


def label(image, points):
  """Write labels with a leader line: (text, x, y of the text, x, y it points to), in pixels. No
     line for a text on the point itself."""
  draw = ImageDraw.Draw(image)
  font = ImageFont.truetype("arial.ttf", 34)
  for text, x, y, to_x, to_y in points:
    x1, y1, x2, y2 = draw.multiline_textbbox((x, y), text, font=font, anchor="mm", align="center")
    start = (min(max(to_x, x1), x2), y2 + 8 if to_y > y else y1 - 8)
    if y1 - 8 < to_y < y2 + 8:
      start = (x2 + 8 if to_x > x else x1 - 8, y)
    if (x, y) == (to_x, to_y):
      draw.multiline_text((x, y), text, font=font, fill="#222222", anchor="mm", align="center")
      continue
    draw.line([start, (to_x, to_y)], fill="#222222", width=3)
    draw.ellipse([to_x - 6, to_y - 6, to_x + 6, to_y + 6], fill="#222222")
    draw.multiline_text((x, y), text, font=font, fill="#222222", anchor="mm", align="center")


def to_pixels(plotter, point, height):
  renderer = plotter.renderer
  renderer.SetWorldPoint(*point, 1.0)
  renderer.WorldToDisplay()
  x, y, _ = renderer.GetDisplayPoint()
  return x, height - y


def render(folder, name, lift, labels):
  """labels: (text, offset of the text in pixels, point in the model in um; z is lifted with the
     dies if the 4th value is True)"""
  width, height = 2400, 1600
  plotter = pv.Plotter(off_screen=True, window_size=(width, height), lighting="three lights")
  plotter.set_background("white")
  plotter.enable_depth_peeling(16)
  for solid, kind, part, points, zmin, zmax in solids(folder):
    if kind == "dielectric" and lift and solid.endswith("_bondline"):
      continue                # would hide the bumps
    dz = lift if part else 0
    color, opacity = PORT if kind == "port" else style(kind, solid)
    plotter.add_mesh(prism(points, zmin + dz, zmax + dz), color=color, opacity=opacity,
                     ambient=0.35, diffuse=0.65)
    if kind == "dielectric" and (zmax - zmin > 20 or solid.startswith("Passive")):
      plotter.add_mesh(outline(points, zmin + dz, zmax + dz), color="#4a5a75",
                       line_width=2.5 if zmax - zmin > 20 else 1)
  plotter.enable_parallel_projection()
  plotter.view_vector((0.35, -1.0, 0.75), (0, 0, 1))
  plotter.reset_camera()
  plotter.camera.zoom(1.0)
  plotter.show(auto_close=False)
  image = Image.fromarray(plotter.screenshot(return_img=True))
  found = []
  for text, (dx, dy), (x, y, z, lifted) in labels:
    to_x, to_y = to_pixels(plotter, (x, y, z + (lift if lifted else 0)), height)
    found.append((text, to_x + dx, to_y + dy, to_x, to_y))
  plotter.close()
  label(image, found)
  box = ImageChops.difference(image, Image.new("RGB", image.size, "white")).getbbox()
  box = (max(box[0] - 20, 0), max(box[1] - 20, 0), min(box[2] + 20, width), min(box[3] + 20, height))
  path = os.path.join(EXAMPLES, folder, name)
  image.crop(box).save(path, optimize=True)
  print("wrote", os.path.normpath(path))


if __name__ == "__main__":
  common = [("interposer", (0, 0), (330, 0, 120, False)),
            ("copper pillar\nbumps", (-330, -60), (110, 110, 262, True))]
  render("01_direct_bond", "model_3d.png", 0,
         [("interposer", (0, 0), (330, 0, 120, False)), ("die 1, face up", (-260, -70), (230, 460, 450, True)),
          ("pads of the die\n(TopMetal2)", (420, -120), (560, 390, 449, True)),
          ("pads of the interposer", (430, 70), (715, 120, 248, False))])
  one = common + [("die 1, face down", (-260, -70), (100, 460, 492, True))]
  render("02_flip_chip_cupillar", "model_3d.png", 0,
         one + [("underfill", (330, 40), (480, 60, 270, True)), ("port 2", (420, -200), (690, 265, 250, False)),
                ("port 1", (560, -250), (310, 262, 295, True))])
  render("02_flip_chip_cupillar", "model_exploded.png", LIFT,
         one + [("die's TopMetal2", (440, -190), (460, 335, 297, True)),
                ("interposer's TopMetal2", (330, -150), (640, 335, 248, False))])
  two = common + [("die 1", (-200, -70), (100, 460, 492, True)), ("die 2", (200, -70), (1060, 460, 492, True))]
  render("03_two_dies", "model_3d.png", 0, two + [("underfill", (330, 130), (1120, 60, 270, True))])
  render("03_two_dies", "model_exploded.png", LIFT, two)
