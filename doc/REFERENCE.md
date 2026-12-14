# Reference

All options, error messages and the Python API. New here? Start with the [user guide](USAGE.md).

- [Window](#window)
- [Command line](#command-line)
- [Error messages](#error-messages)
- [Variables and thickness check](#variables-and-thickness-check)
- [Python API](#python-api)

## Window

```
chiplet_xml_composer_gui [FILE.chiplet]
```

See [The window](GUI.md). It needs PySide6 and setupEM: `pip install -e ".[gui]"`.

**Simulation: EM | Thermal**, at the top of the right column, says what **File > Save layout and stackup** saves the layout
for. It is kept per assembly in `NAME.chiplet.settings.json` (`"simulation": "thermal"`; EM when it is not there). It
decides:

| | EM | Thermal |
|---|---|---|
| Row on a die's page | **Devices**: the die's EM export (`<name>_portmap.json`) | **Heat sources**: the die's thermal export (`<name>_thermalmap.json`) |
| Kept in the settings file as | `parts.<die>.em_export` | `parts.<die>.thermal_export` |
| Default layout file name | `<assembly>_layout.gds` | `<assembly>_thermal.gds` |
| Written next to the layout | `.xml`, `.lyp` | `.xml`, `.lyp`, `.tsimcfg`, `_thermalmap.json` |
| Next | KLayout: ports, Export for EM; then **Split at the bumps...** | setupThermal |

The settings file also keeps the layout saved last: `"saved_layout": {"path", "kind" ("em" or "thermal"), "state"}`,
the path relative to the `.chiplet` file. `state` is a digest of everything the layout depends on
(`Assembly.layout_state()`: parts, marked area, bumps, materials, simulation). When the assembly is opened again with
the same state, Split at the bumps and Open in setupEM go on from that layout. The `.lyp` of an EM save lists the dies'
device ports (group "device ports"), so a new save asks only about ports drawn since.

Switching keeps both exports of each die; only the one shown changes. Both exports come from the KLayout plug-in
klayout_em_export, made on the die's own layout. How to make them:
[Devices of the dies, for EM](GUI.md#devices-of-the-dies-for-em) and
[Save the layout for a thermal model](GUI.md#save-the-layout-for-a-thermal-model).

**A die with an EM export** goes into the saved layout from it: the die's geometry as exported (the replaced devices'
shapes gone, a `REF_FOR_TRANSISTOR` patch under each), plus its device ports. The device ports get the free port
layers from 299 down, so the probe ports you draw in the assembly can take 201, 202, ... and come first in the
export. Each device port keeps its device: GDS property 202 (`device:<cell>@x,y:<terminal>`, the place in the
assembly, so a die placed twice gives two devices) and 205 (the pcell and its parameters), from which the assembly's
Export for EM writes the devices table of its port map. A die without an EM export goes in as drawn. After the save,
the window lists what was done, e.g. `U1: 1 device replaced by 2 ports`, and
`Without an EM export, devices as drawn: U2`.

**What the window writes into a `.chiplet` file**, besides the dies and how they are mounted:

- `connection_stacks`: the bump types the dies use, with the window's heights (from the bump file, or changed under
  **Bumps**). An entry of the file with the same heights stays as it is.
- `technologies`: a part's technology is `sg13g2`, `sg13cmos5l`, `intm4tm2`, `sky130` or `gf180mcu` when the
  stackup file's name has it (`SG13G2_FEM_200um.xml`), if no other stackup file has that name already; else the file's name.
  The names are those of chiplet-studio and the KiCad plug-in.

**Stackups for a technology.** The `.chiplet` file names a part's technology, not its gds2palace stackup file. A
part's page shows the technology (**Technology**). A stackup file is taken as one for it when the technology is one
of the words of its name, case ignored (`sg13g2`: `SG13G2_FEM_200um.xml`, not `SG13CMOS5L_200um.xml`). **Choose**
lists these files first, under "For sg13g2:", from the stackups of gds2palace and the recently used ones. The line at
the bottom names gds2palace's files for the technology; with exactly one, its button chooses it (**Use
IntM4TM2_FEM_250um.xml**), with several, it opens the menu. Nothing is chosen without a click. Python:
`composer.stackups_for(technology, paths=None)`, default the stackups of gds2palace.

If the file's `connection_stacks` has other heights for a bump type than the window, the window gives a hint:
`The .chiplet file has other heights for the bumps <type> (...) than the window (...). The model uses the window's, and
a .chiplet file saved here gets them.` **Use the file's heights** takes the file's. With other layers than the bump
file, the hint says `other layers` and has no button.

**The checks of a die's export.** A problem stops the save, and nothing is written; a note is shown after the save.
`<kind>` is EM or thermal.

| Message | | What to do |
|---|---|---|
| `<die>: <export> is not an export of the die's layout <file> as it is now (...)` | problem | Export the die again in KLayout: its layout changed after the export, or it is another layout. |
| `<die>: <export> is an export of <file>, not of the die's layout <file>` | problem | Choose the die's own export. |
| `<die>: <export> is an export of the cell <cell>, the assembly places <cell>` | problem | Export the cell that the assembly places. |
| `<die>: the layout <file> changed after its <kind> export <export>: export the die for <kind> again` | problem | As it says. |
| `<die>: <export> was exported with the stackup <file>, whose layers differ from those of the die's stackup <file>` | problem | Export the die with the stackup that the assembly uses for it. |
| `<die>: <export> is the export of a region of the die: export the whole die for EM` | problem (EM) | For EM, a region would cut the die's lines. Export the whole die. |
| `<die>: <export> is the export of a region of the die: the die's metal outside it is not in the assembly's thermal model` | note (thermal) | Fine if that is what you want. |
| `<die>: <export> does not say which layout it was made from (klayout_em_export before 0.9.0): ...` | note | Export again with a newer plug-in, then it is checked. |
| `<die>: <export> was made from a layout that was never saved: it cannot be checked` | note | Save the die's layout, then export again. |
| `<die>: <export> was made from <path>, which is not on this computer: it cannot be checked` | note | Make sure it is the die's current layout. |
| `<die>: the stackup <file> of <export> was not found: make sure it is the die's stackup` | note | As it says. |
| `<die>: <export> has ports that are not device ports (...): they are left out, add the ports of the assembly in its own layout` | note (EM) | The die's export needs only the replaced devices. Draw the probe ports in the assembly. |
| `<die>: <export> does not name the type of <device>: Create Circuit will guess it from the cell name` | note (EM) | An export of a plug-in before 0.9.0. Export the die again. |
| `<die>: <device> is outside the marked area: left out` | note (EM) | Fine: the device is not in the model. All of its ports are left out together. |
| `<die>: the marked area cuts through <device> (some of its ports are outside it). Mark an area with all of the device, or none of it.` | problem (EM) | Without a terminal, Create Circuit can't put the device back. Move the area's edge. |
| `Too many device ports: the port layers 201 to 299 are all taken` | problem (EM) | Save a smaller area. |
| `<export> was not found: choose an EM export of klayout_em_export (...)` | problem (EM) | Choose the `<name>_portmap.json` that Export for EM wrote. |
| `The layout <file> of the EM export <export> was not found` | problem (EM) | Keep the export's `.gds` next to its port map. |
| `For a thermal model, the dies' heat sources come from their thermal exports of the KLayout plug-in: choose them first (...)` | problem (thermal) | Choose at least one die's thermal export. |
| `For a thermal model, every bump material needs a thermal conductivity. <materials> has none: load a material file with thermal_conductivity (...)` | problem (thermal) | Load a bump materials file with `thermal_conductivity`, see [Other bumps](GUI.md#other-bumps). |

**File > Split at the bumps...** is on when the saved layout has a model exported for EM in KLayout
(`<layout>_em.simcfg`). It writes `<layout>_split.simcfg` (a setupEM pieces set) and `<layout>_split_pieces/` (per
chip `.gds`, `.xml`, `.simcfg`). Then it shows what was written and offers **Open in setupEM**, which opens setupEM
with the set. How to use it:
[Split the EM model at the bumps](GUI.md#split-the-em-model-at-the-bumps); the file format:
[HOW_IT_WORKS.md](HOW_IT_WORKS.md#em-split-at-the-bumps).

The split also writes `<layout>_split_portmap.json`: the exported model's port map (`<layout>_em_portmap.json`), as
the joined result has the same ports with the same numbers. With it, KLayout's **EM > Create Circuit from EM
Result...** puts the devices' PDK models back on the joined result, which it finds through
`<layout>_split.simcfg`. Without the exported model's port map, the split is made without it and says:
`<layout>_em_portmap.json was not found: without it, Create Circuit can't be used on the joined result (export the
assembly for EM again)`.

The split stops with one of these messages, and writes nothing (all checks come before the first file is written):

- `Mark at least one signal bump: it becomes the port between the pieces.`
- `The exported model has no bumps under a die: nothing to split.` - the bumps must be inside the underfill outline
  of their die.
- `No bump at x ..., y ... µm.` - a signal bump of an earlier split is no longer in the model. Click again.
- `Port N is on a bump layer: put it on a metal of a chip.`
- `Port N goes from one chip to another (...)` - after the split, the chips are in different models. Draw the port
  on the metal of one chip.
- `The signal bump at x ..., y ... µm has no <metal> of <chip> in its middle: a port needs metal on both sides.`
- `The stackup of the exported model has no bumps of <die>.` - the exported model is older than the assembly's
  bumps. Save the layout and export it again.
- `The exported model has no ports: add the probe ports in KLayout and export again.`
- `<layout>_em_portmap.json does not fit <layout>_em.simcfg (ports ... and ...): export the assembly for EM again` -
  the port map is of another export.

## Command line

```
chiplet_xml_composer --chiplet-file FILE --stackup TECH=PATH [--stackup TECH=PATH ...]
                      --attach COMPONENT_ID=DIELECTRIC [--attach COMPONENT_ID=DIELECTRIC ...]
                      [--interconnect-methods FILE]
                      [--connection-materials FILE]
                      [--boundary-layer COMPONENT_ID=GDSLAYER ...]
                      [--outline-layer COMPONENT_ID=GDSLAYER ...]
                      [--bondline-material NAME]
                      [--variable COMPONENT_ID:NAME=VALUE ...]
                      -o OUTPUT.xml
```

| Option | Needed | Meaning |
|---|---|---|
| `--chiplet-file` | always | The `.chiplet` assembly file. |
| `--stackup` | one per technology | `TECH=PATH`: the gds2palace stackup XML of a technology in the `.chiplet` file. (The `technology.stackup` field in the `.chiplet` file is a different format and is not used.) |
| `--attach` | one per die | `DIE=DIELECTRIC`: the dielectric of the interposer that the die goes on, e.g. `die1=Passive`. |
| `--interconnect-methods` | if a die has a `connection` | The bump types: heights and GDS layers. |
| `--connection-materials` | if a die is on bumps | The materials of bumps and underfill. Format: [connection_materials.json](CHIPLET_FORMAT.md#what-connection_materialsjson-actually-is). |
| `--boundary-layer` | one per die on bumps | `DIE=GDSLAYER`: the GDS layer with the outline of the underfill. Use a number that no stackup uses. The die's bumps must be inside this outline. |
| `--outline-layer` | no | `PART=GDSLAYER`: the GDS layer of the chip outline in this part's own layout, e.g. `die1=39`. Used for dielectrics that name no outline (`Boundary`) in the stackup. A die's number is shifted like its other layers: 39 becomes 1039. |
| `--bondline-material` | no | Name of the underfill material. Default: `Underfill`. |
| `--variable` | no | `PART:NAME=VALUE`, e.g. `die1:total_thickness=150`: changes a variable in the stackup of this die or of the interposer. See [below](#variables-and-thickness-check). |
| `-o`, `--output` | always | The combined stackup XML to write. |

A bump type with a total height of 0 counts as no bumps: it needs neither materials nor an
underfill layer.

## Error messages

An error stops the tool, and no file is written. The message starts with `ERROR:` and says what is
missing:

- `"Component "X" uses technology "Y", which has no --stackup mapping"` - add
  `--stackup Y=path/to/stackup.xml`. If gds2palace has stackup files whose name has the technology, the message
  ends with their paths: `. gds2palace has: .../SG13G2_FEM_200um.xml, ...`. Choose the right one: the name says
  nothing about the chip's thickness.
- `"Component "X" has no --attach mapping"` - add `--attach X=<dielectric-name>`. Name a real
  `<Dielectric Name="...">` in the interposer's own stackup XML.
- `"At least one component declares connection:, but no --interconnect-methods was given"` -
  add `--interconnect-methods path/to/interconnect_methods.json`. Required as soon as any
  component uses `connection:` at all, even one that turns out to resolve to zero height -
  nothing else can tell you that without this file.
- `"Component "X" needs a bridging Dielectric ... but no --connection-materials was given"` -
  add `--connection-materials path/to/connection_materials.json`. Unlike
  `--interconnect-methods`, this one is only required once some component's own
  `connection_stack` actually resolves to nonzero height - naming a zero-height `connection:`
  method needs `--interconnect-methods` to resolve, but never touches this file. See
  [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md) for the file's shape and why it's separate from
  `interconnect_methods.json`.
- `"connection: "X" is not a known method in this interconnect_methods.json"` - check the
  `methods` map in your `interconnect_methods.json`. Confirm the exact id spelling.
- `"connection_stack layer "X" ... has no entry in this interconnect_methods.json's
  layer_registry"` - every layer name a method's `connection_stack.layers[]` uses must also
  appear in the top-level `layer_registry` map, with a `gds_layer` number.
- `"Component "X" needs a bridging Dielectric ... but has no --boundary-layer mapping"` - add
  `--boundary-layer X=<gds-layer-number>`. This is only required when the resolved
  `connection_stack` has nonzero total height. A direct, zero-height bond needs no bondline and
  no boundary layer.
- `"Component "X" has --attach target "Y", which is not a Dielectric in the interposer stackup"` -
  a connection stack is placed relative to the interposer's own topmost metal and `--attach`'s
  top, so `--attach`'s target must be a real `<Dielectric Name="Y">` there - not a typo, and not a
  Layer name. See [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md#connection-stack-z-mounting).
- `"Component "X": connection: "Y" is H um high, but the interposer has G um of dielectric between
  the top of M ... - the die would sit inside the interposer"` - the stack starts on the
  interposer's top metal `M`, so it must be higher than the interposer's dielectric above that
  metal. Check the stack heights and the `--attach` Dielectric.
- `"... has no non-sheet metal Layer for a connection_stack to anchor to"` - a connection stack
  needs a real conductor `<Layer>` (not a `Type="sheet"` one) somewhere in the interposer's own
  stackup, and a real conductor `<Layer>` somewhere in this die's own stackup, to anchor its two
  outer ends to. Add one, or don't use `connection:` for a component whose stackup has none.
- `"Material "X" ... has no entry in this --connection-materials file's "materials" map"` -
  `chiplet_xml_composer` never invents electrical or thermal material properties. Add a
  `"X": {"type": "Conductor", "conductivity": ...}` (or `"Dielectric"`/`"permittivity"`) entry
  to your `--connection-materials` file's `"materials"` map.
- `"Material "X" ... collides with a Material of the same name already defined in an input
  stackup XML"` - a `--stackup` input file already defines a `<Material Name="X">` of its own.
  Rename one of them - either the entry in `--connection-materials`, or the one in the stackup
  XML.
- `"Component "X" has orientation: "Y" - only "face_up" (default) and "flip_chip" are valid"` -
  the `.chiplet` format knows only these two values. Write a die mounted face-down as
  `flip_chip`, not `face_down`.
- `"--variable X:...: no interposer or die component "X" in the .chiplet file"` - the component
  id must be the interposer's or a die's `id` from the `.chiplet` file.
- `"--variable X:N: the stackup of component "X" (...) has no Variable "N" (it has: ...)"` - use
  one of the listed names; a stackup without `<Variables>` has none to override.
- `"gds2palace cannot read the combined stackup, see its message above"` - nothing is written. The
  `ERROR:` line of gds2palace above it names the cause.
- `"Internal error: Layer "X" of the interposer is at z = ..."` - the interposer's dielectrics and
  layers must keep the heights from their own file, and one does not. This is a bug in the
  composer, please report it with the interposer stackup.
- `"Expected exactly one component with type: interposer, found N"` - v1 supports exactly one
  shared interposer per assembly. See
  [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md#not-read-out-of-scope-for-v1).

## Variables and thickness check

Both test stackups set their thickness with `<Variables>`: `total_thickness` is the body, Si +
BEOL. `--variable` changes such a variable for one component before its stackup is used:

```bash
chiplet_xml_composer ... --variable die1:total_thickness=150 --variable interposer:total_thickness=300 -o combined.xml
```

- **A die** is resolved with the new value, so all of its layers follow, including `LBE` and
  `BACKSIDEGND`. The combined file can't keep a die's variables working (see
  [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md#variables-and-thermal-tables)), so it records the values
  each die was resolved with in a comment, e.g.
  `<!-- die1: SG13G2_die.xml resolved with its Variables air_thickness=200, total_thickness=150 (override), bulk_thickness=130.12 -->`.
- **The interposer** keeps its variables in the combined file, renamed (`interposer_total_thickness`),
  and the override just sets their value there. You can still change it later in the file or
  with gds2palace's `variable_overrides`. Overriding one that the combined file no longer uses
  (e.g. `air_thickness`) prints a warning that it has no effect.

**Thickness check.** A `.chiplet` file can give each component's body thickness in
`dimensions.thickness` (µm, Si + BEOL; `0` means "no data"). When it is set, the composer compares
it with the stackup's thickness without AIR, after any override, and prints a warning if they
differ by more than 1 nm. It never changes a thickness by itself: correct the `.chiplet` file,
or override the stackup's variable.

## Python API

```python
from chiplet_xml_composer import compose, ComposeError

found = []
try:
    tree = compose(
        chiplet_path="assembly.chiplet",
        stackup_map={"intm4tm2": "interposer_IntM4TM2.xml", "sg13g2": "SG13G2_die.xml"},
        attach_map={"die1": "Passive"},
        interconnect_methods_path="interconnect_methods.json",   # only if any connection: is used
        connection_materials_path="connection_materials.json",   # only if a connection_stack resolves nonzero
        boundary_layer_map={"die1": 900},                        # only for dies with a bondline
        bondline_material="Underfill",                            # optional, this is the default
        variable_overrides={"die1": {"total_thickness": 150}},   # optional, per component
        outline_layers={"die1": 39},                              # optional, GDS layer of the chip outline
        warnings=found,                                           # optional list for warnings
    )
except ComposeError as e:
    print(f"could not compose: {e}")
else:
    import xml.etree.ElementTree as ET
    ET.indent(tree, space="  ")
    tree.write("combined.xml", encoding="UTF-8", xml_declaration=True)
```

`compose()` returns an `xml.etree.ElementTree.ElementTree`. Nothing is written to disk until you
call `.write()` yourself. The CLI does exactly this.

**Split at the bumps**, as the window does it, from a layout saved with `layout.save_layout()` and exported for EM
in KLayout (see [`tools/make_example_06.py`](../tools/make_example_06.py)):

```python
from chiplet_xml_composer import layout, split
from chiplet_xml_composer.assembly import Assembly

a = Assembly()
a.open("t582_assembly.chiplet")
a.set_stackup(a.part("interposer"), "interposer_IntM4TM2.xml")
a.set_stackup(a.part("U1"), "SG13G2_die.xml")
result = a.build()
model = layout.exported_model("t582_assembly.gds")       # t582_assembly_em.simcfg, from KLayout
bumps = split.model_bumps(result, model)                 # the bumps you can mark, with their centers
signal = [list(b.center) for b in bumps if abs(b.center[1] - 110) < 1]
done = split.split_model(a, result, model, signal, layout="t582_assembly.gds")
print(done.path, done.pieces, done.ports, done.notes)
```

**Save for EM with a die's EM export**, as **Simulation: EM** and the die's **Devices** row do it, before the probe
ports are drawn in KLayout:

```python
a.simulation = "em"                                       # "thermal": thermal=True below, and Part.thermal_export
a.part("U1").em_export = "chiplets/T582_die_rsil_em_portmap.json"   # the die's own Export for EM, after Replace All
result = a.build()
report = layout.save_layout(a, result, "t582_assembly.gds", area=(-10, -10, 1140, 230))
print(report["devices"], report["ports"], report["without"], report["notes"])   # see em.summary(report)
```

`save_layout()` returns `None` for an EM save without any EM export. It raises `AssemblyError` with the problems of
[the checks of a die's export](#window), all of them in one message.

`split_model()` raises `AssemblyError` with the messages above.
