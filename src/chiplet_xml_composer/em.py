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
# The devices of the dies in an assembly, for an EM model. No Qt in here.
#
# In an EM model, a PDK device is not simulated as drawn: the KLayout plug-in klayout_em_export replaces it by ports
# at its pins (Replace All), and Create Circuit puts the PDK's device model back between them, in the circuit
# simulator. In the assembly's layout the plug-in can't find the dies' devices (flat, renamed cells, other layer
# numbers), so it is done on each die's own layout: Replace All, then Export for EM of the whole die. That export is
# the die's input here: its geometry (without the devices' shapes, with the REF_FOR_TRANSISTOR patches) and its
# device ports, which are placed in the assembly with the die. Each port keeps its device's type and parameters
# (GDS property 205), so the assembly's Export for EM writes them into its port map, for Create Circuit.

import json
import os
from dataclasses import dataclass, field

import gdstk

from .assembly import AssemblyError
from . import thermal as _thermal

PORTMAP_SUFFIX = "_portmap.json"
PROPERTY_SETTINGS = 200       # klayout_em_export's port settings: "port:dir=Z;from=Metal1;to=REF_FOR_TRANSISTOR;..."
PROPERTY_DEVICE = 202         # "device:<id>:<terminal>", <id> = <cell>@x,y (the device's origin, in dbu)
PROPERTY_INFO = 205           # {"pcell": ..., "params": {...}} of the device
PORT_LAYERS = range(201, 300)
SETTINGS_PREFIX = "port:"


@dataclass
class Export:
  """A die's EM export, as klayout_em_export writes it (Export for EM of the whole die, after Replace All)"""
  map_path: str                # <name>_portmap.json
  portmap: dict
  simcfg: dict
  gds: str
  cellname: str
  purposes: list = field(default_factory=lambda: [0])

  def device_rows (self):
    """The port map's rows of the device ports"""
    return [row for row in self.portmap.get("ports") or [] if row.get("device")]

  def devices (self):
    """{device id: {"pcell", "params"}} of the replaced devices"""
    return dict(self.portmap.get("devices") or {})


def export_files (path):
  """(port map, .simcfg, .gds) of the EM export that path is one of (any of the three)"""
  base = path
  for suffix in (PORTMAP_SUFFIX, ".simcfg", ".gds"):
    if path.lower().endswith(suffix):
      base = path[:-len(suffix)]
      break
  return base + PORTMAP_SUFFIX, base + ".simcfg", base + ".gds"


def read_export (path):
  """The EM export that path belongs to (its <name>_portmap.json, .simcfg or .gds)"""
  portmap_path, simcfg_path, gds = export_files(path)
  if not os.path.isfile(portmap_path):
    raise AssemblyError(f"{os.path.basename(portmap_path)} was not found: choose an EM export of klayout_em_export "
                        f"(<name>{PORTMAP_SUFFIX}, written by Export for EM)")
  portmap = _thermal._load(portmap_path, "port map")
  simcfg = _thermal._load(simcfg_path, "setupEM file") if os.path.isfile(simcfg_path) else {}
  values = simcfg.get("saved_values") or {}
  if values.get("GdsFile"):
    named = values["GdsFile"]
    named = named if os.path.isabs(named) else os.path.join(os.path.dirname(simcfg_path), named)
    gds = named if os.path.isfile(named) else gds
  if not os.path.isfile(gds):
    raise AssemblyError(f"The layout {os.path.basename(gds)} of the EM export {os.path.basename(portmap_path)} "
                        "was not found")
  purposes = values.get("purpose") or [0]
  return Export(portmap_path, portmap, simcfg, gds, values.get("cellname") or "",
                sorted({int(p) for p in purposes} | {0}))


def check_export (part, cellname, export):
  """What speaks against placing the EM export in the assembly: (problems, notes). A problem stops the save."""
  name = os.path.basename(export.map_path)
  problems, notes = _thermal.check_source(part, cellname, name, export.portmap.get("source"),
                                          lambda path: _thermal._beside(path, export), "EM")
  source = export.portmap.get("source") or {}
  if source.get("region_um"):
    # a region of the die: its metal outside the region would be missing in the assembly (check_source's note);
    # for EM that cuts lines, so it is a problem
    problems.append(f"{part.id}: {name} is the export of a region of the die: export the whole die for EM")
    notes = [n for n in notes if "export of a region" not in n]
  stackup = (export.simcfg.get("saved_values") or {}).get("SubstrateFile") or ""
  found, more = _thermal.check_stackup(part, name, _thermal._beside(stackup, export))
  problems += found
  notes += more
  others = [row["port"] for row in export.portmap.get("ports") or [] if not row.get("device")]
  if others:
    notes.append(f"{part.id}: {name} has ports that are not device ports ({', '.join(map(str, others))}): they are "
                 "left out, add the ports of the assembly in its own layout")
  missing = sorted({row["device"] for row in export.device_rows()} - set(export.devices()))
  if missing:
    notes.append(f"{part.id}: {name} does not name the type of {', '.join(missing)}: Create Circuit will guess it "
                 "from the cell name")
  return problems, notes


def _value (properties, key):
  """A GDS property's value as text, from gdstk's properties list, else None"""
  for entry in properties:
    if len(entry) >= 3 and entry[0] == "S_GDS_PROPERTY" and entry[1] == key:
      value = entry[2]
      return (value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)).rstrip("\0")
  return None


def _settings (text, names):
  """The port settings text with the layer names of the combined stackup"""
  if not text or not text.startswith(SETTINGS_PREFIX):
    return text
  items = []
  for item in text[len(SETTINGS_PREFIX):].split(";"):
    key, _, value = item.partition("=")
    if key in ("from", "to", "target") and value in names:
      value = names[value]
    items.append(f"{key}={value}" if _ else item)
  return SETTINGS_PREFIX + ";".join(items)


@dataclass
class DevicePorts:
  """The device ports of one die, placed in the assembly"""
  polygons: list               # gdstk.Polygon on their new layers, with their properties
  devices: dict                # new device id -> {"pcell", "params"}
  ports: int                   # number of ports (terminals)
  notes: list = field(default_factory=list)
  layers: list = field(default_factory=list)      # (layer, name) of each port, for the layer names in KLayout


def device_ports (export, chip, names, layers, area=None):
  """The die's device ports from its EM export, at the die's place in the assembly.
  Args:
      chip: the die's _Chip (layout.py): where and how it is placed
      names (dict): the die's layer names: own name -> name in the combined stackup (thermal.layer_names)
      layers (iterator): the port layers to use, one per port
      area (tuple): x1, y1, x2, y2 of the marked area, or None. A device with all of its ports outside it is left
        out; one with only some of them inside stops the save: without a terminal, Create Circuit can't put it back.
  Returns:
      DevicePorts
  Raises:
      AssemblyError
  """
  _, precision = gdstk.gds_units(export.gds)
  dbu = precision / 1e-6                    # µm of the die's ids
  library = gdstk.read_gds(export.gds)
  cell = next((c for c in library.cells if c.name == export.cellname), None) or library.top_level()[0]
  rows = {row["layer"]: row for row in export.device_rows()}
  table = export.devices()
  new_ids, out, notes, count, port_names = {}, [], [], 0, []

  def place (points):
    return chip.origin + chip._turn(points)

  def new_id (old):
    if old not in new_ids:
      name, _, where = old.rpartition("@")
      try:
        x, y = (int(v) * dbu for v in where.split(","))
      except ValueError:
        new_ids[old] = f"{chip.part.id}_{old}"
      else:
        px, py = place((x, y))
        new_ids[old] = f"{name}@{round(px * 1000)},{round(py * 1000)}"     # the assembly's dbu: 1 nm
    return new_ids[old]

  by_layer = {}
  for polygon in cell.polygons:
    if polygon.layer in rows and polygon.datatype == 0:
      by_layer.setdefault(polygon.layer, []).append((place(polygon.points), polygon.properties))
  by_device = {}                            # a device's ports go in together, or not at all
  for layer in sorted(by_layer):
    by_device.setdefault(rows[layer]["device"], []).append(layer)
  ports_layers = []
  for old, device_layers in by_device.items():
    if area is not None:
      inside = [all(_inside(points, area) for points, _ in by_layer[layer]) for layer in device_layers]
      if not any(inside):
        notes.append(f"{chip.part.id}: {old.split('@')[0]} is outside the marked area: left out")
        continue
      if not all(inside):
        raise AssemblyError(f"{chip.part.id}: the marked area cuts through {old.split('@')[0]} (some of its ports are "
                            "outside it). Mark an area with all of the device, or none of it.")
    ports_layers += device_layers
  for layer in ports_layers:
    row = rows[layer]
    try:
      number = next(layers)
    except StopIteration:
      raise AssemblyError("Too many device ports: the port layers 201 to 299 are all taken")
    count += 1
    device = new_id(row["device"])
    info = table.get(row["device"])
    port_names.append((number, f"{device.split('@')[0]} {row['terminal']}"))
    for points, properties in by_layer[layer]:
      polygon = gdstk.Polygon(points, layer=number, datatype=0)
      settings = _settings(_value(properties, PROPERTY_SETTINGS), names)
      if settings:
        polygon.set_gds_property(PROPERTY_SETTINGS, settings)
      polygon.set_gds_property(PROPERTY_DEVICE, f"device:{device}:{row['terminal']}")
      text = _value(properties, PROPERTY_INFO)
      if info is not None:
        text = json.dumps({"pcell": info.get("pcell"), "params": info.get("params") or {}}, separators=(",", ":"))
      if text:
        polygon.set_gds_property(PROPERTY_INFO, text)
      out.append(polygon)
  devices = {new_id(old): info for old, info in table.items() if old in new_ids}
  return DevicePorts(out, devices, count, notes, port_names)


def _inside (points, area):
  x1, y1, x2, y2 = area
  return all(x1 - 1e-6 <= x <= x2 + 1e-6 and y1 - 1e-6 <= y <= y2 + 1e-6 for x, y in points)


def write_gds (library, path, **options):
  """library.write_gds, without gdstk's warning about properties over 128 bytes: a device port has three (settings,
  device tag, device info), as KLayout writes them itself after Replace All, and KLayout reads them"""
  import warnings
  with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="Saved file uses unofficially supported extensions")
    library.write_gds(path, **options)


def free_port_layers (used):
  """The port layers from 299 down that the layout's other layers don't use: the ports the designer draws later
  (KLayout's EM Port takes the lowest free one) come first in the export, the device ports after them."""
  return (n for n in reversed(PORT_LAYERS) if n not in used)


def count (n, word):
  """'1 device', '2 devices'"""
  return f"{n} {word}{'' if n == 1 else 's'}"


def summary (report):
  """The devices of an EM save, as text for the user"""
  lines = [f"{part}: {count(n, 'device')} replaced by {count(report['ports'][part], 'port')}"
           for part, n in report["devices"].items()]
  if report["without"]:
    lines.append(f"Without an EM export, devices as drawn: {', '.join(report['without'])}")
  return lines + report["notes"]
