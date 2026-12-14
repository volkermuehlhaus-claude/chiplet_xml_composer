# Tests of the window, offscreen: no window and no dialog is ever shown.

import os

import gdstk
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt, QUrl              # noqa: E402
from PySide6.QtGui import QDropEvent, QWheelEvent                                    # noqa: E402
from PySide6.QtTest import QTest                                                     # noqa: E402
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QLabel, QMessageBox  # noqa: E402

from chiplet_xml_composer.assembly import Assembly                                     # noqa: E402
from chiplet_xml_composer import layout                                              # noqa: E402
from chiplet_xml_composer.gui import klayout, main_window                            # noqa: E402
from chiplet_xml_composer.gui.layout_view import (                                    # noqa: E402
    NextStepDialog, SaveLayoutDialog, SplitDialog, SplitDoneDialog)
from chiplet_xml_composer.gui.panels import MaterialDialog                           # noqa: E402
from test_assembly import KICAD, board, kicad, read                                         # noqa: E402
from test_composer import DIE, EX, INTERPOSER, METHODS                               # noqa: E402
from test_layout import files as layout_files                                        # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    """The window. A message or file dialog is an error, unless the test sets its answer."""
    settings = QSettings(os.path.join(str(tmp_path), "settings.ini"), QSettings.IniFormat)
    w = main_window.MainWindow(settings)
    w.errors = []
    w.show_error = w.errors.append

    def unexpected(*args):
        raise AssertionError(f"unexpected dialog: {args[1:]}")

    w.ask = lambda *args: unexpected(None, *args)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", unexpected)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", unexpected)
    yield w
    w.dirty = False
    w.close()
    w.deleteLater()


def answer(monkeypatch, name, path):
    monkeypatch.setattr(QFileDialog, name, lambda *args: (path, ""))


def ready(w, dies=1):
    w.set_stackup("interposer", INTERPOSER)
    w.set_stackup("die1", DIE)
    for _ in range(dies - 1):
        w.add_die()
    assert w.result.ok() and not w.errors


def center(view, part):
    x, y, width, height = view.scene.add_button if part == "+" else view.scene.parts[part]
    return view.from_scene(x + width / 2, y + height / 2)


def drop(view, part, path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(path)])
    view.dropEvent(QDropEvent(center(view, part), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))


def test_from_nothing_to_a_stackup(window, monkeypatch, tmp_path):
    w = window
    w.view.resize(800, 600)
    assert not w.stackup_action.isEnabled() and w.problems.fix.text() == "Choose stackup..."
    drop(w.view, "interposer", INTERPOSER)
    drop(w.view, "die1", DIE)
    assert "Ready" in w.problems.label.text() and w.stackup_action.isEnabled() and w.windowTitle().startswith("*")
    QTest.mouseClick(w.view, Qt.LeftButton, pos=center(w.view, "+").toPoint())
    assert [d.id for d in w.assembly.dies] == ["die1", "die2"] and w.selected == "die2" and w.result.ok()
    QTest.mouseClick(w.view, Qt.LeftButton, pos=center(w.view, "die1").toPoint())
    assert w.selected == "die1" and w.panel.name.text() == "die1"
    answer(monkeypatch, "getOpenFileName", METHODS)       # the bump file of the examples
    w.load_bump_file()
    out = os.path.join(str(tmp_path), "combined.xml")
    answer(monkeypatch, "getSaveFileName", out)
    w.stackup_action.trigger()
    assert read(out) == read(os.path.join(EX, "03_two_dies", "combined.xml"))


def test_settings_of_a_die(window):
    w = window
    ready(w)
    w.select("die1")
    p = w.panel
    assert p.flip_button.isChecked() and p.bump.currentText() == "cupillar_opt1"
    p.up_button.click()
    die = w.assembly.dies[0]
    assert not die.flipped and die.bump == "" and w.result.ok()
    assert w.panel.up_button.isChecked() and w.panel.bump.currentText() == "no bumps"
    w.undo()
    assert w.assembly.dies[0].flipped and w.panel.flip_button.isChecked()
    w.redo()
    assert not w.assembly.dies[0].flipped
    w.undo()
    w.panel.variables["total_thickness"][1].setValue(120)
    assert w.assembly.dies[0].variables == {"total_thickness": 120.0}
    w.panel.variables["total_thickness"][1].setValue(200)
    assert w.assembly.dies[0].variables == {}
    w.panel.heights[0].setValue(30)
    assert w.assembly.bumps()["cupillar_opt1"][0]["height"] == 30
    w.panel.underfill.setValue(950)
    assert w.result.info["die1"]["underfill_layer"] == 950
    w.panel.outline.setValue(189)
    assert w.assembly.dies[0].outline_layer == 189
    w.panel.name.setText("amp")
    w.panel.name.editingFinished.emit()
    assert w.selected == "amp" and w.result.info["amp"] and not w.errors
    w.panel.name.setText("interposer")
    w.panel.name.editingFinished.emit()
    assert "already" in w.errors[0] and w.selected == "amp" and w.panel.name.text() == "amp"
    w.remove_die("amp")
    assert not w.assembly.dies and w.problems.fix.text() == "Add die"


def test_a_change_that_fails_changes_nothing(window):
    ready(window)
    undo = len(window.undo_stack)
    window.set_stackup("die1", os.path.join(EX, "03_two_dies", "assembly.chiplet"))
    assert len(window.errors) == 1 and window.result.ok() and len(window.undo_stack) == undo


def test_tabs(window):
    w = window
    for index in (1, 2):
        w.tabs.setCurrentIndex(index)           # nothing to show yet
    ready(w, 2)
    w.tabs.setCurrentIndex(1)
    pytest.importorskip("setupEM")
    assert w.stackup_panel.view is not None and w.stackup_panel.switcher.combo.count() == 3
    w.tabs.setCurrentIndex(2)
    g = w.gds_panel
    assert "0, 35" in g.note.text() and "die2\tTopMetal2_3\t134\t2134" in g.text()
    g.filter.setCurrentText("die1")
    assert "die2" not in g.text() and "die1_CuPillar\t\t500/35" in g.text()
    w.edit(lambda a: a.remove_die("die2"))
    assert g.filter.currentText() == "die1"


def test_menus(window):
    w = window
    actions = {a.text().replace("&", ""): a for menu in (w.file_menu, w.edit_menu) for a in menu.actions()}
    for name in ("New", "Open...", "Open recent", "Save", "Save as...", "Save stackup only...", "Save layout and stackup...", "Exit", "Undo"):
        assert name in actions
    keys = [a.shortcut().toString() for a in actions.values() if not a.shortcut().isEmpty()]
    assert len(keys) == len(set(keys))
    w._fill_recent_menu()
    assert not w.recent_menu.isEnabled()

    actions["Add die"].trigger()
    assert w.selected == "die2" and actions["Remove die"].isEnabled()
    actions["Remove die"].trigger()
    w.select("die1")
    actions["Duplicate die"].trigger()
    assert [d.id for d in w.assembly.dies] == ["die1", "die2"]
    w.select("interposer")
    assert not actions["Remove die"].isEnabled() and not actions["Duplicate die"].isEnabled()


def test_problems_and_fixes(window, monkeypatch, tmp_path):
    w = window
    ready(w, 2)
    w.edit(lambda a: [setattr(d, "underfill_layer", 900) for d in a.dies])
    assert w.problems.fix.text() == "Use another layer" and not w.stackup_action.isEnabled()
    w.problems.fix.click()
    assert w.result.ok() and "Ready" in w.problems.label.text()

    w.edit(lambda a: a.set_stackup(a.dies[1], board(tmp_path)))
    assert w.result.ok() and "Ready" in w.problems.label.text()      # its bumps differ in height from those of die1
    w.undo()

    w.edit(lambda a: setattr(a.dies[0], "bump", "microbump"))
    answer(monkeypatch, "getOpenFileName", "")        # cancelled
    w.problems.fix.click()
    assert "microbump" in w.problems.label.text()

    w.undo()
    w.edit(lambda a: a._materials["materials"].pop("Underfill"))
    monkeypatch.setattr(MaterialDialog, "exec", lambda self: self.value.setText("3.5") or 1)
    w.problems.fix.click()
    assert w.assembly.extra_materials["Underfill"]["permittivity"] == 3.5 and w.result.ok()


def test_material_dialog(app):
    copper = {"type": "Conductor", "conductivity": 5e7}
    dialog = MaterialDialog(None, "Cu", {"CuPillar": copper, "Underfill": {"type": "Dielectric", "permittivity": 3}})
    assert dialog.data() is None and [dialog.list.itemData(i) for i in range(dialog.list.count())] == [None, "CuPillar"]
    dialog.value.setText("4e7")
    assert dialog.data()["conductivity"] == 4e7 and dialog.changed()
    dialog.list.setCurrentIndex(1)
    assert dialog.data()["conductivity"] == 5e7 and dialog.value.text() == "5e7" and not dialog.value.isEnabled()


def test_list_of_materials(app):
    materials = Assembly().materials()
    dialog = MaterialDialog(None, "Mystery", materials)
    names = [dialog.list.itemData(i) for i in range(dialog.list.count())]
    assert names[0] is None and {"Cu", "SnAg", "SAC305", "SnPb", "Au"} <= set(names)
    assert not {"CuPillar", "SnAgSolder", "Underfill", "Air"} & set(names)    # the same as Cu and SnAg; no metals
    dialog.list.setCurrentIndex(names.index("SnAg"))
    data = dialog.data()
    assert data["conductivity"] == materials["SnAg"]["conductivity"] and "NIST" in data["source"] and "label" not in data
    assert "NIST" in dialog.source.text()

    dialog = MaterialDialog(None, "Cu", materials)                # change a known one
    assert dialog.list.currentData() == "Cu" and not dialog.changed()
    dialog.list.setCurrentIndex(0)
    assert dialog.value.isEnabled() and dialog.value.text() == "5.96e7" and not dialog.changed()
    dialog.value.setText("4.5e7")
    assert dialog.changed() and dialog.data()["color"] == materials["Cu"]["color"]

    dialog = MaterialDialog(None, "Underfill", materials)
    assert [dialog.list.itemData(i) for i in range(dialog.list.count())] == [None, "Underfill", "Air"]
    dialog.list.setCurrentIndex(2)
    assert (dialog.data()["permittivity"], dialog.data()["dielectric_loss_tangent"]) == (1, 0)


def test_change_a_material(window, monkeypatch):
    w = window
    ready(w)
    w.select("die1")
    assert ">Cu<" in w.panel.material_links.text() and "5.96e7 S/m" in w.panel.material_links.toolTip()
    monkeypatch.setattr(MaterialDialog, "exec", lambda self: self.list.setCurrentIndex(0) or self.value.setText("4e7") or 1)
    w.panel.material_links.linkActivated.emit("Cu")
    assert "4e7 S/m" in w.panel.material_links.toolTip()
    copper = next(m for m in w.result.tree.getroot().iter("Material") if m.get("Name") == "Cu")
    assert float(copper.get("Conductivity")) == 4e7
    w.undo()
    assert "5.96e7 S/m" in w.panel.material_links.toolTip()
    w.edit(lambda a: setattr(a.dies[0], "bump", ""))
    assert w.panel.material_links is None


def test_save_open_and_leave(window, monkeypatch, tmp_path):
    w = window
    ready(w)
    path = os.path.join(str(tmp_path), "my.chiplet")
    answer(monkeypatch, "getSaveFileName", "")
    assert not w.save()                               # cancelled
    answer(monkeypatch, "getSaveFileName", path)
    assert w.save() and w.windowTitle().startswith("my.chiplet")
    w.add_die()
    asked = []
    w.ask = lambda *args: asked.append(args) or QMessageBox.Cancel
    w.new()
    assert len(asked) == 1 and len(w.assembly.dies) == 2
    assert w.save()                                   # no question: it is our file
    w.new()
    assert len(asked) == 1 and not w.assembly.path and not w.dirty
    drop(w.view, "interposer", path)
    assert len(w.assembly.dies) == 2 and w.result.ok() and not w.dirty
    w._fill_recent_menu()
    assert [a.text() for a in w.recent_menu.actions()] == ["my.chiplet"] and w.recent_menu.isEnabled()


def test_examples(window):
    for folder in ("01_direct_bond", "02_flip_chip_cupillar", "03_two_dies"):
        window.open_example(folder)
        assert window.result.ok() and not window.result.problems and window.assembly.needs_new_name()


def test_bump_heights_of_the_file(window, tmp_path):
    """Other bump heights in the .chiplet file: the hint's button takes them, and Undo goes back"""
    w = window
    layers = [{"name": "CuPillar", "material": "Cu", "height": 31.5, "diameter": 44.0},
              {"name": "SnAgCap", "material": "SnAg", "height": 16.0, "diameter": 44.0}]
    assert w.open_file(kicad(tmp_path, connection_stacks={"cupillar_opt1": {"layers": layers}}))
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    assert w.problems.fix.text() == "Use the file's heights"
    w.problems.fix.click()
    assert w.assembly.bump_heights == {"cupillar_opt1": [31.5, 16.0]} and w.result.ok()
    assert w.problems.fix.text() == "Use 750 µm"                     # the next hint
    w.undo()
    assert w.assembly.bump_heights == {} and "bump_heights" in [p.fix for p in w.problems.problems]


def test_stackup_suggestions(window, monkeypatch, tmp_path):
    """A KiCad file names the technologies: the page shows it, the menu has its stackups first, and a single one
       of gds2palace is offered in the problem line"""
    from chiplet_xml_composer import composer
    monkeypatch.setattr(composer, "bundled_stackups", lambda: [INTERPOSER, DIE, os.path.join("x", "SG13G2_other.xml")])
    w = window
    assert w.open_file(kicad(tmp_path))
    w.select("U1")
    assert w.panel.technology.text() == "sg13g2  (from the .chiplet file)"
    menu = w.panel.choose.menu()
    menu.aboutToShow.emit()
    items = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert items[:3] == ["For sg13g2:", "SG13G2_die.xml", "SG13G2_other.xml"] and not menu.actions()[0].isEnabled()
    assert items[3:] == ["interposer_IntM4TM2.xml", "Browse..."]
    # the interposer's technology has one stackup in gds2palace: one click
    problem = w.problems.problems[w.problems.index]
    assert problem.fix == "use_stackup" and w.problems.fix.text() == "Use interposer_IntM4TM2.xml"
    w.problems.fix.click()
    assert w.assembly.part("ip").stackup == os.path.abspath(INTERPOSER)
    problem = w.problems.problems[w.problems.index]
    assert problem.fix == "stackup" and len(problem.value) == 2 and "gds2palace has SG13G2_die.xml and" in problem.text
    # a new assembly: no technology yet, no row
    w.dirty = False
    w.new()
    assert w.panel.technology is None


def test_file_from_kicad(window, monkeypatch, tmp_path):
    w = window
    path = kicad(tmp_path)
    before = read(path)
    assert w.open_file(path)
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    assert w.problems.fix.text() == "Use 750 µm"
    w.problems.fix.click()
    assert w.result.ok() and not w.result.problems
    w.file_changed()                                  # nothing has changed
    assert len(w.assembly.dies) == 2

    kicad(tmp_path, components=KICAD["components"] + [{**KICAD["components"][2], "id": "U3"}])
    before = read(path)
    w.file_changed()
    assert [d.id for d in w.assembly.dies] == ["U2", "U1", "U3"] and w.result.ok()
    assert w.assembly.dies[0].variables == {"total_thickness": 750.0}

    # after a change here it asks
    w.remove_die("U1")
    kicad(tmp_path)
    asked = []
    w.ask = lambda *args: asked.append(args) or QMessageBox.No
    w.file_changed()
    assert len(asked) == 1 and [d.id for d in w.assembly.dies] == ["U2", "U3"]
    before = read(path)
    copy = os.path.join(str(tmp_path), "copy.chiplet")
    answer(monkeypatch, "getSaveFileName", copy)
    assert w.save() and read(path) == before and os.path.isfile(copy)


def test_stackup_is_not_saved_over_an_input(window, monkeypatch, tmp_path):
    w = window
    ready(w)
    before = read(DIE)
    answer(monkeypatch, "getSaveFileName", DIE)
    assert w.save_stackup() == "" and "stackup of die1" in w.errors[0] and read(DIE) == before


def test_open_in_setupem(window, monkeypatch, tmp_path):
    w = window
    ready(w)
    started = []
    monkeypatch.setattr(main_window.QProcess, "startDetached", lambda program, args: started.append(args))
    out = os.path.join(str(tmp_path), "combined.xml")
    answer(monkeypatch, "getSaveFileName", out)
    w.open_in_setupem()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", None)      # not asked again
    w.open_in_setupem()
    assert started == [["-m", "setupEM.setupEM", "-xmlfile", out]] * 2 and os.path.isfile(out)


def test_hovering_shows_the_signal_path(window):
    w = window
    ready(w)
    w.view.resize(900, 600)
    shape = next(s for s in w.view.scene.shapes if s.net == "signal" and s.part == "die1")
    pos = w.view.from_scene(shape.x + shape.w / 2, shape.y + shape.h / 2)
    assert w.view.shape_at(pos).net == "signal" and "GDS layer" in w.view.shape_at(pos).tip
    QTest.mouseMove(w.view, pos.toPoint())
    w.view._net = "signal"
    w.view.grab()                                     # paints without an error
    w.connection.grab()
    assert w.view.part_at(QPointF(1, 1)) == ""


def test_layout(window, monkeypatch, tmp_path):
    w = window
    w.tabs.setCurrentIndex(3)
    p = w.layout_panel
    assert "KiCad" in p.message.text() and p.picture.isHidden() and not w.layout_action.isEnabled()
    assert w.open_file(layout_files(tmp_path))
    assert "stackup" in p.message.text()
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    assert w.layout_action.isEnabled() and not p.picture.isHidden() and p.notes_bar.isHidden()

    # mark an area with the mouse
    w.resize(1000, 700)
    w.show()
    view = p.picture.viewport()
    a, b = QPointF(100, 100).toPoint(), QPointF(200, 180).toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=a)
    QTest.mouseMove(view, b)
    QTest.mouseRelease(view, Qt.LeftButton, pos=b)
    x1, y1, x2, y2 = area = w.assembly.layout_area
    corner = p.picture.mapToScene(a)
    assert abs(x1 - corner.x()) <= 1 and abs(y2 - corner.y()) <= 1 and x2 > x1 and y2 > y1
    assert p.picture.area_item is not None and not p.everything.isHidden()
    QTest.mouseClick(view, Qt.LeftButton, pos=a)         # a click is no area
    assert w.assembly.layout_area == area
    w.undo()
    assert w.assembly.layout_area is None and p.picture.area_item is None
    w.redo()
    p.picture.wheelEvent(QWheelEvent(QPointF(a), QPointF(a), QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                                     Qt.NoScrollPhase, False))
    w.set_layout_area((1200.0, -1900.0, 1500.0, -1500.0))

    out = os.path.join(str(tmp_path), "out.gds")
    shown = []
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: shown.append(
        " ".join(label.text() for label in self.findChildren(QLabel))) or 0)
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: 0)
    assert w.save_layout() == ""
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: 1)
    answer(monkeypatch, "getSaveFileName", w.assembly.dies[0].layout)
    assert w.save_layout() == "" and "is a file of" in w.errors.pop()
    answer(monkeypatch, "getSaveFileName", out)
    p.save.click()
    stackup = os.path.join(str(tmp_path), "out.xml")
    assert os.path.isfile(out) and os.path.isfile(stackup) and w.saved_layout == out and not w.errors
    p.save.click()                                       # again: no question
    assert len(shown) == 2 and "out.gds" in shown[-1] and w.current_layout() == out

    # on to KLayout
    started, chosen = [], []
    w.start = lambda program, args: bool(started.append([program] + args)) or True
    w.choose = lambda text, choices: chosen.append(text) or choices[0]
    monkeypatch.setattr(klayout, "find", lambda chosen: "klayout")
    assert w.problems.fix.text() == "Open in KLayout"
    w.problems.fix.click()
    w.klayout_action.trigger()
    w.open_in_setupem()                                  # there are no ports
    assert started == [["klayout", "-e", out]] * 3 and "no ports" in chosen.pop()
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: 1)
    p.save.click()
    assert started.pop() == ["klayout", "-e", out]
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: 0)
    w.start = lambda program, args: False
    w.open_in_klayout()
    assert "could not be started" in w.errors.pop()
    monkeypatch.setattr(klayout, "find", lambda chosen: chosen)
    answer(monkeypatch, "getOpenFileName", "")           # KLayout was not found, and the user does not know
    w.open_in_klayout()
    answer(monkeypatch, "getOpenFileName", "my_klayout")
    w.start = lambda program, args: bool(started.append([program] + args)) or True
    w.open_in_klayout()
    answer(monkeypatch, "getOpenFileName", "")           # asks only once
    w.open_in_klayout()
    assert started[-2:] == [["my_klayout", "-e", out]] * 2 and not w.errors

    # on to setupEM
    w.choose = lambda text, choices: ""
    started.clear()
    w.open_in_setupem()
    assert not started
    w.choose = lambda text, choices: choices[1]
    w.open_in_setupem()
    assert started.pop()[3:] == ["-xmlfile", stackup, "-gdsfile", out]
    model = os.path.join(str(tmp_path), "out_em.simcfg")
    open(model, "w").close()
    w.open_in_setupem()
    assert started.pop()[3:] == ["-simcfg", model]       # with the ports
    os.utime(model, (1, 1))
    w.open_in_setupem()                                  # from an older layout
    assert "-simcfg" not in started.pop()

    # ports in the layout are not replaced without asking
    library = gdstk.read_gds(out)
    library.top_level()[0].add(gdstk.rectangle((0, 0), (1, 1), layer=201))
    library.write_gds(out)
    asked = []
    w.ask = lambda *args: asked.append(args[0]) or QMessageBox.No
    assert w.save_layout() == "" and "ports" in asked.pop() and layout.has_ports(out)

    # the assembly has changed
    w.set_layout_area((1200.0, -1900.0, 1500.0, -1501.0))
    assert not w.current_layout() and w.problems.fix.isHidden()
    w.choose = lambda text, choices: chosen.append(text) or choices[0]
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: shown.append("save"))
    w.open_in_setupem()
    assert "Save the layout first" in chosen.pop() and shown.pop() == "save"
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: 1)
    w.saved_layout = ""
    w.ask = lambda *args: QMessageBox.No                 # the stackup is there already, from somewhere else
    assert w.save_layout() == ""

    # a layout file that is not there any more
    gone = w.assembly.dies[0].layout
    os.rename(gone, gone + "x")
    w.refresh()
    assert not p.choose.isHidden() and "not found" in p.notes.text() and not p.save.isEnabled()
    answer(monkeypatch, "getOpenFileName", gone + "x")
    p.choose.click()
    assert p.choose.isHidden() and p.save.isEnabled() and all(d.layout.endswith("x") for d in w.assembly.dies)


def test_thermal_layout(window, monkeypatch, tmp_path):
    """A die's thermal export chosen in its panel, the layout saved for thermal, setupThermal opened."""
    from test_thermal import export, material_file
    from chiplet_xml_composer.gui.panels import LOAD_MATERIALS
    w = window
    assert w.open_file(layout_files(tmp_path))
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    w.set_simulation("thermal")                          # chosen first, at the top of the window
    assert w.assembly.simulation == "thermal" and not w.split_action.isVisible()
    w.select("U1")
    assert any(label.text() == "Heat sources" for label in w.panel.findChildren(QLabel))
    w.save_layout()
    assert "choose them first" in w.errors.pop()         # no die has a thermal export yet

    path = export(tmp_path)
    w.select("U1")
    answer(monkeypatch, "getOpenFileName", path)
    w.panel._choose_export()
    assert w.assembly.part("U1").thermal_export == os.path.abspath(path) and not w.errors
    assert any(label.text().endswith("die_thermal\n2 heat sources") for label in w.panel.findChildren(QLabel))
    w.undo()
    assert not w.assembly.part("U1").thermal_export
    w.redo()

    out = os.path.join(str(tmp_path), "thermal.gds")
    answer(monkeypatch, "getSaveFileName", out)
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: 1)
    texts, started = [], []
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: texts.append(
        " ".join(label.text() for label in self.findChildren(QLabel))) or 1)
    w.start = lambda program, args: bool(started.append(args)) or True
    w.save_layout()
    assert "needs a thermal conductivity" in w.errors.pop() and not texts      # the bumps have none yet

    answer(monkeypatch, "getOpenFileName", material_file(tmp_path))                # Materials: Load material file...
    w.select("U1")
    assert LOAD_MATERIALS in w.panel.material_links.text()
    w.panel.material_links.linkActivated.emit(LOAD_MATERIALS)
    assert "W/mK" in w.panel.material_links.toolTip()
    answer(monkeypatch, "getSaveFileName", out)
    assert w.save_layout() == out and not w.errors
    assert "setupThermal" in texts[0] and "U1: 2 heat source(s)" in texts[0] and "U2" in texts[0]
    assert started == [["-m", "setupEM.setupThermal", "-simcfg", os.path.join(str(tmp_path), "thermal.tsimcfg")]]
    assert w.current_layout() == ""                      # not a layout for ports and EM


def test_split_at_the_bumps(window, monkeypatch, tmp_path):
    from test_split import U1_PADS, export
    w = window
    assert w.open_file(layout_files(tmp_path))
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    out = os.path.join(str(tmp_path), "out.gds")
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: self.simplify.setChecked(False) or 1)
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: 0)
    answer(monkeypatch, "getSaveFileName", out)
    assert w.save_layout() == out
    assert not w.split_action.isEnabled() and w.problems.fix.text() == "Open in KLayout"
    export(out)                                          # the ports, added in KLayout
    w.refresh()
    assert w.split_action.isEnabled() and w.problems.fix.text() == "Split at the bumps..."
    assert "split it at the bumps" in w.problems.label.text()

    seen = []

    def click(self):
        """the user clicks the signal bump"""
        seen.append((set(self.marked), self.buttons.button(QDialogButtonBox.Ok).isEnabled(), self.count.text()))
        self.resize(720, 640)
        self.show()
        if not self.marked:
            x, y = U1_PADS[0]
            QTest.mouseClick(self.picker.viewport(), Qt.LeftButton, pos=self.picker.mapFromScene(QPointF(x, y)))
        seen.append((set(self.marked), self.buttons.button(QDialogButtonBox.Ok).isEnabled(), self.count.text()))
        self.hide()
        return 1

    monkeypatch.setattr(SplitDialog, "exec", click)
    monkeypatch.setattr(SplitDoneDialog, "exec", lambda self: 1)
    started = []
    w.start = lambda program, args: bool(started.append(args)) or True
    done = w.split_at_bumps()
    assert seen[0][:2] == (set(), False) and "at least one" in seen[0][2]
    assert len(seen[1][0]) == 1 and seen[1][1] and "1 signal bump" in seen[1][2]
    assert done.pieces == ["ip", "U1"] and os.path.isfile(done.path) and not w.errors
    assert started == [["-m", "setupEM.setupEM", "-simcfg", done.path]]
    assert len(w.assembly.signal_bumps) == 1 and w.dirty
    # again: the signal bump is still marked
    seen.clear()
    w.split_at_bumps()
    assert seen[0][0] == seen[1][0] and len(seen[0][0]) == 1


def test_em_devices(window, monkeypatch, tmp_path):
    """EM chosen at the top: the die page's Devices row takes the die's EM export, and the EM save places its device
    ports and says so. Thermal shows the Heat sources row instead; the choice is undone like any edit."""
    from test_em_export import die_export
    w = window
    assert w.open_file(layout_files(tmp_path))
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    assert w.assembly.simulation == "em" and w.split_action.isVisible()
    w.select("U1")
    labels = lambda: [label.text() for label in w.panel.findChildren(QLabel) if label.isVisibleTo(w.panel)]  # noqa: E731
    assert "Devices" in labels() and "Heat sources" not in labels()
    assert any("as drawn" in text for text in labels())
    path = die_export(tmp_path)
    answer(monkeypatch, "getOpenFileName", path)
    w.panel._choose_em_export()
    assert w.assembly.part("U1").em_export == os.path.abspath(path) and not w.errors
    assert any("die_em\n1 device, 2 ports" in text for text in labels())

    w.set_simulation("thermal")
    assert "Heat sources" in labels() and "Devices" not in labels() and not w.split_action.isVisible()
    assert w.setupem_action.text().replace("&", "") == "Open in setupThermal"
    w.undo()
    assert w.assembly.simulation == "em" and "Devices" in labels()

    out = os.path.join(str(tmp_path), "em.gds")
    answer(monkeypatch, "getSaveFileName", out)
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: 1)
    texts = []
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: texts.append(
        " ".join(label.text() for label in self.findChildren(QLabel))) or 0)
    assert w.save_layout() == out and not w.errors
    assert "U1: 1 device replaced by 2 ports" in texts[0] and "Create Circuit" in texts[0]
    assert {p.layer for p in gdstk.read_gds(out).top_level()[0].polygons} >= {298, 299}


def test_saved_layout_is_remembered(window, monkeypatch, tmp_path):
    """The saved layout is found again when the assembly is opened again: Split at the bumps and setupEM go on from
    it, without saving the layout again (which would replace the ports drawn in KLayout)"""
    from test_split import export
    w = window
    assert w.open_file(layout_files(tmp_path))
    w.set_stackup("ip", INTERPOSER)
    w.set_stackup("U1", DIE)
    mine = os.path.join(str(tmp_path), "mine.chiplet")
    answer(monkeypatch, "getSaveFileName", mine)
    assert w.save_as() and not w.dirty
    out = os.path.join(str(tmp_path), "out.gds")
    monkeypatch.setattr(SaveLayoutDialog, "exec", lambda self: self.simplify.setChecked(False) or 1)
    monkeypatch.setattr(NextStepDialog, "exec", lambda self: 0)
    answer(monkeypatch, "getSaveFileName", out)
    assert w.save_layout() == out and not w.dirty         # the settings file was written at once
    export(out)
    assert w.open_file(mine)
    assert w.current_layout() == out and w.split_action.isEnabled()
    w.set_layout_area((1200.0, -1900.0, 1500.0, -1500.0))
    assert not w.current_layout()                         # the assembly has changed since
    w.undo()
    assert w.current_layout() == out


def test_file_dialogs_start_in_the_start_folder(window, monkeypatch, tmp_path):
    """Before an assembly is opened or saved, the file dialogs start in the folder the window was started in; then
    in the assembly's folder"""
    w = window
    start = os.path.join(str(tmp_path), "here")
    os.makedirs(start)
    w.start_folder = start
    w._remember("stackups", os.path.join(str(tmp_path), "elsewhere", "s.xml"))
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda parent, title, folder, *args: asked.append(folder) or ("", ""))
    w.open()
    assert asked.pop() == start and w._folder("stackups") == start
    assert w.open_file(layout_files(tmp_path))
    assert w._folder() == os.path.dirname(w.assembly.path) and not w.start_folder
