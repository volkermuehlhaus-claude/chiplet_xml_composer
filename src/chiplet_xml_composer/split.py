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
# An assembly's EM model split at the bumps: one model for the interposer, one for each die above it, simulated one
# after another and joined at the signal bumps. No Qt in here.
#
# The split starts from the model that klayout_em_export exported from the saved layout (<layout>_em.gds, its
# stackup, <layout>_em.simcfg with the probe ports). Each die's bumps are cut at half their height, by a PEC plane
# over the die's outline (CUT_<die>): the ground bumps stay copper up to it, each signal bump becomes a tube port
# from the chip's metal to the plane (gds2palace builds a square via port as four walls), the same port in both
# models. The method and its check against the whole assembly: gds2palace's more_examples/chiplet_split_at_pillars.
#
# What is written: <layout>_split.simcfg, a setupEM pieces set of kind "stacked" (setupEM's piece_set.py and
# join_pieces.py read it: one Start Simulation runs all pieces and joins them), and its pieces in
# <layout>_split_pieces/: <piece>.gds, <piece>.xml, <piece>.simcfg. The whole assembly stays the exported model.

import copy
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import gdstk
import numpy as np
from gds2palace import stackup_reader

from .assembly import AssemblyError, read_stack
from .em import write_gds
from .sketch import connection_chain

SET_SUFFIX = "_split"
EXPORT_SUFFIX = "_em"             # klayout_em_export: <layout>_em.gds and .simcfg
PORT_PROPERTY = 200               # klayout_em_export: the port's settings on its shape
FIRST_PORT_LAYER = 201
TUBE_SIZE = 0.7                   # side of a tube port / the smaller width of the bump or the metal it lands on
REGION = (800, 0)
TOL = 1e-4


@dataclass
class ModelBump:
  """A bump of the exported model, seen from above."""
  die: str
  center: tuple                   # x, y in µm
  width: float                    # the smaller side of the first bump layer's shape
  outline: object                 # N x 2, of that shape


@dataclass
class SplitResult:
  path: str                       # the set's .simcfg
  folder: str                     # the pieces' folder
  pieces: list                    # names, the interposer first
  ports: dict                     # piece -> number of ports
  notes: list = field(default_factory=list)


def files (layout):
  """The set file and the pieces folder of a saved layout (its GDS file)"""
  base = os.path.splitext(layout)[0]
  return base + SET_SUFFIX + ".simcfg", base + SET_SUFFIX + "_pieces"


def _load (path):
  try:
    with open(path, encoding="utf-8") as f:
      return json.load(f)
  except (OSError, ValueError) as e:
    raise AssemblyError(f"{os.path.basename(path)} cannot be read: {e}")


def _beside (base, path):
  return path if not path or os.path.isabs(path) else os.path.normpath(os.path.join(base, path))


def _exported (simcfg):
  """(settings file data, GDS path, stackup path) of the exported model"""
  data = _load(simcfg)
  values = data.get("saved_values", {})
  base = os.path.dirname(os.path.abspath(simcfg))
  gds, xml = _beside(base, values.get("GdsFile")), _beside(base, values.get("SubstrateFile"))
  for what, path in (("layout", gds), ("stackup", xml)):
    if not path or not os.path.isfile(path):
      raise AssemblyError(f"The {what} of {os.path.basename(simcfg)} was not found: {path or 'none given'}")
  return data, gds, xml


def _cell (gds, name):
  library = gdstk.read_gds(gds, unit=1e-6)
  cell = next((c for c in library.cells if c.name == name), None) or library.top_level()[0]
  flat = cell.copy(cell.name)
  flat.flatten()
  return flat


def _center (points):
  return tuple(float(v) for v in (points.min(axis=0) + points.max(axis=0)) / 2)


def _inside (point, points):
  return bool(gdstk.inside([point], [gdstk.Polygon(points)])[0])


def _outlines (cell, info):
  """die id -> its underfill outlines (lists of points), in the exported layout"""
  out = {}
  for part_id, part in info.items():
    if part["type"] == "die" and part["underfill_layer"] is not None and part["bumps"]:
      out[part_id] = [p.points for p in cell.polygons if p.layer == part["underfill_layer"]]
  return out


def model_bumps (result, exported_simcfg):
  """The bumps of the exported model, by die: what can be marked as a signal bump.
  Returns:
      list of ModelBump
  """
  data, gds, _ = _exported(exported_simcfg)
  cell = _cell(gds, data.get("saved_values", {}).get("cellname"))
  return _bumps(cell, result.info)


def _bumps (cell, info):
  bumps = []
  for die, outlines in _outlines(cell, info).items():
    first = info[die]["bumps"][0]["gds"]
    # touching shapes as one: gdstk stores a round bump with many corners in two halves
    drawn = [p for p in cell.polygons if p.layer == first]
    for p in (gdstk.boolean(drawn, [], "or", precision=1e-4) if drawn else []):
        center = _center(p.points)
        if any(_inside(center, o) for o in outlines):
          (x1, y1), (x2, y2) = p.bounding_box()
          bumps.append(ModelBump(die, center, float(min(x2 - x1, y2 - y1)), p.points))
  return bumps


def _overlaps (polygon, bump):
  """True if a shape is (a part of) a bump"""
  return _inside(bump.center, polygon.points) or _inside(_center(polygon.points), bump.outline)


def bump_at (bumps, point):
  """The index of the bump (of model_bumps) that a point is in, or None"""
  return next((i for i, b in enumerate(bumps) if _inside(tuple(point), b.outline)), None)


def _numbers (root):
  """The GDS layer numbers a stackup uses"""
  found = set()
  for element in root.iter():
    for key in ("Layer", "Boundary"):
      value = element.get(key)
      if value is not None and element.tag in ("Layer", "Dielectric", "DerivedLayer", "Operand"):
        try:
          found.add(stackup_reader.split_layer_id(int(value))[0])
        except (TypeError, ValueError):
          pass
  return found


def _free_layers (used, count):
  taken = set(used) | set(range(FIRST_PORT_LAYER, 300)) | {REGION[0]}
  number, out = max(taken | {0}) + 1, []
  if number + count > 32767:
    number = 1000
  while len(out) < count:
    if number not in taken:
      out.append(number)
    number += 1
  return out


def _connected_metal (assembly, info, part_id):
  """Name in the combined stackup of the metal where a part's bumps land"""
  part = next(p for p in assembly.parts if p.id == part_id)
  chain = connection_chain(read_stack(part.stackup, part.variables), "top")
  if not chain:
    raise AssemblyError(f"{part_id} has no metal for its bumps")
  names = {layer["source"]: layer["name"] for layer in info[part_id]["layers"]}
  return names.get(chain[0].name, chain[0].name)


def _owners (info):
  """element name -> (part id, role): role "own", "bondline" or "bump" """
  owners = {}
  for part_id, part in info.items():
    for d in part["dielectrics"]:
      owners[d["name"]] = (part_id, "own")
    for kind in ("layers", "derived"):
      for entry in part[kind]:
        owners[entry["name"]] = (part_id, "own")
    if part["bondline"]:
      owners[part["bondline"]] = (part_id, "bondline")
    for bump in part["bumps"]:
      owners[bump["name"]] = (part_id, "bump")
  return owners


def _absolute (element, zmin, zmax):
  for key in ("Reference", "ReferenceEdge", "Thickness", "Zmin", "Zmax"):
    element.attrib.pop(key, None)
  element.set("Zmin", f"{zmin:.4f}")
  element.set("Zmax", f"{zmax:.4f}")


def _piece_stackup (tree, z, owners, piece, cuts, interposer, split_dies, cut_layers):
  """The stackup of one piece, every element at its absolute height.
  Args:
      z (dict): element name -> (zmin, zmax), absolute, from gds2palace's reader
      piece (string): the interposer's id, or a die's
      cuts (dict): die id -> z of its cut
      split_dies (collection): the dies in pieces of their own
      cut_layers (dict): die id -> GDS layer of its cut plane
  """
  tree = copy.deepcopy(tree)
  root = tree.getroot()
  lower = piece == interposer

  def keep (name):
    """None: drop; else (zmin, zmax) clipped"""
    if name not in z:
      return None
    part, role = owners.get(name, (interposer, "own"))
    zmin, zmax = z[name]
    if part not in split_dies:          # the interposer, a die without signal bumps: in the interposer's model
      return (zmin, zmax) if lower else None
    if role == "own":
      return (zmin, zmax) if part == piece else None
    if lower:                           # a split die's bondline and bumps, below its cut
      zmax = min(zmax, cuts[part])
    elif part == piece:                 # above it
      zmin = max(zmin, cuts[part])
    else:
      return None
    return (zmin, zmax) if zmax > zmin + TOL else None

  for tag, child in (("Dielectrics", "Dielectric"), ("Layers", "Layer")):
    for group in root.iter(tag):
      for element in list(group):
        if element.tag != child:
          continue
        place = keep(element.get("Name"))
        if place is None:
          group.remove(element)
        else:
          _absolute(element, *place)
  for group in root.iter("DerivedLayers"):
    names = {e.get("Name") for e in root.iter("Layer")}
    for element in list(group):
      part, role = owners.get(element.get("Name"), (interposer, "own"))
      wanted = (element.get("Name") in names if role == "bump" else
                (part == piece) if part in split_dies else lower)
      if not wanted:
        group.remove(element)
  layers = next(root.iter("Layers"))
  for die in sorted(cuts):
    if lower or die == piece:
      sheet = ET.SubElement(layers, "Layer")
      for key, value in (("Name", f"CUT_{die}"), ("Type", "SHEET"), ("Material", "PEC"),
                         ("Layer", str(cut_layers[die])), ("Zmin", f"{cuts[die]:.4f}"), ("Zmax", f"{cuts[die]:.4f}")):
        sheet.set(key, value)
  root.insert(0, ET.Comment(f" {piece}: a piece of the assembly split at the bumps by chiplet_xml_composer; "
                            "every element at its absolute height "))
  ET.indent(tree, space="  ")
  return tree


def _landing (cell, layer, bump):
  """The smaller width of the metal on a GDS layer where a bump lands (inside the bump's shape), or None"""
  found = [p for p in cell.polygons if p.layer == layer and _inside(bump.center, p.points)]
  common = gdstk.boolean(found, gdstk.Polygon(bump.outline), "and") if found else []
  if not common:
    return None
  (x1, y1), (x2, y2) = _box_of(common)
  return float(min(x2 - x1, y2 - y1))


def _box_of (polygons):
  boxes = [p.bounding_box() for p in polygons]
  return (min(b[0][0] for b in boxes), min(b[0][1] for b in boxes)), (max(b[1][0] for b in boxes), max(b[1][1] for b in boxes))


def _port_layers (port):
  return [port.get(k) for k in ("target_layername", "from_layername", "to_layername") if port.get(k)]


def _settings_text (port):
  """klayout_em_export's port settings, as on the port's shape"""
  parts = [f"dir={port['direction'].upper()}"]
  if port.get("target_layername"):
    parts.append(f"target={port['target_layername']}")
  else:
    parts += [f"from={port['from_layername']}", f"to={port['to_layername']}"]
  parts += [f"z0={port.get('port_Z0', 50):g}", f"v={port.get('voltage', 1):g}"]
  return "port:" + ";".join(parts)


def _fingerprint (cell, stackup, ports=()):
  """What a piece contains: its shapes, its stackup and its ports. Not the GDS file's bytes: gdstk writes the time
  into it, and an unchanged piece must keep its fingerprint, so that setupEM uses its results again."""
  h = hashlib.sha256()
  for p in cell.polygons:
    h.update(f"{p.layer}/{p.datatype}:".encode())
    h.update(np.round(p.points, 6).tobytes())
    h.update(json.dumps(p.properties, default=str).encode())
  h.update(ET.tostring(stackup.getroot(), encoding="utf-8"))
  h.update(json.dumps(ports, sort_keys=True).encode())
  return h.hexdigest()[:16]


def split_model (assembly, result, exported_simcfg, signal_bumps, layout=None):
  """Split the exported model of a saved layout at the bumps and write the pieces set.
  Args:
      assembly (Assembly)
      result (Result): of assembly.build(); its info says which layers belong to which part
      exported_simcfg (string): klayout_em_export's <layout>_em.simcfg, with the probe ports
      signal_bumps (list): x, y in µm: a point inside each bump that becomes a port
      layout (string): the saved layout, for the names of the files written; default from exported_simcfg
  Returns:
      SplitResult
  Raises:
      AssemblyError: nothing written
  """
  data, gds, xml = _exported(exported_simcfg)
  values = data.get("saved_values", {})
  if layout is None:
    base = os.path.splitext(os.path.abspath(exported_simcfg))[0]
    layout = (base[:-len(EXPORT_SUFFIX)] if base.endswith(EXPORT_SUFFIX) else base) + ".gds"
  set_path, folder = files(layout)
  info, interposer = result.info, assembly.interposer.id
  cell = _cell(gds, values.get("cellname"))
  bumps = _bumps(cell, info)
  if not bumps:
    raise AssemblyError("The exported model has no bumps under a die: nothing to split.")

  # the signal bumps
  marked, problems = [], []
  for point in signal_bumps:
    index = bump_at(bumps, point)
    hit = None if index is None else bumps[index]
    if hit is None:
      problems.append(f"No bump at x {point[0]:g}, y {point[1]:g} µm.")
    elif hit not in marked:
      marked.append(hit)
  if problems:
    raise AssemblyError(" ".join(problems))
  if not marked:
    raise AssemblyError("Mark at least one signal bump: it becomes the port between the pieces.")
  split_dies = [d.id for d in assembly.dies if any(b.die == d.id for b in marked)]
  notes = [f"{d} has no signal bump: it stays whole in the model of {interposer}."
           for d in sorted({b.die for b in bumps} - set(split_dies))]

  # heights, absolute
  materials, dielectrics, metals = stackup_reader.read_substrate(xml)
  z = {d.name: (d.zmin, d.zmax) for d in dielectrics.dielectrics}
  z.update({m.name: (m.zmin, m.zmax) for m in metals.metals})
  cuts = {}
  for die in split_dies:
    stack = [z[b["name"]] for b in info[die]["bumps"] if b["name"] in z]
    if not stack:
      raise AssemblyError(f"The stackup of the exported model has no bumps of {die}.")
    cuts[die] = (min(lo for lo, _ in stack) + max(hi for _, hi in stack)) / 2
  tree = ET.parse(xml)
  owners = _owners(info)
  used = _numbers(tree.getroot()) | {p.layer for p in cell.polygons}
  cut_layers = dict(zip(split_dies, _free_layers(used, len(split_dies))))
  outlines = _outlines(cell, info)

  # the pieces' ports: the probe ports where their layers are, then one tube port per signal bump
  names_of = {}
  for name, (part, role) in owners.items():
    names_of[name] = part if part in split_dies and role == "own" else (interposer if role == "own" else None)
  pieces = [interposer] + split_dies
  ports = {piece: [] for piece in pieces}      # piece -> [(port settings, set port number, shapes)]
  external = []
  probe = sorted(data.get("ports", []), key=lambda p: p["portnumber"])
  if not probe:
    raise AssemblyError("The exported model has no ports: add the probe ports in KLayout and export again.")
  portmap = _portmap(exported_simcfg, set_path, [p["portnumber"] for p in probe])
  for port in probe:
    owners_of_port = {names_of.get(n, interposer if n not in owners else None) for n in _port_layers(port)}
    if None in owners_of_port:
      raise AssemblyError(f"Port {port['portnumber']} is on a bump layer: put it on a metal of a chip.")
    if len(owners_of_port) != 1:
      raise AssemblyError(f"Port {port['portnumber']} goes from one chip to another "
                          f"({', '.join(_port_layers(port))}): after the split they are in different models. "
                          "Put it on the metal of one chip.")
    piece = owners_of_port.pop()
    shapes = [p for p in cell.polygons if p.layer == int(port["source_layernum"])]
    ports[piece].append((dict(port), port["portnumber"], shapes))
  metal = {piece: _connected_metal(assembly, info, piece) for piece in pieces}
  gds_of = {e.get("Name"): stackup_reader.split_layer_id(int(e.get("Layer")))[0] for e in tree.getroot().iter("Layer")
            if e.get("Layer") is not None}
  number = max([p["portnumber"] for p in probe] + [0])
  links = []
  for bump in sorted(marked, key=lambda b: (pieces.index(b.die), -b.center[1], b.center[0])):
    number += 1
    widths = [bump.width]
    for part in (interposer, bump.die):
      width = _landing(cell, gds_of.get(metal[part], -1), bump)
      if width is None:
        raise AssemblyError(f"The signal bump at x {bump.center[0]:g}, y {bump.center[1]:g} µm has no {metal[part]} "
                            f"of {part} in its middle: a port needs metal on both sides.")
      widths.append(width)
    half = TUBE_SIZE * min(widths) / 2
    x, y = bump.center
    square = [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]
    cut = f"CUT_{bump.die}"
    for piece, frm, to, direction in ((interposer, metal[interposer], cut, "z"), (bump.die, cut, metal[bump.die], "-z")):
      port = {"portnumber": 0, "source_layernum": 0, "target_layername": None, "from_layername": frm,
              "to_layername": to, "direction": direction, "port_Z0": 50.0, "voltage": 1.0}
      ports[piece].append((port, number, [gdstk.Polygon(square)]))
    links.append({"bump": [round(x, 4), round(y, 4)], "die": bump.die, "set_port": number})

  # the files (nothing is written before here); the pieces of an earlier split that this one doesn't have go
  os.makedirs(folder, exist_ok=True)
  try:
    earlier = {e["name"] for e in _load(set_path).get("pieces", {}).get("pieces", [])}
  except (AssemblyError, AttributeError, KeyError, TypeError):
    earlier = set()
  for name in earlier - set(pieces):
    for ext in (".gds", ".xml", ".simcfg"):
      path = os.path.join(folder, os.path.basename(name) + ext)
      if os.path.isfile(path):
        os.remove(path)
  folder_name = os.path.basename(folder)
  removed = {(b["gds"]) for die in split_dies for b in info[die]["bumps"]}
  records, piece_number = [], {}
  for piece in pieces:
    stackup = _piece_stackup(tree, z, owners, piece, cuts, interposer, split_dies, cut_layers)
    keep_layers = _numbers(stackup.getroot())
    out = gdstk.Cell(cell.name)
    for p in cell.polygons:
      if p.layer in keep_layers and not (p.layer in removed and any(_overlaps(p, b) for b in marked)):
        out.add(p.copy())
    for die in cuts:
      if piece == interposer or piece == die:
        out.add(*[gdstk.Polygon(o, layer=cut_layers[die]) for o in outlines[die]])
    port_list, numbers = [], {}
    for i, (port, set_number, shapes) in enumerate(ports[piece], start=1):
      layer = FIRST_PORT_LAYER + i - 1
      port = dict(port, portnumber=i, source_layernum=layer)
      port_list.append(port)
      numbers[str(i)] = set_number
      piece_number[piece, set_number] = i
      for shape in shapes:
        shape = gdstk.Polygon(shape.points, layer=layer)
        shape.set_gds_property(PORT_PROPERTY, _settings_text(port))
        out.add(shape)
    library = gdstk.Library(unit=1e-6, precision=1e-9)
    library.add(out)
    piece_gds, piece_xml, piece_cfg = (os.path.join(folder, piece + ext) for ext in (".gds", ".xml", ".simcfg"))
    try:
      write_gds(library, piece_gds, max_points=8190)
      stackup.write(piece_xml, encoding="UTF-8", xml_declaration=True)
    except (OSError, RuntimeError) as e:
      raise AssemblyError(f"The pieces cannot be written to {folder}: {e}")
    fingerprint = _fingerprint(out, stackup, ports=port_list)
    piece_values = dict(values, GdsFile=piece + ".gds", SubstrateFile=piece + ".xml", cellname=cell.name,
                        model_basename=piece)
    piece_values.pop("sim_path", None)            # setupEM: the model next to the piece's file
    piece_data = {"application": "setupEM", "data_format": data.get("data_format", "1.0"),
                  "saved_values": piece_values, "ports": port_list, "piece_of": os.path.basename(set_path),
                  "piece": piece, "fingerprint": fingerprint, "wall_sides": []}
    _write(piece_cfg, piece_data)
    label = ("the interposer, with the bumps up to the cut" if piece == interposer else
             "the die, with its bumps from the cut up")
    records.append({"name": piece, "label": label, "gds": f"{folder_name}/{piece}.gds",
                    "simcfg": f"{folder_name}/{piece}.simcfg", "fingerprint": fingerprint, "ports": numbers})
  for link in links:
    n = link.pop("set_port")
    link["ports"] = [[interposer, piece_number[interposer, n]], [link["die"], piece_number[link["die"], n]]]
  for port in probe:
    piece = next(p for p in pieces if (p, port["portnumber"]) in piece_number)
    external.append({"port": port["portnumber"], "piece": piece, "piece_port": piece_number[piece, port["portnumber"]],
                     "layout_port": port["portnumber"]})
  section = {"version": 1, "kind": "stacked", "folder": folder_name, "cell": cell.name,
             "reference": os.path.relpath(exported_simcfg, os.path.dirname(set_path)).replace("\\", "/"),
             "cuts": {die: {"z": round(cuts[die], 4), "layer": cut_layers[die]} for die in split_dies},
             "pieces": records, "links": links, "external": external}
  set_data = copy.deepcopy(data)
  set_values = set_data.setdefault("saved_values", {})
  for key in ("GdsFile", "SubstrateFile"):
    set_values[key] = os.path.relpath(_beside(os.path.dirname(os.path.abspath(exported_simcfg)), values[key]),
                                      os.path.dirname(os.path.abspath(set_path))).replace("\\", "/")
  set_values["model_basename"] = os.path.splitext(os.path.basename(set_path))[0]
  set_values.pop("sim_path", None)
  set_data["pieces"] = section
  _write(set_path, set_data)
  notes += _write_portmap(portmap, exported_simcfg, set_path)
  return SplitResult(set_path, folder, pieces, {p: len(ports[p]) for p in pieces}, notes)


def portmap_path (simcfg):
  """The port map next to a .simcfg (klayout_em_export: <name>_portmap.json next to <name>.simcfg)"""
  return os.path.splitext(simcfg)[0] + "_portmap.json"


def _portmap (exported_simcfg, set_path, numbers):
  """The exported model's port map, checked against its ports; None if there is none. Raises AssemblyError if it
  does not fit: checked before anything is written."""
  source = portmap_path(exported_simcfg)
  if not os.path.isfile(source):
    return None
  data = _load(source)
  simulated = sorted(row["port"] for row in data.get("ports") or [] if row.get("in_simcfg"))
  if simulated != sorted(numbers):
    raise AssemblyError(f"{os.path.basename(source)} does not fit {os.path.basename(exported_simcfg)} (ports "
                        f"{simulated} and {sorted(numbers)}): export the assembly for EM again")
  return data


def _write_portmap (data, exported_simcfg, set_path):
  """The port map of the joined result, for Create Circuit (klayout_em_export): the exported model's (data, from
  _portmap), because the joined result has the exported model's ports, with their numbers. Returns notes."""
  source = portmap_path(exported_simcfg)
  target = portmap_path(set_path)
  if data is None:
    if os.path.isfile(target):
      os.remove(target)             # of an earlier split: it would not fit
    return [f"{os.path.basename(source)} was not found: without it, Create Circuit can't be used on the joined "
            "result (export the assembly for EM again)"]
  data["note"] = ("The port map of the joined result of " + os.path.basename(set_path) + ", the model split at the "
                  "bumps: the same ports as the exported model " + os.path.basename(exported_simcfg) + ", copied "
                  "from its port map by chiplet_xml_composer. " + str(data.get("note") or ""))
  _write(target, data)
  return []


def _write (path, data):
  try:
    with open(path, "w", encoding="utf-8") as f:
      json.dump(data, f, indent=4)
  except OSError as e:
    raise AssemblyError(f"{path} cannot be written: {e}")
