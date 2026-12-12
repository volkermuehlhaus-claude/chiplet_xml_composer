"""Make the pictures and the finished files of examples/04_from_kicad, from IHP's files in that folder.

Needs the layout of the dies (get_die_layout.py), a copy of klayout_em_export next to this repository, and KLayout.
Run it on a machine with a screen (nothing is shown): python tools/make_example_04.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile

import gdstk

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))

from PIL import Image, ImageChops, ImageDraw, ImageFont
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtWidgets import QApplication, QStyleFactory

import make_3d_images as images_3d

HERE = os.path.join(ROOT, "examples", "04_from_kicad")
DONE = os.path.join(HERE, "finished")
IMAGES = os.path.join(HERE, "images")
AREA = (131324.0, -67893.0, 131584.0, -67783.0)         # around the three bumps at the top of U1
PORTS = ((131491.6, -67843.0), (131470.0, -67875.0))     # in a gap on the interposer, and on the die

# the metals of the saved layout, and the ports
PICTURE = """
import pya
box = pya.DBox(%r, %r, %r, %r)
view = pya.LayoutView()
view.load_layout(%r, False)
view.load_layer_props(%r)
view.set_config("background-color", "#ffffff")
view.set_config("grid-visible", "false")
view.set_config("text-visible", "false")
for layer in (201, 202):
    p = pya.LayerPropertiesNode()
    p.source = "%%d/0" %% layer
    p.fill_color, p.frame_color, p.dither_pattern = 0xd00000, 0xd00000, 0
    view.insert_layer(view.end_layers(), p)
view.max_hier()
view.zoom_box(box)
view.save_image(%r, %d, %d)
"""

# KLayout's window with the saved layout: the Layers list shows the names from the .lyp file. Run with the GUI
# (not -z), so that the window is drawn; with klayout_em_export installed, it loads the .lyp by itself.
WINDOW = """
import pya
app = pya.Application.instance()
window = app.main_window()


def settle(n=40):
    for _ in range(n):
        app.process_events()


def value(v):
    return v() if callable(v) else v


try:
    window.resize(1500, 860)
    window.load_layout(%r, 1)
    view = window.current_view()
    settle()
    if not any("(interposer)" in node.name for node in view.each_layer()):
        view.load_layer_props(%r, True)          # without the plug-in
    view.set_config("background-color", "#ffffff")
    view.set_config("grid-visible", "false")
    view.max_hier()
    docks = {value(w.windowTitle): w for w in window.findChildren() if type(w).__name__.startswith("QDockWidget")}
    for title, dock in docks.items():
        if title != "Layers":
            dock.hide()
    window.resizeDocks([docks["Layers"]], [430], pya.Qt.Horizontal)
    settle()
    view.zoom_box(pya.DBox(%r, %r, %r, %r))
    settle(80)
    window.grab().save(%r)
finally:
    app.exit(0)
"""


def window_pictures ():
  from chiplet_xml_composer.gui.layout_view import NextStepDialog, SaveLayoutDialog
  from chiplet_xml_composer.gui.main_window import MainWindow
  app = QApplication.instance() or QApplication([])
  app.styleHints().setColorScheme(Qt.ColorScheme.Light)
  app.setStyle(QStyleFactory.create("Fusion"))
  window = MainWindow()
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1160, 720)
  window.show()
  QApplication.setActiveWindow(window)

  def shot (name, widget=window):
    for _ in range(5):
      app.processEvents()
    widget.grab().save(os.path.join(IMAGES, name))

  window.open_file(os.path.join(HERE, "two_die_interposer", "outputs", "two_die_interposer.chiplet"))
  shot("1_open.png")
  window.set_stackup("interposer", os.path.join(ROOT, "test_data", "interposer_IntM4TM2.xml"))
  window.set_stackup("U1", os.path.join(ROOT, "test_data", "SG13G2_die.xml"))
  window.edit(lambda a: a.load_bump_file(os.path.join(HERE, "interconnect_methods.json")))
  for part in ("interposer", "U1", "U2"):
    window.edit(lambda a: a.use_thickness(a.part(part)))
  assert window.result.ok() and not window.result.problems, [p.text for p in window.result.problems]
  window.tabs.setCurrentIndex(0)
  shot("2_assembly.png")
  window.tabs.setCurrentIndex(3)
  shot("3_layout.png")
  window.set_layout_area(AREA)
  x1, y1, x2, y2 = AREA
  window.layout_panel.picture.fitInView(QRectF(QPointF(x1 - 250, y1 - 250), QPointF(x2 + 250, y2 + 250)), Qt.KeepAspectRatio)
  shot("4_area.png")
  for dialog, name in ((SaveLayoutDialog(window, AREA), "5_save.png"),
                       (NextStepDialog(window, "C:/my_chips/two_die_interposer_layout.gds"), "5_next.png")):
    dialog.setAttribute(Qt.WA_DontShowOnScreen)
    dialog.show()
    shot(name, dialog)
    dialog.close()
  return window.assembly, window.result


def klayout_picture (gds, layers, out, width=1100, height=520):
  import em_cli
  x, y = (AREA[0] + AREA[2]) / 2, (AREA[1] + AREA[3]) / 2
  w = AREA[2] - AREA[0] + 12
  box = (x - w / 2, y - w / 2 * height / width, x + w / 2, y + w / 2 * height / width)
  with tempfile.TemporaryDirectory() as folder:
    script = os.path.join(folder, "picture.py")
    with open(script, "w") as f:
      f.write(PICTURE % (*box, gds, layers, out, width, height))
    subprocess.run([em_cli.find_klayout(), "-z", "-nc", "-rx", "-r", script], check=True, timeout=120)
  image = Image.open(out).convert("RGB")
  draw, font = ImageDraw.Draw(image), ImageFont.truetype("segoeuib.ttf", 26)
  scale = width / w
  for text, at, (tx, ty), edge in (("Port 1\non the interposer", PORTS[0], (690, 55), 35),
                                  ("Port 2\non the die", PORTS[1], (690, 478), -35)):
    px, py = (at[0] - box[0]) * scale, (box[3] - at[1]) * scale
    draw.line((tx, ty + edge, px, py), fill="#a00000", width=3)
    draw.multiline_text((tx, ty), text, fill="#a00000", font=font, anchor="mm", align="center",
                        stroke_width=5, stroke_fill="white")
  image.save(out)


def layers_window (gds, out):
  """KLayout's window with the saved layout and its layer names. KLayout opens for a few seconds; its settings
  are not saved (-t), and those of klayout_em_export go to a scratch file."""
  import em_cli
  x1, y1, x2, y2 = AREA
  with tempfile.TemporaryDirectory() as folder:
    script = os.path.join(folder, "window.py")
    with open(script, "w") as f:
      f.write(WINDOW % (gds, layout_file(gds), x1 - 15, y1 - 15, x2 + 15, y2 + 15, out))
    env = dict(os.environ, KLAYOUT_EM_EXPORT_SETTINGS=os.path.join(folder, "settings.json"))
    subprocess.run([em_cli.find_klayout(), "-t", "-r", script], check=True, timeout=180, env=env)


def layout_file (gds):
  from chiplet_xml_composer import layout
  return layout.layers_path(gds)


def model_picture (gds, stackup, out):
  """The metal of the model in 3D, true to scale, without the dielectrics"""
  import pyvista as pv
  from gds2palace import stackup_reader
  with contextlib.redirect_stdout(io.StringIO()):
    _, _, metals = stackup_reader.read_substrate(stackup)
  z = {m.name: (m.zmin, m.zmax) for m in metals.metals}
  drawn = {501 if "SnAgCap" in m.name else 500 if "CuPillar" in m.name else int(m.layernum): m.name
           for m in metals.metals}
  z_ports = {201: z["TopMetal2"], 202: z["TopMetal2_3"]}
  width, height = 2400, 1500
  plotter = pv.Plotter(off_screen=True, window_size=(width, height), lighting="three lights")
  plotter.set_background("white")
  colors = {500: images_3d.PILLAR[0], 501: images_3d.CAP[0], 201: images_3d.PORT[0], 202: images_3d.PORT[0]}
  x0, y0 = AREA[0], AREA[1]
  shapes = gdstk.read_gds(gds).top_level()[0].get_polygons()
  shapes = [piece for layer in sorted({p.layer for p in shapes})
            for merged in gdstk.boolean([p for p in shapes if p.layer == layer], [], "or", layer=layer)
            for piece in merged.fracture(max_points=5)]
  for polygon in shapes:
    heights = z_ports.get(polygon.layer) or z.get(drawn.get(polygon.layer))
    if heights is None:
      continue
    color = colors.get(polygon.layer) or (images_3d.METAL[0] if polygon.layer < 1000 else "#5b8fd0")
    points = polygon.points - (x0, y0)
    plotter.add_mesh(images_3d.prism(points, *heights), color=color, ambient=0.35, diffuse=0.65)
  top = z["TopMetal2"][0]
  plate = [(0, 0), (AREA[2] - x0, 0), (AREA[2] - x0, AREA[3] - y0), (0, AREA[3] - y0)]
  plotter.add_mesh(images_3d.prism(images_3d.np.array(plate), top - 3, top - 0.2), color="#cfdde8", lighting=False)
  plotter.enable_parallel_projection()
  plotter.view_vector((0.35, -1.0, 0.45), (0, 0, 1))
  plotter.reset_camera()
  plotter.show(auto_close=False)
  image = Image.fromarray(plotter.screenshot(return_img=True))
  labels = []
  middle = {201: PORTS[0], 202: PORTS[1]}
  pillar = sum(z["U1_CuPillar"]) / 2
  for text, (dx, dy), (x, y, height_z) in (
      ("interposer", (-160, 260), (x0 + 30, y0 + 25, top)),
      ("metal of the die", (-330, -240), (x0 + 60, y0 + 90, z["TopMetal2_3"][1])),
      ("copper pillar", (-330, 60), (x0 + 36, y0 + 44, pillar)),
      ("port 1", (560, 260), (*middle[201], z_ports[201][1])),
      ("port 2", (150, -420), (*middle[202], z_ports[202][0]))):
    at = images_3d.to_pixels(plotter, (x - x0, y - y0, height_z), height)
    labels.append((text, at[0] + dx, at[1] + dy, *at))
  plotter.close()
  images_3d.label(image, labels)
  box = ImageChops.difference(image, Image.new("RGB", image.size, "white")).getbbox()
  image.crop((max(box[0] - 20, 0), max(box[1] - 20, 0), min(box[2] + 20, width), min(box[3] + 20, height))).save(out, optimize=True)


def main ():
  import em_cli
  from chiplet_xml_composer import layout
  os.makedirs(DONE, exist_ok=True)
  os.makedirs(IMAGES, exist_ok=True)
  assembly, result = window_pictures()
  gds = os.path.join(DONE, "assembly.gds")
  stackup = layout.stackup_path(gds)
  layout.save_layout(assembly, result, gds, AREA, simplify=True)

  def em (command, **request):
    answer = em_cli.run(dict(command=command, stackup=stackup, **request))
    assert answer["ok"], answer
    return answer

  with tempfile.TemporaryDirectory() as folder:
    ports = os.path.join(folder, "ports.gds")
    for i, (x, y) in enumerate(PORTS):
      print(em("add_inplane_port", gds=ports if i else gds, x=x, y=y, reach=40, output=ports, overwrite=True))
    out = os.path.join(DONE, "assembly_em.gds")
    em("export", gds=ports, out=out)
    klayout_picture(ports, layout.layers_path(gds), os.path.join(IMAGES, "6_ports.png"))
  layers_window(gds, os.path.join(IMAGES, "6_layers.png"))
  # the settings for setupEM: files from the same folder. Without air_around, setupEM would take the margin for it
  path = os.path.join(DONE, "assembly_em.simcfg")
  with open(path) as f:
    settings = json.load(f)
  settings["saved_values"].update(GdsFile="assembly_em.gds", SubstrateFile="assembly.xml", air_around=200)
  with open(path, "w") as f:
    json.dump(settings, f, indent=4)
  os.remove(os.path.join(DONE, "assembly_em_portmap.json"))      # only for Create Circuit, has absolute paths
  model_picture(out, stackup, os.path.join(IMAGES, "7_model.png"))


if __name__ == "__main__":
  main()
