#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

import copy
import importlib.util
import os
import sys

from PySide6.QtCore import QEventLoop, QFileSystemWatcher, QProcess, Qt, QThread, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QProgressDialog,
    QScrollArea, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .. import __version__, layout, sketch, split
from ..assembly import Assembly, AssemblyError, save_stackup, shipped_stackups
from ..composer import stackups_for
from . import klayout
from .layout_view import LayoutPanel, NextStepDialog, SaveLayoutDialog, SplitDialog, SplitDoneDialog
from .panels import LOAD_MATERIALS, GdsPanel, MaterialDialog, PartPanel, ProblemBar, StackupPanel
from .scene_view import ADD, SceneView

TITLE = "Chiplet stackup composer"
STACKUP_FILES = "Stackup files (*.xml)"
LAYOUT_FILES = "Layout files (*.gds)"
CHIPLET_FILES = "Assembly files (*.chiplet)"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
# the examples, if this runs from a copy of the repository
EXAMPLES = (("One die, face up", "01_direct_bond"), ("One flip chip", "02_flip_chip_cupillar"),
            ("Two flip chips", "03_two_dies"))
EXAMPLE_STACKUPS = {"intm4tm2": "interposer_IntM4TM2.xml", "sg13g2": "SG13G2_die.xml"}


class _Worker (QThread):
  def __init__ (self, work):
    super().__init__()
    self.work, self.error = work, None

  def run (self):
    try:
      self.work()
    except Exception as e:
      self.error = e


class MainWindow (QMainWindow):
  def __init__ (self, settings=None):
    """settings: a QSettings for the recently used files, or None"""
    super().__init__()
    self.settings = settings
    # the folder the window was started in: the file dialogs start there until an assembly is opened or saved
    self.start_folder = os.getcwd()
    self.assembly = Assembly()
    self.result = None
    self.selected = ""
    self.dirty = False
    self.undo_stack, self.redo_stack = [], []
    self.resize(1260, 820)

    # the pictures and tables
    self.view = SceneView()
    self.view.setMinimumSize(420, 260)
    self.view.partClicked.connect(self._part_clicked)
    self.view.addClicked.connect(lambda: self.add_die())
    self.view.fileDropped.connect(self.drop_file)
    self.view.menuWanted.connect(self._part_menu)
    self.view.deletePressed.connect(lambda: self.remove_die(self.selected))
    self.stackup_panel, self.gds_panel, self.layout_panel = StackupPanel(), GdsPanel(), LayoutPanel(self)
    self.tabs = QTabWidget()
    self.tabs.setDocumentMode(True)
    self.tabs.addTab(self.view, "Assembly")
    self.tabs.addTab(self.stackup_panel, "Stackup")
    self.tabs.addTab(self.gds_panel, "GDS layers")
    self.tabs.addTab(self.layout_panel, "Layout")
    self.tabs.currentChanged.connect(self._refresh_tab)

    # on the right: the selected part, and its connection
    self.panel = PartPanel(self)
    scroll = QScrollArea()
    scroll.setWidget(self.panel)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    self.connection = SceneView(interactive=False)
    self.connection.setMinimumHeight(220)
    side = QSplitter(Qt.Vertical)
    side.addWidget(scroll)
    side.addWidget(self.connection)
    side.setSizes([420, 340])
    # above the part: the choice for the whole assembly, whatever part is selected
    right = QWidget()
    column = QVBoxLayout(right)
    column.setContentsMargins(6, 6, 6, 0)
    column.setSpacing(6)
    column.addWidget(self._simulation_box())
    column.addWidget(side, 1)
    right.setMinimumWidth(330)
    splitter = QSplitter()
    splitter.addWidget(self.tabs)
    splitter.addWidget(right)
    splitter.setStretchFactor(0, 1)
    splitter.setSizes([840, 400])
    splitter.setChildrenCollapsible(False)

    self.problems = ProblemBar(self.fix, self.select)
    central = QWidget()
    box = QVBoxLayout(central)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(0)
    box.addWidget(splitter, 1)
    box.addWidget(self.problems)
    self.setCentralWidget(central)
    self._make_menus()

    # a new export from KiCad
    self.watcher = QFileSystemWatcher(self)
    self.watcher.fileChanged.connect(lambda _: self.reload_timer.start())
    self.reload_timer = QTimer(self)
    self.reload_timer.setSingleShot(True)
    self.reload_timer.setInterval(500)
    self.reload_timer.timeout.connect(self.file_changed)

    self._start(self._empty())
    self.view.setFocus()

  def _simulation_box (self):
    """What the layout is for, chosen first: EM or thermal, for the whole assembly. It decides what each die brings
    from its own export of the KLayout plug-in (device ports or heat sources), and what File > Save layout and
    stackup writes. One row, above the selected part."""
    box = QFrame()
    box.setObjectName("simulation")
    box.setStyleSheet("#simulation { border: 1px solid #b8c4d0; border-radius: 4px; background: #f4f7fa; }")
    row = QHBoxLayout(box)
    row.setContentsMargins(8, 3, 8, 3)
    row.setSpacing(0)
    row.addWidget(QLabel("<b>Simulation</b>"))
    row.addSpacing(10)
    self.simulation_buttons = QButtonGroup(self)
    for kind, text in (("em", "EM"), ("thermal", "Thermal")):
      button = QToolButton()
      button.setText(text)
      button.setProperty("simulation", kind)
      button.setCheckable(True)
      button.setMinimumWidth(80)
      button.setStyleSheet("QToolButton { padding: 2px 10px; }"
                           "QToolButton:checked { font-weight: bold; background: #cfe0f3; border: 1px solid #2f6db5; }")
      self.simulation_buttons.addButton(button)
      row.addWidget(button)
    self.simulation_buttons.setExclusive(True)
    self.simulation_buttons.buttonClicked.connect(lambda b: self.set_simulation(b.property("simulation")))
    row.addSpacing(10)
    self.simulation_hint = QLabel()
    self.simulation_hint.setStyleSheet("color: #6b7785;")
    row.addWidget(self.simulation_hint, 1)
    return box

  def set_simulation (self, kind):
    """EM or thermal: what the layout is saved for"""
    if kind != self.assembly.simulation:
      self.edit(lambda assembly: setattr(assembly, "simulation", kind))

  def _show_simulation (self):
    kind = self.assembly.simulation
    for button in self.simulation_buttons.buttons():
      button.blockSignals(True)
      button.setChecked(button.property("simulation") == kind)
      button.blockSignals(False)
    self.simulation_hint.setText("setupEM, Palace" if kind == "em" else "setupThermal, Elmer")
    tip = ("EM: each die's devices become ports, from its EM export (Devices, on the die's page)" if kind == "em" else
           "Thermal: each die's devices become heat sources, from its thermal export (Heat sources, on the die's page)")
    for widget in [self.simulation_hint] + self.simulation_buttons.buttons():
      widget.setToolTip(tip)
    thermal = kind == "thermal"
    self.setupem_action.setText("Open in setup&Thermal" if thermal else "Open in setup&EM")
    self.split_action.setVisible(not thermal)

  # -------------------- menus ---------------------------

  def _make_menus (self):
    file = self.file_menu = self.menuBar().addMenu("&File")
    edit = self.edit_menu = self.menuBar().addMenu("&Edit")

    def add (menu, text, slot, key=None):
      action = menu.addAction(text)
      action.triggered.connect(lambda _=False: slot())
      if key:
        action.setShortcut(key)
      return action

    add(file, "&New", self.new, QKeySequence.New)
    add(file, "&Open...", self.open, QKeySequence.Open)
    self.recent_menu = file.addMenu("Open &recent")
    self.recent_menu.setToolTipsVisible(True)
    if os.path.isdir(os.path.join(ROOT, "examples")):
      examples = file.addMenu("Open e&xample")
      for text, folder in EXAMPLES:
        add(examples, text, lambda f=folder: self.open_example(f))
    file.addSeparator()
    add(file, "&Save", self.save, QKeySequence.Save)
    add(file, "Save &as...", self.save_as, "Ctrl+Shift+S")
    file.addSeparator()
    self.stackup_action = add(file, "Save s&tackup only...", self.save_stackup, "Ctrl+E")
    self.layout_action = add(file, "Save &layout and stackup...", self.save_layout, "Ctrl+L")
    self.klayout_action = add(file, "Open in &KLayout", self.open_in_klayout)
    self.setupem_action = add(file, "Open in setup&EM", self.open_in_setupem)
    self.split_action = add(file, "Split at the &bumps...", self.split_at_bumps)
    add(file, "Save &picture...", self.save_picture)
    file.addSeparator()
    add(file, "E&xit", self.close, "Ctrl+Q")
    file.aboutToShow.connect(self._fill_recent_menu)

    self.undo_action = add(edit, "&Undo", self.undo, QKeySequence.Undo)
    self.redo_action = add(edit, "&Redo", self.redo, QKeySequence.Redo)
    edit.addSeparator()
    add(edit, "&Add die", self.add_die, "Ctrl+D")
    self.duplicate_action = add(edit, "&Duplicate die", lambda: self.add_die(self.selected))
    self.remove_action = add(edit, "Re&move die", lambda: self.remove_die(self.selected))

  def _fill_recent_menu (self):
    self.recent_menu.clear()
    recent = [p for p in self._recent("assemblies") if os.path.isfile(p)]
    for path in recent:
      self.recent_menu.addAction(os.path.basename(path), lambda p=path: self._open_if_wanted(p)).setToolTip(path)
    self.recent_menu.setEnabled(bool(recent))

  def stackup_menu (self, part_id):
    """A menu to choose the stackup of a part"""
    menu = QMenu(self)

    def add (path):
      menu.addAction(os.path.basename(path), lambda p=path: self.set_stackup(part_id, p)).setToolTip(path)

    def fill ():
      """The stackups whose file name has the part's technology first, then those of gds2palace, then the recent
         ones, then Browse..."""
      menu.clear()
      part = self.assembly.part(part_id)
      technology = part.technology if part else ""
      shipped_list = shipped_stackups()
      shipped = {os.path.normcase(p) for p in shipped_list}
      recent = [p for p in self._recent("stackups") if os.path.isfile(p) and os.path.normcase(p) not in shipped]
      matches = stackups_for(technology, shipped_list + recent)
      if matches:
        menu.addAction(f"For {technology}:").setEnabled(False)
        for path in matches:
          add(path)
        menu.addSeparator()
      for path in shipped_list:
        if path not in matches:
          add(path)
      recent = [p for p in recent if p not in matches]
      if recent:
        menu.addSeparator()
        for path in recent:
          add(path)
      menu.addSeparator()
      menu.addAction("Browse...", lambda: self.browse_stackup(part_id))

    menu.setToolTipsVisible(True)
    menu.aboutToShow.connect(fill)
    return menu

  def _part_menu (self, part_id, pos):
    menu = QMenu(self)
    part = self.assembly.part(part_id)
    if part:
      self.select(part_id)
      menu.addAction("Choose stackup...", lambda: self.browse_stackup(part_id))
      if part.kind == "die":
        menu.addAction("Mount face up" if part.flipped else "Mount as flip chip",
                       lambda: self.edit(lambda a: a.set_flipped(a.part(part_id), not a.part(part_id).flipped)))
        menu.addAction("Duplicate", lambda: self.add_die(part_id))
        menu.addAction("Remove", lambda: self.remove_die(part_id))
      menu.addSeparator()
    menu.addAction("Add die", self.add_die)
    menu.addAction("Save picture...", self.save_picture)
    menu.exec(pos)

  # recently used files

  def _recent (self, kind):
    value = self.settings.value(f"recent/{kind}", []) if self.settings else []
    return [value] if isinstance(value, str) else list(value or [])

  def _remember (self, kind, path):
    if kind == "assemblies":
      self.start_folder = ""
    if self.settings:
      path = os.path.abspath(path)
      others = [p for p in self._recent(kind) if os.path.normcase(p) != os.path.normcase(path)]
      self.settings.setValue(f"recent/{kind}", [path] + others[:7])

  def _folder (self, kind="assemblies"):
    """where to start looking for files: the assembly's folder; before an assembly was opened or saved, the folder
    the window was started in; else that of the file of this kind used last"""
    if self.assembly.path:
      return os.path.dirname(self.assembly.path)
    if self.start_folder and os.path.isdir(self.start_folder):
      return self.start_folder
    recent = self._recent(kind)
    return os.path.dirname(recent[0]) if recent else ""

  # -------------------- changes ---------------------------

  def edit (self, change):
    """Every change of the assembly goes through here: it can be undone, and is shown at once.
    Args:
        change (callable): change(assembly)
    Returns:
        bool: False if it was not possible. Then nothing has changed.
    """
    before = self.assembly.snapshot()
    try:
      change(self.assembly)
    except AssemblyError as e:
      self.assembly.restore(before)
      self.refresh()
      self.show_error(str(e))
      return False
    if self.assembly.__dict__ != before:
      self.undo_stack.append(before)
      self.redo_stack.clear()
      self.dirty = True
    self.refresh()
    return True

  def undo (self):
    self._step(self.undo_stack, self.redo_stack)

  def redo (self):
    self._step(self.redo_stack, self.undo_stack)

  def _step (self, source, target):
    if source:
      target.append(self.assembly.snapshot())
      self.assembly.restore(source.pop())
      self.dirty = True
      self.refresh()

  def add_die (self, like=None):
    """Add a die: a copy of the die with the id like, or of the last one"""
    new = []
    if self.edit(lambda a: new.append(a.add_die(a.part(like) if like else None).id)):
      self.select(new[0])
      return new[0]

  def remove_die (self, part_id):
    self.edit(lambda a: a.remove_die(part_id))

  def rename (self, part_id, new_id):
    if self.edit(lambda a: a.rename(part_id, new_id)) and self.assembly.part(new_id):
      self.select(new_id)

  def set_stackup (self, part_id, path):
    if self.edit(lambda a: a.set_stackup(a.part(part_id), path)):
      self._remember("stackups", path)

  def browse_stackup (self, part_id):
    part = self.assembly.part(part_id)
    start = os.path.dirname(part.stackup) or self._folder("stackups")
    path, _ = QFileDialog.getOpenFileName(self, f"Stackup of {part_id}", start, STACKUP_FILES)
    if path:
      self.set_stackup(part_id, path)

  def drop_file (self, part_id, path):
    """A file was dropped on a part, on the place for a new die ("+"), or beside ("")"""
    if path.lower().endswith(".chiplet"):
      self._open_if_wanted(path)
      return
    if part_id == ADD:
      part_id = self.add_die()
    elif not part_id:
      part = next((p for p in self.assembly.parts if not p.stackup), None)
      part_id = part.id if part else ""
    if part_id:
      self.select(part_id)
      self.set_stackup(part_id, path)

  def load_bump_file (self):
    path, _ = QFileDialog.getOpenFileName(self, "Bump file (interconnect_methods.json)", self._folder(),
                                          "Bump files (*.json)")
    if path:
      self.edit(lambda a: a.load_bump_file(path))
    else:
      self.refresh()

  def load_material_file (self):
    path, _ = QFileDialog.getOpenFileName(self, "Bump materials (connection_materials.json)", self._folder(),
                                          "Material files (*.json)")
    if path:
      self.edit(lambda a: a.load_material_file(path))
    else:
      self.refresh()

  def edit_material (self, name):
    """Ask for the data of a bump material"""
    if name == LOAD_MATERIALS:
      self.load_material_file()
      return
    dialog = MaterialDialog(self, name, self.assembly.materials())
    if dialog.exec() and dialog.changed():
      data = dialog.data()
      self.edit(lambda a: a.extra_materials.update({name: data}))

  def fix (self, problem):
    """The button of a problem"""
    part = problem.part
    if part:
      self.select(part)
    if problem.fix == "stackup":
      if problem.value:           # gds2palace has stackups for its technology: the menu shows them first
        self.panel.choose.showMenu()
      else:
        self.browse_stackup(part)
    elif problem.fix == "use_stackup":
      self.set_stackup(part, problem.value)
    elif problem.fix == "add_die":
      self.add_die()
    elif problem.fix == "bump_file":
      self.load_bump_file()
    elif problem.fix == "bump":
      self.panel.bump.setFocus()
      self.panel.bump.showPopup()
    elif problem.fix == "material":
      self.edit_material(problem.value)
    elif problem.fix == "thickness":
      self.edit(lambda a: a.use_thickness(a.part(part)))
    elif problem.fix == "bump_heights":
      self.edit(lambda a: a.use_file_bump_heights(problem.value))
    elif problem.fix == "underfill_layer":
      number = self.assembly.free_underfill_layer(self.result)
      self.edit(lambda a: setattr(a.part(part), "underfill_layer", number))

  # -------------------- show ---------------------------

  def _part_clicked (self, part_id):
    self.select(part_id)
    if not self.assembly.part(part_id).stackup:
      self.panel.choose.showMenu()

  def select (self, part_id):
    if self.assembly.part(part_id):
      self.selected = part_id
      self._show_selected()

  def refresh (self):
    """Show the assembly as it is now."""
    self.result = self.assembly.build()
    if self.assembly.part(self.selected) is None:
      parts = self.assembly.parts
      self.selected = (next((p for p in parts if not p.stackup), None) or parts[min(1, len(parts) - 1)]).id
    self._show_selected()
    self._refresh_tab()
    places = layout.has_places(self.assembly)
    ready, action = "Save the result with File > Save stackup only.", None
    exported = layout.exported_model(self.current_layout()) if places and self.current_layout() else ""
    if exported:
      ready, action = ("Next: simulate it in setupEM (File > Open in setupEM), or split it at the bumps.",
                       ("Split at the bumps...", self.split_at_bumps))
    elif places and self.current_layout():
      ready, action = "Next: add the ports in KLayout.", ("Open in KLayout", self.open_in_klayout)
    elif places:
      ready = "Next: mark what to simulate in the Layout tab, then choose File > Save layout and stackup."
    if self.assembly.simulation == "thermal" and places:
      missing = [p.id for p in self.assembly.dies if not p.thermal_export]
      ready, action = ((f"Next: choose the thermal export of {', '.join(missing)} (Heat sources, on the die's page), "
                        "then File > Save layout and stackup." if missing else
                        "Next: File > Save layout and stackup. setupThermal opens with the model."),
                       ("Save layout and stackup...", self.save_layout) if not missing else None)
    self.problems.show_problems(self.result.problems, ready, action)
    self._show_simulation()
    self.undo_action.setEnabled(bool(self.undo_stack))
    self.redo_action.setEnabled(bool(self.redo_stack))
    self.stackup_action.setEnabled(self.result.ok())
    self.layout_action.setEnabled(self.result.ok() and places)
    self.klayout_action.setEnabled(self.result.ok() and places)
    self.setupem_action.setEnabled(self.result.ok() and importlib.util.find_spec("setupEM") is not None)
    self.split_action.setEnabled(self.result.ok() and bool(exported))
    name = os.path.basename(self.assembly.path) or "new assembly"
    self.setWindowTitle(f"{'*' if self.dirty else ''}{name} - {TITLE} {__version__}")

  def _built (self):
    return self.result if self.result.tree is not None else None

  def _show_selected (self):
    part = self.assembly.part(self.selected)
    for action in (self.duplicate_action, self.remove_action):
      action.setEnabled(part.kind == "die")
    self.view.show_scene(sketch.assembly_scene(self.assembly, self._built()), self.selected)
    self.panel.show_part(self.assembly, part)
    die = part if part.kind == "die" else next(iter(self.assembly.dies), None)
    scene = sketch.connection_scene(self.assembly, die, self._built()) if die else None
    self.connection.show_scene(scene, message="The connection between the die and the interposer is shown here.")

  def _refresh_tab (self, _=0):
    if self.result is None:
      return
    if self.tabs.currentWidget() is self.stackup_panel:
      self.stackup_panel.show_result(self.result)
    elif self.tabs.currentWidget() is self.gds_panel:
      self.gds_panel.show_result(self.result)
    elif self.tabs.currentWidget() is self.layout_panel:
      self.layout_panel.show_assembly(self.assembly, self.result)

  def show_error (self, text):
    QMessageBox.warning(self, TITLE, text)

  def ask (self, text, buttons, default):
    return QMessageBox.question(self, TITLE, text, buttons, default)

  def choose (self, text, choices):
    """Let the user choose how to go on.
    Args:
        text (string): what it is about
        choices (list): the texts of the buttons, the first one is the default
    Returns:
        string: one of them, or "" for Cancel
    """
    box = QMessageBox(QMessageBox.Information, TITLE, text, parent=self)
    buttons = [box.addButton(choice, QMessageBox.AcceptRole) for choice in choices]
    box.setDefaultButton(buttons[0])
    box.setEscapeButton(box.addButton(QMessageBox.Cancel))
    box.exec()
    return next((choice for choice, button in zip(choices, buttons) if button is box.clickedButton()), "")

  # -------------------- files ---------------------------

  def _empty (self):
    assembly = Assembly()
    assembly.add_die()
    return assembly

  def _start (self, assembly, dirty=False):
    """Show another assembly"""
    self.assembly = assembly
    self.dirty = dirty
    self.saved_stackup = self.saved_layout = ""       # where the results were saved
    self.saved_kind = ""          # what the saved layout is for: "em" or "thermal"
    self.layout_state = None      # what the layout was made from, see Assembly.layout_state()
    record = assembly.saved_layout                    # of an earlier session
    if record and os.path.isfile(record["path"]):
      self.saved_layout, self.saved_kind = record["path"], record["kind"]
      # a thermal layout has heat source markers and dies as exported: not the layout for ports and EM
      self.layout_state = record.get("state") if record["kind"] == "em" else None
    self.undo_stack.clear()
    self.redo_stack.clear()
    self.selected = ""
    self.panel._key = None
    self._watch()
    self.refresh()

  def _watch (self):
    if self.watcher.files():
      self.watcher.removePaths(self.watcher.files())
    if self.assembly.path and os.path.isfile(self.assembly.path):
      self.watcher.addPath(self.assembly.path)

  def may_leave (self):
    """Ask whether to save changes.
    Returns:
        bool: True if the assembly may be closed
    """
    if not self.dirty:
      return True
    choice = self.ask("Save the changes of this assembly?",
                      QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
    return self.save() if choice == QMessageBox.Save else choice == QMessageBox.Discard

  def new (self):
    if self.may_leave():
      self._start(self._empty())

  def open (self):
    if not self.may_leave():
      return
    path, _ = QFileDialog.getOpenFileName(self, "Open an assembly", self._folder(), CHIPLET_FILES)
    if path:
      self.open_file(path)

  def _open_if_wanted (self, path):
    if self.may_leave():
      self.open_file(path)

  def open_file (self, path):
    assembly = Assembly()
    try:
      assembly.open(path)
    except AssemblyError as e:
      self.show_error(str(e))
      return False
    self._remember("assemblies", path)
    self._start(assembly)
    return True

  def open_example (self, folder):
    """An example, as a new assembly: saving does not change the example"""
    if not self.may_leave():
      return
    assembly = Assembly()
    try:
      assembly.open(os.path.join(ROOT, "examples", folder, "assembly.chiplet"))
      for part in assembly.parts:
        assembly.set_stackup(part, os.path.join(ROOT, "test_data", EXAMPLE_STACKUPS[part.technology]))
    except AssemblyError as e:
      self.show_error(str(e))
      return
    assembly.path, assembly.foreign = "", False
    self._start(assembly)

  def save (self):
    """Save the assembly.
    Returns:
        bool: True if it was saved
    """
    if self.assembly.needs_new_name():
      return self.save_as()
    return self._save(None)

  def save_as (self):
    if self.assembly.path:
      stem = os.path.splitext(self.assembly.path)[0]
      start = stem + ("_em" if self.assembly.foreign else "") + ".chiplet"
    else:
      start = os.path.join(self._folder(), "assembly.chiplet")
    path, _ = QFileDialog.getSaveFileName(self, "Save the assembly", start, CHIPLET_FILES)
    return self._save(path) if path else False

  def _save (self, path):
    self.assembly.saved_layout = self._layout_record()
    try:
      self.assembly.save(path)
    except AssemblyError as e:
      self.show_error(str(e))
      return False
    self._remember("assemblies", self.assembly.path)
    self.dirty = False
    self.undo_stack.clear()       # an undo would bring back the old file name
    self.redo_stack.clear()
    self._watch()
    self.refresh()
    self.statusBar().showMessage(f"Saved {self.assembly.path}", 8000)
    return True

  def file_changed (self):
    """The .chiplet file was changed by another program."""
    if not self.assembly.path or not os.path.isfile(self.assembly.path):
      return
    self._watch()                 # a file that was replaced is no longer watched
    try:
      new = Assembly()
      new.open(self.assembly.path)
    except AssemblyError as e:
      self.statusBar().showMessage(str(e), 15000)
      return
    if new.document == self.assembly.document:
      return
    name = os.path.basename(self.assembly.path)
    if self.assembly.changed():
      choice = self.ask(f"{name} has been changed by another program. Read it again? Your changes of the dies, "
                        f"their mounting and bumps will be lost.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
      if choice != QMessageBox.Yes:
        return
    if self.edit(lambda a: a.reload()):
      self.undo_stack.clear()
      self.refresh()
      self.statusBar().showMessage(f"{name} has changed and was read again. Your stackups and settings are kept.", 15000)

  def stackup_path (self):
    """Suggestion for the name of the combined stackup"""
    if self.saved_stackup:
      return self.saved_stackup
    if self.assembly.path:
      return os.path.splitext(self.assembly.path)[0] + "_stackup.xml"
    return os.path.join(self._folder(), "combined.xml")

  def save_stackup (self, path=""):
    """Save the combined stackup.
    Args:
        path (string): where, default: ask
    Returns:
        string: its path, or ""
    """
    if not path:
      path, _ = QFileDialog.getSaveFileName(self, "Save the combined stackup", self.stackup_path(), STACKUP_FILES)
    if not path:
      return ""
    inputs = [p for p in self.assembly.parts if p.stackup
              and os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(p.stackup))]
    if inputs:
      self.show_error(f"This is the stackup of {inputs[0].id}. Choose another name.")
      return ""
    try:
      save_stackup(self.result, path)
    except AssemblyError as e:
      self.show_error(str(e))
      return ""
    self.saved_stackup = path
    self.statusBar().showMessage(f"Saved {path}", 8000)
    return path

  def set_layout_area (self, area):
    self.edit(lambda a: setattr(a, "layout_area", area))

  def browse_layout (self, part_id):
    """Choose the GDS file of a part, if the one in the assembly file is not there"""
    part = self.assembly.part(part_id)
    path, _ = QFileDialog.getOpenFileName(self, f"Layout of {part_id}", os.path.dirname(part.layout) or self._folder(),
                                          LAYOUT_FILES)
    if path:
      old = part.layout

      def change (assembly):       # the dies that share this file, too
        for p in assembly.parts:
          if p.id == part_id or (old and p.layout == old):
            p.layout = os.path.abspath(path)

      self.edit(change)

  def _layout_state (self):
    """All of the assembly that the layout depends on"""
    return self.assembly.layout_state()

  def _layout_record (self):
    """The saved layout, for the settings file: found again when the assembly is opened again"""
    if not self.saved_layout:
      return None
    return {"path": self.saved_layout, "kind": self.saved_kind, "state": self.layout_state or ""}

  def current_layout (self):
    """The path of the saved layout, or "" if there is none, or if the assembly was changed since"""
    saved = self.saved_layout and os.path.isfile(self.saved_layout) and self.layout_state == self._layout_state()
    return self.saved_layout if saved else ""

  def save_layout (self):
    """Save the layout that fits the combined stackup, and tell what to do next.
    Returns:
        string: its path, or ""
    """
    area = self.assembly.layout_area
    thermal = self.assembly.simulation == "thermal"
    if thermal and not any(p.thermal_export for p in self.assembly.dies):
      self.show_error("For a thermal model, the dies' heat sources come from their thermal exports of the KLayout "
                      "plug-in: choose them first (Heat sources, on each die's page).")
      return ""
    dialog = SaveLayoutDialog(self, area, thermal)
    if not dialog.exec():
      return ""
    suffix = "_thermal.gds" if thermal else "_layout.gds"
    same_kind = self.saved_layout and self.saved_kind == self.assembly.simulation
    start = (self.saved_layout if same_kind else
             os.path.splitext(self.assembly.path)[0] + suffix if self.assembly.path else
             os.path.join(self._folder(), suffix[1:]))
    path, _ = QFileDialog.getSaveFileName(self, "Save layout and stackup", start, LAYOUT_FILES)
    if not path:
      return ""
    stackup = layout.stackup_path(path)
    if os.path.isfile(stackup) and path != self.saved_layout:
      if self.ask(f"The stackup for this layout is saved next to it, as {os.path.basename(stackup)}. "
                  f"This file is already there. Replace it?",
                  QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return ""
    if layout.has_ports(path):
      if self.ask(f"There are ports in {os.path.basename(path)}. If you replace this file, you have to add them again. "
                  f"Replace it?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return ""
    assembly, result, simplify = copy.deepcopy(self.assembly), self.result, dialog.simplify.isChecked()
    report = []
    try:
      self.run_long("Saving the layout...", lambda: report.append(
          layout.save_layout(assembly, result, path, area, simplify, thermal)))
    except AssemblyError as e:
      self.show_error(str(e))
      return ""
    # a thermal layout has heat source markers and dies as exported: not the layout for ports and EM
    self.saved_layout, self.layout_state = (path, None) if thermal else (path, self._layout_state())
    self.saved_kind = self.assembly.simulation
    self.assembly.saved_layout = self._layout_record()
    if self.assembly.path and not self.dirty and not self.assembly.needs_new_name():
      try:                        # nothing else changed: the settings file remembers the layout at once
        self.assembly.save()
      except AssemblyError:
        pass
    self.statusBar().showMessage(f"Saved {path}, {os.path.basename(stackup)} and {os.path.basename(layout.layers_path(path))}", 8000)
    self.refresh()
    if thermal:
      if NextStepDialog(self, path, report[0], thermal=True).exec():
        self.start(sys.executable, ["-m", "setupEM.setupThermal", "-simcfg", layout.thermal_files(path)[0]])
      return path
    if NextStepDialog(self, path, report[0]).exec():
      self.open_in_klayout()
    return path

  def open_in_klayout (self):
    """Open the layout in KLayout, to add the ports"""
    path = self.current_layout()
    if not path:
      self.save_layout()        # at the end, it asks whether to open the layout
      return
    chosen = self.settings.value("klayout", "") if self.settings else ""
    program = klayout.find(chosen)
    if not program:
      program, _ = QFileDialog.getOpenFileName(self, "KLayout was not found. Where is the KLayout program?", "",
                                               "Programs (*.exe)" if os.name == "nt" else "")
      if not program:
        return
      if self.settings:
        self.settings.setValue("klayout", program)
    if not self.start(program, ["-e", path]):
      self.show_error(f"{program} could not be started.")

  def run_long (self, text, work):
    """Call work() in the background, and show that it is running."""
    worker = _Worker(work)
    progress = QProgressDialog(text, "", 0, 0, self)
    progress.setCancelButton(None)
    progress.setWindowTitle(TITLE)
    progress.setWindowModality(Qt.WindowModal)
    progress.setMinimumDuration(500)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    worker.start()
    loop.exec()
    worker.wait()
    progress.reset()
    progress.deleteLater()
    if worker.error:
      raise worker.error

  def open_in_setupem (self):
    """The model with its ports, if there is one; for a thermal simulation, setupThermal with the saved model"""
    if self.assembly.simulation == "thermal":
      saved = self.saved_kind == "thermal" and self.saved_layout and os.path.isfile(
          layout.thermal_files(self.saved_layout)[0])
      if not saved:
        self.save_layout()        # at the end, it asks whether to open setupThermal
        return
      self.start(sys.executable, ["-m", "setupEM.setupThermal", "-simcfg", layout.thermal_files(self.saved_layout)[0]])
      return
    path = self.current_layout()
    files = []
    if path and layout.exported_model(path):
      files = ["-simcfg", layout.exported_model(path)]
    elif layout.has_places(self.assembly):
      ports, anyway = "Open in KLayout" if path else "Save layout and stackup...", "Open setupEM without ports"
      choice = self.choose("This model has no ports yet. Without ports, setupEM cannot simulate it.\n\n"
                           + ("" if path else "Save the layout first. ")
                           + "Add the ports in KLayout, and press Export for EM there. Then setupEM opens by itself.",
                           [ports, anyway])
      if choice == ports:
        self.open_in_klayout()
      if choice != anyway:
        return
      if path:
        files = ["-xmlfile", layout.stackup_path(path), "-gdsfile", path]
    if not files:
      path = self.save_stackup(self.saved_stackup)
      files = ["-xmlfile", path] if path else []
    if files:
      self.start(sys.executable, ["-m", "setupEM.setupEM"] + files)

  def split_at_bumps (self):
    """Split the exported EM model at the bumps: the signal bumps are clicked in a dialog"""
    path = self.current_layout()
    exported = layout.exported_model(path) if path else ""
    if not exported:
      self.show_error("Split at the bumps starts from your EM model with its ports: save the layout, add the ports "
                      "in KLayout and press Export for EM there.")
      return None
    try:
      bumps = split.model_bumps(self.result, exported)
      view = layout.view(self.assembly)
    except AssemblyError as e:
      self.show_error(str(e))
      return None
    if not bumps:
      self.show_error(f"There are no bumps under a die in {os.path.basename(exported)}: nothing to split.")
      return None
    found = [split.bump_at(bumps, p) for p in self.assembly.signal_bumps]
    marked, dropped = {i for i in found if i is not None}, found.count(None)
    dialog = SplitDialog(self, view, bumps, marked, dropped)
    if not dialog.exec():
      return None
    points = dialog.points()
    self.edit(lambda a: setattr(a, "signal_bumps", points))
    done = []
    try:
      assembly = copy.deepcopy(self.assembly)
      self.run_long("Splitting the model...", lambda: done.append(
          split.split_model(assembly, self.result, exported, points, layout=path)))
    except AssemblyError as e:
      self.show_error(str(e))
      return None
    result = done[0]
    self.statusBar().showMessage(f"Saved {result.path} and the pieces in {result.folder}", 8000)
    if SplitDoneDialog(self, result).exec():
      self.start(sys.executable, ["-m", "setupEM.setupEM", "-simcfg", result.path])
    return result

  def start (self, program, args):
    """Start another program. Returns True if that worked."""
    started = QProcess.startDetached(program, args)
    return started[0] if isinstance(started, tuple) else bool(started)

  def save_picture (self):
    path, _ = QFileDialog.getSaveFileName(self, "Save the picture", os.path.join(self._folder(), "assembly.svg"),
                                          "Pictures (*.svg)")
    if path:
      try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
          f.write(sketch.assembly_scene(self.assembly, self._built(), add_button=False).to_svg())
      except OSError as e:
        self.show_error(f"{path} cannot be written: {e.strerror or e}")

  def closeEvent (self, event):
    if self.may_leave():
      event.accept()
    else:
      event.ignore()
