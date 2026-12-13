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
# The Layout tab: the assembly from above, where the area to simulate is marked with the mouse.

import os
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFrame, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget)

from .. import layout, sketch
from ..assembly import AssemblyError

DIE_METAL = "#3f7fbf"
BAD = "#c00000"


def _path (polygons):
  path = QPainterPath()
  path.setFillRule(Qt.WindingFill)
  for points in polygons:
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    path.closeSubpath()
  return path


def area_text (area):
  return f"{area[2] - area[0]:.0f} × {area[3] - area[1]:.0f} µm"


class TopView (QGraphicsView):
  """The picture. Drag = mark an area, wheel = zoom, drag with another button = move."""

  areaChanged = Signal(object)           # x1, y1, x2, y2 in µm

  def __init__ (self):
    super().__init__()
    self.setScene(QGraphicsScene(self))
    self.setBackgroundBrush(QColor("white"))
    self.setFrameShape(QFrame.NoFrame)
    self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.setRenderHint(QPainter.Antialiasing)
    self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
    self.setCursor(Qt.CrossCursor)
    self.area_item = self._start = self._moving = None
    self._area = None
    self._fitted = False                 # it was zoomed to show everything, and not by hand since
    self._extent = QRectF()

  def show_view (self, view, area):
    """Args:
        view (layout.View)
        area (tuple): the marked area, or None
    """
    scene = self.scene()
    scene.clear()
    self.area_item = self._start = None
    interposer = [p for p in view.parts if p.kind == "interposer"]
    dies = [p for p in view.parts if p.kind == "die"]

    def add (polygons, fill="", line="", width=1, tip="", z=0):
      item = QGraphicsPathItem(_path(polygons))
      item.setBrush(QBrush(QColor(fill)) if fill else Qt.NoBrush)
      pen = QPen(Qt.NoPen)
      if line:
        pen = QPen(QColor(line), width)
        pen.setCosmetic(True)
      item.setPen(pen)
      item.setToolTip(tip)
      item.setZValue(z)
      scene.addItem(item)
      return item

    for p in interposer:
      add([p.outline], "#f3f6fa", sketch.LINE, 1.5)
      add(p.polygons, sketch.METAL, tip=f"{p.metal} of {p.id}", z=1)
    for p in dies:
      add([p.outline], "", sketch.BLUE, 1.5, z=5)
      add(p.polygons, DIE_METAL, tip=f"{p.metal} of {p.id}", z=2).setOpacity(0.55)
      label = QGraphicsSimpleTextItem(p.id)
      font = QFont("Segoe UI", 11)
      font.setBold(True)
      label.setFont(font)
      label.setBrush(QColor(sketch.BLUE))
      label.setFlag(QGraphicsSimpleTextItem.ItemIgnoresTransformations)
      label.setPos(p.outline[:, 0].min(), p.outline[:, 1].max())
      label.setTransform(QTransform.fromTranslate(0, -label.boundingRect().height()))     # above the die
      label.setZValue(6)
      scene.addItem(label)
    good = [b.outline for b in view.bumps if not b.problem]
    add(good, sketch.PILLAR, sketch.LINE, tip="bump", z=3)
    for b in view.bumps:
      if b.problem:
        add([b.outline], BAD, BAD, 4, b.problem, z=4)

    extent = QRectF()
    for p in view.parts:
      extent = extent.united(QRectF(QPointF(*p.outline.min(axis=0)), QPointF(*p.outline.max(axis=0))))
    margin = 0.04 * max(extent.width(), extent.height())
    extent.adjust(-margin, -margin, margin, margin)
    self.setSceneRect(extent.adjusted(-extent.width(), -extent.height(), extent.width(), extent.height()))
    if extent != self._extent:
      self._extent = extent
      self.fit()
    self.set_area(area)

  def set_area (self, area):
    self._area = area
    if self.area_item is not None:
      self.scene().removeItem(self.area_item)
      self.area_item = None
    if area:
      x1, y1, x2, y2 = area
      self.area_item = QGraphicsRectItem(QRectF(QPointF(x1, y1), QPointF(x2, y2)).normalized())
      pen = QPen(QColor(BAD), 2, Qt.DashLine)
      pen.setCosmetic(True)
      self.area_item.setPen(pen)
      self.area_item.setBrush(QColor(192, 0, 0, 22))
      self.area_item.setZValue(10)
      self.scene().addItem(self.area_item)

  # -------------------- zoom and move ---------------------------

  def fit (self):
    """Show everything"""
    self.resetTransform()
    self.scale(1, -1)                    # y goes up in a layout
    self.fitInView(self._extent, Qt.KeepAspectRatio)
    self._fitted = True

  def resizeEvent (self, event):
    super().resizeEvent(event)
    if self._fitted:
      self.fit()

  def wheelEvent (self, event):
    self._fitted = False
    factor = 1.2 ** (event.angleDelta().y() / 120)
    if 1e-4 < abs(self.transform().m11()) * factor < 1e4:
      self.scale(factor, factor)

  # -------------------- mouse ---------------------------

  def mousePressEvent (self, event):
    if event.button() == Qt.LeftButton:
      self._start = event.position()
    else:
      self._moving = event.position()
      self.setCursor(Qt.ClosedHandCursor)

  def mouseMoveEvent (self, event):
    pos = event.position()
    if self._moving is not None:
      step = pos - self._moving
      self._moving = pos
      self._fitted = False
      for bar, d in ((self.horizontalScrollBar(), step.x()), (self.verticalScrollBar(), step.y())):
        bar.setValue(round(bar.value() - d))
    elif self._start is not None and self._dragged(pos):
      before = self._area
      self.set_area(self._between(pos))
      self._area = before
    else:
      super().mouseMoveEvent(event)

  def mouseReleaseEvent (self, event):
    start, pos = self._start, event.position()
    if event.button() != Qt.LeftButton:
      self._moving = None
      self.setCursor(Qt.CrossCursor)
    elif start is not None:
      if self._dragged(pos):
        area = self._between(pos)
        self._start = None
        self.areaChanged.emit(area)
      else:
        self.set_area(self._area)
      self._start = None

  def mouseDoubleClickEvent (self, event):
    self.fit()

  def _dragged (self, pos):
    return min(abs(pos.x() - self._start.x()), abs(pos.y() - self._start.y())) > 4

  def _between (self, pos):
    """The area from where the mouse was pressed, in whole µm"""
    a, b = self.mapToScene(self._start.toPoint()), self.mapToScene(pos.toPoint())
    x, y = sorted((a.x(), b.x())), sorted((a.y(), b.y()))
    x1, y1 = round(x[0]), round(y[0])
    return (float(x1), float(y1), float(max(x1 + 1, round(x[1]))), float(max(y1 + 1, round(y[1]))))


class LayoutPanel (QWidget):
  """The Layout tab. window is the MainWindow."""

  def __init__ (self, window):
    super().__init__()
    self.window = window
    box = QVBoxLayout(self)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(0)
    self.bar = QWidget()
    row = QHBoxLayout(self.bar)
    row.setContentsMargins(10, 6, 8, 6)
    self.hint = QLabel()
    self.everything = QPushButton("Use everything")
    self.everything.setToolTip("Remove the marked area")
    self.everything.clicked.connect(lambda: self.window.set_layout_area(None))
    self.save = QPushButton("Save layout and stackup...")
    self.save.clicked.connect(lambda: self.window.save_layout())
    row.addWidget(self.hint, 1)
    row.addWidget(self.everything)
    row.addWidget(self.save)
    box.addWidget(self.bar)
    self.message = QLabel()
    self.message.setAlignment(Qt.AlignCenter)
    self.message.setWordWrap(True)
    self.message.setStyleSheet("color: #6b7785; background: white; padding: 20px;")
    box.addWidget(self.message, 1)
    self.picture = TopView()
    self.picture.areaChanged.connect(lambda area: self.window.set_layout_area(area))
    box.addWidget(self.picture, 1)
    self.legend = QLabel()
    self.legend.setStyleSheet("color: #6b7785; background: white; padding: 4px 10px;")
    self.legend.setWordWrap(True)
    box.addWidget(self.legend)
    self.notes_bar = QFrame()
    self.notes_bar.setStyleSheet("QFrame { background: #fff6e0; } QLabel { padding: 4px; }")
    row = QHBoxLayout(self.notes_bar)
    row.setContentsMargins(8, 4, 8, 4)
    self.notes = QLabel()
    self.notes.setWordWrap(True)
    self.choose = QPushButton("Choose layout file...")
    self.choose.clicked.connect(lambda: self.window.browse_layout(self.view.missing[0]))
    row.addWidget(self.notes, 1)
    row.addWidget(self.choose)
    box.addWidget(self.notes_bar)
    self.view = layout.View()

  def show_assembly (self, assembly, result):
    self.view = layout.View()
    if not layout.has_places(assembly):
      self._say("The layout is shown here for an assembly from KiCad: its .chiplet file says where the dies are, "
                "and which GDS file each of them has.")
      return
    if result.tree is None:
      self._say("The layout is shown here as soon as all parts have a stackup.")
      return
    try:
      self.view = layout.view(assembly)
    except AssemblyError as e:
      self._say(f"{e}.")
      return
    shown = bool(self.view.parts)
    if shown:
      self.picture.show_view(self.view, assembly.layout_area)
    self.message.setText("" if shown else "The picture needs the layout of the interposer.")
    self.message.setVisible(not shown)
    self.picture.setVisible(shown)
    self.bar.setVisible(shown)
    area = assembly.layout_area
    self.hint.setText(f"Marked area: <b>{area_text(area)}</b>. Drag again to change it." if area else
                      "Drag a rectangle around the part you want to simulate.")
    self.everything.setVisible(bool(area))
    self.save.setEnabled(self.view.complete and result.ok())

    def color (c, text):
      return f'<span style="color:{c}; font-size:15px;">■</span> {text}'

    metal = next((p.metal for p in self.view.parts if p.kind == "interposer"), "")
    names = list(dict.fromkeys(p.metal for p in self.view.parts if p.kind == "die"))
    self.legend.setText("&nbsp;&nbsp; ".join([color(sketch.METAL, f"interposer {metal}"),
                                             color(DIE_METAL, f"dies {', '.join(names)}"),
                                             color(sketch.PILLAR, "bumps")]
                                            + ([color(BAD, "bumps without a connection")]
                                               if any(b.problem for b in self.view.bumps) else []))
                        + "&nbsp;&nbsp; Other layers are not shown. Zoom: mouse wheel. Move: right mouse button.")
    self.legend.setVisible(shown)
    notes = self.view.notes
    self.notes.setText("<br>".join(notes[:4]) + (f"<br>and {len(notes) - 4} more" if len(notes) > 4 else ""))
    self.choose.setVisible(bool(self.view.missing))
    self.notes_bar.setVisible(bool(notes))

  def _say (self, text):
    self.message.setText(text)
    self.message.show()
    for widget in (self.bar, self.picture, self.legend, self.notes_bar):
      widget.hide()


class SaveLayoutDialog (QDialog):
  """What to save"""

  def __init__ (self, parent, area, thermal=False):
    """thermal: the layout is for a thermal simulation (chosen at the top of the window), else for EM"""
    super().__init__(parent)
    self.setWindowTitle("Save layout and stackup")
    self.setMinimumWidth(440)
    box = QVBoxLayout(self)
    box.addWidget(QLabel("<b>Layout for a thermal simulation</b>, with the heat sources of the dies" if thermal else
                         "<b>Layout for an EM simulation</b>, with the device ports of the dies that have an EM "
                         "export"))
    text = QLabel((f"This saves the marked area, <b>{area_text(area)}</b>, " if area else
                   "This saves <b>everything</b> (to save only a part, drag a rectangle in the Layout tab) ")
                  + "as three files that belong together:"
                  "<table cellspacing=4>"
                  "<tr><td><b>.gds</b>&nbsp;</td><td>the layout</td></tr>"
                  "<tr><td><b>.xml</b>&nbsp;</td><td>the stackup for this layout</td></tr>"
                  "<tr><td><b>.lyp</b>&nbsp;</td><td>the layer names, for KLayout</td></tr></table>")
    text.setWordWrap(True)
    box.addWidget(text)
    self.simplify = QCheckBox("Simplify the shapes for the simulation")
    self.simplify.setChecked(True)
    box.addWidget(self.simplify)
    text = QLabel("Round bumps and pads become octagons, via arrays become one via, and the small openings in wide "
                  "metal are filled." + ("" if area else " For complete chips, this takes several minutes."))
    text.setWordWrap(True)
    text.setStyleSheet("color: #6b7785; margin-left: 20px;")
    box.addWidget(text)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Save).setText("Save as...")
    buttons.accepted.connect(self.accept)
    buttons.rejected.connect(self.reject)
    box.addWidget(buttons)


PLUGIN = "https://github.com/VolkerMuehlhaus/klayout_em_export"


def thermal_summary (report):
  """The result of a thermal save, as text for the user"""
  lines = [", ".join(f"{part}: {n} heat source(s)" for part, n in report["sources"].items()) or "no heat sources"]
  if report["without"]:
    lines.append(f"No thermal export, so no heat sources: {', '.join(report['without'])}")
  if report["changed"]:
    lines.append(f"Power from the die's new export: {', '.join(report['changed'])}")
  if report["kept"]:
    lines.append(f"Power kept from the last save: {len(report['kept'])} heat source(s)")
  if report["gone"]:
    lines.append(f"No longer in the assembly: {', '.join(report['gone'])}")
  return lines + report["notes"]


class NextStepDialog (QDialog):
  """After saving: what to do next"""

  def __init__ (self, parent, path, report=None, thermal=False):
    """report: of the save (layout.save_layout): of a thermal save, or of an EM save with the dies' EM exports, or
    None"""
    super().__init__(parent)
    self.setWindowTitle("Saved")
    self.setMinimumWidth(460)
    box = QVBoxLayout(self)
    if thermal:
      self._thermal(box, path, report)
      return
    text = QLabel("<b>Next: add the ports, in KLayout</b>"
                  "<ol><li>Press <b>EM Port</b>, and place a port at each end of your connection.</li>"
                  "<li>Press <b>Export for EM</b>. Then setupEM opens with your model, ready to simulate.</li></ol>")
    text.setWordWrap(True)
    box.addWidget(text)
    if report is not None:
      from ..em import summary
      lines = summary(report) + ["After the simulation, Create Circuit in KLayout puts the PDK models of the devices "
                                 "back between their ports."]
      text = QLabel("<br>".join(escape(line) for line in lines))
      text.setWordWrap(True)
      text.setStyleSheet("color: #6b7785;")
      box.addWidget(text)
    folder, name = os.path.split(os.path.abspath(path))
    text = QLabel(f'This needs the KLayout plug-in <a href="{PLUGIN}">klayout_em_export</a>.<br>'
                  f"Your layout: {name} in {folder}")
    text.setWordWrap(True)
    text.setOpenExternalLinks(True)
    text.setStyleSheet("color: #6b7785;")
    box.addWidget(text)
    buttons = QDialogButtonBox()
    buttons.addButton("Open in KLayout", QDialogButtonBox.AcceptRole).setDefault(True)
    buttons.addButton("Close", QDialogButtonBox.RejectRole)
    buttons.accepted.connect(self.accept)
    buttons.rejected.connect(self.reject)
    box.addWidget(buttons)

  def _thermal (self, box, path, report):
    text = QLabel("<b>Next: the thermal model, in setupThermal</b>"
                  "<ol><li>Choose where the heat leaves the assembly: the boundary on the assembly's outline has no "
                  "target layer yet (e.g. the interposer's backside).</li>"
                  "<li>Check the powers, or load them from your circuit simulation (Load powers...).</li>"
                  "<li>Create the model and run it.</li></ol>")
    text.setWordWrap(True)
    box.addWidget(text)
    summary = QLabel("<br>".join(escape(line) for line in thermal_summary(report)))
    summary.setWordWrap(True)
    summary.setStyleSheet("color: #6b7785;")
    box.addWidget(summary)
    folder, name = os.path.split(os.path.abspath(path))
    where = QLabel(f"Your model: {os.path.splitext(name)[0]}.tsimcfg in {folder}")
    where.setWordWrap(True)
    where.setStyleSheet("color: #6b7785;")
    box.addWidget(where)
    buttons = QDialogButtonBox()
    buttons.addButton("Open in setupThermal", QDialogButtonBox.AcceptRole).setDefault(True)
    buttons.addButton("Close", QDialogButtonBox.RejectRole)
    buttons.accepted.connect(self.accept)
    buttons.rejected.connect(self.reject)
    box.addWidget(buttons)


# -------------------- split at the bumps ---------------------------

SIGNAL = "#d81b60"


class BumpPicker (TopView):
  """The exported model's bumps from above: a click marks a bump as a signal bump, or unmarks it. Wheel = zoom,
  another button = move."""

  toggled = Signal(int)                  # index of the bump

  def show_bumps (self, view, bumps, marked):
    """Args:
        view (layout.View): the chips, their metals
        bumps (list): split.ModelBump of the exported model
        marked (collection): indices of the signal bumps
    """
    self.show_view(layout.View(parts=view.parts), None)
    self.bump_items = []
    for i, bump in enumerate(bumps):
      item = QGraphicsPathItem(_path([bump.outline]))
      pen = QPen(QColor(sketch.LINE), 1)
      pen.setCosmetic(True)
      item.setPen(pen)
      item.setZValue(7)
      item.setData(0, i)
      item.setCursor(Qt.PointingHandCursor)
      self.scene().addItem(item)
      self.bump_items.append(item)
    if bumps:                            # the exported model: often a small part of the assembly
      points = [p for b in bumps for p in b.outline]
      x = [p[0] for p in points]
      y = [p[1] for p in points]
      size = max(max(x) - min(x), max(y) - min(y), 5 * max(b.width for b in bumps))
      cx, cy = (max(x) + min(x)) / 2, (max(y) + min(y)) / 2
      self._extent = QRectF(cx - 0.75 * size, cy - 0.75 * size, 1.5 * size, 1.5 * size)
      self.fit()
    self.set_marked(marked)

  def set_marked (self, marked):
    for item in self.bump_items:
      signal = item.data(0) in marked
      item.setBrush(QBrush(QColor(SIGNAL if signal else sketch.PILLAR)))
      item.setToolTip("signal bump: a port between the models (click: ground)" if signal else
                      "ground bump: copper up to the cut (click: signal)")

  def mouseMoveEvent (self, event):
    if self._moving is not None or self._start is None:
      super().mouseMoveEvent(event)      # moving the picture; no area is marked here

  def mouseReleaseEvent (self, event):
    clicked = event.button() == Qt.LeftButton and self._start is not None and not self._dragged(event.position())
    super().mouseReleaseEvent(event)
    if clicked:
      for item in self.items(event.position().toPoint()):
        if item.data(0) is not None:
          self.toggled.emit(int(item.data(0)))
          break

  def set_area (self, area):
    self._area = None                    # no marked area in this picture


class SplitDialog (QDialog):
  """Choose the signal bumps of an EM model split at the bumps"""

  def __init__ (self, parent, view, bumps, marked, dropped=0):
    """view: layout.View of the assembly; bumps: split.ModelBump of the exported model; marked: indices of the
    signal bumps; dropped: marks of an earlier split that match no bump of this model"""
    super().__init__(parent)
    self.setWindowTitle("Split at the bumps")
    self.resize(720, 640)
    self.bumps, self.marked = bumps, set(marked)
    box = QVBoxLayout(self)
    text = QLabel("<b>Click the signal bumps.</b> Each one becomes a port between the models. The other bumps are "
                  "ground: they stay copper up to the cut.")
    text.setWordWrap(True)
    box.addWidget(text)
    text = QLabel("The assembly is cut at half the bump height, by a ground plane over each die: one model for the "
                  "interposer, one for each die. setupEM simulates them one after another and joins the results. "
                  "Your ports are kept, each in the model of its chip.")
    text.setWordWrap(True)
    text.setStyleSheet("color: #6b7785;")
    box.addWidget(text)
    self.picker = BumpPicker()
    self.picker.setMinimumHeight(360)
    self.picker.toggled.connect(self.toggle)
    box.addWidget(self.picker, 1)
    self.picker.show_bumps(view, bumps, self.marked)

    def color (c, label):
      return f'<span style="color:{c}; font-size:15px;">■</span> {label}'

    legend = QLabel("&nbsp;&nbsp; ".join([color(SIGNAL, "signal bump"), color(sketch.PILLAR, "ground bump"),
                                          color(sketch.METAL, "interposer metal"), color(DIE_METAL, "die metal")])
                    + "&nbsp;&nbsp; Zoom: mouse wheel. Move: right mouse button.")
    legend.setWordWrap(True)
    legend.setStyleSheet("color: #6b7785;")
    box.addWidget(legend)
    self.count = QLabel()
    box.addWidget(self.count)
    if dropped:
      note = QLabel(f"{dropped} signal bump(s) of the last split are not in this model any more.")
      note.setStyleSheet("background: #fff6e0; padding: 4px;")
      box.addWidget(note)
    self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    self.buttons.button(QDialogButtonBox.Ok).setText("Split")
    self.buttons.accepted.connect(self.accept)
    self.buttons.rejected.connect(self.reject)
    box.addWidget(self.buttons)
    self._update()

  def toggle (self, index):
    self.marked ^= {index}
    self.picker.set_marked(self.marked)
    self._update()

  def _update (self):
    n, total = len(self.marked), len(self.bumps)

    def count (k, what):
      return f"{k} {what}" if k == 1 else f"{k} {what}s"

    self.count.setText(f"<b>{count(n, 'signal bump')}</b> {'becomes a port' if n == 1 else 'become ports'}, "
                       f"{count(total - n, 'ground bump')} {'stays' if total - n == 1 else 'stay'} copper."
                       if n else "Click at least one signal bump.")
    whole = sorted({b.die for b in self.bumps} - {self.bumps[i].die for i in self.marked})
    if n and whole:
      self.count.setText(self.count.text() + f" {', '.join(whole)} {'has' if len(whole) == 1 else 'have'} no signal "
                         "bump: not split, in the interposer's model.")
    self.buttons.button(QDialogButtonBox.Ok).setEnabled(n > 0)

  def points (self):
    """the centers of the signal bumps, in the order of the bumps"""
    return [list(self.bumps[i].center) for i in sorted(self.marked)]


class SplitDoneDialog (QDialog):
  """After the split: what to do next"""

  def __init__ (self, parent, result):
    """result: split.SplitResult"""
    super().__init__(parent)
    self.setWindowTitle("Split at the bumps")
    self.setMinimumWidth(460)
    box = QVBoxLayout(self)
    pieces = ", ".join(result.pieces)
    text = QLabel(f"<b>Next: simulate it in setupEM</b>"
                  f"<ol><li>setupEM opens the split model: its pieces ({escape(pieces)}) are in the list of models. "
                  "Their frequencies, mesh and solver settings are the same for all pieces.</li>"
                  "<li>Press <b>Start Simulation</b>. setupEM runs the pieces one after another and joins the "
                  "results.</li></ol>")
    text.setWordWrap(True)
    box.addWidget(text)
    folder, name = os.path.split(os.path.abspath(result.path))
    lines = [f"Your split model: {name} in {folder}, the pieces in {os.path.basename(result.folder)}"]
    lines += result.notes
    where = QLabel("<br>".join(escape(line) for line in lines))
    where.setWordWrap(True)
    where.setStyleSheet("color: #6b7785;")
    box.addWidget(where)
    buttons = QDialogButtonBox()
    buttons.addButton("Open in setupEM", QDialogButtonBox.AcceptRole).setDefault(True)
    buttons.addButton("Close", QDialogButtonBox.RejectRole)
    buttons.accepted.connect(self.accept)
    buttons.rejected.connect(self.reject)
    box.addWidget(buttons)
