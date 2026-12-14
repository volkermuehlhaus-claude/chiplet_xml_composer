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
#
# The parts of the window around the picture: the settings of a part, the stackup preview, the
# table of GDS layers, and the question for a bump material.

import os
from html import escape

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QToolButton, QVBoxLayout, QWidget)

from .. import sketch
from ..assembly import UNDERFILL, AssemblyError, gds_table, stackup_variables

NO_BUMPS = "no bumps"
LOAD_MATERIALS = "#load"   # the link at the end of the Materials row


def mounting_icon (flipped):
  """A little die on an interposer"""
  pixmap = QPixmap(QSize(112, 72))
  pixmap.fill(Qt.transparent)
  p = QPainter(pixmap)
  p.setPen(QColor(sketch.LINE))

  def box (x, y, w, h, color):
    p.setBrush(QColor(color))
    p.drawRect(x, y, w, h)

  box(4, 56, 104, 12, sketch.SILICON)
  if flipped:
    box(20, 4, 72, 24, sketch.SILICON)
    box(20, 28, 72, 14, sketch.OXIDE)
    for x in (28, 50, 72):
      box(x, 33, 12, 5, sketch.METAL)
      box(x + 2, 42, 8, 14, sketch.PILLAR)
  else:
    box(20, 18, 72, 14, sketch.OXIDE)
    box(20, 32, 72, 24, sketch.SILICON)
    for x in (28, 50, 72):
      box(x, 20, 12, 5, sketch.METAL)
  p.end()
  return QIcon(pixmap)


class _Number (QDoubleSpinBox):
  """Shows 200 instead of 200.000"""

  def textFromValue (self, value):
    return f"{round(value, self.decimals()):.10g}"


def _clear (layout):
  while layout.count():
    item = layout.takeAt(0)
    if item.widget():
      item.widget().hide()
      item.widget().deleteLater()
    elif item.layout():
      _clear(item.layout())


# -------------------- settings of the selected part ---------------------------

class PartPanel (QWidget):
  """The settings of one part. window is the MainWindow: changes go through its edit()."""

  def __init__ (self, window):
    super().__init__()
    self.window = window
    self.part_id = ""
    self._key = None
    self._more_open = False
    self.box = QVBoxLayout(self)
    self.box.setContentsMargins(14, 12, 14, 8)

  # every change looks up its part again: after an undo it is another object
  def _edit (self, change):
    part_id = self.part_id
    self.window.edit(lambda assembly: change(assembly, assembly.part(part_id)))

  def show_part (self, assembly, part):
    """Show a part, or update what is shown. The widgets are only made anew if other ones are
       needed, so that the one in use keeps the focus."""
    attach = assembly.attach_choices()
    key = (part.id, part.technology, part.stackup, part.bump, bool(part.flipped), tuple(assembly.bumps()),
           tuple(assembly.materials_of(part)), tuple(attach),
           assembly.foreign, part.thermal_export, part.em_export, assembly.simulation)
    if key != self._key:
      self._key, self.part_id = key, part.id
      self._build(assembly, part, attach)
    self._update(assembly, part)

  def _build (self, assembly, part, attach):
    _clear(self.box)
    die = part.kind == "die"
    if die:
      self.name = QLineEdit(part.id)
      self.name.setStyleSheet("font-size: 17px; font-weight: bold; padding: 3px;")
      self.name.editingFinished.connect(self._rename)
    else:
      self.name = QLabel("Interposer")
      self.name.setStyleSheet("font-size: 17px; font-weight: bold; padding: 4px 0;")
    self.box.addWidget(self.name)

    form = QFormLayout()
    form.setVerticalSpacing(10)
    form.setLabelAlignment(Qt.AlignLeft)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    self.box.addLayout(form)

    # technology: from the .chiplet file, or from the stackup file's name
    self.technology = None
    if part.technology:
      self.technology = QLabel(f"{part.technology}  (from the .chiplet file)" if assembly.foreign
                               else part.technology)
      self.technology.setToolTip(
          "The technology of this part in the .chiplet file. All parts of one technology get the same stackup.\n"
          "The Choose menu lists the stackups whose file name has it first." if assembly.foreign else
          "The technology name of this part in a .chiplet file that you save here, taken from its stackup.")
      form.addRow("Technology", self.technology)

    # stackup
    row = QHBoxLayout()
    self.stackup = QLabel(os.path.basename(part.stackup) if part.stackup else "none yet")
    self.stackup.setToolTip(part.stackup)
    self.stackup.setWordWrap(True)
    self.choose = QPushButton("Choose")
    self.choose.setMenu(self.window.stackup_menu(part.id))
    row.addWidget(self.stackup, 1)
    row.addWidget(self.choose)
    form.addRow("Stackup", row)

    # mounting
    self.flip_button = self.up_button = self.bump = self.material_links = None
    if die:
      row = QHBoxLayout()
      self.up_button, self.flip_button = QToolButton(), QToolButton()
      for button, flipped, text in ((self.up_button, False, "Face up"), (self.flip_button, True, "Flip chip")):
        button.setText(text)
        button.setIcon(mounting_icon(flipped))
        button.setIconSize(QSize(84, 54))
        button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        button.setCheckable(True)
        button.setAutoExclusive(True)
        button.clicked.connect(lambda _=False, f=flipped: self._edit(lambda a, p: a.set_flipped(p, f)))
        row.addWidget(button)
      row.addStretch(1)
      form.addRow("Mounting", row)

      # bumps
      self.bump = QComboBox()
      names = list(assembly.bumps())
      if part.bump and part.bump not in names:
        names.append(part.bump)
      self.bump.addItem(NO_BUMPS, "")
      for name in names:
        self.bump.addItem(name, name)
      self.bump.insertSeparator(self.bump.count())
      self.bump.addItem("Load bump file...", None)
      self.bump.activated.connect(self._choose_bump)
      form.addRow("Bumps", self.bump)
      # what the die brings into the model from its own export of the KLayout plug-in: heat sources for a thermal
      # model, device ports for an EM model (the simulation is chosen at the top of the window)
      if assembly.simulation == "thermal":
        form.addRow("Heat sources", self._heat_sources(part))
      else:
        form.addRow("Devices", self._devices(part))
      names = assembly.materials_of(part)
      if names:
        self.material_links = QLabel(", ".join(f'<a href="{escape(n)}">{escape(n)}</a>' for n in names)
                                     + f' &nbsp;<a href="{LOAD_MATERIALS}">Load material file...</a>')
        self.material_links.setWordWrap(True)
        self.material_links.linkActivated.connect(self.window.edit_material)
        form.addRow("Materials", self.material_links)

    # the stackup's Variables
    self.variables = {}
    try:
      variables = stackup_variables(part.stackup) if part.stackup else []
    except AssemblyError:
      variables = []
    for variable in variables:
      spin = _Number()
      spin.setDecimals(3)
      spin.setRange(-1e6 if variable.minimum is None else variable.minimum,
                    1e6 if variable.maximum is None else variable.maximum)
      spin.setKeyboardTracking(False)
      if "thickness" in variable.name.lower():
        spin.setSuffix(" µm")
      spin.setToolTip(variable.description or f"Variable {variable.name} of the stackup")
      spin.valueChanged.connect(lambda value, v=variable: self._set_variable(v, value))
      self.variables[variable.name] = (variable, spin)
      form.addRow(variable.name.replace("_", " ").capitalize(), spin)

    # more
    self.more = QToolButton()
    self.more.setText("More")
    self.more.setCheckable(True)
    self.more.setChecked(self._more_open)
    self.more.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    self.more.setAutoRaise(True)
    self.more.setArrowType(Qt.DownArrow if self._more_open else Qt.RightArrow)
    self.more.toggled.connect(self._toggle_more)
    self.box.addWidget(self.more)
    self.more_box = QWidget()
    self.more_box.setVisible(self._more_open)
    self.box.addWidget(self.more_box)
    form = QFormLayout(self.more_box)
    form.setContentsMargins(10, 0, 0, 0)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    self.attach = self.underfill = None
    self.heights = []
    if die:
      self.attach = QComboBox()
      self.attach.addItems(attach)
      self.attach.setToolTip("The dielectric of the interposer that the die sits on")
      self.attach.activated.connect(lambda _: self._edit(lambda a, p: setattr(p, "attach", self._attach_value(a))))
      form.addRow("Sits on", self.attach)
      layers = assembly.bumps().get(part.bump, [])
      for i, layer in enumerate(layers):
        spin = _Number()
        spin.setRange(0, 1000)
        spin.setDecimals(2)
        spin.setSuffix(" µm")
        spin.setKeyboardTracking(False)
        spin.setToolTip(f"Height of this part of {part.bump}, for all dies with this bump type")
        spin.valueChanged.connect(lambda value, k=i: self._set_height(k, value))
        self.heights.append(spin)
        form.addRow(f"{layer['name']} height", spin)
      if sum(layer["height"] for layer in layers) > 0:
        self.underfill = self._layer_spin("GDS layer where you draw the outline of the underfill")
        self.underfill.valueChanged.connect(lambda n: self._edit(lambda a, p: setattr(p, "underfill_layer", n)))
        form.addRow("Underfill outline", self.underfill)
    self.outline = self._layer_spin("GDS layer of the chip outline in this part's own layout. It is used if the "
                                    "stackup file does not name one.")
    self.outline.valueChanged.connect(lambda n: self._edit(lambda a, p: setattr(p, "outline_layer", n)))
    form.addRow("Chip outline", self.outline)

    if die:
      row = QHBoxLayout()
      copy, remove = QPushButton("Duplicate"), QPushButton("Remove")
      copy.clicked.connect(lambda: self.window.add_die(self.part_id))
      remove.clicked.connect(lambda: self.window.remove_die(self.part_id))
      row.addWidget(copy)
      row.addWidget(remove)
      row.addStretch(1)
      self.box.addLayout(row)
    self.box.addStretch(1)

  def _heat_sources (self, part):
    """The die's thermal export of klayout_em_export, for a thermal model of the assembly"""
    row = QHBoxLayout()
    text, tip = "none", ("For a thermal model of the assembly: the die's thermal export from the KLayout plug-in "
                         "klayout_em_export (Export for Thermal, on the die's own layout)")
    if part.thermal_export:
      from ..thermal import read_export
      try:
        from ..em import count
        from ..thermal import MAP_SUFFIX
        export = read_export(part.thermal_export)
        name = os.path.basename(part.thermal_export)
        # two lines, as the EM export's: the export's name, and what it brings
        text = (f"{name[:-len(MAP_SUFFIX)] if name.endswith(MAP_SUFFIX) else name}\n"
                f"{count(len(export.thermal_map.get('sources') or []), 'heat source')}")
      except AssemblyError as e:
        text = f"{os.path.basename(part.thermal_export)}: cannot be read"
        tip = str(e)
      tip = part.thermal_export + "\n" + tip
    label = QLabel(text)
    label.setToolTip(tip)
    label.setWordWrap(True)
    choose = QPushButton("Choose")
    menu = QMenu(choose)
    menu.addAction("From a thermal export...", self._choose_export)
    menu.addAction("None", lambda: self._edit(lambda a, p: setattr(p, "thermal_export", "")))
    choose.setMenu(menu)
    row.addWidget(label, 1)
    row.addWidget(choose)
    return row

  def _devices (self, part):
    """The die's EM export of klayout_em_export, for an EM model of the assembly: its devices replaced by ports"""
    row = QHBoxLayout()
    text, tip = "as drawn (no EM export)", ("For an EM model of the assembly: the die's EM export from the KLayout "
                                            "plug-in klayout_em_export (Replace All, then Export for EM of the whole "
                                            "die, on the die's own layout). Its devices become ports, and Create "
                                            "Circuit puts the PDK models back.")
    if part.em_export:
      from ..em import count, read_export
      try:
        export = read_export(part.em_export)
        # two lines, not wrapped: a wrapped label in this row does not get the height of its second line
        text = (f"{os.path.basename(export.map_path)[:-len('_portmap.json')]}\n"
                f"{count(len(export.devices()), 'device')}, {count(len(export.device_rows()), 'port')}")
      except AssemblyError as e:
        text = f"{os.path.basename(part.em_export)}: cannot be read"
        tip = str(e)
      tip = part.em_export + "\n" + tip
    label = QLabel(text)
    label.setToolTip(tip)
    label.setWordWrap(True)
    choose = QPushButton("Choose")
    menu = QMenu(choose)
    menu.addAction("From an EM export...", self._choose_em_export)
    menu.addAction("None (as drawn)", lambda: self._edit(lambda a, p: setattr(p, "em_export", "")))
    choose.setMenu(menu)
    row.addWidget(label, 1)
    row.addWidget(choose)
    return row

  def _choose_em_export (self):
    path, _ = QFileDialog.getOpenFileName(self, "EM export of the die", self.window._folder(),
                                          "Port maps of klayout_em_export (*_portmap.json)")
    if path:
      self._edit(lambda a, p: setattr(p, "em_export", os.path.abspath(path)))

  def _choose_export (self):
    path, _ = QFileDialog.getOpenFileName(self, "Thermal export of the die", self.window._folder(),
                                          "Thermal maps of klayout_em_export (*_thermalmap.json)")
    if path:
      self._edit(lambda a, p: setattr(p, "thermal_export", os.path.abspath(path)))

  def _layer_spin (self, tip):
    spin = QSpinBox()
    spin.setRange(0, 65535)
    spin.setKeyboardTracking(False)
    spin.setToolTip(tip)
    return spin

  def _update (self, assembly, part):
    def put (widget, value, setter="setValue"):
      if widget is not None:
        widget.blockSignals(True)
        getattr(widget, setter)(value)
        widget.blockSignals(False)

    if part.kind == "die":
      put(self.name, part.id, "setText")
      put(self.flip_button if part.flipped else self.up_button, True, "setChecked")
      put(self.bump, max(0, self.bump.findData(part.bump)), "setCurrentIndex")
      if self.material_links:
        materials = assembly.materials()
        self.material_links.setToolTip("\n".join(
            f"{n}: {value_text(materials[n]) + thermal_text(materials[n]) if n in materials else 'no data yet'}"
            for n in assembly.materials_of(part)))
      put(self.attach, assembly.attach_of(part), "setCurrentText")
      for spin, layer in zip(self.heights, assembly.bumps().get(part.bump, [])):
        put(spin, layer["height"])
      put(self.underfill, assembly.underfill_layer_of(part))
    for name, (variable, spin) in self.variables.items():
      put(spin, part.variables.get(name, variable.value))
    put(self.outline, part.outline_layer)

  def _toggle_more (self, on):
    self._more_open = on
    self.more.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
    self.more_box.setVisible(on)

  def _rename (self):
    new = self.name.text().strip()
    if new != self.part_id:
      self.window.rename(self.part_id, new)
      self.name.blockSignals(True)
      self.name.setText(self.part_id)
      self.name.blockSignals(False)

  def _choose_bump (self, index):
    name = self.bump.itemData(index)
    if name is None:
      self._key = None             # shows the old bump again if no file is chosen
      self.window.load_bump_file()
    else:
      self._edit(lambda a, p: setattr(p, "bump", name))

  def _attach_value (self, assembly):
    """"" for the topmost dielectric: that is the default"""
    return self.attach.currentText() if self.attach.currentIndex() else ""

  def _set_variable (self, variable, value):
    def change (assembly, part):
      if abs(value - variable.value) < 1e-9:
        part.variables.pop(variable.name, None)
      else:
        part.variables[variable.name] = value
    self._edit(change)

  def _set_height (self, i, value):
    def change (assembly, part):
      heights = [layer["height"] for layer in assembly.bumps()[part.bump]]
      heights[i] = value
      assembly.bump_heights[part.bump] = heights
    self._edit(change)


# -------------------- the combined stackup ---------------------------

class StackupPanel (QWidget):
  """setupEM's stackup preview of the result"""

  def __init__ (self):
    super().__init__()
    self.box = QVBoxLayout(self)
    self.box.setContentsMargins(0, 0, 0, 0)
    self.message = QLabel()
    self.message.setAlignment(Qt.AlignCenter)
    self.message.setWordWrap(True)
    self.message.setStyleSheet("color: #6b7785; background: white;")
    self.box.addWidget(self.message)
    self.view = self.switcher = None

  def show_result (self, result):
    if result.tree is None:
      self._say("The combined stackup is shown here as soon as all parts have a stackup.")
      return
    lists = (result.materials, result.dielectrics, result.metals)
    if self.view is None:
      try:
        self._make_view(lists)
      except ImportError:
        self._say('The preview needs setupEM: pip install setupEM')
        return
    else:
      self.view.refresh(*lists)
    self.switcher.set_groups(result.dielectrics.chiplet_groups)
    self.message.hide()
    self.view.show()

  def _say (self, text):
    self.message.setText(text)
    self.message.show()
    for widget in (self.view, self.switcher):
      if widget:
        widget.hide()

  def _make_view (self, lists):
    from setupEM.setup_common import (
        ChipletSwitcher, VectorWidget, default_stackup_dielectric_label, default_stackup_metal_label,
        epsilon_to_color)
    self.view = VectorWidget(*lists, lambda material: epsilon_to_color(material.eps, 95),
                             default_stackup_dielectric_label, default_stackup_metal_label,
                             lambda metal, material: "", lambda material: None)
    self.switcher = ChipletSwitcher(self.view.set_active_chiplet, self.view.set_topology_mode)
    self.view.set_chiplet_switcher(self.switcher)
    self.box.addWidget(self.switcher)
    self.box.addWidget(self.view, 1)


# -------------------- GDS layers ---------------------------

class GdsPanel (QWidget):
  HEADER = ("Part", "Layer", "GDS layer in its own layout", "GDS layer in the assembly layout")

  def __init__ (self):
    super().__init__()
    box = QVBoxLayout(self)
    self.note = QLabel()
    self.note.setWordWrap(True)
    box.addWidget(self.note)
    row = QHBoxLayout()
    self.filter = QComboBox()
    self.filter.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    self.filter.currentIndexChanged.connect(self._fill)
    copy = QPushButton("Copy table")
    copy.clicked.connect(self._copy)
    row.addWidget(self.filter)
    row.addStretch(1)
    row.addWidget(copy)
    box.addLayout(row)
    self.table = QTableWidget(0, len(self.HEADER))
    self.table.setHorizontalHeaderLabels(self.HEADER)
    self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    self.table.horizontalHeader().setStretchLastSection(True)
    self.table.verticalHeader().hide()
    self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
    self.table.setAlternatingRowColors(True)
    box.addWidget(self.table, 1)
    self.rows = []

  def show_result (self, result):
    self.rows = gds_table(result) if result.tree is not None else []
    if self.rows:
      text = "Use these GDS layers when you draw the layout of the assembly."
      datatypes = sorted({row["datatype"] or 0 for row in self.rows})
      if datatypes != [0]:
        text += (f" The bumps are not on datatype 0: in setupEM, set <b>Read this datatype (purpose)</b> to "
                 f"<b>{', '.join(str(d) for d in datatypes)}</b>.")
    else:
      text = "The GDS layers are shown here as soon as all parts have a stackup."
    self.note.setText(text)
    parts = list(dict.fromkeys(row["part"] for row in self.rows))
    old = self.filter.currentText()
    self.filter.blockSignals(True)
    self.filter.clear()
    self.filter.addItems(["All parts"] + parts)
    self.filter.setCurrentIndex(max(0, self.filter.findText(old)))
    self.filter.blockSignals(False)
    self._fill()

  def _fill (self):
    wanted = self.filter.currentText() if self.filter.currentIndex() > 0 else None
    rows = [row for row in self.rows if wanted in (None, row["part"])]
    self.table.setRowCount(len(rows))
    for i, row in enumerate(rows):
      gds = str(row["gds"]) + (f"/{row['datatype']}" if row["datatype"] is not None else "")
      source = "" if row["source_gds"] is None else str(row["source_gds"])
      for k, text in enumerate((row["part"], row["layer"], source, gds)):
        item = QTableWidgetItem(text)
        if k == 3 and text != source:
          font = item.font()
          font.setBold(True)
          item.setFont(font)
        self.table.setItem(i, k, item)

  def text (self):
    """the table as text, with tabs"""
    lines = ["\t".join(self.HEADER)]
    for i in range(self.table.rowCount()):
      lines.append("\t".join(self.table.item(i, k).text() for k in range(len(self.HEADER))))
    return "\n".join(lines) + "\n"

  def _copy (self):
    QApplication.clipboard().setText(self.text())


# -------------------- a bump material without data ---------------------------

def _is_dielectric (data):
  return str(data.get("type", "")).lower() == "dielectric"


def _values (data):
  """The numbers of a material: (permittivity, loss tangent) or (conductivity,)"""
  if _is_dielectric(data):
    return data.get("permittivity"), data.get("dielectric_loss_tangent", 0)
  return (data.get("conductivity"),)


def _number (value):
  """5.96e7 instead of 5.96e+07"""
  return f"{value:.6g}".replace("e+0", "e").replace("e+", "e")


def thermal_text (data):
  """The thermal conductivity of a material, for a thermal model, or "" """
  values = [data.get(key) for key in ("thermal_conductivity", "thermal_conductivity_xy", "thermal_conductivity_z")]
  if values[0] is not None and values[1] is None and values[2] is None:
    return f", {_number(values[0])} W/mK"
  if values[1] is not None or values[2] is not None:
    xy, z = (values[0] if v is None else v for v in values[1:])
    return f", {_number(xy) if xy is not None else '?'} W/mK lateral, {_number(z) if z is not None else '?'} W/mK vertical"
  return ""


def value_text (data):
  if _is_dielectric(data):
    return "permittivity {}, loss tangent {}".format(*map(_number, _values(data)))
  return f"{_number(data['conductivity'])} S/m"


class MaterialDialog (QDialog):
  """Asks for the electrical data of a bump material: one from a list, or a value."""

  def __init__ (self, parent, name, materials):
    super().__init__(parent)
    self.materials = materials
    self.current = materials.get(name)
    self.dielectric = name == UNDERFILL
    self.setWindowTitle(name if self.dielectric else f"Bump material {name}")
    self.setMinimumWidth(460)
    box = QVBoxLayout(self)
    if not self.current:
      text = QLabel("There is no permittivity for the underfill yet." if self.dielectric else
                    f"The bump file uses the material <b>{name}</b>, but there is no data for it.")
      text.setWordWrap(True)
      box.addWidget(text)
    form = QFormLayout()
    box.addLayout(form)

    # the list: first the well-known ones, then what else there is. Each value only once.
    self.list = QComboBox()
    self.list.addItem("Enter a value", None)
    seen = set()
    usable = [(other, data) for other, data in materials.items()
              if _is_dielectric(data) == self.dielectric and None not in _values(data)]
    for other, data in sorted(usable, key=lambda item: "label" not in item[1]):
      if _values(data) not in seen and (other != name or "label" in data):
        seen.add(_values(data))
        self.list.addItem(f"{data.get('label') or f'Same as {other}'}: {value_text(data)}", other)
    self.list.setMaxVisibleItems(20)
    form.addRow("Material", self.list)
    self.value = QLineEdit()
    self.value.setPlaceholderText("e.g. 3.5" if self.dielectric else "e.g. 5.8e7")
    form.addRow("Permittivity" if self.dielectric else "Conductivity (S/m)", self.value)
    self.tand = QLineEdit("0") if self.dielectric else None
    if self.tand:
      form.addRow("Loss tangent", self.tand)
    self.source = QLabel()
    self.source.setWordWrap(True)
    self.source.setTextInteractionFlags(Qt.TextSelectableByMouse)
    self.source.setStyleSheet("color: #6b7785;")
    self.source.setMinimumHeight(5 * self.source.fontMetrics().height())
    self.source.setAlignment(Qt.AlignTop)
    box.addWidget(self.source)
    self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    self.buttons.accepted.connect(self.accept)
    self.buttons.rejected.connect(self.reject)
    box.addWidget(self.buttons)

    if self.current:
      self._put(self.current)
      for i in range(1, self.list.count()):
        if _values(materials[self.list.itemData(i)]) == _values(self.current):
          self.list.setCurrentIndex(i)
    self.list.currentIndexChanged.connect(self._update)
    for field in (self.value, self.tand):
      if field:
        field.textChanged.connect(self._check)
    self._update()

  def data (self):
    """The entry for the materials, or None if the input is not complete"""
    other = self.list.currentData()
    if other:
      return {k: v for k, v in self.materials[other].items() if k not in ("label", "also")}
    try:
      value = float(self.value.text())
      tand = float(self.tand.text()) if self.tand else 0
    except ValueError:
      return None
    if not (0 < value < float("inf") and 0 <= tand < float("inf")):
      return None
    kept = {k: v for k, v in (self.current or {}).items() if k.startswith("thermal_conductivity") or k == "color"}
    if self.dielectric:
      return {"type": "Dielectric", "permittivity": value, "dielectric_loss_tangent": tand, **kept,
              "source": "entered by the user"}
    return {"type": "Conductor", "conductivity": value, **kept, "source": "entered by the user"}

  def changed (self):
    data = self.data()
    return data is not None and (not self.current or _values(data) != _values(self.current))

  def _put (self, data):
    values = _values(data)
    self.value.setText(_number(values[0]))
    if self.tand:
      self.tand.setText(_number(values[1]))

  def _update (self):
    other = self.list.currentData()
    if other:
      self._put(self.materials[other])
    source = self.materials[other].get("source", "") if other else ""
    self.source.setText(f"Source: {source}" if source else "")
    for field in (self.value, self.tand):
      if field:
        field.setEnabled(not other)
    self._check()

  def _check (self):
    self.buttons.button(QDialogButtonBox.Ok).setEnabled(self.data() is not None)


# -------------------- the line at the bottom ---------------------------

class ProblemBar (QFrame):
  """One problem at a time, with a button that helps, or "ready"."""

  def __init__ (self, on_fix, on_show):
    super().__init__()
    self.on_fix, self.on_show = on_fix, on_show
    self.problems, self.index = [], 0
    self.setObjectName("problems")
    row = QHBoxLayout(self)
    row.setContentsMargins(12, 6, 8, 6)
    self.label = QLabel()
    self.label.setWordWrap(True)
    self.fix = QPushButton()
    self.fix.clicked.connect(self._fix)
    self.next = QPushButton()
    self.next.setToolTip("Show the next one")
    self.next.clicked.connect(self._next)
    row.addWidget(self.label, 1)
    row.addWidget(self.fix)
    row.addWidget(self.next)

  def show_problems (self, problems, ready, action=None):
    """errors first. ready: what to do next if there are none. action: (text, function) of a button for that, or None"""
    self.ready, self.action = ready, action
    old = self.problems[self.index] if self.problems else None
    self.problems = sorted(problems, key=lambda p: not p.error)
    self.index = self.problems.index(old) if old in self.problems else 0
    self._show()

  def _fix (self):
    if self.problems:
      self.on_fix(self.problems[self.index])
    else:
      self.action[1]()

  def _next (self):
    self.index = (self.index + 1) % len(self.problems)
    self._show()
    if self.problems[self.index].part:
      self.on_show(self.problems[self.index].part)

  def _show (self):
    if not self.problems:
      background, line, text = "#eaf6ec", "#2e7d32", "✓  Ready. " + self.ready
    else:
      problem = self.problems[self.index]
      text = problem.text
      if problem.fix in ("stackup", "use_stackup", "add_die"):       # nothing is wrong, just not finished
        background, line, text = "#e8f1fb", "#1f5fae", "Next:  " + text
      elif problem.error:
        background, line, text = "#fdecea", "#c62828", "⚠  " + text
      else:
        background, line, text = "#fff8e1", "#b28704", "Note:  " + text
    self.setStyleSheet(f"#problems {{ background: {background}; border-top: 2px solid {line}; }}"
                       f" #problems QLabel {{ color: #1f2933; font-size: 13px; }}")
    self.label.setText(text)
    label = self.problems[self.index].fix_label() if self.problems else self.action[0] if self.action else ""
    self.fix.setText(label)
    self.fix.setVisible(bool(label))
    self.next.setText(f"{self.index + 1} of {len(self.problems)}  ▶")
    self.next.setVisible(len(self.problems) > 1)
