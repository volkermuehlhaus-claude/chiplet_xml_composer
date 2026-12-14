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
# Draws the pictures of the GUI as a list of shapes, see Scene. No Qt in here.
#   assembly_scene()     cross section of the whole assembly, with example metal on the layers
#                        where the parts connect
#   connection_scene()   one connection between a die and the interposer, enlarged
# Nothing is to scale: the order of the layers is real, the heights are chosen to look good.

from bisect import bisect_left
from dataclasses import dataclass, field
from html import escape

from .assembly import AssemblyError, read_stack

SILICON, EPI, OXIDE, PASSIVE, UNDERFILL = "#c3d2e6", "#d3deed", "#e6f0f5", "#bfe3ea", "#f7e6ae"
METAL, PILLAR, SOLDER = "#f0a132", "#c8622f", "#b3bbc6"
LINE, TEXT, GREY, BLUE, WHITE = "#5a6b85", "#1f2933", "#6b7785", "#1f5fae", "#ffffff"
FONT = "Segoe UI, Helvetica, Arial, sans-serif"

# sizes in the picture of the assembly
DIE_W, DIE_GAP, MARGIN, OVERHANG, ADD_W = 240, 96, 30, 70, 100
PAD_W, BUMP_W, VIA_W = 40, 26, 14
PADS = (0.17, 0.5, 0.83)          # centers, as a fraction of the die's width


@dataclass
class Shape:
  kind: str                       # "box", "line" (through points) or "text" (at x, y, its baseline)
  x: float = 0
  y: float = 0
  w: float = 0
  h: float = 0
  fill: str = ""
  stroke: str = ""
  dash: bool = False
  width: float = 1
  radius: float = 0
  points: list = field(default_factory=list)
  text: str = ""
  size: float = 14
  anchor: str = "start"           # "start", "middle" or "end"
  bold: bool = False
  after: str = ""                 # text: more text behind it, not bold, in GREY (a part's technology)
  arrow: bool = False             # line: arrow heads at both ends
  part: str = ""                  # id of the part it belongs to
  tip: str = ""                   # what it is, for a tooltip
  net: str = ""                   # "signal": part of the example signal path


class Scene:
  def __init__ (self):
    self.width = self.height = 0
    self.shapes = []
    self.parts = {}               # part id -> (x, y, w, h): where to click
    self.add_button = None        # (x, y, w, h) of "add a die"

  def box (self, x, y, w, h, fill, stroke="", **more):
    self.shapes.append(Shape("box", x, y, w, h, fill, stroke, **more))

  def line (self, points, stroke=LINE, width=1.3, **more):
    self.shapes.append(Shape("line", points=list(points), stroke=stroke, width=width, **more))

  def text (self, x, y, text, size=14, color=TEXT, anchor="start", bold=False, **more):
    self.shapes.append(Shape("text", x, y, text=text, size=size, fill=color, anchor=anchor, bold=bold, **more))

  def to_svg (self):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width:g} {self.height:g}" '
           f'width="{self.width:g}" height="{self.height:g}">',
           f'<rect width="{self.width:g}" height="{self.height:g}" fill="#ffffff"/>']
    for s in self.shapes:
      dash = ' stroke-dasharray="6 4"' if s.dash else ""
      if s.kind == "box":
        out.append(f'<rect x="{s.x:g}" y="{s.y:g}" width="{s.w:g}" height="{s.h:g}" fill="{s.fill or "none"}"'
                   + (f' stroke="{s.stroke}" stroke-width="{s.width:g}"{dash}' if s.stroke else "")
                   + (f' rx="{s.radius:g}"' if s.radius else "") + "/>")
      elif s.kind == "line":
        out.append('<polyline points="' + " ".join(f"{x:g},{y:g}" for x, y in s.points)
                   + f'" fill="none" stroke="{s.stroke}" stroke-width="{s.width:g}"{dash}/>')
        for points in (arrow_heads(s) if s.arrow else []):
          out.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in points) + f'" fill="{s.stroke}"/>')
      else:
        out.append(f'<text x="{s.x:g}" y="{s.y:g}" font-family="{FONT}" font-size="{s.size:g}" fill="{s.fill}" '
                   f'text-anchor="{s.anchor}"' + (' font-weight="bold"' if s.bold else "") + f">{escape(s.text)}"
                   + (f'<tspan font-weight="normal" fill="{GREY}">{escape(s.after)}</tspan>' if s.after else "")
                   + "</text>")
    return "\n".join(out + ["</svg>"]) + "\n"


def arrow_heads (line, size=8):
  """The two triangles at the ends of a vertical line shape"""
  (x1, y1), (x2, y2) = line.points[0], line.points[-1]
  sign = 1 if y2 > y1 else -1
  return [[(x1, y1), (x1 - size / 2, y1 + sign * size), (x1 + size / 2, y1 + sign * size)],
          [(x2, y2), (x2 - size / 2, y2 - sign * size), (x2 + size / 2, y2 - sign * size)]]


# -------------------- what to draw of a stackup ---------------------------

def connection_chain (stack, side, metals=3):
  """The conductors a connection goes through, from the outside of a part to its inside.
  Args:
      stack (assembly.Stack): the part
      side (string): "top" or "bottom", the side where its metals are
      metals (int): at most this many metal layers
  Returns:
      list: metal, via, metal, via, ... empty if the part has no metal
  """
  planes = [m for m in stack.metals if m.is_metal]
  if not planes:
    return []
  if side == "top":
    current = max(planes, key=lambda m: m.zmax)
    outer, inner = (lambda m: m.zmax), (lambda m: m.zmin)
  else:
    current = min(planes, key=lambda m: m.zmin)
    outer, inner = (lambda m: m.zmin), (lambda m: m.zmax)
  chain = [current]
  while len(chain) < 2 * metals - 1:
    # the longest via: that is the one to the next routing metal, not the one to a MIM plate
    found = [(via.thickness, i, via, plane) for i, (via, plane) in enumerate(
        (via, plane) for via in stack.metals if via.is_via for plane in planes
        if plane not in chain and abs(outer(via) - inner(chain[-1])) < 0.01 and abs(inner(via) - outer(plane)) < 0.01)]
    if not found:
      break
    _, _, via, plane = max(found)
    chain += [via, plane]
  return chain


def _color (dielectric, materials):
  material = materials.get_by_name(dielectric.material)
  eps, sigma = (material.eps, material.sigma) if material is not None else (4, 0)
  if sigma > 0 or eps >= 9:
    return SILICON if dielectric.thickness >= 20 else EPI
  if eps < 1.05:
    return WHITE
  return PASSIVE if eps >= 5 else OXIDE


class _Heights:
  """Translates heights z of a part into heights in the picture, piece by piece."""

  def __init__ (self, stack, chain, pixels):
    """pixels(z1, z2, conductor): height in the picture of a slice, conductor is the index in
       chain of what is in it, or None"""
    zs = {d.zmin for d in stack.dielectrics} | {d.zmax for d in stack.dielectrics}
    zs |= {z for m in chain for z in (m.zmin, m.zmax)}
    self.z = []
    for z in sorted(zs):
      if not self.z or z - self.z[-1] > 1e-6:
        self.z.append(z)
    self.h = [0.0]
    for z1, z2 in zip(self.z, self.z[1:]):
      middle = (z1 + z2) / 2
      conductor = next((i for i, m in enumerate(chain) if m.zmin < middle < m.zmax), None)
      self.h.append(self.h[-1] + pixels(z1, z2, conductor))

  def __call__ (self, z):
    """height above the bottom of the part"""
    i = bisect_left(self.z, z - 1e-6)
    if i >= len(self.z):
      return self.h[-1]
    if i == 0 or abs(self.z[i] - z) < 1e-5:
      return self.h[i]
    share = (z - self.z[i - 1]) / (self.z[i] - self.z[i - 1])
    return self.h[i - 1] + share * (self.h[i] - self.h[i - 1])

  @property
  def total (self):
    return self.h[-1]


def _pixels (z1, z2, conductor):
  if conductor is not None:
    return 12 if conductor == 0 else 10 if conductor % 2 else 7
  t = z2 - z1
  return 58 if t >= 20 else 20 if t >= 5 else 12 if t >= 1 else 8 if t >= 0.05 else 1


class _Names:
  """Layer names and GDS numbers, in the combined stackup if there is one."""

  def __init__ (self, assembly, result):
    self.info = result.info if result else {}
    self.assembly = assembly

  def layer (self, part, metal):
    """(name, GDS layer) of a layer of part, as text"""
    for entry in self.info.get(part.id, {}).get("layers", []):
      if entry["source"] == metal.name:
        text = f"{entry['gds']}" + (f"/{entry['datatype']}" if entry["datatype"] is not None else "")
        return entry["name"], text
    # not combined yet: a die's layers will get other numbers
    return metal.name, str(metal.gds_layernum) + (" in its own layout" if part.kind == "die" else "")

  def bump (self, die, i, layer):
    bumps = self.info.get(die.id, {}).get("bumps", [])
    name = bumps[i]["name"] if i < len(bumps) else f"{die.id}_{layer['name']}"
    datatype = layer["gds_datatype"]
    return name, f"{layer['gds_layer']}" + (f"/{datatype}" if datatype is not None else "")


def _um (value):
  return f"{round(value, 2):g} µm"


def _stack_of (part):
  """The part's Stack, or None if it has no readable stackup"""
  if not part.stackup:
    return None
  try:
    return read_stack(part.stackup, part.variables, part.flipped)
  except AssemblyError:
    return None


def _bump_layers (assembly, die):
  """The parts of the die's bumps, without those of zero height"""
  layers = assembly.bumps().get(die.bump, []) if die.bump else []
  return layers if sum(layer["height"] for layer in layers) > 0 else []


def _bump_color (i, count):
  return SOLDER if count > 1 and i == count - 1 or count == 1 else PILLAR


# -------------------- the assembly ---------------------------

class _PartDrawing:
  """One part of the assembly, ready to be drawn with its bottom at a given y"""

  def __init__ (self, assembly, part, names):
    self.part, self.names = part, names
    self.stack = _stack_of(part)
    self.side = "top" if part.kind == "interposer" or not part.flipped else "bottom"
    self.pad = 0                  # how far its metal sticks out at the bottom
    self.chain, self.height = [], 100 if part.kind == "die" else 80
    if self.stack:
      self.chain = connection_chain(self.stack, self.side, 2 if part.kind == "interposer" else 3)
      self.scale = _Heights(self.stack, self.chain, _pixels)
      self.height = self.scale.total
      self.pad = self.scale(self.stack.dielectrics[0].zmin)
    self.bottom = 0

  def y (self, z):
    return self.bottom - self.scale(z)

  def draw_body (self, s, x, w):
    """the dielectrics"""
    part, top = self.part, self.bottom - self.height
    s.parts[part.id] = (x, top, w, self.height)
    if not self.stack:
      s.box(x, top, w, self.height, "#f7f9fb", GREY, dash=True, radius=6, part=part.id,
            tip=f"Drop the stackup file of {part.id} here, or click to choose it")
      y = top + self.height / 2 + (8 if part.kind == "interposer" else 0)
      if part.kind == "interposer":
        s.text(x + w / 2, y - 20, part.id, 15, TEXT, "middle", True, part=part.id, after=_technology(part))
      s.text(x + w / 2, y, "Drop the stackup file here", 14, GREY, "middle", part=part.id)
      s.text(x + w / 2, y + 20, "or click to choose it", 13, GREY, "middle", part=part.id)
      return
    for d in self.stack.dielectrics:
      y1, y2 = self.y(d.zmax), self.y(d.zmin)
      s.box(x, y1, w, y2 - y1, _color(d, self.stack.materials), LINE, part=part.id,
            tip=f"{part.id}: {d.name}, {_um(d.thickness)}")
    thick = max(self.stack.dielectrics, key=lambda d: d.thickness)
    if self.y(thick.zmin) - self.y(thick.zmax) >= 30:
      y = (self.y(thick.zmin) + self.y(thick.zmax)) / 2 + 5
      if part.kind == "interposer":
        s.text(x + w / 2, y - 9, part.id, 17, TEXT, "middle", True, part=part.id, after=_technology(part))
        y += 11
      s.text(x + w / 2, y, f"{thick.name}, {_um(thick.thickness)}", 13, GREY, "middle", part=part.id)

  def conductor (self, s, i, x1, x2, net=""):
    """a piece of conductor i of the chain"""
    metal = self.chain[i]
    y1, y2 = self.y(metal.zmax), self.y(metal.zmin)
    name, gds = self.names.layer(self.part, metal)
    s.box(x1, y1, x2 - x1, y2 - y1, METAL, part=self.part.id, net=net,
          tip=f"{name}\nGDS layer {gds}\n{_um(metal.thickness)} thick")


def _technology (part):
  """What follows a part's name in its title: its technology"""
  return f"  {part.technology}" if part.technology else ""


def assembly_scene (assembly, result=None, add_button=True):
  """The whole assembly.
  Args:
      assembly (assembly.Assembly)
      result (assembly.Result): what assembly.build() gave, for the names in the combined stackup
      add_button (bool): draw a place to add a die
  Returns:
      Scene
  """
  s = Scene()
  names = _Names(assembly, result)
  base = _PartDrawing(assembly, assembly.interposer, names)
  dies = [_PartDrawing(assembly, die, names) for die in assembly.dies]
  bumps = [_bump_layers(assembly, die) for die in assembly.dies]
  gaps = [min(78, 34 + 0.45 * sum(layer["height"] for layer in b)) if b else 0 for b in bumps]

  # where everything is
  x_ip = MARGIN
  places = [x_ip + OVERHANG + k * (DIE_W + DIE_GAP) for k in range(len(dies))]
  right = places[-1] + DIE_W + OVERHANG if dies else x_ip + OVERHANG
  if add_button:
    right += ADD_W + (0 if dies else OVERHANG + 60)
  w_ip = right - x_ip
  s.width = right + MARGIN
  y_ip = 64 + max([d.height + gap for d, gap in zip(dies, gaps)] + [120])
  base.bottom = y_ip + base.height
  for d, gap in zip(dies, gaps):
    d.bottom = y_ip - gap
    if base.stack:
      attach = assembly.attach_of(d.part)
      z = next(b.zmax for b in base.stack.dielectrics if b.name == attach)
      d.bottom = base.y(z) - gap
  s.height = base.bottom + 38

  base.draw_body(s, x_ip, w_ip)

  # bodies, bumps
  ports = []                # per die: where the lines on the interposer end (left, right)
  for d, x, layers, gap in zip(dies, places, bumps, gaps):
    die = d.part
    centers = [x + DIE_W * p for p in PADS]
    if layers:
      s.box(x, d.bottom - d.pad, DIE_W, gap + d.pad, UNDERFILL, LINE, part=die.id, tip=f"underfill of {die.id}")
    d.draw_body(s, x, DIE_W)
    bx, by, bw, bh = s.parts[die.id]
    s.parts[die.id] = (bx, by, bw, bh + gap)
    s.text(x + DIE_W / 2, by - 28, die.id, 17, TEXT, "middle", True, part=die.id, after=_technology(die))
    s.text(x + DIE_W / 2, by - 10, ("flip chip" if die.flipped else "face up")
           + (f", {die.bump}" if die.bump else ", no bumps"), 13, GREY, "middle", part=die.id)
    if die.flipped or layers:
      ports.append((centers[0], centers[-1]))
    else:
      ports.append((x - 34, x + DIE_W + 34))

  # example metal on the interposer: pads, and lines between the dies
  if base.stack and base.chain and dies:
    ends = [x_ip + 16] + [x for port in ports for x in port] + [places[-1] + DIE_W + OVERHANG - 16]
    for x1, x2 in zip(ends[::2], ends[1::2]):
      base.conductor(s, 0, x1 - (PAD_W / 2 if x1 != ends[0] else 0), x2 + (PAD_W / 2 if x2 != ends[-1] else 0), "signal")
    for d, x, layers in zip(dies, places, bumps):
      if not (d.part.flipped or layers):
        continue
      center = x + DIE_W * PADS[1]
      base.conductor(s, 0, center - PAD_W / 2, center + PAD_W / 2)
      if len(base.chain) >= 3:
        base.conductor(s, 1, center - VIA_W / 2, center + VIA_W / 2)
        base.conductor(s, 2, center - 45, center + 45)

  # example metal on the dies, and the bumps
  for d, x, layers in zip(dies, places, bumps):
    if not (d.stack and d.chain):
      continue
    die = d.part
    centers = [x + DIE_W * p for p in PADS]
    net = "signal" if die.flipped and layers else ""
    last = len(d.chain) - 1
    for center, pad_net in zip(centers, (net, "", net)):
      for i in range(last + 1):
        if pad_net == "" and center == centers[1] and i > 2:
          break
        w = VIA_W if i % 2 else PAD_W if i == 0 else 30
        if center == centers[1] and i == 2 and last >= 4:
          w = 70
        d.conductor(s, i, center - w / 2, center + w / 2, pad_net)
    w = PAD_W if last == 0 else 30
    d.conductor(s, last, centers[0] - w / 2, centers[-1] + w / 2, net)

    if layers and base.stack and base.chain:
      outer = d.chain[0]
      y1 = base.y(base.chain[0].zmax)
      y2 = d.y(outer.zmin) if die.flipped else d.bottom
      total = sum(layer["height"] for layer in layers)
      for center, pad_net in zip(centers, (net, "", net)):
        y = y1
        for i, layer in enumerate(layers):
          h = (y1 - y2) * layer["height"] / total
          name, gds = names.bump(die, i, layer)
          s.box(center - BUMP_W / 2, y - h, BUMP_W, h, _bump_color(i, len(layers)), part=die.id, net=pad_net,
                tip=f"{name}\nGDS layer {gds}\n{_um(layer['height'])} high")
          y -= h
    if not die.flipped and not layers:
      _bond_wires(s, d, x, centers, base)

  if add_button:
    x = (places[-1] + DIE_W + OVERHANG if dies else x_ip + OVERHANG) + (-30 if dies else 0)
    w = ADD_W if dies else 240
    s.add_button = (x, y_ip - 92, w, 76)
    s.box(*s.add_button, "#f7f9fb", BLUE, dash=True, radius=8, part="+", tip="Add a die")
    s.text(x + w / 2, y_ip - 55, "+", 28, BLUE, "middle", part="+")
    s.text(x + w / 2, y_ip - 32, "Add die", 13, BLUE, "middle", part="+")
  if any(shape.fill == METAL for shape in s.shapes):
    s.text(x_ip, base.bottom + 24, "Not to scale. The metal is an example, not your layout.", 13, GREY)
    if any(shape.dash and shape.kind == "line" for shape in s.shapes):
      s.text(x_ip, base.bottom + 43, "Bond wires (dashed) are not part of the model.", 13, GREY)
      s.height += 19
  return s


def _bond_wires (s, d, x, centers, base):
  """a face-up die: dashed wires, with the note that they are not simulated"""
  if not (base.stack and base.chain):
    return
  top, low = d.y(d.chain[0].zmax), base.y(base.chain[0].zmax)
  for center, port in ((centers[0], x - 34), (centers[-1], x + DIE_W + 34)):
    points = []
    for k in range(13):
      t = k / 12
      points.append((center + (port - center) * t, top + (low - top) * t ** 2.2 - 190 * t * (1 - t)))
    s.line(points, GREY, 1.6, dash=True, part=d.part.id, tip="bond wire: not part of the model")


# -------------------- one connection, enlarged ---------------------------

def connection_scene (assembly, die, result=None):
  """The connection between a die and the interposer.
  Returns:
      Scene, or None if a stackup is missing
  """
  base, stack = _stack_of(assembly.interposer), _stack_of(die)
  if base is None or stack is None:
    return None
  names = _Names(assembly, result)
  layers = _bump_layers(assembly, die)
  low_chain = connection_chain(base, "top", 1)
  chain = connection_chain(stack, "bottom" if die.flipped else "top", 1)
  if not low_chain or not chain:
    return None

  def pixels (z1, z2, conductor):
    t = z2 - z1
    return 20 if conductor == 0 else 46 if t >= 20 else 30 if t >= 5 else 18 if t >= 1 else 12 if t >= 0.05 else 1

  scale, low_scale = _Heights(stack, chain, pixels), _Heights(base, low_chain, pixels)
  s = Scene()
  x, w, top = 104, 190, 34
  gap = 120 if layers else 0
  bottom = top + scale.total                          # of the die
  attach = assembly.attach_of(die)
  z_attach = next(d.zmax for d in base.dielectrics if d.name == attach)
  low_bottom = bottom + gap + low_scale(z_attach)     # of the interposer
  y = lambda z: bottom - scale(z)
  low_y = lambda z: low_bottom - low_scale(z)
  center = x + w / 2
  labels = []                                         # (x, y, name, detail)

  s.text(x + w / 2, 20, f"{die.id} on {assembly.interposer.id}", 15, TEXT, "middle", True)
  for dielectrics, to_y, materials in ((base.dielectrics, low_y, base.materials),
                                       (stack.dielectrics, y, stack.materials)):
    for d in dielectrics:
      y1, y2 = to_y(d.zmax), to_y(d.zmin)
      s.box(x, y1, w, y2 - y1, _color(d, materials), LINE)
      if y2 - y1 >= 16:
        s.text(x + 8, (y1 + y2) / 2 + 4, d.name, 12, GREY)
  if layers:
    body = y(stack.dielectrics[0].zmin)               # higher if the metal sticks out
    s.box(x, body, w, bottom + gap - body, UNDERFILL, LINE)
    s.text(x + 8, bottom + gap / 2 + 4, "underfill", 12, GREY)

  def plate (to_y, metal, part):
    y1, y2 = to_y(metal.zmax), to_y(metal.zmin)
    s.box(center - 52, y1, 104, y2 - y1, METAL)
    name, gds = names.layer(part, metal)
    labels.append((center + 52, (y1 + y2) / 2, name, f"GDS layer {gds}"))

  metal, low_metal = chain[0], low_chain[0]
  plate(y, metal, die)
  if layers:
    y1, y2 = low_y(low_metal.zmax), y(metal.zmin) if die.flipped else bottom
    total = sum(layer["height"] for layer in layers)
    at = y1
    for i, layer in enumerate(layers):
      h = (y1 - y2) * layer["height"] / total
      s.box(center - 24, at - h, 48, h, _bump_color(i, len(layers)))
      name, gds = names.bump(die, i, layer)
      labels.append((center + 24, at - h / 2, name, f"GDS layer {gds}, {_um(layer['height'])}"))
      at -= h
    labels.append((x + w - 12, bottom + 12, f"{die.id}_bondline", "outline of the underfill:\n"
                   f"GDS layer {assembly.underfill_layer_of(die)}"))
    s.line([(82, bottom), (x, bottom)], GREY, 1, dash=True)
    s.line([(82, y1), (center - 52, y1)], GREY, 1, dash=True)
    s.line([(86, bottom), (86, y1)], TEXT, 1.3, arrow=True)
    s.text(78, (bottom + y1) / 2 - 2, "bump", 13, TEXT, "end")
    s.text(78, (bottom + y1) / 2 + 15, _um(total), 13, TEXT, "end", True)
  else:
    labels.append((x + w - 12, bottom - 6, stack.dielectrics[0].name, f"bottom of {die.id}"))
  plate(low_y, low_metal, assembly.interposer)
  labels.append((x + w - 12, low_y(z_attach) + 5, attach, f"{die.id} sits on this"))

  # the labels on the right, top to bottom, far enough apart
  labels.sort(key=lambda label: label[1])
  rows = [32 + 15 * label[3].count("\n") for label in labels]
  ys = [label[1] - 4 for label in labels]
  for i in range(1, len(ys)):
    ys[i] = max(ys[i], ys[i - 1] + rows[i - 1] + 8)
  over = ys[-1] + rows[-1] - (low_bottom + 8)
  if over > 0:                                        # no room at the bottom: move up
    ys[-1] -= over
    for i in range(len(ys) - 2, -1, -1):
      ys[i] = min(ys[i], ys[i + 1] - rows[i] - 8)
  shift = max(0, 24 - ys[0])
  for (tx, ty, name, detail), ly in zip(labels, ys):
    ly += shift
    s.line([(x + w + 34, ly - 4), (x + w + 20, ly - 4), (tx, ty)], BLUE, 1.2)
    s.box(tx - 3, ty - 3, 6, 6, BLUE, radius=3)
    s.text(x + w + 38, ly, name, 13, BLUE, bold=True)
    for k, row in enumerate(detail.split("\n")):
      s.text(x + w + 38, ly + 16 + 15 * k, row, 12, GREY)
  s.width, s.height = x + w + 220, max(low_bottom, ys[-1] + shift + rows[-1]) + 16
  return s
