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
# Shows a picture made by sketch.py, with clicks, tooltips and dropped files.

import os

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from .. import sketch

ADD = "+"                   # the "part" of the place to add a die
_METALS = {sketch.METAL, sketch.PILLAR, sketch.SOLDER}


class SceneView (QWidget):
  partClicked = Signal(str)              # part id
  addClicked = Signal()
  fileDropped = Signal(str, str)         # part id, "+" or "", path
  deletePressed = Signal()
  menuWanted = Signal(str, object)       # part id or "", position on the screen

  def __init__ (self, interactive=True):
    super().__init__()
    self.interactive = interactive
    self.scene = None
    self.selected = ""
    self.message = ""                    # shown if there is no scene
    self._net = ""                       # under the mouse: show what it connects
    self._drop = None                    # part a file is dragged over
    self.setMouseTracking(interactive)
    self.setAcceptDrops(interactive)
    self.setFocusPolicy(Qt.StrongFocus if interactive else Qt.NoFocus)
    self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

  def show_scene (self, scene, selected="", message=""):
    self.scene, self.selected, self.message = scene, selected, message
    self.update()

  # -------------------- where things are ---------------------------

  def _placement (self):
    """scale and offset of the scene in this widget"""
    scale = min(self.width() / self.scene.width, self.height() / self.scene.height, 1.4)
    return (scale, (self.width() - scale * self.scene.width) / 2,
            (self.height() - scale * self.scene.height) / 2)

  def to_scene (self, pos):
    scale, dx, dy = self._placement()
    return (pos.x() - dx) / scale, (pos.y() - dy) / scale

  def from_scene (self, x, y):
    scale, dx, dy = self._placement()
    return QPointF(dx + x * scale, dy + y * scale)

  def _inside (self, rect, x, y):
    return rect[0] <= x <= rect[0] + rect[2] and rect[1] <= y <= rect[1] + rect[3]

  def part_at (self, pos):
    """id of the part at a position of this widget, "+" for the place to add a die, or "" """
    if self.scene is None:
      return ""
    x, y = self.to_scene(pos)
    if self.scene.add_button and self._inside(self.scene.add_button, x, y):
      return ADD
    # the dies after the interposer: they are on top
    return next((part for part, rect in reversed(self.scene.parts.items()) if self._inside(rect, x, y)), "")

  def shape_at (self, pos):
    """the topmost box with a tooltip there"""
    if self.scene is None:
      return None
    x, y = self.to_scene(pos)
    return next((s for s in reversed(self.scene.shapes)
                 if s.kind == "box" and s.tip and self._inside((s.x, s.y, s.w, s.h), x, y)), None)

  # -------------------- painting ---------------------------

  def paintEvent (self, event):
    painter = QPainter(self)
    painter.fillRect(self.rect(), QColor("white"))
    painter.setRenderHint(QPainter.Antialiasing)
    if self.scene is None:
      painter.setPen(QColor(sketch.GREY))
      painter.drawText(self.rect().adjusted(16, 16, -16, -16), Qt.AlignCenter | Qt.TextWordWrap, self.message)
      return
    scale, dx, dy = self._placement()
    painter.translate(dx, dy)
    painter.scale(scale, scale)
    for shape in self.scene.shapes:
      dimmed = self._net and shape.fill in _METALS and shape.net != self._net
      painter.setOpacity(0.25 if dimmed else 1)
      self._paint_shape(painter, shape)
    painter.setOpacity(1)
    part = self._drop if self._drop is not None else self.selected
    rect = self.scene.add_button if part == ADD else self.scene.parts.get(part)
    if rect:
      painter.setBrush(Qt.NoBrush)
      painter.setPen(QPen(QColor(sketch.BLUE), 3))
      painter.drawRoundedRect(QRectF(*rect).adjusted(-3, -3, 3, 3), 4, 4)

  def _paint_shape (self, painter, s):
    pen = QPen(Qt.NoPen)
    if s.stroke:
      pen = QPen(QColor(s.stroke), s.width)
      if s.dash:
        pen.setDashPattern([6 / s.width, 4 / s.width])
    painter.setPen(pen)
    painter.setBrush(QColor(s.fill) if s.fill and s.kind == "box" else Qt.NoBrush)
    if s.kind == "box":
      rect = QRectF(s.x, s.y, s.w, s.h)
      if s.radius:
        painter.drawRoundedRect(rect, s.radius, s.radius)
      else:
        painter.drawRect(rect)
    elif s.kind == "line":
      painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in s.points]))
      if s.arrow:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(s.stroke))
        for points in sketch.arrow_heads(s):
          painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    else:
      font = QFont("Segoe UI")
      font.setStyleHint(QFont.SansSerif)
      font.setPixelSize(round(s.size))
      font.setBold(s.bold)
      painter.setFont(font)
      painter.setPen(QColor(s.fill))
      width = QFontMetricsF(font).horizontalAdvance(s.text)
      after = QFont(font)
      after.setBold(False)
      more = QFontMetricsF(after).horizontalAdvance(s.after) if s.after else 0
      x = s.x - {"start": 0, "middle": (width + more) / 2, "end": width + more}[s.anchor]
      painter.drawText(QPointF(x, s.y), s.text)
      if s.after:
        painter.setFont(after)
        painter.setPen(QColor(sketch.GREY))
        painter.drawText(QPointF(x + width, s.y), s.after)

  # -------------------- mouse ---------------------------

  def mouseMoveEvent (self, event):
    shape = self.shape_at(event.position())
    net = shape.net if shape else ""
    if net != self._net:
      self._net = net
      self.update()
    self.setCursor(Qt.PointingHandCursor if self.part_at(event.position()) else Qt.ArrowCursor)
    if shape:
      QToolTip.showText(event.globalPosition().toPoint(), shape.tip, self)
    else:
      QToolTip.hideText()

  def leaveEvent (self, event):
    self._net = ""
    self.update()

  def mousePressEvent (self, event):
    if not self.interactive or event.button() != Qt.LeftButton:
      return
    part = self.part_at(event.position())
    if part == ADD:
      self.addClicked.emit()
    elif part:
      self.partClicked.emit(part)

  def contextMenuEvent (self, event):
    if self.interactive:
      part = self.part_at(QPointF(event.pos()))
      self.menuWanted.emit("" if part == ADD else part, event.globalPos())

  def keyPressEvent (self, event):
    if event.key() == Qt.Key_Delete:
      self.deletePressed.emit()
    else:
      super().keyPressEvent(event)

  # -------------------- dropped files ---------------------------

  def _file (self, event):
    """the file that is dragged, if it can be used here"""
    for url in event.mimeData().urls():
      path = url.toLocalFile()
      if os.path.splitext(path)[1].lower() in (".xml", ".chiplet"):
        return path
    return ""

  def dragEnterEvent (self, event):
    self._drag(event, event.position())

  def dragMoveEvent (self, event):
    self._drag(event, event.position())

  def _drag (self, event, pos):
    path = self._file(event)
    self._drop = self.part_at(pos) if path.lower().endswith(".xml") else None
    self.update()
    if path:
      event.acceptProposedAction()

  def dragLeaveEvent (self, event):
    self._drop = None
    self.update()

  def dropEvent (self, event):
    path, part = self._file(event), self.part_at(event.position())
    self._drop = None
    self.update()
    if path:
      event.acceptProposedAction()
      self.fileDropped.emit(part, path)
