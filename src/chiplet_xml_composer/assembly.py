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
# The assembly that the GUI shows and edits: an interposer, the dies on it, their stackups and
# bumps. No Qt in here.
#
# An assembly lives in two files:
#   NAME.chiplet                  which dies, face up or flipped, which bumps (IHP's format)
#   NAME.chiplet.settings.json    what that format has no place for: stackup files, thicknesses,
#                                 GDS layers of the outlines, bump and material data

import contextlib
import copy
import dataclasses
import hashlib
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import chiplet_format_io as cfio
from gds2palace import stackup_reader, utilities

from . import composer
from .composer import ComposeError

SETTINGS_SUFFIX = ".settings.json"
SETTINGS_VERSION = 1
SHIPPED = "gds2palace:"       # in the settings file: a stackup that ships with gds2palace
DEFAULT_OUTLINE_LAYER = 39    # chip outline (EdgeSeal) of the IHP technologies
FIRST_UNDERFILL_LAYER = 900
UNDERFILL = "Underfill"       # its name in the material file
# technology names that chiplet-studio and the KiCad plug-in know: a stackup file with one of them in its name
# ("SG13G2_FEM_200um.xml", "interposer_IntM4TM2.xml") gets it as its technology in the .chiplet file
KNOWN_TECHNOLOGIES = ("sg13g2", "sg13cmos5l", "intm4tm2", "sky130", "gf180mcu")
_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


class AssemblyError (Exception):
  """Something that did not work, with a message for the user."""


@dataclass
class Part:
  """The interposer or one die."""
  id: str
  kind: str = "die"                # "interposer" or "die"
  technology: str = ""
  stackup: str = ""                # path of the stackup file, "" = none yet
  flipped: bool = False
  bump: str = ""                   # bump type, "" = no bumps
  variables: dict = field(default_factory=dict)   # changed stackup Variables: name -> value
  attach: str = ""                 # Dielectric of the interposer the die sits on, "" = topmost
  underfill_layer: int = 0         # GDS layer of the underfill outline, 0 = chosen automatically
  outline_layer: int = DEFAULT_OUTLINE_LAYER      # GDS layer of the chip outline
  thickness: float = 0.0           # thickness given in the .chiplet file, 0 = none
  layout: str = ""                 # path of the GDS file, "" = none
  cell: str = ""                   # its cell, "" = the top cell
  position: tuple = None           # where the die is in the .chiplet file, µm, None = nowhere yet
  rotation: float = 0.0            # in degrees
  anchor: str = "bbox_center"      # the point of the die that is there: "bbox_center" or "gds_origin"
  thermal_export: str = ""         # a die's thermal export from klayout_em_export (<name>_thermalmap.json), "" = none
  em_export: str = ""              # a die's EM export from klayout_em_export (<name>_portmap.json), "" = none


@dataclass
class Problem:
  """Something the user should know. fix says what the GUI can offer, see fix_label()."""
  text: str
  part: str = ""                   # id of the part it is about
  fix: str = ""
  value: object = None             # what the fix needs
  error: bool = True               # False: a hint, the stackup can be saved anyway

  def fix_label (self):
    if self.fix == "use_stackup":
      return f"Use {os.path.basename(self.value)}"
    return {"stackup": "Choose stackup...", "add_die": "Add die", "bump_file": "Load bump file...",
            "bump": "Choose bump",
            "material": "Enter value...", "thickness": f"Use {self.value} µm", "bump_heights": "Use the file's heights",
            "underfill_layer": "Use another layer"}.get(self.fix, "")


@dataclass
class Result:
  """What Assembly.build() returns. Without a stackup (tree is None), problems says why."""
  problems: list
  tree: object = None              # ElementTree of the combined stackup
  info: dict = field(default_factory=dict)        # see composer.compose()
  materials: object = None         # the combined stackup as gds2palace reads it
  dielectrics: object = None
  metals: object = None

  def ok (self):
    return self.tree is not None and not any(p.error for p in self.problems)


@dataclass
class Stack:
  """The resolved stackup of one part, as it is mounted: without air, upside down if flipped."""
  dielectrics: list                # bottom to top
  metals: list                     # bottom to top
  materials: object


@dataclass
class Variable:
  """A Variable of a stackup file that the user can set."""
  name: str
  value: float
  minimum: object = None
  maximum: object = None
  description: str = ""


# -------------------- stackup files ---------------------------

def shipped_stackups ():
  """Paths of the stackups that come with gds2palace."""
  return composer.bundled_stackups()


def _names (paths):
  """A, B and C: the file names"""
  names = [os.path.basename(p) for p in paths]
  return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


@contextlib.contextmanager
def _reader_errors (what):
  """gds2palace prints an error and calls exit(): turn this into an AssemblyError."""
  out = io.StringIO()
  try:
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
      yield
  except SystemExit:
    text = " ".join(line.strip() for line in out.getvalue().splitlines() if line.strip())
    raise AssemblyError(f"{what}: {text}" if text else f"{what} cannot be read")


def _read_root (path):
  try:
    root = ET.parse(path).getroot()
  except FileNotFoundError:
    raise AssemblyError(f"the file {path} does not exist")
  except (OSError, ET.ParseError) as e:
    raise AssemblyError(f"{os.path.basename(path)} cannot be read: {e}")
  if root.find("./ELayers/Dielectrics") is None:
    raise AssemblyError(f"{os.path.basename(path)} is not a stackup file")
  return root


_cache = {}


def _cached (kind, path, extra, make):
  """make(), with its result kept until the file changes. Errors are not kept."""
  try:
    stamp = os.stat(path).st_mtime_ns
  except OSError:
    stamp = None
  key = (kind, os.path.abspath(path), extra)
  if key not in _cache or _cache[key][0] != stamp:
    _cache[key] = (stamp, make())
  return _cache[key][1]


def read_stack (path, variables=None, flipped=False):
  """The Stack of a stackup file, with the given Variables changed.
  Raises:
      AssemblyError: the file cannot be read
  """
  variables = variables or {}

  def make ():
    root = _read_root(path)
    try:
      composer._apply_variable_overrides(root, variables, "part", path)
    except ComposeError as e:
      raise AssemblyError(str(e))
    with _reader_errors(os.path.basename(path)):
      materials, dielectrics, metals = stackup_reader.parse_substrate(root)
      composer.strip_outer_air_dielectrics(dielectrics)
    if flipped:
      pivot = max(d.zmax for d in dielectrics.dielectrics)
      composer.reverse_stackup_z_order(dielectrics, metals, pivot)
    return Stack(sorted(dielectrics.dielectrics, key=lambda d: d.zmin),
                 sorted(metals.metals, key=lambda m: m.zmin), materials)

  return _cached("stack", path, (tuple(sorted(variables.items())), flipped), make)


def body_thickness (path, variables=None):
  """Thickness of a part in um, without air."""
  return sum(d.thickness for d in read_stack(path, variables).dielectrics if d.material != "AIR")


def stackup_variables (path):
  """The Variables of a stackup file that are plain numbers and have an effect here (the
     thickness of the air around the chip has none).
  Returns:
      list of Variable
  """
  def make ():
    root = _read_root(path)
    found = {}
    for el in root.iter("Variable"):
      try:
        found[el.get("Name")] = Variable(el.get("Name"), float(el.get("Value")), _float(el.get("Min")),
                                         _float(el.get("Max")), el.get("Description", ""))
      except (TypeError, ValueError):
        pass        # a formula, or text
    with _reader_errors(os.path.basename(path)):
      _, dielectrics, _ = stackup_reader.parse_substrate(copy.deepcopy(root))
      removed = composer.strip_outer_air_dielectrics(dielectrics)
    parent = root.find("./ELayers/Dielectrics")
    for el in [el for el in parent if el.get("Name") in removed]:
      parent.remove(el)
    used = composer._clean_interposer_variables(root, "x")
    return [v for name, v in found.items() if name in used]

  return _cached("variables", path, None, make)


def _float (text):
  try:
    return float(text)
  except (TypeError, ValueError):
    return None


def _stack_layers (stack):
  """[(name, height)] of a connection stack ({"layers": [...]}), heights to 1 nm; [] if it has none that can be read"""
  layers = stack.get("layers") if isinstance(stack, dict) else None
  if not isinstance(layers, list):
    return []
  found = []
  for layer in layers:
    height = _float(layer.get("height")) if isinstance(layer, dict) else None
    if height is None:
      return []
    found.append((str(layer.get("name") or ""), round(height, 3)))
  return found


def _heights_text (layers):
  return ", ".join(f"{name} {height:g} µm" for name, height in layers)


def _load_json (path):
  try:
    with open(path, encoding="utf-8") as f:
      data = json.load(f)
  except (OSError, ValueError) as e:
    raise AssemblyError(f"{os.path.basename(path)} cannot be read: {e}")
  if not isinstance(data, dict):
    raise AssemblyError(f"{os.path.basename(path)} is not the kind of file expected here")
  return data


def _relative (path, folder):
  """A path for the settings file: relative to folder, or the name of a stackup of gds2palace"""
  if not path:
    return ""
  shipped = utilities.get_stackup_dir()
  if shipped and _same_file(os.path.dirname(path), shipped):
    return SHIPPED + os.path.basename(path)
  try:
    return os.path.relpath(path, folder).replace("\\", "/")
  except ValueError:      # on another drive
    return os.path.abspath(path).replace("\\", "/")


def _absolute (path, folder):
  if not path:
    return ""
  if path.startswith(SHIPPED):
    return os.path.join(utilities.get_stackup_dir() or "", path[len(SHIPPED):])
  return os.path.normpath(os.path.join(folder, path))


def _layout_path (comp, folder):
  """The GDS file of a component of a .chiplet file, "" = none"""
  path = os.path.expandvars(str(comp.get("layout") or ""))
  return _absolute(path, folder)


def _position (comp):
  """x, y of a component of a .chiplet file, or None. An array of dies has no single one."""
  place = comp.get("position") or {}
  x, y = _float(place.get("x")), _float(place.get("y"))
  return None if x is None or y is None or comp.get("type") == "die_array" else (x, y)


def _same_file (a, b):
  return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _plain (name):
  """Only letters and digits count in the name of a material"""
  return re.sub(r"[^a-z0-9]", "", name.lower())


# -------------------- the assembly ---------------------------

class Assembly:
  """The assembly: self.parts, the interposer first. Change it with the methods, then build()."""

  def __init__ (self):
    self.parts = [Part("interposer", "interposer")]
    self.path = ""                # the .chiplet file, "" = not saved yet
    self.foreign = False          # that file comes from somewhere else (KiCad): never written
    self.document = {}            # content of that file, also what the GUI does not know
    self.file_parts = []          # names of the parts read from it
    self.bump_file = ""           # "" = only the one that comes with this package (IHP's)
    self.material_file = ""
    self.extra_materials = {}     # material values entered by the user: name -> as in the file
    self.bump_heights = {}        # changed heights: bump type -> list of heights
    self.layout_area = None       # x1, y1, x2, y2: the part of the layout to simulate, None = all of it
    self.signal_bumps = []        # [x, y] in µm, inside each bump that is a port of an EM model split at the bumps
    self.simulation = "em"        # what the layout is saved for: "em" or "thermal"
    self.saved_layout = None      # the last layout saved for it: {"path", "kind" ("em" or "thermal"), "state"
                                  # (layout_state() then)}, or None
    self._bumps = _load_json(os.path.join(_DATA, "interconnect_methods.json"))
    self._materials = _load_json(os.path.join(_DATA, "connection_materials.json"))

  # -------------------- parts ---------------------------

  @property
  def interposer (self):
    return self.parts[0]

  @property
  def dies (self):
    return self.parts[1:]

  def part (self, part_id):
    return next((p for p in self.parts if p.id == part_id), None)

  def add_die (self, like=None):
    """Add a die, a copy of the die like (default: the last one).
    Returns:
        Part: the new die
    """
    n = 1
    while self.part(f"die{n}") is not None:
      n += 1
    like = like or (self.dies[-1] if self.dies else None)
    die = copy.deepcopy(like) if like else Part("die", flipped=True, bump=next(iter(self.bumps()), ""))
    die.id, die.underfill_layer, die.thickness = f"die{n}", 0, 0.0
    die.position, die.rotation = None, 0.0
    self.parts.append(die)
    return die

  def remove_die (self, part_id):
    self.parts = [self.parts[0]] + [p for p in self.dies if p.id != part_id]

  def rename (self, part_id, new_id):
    new_id = new_id.strip()
    if not new_id or new_id == part_id:
      return
    if self.part(new_id) is not None:
      raise AssemblyError(f"There is already a part called {new_id}")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", new_id):
      raise AssemblyError("Use only letters, digits and _ in the name of a part")
    for comp in self.document.get("components") or []:     # keeps what else the file says about it
      if comp.get("id") == part_id:
        comp["id"] = new_id
    self.part(part_id).id = new_id

  def set_stackup (self, part, path):
    """Use a stackup file for this part. In an assembly from KiCad, all parts of one technology
       get the same file."""
    path = os.path.abspath(path)
    _read_root(path)
    parts = [part]
    if self.foreign and part.technology:
      parts = [p for p in self.parts if p.technology == part.technology]
    else:
      part.technology = self._technology_for(path, part)
    for p in parts:
      if p.stackup != path:
        p.stackup = path
        known = {v.name for v in stackup_variables(path)}
        p.variables = {k: v for k, v in p.variables.items() if k in known}

  def _technology_for (self, path, part):
    """A technology name for a stackup file: that of a part with this file, a name other tools know (sg13g2,
       intm4tm2, ...), the part's own, or the file's name"""
    others = [p for p in self.parts if p is not part]
    for p in others:
      if p.stackup and p.technology and _same_file(p.stackup, path):
        return p.technology
    taken = {p.technology for p in others}
    base = re.sub(r"[^a-z0-9_]+", "_", os.path.splitext(os.path.basename(path))[0].lower()).strip("_")
    known = next((word for word in base.split("_") if word in KNOWN_TECHNOLOGIES), "")
    if known and known not in taken:
      return known
    if part.technology and part.technology not in taken:
      return part.technology
    return composer._unique_name(taken, base or "technology")

  def set_flipped (self, die, flipped):
    """Face up or flip chip. A flip chip gets bumps, a face-up die loses them."""
    die.flipped = flipped
    if not flipped:
      die.bump = ""
    elif not die.bump:
      die.bump = next((d.bump for d in self.dies if d.bump), next(iter(self.bumps()), ""))

  def attach_choices (self):
    """Dielectrics of the interposer a die can sit on, the topmost first."""
    try:
      stack = read_stack(self.interposer.stackup, self.interposer.variables)
    except AssemblyError:
      return []
    return [d.name for d in reversed(stack.dielectrics)]

  def attach_of (self, die):
    choices = self.attach_choices()
    return die.attach if die.attach in choices else (choices[0] if choices else "")

  def _stackup_layers (self):
    """Every GDS layer number in the stackups, as it is in the file"""
    taken = set()
    for part in self.parts:
      if part.stackup:
        try:
          taken |= _cached("layers", part.stackup, None,
                           lambda: composer._gds_layer_numbers(_read_root(part.stackup)))
        except AssemblyError:
          pass
    return taken

  def underfill_layer_of (self, die):
    if die.underfill_layer:
      return die.underfill_layer
    taken = {d.underfill_layer for d in self.dies} | self._stackup_layers()
    number = FIRST_UNDERFILL_LAYER - 1
    for d in self.dies:
      if d.underfill_layer:
        continue
      number += 1
      while number in taken:
        number += 1
      if d is die:
        break
    return number

  def free_underfill_layer (self, result=None):
    taken = {self.underfill_layer_of(d) for d in self.dies} | self._stackup_layers()
    for part in (result.info if result else {}).values():
      taken |= {layer["gds"] for layer in part["layers"]} | {n for _, n in part["outlines"]}
      taken |= {bump["gds"] for bump in part["bumps"]}
    number = FIRST_UNDERFILL_LAYER
    while number in taken:
      number += 1
    return number

  # -------------------- bumps and their materials ---------------------------

  def bumps (self):
    """Bump types: name -> list of dicts "name", "material", "height", "diameter", "gds_layer",
       "gds_datatype", from the interposer up."""
    data = self.bump_data()
    found = {}
    for name in data.get("methods", {}):
      try:
        found[name] = composer._resolve_connection_stack(data, name)
      except (ComposeError, KeyError, TypeError, ValueError):
        pass          # not usable here, e.g. without a GDS layer
    return found

  def bump_data (self):
    """The bump file, with the heights changed by the user"""
    data = copy.deepcopy(self._bumps)
    for name, heights in self.bump_heights.items():
      layers = data.get("methods", {}).get(name, {}).get("connection_stack", {}).get("layers", [])
      for layer, height in zip(layers, heights):
        layer["height"] = height
    return data

  def load_bump_file (self, path):
    """A bump file of the user. Its bump types come in addition to those of the shipped one, and go first."""
    data = _load_json(path)
    if not isinstance(data.get("methods"), dict) or not isinstance(data.get("layer_registry"), dict):
      raise AssemblyError(f"{os.path.basename(path)} is not a bump file (interconnect_methods.json)")
    shipped = _load_json(os.path.join(_DATA, "interconnect_methods.json"))
    merged = {**shipped, **data}
    for key in ("methods", "layer_registry"):
      merged[key] = {**shipped[key], **data[key]}
    self._bumps, self.bump_file, self.bump_heights = merged, os.path.abspath(path), {}

  def load_material_file (self, path):
    data = _load_json(path)
    if not isinstance(data.get("materials"), dict):
      raise AssemblyError(f"{os.path.basename(path)} is not a file with bump materials (connection_materials.json)")
    known = _load_json(os.path.join(_DATA, "connection_materials.json"))["materials"]
    self._materials = {**data, "materials": {**known, **data["materials"]}}
    self.material_file = os.path.abspath(path)

  def materials (self):
    """Bump materials: name -> dict as in the file. A material of the bump file that is known by another
       name ("Copper" instead of "Cu") is in it, too."""
    found = {**self._materials["materials"], **self.extra_materials}
    names = {_plain(name): data for data in self._materials["materials"].values() for name in data.get("also", [])}
    for layers in self.bumps().values():
      for layer in layers:
        if _plain(layer["material"]) in names:
          found.setdefault(layer["material"], names[_plain(layer["material"])])
    return found

  def materials_of (self, die):
    """The names of the materials between a die and the interposer"""
    layers = self.bumps().get(die.bump, [])
    if sum(layer["height"] for layer in layers) <= 0:
      return []
    return list(dict.fromkeys([layer["material"] for layer in layers] + [UNDERFILL]))

  def material_data (self):
    return {**self._materials, "materials": self.materials()}

  # -------------------- build ---------------------------

  def to_document (self):
    """The content of the .chiplet file. What the GUI does not know stays as it is."""
    doc = copy.deepcopy(self.document)
    doc.setdefault("format_version", "1.0")
    doc.setdefault("assembly", {}).setdefault(
        "name", os.path.splitext(os.path.basename(self.path))[0] or "assembly")
    technologies = doc.setdefault("technologies", {})
    old = doc.get("components") or []
    by_id = {c.get("id"): c for c in old}
    components = []
    for part in self.parts:
      comp = by_id.get(part.id, {"id": part.id, "type": part.kind})
      tech = part.technology or part.id
      comp["technology"] = tech
      if tech not in technologies:
        technologies[tech] = {"description": os.path.splitext(os.path.basename(part.stackup))[0] or tech}
      if part.kind == "die":
        if part.flipped:
          comp["orientation"] = "flip_chip"
        elif comp.get("orientation", "face_up") != "face_up":
          comp["orientation"] = "face_up"
        if part.bump:
          comp["connection"] = part.bump
        else:
          comp.pop("connection", None)
      components.append(comp)
    # what is neither interposer nor die, e.g. a substrate
    components += [c for c in old if c.get("id") not in self.file_parts and self.part(c.get("id")) is None]
    doc["components"] = components
    stacks = self._connection_stacks(doc.get("connection_stacks"))
    if stacks:
      # before the components, where the KiCad plug-in puts them
      doc = {key: value for key, value in doc.items() if key not in ("connection_stacks", "components")}
      doc["connection_stacks"], doc["components"] = stacks, components
    return doc

  def _connection_stacks (self, old):
    """The connection_stacks of the .chiplet file: those of the file, and the bumps the dies use with the heights
       of the window, so that other tools (chiplet-studio) put the dies at the same height"""
    stacks = dict(old) if isinstance(old, dict) else {}
    methods = self.bump_data().get("methods", {})
    for name in dict.fromkeys(die.bump for die in self.dies if die.bump):
      layers = [{key: layer[key] for key in ("name", "material", "height", "diameter") if key in layer}
                for layer in methods.get(name, {}).get("connection_stack", {}).get("layers", [])]
      if not layers or _stack_layers(stacks.get(name)) == _stack_layers({"layers": layers}):
        continue
      entry = dict(stacks[name]) if isinstance(stacks.get(name), dict) else {}
      entry.setdefault("description", methods[name].get("description") or name)
      entry["layers"] = layers
      stacks[name] = entry
    return stacks

  def file_bump_heights (self, name):
    """The heights of the layers of a bump type in the .chiplet file, if they are other than the window's and the
       layers are the same; else None"""
    ours = _stack_layers({"layers": self.bumps().get(name, [])})
    theirs = _stack_layers((self.document.get("connection_stacks") or {}).get(name)
                           if isinstance(self.document.get("connection_stacks"), dict) else None)
    if not ours or not theirs or ours == theirs or [l[0] for l in ours] != [l[0] for l in theirs]:
      return None
    return [height for _, height in theirs]

  def use_file_bump_heights (self, name):
    """Take the bump heights of the .chiplet file"""
    heights = self.file_bump_heights(name)
    if heights is not None:
      original = [float(layer["height"]) for layer in
                  self._bumps.get("methods", {}).get(name, {}).get("connection_stack", {}).get("layers", [])]
      if original == heights:
        self.bump_heights.pop(name, None)
      else:
        self.bump_heights[name] = heights

  @staticmethod
  def _stackup_wanted (text, part):
    """The problem of a part without a stackup, with the stackups of gds2palace for its technology: one of them is
       offered as the fix (use_stackup), several are the value of the "stackup" fix (the GUI's menu has them on
       top). Never chosen without the user: the file's name says nothing about its thickness or model."""
    found = composer.stackups_for(part.technology)
    if found:
      text += f" gds2palace has {_names(found)}."
    if len(found) == 1:
      return Problem(text, part.id, "use_stackup", found[0])
    return Problem(text, part.id, "stackup", found or None)

  def check (self):
    """Problems that show without building the stackup."""
    found = []
    if not self.dies:
      found.append(Problem("There is no die on the interposer yet.", fix="add_die"))
    asked = set()          # in an assembly from KiCad, ask once per technology
    for part in self.parts:
      if part.stackup:
        try:
          read_stack(part.stackup, part.variables)
        except AssemblyError as e:
          found.append(Problem(f"{part.id}: {e}.", part.id, "stackup"))
      elif self.foreign and part.technology:
        if part.technology not in asked:
          asked.add(part.technology)
          users = [p.id for p in self.parts if p.technology == part.technology and not p.stackup]
          found.append(self._stackup_wanted(
              f"The technology {part.technology} needs a stackup file (for {', '.join(users)}).", part))
      else:
        name = "The interposer" if part.kind == "interposer" else part.id
        found.append(self._stackup_wanted(f"{name} needs a stackup file.", part))

    bumps, materials = self.bumps(), self.materials()
    missing = {}
    layers = {}
    compared = set()        # bump types compared with the .chiplet file
    for die in self.dies:
      if not die.bump:
        if die.flipped:
          found.append(Problem(f"{die.id} is a flip chip without bumps. It lies directly on the interposer.",
                               die.id, "bump", error=False))
        continue
      if die.bump not in bumps:
        stacks = self.document.get("connection_stacks") or {}
        known = (" The .chiplet file has their height, but not their GDS layers."
                 if isinstance(stacks, dict) and die.bump in stacks else "")
        found.append(Problem(f"{die.id} uses bumps of the type {die.bump}, which the window does not know.{known} "
                             f"Load the bump file (interconnect_methods.json) that describes them, for example "
                             f"from the PDK of the interposer.", die.id, "bump_file"))
        continue
      if not die.flipped:
        found.append(Problem(f"{die.id} is mounted face up, but has bumps. They go through its silicon.",
                             die.id, "bump", error=False))
      found += self._check_file_bumps(die, compared)
      if sum(layer["height"] for layer in bumps[die.bump]) > 0:
        for name in self.materials_of(die):
          if name not in materials:
            missing.setdefault(name, die.id)
        number = self.underfill_layer_of(die)
        if number in layers:
          found.append(Problem(f"{layers[number]} and {die.id} use the same GDS layer {number} for the outline of "
                               f"their underfill.", die.id, "underfill_layer"))
        layers[number] = die.id
    for name, die_id in missing.items():
      text = f"The bump material {name} has no conductivity yet." if name != UNDERFILL \
          else "The underfill has no permittivity yet."
      found.append(Problem(text, die_id, "material", name))
    return found

  def _check_file_bumps (self, die, compared):
    """A hint if the .chiplet file has other bump heights for the bumps of a die than the window"""
    stacks = self.document.get("connection_stacks")
    if die.bump in compared or not isinstance(stacks, dict) or die.bump not in stacks:
      return []
    compared.add(die.bump)
    ours, theirs = _stack_layers({"layers": self.bumps()[die.bump]}), _stack_layers(stacks[die.bump])
    if not theirs or ours == theirs:
      return []
    heights = self.file_bump_heights(die.bump) is not None
    text = (f"The .chiplet file has other heights for the bumps {die.bump} ({_heights_text(theirs)}) than the "
            f"window ({_heights_text(ours)})." if heights else
            f"The .chiplet file has other layers for the bumps {die.bump} ({_heights_text(theirs)}) than the "
            f"bump file ({_heights_text(ours)}).")
    text += " The model uses the window's, and a .chiplet file saved here gets them."
    return [Problem(text, die.id, "bump_heights" if heights else "", die.bump, error=False)]

  def build (self):
    """Combine the stackups.
    Returns:
        Result
    """
    problems = self.check()
    if any(p.error for p in problems):
      return Result(problems)
    warnings, info = [], {}
    try:
      with _reader_errors("The combined stackup"):
        tree = composer.compose(
            self.to_document(), {p.technology or p.id: p.stackup for p in self.parts},
            self.bump_data(), self.material_data(),
            attach_map={d.id: self.attach_of(d) for d in self.dies},
            boundary_layer_map={d.id: self.underfill_layer_of(d) for d in self.dies},
            variable_overrides={p.id: dict(p.variables) for p in self.parts if p.variables},
            outline_layers={p.id: p.outline_layer for p in self.parts if p.outline_layer},
            warnings=warnings, info=info)
        ET.indent(tree, space="  ")
        materials, dielectrics, metals = stackup_reader.parse_substrate(copy.deepcopy(tree.getroot()))
    except (ComposeError, AssemblyError) as e:
      return Result(problems + [Problem(f"{e}.")])
    problems += self._check_layers(info)
    problems += self._check_thickness()
    problems += [Problem(text, error=False) for text in warnings if "dimensions.thickness" not in text]
    problems += [Problem(text, error=False)
                 for text in dielectrics.find_z_overlaps() + dielectrics.find_missing_chiplet_boundary_warnings()]
    return Result(problems, tree, info, materials, dielectrics, metals)

  def _check_layers (self, info):
    """The outline of an underfill on a GDS layer that is something else, too."""
    used = {}
    for part_id, part in info.items():
      for layer in part["layers"]:
        used.setdefault(layer["gds"], f"{layer['name']} of {part_id}")
      for _, number in part["outlines"]:
        used.setdefault(number, f"the outline of {part_id}")
      for bump in part["bumps"]:
        used.setdefault(bump["gds"], "a bump")
    found = []
    for die in self.dies:
      number = info[die.id]["underfill_layer"]
      if number in used:
        found.append(Problem(f"The outline of the underfill of {die.id} is on GDS layer {number}, but this is also "
                             f"{used[number]}.", die.id, "underfill_layer"))
    return found

  def _check_thickness (self):
    """The thickness in the .chiplet file against that of the stackup."""
    found = []
    for part in self.parts:
      if part.thickness <= 0:
        continue
      body = body_thickness(part.stackup, part.variables)
      if abs(body - part.thickness) > 1e-3:
        fix = "thickness" if self._variable_for_thickness(part) else ""
        found.append(Problem(f"{part.id} is {part.thickness:g} µm thick in the assembly file, but {body:g} µm "
                             f"in its stackup.", part.id, fix, f"{part.thickness:g}", error=False))
    return found

  def _variable_for_thickness (self, part):
    """(name, value) of the Variable that makes part as thick as the .chiplet file says, or None"""
    body = body_thickness(part.stackup, part.variables)
    for variable in stackup_variables(part.stackup):
      new = part.variables.get(variable.name, variable.value) + part.thickness - body
      if new <= 0 or (variable.minimum is not None and new < variable.minimum) \
              or (variable.maximum is not None and new > variable.maximum):
        continue
      try:
        if abs(body_thickness(part.stackup, {**part.variables, variable.name: round(new, 2)}) - part.thickness) <= 1e-3:
          return variable.name, round(new, 2)
      except AssemblyError:
        pass
    return None

  def use_thickness (self, part):
    """Make the part as thick as the .chiplet file says."""
    found = self._variable_for_thickness(part)
    if found:
      part.variables[found[0]] = found[1]

  def layout_state (self):
    """A digest of all of the assembly that its layout depends on: if it is the same, a saved layout fits"""
    data = ([dataclasses.asdict(p) for p in self.parts], self.layout_area, self._bumps, self._materials,
            self.extra_materials, self.bump_heights, self.simulation)
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:16]

  # -------------------- files ---------------------------

  def open (self, path):
    """Read a .chiplet file and its settings. If it cannot be read, nothing changes."""
    new = Assembly()
    new._read_document(path)
    settings = new.path + SETTINGS_SUFFIX
    if os.path.isfile(settings):
      new._apply_settings(_load_json(settings))
    self.__dict__ = new.__dict__

  def reload (self):
    """Read the .chiplet file again, e.g. after a new export from KiCad, and keep the settings."""
    settings, new = self._settings(), Assembly()
    new._read_document(self.path)
    new._apply_settings(settings)
    self.__dict__ = new.__dict__

  def _read_document (self, path):
    path = os.path.abspath(path)
    name = os.path.basename(path)
    try:
      doc = cfio.load(path)
      interposer = composer._pick_interposer_component(doc)
    except OSError as e:
      raise AssemblyError(f"{name} cannot be read: {e.strerror or e}")
    except ComposeError:
      raise AssemblyError(f"{name} must have exactly one interposer")
    except Exception as e:      # ChipletFormatError, YAML error, not a text file
      raise AssemblyError(f"{name} cannot be read: {e}")
    parts = []
    for comp in [interposer] + composer._pick_die_components(doc):
      orientation = comp.get("orientation") or "face_up"
      if orientation not in ("face_up", "flip_chip"):
        raise AssemblyError(f"{name}: {comp['id']} has the orientation {orientation}. "
                            f"Only face_up and flip_chip are possible.")
      parts.append(Part(str(comp["id"]), "interposer" if comp is interposer else "die",
                        str(comp.get("technology") or ""), flipped=orientation == "flip_chip",
                        bump=str(comp.get("connection") or ""),
                        thickness=_float((comp.get("dimensions") or {}).get("thickness")) or 0.0,
                        layout=_layout_path(comp, os.path.dirname(path)), cell=str(comp.get("top_cell") or ""),
                        position=_position(comp), rotation=_float((comp.get("rotation") or {}).get("z")) or 0.0,
                        anchor=str(comp.get("anchor") or "bbox_center")))
    if len({p.id for p in parts}) != len(parts):
      raise AssemblyError(f"{name} has two parts with the same name")
    self.path, self.document, self.parts, self.foreign = path, doc, parts, True
    self.file_parts = [p.id for p in parts]

  def changed (self):
    """True if the assembly is not what its .chiplet file says."""
    if not self.path or [p.id for p in self.parts] != self.file_parts:
      return True
    by_id = {c.get("id"): c for c in self.document["components"]}
    for part in self.parts:
      comp = by_id[part.id]
      if part.technology != str(comp.get("technology") or ""):
        return True
      if part.flipped != (comp.get("orientation") == "flip_chip") or part.bump != str(comp.get("connection") or ""):
        return True
    return False

  def needs_new_name (self):
    """True if the assembly can only be saved under a new name: it was never saved, or its file
       is not ours and the assembly was changed."""
    return not self.path or (self.foreign and self.changed())

  def save (self, path=None):
    """Write the settings file, and the .chiplet file unless it comes from somewhere else.
    Args:
        path (string): new name, default: the present one
    """
    path = os.path.abspath(path or self.path)
    same = bool(self.path) and _same_file(path, self.path)
    if same and self.foreign and self.changed():
      raise AssemblyError(f"{os.path.basename(path)} was not made here and stays as it is. Use another name.")
    try:
      if not (same and self.foreign):
        new_name = os.path.splitext(os.path.basename(path))[0]
        doc = self.to_document()
        if not self.document:
          doc["assembly"]["name"] = new_name
        self._keep_layouts(doc, os.path.dirname(path))
        text = cfio.dumps(doc)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
          f.write(text)
        self.path, self.document, self.foreign = path, doc, False
        self.file_parts = [p.id for p in self.parts]
        for part in self.parts:
          part.technology = part.technology or part.id
      with open(path + SETTINGS_SUFFIX, "w", encoding="utf-8", newline="\n") as f:
        json.dump(self._settings(), f, indent=2, ensure_ascii=False)
        f.write("\n")
    except OSError as e:
      raise AssemblyError(f"{path} cannot be written: {e.strerror or e}")

  def _keep_layouts (self, doc, folder):
    """The paths of the layout files in a .chiplet file that goes into another folder"""
    for comp in doc["components"]:
      part = self.part(comp.get("id"))
      if part and part.layout and not (comp.get("layout") and _same_file(_layout_path(comp, folder), part.layout)):
        comp["layout"] = _relative(part.layout, folder)

  def _settings (self):
    folder = os.path.dirname(self.path)
    parts = {}
    for p in self.parts:
      parts[p.id] = {"stackup": _relative(p.stackup, folder)}
      for key, default in (("variables", {}), ("attach", ""), ("underfill_layer", 0),
                           ("outline_layer", DEFAULT_OUTLINE_LAYER)):
        if getattr(p, key) != default:
          parts[p.id][key] = copy.copy(getattr(p, key))
      comp = next((c for c in self.document.get("components") or [] if c.get("id") == p.id), {})
      if p.layout and not (comp.get("layout") and _same_file(_layout_path(comp, folder), p.layout)):
        parts[p.id]["layout"] = _relative(p.layout, folder)
      if p.thermal_export:
        parts[p.id]["thermal_export"] = _relative(p.thermal_export, folder)
      if p.em_export:
        parts[p.id]["em_export"] = _relative(p.em_export, folder)
    data = {"description": "Settings of chiplet_xml_composer for the .chiplet file next to it",
            "version": SETTINGS_VERSION, "made_here": not self.foreign, "parts": parts}
    for key in ("bump_file", "material_file"):
      if getattr(self, key):
        data[key] = _relative(getattr(self, key), folder)
    if self.bump_heights:
      data["bump_heights"] = copy.deepcopy(self.bump_heights)
    if self.layout_area:
      data["layout_area"] = list(self.layout_area)
    if self.signal_bumps:
      data["signal_bumps"] = [list(point) for point in self.signal_bumps]
    if self.simulation != "em":
      data["simulation"] = self.simulation
    if self.saved_layout and self.saved_layout.get("path"):
      data["saved_layout"] = dict(self.saved_layout, path=_relative(self.saved_layout["path"], folder))
    if self.extra_materials:
      data["materials"] = copy.deepcopy(self.extra_materials)
    return data

  def _apply_settings (self, data):
    folder = os.path.dirname(self.path)
    self.foreign = not data.get("made_here", False)
    known = {}                      # technology -> stackup
    for part in self.parts:
      entry = data.get("parts", {}).get(part.id, {})
      part.stackup = _absolute(entry.get("stackup", ""), folder)
      part.variables = dict(entry.get("variables", {}))
      part.attach = entry.get("attach", "")
      part.underfill_layer = int(entry.get("underfill_layer", 0))
      part.outline_layer = int(entry.get("outline_layer", DEFAULT_OUTLINE_LAYER))
      part.layout = _absolute(entry.get("layout", ""), folder) or part.layout
      part.thermal_export = _absolute(entry.get("thermal_export", ""), folder)
      part.em_export = _absolute(entry.get("em_export", ""), folder)
      if part.stackup and part.technology:
        known.setdefault(part.technology, part.stackup)
    for part in self.parts:         # a die that was added in KiCad
      part.stackup = part.stackup or known.get(part.technology, "")
    if data.get("bump_file"):
      self.load_bump_file(_absolute(data["bump_file"], folder))
    if data.get("material_file"):
      self.load_material_file(_absolute(data["material_file"], folder))
    self.bump_heights = {k: list(v) for k, v in data.get("bump_heights", {}).items()}
    self.extra_materials = dict(data.get("materials", {}))
    area = data.get("layout_area")
    self.layout_area = tuple(float(v) for v in area) if area and len(area) == 4 else None
    self.signal_bumps = [[float(x), float(y)] for x, y in data.get("signal_bumps", [])]
    self.simulation = "thermal" if data.get("simulation") == "thermal" else "em"
    saved = data.get("saved_layout")
    self.saved_layout = (dict(saved, path=_absolute(saved["path"], folder)) if isinstance(saved, dict)
                         and saved.get("path") and saved.get("kind") in ("em", "thermal") else None)

  # -------------------- undo ---------------------------

  def snapshot (self):
    """Everything, for restore()"""
    return copy.deepcopy(self.__dict__)

  def restore (self, snapshot):
    self.__dict__ = copy.deepcopy(snapshot)


# -------------------- the result ---------------------------

def save_stackup (result, path):
  """Write the combined stackup of a Result."""
  try:
    result.tree.write(path, encoding="UTF-8", xml_declaration=True)
  except OSError as e:
    raise AssemblyError(f"{path} cannot be written: {e.strerror or e}")


def gds_table (result):
  """The GDS layers of the assembly layout.
  Returns:
      list of dict: "part", "layer" (its name in the combined stackup), "source_gds" (number in
        the part's own layout, or None), "gds" (number in the assembly layout), "datatype" (or None)
  """
  rows = []
  for part_id, part in result.info.items():
    def add (layer, source, gds, datatype=None):
      rows.append(dict(part=part_id, layer=layer, source_gds=source, gds=gds, datatype=datatype))

    for source, number in part["outlines"]:
      add("outline of the chip", source, number)
    # a derived layer is not drawn, but what it is made of is
    derived = {entry["gds"] for entry in part["derived"]}
    drawn = [layer for layer in part["layers"] if layer["gds"] not in derived]
    for layer in sorted(drawn, key=lambda l: l["source_gds"]):
      add(layer["name"], layer["source_gds"], layer["gds"], layer["datatype"])
    users = {}                            # what is made of a layer that is nothing by itself
    for entry in part["derived"]:
      for pair in entry["operands"]:
        if pair[1] not in derived and pair[0] not in {layer["source_gds"] for layer in drawn}:
          users.setdefault(pair, []).append(entry["name"])
    for (source, number), names in sorted(users.items()):
      add("for " + ", ".join(dict.fromkeys(names)), source, number)
    for bump in part["bumps"]:
      add(bump["name"], None, bump["gds"], bump["datatype"])
    if part["underfill_layer"] is not None:
      add("outline of the underfill", None, part["underfill_layer"])
  return rows
