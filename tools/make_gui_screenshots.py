"""Make the screenshots of the window for doc/GUI.md: doc/images/gui_*.png

Run it from anywhere on a machine with a screen: python tools/make_gui_screenshots.py
The window is drawn but not shown. (With QT_QPA_PLATFORM=offscreen, the pictures have no text.)
"""
import os
import sys
import tempfile

import gdstk
import yaml

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QStyleFactory

OUT = os.path.join(ROOT, "doc", "images")


def demo (folder):
  """The files of a made-up assembly from KiCad. Returns the path of its .chiplet file."""
  sg13g2 = gdstk.Library()
  die = sg13g2.new_cell("DIE")
  die.add(gdstk.rectangle((-250, -200), (250, 200), layer=39))
  pads = [(x, y) for x in (-200, -100, 0, 100, 200) for y in (-150, 150)] + [(x, y) for x in (-200, 200) for y in (-50, 50)]
  die.add(*[gdstk.rectangle((x - 30, y - 30), (x + 30, y + 30), layer=134) for x, y in pads])
  die.add(gdstk.FlexPath([(-200, 50), (-60, 50), (-60, -60), (60, -60), (60, 50), (200, 50)], 12, layer=134))
  sg13g2.write_gds(os.path.join(folder, "die.gds"))
  intm4tm2 = gdstk.Library()
  cell = intm4tm2.new_cell("INTERPOSER")
  cell.add(gdstk.rectangle((0, 0), (1700, 800), layer=235))
  for middle in (450, 1250):
    for x, y in pads:
      cell.add(gdstk.rectangle((middle + x - 25, 400 + y - 25), (middle + x + 25, 400 + y + 25), layer=134))
      if abs(y) > 100:            # a line to a pad at the edge
        edge = (middle + 1.4 * x, 400 + 2.2 * y)
        cell.add(gdstk.FlexPath([(middle + x, 400 + y), (middle + x, 400 + 1.6 * y), edge], 8, layer=134),
                 gdstk.rectangle((edge[0] - 35, edge[1] - 35), (edge[0] + 35, edge[1] + 35), layer=134))
      cell.add(*[gdstk.ellipse((middle + x, 400 + y), 22, layer=n, datatype=35) for n in (500, 501)])
  cell.add(*[gdstk.FlexPath([(650, y), (1050, y)], 16, layer=134) for y in (350, 450)])
  intm4tm2.write_gds(os.path.join(folder, "interposer.gds"))
  parts = [dict(id="interposer", type="interposer", technology="intm4tm2", layout="interposer.gds", anchor="bbox_center")]
  for name, x in (("U1", 450.0), ("U2", 1250.0)):
    parts.append(dict(id=name, type="die", technology="sg13g2", layout="die.gds", anchor="gds_origin",
                      orientation="flip_chip", connection="cupillar_opt1", position=dict(x=x, y=400.0, z=0.0)))
  path = os.path.join(folder, "demo.chiplet")
  with open(path, "w") as f:
    yaml.safe_dump(dict(format_version="1.0", assembly=dict(name="demo"), technologies=dict(intm4tm2={}, sg13g2={}),
                        components=parts), f)
  return path


def main ():
  app = QApplication([])
  app.styleHints().setColorScheme(Qt.ColorScheme.Light)
  app.setStyle(QStyleFactory.create("Fusion"))
  from chiplet_xml_composer.gui.main_window import MainWindow
  from chiplet_xml_composer.gui.panels import MaterialDialog
  window = MainWindow()
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1160, 720)
  window.show()
  QApplication.setActiveWindow(window)      # the menus of a window that is not active are grey

  def shot (name):
    for _ in range(5):
      app.processEvents()
    window.grab().save(os.path.join(OUT, f"gui_{name}.png"))

  shot("start")
  window.open_example("03_two_dies")
  window.select("die1")
  shot("window")
  window.tabs.setCurrentIndex(2)
  shot("gds_layers")

  with tempfile.TemporaryDirectory() as folder:
    window.open_file(demo(folder))
    window.set_stackup("interposer", os.path.join(ROOT, "test_data", "interposer_IntM4TM2.xml"))
    window.set_stackup("U1", os.path.join(ROOT, "test_data", "SG13G2_die.xml"))
    window.tabs.setCurrentIndex(3)
    window.set_layout_area((560.0, 190.0, 1140.0, 610.0))
    shot("layout")

  dialog = MaterialDialog(window, "SnAg", window.assembly.materials())
  dialog.setAttribute(Qt.WA_DontShowOnScreen)
  dialog.show()
  for _ in range(5):
    app.processEvents()
  dialog.grab().save(os.path.join(OUT, "gui_material.png"))


if __name__ == "__main__":
  main()
