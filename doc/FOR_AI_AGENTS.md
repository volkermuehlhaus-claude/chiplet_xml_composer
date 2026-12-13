# Notes for AI agents

For building a correct `chiplet_xml_composer` command from a `.chiplet` file, or tracing an
unexpected result. Designers: see the [user guide](USAGE.md).

## Building the command

This section is a compact reference for constructing a correct invocation programmatically -
from a `.chiplet` file and its sibling inputs, without a human filling in flags by hand. Read
[`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md) first if you need to know exactly which `.chiplet`/
`interconnect_methods.json` fields exist; this section assumes that and focuses on the
decision procedure.

### Procedure: constructing an invocation from a `.chiplet` file

1. **Parse `components[]`.** Exactly one entry must have `type: interposer` - if zero or more
   than one, this tool cannot handle the file (v1 limitation, not a fixable flag combination).
   Every entry with `type: die` or `type: die_array` needs the steps below; `type: substrate`
   entries are silently ignored (out of scope for v1, not an error).
2. **For every distinct `technology:` value** across the interposer and every die component,
   you need a stackup XML file path to pass as `--stackup TECH=PATH`. This is **not** the
   `.chiplet` file's own `technologies.<id>.stackup` field (a different YAML schema this tool
   never reads) - it must come from elsewhere: a mapping the caller already has, a convention
   (e.g. a file named `<technology>.xml` in a known directory), or a question back to whoever
   supplied the `.chiplet` file if no mapping is available. **Do not guess a path that doesn't
   exist** - `compose()` raises `ComposeError` naming the missing technology id, which is a
   clean, catchable signal that this mapping is the missing piece.
3. **For every die component, determine its attachment Dielectric** - `--attach COMPONENT_ID=NAME`,
   where `NAME` must be a real `<Dielectric Name="...">` in the interposer's own stackup XML.
   The `.chiplet` file itself does not name this (v1 has no XY placement to derive it from) - it
   must come from the same source as the stackup mapping (caller-supplied, or ask).
4. **Check every die component's `connection:` field.**
   - Absent or empty: no `--interconnect-methods`/`--connection-materials`/`--boundary-layer`
     needed for that die - it bonds directly to its `--attach` target.
   - Present: you need an `interconnect_methods.json` file path (`--interconnect-methods`,
     passed once, shared across all dies) whose `methods` map contains that `connection:` id,
     and whose `layer_registry` map has an entry (with `gds_layer`) for every name in that
     method's `connection_stack.layers[]`. `--interconnect-methods` is required as soon as
     `connection:` is used at all, even for one that turns out to resolve to zero height -
     nothing else can tell you that. If (and only if) the resolved `connection_stack` has
     nonzero total height, that die also needs `--boundary-layer COMPONENT_ID=<gds-layer-number>`
     - a value that must come from the caller (nothing in either input file names it; see
     [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md#not-read-missing-information) for why) - and a
     `--connection-materials` sidecar path (see step 6; unlike `--interconnect-methods`, this one
     is *not* needed for a connection: that resolves to zero height). A nonzero total height also
     needs a real, non-`Type="sheet"` conductor `<Layer>` somewhere in the interposer's own
     stackup, and another in this die's own stackup - the stack starts on the interposer's top
     metal and ends on the die's bottom metal, and the die's body starts at the interposer's top
     metal + the stack's total height. That total must exceed the interposer's dielectric above its
     top metal. See [`HOW_IT_WORKS.md`](HOW_IT_WORKS.md#connection-stack-z-mounting).
5. **Check `orientation:`** on each die. `flip_chip` mirrors that die's own z-stack around its
   own current topmost surface. If its stackup XML has an outer `AIR` Dielectric (topmost or
   bottommost by resolved z), that's stripped first and the surface under it becomes the pivot;
   if it doesn't, the die's own real outermost Dielectric is the pivot instead - either way
   works, no `AIR` Dielectric is required. `face_up` (or absent) needs nothing extra. Any other
   value is a `ComposeError`; a die mounted face-down is `flip_chip`, never `face_down`.
6. **Every Material a `connection_stack` layer names, and `--bondline-material` (default
   `"Underfill"`), must have an entry in the `--connection-materials` sidecar's `"materials"`
   map - never in a `--stackup` input file.** These materials are not physically part of either
   piece being joined, so `chiplet_xml_composer` never looks for them there; it only accepts
   them from `--connection-materials`, and refuses to run rather than invent a property. If
   you're generating or selecting a `--connection-materials` file yourself and one of these
   materials is missing, add a `"name": {"type": "Conductor", "conductivity": ...}` (or
   `"Dielectric"`/`"permittivity"`) entry to its `"materials"` map. A same-named `<Material>`
   already present in a `--stackup` file is treated as a collision, not a fallback source - see
   [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md) for why this file is kept separate from
   `interconnect_methods.json`.
7. **Compose the command** (or call `compose()` directly, see the [Python API](REFERENCE.md#python-api)) with one `--stackup`/`--attach` per technology/die and one
   `--interconnect-methods`/`--connection-materials`/`--boundary-layer` set only where step 4
   required it.

### Flag grammar (compact)

```
--chiplet-file <path>                          (exactly one)
--stackup <technology_id>=<path>               (one per distinct technology used)
--attach <component_id>=<dielectric_name>      (one per die/die_array component)
--interconnect-methods <path>                  (zero or one; required iff any connection: is used)
--connection-materials <path>                  (zero or one; required iff some connection_stack resolves nonzero)
--boundary-layer <component_id>=<gds_layer>    (one per die whose connection_stack has nonzero height)
--outline-layer <component_id>=<gds_layer>     (zero or more; for parts whose stackup XML has no Boundary)
--bondline-material <name>                     (zero or one; default "Underfill")
--variable <component_id>:<name>=<number>      (zero or more; one per overridden Variable)
-o <path>                                       (exactly one)
```

All `KEY=VALUE` flags split on the first `=` only; a component id or technology id containing
`=` is not supported.

### Machine-checkable outcome

- **Exit code 0** = success. Stdout's last lines are always:
  `  detected N chiplet(s): [...]` then either `  no z-overlaps, no missing chiplet boundaries`
  or one or more `  WARNING: <text>` lines from those checks, followed by one `  WARNING: <text>`
  line per finding of the composition itself (a `dimensions.thickness` that doesn't match its
  stackup, an override that has no effect). All are non-fatal - the file was still written; treat
  them as findings to surface, not as a failure.
- **Exit code 1** = failure. Stdout contains exactly one `ERROR: <message>` line; no output file
  is written. Every message is a complete, self-contained description of the one missing/wrong
  input (see the [error list](REFERENCE.md#error-messages) for the exact
  strings) - parse it for the missing key (technology id, component id, material name, method
  id) rather than pattern-matching the whole sentence, since wording may be refined over time.
- Calling `compose()` directly (Python API) raises `chiplet_xml_composer.ComposeError` with the
  same message instead of printing/exiting - prefer this over shelling out when already in
  Python, since it's a normal catchable exception.
- **No side effects on failure or on the inputs**: `compose()` never writes anything itself
  (the caller's own `.write()` call is the only place output is produced) and never mutates the
  `.chiplet`/stackup/`interconnect_methods.json` files it reads. Re-running with corrected flags
  after a `ComposeError` is always safe.

## Which input fields are read

Flat reference for the command line and `compose()`: for every field below, "yes" means they read it, "no" means
it's parsed by `chiplet_format_io`/`json.load` but not used there, and "n/a" means it's structurally irrelevant here
(e.g. a field of a block type that's skipped entirely). "window" means only the window (`chiplet_xml_composer_gui`)
uses it: it places each die's layout and saves the assembly's layout (`layout.py`, see [GUI.md](GUI.md)).

### `.chiplet` fields

| Field | Read? | Notes |
|---|---|---|
| `format_version` | indirectly | Validated by `chiplet_format_io.load()` before this tool sees the document; not inspected again here. |
| `assembly.*` | no | Purely descriptive; never consulted. |
| `technologies.<id>.description` | no | |
| `technologies.<id>.layer_properties` | no | |
| `technologies.<id>.stackup` | **no - common mistake** | This is a YAML path in a different schema. Do not pass it as `--stackup`; find or ask for an XML stackup file instead. |
| `technologies.<id>.dbu` | no | |
| `components[].id` | yes | Required; used as the key for `--attach`/`--boundary-layer` and for generated element names. |
| `components[].type` | yes | Only `"interposer"` (exactly one required) and `"die"`/`"die_array"` are acted on. `"substrate"` and anything else is silently skipped. |
| `components[].technology` | yes | Key into `--stackup`. If absent or not in the `--stackup` map, `compose()` raises `ComposeError` naming it. |
| `components[].anchor` | window | Which point of the die is at `position`: `bbox_center` or `gds_origin`. |
| `components[].layout`, `top_cell` | window | The die's GDS file and cell, placed in the assembly's layout. `cells` is not read. |
| `components[].position` | window | x, y of the die in the assembly's layout. |
| `components[].rotation` | window | `z` only, in degrees. |
| `components[].orientation` | yes | `"flip_chip"` triggers z-reversal; `"face_up"`, absent or null means no reversal. Any other value, `"face_down"` included, raises `ComposeError`: the canonical values are only `face_up` and `flip_chip` (`coord_frame_contract.md` section 2.4), and a face-down die is written `flip_chip`. |
| `components[].connection` | yes | Falsy (absent, `None`, `""`) means "no bridging layer, direct bond." A non-empty value must resolve in `interconnect_methods.json`. |
| `components[].dimensions.width` / `.height` | no | |
| `components[].dimensions.thickness` | check only | Non-zero: compared with the stackup's thickness without AIR, after any `--variable` override; more than 1 nm apart gives a `WARNING:` line (CLI) or a warning in `compose(warnings=...)`. Never used as a value. |
| `components[].attachment_surface_z` | no | |
| `components[].io_pads` | no | |
| `components[].metadata` | no | |
| `components[].array` | no | Even for `type: die_array`; the array is not expanded. |
| `connection_stacks` (top-level) | window | Never read for the merge, inlined or not - see [CHIPLET_FORMAT.md](CHIPLET_FORMAT.md) for why. The window compares the heights with the bump file (a hint, fix **Use the file's heights**) and writes the block for the bumps the dies use when it saves a `.chiplet` file. |
| `interposer`, `interconnect` (top-level adapter blocks) | no | |
| `interfaces[]` | no | |
| `netlist` | no | |
| `flow` | no | |
| `_metadata` | indirectly | An intermediate file (`finalize_required: true`) is refused by `chiplet_format_io.load()` itself, before this tool runs. |

### `interconnect_methods.json` fields

This file's own top-level schema (`schema_version`, `pdk`, `description`, `default_method`,
`default_connection_library`, `fab_anchors`) is not defined by `.chiplet` itself - it's a
separate registry this tool expects to find `methods` and `layer_registry` maps in, in the exact
shape of [`test_data/interconnect_methods.json`](../test_data/interconnect_methods.json).

| Field | Read? | Notes |
|---|---|---|
| `methods.<id>.connection_stack.layers[].name` | yes | Looked up in `layer_registry`; `ComposeError` if missing there. |
| `methods.<id>.connection_stack.layers[].material` | yes | A name only. Must resolve in `--connection-materials`, or `ComposeError`. Must **not** also exist as a `<Material>` in any `--stackup` input - that's a collision, `ComposeError`, not a fallback source. |
| `methods.<id>.connection_stack.layers[].height` | yes | Each via layer's own z-extent, stacked from the interposer's top metal; the sum places the die's body (`coord_frame_contract.md` 3.1), and the bondline `Thickness=` is that sum minus the interposer's dielectric above its top metal. |
| `methods.<id>.connection_stack.layers[].diameter` | no | Read into the internal per-layer dict but not used: the bumps are the shapes drawn on `gds_layer` in the layout (see below), with their drawn size. |
| `layer_registry.<name>.gds_layer` | yes | The layer the bumps are drawn on. Each die's bumps are a `<DerivedLayer>`: the shapes on this layer AND the die's underfill outline (`--boundary-layer`), on a free layer number; the via `<Layer>` is on that number. |
| `layer_registry.<name>.gds_datatype` | window | Not written to the stackup: the operand has no `Datatype`, so gds2palace reads the bumps from the model's `purpose` datatypes. The window looks for the bumps on this datatype, else on datatype 0, and saves them on datatype 0. |
| `layer_registry.<name>.material`, `.purpose` | no | The *method's* own `layers[].material` is used instead, not the registry entry's. |
| Anything else (`fab_anchors`, `default_method`, `pitch_rules`, `fab_params`, `adapter`, ...) | no | |

### `connection_materials.json` fields

This file is not part of the `.chiplet` ecosystem at all - see
[What `connection_materials.json` actually is](CHIPLET_FORMAT.md#what-connection_materialsjson-actually-is). Required only when at least one component
declares a non-empty `connection`.

| Field | Read? | Notes |
|---|---|---|
| `materials.<name>.type` | yes | `"Conductor"` or `"Dielectric"`. Anything else, or absent, is `ComposeError`. |
| `materials.<name>.conductivity` | yes, if `type == "Conductor"` | `ComposeError` if `type` is `"Conductor"` and this is absent. |
| `materials.<name>.permittivity` | yes, if `type == "Dielectric"` | `ComposeError` if `type` is `"Dielectric"` and this is absent. |
| `materials.<name>.dielectric_loss_tangent` | yes, if present | Optional even for a Dielectric. |
| `materials.<name>.thermal_conductivity` | yes, if present | Optional, W/mK, any `type`. Written as `ThermalConductivity=`. Without it, an EM model works and a thermal model of the output does not. |
| `materials.<name>.thermal_conductivity_xy`, `thermal_conductivity_z` | yes, if present | Optional, W/mK, any `type`. Written as `ThermalConductivity.xy=` and `ThermalConductivity.z=`; the output then has `schemaVersion="3.2"`. |
| `materials.<name>.color` | yes, if present | Optional. |
| `materials.<name>.source` | no | Documentation only; not read by `compose()`. Fill it in anyway. |
| `description` (top-level) | no | Documentation only. |

### Checklist before invoking, for an agent parsing a `.chiplet` file cold

1. `len([c for c in components if c["type"] == "interposer"]) == 1` - else this file can't be
   composed with v1 at all.
2. For each `technology` value seen across all components: do you have an XML stackup file for
   it? (Never `technologies.<id>.stackup` - see above.)
3. For each `die`/`die_array` component: do you have an attachment Dielectric name for it? (Not
   in the file - external knowledge or a question back to the requester.)
4. For each `die`/`die_array` component with a non-empty `connection`: do you have
   `interconnect_methods.json`, does its `methods` map contain that id, and does every one of
   that method's `connection_stack.layers[].name` appear in `layer_registry` with a `gds_layer`?
   This much is needed unconditionally - even a `connection:` that turns out to resolve to zero
   total height needs `interconnect_methods.json` to determine that.
5. Sum that method's resolved `connection_stack.layers[].height`. If, and only if, that total is
   nonzero: do you have a `--boundary-layer` value for that component (never in either file -
   external knowledge or a question back to the requester), and for each connection_stack
   layer's `material` plus `--bondline-material` (default `"Underfill"`), do you have a
   `--connection-materials` file that defines that name under `materials`? (A same-named
   `<Material>` already present in a `--stackup` XML does **not** satisfy this - that's a
   collision, `ComposeError`.) A zero-height `connection:` needs neither `--boundary-layer` nor
   `--connection-materials` - no bondline is ever created for it.

## The algorithm

Ordered algorithm, one die at a time (matches the narrative in [HOW_IT_WORKS.md](HOW_IT_WORKS.md) 1:1; use this if you're
tracing an unexpected output back to a specific step):

```
parse interposer stackup XML -> base_root
apply variable_overrides[interposer.id] to base_root's <Variable Value=>   # ComposeError on an
                                                                         # unknown name
(base_materials, base_dielectrics, base_metals) = parse_substrate(base_root)
    # parsed once, before any die is processed - every die's own connection stack anchors to
    # this same original parse, never to a metal an earlier die in this run already added
strip_interposer_outer_air(base_root, base_dielectrics)
    # removes the <Dielectric> element that is topmost, Material AIR, and not the Reference= of
    # any other element (never a bottommost one: layers with absolute heights would not follow)
interposer_heights = zmin/zmax of every base_dielectrics and base_metals entry
bake_substrate_offset(base_root)
    # <Substrate Offset> != 0 or an "=" expression, and no <Layer Reference=>: add it to every
    # <Layer>'s Zmin and Zmax, remove <Substrate>; before clean_interposer_variables(), which
    # renames the Variables in the new expressions too
check_body_thickness(interposer, base_dielectrics)   # warning only
clean_interposer_variables(base_root, interposer.id)
    # used = names in every "=" attribute outside <Variables>, closed over the Variables'
    # own "=" Values; drop every other Variable (and <Variables> if empty); rename each kept
    # one to <id>_<name> (first free variant) in its Name= and in every "=" attribute
renamer = NameRenamer(base_root)   # seeds name sets + used GDS layers from base_root
added_connection_material_names = {}   # shared across every die in this compose() run

# topmost_metal(metals)/bottommost_metal(metals), called below:
#   candidates = [m for m in metals.metals if not m.is_sheet]   # Type="sheet" is never a real pad
#   raise ComposeError if candidates is empty
#   return max(candidates, key=zmax) / min(candidates, key=zmin)

# ensure_connection_material(name), called below:
#   if name in added_connection_material_names: return          # already synthesized, reuse it
#   if name in renamer.material_names: raise ComposeError        # collision with a --stackup Material
#   entry = connection_materials["materials"].get(name)
#   if entry is None: raise ComposeError                         # not defined in --connection-materials
#   build <Material Name=name Type=entry.type ...> from entry, append to base_root's <Materials>
#   renamer.material_names.add(name); added_connection_material_names.add(name)

for each die component (in .chiplet components[] order):
    chip_root = parse(stackup_map[die.technology])
    apply variable_overrides[die.id] to chip_root's <Variable Value=>   # before any resolving
    (materials, dielectrics, metals) = parse_substrate(chip_root)

    strip_outer_air_dielectrics(dielectrics)
    check_body_thickness(die, dielectrics)   # warning only
    # removes dielectrics.dielectrics entries where (is_top or is_bottom) and material == "AIR"
    # no-op if none qualify - an outer AIR dielectric was never required to exist, only removed
    # if present, so the flip_chip branch below never checks or depends on this having done
    # anything

    if die.orientation not in (None, "face_up", "flip_chip"): raise ComposeError
    if die.orientation == "flip_chip":
        pivot = max(d.zmax for d in dielectrics.dielectrics)
        reverse_stackup_z_order(dielectrics, metals, pivot)
        # new_zmin = 2*pivot - old_zmax ; new_zmax = 2*pivot - old_zmin, for every
        # dielectric AND every metal; thickness is invariant under this transform

    renamer.start_chiplet(chip_root, its outline layer)     # computes + reserves gds_offset
    current_ref, current_edge = attach_map[die.id], "Top"

    if die.connection:
        stack = resolve_connection_stack(interconnect_methods, die.connection)
        total_height = sum(layer.height for layer in stack)
        if total_height > 0:
            boundary = boundary_layer_map[die.id]            # KeyError -> ComposeError
            if connection_materials is None:                 # loaded lazily, only here - a
                                                               # connection_stack resolving to
                                                               # zero height never reaches this
                                                               # line and never needs the file
                if connection_materials_path is None: raise ComposeError
                connection_materials = load(connection_materials_path)
            ensure_connection_material(bondline_material)    # see below; ComposeError on collision
                                                               # or missing --connection-materials entry
            # z-mounting per coord_frame_contract.md 3.1: stack starts on the interposer's top
            # metal, die body starts at that metal + total_height - see "Connection-stack
            # z-mounting" above
            attach_dielectric = base_dielectrics.get_by_name(current_ref)  # ComposeError if None
            interposer_top_metal = topmost_metal(base_metals)              # excludes Type="sheet"
            chip_bottom_metal = bottommost_metal(metals)                   # this die's own, post-flip
            gap_below_attach = attach_dielectric.zmax - interposer_top_metal.zmax
            metal_offset_in_die = chip_bottom_metal.zmin - min(dielectrics.dielectrics, key=zmin).zmin
            if total_height - gap_below_attach <= 0: raise ComposeError     # die inside interposer
            bondline = new Dielectric(Reference=current_ref, ReferenceEdge="Top",
                                       Thickness=total_height - gap_below_attach
                                                 + max(0, -metal_offset_in_die),   # pad sticks out of the body
                                       Boundary=boundary, Material=bondline_material)

            offset = -gap_below_attach                       # relative to the bondline's Bottom
            for i, layer in enumerate(stack):
                ensure_connection_material(layer.material)   # see below
                zmin = offset
                offset += layer.height
                zmax = offset + (max(0, metal_offset_in_die) if i == len(stack) - 1 else 0)
                new Layer(Type="VIA", Material=layer.material,
                          Layer=n, with n = first free number of layer.gds_layer + gds_offset (at least 1000), + 1000, ...,
                          Reference=bondline, ReferenceEdge="Bottom", Zmin=zmin, Zmax=zmax)
                new DerivedLayer(Layer=n, Operation="AND", Operands=[layer.gds_layer, boundary])
                # = the polygons on the bump layer inside this die's underfill outline; once per
                # gds_layer. Layouts draw bumps on layer.gds_layer, never on n.
            current_ref, current_edge = bondline, "Top"

    chip_variables = resolved <Variables> of chip_root   # never copied to base_root
    insert <!-- die.id: file resolved with its Variables name=value, ... --> after <Variables>
    for each <Table> in chip_root's <Tables>:
        resolve its "=" expressions with chip_variables
        if base_root has a Table with the same points named Name or Name_<digits>: share it
        else: append it to base_root's <Tables> (created if missing), renamed on collision

    copy every <Material> from chip_root -> base_root, renaming on collision, its "="
        expressions resolved with chip_variables, ThermalConductivityTable= set to the table's
        name in base_root

    for dielectric in sorted(dielectrics.dielectrics, key=zmin):        # bottom-to-top
        new Dielectric(Reference=current_ref, ReferenceEdge=current_edge,
                        Thickness=dielectric.thickness,
                        Boundary=dielectric.gdsboundary + gds_offset if set)
        current_ref, current_edge = <this new Dielectric's name>, "Top"

    for metal in sorted(metals.metals, key=zmin):                       # bottom-to-top
        if first metal:
            owner = dielectric whose [zmin, zmax) contains metal.zmin (fallback: lowest one)
            Reference=owner, ReferenceEdge="Bottom", base=owner.zmin
        else:
            Reference=<previous metal>, ReferenceEdge="Top", base=<previous metal>.zmax
        new Layer(Type=metal.type, Material=metal.material, Layer=metal.layernum + gds_offset,
                  Reference=..., ReferenceEdge=..., Zmin=metal.zmin - base, Zmax=metal.zmax - base)

    for each DerivedLayer in chip_root:
        copy it, "=" expressions resolved with chip_variables, Layer += gds_offset, every Operand/Layer += gds_offset, rename on collision

raise_schema_version(base_root)          # 3.0 for Reference, 3.2 for the 3.2 attributes
check_interposer_unchanged(base_root, interposer_heights)
    # parse_substrate(base_root) again; ComposeError if an interposer height differs by > 1e-6 um

return base_root (as an ElementTree)
```

### Failure points, mapped to the step that raises them

| Step | Raises `ComposeError` when |
|---|---|
| Technology lookup (any component) | `stackup_map` has no entry for `component.technology` |
| Attach lookup (each die) | `attach_map` has no entry for `component.id` |
| `variable_overrides` (before anything else) | a key is not the interposer's or a die's id, a variable name is not in that component's stackup, or a value is not a number |
| Orientation (each die) | `orientation` is neither `face_up` (or absent) nor `flip_chip` |
| `connection:` resolution | `die.connection` not in `interconnect_methods["methods"]`, or a `connection_stack` layer name not in `interconnect_methods["layer_registry"]` |
| Bondline construction | `total_height > 0` and `boundary_layer_map` has no entry for `component.id` |
| Bondline construction | `total_height` is not more than the interposer's dielectric between its top metal and `--attach`'s top (the die would sit inside the interposer) |
| Pad-to-pad anchor lookup | `--attach`'s target isn't a real `<Dielectric>` in the interposer's own stackup, or either `topmost_metal()`/`bottommost_metal()` finds zero non-sheet metals in the interposer's or this die's own stackup |
| Connection-material check (bondline and each via layer) | the named material has no entry in `connection_materials["materials"]`, or it collides with a same-named `<Material>` already present from a `--stackup` input |
| `--connection-materials` requirement (lazy - first time any component's own `connection_stack` resolves to nonzero height) | `--connection-materials` was not given. **Not** raised just because some component declares `connection:` - a zero-height one never reaches this check. |
| Component selection (once, before the loop) | `components[]` has zero or 2+ entries with `type == "interposer"` |
| Final check (once, after the last die) | gds2palace does not accept the combined stackup, or an interposer dielectric or layer is not at the height it has in its own file |

Nothing else in the pipeline raises `ComposeError` - nested XML/YAML/JSON structural problems
surface as whatever exception the underlying parser (`xml.etree.ElementTree`, `chiplet_format_io`,
`json`) raises for malformed input, except `.chiplet` load failures specifically, which
`_load_chiplet_file()` catches and re-raises as `ComposeError`.

### Idempotency and side effects

- `compose()` opens and reads every input file exactly once each; it never writes to them.
- `compose()` never writes to disk - only the caller's own explicit `.write()` (Python API) or
  the CLI's `main()` produces an output file.
- Running the same inputs through `compose()` twice produces byte-identical output (no random
  ordering, no timestamps, no reliance on filesystem iteration order - element order follows
  `.chiplet`'s own `components[]` order, and within a die, resolved-`zmin` order).
