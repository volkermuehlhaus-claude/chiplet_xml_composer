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

  def __init__ (self, parent, area, exports=0):
    """exports: the number of dies with a thermal export"""
    super().__init__(parent)
    self.setWindowTitle("Save layout and stackup")
    self.setMinimumWidth(440)
    box = QVBoxLayout(self)
    box.addWidget(QLabel("<b>Layout for</b>"))
    self.em = QRadioButton("EM simulation")
    self.thermal = QRadioButton("thermal simulation, with the heat sources of the dies")
    self.em.setChecked(True)
    self.thermal.setEnabled(exports > 0)
    self.thermal.setToolTip("The dies' heat sources come from their thermal exports of the KLayout plug-in: choose "
                            "them under Heat sources of each die" if not exports else
                            f"{exports} die(s) with a thermal export: their devices become heat sources, with their "
                            "names and powers")
    box.addWidget(self.em)
    box.addWidget(self.thermal)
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

  def __init__ (self, parent, path, report=None):
    """report: of a thermal save (layout.save_layout), else None"""
    super().__init__(parent)
    self.setWindowTitle("Saved")
    self.setMinimumWidth(460)
    box = QVBoxLayout(self)
    if report is not None:
      self._thermal(box, path, report)
      return
    text = QLabel("<b>Next: add the ports, in KLayout</b>"
                  "<ol><li>Press <b>EM Port</b>, and place a port at each end of your connection.</li>"
                  "<li>Press <b>Export for EM</b>. Then setupEM opens with your model, ready to simulate.</li></ol>")
    text.setWordWrap(True)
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
