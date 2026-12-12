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
# The heat sources of the dies in an assembly, for a thermal model. No Qt in here.
#
# In the assembly's layout, KLayout can't recognise the dies' devices: the cells are flat and renamed, the layers
# have other numbers. So each die is exported for thermal on its own layout, by klayout_em_export, and here these
# exports are merged. This module only says where a die sits and what its layers are called in the combined
# stackup; moving an export into the assembly is done by gds2palace (util_thermal_map), which owns that format.

import hashlib
import json
import math
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .assembly import AssemblyError

MAP_SUFFIX = "_thermalmap.json"
BLOCK = 1000                  # marker layers: each part gets a block of numbers that starts at a multiple of this
STALE_SECONDS = 2.0           # a layout changed more than this after its export: the export is out of date


@dataclass
class Export:
  """A die's thermal export, as klayout_em_export writes it"""
  map_path: str
  thermal_map: dict
  tsimcfg: dict
  gds: str                     # the exported GDS file
  cellname: str
  purposes: list = field(default_factory=lambda: [0])
  notes: list = field(default_factory=list)


def _load (path, what):
  try:
    with open(path, encoding="utf-8") as f:
      data = json.load(f)
  except (OSError, ValueError) as e:
    raise AssemblyError(f"The {what} {os.path.basename(path)} cannot be read: {e}")
  if not isinstance(data, dict):
    raise AssemblyError(f"{os.path.basename(path)} is not a {what}")
  return data


def read_export (path):
  """The thermal export whose thermal map is path (<name>_thermalmap.json), with its .tsimcfg and GDS file"""
  if not path.endswith(MAP_SUFFIX):
    raise AssemblyError(f"{os.path.basename(path)} is no thermal map of klayout_em_export (<name>{MAP_SUFFIX})")
  thermal_map = _load(path, "thermal map")
  if thermal_map.get("format") != 1:
    raise AssemblyError(f"{os.path.basename(path)} has format {thermal_map.get('format')}: only the thermal export "
                        "of one layout (format 1) can be placed in an assembly")
  base = path[:-len(MAP_SUFFIX)]
  tsimcfg = _load(base + ".tsimcfg", "setupThermal file")
  gds = os.path.join(os.path.dirname(path), thermal_map.get("gds") or os.path.basename(base) + ".gds")
  if not os.path.isfile(gds):
    raise AssemblyError(f"The layout {os.path.basename(gds)} of the thermal export {os.path.basename(path)} "
                        "was not found")
  purposes = (tsimcfg.get("saved_values") or {}).get("purpose") or [0]
  return Export(path, thermal_map, tsimcfg, gds, thermal_map.get("cellname") or "",
                sorted({int(p) for p in purposes} | {0}))


def _same_file (a, b):
  try:
    return os.path.samefile(a, b)
  except OSError:
    return False


def _sha256 (path):
  digest = hashlib.sha256()
  with open(path, "rb") as f:
    for block in iter(lambda: f.read(1 << 20), b""):
      digest.update(block)
  return digest.hexdigest()


def _beside (path, export):
  """A path of the export's files: a relative one is taken from the export's folder"""
  return path if not path or os.path.isabs(path) else os.path.join(os.path.dirname(export.map_path), path)


def _layers_of_stackup (path):
  """{name: (layer, datatype)} of a stackup file's layers, for comparing two stackups"""
  try:
    root = ET.parse(path).getroot()
  except (OSError, ET.ParseError):
    return None
  return {e.get("Name"): (e.get("Layer"), e.get("Datatype")) for e in root.iter("Layer")}


def check_export (part, cellname, export):
  """What speaks against placing the export in the assembly: (problems, notes). A problem stops the save.
  Args:
      part (Part): the die, with its layout and stackup
      cellname (str): the cell of the die's layout that is placed
  """
  name = os.path.basename(export.map_path)
  problems, notes = check_source(part, cellname, name, export.thermal_map.get("source"),
                                 lambda path: _beside(path, export), "thermal")
  stackup = _beside((export.tsimcfg.get("saved_values") or {}).get("SubstrateFile") or "", export)
  found, more = check_stackup(part, name, stackup)
  return problems + found, notes + more


def check_source (part, cellname, name, source, beside, kind):
  """Whether an export of klayout_em_export was made from the die's layout as it is now: (problems, notes).
  Args:
      name (str): the export's file name, for the messages
      source (dict): the export's "source" record, or None (made before klayout_em_export 0.9.0)
      beside (function): a path of the export's files, from the export's folder when relative
      kind (str): "thermal" or "EM", for the messages
  """
  problems, notes = [], []
  if not source:
    notes.append(f"{part.id}: {name} does not say which layout it was made from (klayout_em_export before 0.9.0): "
                 "make sure it is an export of the die's current layout")
    return problems, notes
  layout = beside(source.get("layout"))
  have = part.layout and os.path.isfile(part.layout)
  same = None                  # the die's layout is the exported file: by its content, when the export has a hash
  if source.get("sha256") and have:
    same = _sha256(part.layout) == source["sha256"]
  if same is False:
    problems.append(f"{part.id}: {name} is not an export of the die's layout {os.path.basename(part.layout)} as it "
                    f"is now (changed after the export, or another layout): export the die for {kind} again")
  elif same is None and layout and os.path.isfile(layout) and have and not _same_file(layout, part.layout):
    problems.append(f"{part.id}: {name} is an export of {os.path.basename(layout)}, not of the die's layout "
                    f"{os.path.basename(part.layout)}")
  elif same is None and not layout:
    notes.append(f"{part.id}: {name} was made from a layout that was never saved: it cannot be checked")
  elif same is None and not os.path.isfile(layout):
    notes.append(f"{part.id}: {name} was made from {layout}, which is not on this computer: it cannot be checked")
  if source.get("cell") and cellname and source.get("cell") != cellname:
    problems.append(f"{part.id}: {name} is an export of the cell {source.get('cell')}, the assembly places "
                    f"{cellname}")
  if same is None and have and source.get("size_bytes") is not None:
    changed = (os.path.getsize(part.layout) != source["size_bytes"] or
               os.path.getmtime(part.layout) > (source.get("modified") or 0) + STALE_SECONDS)
    if changed:
      problems.append(f"{part.id}: the layout {os.path.basename(part.layout)} changed after its {kind} export "
                      f"{name}: export the die for {kind} again")
  if source.get("region_um"):
    notes.append(f"{part.id}: {name} is the export of a region of the die: the die's metal outside it is not "
                 f"in the assembly's {kind} model")
  return problems, notes


def check_stackup (part, name, stackup):
  """Whether the export was made with the die's stackup (path stackup): (problems, notes)"""
  problems, notes = [], []
  if stackup and part.stackup and not _same_file(stackup, part.stackup):
    mine, theirs = _layers_of_stackup(part.stackup), _layers_of_stackup(stackup)
    if theirs is None:
      notes.append(f"{part.id}: the stackup {os.path.basename(stackup)} of {name} was not found: make sure it is "
                   "the die's stackup")
    elif mine != theirs:
      problems.append(f"{part.id}: {name} was exported with the stackup {os.path.basename(stackup)}, whose layers "
                      f"differ from those of the die's stackup {os.path.basename(part.stackup)}")
  return problems, notes


def marker_offsets (exports, used, previous=None):
  """The start of each part's block of marker layers, and the assembly's own block (its outline).

  Blocks start at multiples of BLOCK, above every layer number the assembly's layout uses otherwise, so a marker
  is never an EM port (201..299), the marked area (800) or a layer of a part. A part keeps its block of the
  previous save when it still fits, so that a change of another die renumbers nothing.
  Args:
      exports (dict): part id -> Export
      used (set): layer numbers of the layout without the markers
      previous (dict): the merged thermal map of the previous save, or None
  Returns:
      dict: part id -> offset, int: the assembly's offset (its outline is on offset + 201)
  """
  def size (export):
    highest = max([int(s["layer"]) for s in export.thermal_map.get("sources") or []] +
                  [int(r["source_layernum"]) for r in export.tsimcfg.get("thermal") or []
                   if r.get("source_layernum") is not None] + [300])
    return math.ceil((highest + 1) / BLOCK) * BLOCK

  first = math.ceil((max(used | {800}) + 1) / BLOCK) * BLOCK
  taken = []                   # (start, end) of the blocks given
  offsets = {}
  old = {}
  if previous and previous.get("format") == 2:
    old = {part: info.get("marker_offset") for part, info in (previous.get("parts") or {}).items()}
  assembly = previous.get("assembly_marker_offset") if previous else None
  if not isinstance(assembly, int) or assembly < first:
    assembly = None

  def free (start, length):
    return start >= first and all(start + length <= a or start >= b for a, b in taken)

  if assembly is None:
    assembly = first
  taken.append((assembly, assembly + BLOCK))
  for part_id, export in exports.items():
    length = size(export)
    start = old.get(part_id)
    if not isinstance(start, int) or start % BLOCK or not free(start, length):
      start = first
      while not free(start, length):
        start += BLOCK
    taken.append((start, start + length))
    offsets[part_id] = start
  return offsets, assembly


def layer_names (info):
  """{name in the part's own stackup: name in the combined stackup} of a part, from compose()'s info"""
  names = {layer["source"]: layer["name"] for layer in info["layers"]}
  names.update({entry["source"]: entry["name"] for entry in info["derived"] if entry.get("source")})
  return names


def _relative (path, folder):
  """path relative to folder (written into the merged map, which may move with its exports), else absolute"""
  try:
    return os.path.relpath(path, folder).replace("\\", "/") if folder else os.path.abspath(path).replace("\\", "/")
  except ValueError:      # on another drive
    return os.path.abspath(path).replace("\\", "/")


def placement (chip):
  """gds2palace's Placement of a part: as _Chip places its layout (mirrored, then turned, then moved)"""
  from gds2palace.util_thermal_map import Placement
  return Placement(tuple(float(v) for v in chip.origin), math.degrees(chip.angle), bool(chip.mirror))


def merge (assembly, result, chips, exports, offsets, area, gds_name, cellname, previous_map, previous_tsimcfg,
           folder=None):
  """The merged thermal map, the heat source rows of the .tsimcfg and the report, by gds2palace.
  Args:
      exports (dict): part id -> Export, only parts in chips
      offsets (dict): part id -> start of its marker block
      area (tuple): x1, y1, x2, y2 of the saved part, or None
      folder (str): the folder of the merged map: each export's path is written relative to it
  Returns:
      (map, rows, report, placed): placed = part id -> gds2palace's PlacedExport
  """
  from gds2palace import util_thermal_map
  placed = {}
  for part_id, export in exports.items():
    info = result.info[part_id]
    try:
      placed[part_id] = util_thermal_map.place_export(
          export.thermal_map, export.tsimcfg, part_id, offsets[part_id], layer_names(info), placement(chips[part_id]),
          area=area, table_names=info.get("tables") or None, where=os.path.basename(export.map_path))
    except ValueError as e:
      raise AssemblyError(f"{part_id}: {e}")
    placed[part_id].info["thermal_export"] = _relative(export.map_path, folder)
  try:
    merged, rows, report = util_thermal_map.merge_exports(list(placed.values()), gds_name, cellname, previous_map,
                                                          previous_tsimcfg)
  except ValueError as e:
    raise AssemblyError(str(e))
  return merged, rows, report, placed
