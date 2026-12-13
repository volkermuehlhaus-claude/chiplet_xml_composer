# What's read from `.chiplet`, `interconnect_methods.json`, and `connection_materials.json`

`chiplet_xml_composer` reads only a narrow slice of the [`.chiplet` format](https://github.com/IHP-GmbH/chiplet-system-spec).
It also reads two separate sidecar files: `interconnect_methods.json`, a registry that has a
real counterpart in the `.chiplet` ecosystem, and `connection_materials.json`, a
`chiplet_xml_composer`-specific file that does not.

This document lists exactly what the tool reads from each file. It also lists what the tool
ignores. Some information is missing from all three files entirely. For that information, you
must use command-line flags instead.

See [`USAGE.md`](USAGE.md) for how to supply that missing information. See
[`HOW_IT_WORKS.md`](HOW_IT_WORKS.md) for what the tool does with what it reads.

Only want to use the tool? The [user guide](USAGE.md) is enough. The same fields as flat tables:
[notes for AI agents](FOR_AI_AGENTS.md#which-input-fields-are-read).

## What `.chiplet` actually is

The `.chiplet` format is a 3D assembly placement format. It describes where each die, interposer,
and substrate sits in a shared x/y/z frame. It describes how each die is mounted: its orientation
and interconnect method. It also names which technology and GDS layout each component uses.

The `.chiplet` format does not describe a die's own dielectric/metal z-stack. A gds2palace
stackup XML does that instead. Merging those stackup files is exactly what this tool does.

`chiplet_xml_composer`'s v1 scope is narrower than the whole `.chiplet` spec. Its command line
is a Z-stack merge only: it never reads or writes GDSII geometry, and it ignores every field
about where something sits in x/y:

- `position`
- `rotation`
- `anchor`
- `dimensions.width`
- `dimensions.height`

The window (`chiplet_xml_composer_gui`) does more: it reads each die's `layout` and `top_cell`,
places it at its `position`, `rotation` and `anchor`, and saves the layout of the whole assembly
next to the combined stackup (see [GUI.md](GUI.md)). It doesn't use `dimensions.width` and
`height` either: a die's size comes from its layout.

## What `connection_materials.json` actually is

`interconnect_methods.json` is a real concept from the `.chiplet` ecosystem: IHP publishes an
[example](https://github.com/IHP-GmbH/chiplet-system-spec/blob/main/examples/interconnect_methods.json)
of one. But that file, real or not, only ever *names* a material -
`layer_registry.<name>.material`, `methods.<id>.connection_stack.layers[].material` are both
just strings. It never carries a Conductivity or Permittivity for that name, and neither does
the `.chiplet` file itself.

`connection_materials.json` fills that gap, and it has no counterpart in the real ecosystem -
it's specific to `chiplet_xml_composer`. It exists because the alternative was worse: earlier
versions of this tool required a connection method's materials (a Cu-pillar bump's `CuPillar`,
say) to already be defined as a `<Material>` in one of the `--stackup` input files. That doesn't
fit - a bump/pillar material isn't physically part of either the interposer or the die being
joined - and it meant a real stackup XML ended up carrying material entries that were only ever
there to satisfy this tool, with no clear record of where their numbers came from. See
[`test_data/connection_materials.json`](../test_data/connection_materials.json) for the shape:
each entry names a `"type"` (`"Conductor"` or `"Dielectric"`), the matching property
(`"conductivity"` or `"permittivity"`/`"dielectric_loss_tangent"`), and a `"source"` string
recording where the value came from. For thermal (Elmer) models, an entry also needs
`"thermal_conductivity"` (W/mK). It is optional because EM models don't use it; a thermal model
of the combined stackup stops with a message if a material has none. A material that conducts
heat differently along the chip and through it, e.g. a bump layer filled with underfill, can
give `"thermal_conductivity_xy"` (lateral) and `"thermal_conductivity_z"` (vertical) instead of,
or in addition to, the one value.

## Read

| `.chiplet` field | Used for |
|---|---|
| `components[].id` | Key for `--attach`/`--boundary-layer` mappings, and for auto-generated names (`<id>_bondline`, `<id>_<layer-name>`). |
| `components[].type` | Selecting the one `interposer` component (the merge base) and every `die`/`die_array` component. See [Not read](#not-read-out-of-scope-for-v1) for `substrate`. |
| `components[].technology` | Key into `--stackup` to find that component's own stackup XML. |
| `components[].orientation` | `flip_chip` triggers outer-AIR stripping and z-mirroring. See [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md#flip-chip-z-reversal). `face_up` or absent is a direct, unflipped attach. Any other value (e.g. `face_down`) is an error, as `coord_frame_contract.md` section 2.4 requires. |
| `components[].dimensions.thickness` | Checked only: when it is non-zero, it is compared with the thickness of that component's stackup without AIR (both mean the body, Si + BEOL, in µm), and a difference is printed as a warning. `0` is the format's placeholder for "no data" and is not checked. It never sets a thickness; use `--variable` for that. |
| `components[].connection` | Key into `interconnect_methods.json`'s `methods` map. Builds a bridging Dielectric and via Layer(s) if the resolved stack has nonzero height. Absent or empty means a direct bond, with no bridging layer at all. |

| `interconnect_methods.json` field | Used for |
|---|---|
| `methods.<connection_id>.connection_stack.layers[].name` | Looked up in `layer_registry` for a GDS layer number. |
| `methods.<connection_id>.connection_stack.layers[].material` | The via Layer's `Material=`. This is only a name. The matching electrical properties are looked up in `connection_materials.json`, never in a `--stackup` XML - see below. |
| `methods.<connection_id>.connection_stack.layers[].height` | Each via layer's own z-extent, stacked from the interposer's top metal. The sum places the die's body per the `.chiplet` z-mounting rule (`coord_frame_contract.md` section 3.1); the bridging Dielectric is that sum minus the interposer's dielectric above its top metal. |
| `layer_registry.<name>.gds_layer` | The GDS layer of the bumps in the layout: an operand of the via Layer's `DerivedLayer`. See [The bumps of each die](HOW_IT_WORKS.md#the-bumps-of-each-die). |

| `connection_materials.json` field | Used for |
|---|---|
| `materials.<name>.type` | `"Conductor"` or `"Dielectric"`, becomes the synthesized `<Material Type="...">`. |
| `materials.<name>.conductivity` | Required when `type` is `"Conductor"`. Becomes `<Material Conductivity="...">`. |
| `materials.<name>.permittivity` | Required when `type` is `"Dielectric"`. Becomes `<Material Permittivity="...">`. |
| `materials.<name>.dielectric_loss_tangent` | Optional, only meaningful when `type` is `"Dielectric"`. Becomes `<Material DielectricLossTangent="...">` when present. |
| `materials.<name>.thermal_conductivity` | Optional, W/mK, for either `type`. Becomes `<Material ThermalConductivity="...">` when present. Needed for thermal (Elmer) models. |
| `materials.<name>.thermal_conductivity_xy`, `thermal_conductivity_z` | Optional, W/mK: the lateral and the vertical value. Become `ThermalConductivity.xy` and `ThermalConductivity.z` (stackup format 3.2). A direction without its own value uses `thermal_conductivity`. |
| `materials.<name>.color` | Optional. Becomes `<Material Color="...">` when present. |
| `materials.<name>.source` | Not read by the tool. It exists so a human can see where the value came from. Always fill it in anyway. |

## Not read (out of scope for v1)

- `position`, `rotation`, `anchor`, `dimensions.width`/`height`, by the command line: no XY placement
  or GDS assembly happens there. The window reads all of them but `width`/`height`, to place the
  dies' layouts. (`dimensions.thickness` is read for a check only, see above.)
  See the module docstring in `composer.py` for the scope statement.
- `technologies.<id>.stackup`. This is a path to a YAML layer-stackup file in IHP's own
  ecosystem. It uses a different schema than a gds2palace stackup XML. Use `--stackup` instead.
  That flag points at your own XML file for that technology id.
- `connection_stacks`. This is the `.chiplet` file's own optional, inlined version of a
  connection stack. Even when a `.chiplet` file self-contains this block, it never carries a GDS
  layer number. See the next section. `interconnect_methods.json` is the only source this tool
  reads for that. The window compares the heights with it and gives a hint when they differ. When it
  saves a `.chiplet` file, it writes this block for the bumps the dies use, so that other tools
  (chiplet-studio) put the dies at the same height.
- `interfaces[]`, `io_pads[]`, `netlist`, `flow`, `interposer.adapter`, `interconnect.adapter`.
  None of these affect a stackup merge.
- `type: substrate` components. These are silently skipped. This is not an error. Nothing in a
  gds2palace stackup XML models a package substrate or carrier separately from the interposer
  today.
- `type: die_array`. Treated exactly like a single `die`. One instance of that chiplet's own
  stackup is merged once. v1 has no XY placement to multiply an array across. Array `count` and
  `pitch` are not read.

## Not read: missing information

Three pieces of information are missing from all three files entirely. That is why `--attach`,
`--boundary-layer`, and `--connection-materials` exist as command-line flags. Nothing derives
them automatically.

- **Which Dielectric a die attaches to.** A `.chiplet` file has no field for this, within v1's
  scope. This would ordinarily fall out of x/y/z placement. This tool does not process
  placement. You must supply this via `--attach`.
- **The bridging Dielectric's own `Boundary=` GDS layer.** `interconnect_methods.json`'s
  `layer_registry` gives a GDS layer for each via/pillar metal layer. Nothing gives one for the
  dielectric that surrounds them, the bondline or underfill material. None of these name it:

  - The `.chiplet` file itself
  - `connection_stacks`
  - `interconnect_methods.json`'s `fab_anchors` block

  `fab_anchors` entries are UBM/passivation-opening markers on the interposer's own side. They
  are not an outline for the bonding material.

  You must supply this GDS layer via `--boundary-layer`.
- **A connection-stack material's electrical properties.** `interconnect_methods.json` names a
  via/pillar material (`CuPillar`, say). It never gives that name a Conductivity or a
  Permittivity. Neither does the `.chiplet` file. Neither does the bondline material named by
  `--bondline-material`. You must supply these via `--connection-materials`, a sidecar JSON file
  that is this tool's own invention - see [above](#what-connection_materialsjson-actually-is).
