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
  `--stackup Y=path/to/stackup.xml`.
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
