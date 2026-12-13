"""The pictures of examples/05_thermal (images/), from its files. Called by make_example_05.py; alone:

  python tools/make_example_05_pictures.py [RUN_FOLDER]

RUN_FOLDER: the Elmer run of the example (default: finished/elmer_model/t582_assembly_thermal_data), for the
temperature pictures. Needs KLayout and IHP's PDK as make_example_05.py, and a screen-capable Windows session (no
window is shown).
"""
import faulthandler
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageChops, ImageDraw, ImageFont

import make_example_05 as ex

PDK_LYP = os.path.join(ex.PDK, "ihp-sg13g2", "libs.tech", "klayout", "tech", "sg13g2.lyp")
FONT = "segoeuib.ttf"
INK = "#a00000"

# KLayout in batch mode: one layout, zoomed to a box, with layer properties; optional colors for marker layers
PICTURE = """
import sys
sys.path.insert(0, {python!r})
from klayout_em_export import cli
cli.load_pdk({pdk!r})
import pya
view = pya.LayoutView()
view.load_layout({gds!r}, "sg13g2", False)
view.load_layer_props({lyp!r})
view.set_config("background-color", "#ffffff")
view.set_config("grid-visible", "false")
view.set_config("text-visible", "false")
for node in view.each_layer():
    node.visible = True
for layer, color in {markers!r}:
    p = pya.LayerPropertiesNode()
    p.source = "%d/0" % layer
    p.fill_color, p.frame_color, p.dither_pattern = color, color, 0
    view.insert_layer(view.end_layers(), p)
view.max_hier()
view.zoom_box(pya.DBox({box[0]!r}, {box[1]!r}, {box[2]!r}, {box[3]!r}))
view.save_image({out!r}, {width!r}, {height!r})
"""


def klayout_picture (gds, lyp, box, out, width, height, markers=()):
  """A KLayout picture of gds within box (x1, y1, x2, y2 in µm, widened to the picture's shape). Returns the box and
  a function from layout coordinates to pixels."""
  import em_cli
  x1, y1, x2, y2 = box
  scale = min(width / (x2 - x1), height / (y2 - y1))
  cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
  box = (cx - width / scale / 2, cy - height / scale / 2, cx + width / scale / 2, cy + height / scale / 2)
  with tempfile.TemporaryDirectory() as folder:
    script = os.path.join(folder, "picture.py")
    with open(script, "w", encoding="utf-8") as f:
      f.write(PICTURE.format(python=os.path.join(ROOT, "..", "klayout_em_export", "python"),
                             pdk=os.path.abspath(ex.PDK), gds=gds, lyp=lyp, markers=list(markers), box=box, out=out,
                             width=width, height=height))
    subprocess.run([em_cli.find_klayout(), "-zz", "-nc", "-rx", "-r", script], check=True, timeout=300)
  return lambda x, y: ((x - box[0]) * scale, (box[3] - y) * scale)


def label (draw, text, at, to, size=24):
  """text at a pixel position, with a line to the pixel position `to`"""
  font = ImageFont.truetype(FONT, size)
  if to:
    draw.line((at[0], at[1], to[0], to[1]), fill=INK, width=3)
  draw.multiline_text(at, text, fill=INK, font=font, anchor="mm", align="center", stroke_width=5, stroke_fill="white")


def die_pictures ():
  """The die as designed, and its transistors with their powers"""
  out = os.path.join(ex.IMAGES, "2_die.png")
  to_pixels = klayout_picture(ex.DIE, PDK_LYP, (-80, -90, 510, 310), out, 1100, 760)
  image = Image.open(out).convert("RGB")
  draw = ImageDraw.Draw(image)
  x1, y1 = to_pixels(228, 182)
  x2, y2 = to_pixels(300, 125)
  draw.rectangle((x1, y1, x2, y2), outline=INK, width=4)
  label(draw, "the 8 transistors", (x2 + 150, y1 - 60), (x2, y1))
  image.save(out)

  out = os.path.join(ex.IMAGES, "2_transistors.png")
  to_pixels = klayout_picture(ex.DIE, PDK_LYP, (226, 123, 302, 182), out, 1100, 850)
  image = Image.open(out).convert("RGB")
  draw = ImageDraw.Draw(image)
  label(draw, "4 × 12.5 mW", to_pixels(255, 178), None, 30)
  label(draw, "4 × 5 mW", to_pixels(285, 150), None, 30)
  image.save(out)


def export_picture ():
  """The die's thermal export: each transistor's heat source on a GDS layer of its own"""
  thermal_map = ex._json(ex.DIE_MAP)
  colors = [0xd7191c, 0xfdae61, 0x2c7bb6, 0x1a9641, 0x7b3294, 0xe66101, 0x008837, 0x5e3c99]
  markers = [(s["layer"], colors[i % len(colors)]) for i, s in enumerate(thermal_map["sources"])]
  out = os.path.join(ex.IMAGES, "2_export.png")
  to_pixels = klayout_picture(ex.DIE_EXPORT, PDK_LYP, (226, 123, 302, 182), out, 1100, 850, markers)
  image = Image.open(out).convert("RGB")
  draw = ImageDraw.Draw(image)
  for source in thermal_map["sources"]:
    x1, y1, x2, y2 = source["bbox_um"]
    at = to_pixels(x2 + 2.4, (y1 + y2) / 2) if x1 < 260 else to_pixels((x1 + x2) / 2, y2 + 0.7)
    label(draw, str(source["layer"]), at, None, 26)
  image.save(out)


def assembly_picture ():
  """The assembly's thermal layout, as saved, with the layer names of the composer"""
  from chiplet_xml_composer import layout
  out = os.path.join(ex.IMAGES, "5_assembly.png")
  to_pixels = klayout_picture(ex.LAYOUT, layout.layers_path(ex.LAYOUT), (-270, -200, 1400, 420), out, 1500, 560)
  image = Image.open(out).convert("RGB")
  draw = ImageDraw.Draw(image)
  label(draw, "U1, face down (x 275 to 855 µm)", to_pixels(565, 375), to_pixels(565, 305))
  label(draw, "interposer", to_pixels(1150, 375), to_pixels(1150, 290))
  label(draw, "heat sources of U1\n(layers 3202 to 3209)", to_pixels(760, -150), to_pixels(540, 150))
  image.save(out)


def stackup_picture ():
  from chiplet_xml_composer import layout
  out = os.path.join(ex.IMAGES, "5_stackup.png")
  subprocess.run([sys.executable, os.path.join(ROOT, "tools", "render_stackup_preview.py"),
                  layout.stackup_path(ex.LAYOUT), out, "--width", "1000", "--height", "1100"], check=True)


def _cropped (path, margin=20):
  image = Image.open(path).convert("RGB")
  box = ImageChops.difference(image, Image.new("RGB", image.size, "white")).getbbox()
  image.crop((max(box[0] - margin, 0), max(box[1] - margin, 0), min(box[2] + margin, image.width),
              min(box[3] + margin, image.height))).save(path, optimize=True)


def temperature_pictures (run):
  """The solved temperature (a cut through the hot transistors, the plane of the transistors) and the heat flux"""
  viewer = os.path.join(ROOT, "..", "setupEM", "src", "setupEM", "field_viewer.py")
  y = 162.0                     # through the four 12.5 mW transistors (y 146 to 177 µm)
  # the die (x 275 to 855 µm) in the middle; the cut leaves white below the interposer for the legend's black text
  for name, options in (("7_temperature_cut.png", ["--clip-axis", "Y", "--clip-position", str(y), "--view-axis", "Y-",
                                                   "--focus", "565", str(y), "200", "--zoom", "2.0"]),
                        ("7_temperature_plane.png", ["--clip-axis", "Z", "--clip-max", "--view-axis", "Z+",
                                                     "--focus", "565", "110", "330", "--zoom", "2.2"])):
    out = os.path.join(ex.IMAGES, name)
    subprocess.run([sys.executable, viewer, "--run-path", run, "--source", "elmer_thermal", "--field", "temp",
                    "--color-scheme", "plasma", "--orthographic"] + options + ["--screenshot", out], check=True)
    _cropped(out)
  # the heat flux in the die's metal, down the pillars and into the interposer: cuts through the two rows of pillars
  # (y 35 µm: the ground pillars at the ends, y 110 µm: the signal pillars next to the transistors), the die's centre
  # in the middle. 40 dB (2.5e4 to 2.5e8 W/m²) keeps die, underfill, pillars and interposer apart; arrow length on
  # 3 decades, so the weak flux far from the pillars stays visible.
  for y in (35, 110):
    out = os.path.join(ex.IMAGES, f"7_heat_flux_y{y}.png")
    subprocess.run([sys.executable, viewer, "--run-path", run, "--source", "elmer_thermal",
                    "--array", "temperature flux", "--log-range-db", "40", "--arrows", "--arrow-length", "log3",
                    "--arrow-size", "2.5", "--clip-axis", "Y", "--clip-position", str(y), "--view-axis", "Y-",
                    "--focus", "565", str(y), "330", "--zoom", "2.8", "--screenshot", out], check=True)
    _cropped(out)


def window_pictures ():
  """The composer's window on the way, and its dialogs for a thermal save"""
  from PySide6.QtCore import Qt
  from PySide6.QtWidgets import QApplication, QStyleFactory
  from chiplet_xml_composer import layout
  from chiplet_xml_composer.gui.layout_view import NextStepDialog, SaveLayoutDialog
  from chiplet_xml_composer.gui.main_window import MainWindow
  app = QApplication.instance() or QApplication([])
  app.styleHints().setColorScheme(Qt.ColorScheme.Light)
  app.setStyle(QStyleFactory.create("Fusion"))
  window = MainWindow()
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1160, 720)
  window.show()

  def shot (name, widget=window):
    for _ in range(5):
      app.processEvents()
    widget.grab().save(os.path.join(ex.IMAGES, name))

  # the window keeps what you set in NAME.chiplet.settings.json next to the .chiplet: none at the start, so that the
  # first picture shows the assembly as KiCad gives it, and none left behind (the example's reader starts the same way)
  from chiplet_xml_composer.assembly import SETTINGS_SUFFIX
  settings = ex.CHIPLET + SETTINGS_SUFFIX
  if os.path.exists(settings):
    os.remove(settings)
  window.open_file(ex.CHIPLET)
  shot("3_open.png")
  window.set_simulation("thermal")
  window.set_stackup("interposer", ex.INTERPOSER_STACKUP)
  window.set_stackup("U1", ex.DIE_STACKUP)
  window.edit(lambda a: a.load_material_file(ex.MATERIALS))
  window.edit(lambda a: setattr(a.part("U1"), "thermal_export", ex.DIE_MAP))
  window.select("U1")
  assert window.result.ok() and not window.result.problems, [p.text for p in window.result.problems]
  shot("3_die_page.png")
  window.tabs.setCurrentIndex(3)
  shot("4_layout.png")
  report = json.loads(json.dumps(layout.save_layout(window.assembly, window.result,
                                                    os.path.join(tempfile.mkdtemp(), "t582_assembly_thermal.gds"),
                                                    thermal=True)))
  dialog = SaveLayoutDialog(window, None, thermal=True)
  for widget, name in ((dialog, "4_save.png"),
                       (NextStepDialog(window, "C:/my_chips/t582_assembly_thermal.gds", report, thermal=True),
                        "4_next.png")):
    widget.setAttribute(Qt.WA_DontShowOnScreen)
    widget.show()
    shot(name, widget)
    widget.close()
  window.dirty = False          # else closing asks whether to save, in a dialog that is never on screen
  window.close()
  if os.path.exists(settings):
    os.remove(settings)


def setup_thermal_picture ():
  """setupThermal with the assembly's .tsimcfg: the heat sources of U1 with their names and powers"""
  from PySide6.QtCore import Qt
  from PySide6.QtWidgets import QApplication, QMessageBox
  from chiplet_xml_composer import layout
  import setupEM.setupThermal as setup_thermal
  app = QApplication.instance() or QApplication([])
  for name in ("information", "warning", "critical"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
  QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)   # never a dialog on screen
  window = setup_thermal.MainWindow()
  window._add_recent_file = lambda *a: None          # the user's recent files and window layout stay
  window._keeps_window_layout = lambda: False
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1200, 760)
  window.show()
  window.load_configuration_from_file(layout.thermal_files(ex.LAYOUT)[0])
  window.tabs_widget.setCurrentWidget(window.thermal_tab)
  for _ in range(10):
    app.processEvents()
  window.grab().save(os.path.join(ex.IMAGES, "6_setupthermal.png"))
  window._script_dirty = False
  window.close()


def main (run=None):
  faulthandler.dump_traceback_later(600, exit=True)     # a dialog that waits for a click: say where, and stop
  os.makedirs(ex.IMAGES, exist_ok=True)
  import make_example_05_sketches
  make_example_05_sketches.main()
  die_pictures()
  export_picture()
  assembly_picture()
  stackup_picture()
  window_pictures()
  setup_thermal_picture()
  run = run or os.path.join(ex.DONE, "elmer_model", ex.NAME + "_data")
  if os.path.isdir(run):
    temperature_pictures(run)
  else:
    print("no Elmer run in", run, ": no temperature pictures")


if __name__ == "__main__":
  main(sys.argv[1] if len(sys.argv) > 1 else None)
