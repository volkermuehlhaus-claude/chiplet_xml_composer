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
# The layout of an assembly, from the GDS files of its parts: a view from above that shows the
# connections, and one GDS file that fits the combined stackup. No Qt in here.
#
# Where the parts are comes from the .chiplet file. Its coordinates start at the lower left corner of
# the interposer's layout (coord_frame_contract.md of IHP's chiplet-system-spec). Everything here is in
# the coordinates of the interposer's own GDS file, in µm.

import contextlib
import copy
import io
import itertools
import math
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace

import gdstk
import numpy as np
from gds2palace import stackup_reader

from .assembly import AssemblyError, _cached, read_stack, save_stackup
from .sketch import connection_chain

BOARD_OUTLINE = (235, 0)      # prBoundary: where IHP's KiCad tools draw the outline of the interposer
REGION = (800, 0)             # klayout_em_export: a box on this layer is the area to export
PORT_LAYERS = range(201, 300)  # klayout_em_export: ports
MARGIN = 20                   # saved around the marked area: metal must cross its edge to be found there
VIA_MERGE = 2                 # µm, the default of gds_prepare_for_EM
TOP_CELL = "ASSEMBLY"
# in KLayout, on a black or a white background
INTERPOSER_COLOR, BUMP_COLOR = "#f0962a", "#c8622f"
DIE_COLORS = ("#4d9bf0", "#4cc26a", "#b57be0", "#d8b820")


@dataclass
class PartView:
  """A part, seen from above."""
  id: str
  kind: str
  outline: object              # corners, N x 2
  metal: str = ""              # name of the metal where it is connected
  polygons: list = field(default_factory=list)    # that metal, each N x 2


@dataclass
class Bump:
  outline: object              # N x 2
  die: str = ""                # the die it belongs to
  problem: str = ""            # why it connects nothing


@dataclass
class View:
  """The assembly from above."""
  parts: list = field(default_factory=list)        # the interposer first
  bumps: list = field(default_factory=list)
  notes: list = field(default_factory=list)        # what is wrong, for the user
  missing: list = field(default_factory=list)      # parts whose layout file was not found
  complete: bool = False                           # everything is there: the layout can be saved


# -------------------- the layout files ---------------------------

def _read (path, **options):
  try:
    return gdstk.read_gds(path, unit=1e-6, **options)
  except Exception as e:       # OSError, or RuntimeError for a file that is no GDS file
    raise AssemblyError(f"The layout {os.path.basename(path)} cannot be read: {e}")


def _cell (library, part):
  """The cell of a part: the one the assembly file names, else the largest top cell"""
  found = next((c for c in library.cells if c.name == part.cell), None)
  if found is None:
    cells = [c for c in library.top_level() if c.bounding_box() is not None]
    if not cells:
      raise AssemblyError(f"The layout {os.path.basename(part.layout)} is empty")

    def size (cell):
      (x1, y1), (x2, y2) = cell.bounding_box()
      return (x2 - x1) * (y2 - y1)

    found = max(cells, key=size)
  if found.bounding_box() is None:
    raise AssemblyError(f"The cell {found.name} of {os.path.basename(part.layout)} is empty")
  return found


def _rectangle (box):
  (x1, y1), (x2, y2) = box
  return np.array([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])


def _box (polygons):
  points = np.vstack(polygons)
  return points.min(axis=0), points.max(axis=0)


def _shapes (reference, layer):
  return [p.points for p in reference.get_polygons(layer=layer[0], datatype=layer[1])]


def _joined (polygons):
  """Polygons that touch as one: a round bump with many corners can be stored in two halves"""
  return gdstk.boolean(polygons, [], "or", precision=1e-4) if len(polygons) else []


class _Chip:
  """A part with its layout, at its place in the assembly"""

  def __init__ (self, part, corner=None):
    """corner: the lower left corner of the interposer's layout, for a die"""
    self.part = part
    self.library = _cached("gds", part.layout, None, lambda: _read(part.layout))
    self.cell = _cell(self.library, part)
    self.box = self.cell.bounding_box()
    self.corner = np.array(self.box[0])           # of the interposer
    self.origin, self.angle, self.mirror = (0.0, 0.0), 0.0, False
    if part.kind == "die":
      # a flip chip is mirrored left to right, then turned. gdstk mirrors up to down, then turns.
      self.mirror = part.flipped
      self.angle = math.radians(part.rotation) + (math.pi if part.flipped else 0)
      anchor = np.zeros(2) if part.anchor == "gds_origin" else (np.array(self.box[0]) + self.box[1]) / 2
      self.origin = tuple(np.array(corner) + part.position - self._turn(anchor))
    self.reference = self.place(self.cell)
    self.outline = self._find_outline()

  def _turn (self, points):
    points = np.atleast_2d(points) * ((1, -1) if self.mirror else (1, 1))
    c, s = math.cos(self.angle), math.sin(self.angle)
    turned = points @ np.array([(c, s), (-s, c)])
    return turned[0] if len(turned) == 1 else turned

  def place (self, cell):
    return gdstk.Reference(cell, self.origin, rotation=self.angle, x_reflection=self.mirror)

  def _find_outline (self):
    """The outline of the chip: what is drawn for it, else the box around everything"""
    stack = read_stack(self.part.stackup, self.part.variables)
    boundary = max(stack.dielectrics, key=lambda d: d.thickness).gdsboundary
    number = self.part.outline_layer if boundary is None else stackup_reader.split_layer_id(boundary)[0]
    layers = {key for key in _layers_of(self.cell) if key[0] == number}
    found = []
    for wanted in (layers, {BOARD_OUTLINE}):
      for layer, datatype in wanted:
        found += [p.points for p in self.cell.get_polygons(layer=layer, datatype=datatype)]
      if found:
        break
    return self._turn(_rectangle(_box(found) if found else self.box)) + self.origin

  def top_metal (self):
    """(name, (GDS layer, datatype)) of the metal at the outside, or None"""
    stack = read_stack(self.part.stackup, self.part.variables)
    chain = connection_chain(stack, "top")
    if not chain:
      return None
    layer, datatype = stackup_reader.split_layer_id(chain[0].layernum)
    return chain[0].name, (layer, datatype or 0)


def _layers_of (cell):
  """(layer, datatype) of every shape in a cell and its subcells"""
  found = set()
  for c in [cell] + cell.dependencies(True):
    found |= {(p.layer, p.datatype) for p in c.polygons}
    for path in c.paths:
      found |= set(zip(path.layers, path.datatypes))
  return found


def has_places (assembly):
  """True if the assembly file says where the dies are"""
  return any(die.position is not None for die in assembly.dies)


def _chips (assembly, notes, missing):
  """part id -> _Chip of all parts that can be placed"""
  chips = {}
  corner = None
  for part in assembly.parts:
    if not part.layout or not os.path.isfile(part.layout):
      missing.append(part.id)
      name = f" {os.path.basename(part.layout)}" if part.layout else ""
      notes.append(f"The layout file{name} of {part.id} was not found.")
      continue
    if part.kind == "die" and part.position is None:
      notes.append(f"{part.id} has no place on the interposer yet. Place it in KiCad and export again.")
      continue
    if part.kind == "die" and corner is None:
      continue
    try:
      chips[part.id] = _Chip(part, corner)
    except AssemblyError as e:
      notes.append(f"{e}.")
      missing.append(part.id)
      continue
    if part.kind == "interposer":
      corner = chips[part.id].corner
  return chips


# -------------------- the bumps ---------------------------

def _bump_layers (assembly, die):
  """(GDS layer, datatype) of each part of the die's bumps, from the interposer up"""
  layers = assembly.bumps().get(die.bump, [])
  if sum(layer["height"] for layer in layers) <= 0:
    return []
  return [(layer["gds_layer"], layer["gds_datatype"] or 0) for layer in layers]


def _find_bumps (assembly, chips):
  """The bumps of all dies, as drawn in the interposer's layout.
  Returns:
      list of Bump, list of notes
  """
  bumps, notes = [], []
  interposer = chips[assembly.interposer.id]
  users = {}                   # layer of a bump type -> dies that use it
  for die in assembly.dies:
    layers = _bump_layers(assembly, die)
    if die.id in chips and layers:
      users.setdefault(layers[0], []).append(chips[die.id])
  metals = {}                  # part id -> name and shapes of the metal where it is connected
  for part_id, chip in chips.items():
    metal = chip.top_metal()
    metals[part_id] = (metal[0], _shapes(chip.reference, metal[1])) if metal else ("", [])
  for layer, dies in users.items():
    drawn = [Bump(p.points) for p in _joined(_shapes(interposer.reference, layer))]
    centers = [tuple((b.outline.min(axis=0) + b.outline.max(axis=0)) / 2) for b in drawn]
    for chip in dies:
      inside = gdstk.inside(centers, [gdstk.Polygon(chip.outline)]) if centers else ()
      mine = [i for i, hit in enumerate(inside) if hit and not drawn[i].die]
      if not mine:
        notes.append(f"{chip.part.id} has no bumps on GDS layer {layer[0]}/{layer[1]} of the interposer layout.")
      for i in mine:
        drawn[i].die = chip.part.id
      for part_id in (chip.part.id, assembly.interposer.id):
        name, shapes = metals[part_id]
        points = [centers[i] for i in mine]
        hits = gdstk.inside(points, [gdstk.Polygon(s) for s in shapes]) if points and shapes else [False] * len(points)
        missed = [i for i, hit in zip(mine, hits) if not hit]
        for i in missed:
          drawn[i].problem = drawn[i].problem or f"No {name} of {part_id} here"
        if missed:
          notes.append(f"{_count(len(missed), 'bump')} of {chip.part.id} {'misses' if len(missed) == 1 else 'miss'} "
                       f"the metal {name} of {part_id}.")
    placed = all(die.id in chips for die in assembly.dies if layer in _bump_layers(assembly, die))
    lost = [b for b in drawn if not b.die and placed]
    for b in lost:
      b.problem = "Under no die that uses this bump type"
    if lost:
      notes.append(f"{_count(len(lost), 'bump')} on GDS layer {layer[0]}/{layer[1]} "
                   f"{'is' if len(lost) == 1 else 'are'} under no die that uses this bump type.")
    bumps += drawn
  return bumps, notes


def _count (n, what):
  return f"{n} {what}" if n == 1 else f"{n} {what}s"


def _check_places (assembly, chips):
  notes = []
  dies = [chips[d.id] for d in assembly.dies if d.id in chips]
  for i, a in enumerate(dies):
    for b in dies[i + 1:]:
      common = gdstk.boolean(gdstk.Polygon(a.outline), gdstk.Polygon(b.outline), "and")
      if sum(p.area() for p in common) > 1e-3:
        notes.append(f"{a.part.id} and {b.part.id} overlap.")
    (x1, y1), (x2, y2) = _box([chips[assembly.interposer.id].outline])
    (u1, v1), (u2, v2) = _box([a.outline])
    if u1 < x1 - 1e-3 or v1 < y1 - 1e-3 or u2 > x2 + 1e-3 or v2 > y2 + 1e-3:
      notes.append(f"{a.part.id} reaches over the edge of the interposer.")
  return notes


def view (assembly):
  """The assembly from above: outlines, bumps, and the metal that the bumps land on. The stackups
     must be there (Assembly.build() had no errors).
  Returns:
      View
  """
  result = View()
  chips = _chips(assembly, result.notes, result.missing)
  if assembly.interposer.id not in chips:
    return result
  for part in assembly.parts:
    chip = chips.get(part.id)
    if chip:
      metal = chip.top_metal()
      result.parts.append(PartView(part.id, part.kind, chip.outline, metal[0] if metal else "",
                                   _shapes(chip.reference, metal[1]) if metal else []))
  result.bumps, notes = _find_bumps(assembly, chips)
  result.notes += notes + _check_places(assembly, chips)
  result.complete = len(chips) == len(assembly.parts)
  return result


# -------------------- the layout for the simulation ---------------------------

def _layer_map (part_id, result):
  """The GDS layers of a part's own layout that the combined stackup uses.
  Returns:
      dict: (layer, datatype) -> (layer, datatype) in the assembly
      dict: layer of a chip outline in the assembly -> its datatype
  """
  info, root = result.info[part_id], result.tree.getroot()
  offset = info["gds_offset"]
  derived = {entry["gds"] for entry in info["derived"]}
  layers = {}
  for layer in info["layers"]:
    if layer["gds"] not in derived:
      datatype = layer["datatype"] or 0
      layers[layer["source_gds"], datatype] = (layer["gds"], datatype)
  names = {entry["name"] for entry in info["derived"]}
  for element in root.iter("DerivedLayer"):
    if element.get("Name") in names:
      for operand in element.iter("Operand"):
        number, datatype = int(operand.get("Layer")), int(operand.get("Datatype") or 0)
        if number not in derived:
          layers[number - offset, datatype] = (number, datatype)

  # A dielectric with an outline. That of the substrate is the outline of the chip. Others, like a thicker
  # oxide in some places, are drawn in the chip's layout.
  mine = {d["name"] for d in info["dielectrics"]}
  bounds = {}
  for element in root.iter("Dielectric"):
    if element.get("Name") in mine and element.get("Boundary"):
      bounds[element.get("Name")] = (int(element.get("Boundary")), int(element.get("BoundaryDatatype") or 0))
  thickness = {d.name: d.thickness for d in result.dielectrics.dielectrics if d.name in bounds}
  chip = {number for _, number in info["outlines"]}
  outlines = {}
  if thickness:
    outlines = dict([bounds[max(thickness, key=thickness.get)]])
  for number, datatype in set(bounds.values()):
    if number in chip and number not in outlines:
      layers[number - offset, datatype] = (number, datatype)
  # the outline is drawn anew, as one shape
  return {k: v for k, v in layers.items() if v[0] not in outlines}, outlines


def _safe (name):
  return re.sub(r"[^A-Za-z0-9_$]", "_", name)


def _all_chips (assembly):
  """part id -> _Chip. An error if a part is missing."""
  notes = []
  chips = _chips(assembly, notes, [])
  if len(chips) != len(assembly.parts):
    raise AssemblyError(" ".join(notes) or "The assembly has no layout")
  return chips


def build_layout (assembly, result, chips):
  """The layout of the assembly, with its GDS layers as in the combined stackup.
  Args:
      assembly (Assembly)
      result (Result): of assembly.build(), without errors
      chips (dict): the parts to build it from, as from _all_chips()
  Returns:
      gdstk.Library, gdstk.Cell: the library and its top cell
  """
  library = gdstk.Library(unit=1e-6, precision=1e-9)
  top = library.new_cell(TOP_CELL)
  for part_id, chip in chips.items():
    part = chip.part
    layers, outlines = _layer_map(part.id, result)
    if part.kind == "interposer":
      # all bumps are drawn here. Everything goes to datatype 0: that is what the simulation tools read.
      drawn = _layers_of(chip.cell)
      for die in assembly.dies:
        for layer, datatype in _bump_layers(assembly, die) if die.id in chips else []:
          for key in ((layer, datatype), (layer, 0)):
            if key in drawn:
              layers[key] = (layer, 0)
              break
    own = _read(part.layout, filter=set(layers) or {(-1, -1)})    # a new copy: it is changed here
    cell = next(c for c in own.cells if c.name == chip.cell.name)
    cells = [cell] + cell.dependencies(True)
    for c in cells:
      c.remap(layers)
      if c.labels:
        c.remove(*c.labels)
      c.name = _safe(f"{part.id}_{c.name}")
    library.add(*cells)
    top.add(chip.place(cell))
    for number, datatype in outlines.items():
      top.add(gdstk.Polygon(chip.outline, layer=number, datatype=datatype))
    underfill = result.info[part.id]["underfill_layer"]
    if underfill is not None:
      top.add(gdstk.Polygon(chip.outline, layer=underfill))
  return library, top


def _flat (top, area=None, bumps=(), metals=()):
  """Everything in a cell, or everything inside area, without subcells.
  Args:
      area (tuple): x1, y1, x2, y2, or None
      bumps, metals (set): layer numbers where round shapes become octagons
  """
  if bumps or metals:
    from gds_geometry_utils import is_circle_like, simplify_round_polygon_to_octagon
  new = gdstk.Cell(top.name)
  for layer, datatype in sorted(_layers_of(top)):
    shapes = top.get_polygons(layer=layer, datatype=datatype)
    if layer in bumps:
      shapes = [gdstk.Polygon(p.points, layer, datatype) for p in _joined(shapes)]
    if layer in bumps or layer in metals:
      shapes = [gdstk.Polygon(np.round(simplify_round_polygon_to_octagon(p.points), 3), layer, datatype)
                if is_circle_like(p.points) else p for p in shapes]
    if area:
      x1, y1, x2, y2 = area
      inside, across = [], []
      for p in shapes:
        (u1, v1), (u2, v2) = p.bounding_box()
        if u1 >= x1 and v1 >= y1 and u2 <= x2 and v2 <= y2:
          inside.append(p)
        elif u1 < x2 and v1 < y2 and u2 > x1 and v2 > y1:
          across.append(p)
      window = gdstk.rectangle((x1, y1), (x2, y2))
      shapes = inside + (gdstk.boolean(across, window, "and", layer=layer, datatype=datatype) if across else [])
    if shapes:
      new.add(*shapes)
  return new


def _simplified (top, result, area=None):
  """Like _flat(), with simpler shapes, made by gds_prepare_for_EM"""
  try:
    from gds_simplify_for_em import layers_from_stackup, run_simplify
  except ImportError:
    raise AssemblyError("Simplifying the layout needs gds_prepare_for_EM: pip install gds_prepare_for_EM")
  metals, vias = layers_from_stackup(result.metals)
  new = _flat(top, area, {bump["gds"] for part in result.info.values() for bump in part["bumps"]},
              {m if isinstance(m, int) else m[0] for m in metals})
  with tempfile.TemporaryDirectory() as folder:
    before, after = os.path.join(folder, "before.gds"), os.path.join(folder, "after.gds")
    library = gdstk.Library(unit=1e-6, precision=1e-9)
    library.add(new)
    library.write_gds(before, max_points=8190)
    try:
      with contextlib.redirect_stdout(io.StringIO()):
        run_simplify(before, metals, after, do_cutouts=True, fill_ground_holes=True,
                     via_layers=vias, via_merge_size=VIA_MERGE)
    except Exception as e:     # it has no errors of its own
      raise AssemblyError(f"The layout cannot be simplified: {e}. Save it without simplifying.")
    done = _read(after)
  return next(c for c in done.cells if c.name == top.name)


def _reaches (polygon, area):
  """True if the polygon is at least partly inside area"""
  window = gdstk.rectangle(area[:2], area[2:])
  return bool(gdstk.boolean(gdstk.Polygon(polygon), window, "and"))


def stackup_for (result, parts):
  """The combined stackup with only some of its parts.

  A die that is not in the layout must not be in the stackup: gds2palace makes a dielectric whose outline
  is not in the layout as large as the whole model.
  Args:
      result (Result)
      parts (collection): ids of the parts to keep. Their names and GDS layers stay as they are.
  Returns:
      xml.etree.ElementTree.ElementTree
  """
  tree = copy.deepcopy(result.tree)
  dielectrics, layers = set(), set()
  for part_id, info in result.info.items():
    if part_id not in parts:
      dielectrics |= {d["name"] for d in info["dielectrics"]} | {info["bondline"]}
      for kind in ("layers", "bumps", "derived"):
        layers |= {entry["name"] for entry in info[kind]}
  for tag, names in (("Dielectrics", dielectrics), ("Layers", layers), ("DerivedLayers", layers)):
    for group in list(tree.getroot().iter(tag)):
      for element in list(group):
        if element.get("Name") in names:
          group.remove(element)
  ET.indent(tree, space="  ")
  return tree


def layers_path (path):
  """The file with the names and colors of the layers of a layout file, for KLayout"""
  return os.path.splitext(path)[0] + ".lyp"


def has_ports (path):
  """True if ports were added to a layout file since it was saved here"""
  try:
    ours = {node.text.split("@")[0] for node in ET.parse(layers_path(path)).iter("source")}
  except (OSError, ET.ParseError):
    ours = set()
  try:
    drawn = gdstk.gds_info(path)["layers_and_datatypes"]
  except (OSError, RuntimeError):
    return False
  return any(layer in PORT_LAYERS and f"{layer}/{datatype}" not in ours for layer, datatype in drawn)


def exported_model (path):
  """The setupEM file that klayout_em_export made from a layout file, with the ports. "" if there is none, or if
  it is older than the layout's stackup."""
  model = os.path.splitext(path)[0] + "_em.simcfg"
  try:
    return model if os.path.getmtime(model) >= os.path.getmtime(stackup_path(path)) else ""
  except OSError:
    return ""


def _save_layer_names (assembly, result, chips, used, path):
  """Write a layer properties file for KLayout: a group for each part, with the names of the combined stackup.
  Only the metals that are connected, the bumps, and the marked area are visible: there, ports are placed. The
  port tool of klayout_em_export takes only the visible layers.
  Args:
      chips (dict): part id -> _Chip, the parts in the layout
      used (set): (layer, datatype) that are in the layout
  """
  materials = {m.name: m.color for m in result.materials.materials}
  material_of = {m.name: m.material for m in result.metals.metals}
  groups = [("marked area", [(REGION, "marked area (EM region)", "#ff4040", "I1", True)])]
  bumps, die_colors = {}, itertools.cycle(DIE_COLORS)
  for part_id, chip in chips.items():
    info, kind = result.info[part_id], chip.part.kind
    metal_color = INTERPOSER_COLOR if kind == "interposer" else next(die_colors)
    layers, _ = _layer_map(part_id, result)
    top_metal = chip.top_metal()
    connected = layers.get(top_metal[1]) if top_metal else None
    names = {(entry["gds"], entry["datatype"] or 0): entry["name"] for entry in info["layers"]}
    derived = {entry["gds"] for entry in info["derived"]} | {b["model_gds"] for b in info["bumps"]}
    entries = []
    for key, name in names.items():
      if key[0] not in derived:
        shown = key == connected
        color = metal_color if shown else "#" + (materials.get(material_of.get(name)) or "909090").lstrip("#")
        entries.append((key, f"{name}  ({part_id})", color,
                        ("I9" if kind == "interposer" else "I5") if shown else "I3", shown))
    for source, key in layers.items():           # drawn layers that others are made from, like those of the resistors
      if key not in names:
        entries.append((key, f"layer {source[0]}  ({part_id})", "#909090", "I3", False))
    for number, datatype in _layer_map(part_id, result)[1].items():
      entries.append(((number, datatype), f"outline  ({part_id})", "#909090", "I1", False))
    if info["underfill_layer"] is not None:
      entries.append(((info["underfill_layer"], 0), f"outline of the underfill  ({part_id})", "#b09020", "I1", False))
    entries.sort(key=lambda entry: not entry[4])
    groups.append((part_id, entries))
    for i, bump in enumerate(info["bumps"]):
      name = bump["name"][len(part_id) + 1:] if bump["name"].startswith(part_id + "_") else bump["name"]
      bumps.setdefault((bump["gds"], 0), (f"{name}  (bumps)", i == 0))
  groups.append(("bumps", [(key, name, BUMP_COLOR, "I1", shown) for key, (name, shown) in bumps.items()]))

  root = ET.Element("layer-properties")
  # klayout_em_export loads a layer file with this mark when the layout is opened
  root.append(ET.Comment(" made by chiplet_xml_composer "))

  def properties (parent, tag, name, source, color="", pattern="", visible=True):
    element = ET.SubElement(parent, tag)
    for key, value in (("frame-color", color), ("fill-color", color), ("frame-brightness", "0"),
                       ("fill-brightness", "0"), ("dither-pattern", pattern), ("valid", "true"),
                       ("visible", str(visible).lower()), ("transparent", "false"), ("width", "2" if visible else "1"),
                       ("marked", "false"), ("animation", "0"), ("name", name), ("source", source)):
      ET.SubElement(element, key).text = value
    return element

  for name, entries in groups:
    entries = [entry for entry in entries if entry[0] in used]
    if entries:
      group = properties(root, "properties", name, "*/*@*")
      ET.SubElement(group, "expanded").text = "true"
      for (layer, datatype), text, color, pattern, visible in entries:
        properties(group, "group-members", text, f"{layer}/{datatype}@1", color, pattern, visible)
  ET.indent(root, space="  ")
  ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def stackup_path (path):
  """The file of the stackup that belongs to a layout file"""
  return os.path.splitext(path)[0] + ".xml"


def save_layout (assembly, result, path, area=None, simplify=True):
  """Write the layout of the assembly, and next to it the stackup that belongs to it, see stackup_path(), and
  the names of its layers for KLayout, see layers_path().
  Args:
      assembly (Assembly)
      result (Result): of assembly.build(), without errors
      path (string): the GDS file
      area (tuple): x1, y1, x2, y2 in µm: only this part and a small margin, with the dies that are in it.
        None: everything.
      simplify (bool): make the shapes simpler for the simulation
  """
  for part in assembly.parts:
    for mine, new in ((part.layout, path), (part.stackup, stackup_path(path))):
      if mine and os.path.isfile(new) and os.path.isfile(mine) and os.path.samefile(new, mine):
        raise AssemblyError(f"{os.path.basename(new)} is a file of {part.id}. Use another name.")
  chips = _all_chips(assembly)
  window = (area[0] - MARGIN, area[1] - MARGIN, area[2] + MARGIN, area[3] + MARGIN) if area else None
  if area:
    chips = {part_id: chip for part_id, chip in chips.items()
             if chip.part.kind == "interposer" or _reaches(chip.outline, window)}
    if not _reaches(chips[assembly.interposer.id].outline, window):
      raise AssemblyError("The marked area is beside the interposer.")
  library, top = build_layout(assembly, result, chips)
  flat = _simplified(top, result, window) if simplify else _flat(top, window) if area else None
  if flat is not None:
    library = gdstk.Library(unit=1e-6, precision=1e-9)
    if area:
      flat.add(gdstk.rectangle(area[:2], area[2:], layer=REGION[0], datatype=REGION[1]))
    library.add(flat)
  try:
    library.write_gds(path, max_points=8190)
  except (OSError, RuntimeError) as e:
    raise AssemblyError(f"{path} cannot be written: {e}")
  save_stackup(replace(result, tree=stackup_for(result, chips)), stackup_path(path))
  _save_layer_names(assembly, result, chips, _layers_of(top if flat is None else flat), layers_path(path))
