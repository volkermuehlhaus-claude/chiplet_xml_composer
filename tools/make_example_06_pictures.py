"""The window pictures of examples/06_em_split (images/), from its files, and its sketches:

  python tools/make_example_06_pictures.py

Run make_example_06.py first. Needs setupEM and a screen-capable Windows session (no window is shown).
"""
import faulthandler
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_example_06 as ex

IMAGES = os.path.join(ex.HERE, "images")
SHOWN_FOLDER = "C:/my_chips"          # the folder the dialogs name, instead of the one on this machine


def composer_pictures():
  """The composer's window on the way: stackups chosen, the area marked, ready to split, the split dialogs"""
  from PySide6.QtCore import Qt
  from PySide6.QtWidgets import QApplication, QStyleFactory
  from chiplet_xml_composer import layout, split
  from chiplet_xml_composer.assembly import SETTINGS_SUFFIX
  from chiplet_xml_composer.gui.layout_view import NextStepDialog, SplitDialog, SplitDoneDialog
  from chiplet_xml_composer.gui.main_window import MainWindow
  app = QApplication.instance() or QApplication([])
  app.styleHints().setColorScheme(Qt.ColorScheme.Light)
  app.setStyle(QStyleFactory.create("Fusion"))
  window = MainWindow()
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1160, 720)
  window.show()

  def shot(name, widget=window):
    for _ in range(5):
      app.processEvents()
    widget.grab().save(os.path.join(IMAGES, name))
    print("wrote", name)

  # the window keeps what you set in NAME.chiplet.settings.json next to the .chiplet: none at the start, and none
  # left behind (the example's reader starts the same way)
  settings = ex.CHIPLET + SETTINGS_SUFFIX
  if os.path.exists(settings):
    os.remove(settings)
  window.open_file(ex.CHIPLET)
  window.set_simulation("em")
  window.set_stackup("interposer", ex.INTERPOSER_STACKUP)
  window.set_stackup("U1", ex.DIE_STACKUP)
  # U1's Devices row: From an EM export..., the die's port map from step 1
  window.edit(lambda a: setattr(a.part("U1"), "em_export", os.path.splitext(ex.DIE_EM)[0] + "_portmap.json"))
  window.select("U1")
  assert window.result.ok(), [p.text for p in window.result.problems]
  shot("2_die_page.png")
  window.edit(lambda a: setattr(a, "layout_area", ex.AREA))
  window.tabs.setCurrentIndex(3)
  shot("3_layout.png")
  # the save's report, as File > Save layout and stackup shows it (the example's save, not saved again)
  report = {"devices": {"U1": 1}, "ports": {"U1": 2}, "without": [], "notes": []}
  saved = NextStepDialog(window, f"{SHOWN_FOLDER}/{os.path.basename(ex.LAYOUT)}", report)
  # as after the save in step 3 and the export in KLayout in step 4: the layout of the example, not saved again
  window.saved_layout, window.layout_state = ex.LAYOUT, window._layout_state()
  window.refresh()
  assert window.split_action.isEnabled()
  shot("5_ready.png")
  exported = layout.exported_model(ex.LAYOUT)
  bumps = split.model_bumps(window.result, exported)
  marked = {i for i, b in enumerate(bumps) if abs(b.center[1] - ex.SIGNAL_Y) < 1}
  dialogs = [("3_saved.png", saved),
             ("5_split.png", SplitDialog(window, layout.view(window.assembly), bumps, marked))]
  folder, name = os.path.split(split.files(ex.LAYOUT)[0])
  done = split.SplitResult(path=f"{SHOWN_FOLDER}/{name}", folder=f"{SHOWN_FOLDER}/{os.path.basename(split.files(ex.LAYOUT)[1])}",
                           pieces=["interposer", "U1"], ports={"interposer": 6, "U1": 4})
  dialogs.append(("5_done.png", SplitDoneDialog(window, done)))
  for name, dialog in dialogs:
    dialog.setAttribute(Qt.WA_DontShowOnScreen)
    dialog.show()
    shot(name, dialog)
    dialog.close()
  window.dirty = False
  window.close()
  if os.path.exists(settings):
    os.remove(settings)


def setupem_picture():
  """setupEM with the split model: its two pieces in the list of models"""
  from PySide6.QtCore import Qt
  from PySide6.QtWidgets import QApplication, QMessageBox
  import setupEM.setupEM as setup_em
  from chiplet_xml_composer import split
  app = QApplication.instance() or QApplication([])
  for name in ("information", "warning", "critical"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
  QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)   # never a dialog on screen
  window = setup_em.MainWindow()
  window._add_recent_file = lambda *a: None          # the user's recent files and window layout stay
  window._keeps_window_layout = lambda: False
  window.setAttribute(Qt.WA_DontShowOnScreen)
  window.resize(1200, 760)
  window.show()
  window.load_configuration_from_file(split_set())
  window.tabs_widget.setCurrentWidget(window.create_model_tab)
  edit = window.create_model_tab.targetdir_edit         # shown only, not this machine's folder
  edit.blockSignals(True)
  edit.setText(f"{SHOWN_FOLDER}/{os.path.basename(split.files(ex.LAYOUT)[1])}")
  for _ in range(10):
    app.processEvents()
  window.grab().save(os.path.join(IMAGES, "6_setupem.png"))
  print("wrote 6_setupem.png")
  window._script_dirty = False
  window._config_baseline = None
  window.close()


def split_set():
  from chiplet_xml_composer import split
  return split.files(ex.LAYOUT)[0]


def main():
  faulthandler.dump_traceback_later(600, exit=True)     # a dialog that waits for a click: say where, and stop
  os.makedirs(IMAGES, exist_ok=True)
  import make_example_06_sketches
  make_example_06_sketches.main()
  composer_pictures()
  setupem_picture()


if __name__ == "__main__":
  main()
