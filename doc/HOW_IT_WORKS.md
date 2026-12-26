# How it works inside

For developers: how the stackups are merged. Only want to use the tool? The
[user guide](USAGE.md) is enough. The same as compact pseudo code: [notes for AI
agents](FOR_AI_AGENTS.md#the-algorithm).

## Pipeline, one die at a time

`compose()` parses the interposer's stackup XML once. It then processes each die component in
turn. For each die, it appends new `<Dielectric>`, `<Layer>`, and `<Material>` elements directly
into the interposer's own tree.

Before the first die, the interposer's own `AIR` Dielectric at the top is removed. A standalone
interposer stackup has air above its passivation, on the very Dielectric the dies attach to.
Kept, it would sit beside every die as a second branch on that Dielectric, be detected as a
chiplet of its own, and overlap the dies. The air around the combined model comes from
gds2palace's `air_around` setting instead. An `AIR` Dielectric that another element references
is kept. So is air below the interposer: it is out of the dies' way, and without it the
dielectrics above would move down, but layers with absolute heights would not.

**A legacy interposer stackup** (`schemaVersion="2.0"`) has absolute layer heights and a
`<Substrate Offset>` that is added to all of them. The dies' layers use `Reference`, and
gds2palace does not accept an offset in the same file. So the offset is added to the heights of
the interposer's layers and the `<Substrate>` element is removed: every layer stays where it was.
If the offset or a height is an expression, the sum is written as an expression, so variables
keep working. A legacy die needs nothing: a die's heights are always resolved first. A stackup
that uses both an offset and `Reference` layers is not valid and is rejected by gds2palace.

After the last die, the combined stackup is read back once, and the heights of all interposer
dielectrics and layers are compared with the interposer's own file. A difference is an error:
the composer moves dies, never the interposer.

Here is what happens for each die:

1. **Parse the die's own stackup XML.** This uses `gds2palace.stackup_reader.parse_substrate()`,
   the same fully-resolving parse used everywhere else in gds2palace. By the time the next steps
   run, everything is already reduced to plain `zmin`/`zmax`/`thickness` floats. This includes
   `"="`-expressions, Reference/ReferenceEdge chains, and absolute positions.

2. **Strip the die's own outer AIR**, using `strip_outer_air_dielectrics()`. A standalone die's
   stackup XML conventionally has an `AIR` dielectric. It represents open space above or below
   the die's own physical body. Once the die is bonded to something else at that surface, that
   space is meaningless.

   This step only checks the stack's own topmost and bottommost Dielectric. It uses the
   resolved z, through the `is_top`/`is_bottom` flags the parse already set. It only removes a
   Dielectric if its Material resolves to the built-in `AIR` material.

   Removing it never shifts anything else. AIR is empty space. Nothing is positioned inside it
   that needs to move.

3. **Reverse the z-order for `orientation: flip_chip`**, using `reverse_stackup_z_order()`. A
   die mounted face-down needs its own internal z-stack mirrored. What was nearest its top
   surface, near the bond pads, now faces the interposer. What was nearest its bottom, the bulk
   silicon, ends up farthest away.

   The `.chiplet` format itself never specifies this. Per `coord_frame_contract.md` section
   2.4, `orientation: flip_chip` only defines an X-mirror of the GDS artwork plus a z-mounting
   offset. Reversing the die's own internal dielectric build order is a physical necessity.
   This tool has to handle it itself.

   The pivot is this stack's own current topmost surface, after step 2. If that die had an
   outer AIR dielectric, step 2 already removed it, so this is whichever real dielectric used to
   sit right under it. If the die never had one, this is simply that die's own real outermost
   dielectric - the same surface either way. An outer AIR dielectric was never required to
   exist for this to work; step 2 only removes one *if* present. Mirroring `[zmin, zmax]` for
   every Dielectric and every Layer around that one z-value preserves every element's own
   thickness exactly. It also flips which end is "up."

4. **Build the bridging Dielectric and via Layer(s)**, if `connection:` is set and resolves to a
   nonzero-height stack.

   One `<Dielectric>` is created, called the bondline. It is `Reference`d onto the `--attach`
   target's Top edge. It ends where the die's body starts, at the interposer's top metal plus
   the connection stack's total height (the `.chiplet` z-mounting rule), so it is thinner than
   the stack by the interposer's dielectric above that metal. It carries
   `Boundary=` from `--boundary-layer`. Its `Material=` is `--bondline-material` (default
   `"Underfill"`).

   One `<Layer Type="VIA">` is created per `connection_stack` entry. Each one sits on its own
   real GDS layer, from `interconnect_methods.json`'s `layer_registry`. Each one is embedded
   within the bondline's own z-range, not stacked on top of it. `interposer_IntM4TM2.xml`'s own
   `Metal4` works the same way: it sits embedded inside `SiO2`, using `Reference="SiO2"
   ReferenceEdge="Bottom"`. A bump or pillar physically sits inside its surrounding underfill,
   not above it.

   The via chain starts on the interposer's top metal, below the bondline's own Bottom, and its
   last layer reaches past the bondline's Top into the die, up to the die's own bottom metal, so
   the bump touches real pad metal on both sides. See
   [Connection-stack z-mounting](#connection-stack-z-mounting).

   Neither the bondline's material nor any via layer's material can come from a `--stackup`
   input file. A bump or pillar material, and the material bonding it in place, aren't
   physically part of either the interposer's or the die's own stackup - so this tool never
   looks for them there. It resolves both from `--connection-materials` instead, synthesizing a
   new `<Material>` element the first time each name is needed in this `compose()` run. See
   [Connection-material sourcing and deduplication](#connection-material-sourcing-and-deduplication).

   Each via is `Reference`d off the bondline's own Bottom edge. Its `Zmin=`/`Zmax=` are no
   longer simply `0` and the bondline's own thickness, though - see the next section. Going
   through the bondline (rather than referencing the attach point directly) keeps the via's
   Reference chain inside the chiplet's own subtree. See
   [Chiplet detection: branch points, not just attachments](#chiplet-detection-branch-points-not-just-attachments)
   for why that distinction matters.

   If `connection:` is absent, or resolves to zero total height, no bridging Dielectric is
   created at all. The die's own dielectric chain attaches directly to the `--attach` target.

5. **Reference-chain the die's own Dielectrics and Layers**, onto the bondline or onto the
   attach point directly. They are sorted bottom-to-top by resolved `zmin`.

   This is a fresh chain. It is built from each element's resolved name, material, and
   thickness. It does not try to preserve or translate the die's own original Reference graph.
   Steps 2 and 3 only maintain that graph at the resolved-object level anyway. See
   [Why a fresh chain, not a rewritten one](#why-a-fresh-chain-not-a-rewritten-one).

   A Layer is always Reference-chained. It never gets an absolute position. A Layer with no
   Reference at all is unconditionally treated as belonging to the shared interposer, by
   `detect_chiplet_groups()`. That would silently defeat chiplet-scoping for every metal in
   the die.

6. **Rename on collision, and shift GDS layer numbers.** Every Material, Dielectric, and Layer
   name this die introduces gets checked. The check is against every name already used, by the
   interposer and by every earlier die. A colliding name gets a unique suffix, for example
   `IMD` becomes `IMD_2`. See
   [Name/GDS-layer collision avoidance](#namegds-layer-collision-avoidance).

   Every native GDS layer number in this die's own stackup XML gets shifted too. The shift is a
   chosen multiple of 1000, picked clear of every layer number already claimed.

   The connection-stack vias are the exception: in the layout, their GDS layer number from
   `interconnect_methods.json` is never shifted. It is a fixed, PDK-wide registry number, and the
   one that IHP's KiCad plugin exports. The combined file tells the dies' bumps apart instead, see
   [The bumps of each die](#the-bumps-of-each-die).

7. **Copy DerivedLayers, if any.** Their target `Layer=` and every `Operand Layer=` get shifted
   by the same offset as step 6. A `DerivedLayer` has no z-position of its own. It is a pure
   GDS-plane boolean operation on other layer numbers. Steps 2 and 3 never need to touch it.

Steps 6 and 7 also copy the die's thermal tables and resolve its `=` expressions. See
[Variables and thermal tables](#variables-and-thermal-tables).

After every die is processed, `compose()` returns the mutated interposer tree.

The CLI's `main()` then writes the tree to disk. It re-parses the written file. It prints a
summary, from `find_z_overlaps()`, `find_missing_chiplet_boundary_warnings()`, and
`chiplet_groups`. These are the same checks already shipped in gds2palace's Stackup Editor.

## Flip-chip z-reversal

This is the mirroring formula. It applies to every Dielectric and every Layer, in the die's own
lists, after AIR-stripping.

For a pivot `P`:

- `new_zmin = 2*P - old_zmax`
- `new_zmax = 2*P - old_zmin`

This preserves `thickness` exactly, since `new_zmax - new_zmin` equals `old_zmax - old_zmin`. It
reverses which element ends up nearest `P`.

`P` itself is the resolved z of this stack's own current topmost or bottommost Dielectric, after
step 2's AIR-stripping. The confirmed convention treats this as the die's physical attach or
bond surface - whether or not an outer AIR dielectric ever existed there to strip. See step 3
above.

Mirroring around that surface has a useful side effect. The die's own first remaining
Dielectric lands with its `zmin` exactly at the pivot. In the `SG13G2_die.xml` fixture, that
Dielectric is `Passive`. It is then ready to Reference-chain directly onto the bondline, with
zero extra offset arithmetic.

## Connection-stack z-mounting

The `.chiplet` coordinate-frame contract fixes where a die on a connection stack sits
(`coord_frame_contract.md`, section 3.1):

```
z_die = interposer mount plane + connection.total_height()
```

- **Mount plane:** the interposer's `attachment_surface_z`, the top of its top metal under the
  passivation opening (10.8103 µm above the silicon for IntM4TM2, its TopMetal2 top). The
  stack's first layer starts there.
- **`z_die`:** the die's seating plane, the bottom face of its body, i.e. its outermost
  dielectric once flipped.
- **Total height:** the sum of the stack's layer `height`s from `interconnect_methods.json`, 28 +
  16 = 44 µm for `cupillar_opt1`.

The stack height therefore includes the interposer's own dielectric above its pad: 0.4 µm of
`Passive` and 1.5 µm of `SiO2` above `TopMetal2` in `interposer_IntM4TM2.xml`. `compose()` builds
it that way:

- **Mount plane:** the interposer's own topmost metal, the non-sheet `Layer` with the highest
  resolved `zmax`, among the interposer's own metals only (never one an earlier die added, see
  `base_metals` below). A `Type="sheet"` Layer is never a pad and is skipped.
- **Bondline:** starts on `--attach`'s top and is `total_height` minus the gap between that top
  and the mount plane thick: 44 − 1.8997 = 42.1003 µm in the examples. The die's dielectrics
  chain onto its top, so the die's body starts exactly at mount plane + 44 µm. A stack no higher
  than that gap is a `ComposeError`: the die would sit inside the interposer.
- **Vias:** one per stack layer, each its own `height`, stacked from the mount plane: Cu pillar
  248.1003..276.1003 µm, SnAg cap from there on. The last one also reaches on into the die, by the
  die's own dielectric below its bottommost metal (its pad, after the flip), so it ends on that
  metal: 1.9 µm into the die in the examples. The contract places only the die's body; this
  extension is what makes the bump touch the die's pad.
- **A pad that sticks out of the body** (a bottommost metal below the outermost dielectric, e.g. on a
  PCB) is the seating plane instead of the body: the last via ends on it at mount plane + total
  height, and the bondline is thicker by as much as the metal sticks out. The contract does not cover
  this case.

All vias are `Reference`d to the bondline's own `Bottom` edge, so their chain stays inside the
chiplet's subtree (see [Chiplet detection](#chiplet-detection-branch-points-not-just-attachments)),
with a negative `Zmin=` for the first one. A via overlapping a Dielectric other than its bondline
is normal in this format (the interposer's `TopMetal2` sits inside its `SiO2` the same way):
`find_z_overlaps()` only flags two **Dielectrics** whose resolved z-ranges overlap, and the
bondline and the die's dielectrics never overlap anything. See
[Built-in post-write verification](#built-in-post-write-verification).

A die without a `connection:` (or with a zero-height one) is different: it rests directly on
`--attach`'s top, not on the mount plane, which would put it inside the interposer's
passivation.

`base_metals` - the interposer's own materials/dielectrics/metals - is parsed once, from the
interposer's own stackup XML, before any die is processed. Every die's own connection stack
anchors to that same, original parse, never to a metal an earlier die in a multi-die assembly
(like this repo's example 3) already added - two dies attached to the same interposer Dielectric
both anchor to the same real interposer pad, independent of `.chiplet` component order.

## Name/GDS-layer collision avoidance

A `_NameRenamer` instance tracks three separate name namespaces: Material, Dielectric, and
Layer. The same name can legitimately exist in two different namespaces without colliding. The
renamer also tracks one set of claimed GDS layer numbers, seeded from the interposer's own
stackup XML.

For each die, in order:

- **Choose a fresh GDS-layer offset.** This is the smallest multiple of 1000 that clears every
  number already claimed, by the interposer and by every earlier die. The offset is reserved
  immediately, before moving on, so the next die's own offset search sees it too. Without that
  immediate reservation, two dies of the same technology could independently compute the same
  "first free" offset. They would then collide with each other, while each stayed clear of the
  interposer alone.
- **Rename each Material, Dielectric, and Layer name.** Each name is looked up in a
  per-chiplet rename cache first. This way, the same original name always maps to the same new
  name within one die. That matters because a name gets renamed once, then looked up again
  later for a `Material=` or `Reference=` pointer. If a name isn't in the cache yet, it gets the
  first free variant: `name`, then `name_2`, then `name_3`, and so on. The `_` keeps the counter
  apart from the name: `Metal4_2`, not `Metal42`, which would read like a layer of its own.

## The bumps of each die

gds2palace builds every Layer on a GDS layer from the same polygons. If the bumps of two dies were
Layers on GDS layer 500, each die would get the bumps of both, and bumps of different height would
run into metals of the other die (`touches another conductor layer`). Heights differ between bump
methods, and also between dies with the same method: the last via reaches through the die's own
passivation to its pad.

So each via is a `DerivedLayer`: the AND of the registry's GDS layer and the die's underfill outline
(`--boundary-layer`).

```xml
<DerivedLayer Name="die2_CuPillar" Layer="2500" Operation="AND">
  <Operand Layer="500" />
  <Operand Layer="901" />
</DerivedLayer>
```

Its number is the registry's plus the die's offset (at least 1000), or the next one by 1000 that is
neither in a stackup nor drawn in the layout. A bump outside the underfill outline is not in the
model.

## Connection-material sourcing and deduplication

A connection method's materials, and the bondline material, are resolved once per whole
`compose()` run, not once per die. `compose()` keeps a single set of "already synthesized"
material names, shared across every die it processes. The first die that needs `CuPillar`
causes a `<Material Name="CuPillar" .../>` to be built from `--connection-materials` and
appended to the interposer's own `<Materials>` block. A second die using the same connection
method, later in the same run, finds `CuPillar` already in that set and does nothing - it
reuses the existing element instead of creating a second one.

A connection material is like a connection method's GDS layer number in the layout, which all dies
share, too. It names one real physical material, and two Cu-pillar bumps in the same assembly use the
literal same material, not two coincidentally-identical ones. Deduplicating them keeps the
output's `<Materials>` block from growing a redundant entry per die and keeps `Name="CuPillar"`
meaning one thing throughout the file.

This is why a same-named `<Material>` already present in a `--stackup` input file is treated as
a collision (`ComposeError`), not a fallback source: allowing it would mean this tool sometimes
takes a connection material's properties from `--connection-materials` and sometimes silently
from whichever die happened to define a same-named `<Material>` first, depending on `.chiplet`
component order. That's exactly the kind of hidden, order-dependent data source this design
exists to rule out - see [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md#what-connection_materialsjson-actually-is).

## Variables and thermal tables

**The dies' variables are resolved, not copied.** A die's dielectrics and layers are written
from resolved numbers (step 5), in a new Reference chain. A die variable copied along would not
reach those numbers: changing a die's `total_thickness` in the combined file would resize its
substrate dielectric but leave layers such as its `LBE` and `BACKSIDEGND` where they were. So
every `=` expression in what is copied from a die is resolved with that die's own variables
first. This covers its `<Material>` attributes (e.g. `ThermalConductivity="=k_metal"` becomes
`237`), its thermal table points and its DerivedLayers. The combined file has no die variable and
no expression that points at one: a die's thickness is fixed when the file is composed.

To compose a die with other values, `--variable die1:total_thickness=150` sets the variable in
that die's own parsed stackup tree before anything in it is resolved. Every later step reads
from that one tree - dielectrics, layers, materials, tables, derived layers, the bump anchor and
the flip - so they can't disagree. Each die gets an XML comment after `<Variables>` that lists
the values it was resolved with, overrides marked `(override)`.

**The interposer's variables stay working.** The interposer is the base: its elements are kept
as they are, expressions included, and every die is chained on top of it. Changing an interposer
variable therefore moves the dies with it, as in its own file. In the combined file:

- **Renamed with the component id:** each one becomes `<id>_<name>`, e.g.
  `interposer_total_thickness`, and every expression is updated to match. The combined file holds
  several parts, and a plain `total_thickness` would not say which one it sets. Only the name
  tokens are rewritten; the rest of each expression is kept as written.
- **Unused ones dropped:** a variable that no expression uses any more, directly or through
  another variable (its `Value`, or its limits `Min` and `Max`), is removed. The interposer's `air_thickness` is the usual case: only its
  outer `AIR` used it, and that is removed (see
  [Pipeline, one die at a time](#pipeline-one-die-at-a-time)). With none left, `<Variables>` is
  removed too.

A `--variable interposer:total_thickness=300` sets the value before the merge, and a script can
still override it when it reads the combined file, e.g.
`stackup_reader.read_substrate(path, variable_overrides={'interposer_total_thickness': 300})`.

**Thickness check.** `dimensions.thickness` in the `.chiplet` file is a component's body, Si +
BEOL, in µm (`0` = no data). When it is set, it is compared with the stackup's resolved
dielectrics without AIR, after overrides; a difference of more than 1 nm is a warning. It is
never used as a value: the stackup variable that holds the thickness has no fixed name across
technologies.

A die's thermal tables (`<Tables>/<Table>`, used by `ThermalConductivityTable=`) are copied
into the combined file's `<Tables>`:

- **Same table already there:** a table with the same points under the same name, or under a
  renamed copy of it (`Name_2`, ...), is shared. Two dies of the same technology need the silicon
  table only once.
- **Name taken by a different table:** the die's table gets a new name (`Name_2`, ...), the same
  rule as for the other names, and the die's materials point at the new name.

The interposer's own tables stay as they are.

## Stackup format 3.2

The attributes of stackup format 3.2 are kept (needs gds2palace 0.13.0 or newer):

- **Thermal conductivity per direction** (`ThermalConductivity.xy`, `.z` and the tables per
  direction) is copied with a die's materials, like the plain values.
- **`Datatype` and `BoundaryDatatype`** are copied with the layer or dielectric.
- **`Priority`** is copied as written. It counts across the whole combined file: a die
  dielectric with `Priority="-1"` is also below the interposer's dielectrics where they overlap.
  The bridging dielectrics that the composer adds have no Priority (0).
- **Limits of variables** (`Min`, `Max`, `List`, `Description`) stay on the interposer's
  variables. A die's limits are checked when its variables are resolved, also for `--variable`
  values.

When the combined file uses one of these, it gets `schemaVersion="3.2"`. Otherwise it keeps the
interposer's version, but at least `"3.0"`, because the dies use `Reference`.

## Stackup format 4.0

What stackup format 4.0 adds is kept (needs gds2palace 0.18.0 or newer):

- **Thermal tables in °C** (`TemperatureUnit`) are copied with their unit. Tables are compared in kelvin: a table in
  °C and the same one in kelvin are one table, and the same numbers in different units are two.
- **Layers for thermal models only** (`Type="thermal"`) and **temperature coefficients** of materials are copied.
- **`Simulators`**, the kinds of simulation a stackup is made for: the combined file names the kinds that all
  stackups have in common. A stackup without the attribute does not count. When they have none in common, the
  combined file names none, and a warning says so.

When the combined file uses one of these, it gets `schemaVersion="4.0"`. Otherwise an older gds2palace would read a
table in °C as kelvin, without a warning.

## Why a fresh chain, not a rewritten one

An earlier, hand-written prototype tried a different approach:
`gds2palace_ihp_sg13g2/test_data/chiplet/merge_chiplet_stackup.py`. It preserved each
dielectric's original Reference target and rewrote it.

That approach needed just as much bookkeeping as re-deriving the chain from scratch. It also
had more ways to go subtly wrong. An original Reference target might itself have been renamed.
It might no longer exist after AIR-stripping. It might point at the wrong side after
z-reversal.

`parse_substrate()` already gives every element's fully-resolved name, material, and thickness.
This holds regardless of how the element was originally positioned. Building a brand-new
bottom-to-top chain from that resolved data is simpler. It is also strictly more robust. It
does not depend on the original XML's own Reference graph at all.

## What of a die's stackup comes through

The interposer's file is the start of the combined file, so all of it stays, also what
gds2palace does not read. A die's file is different:

- Its `<Material>`s, thermal `<Table>`s and `<DerivedLayer>`s are copied whole.
- Its `<Dielectric>`s and `<Layer>`s are written anew, with the attributes that gds2palace reads:
  name, material, heights, outline, datatype, priority.
- Its `<Variables>` are resolved (see above).
- Anything else in it is left out: attributes and elements that gds2palace does not read either.

`composer.DIE_CONTENT` lists what comes through. When a die's file has more, the composer warns and
names it; the window shows this in the bottom line. A test checks that `DIE_CONTENT` covers
everything that gds2palace reads (`stackup_reader.KNOWN_ATTRIBUTES`). When a new gds2palace version
reads a new attribute, that test fails until the composer carries it over. Until then, a newer
gds2palace with an older composer gives a warning that names the attribute.

## Chiplet detection: branch points, not just attachments

`detect_chiplet_groups()`, in `gds2palace.stackup_reader`, defines a "chiplet" in a specific
way. Any Dielectric that is the Reference target of 2 or more other Dielectrics counts as a
chiplet root. So does every one of those referrers' transitive subtree. One referrer alone is
not enough - it's an ordinary attachment, not a branch.

This has a direct, sometimes surprising consequence: attaching a single die to an interposer
Dielectric that nothing else references yet detects **zero chiplets**, even though a die was
just bonded on. This is exactly what happens in this repo's own examples 1 and 2 (see
[`USAGE.md`](USAGE.md)): `die1_bondline` is `Passive`'s only referrer, so `Passive` never
becomes a branch point, and `chiplet_groups.chiplets` comes back empty. This is not a bug -
`detect_chiplet_groups()` is answering "does this stackup branch into multiple chiplets
anywhere," and a single attached die, on its own, doesn't.

Attach a *second* die to the same Dielectric, as example 3 does, and `Passive` gets a second
referrer. It becomes a branch point, and both referrers - `die1_bondline` and `die2_bondline` -
get reported as chiplets.

The same rule can also produce a *third*, unexpected chiplet, if the interposer's own stackup
XML already has some other Dielectric referencing the same attach point before you ever run
this tool. That pre-existing Dielectric becomes a chiplet root too, purely because it now shares
a branch point with your new bondline - not because anything about it changed. The interposer's
own outer `AIR` is the common case, and `compose()` removes it (see
[Pipeline, one die at a time](#pipeline-one-die-at-a-time)). Anything else that your interposer
file Reference-chains onto the Dielectric you pass to `--attach` still becomes a chiplet root.

Either way, chiplet detection only affects the Stackup Editor's preview and chiplet-switcher UI.
It never affects meshing or simulation correctness.

## Built-in post-write verification

This verification happens in the CLI's `main()`, not in `compose()` itself. The Python API just
returns the tree and does nothing else.

`main()` re-parses the file it just wrote. It then prints:

- How many chiplets `detect_chiplet_groups()` found, and their ids
- Every warning from `find_z_overlaps()`. This flags two same-scope dielectrics whose resolved
  z-ranges genuinely overlap.
- Every warning from `find_missing_chiplet_boundary_warnings()`. This flags a chiplet branch
  point or root Dielectric with no `Boundary=`.

Both checks are already shipped, unmodified, in gds2palace's Stackup Editor. They are the same
checks a user would see opening the output there. Printing them immediately means a scripted or
CI use of this tool never needs to open a GUI to know whether the result is clean.

## Heat sources of the dies

A thermal model of an assembly needs the dies' devices as heat sources. The assembly layout can't give them: the
KLayout plug-in recognises a device by its cell name, its labels and the PDK's helper layers on their native
numbers, and the assembly layout is flat, without labels, with only the stackup's layers on shifted numbers.
Making the plug-in read that layout would mean teaching it, in many places, about offsets, prefixes and flipped z
order, and the LVS names and pcell parameters would still be lost.

So each tool works in one frame, and only the composer says where a die sits:

- The plug-in exports each die for thermal on its own layout, where everything works (live pcells, LVS names,
  powers). Its thermal map records the layout it was made from (`source`, with the file's SHA-256: a copy or a git
  checkout gives the file a new time, but the same hash).
- gds2palace, which owns the thermal map and `.tsimcfg` formats, moves an export into another frame
  (`util_thermal_map.place_export`) and merges several (`merge_exports`). Every key of these files has a kind
  (marker layer, layer name, coordinates, device name, plain), and a key it does not know is refused, so a new key
  of the plug-in can't slip through untranslated.
- The composer (`thermal.py`, `layout.save_layout(thermal=True)`) gives what only it knows: each die's placement
  (that of its layout, `_Chip`), its layer and table names in the combined stackup (`info`: `layers`, `derived`
  with their `source` names, `tables`), and a block of marker layers per die. The blocks start at multiples of 1000
  above every other number of the layout, so a marker is never a port (201..299) or the marked area (800), and a die
  keeps its block when another die changes.

The die's geometry comes from its export, not its layout: only the export has the emitter windows on `Cont`, the
unheated resistor poly and `Activ.mask` (datatype 20, read through the export's `purpose`). The bumps are checked
against it too: a region export may lack the pad a bump lands on. The simplifier leaves the dies alone in a thermal
save; it would fill small openings in `Activ` and change the heat shapes.

Powers follow a three-way rule (gds2palace): a new device gets its export's power, an unchanged export power keeps
the assembly's, and a changed export power replaces it. Coarse device models work on the renamed layers through
the part's `layer_names`.

EM works the same way (`em.py`). On the die's own layout, the plug-in replaces the devices by ports (a
REF_FOR_TRANSISTOR patch under each device, a via port per pin, the device's shapes below the pins removed by the
export) and writes the die's EM export with a port map. An EM save takes the die's geometry from that export through
the same `sources` path of `build_layout`; the REF patch is a layer of the die's stackup, so it is renamed like any
other. The device ports are copied untouched (zero-width via lines, which the flattening would drop) and placed with
the die's transform, on the port layers from 299 down. Their properties are rewritten for the assembly: the port
settings (200) with the combined layer names, the device tag (202) with the device's origin in assembly
coordinates (`<cell>@x,y`, unique for a die placed twice), and the device's type and parameters (205) from the
export's devices table. The plug-in counts such ports in an assembly layout as replaced devices, and its port map
names them, so Create Circuit can put the PDK models back. The export is checked like a thermal export
(`thermal.check_source`), and it must be of the whole die. Each device adds ports: few for a resistor or two, very
many for a die full of transistors (about 99 in the T582 test case).

## EM split at the bumps

`split.py` (no Qt) splits the exported EM model of a saved layout into one model for the interposer and one for
each die with a signal bump. The method and its check against the whole assembly come from gds2palace's example
`more_examples/chiplet_split_at_pillars`; [example 06](../examples/06_em_split/) repeats the check on a composer
assembly.

**Input.** The model that klayout_em_export exported from the saved layout: `<layout>_em.gds`, its stackup, and
`<layout>_em.simcfg` with the probe ports. The composer's `result.info` says which layer belongs to which part, and
which layers are each die's bumps. The window passes the signal bumps as points (µm); `model_bumps()` finds the bumps
of the model (the shapes of a die's first bump layer inside its underfill outline, the two halves of a round bump
joined), `bump_at()` maps a click to one.

**The cut.** Per die, at the middle of its bump stack: (lowest bottom + highest top of its bump layers) / 2, from
gds2palace's `stackup_reader` (absolute z). The cut is a PEC sheet `CUT_<die>`, drawn as the die's underfill outline
on the first free GDS layer of the model.

**The stackups.** Each piece's XML is the exported stackup with every dielectric and layer made absolute
(`Zmin`/`Zmax`, no `Reference`/`Thickness`), so that nothing moves when the rest is taken out. The interposer piece
keeps the interposer, the dies without a signal bump, and the bondline and bump layers of each split die below its
cut. A die piece keeps its die, and its own bondline and bump layers above its cut. Derived layers follow their part;
`CUT_<die>` is in both pieces of that die.

**The layouts and ports.** Each piece's GDS has the layers of its stackup. A shape on a bump layer that overlaps a
signal bump is removed. Each probe port goes to the piece whose layers it uses; a port on a bump layer, or from one
chip to another, is refused with its number. Each signal bump gets a square via port in both pieces, centered on
the bump: in the interposer piece from its connected metal up to `CUT_<die>` (direction `z`), in the die piece from
the cut to the die's metal (`-z`). The side is `TUBE_SIZE` (0.7) times the smallest of the bump's width and the
width of the metal it lands on, on either chip; without metal in the bump's middle, the split stops. gds2palace
builds such a port as four walls, one multielement port (0.12.0 and newer). Ports are numbered 1..N per piece, on
layers 201 and up, with the plug-in's GDS property 200, so a piece opens in KLayout like an export.

**Device ports.** A device port has both ends in its die (pin metal and REF patch), so it goes to the die's
piece, as an external port of the set. The joined result has the exported model's ports with their numbers, so
`<layout>_split_portmap.json` is a copy of the exported model's port map (checked against the model's ports):
Create Circuit finds the joined result through `<layout>_split.simcfg` next to it.

**The set.** `<layout>_split.simcfg` is a copy of the exported `.simcfg` with relative paths and a `pieces` section
of kind `stacked`: `folder`, `cell`, `reference` (the exported model), `cuts` (z and GDS layer per die), `pieces`
(name, label, gds, simcfg, fingerprint, piece port → set port), `links` (the two piece ports of each signal bump)
and `external` (the probe ports). Each piece's `.simcfg` has its own `GdsFile` and `SubstrateFile`. setupEM's
`piece_set.py` reads it like a split region of the plug-in, with the stackup as a per-piece setting and without
port walls; `join_pieces.py` connects the links directly (no port wall calibration). Pieces of an earlier split
that are gone are deleted. A piece's fingerprint is a digest of its shapes, its stackup and its ports, not of its
GDS file (gdstk writes the time into it): a piece that did not change keeps it, and setupEM uses its results again.
All checks come before the first file is written, so a split that stops leaves the earlier one as it was.

**Limits.** Coupling across the cut is lost, and the cut plane is a ground the assembly doesn't have. A die without
a signal bump stays whole in the interposer piece (a note says so).

## Known v1 limitations

- The command line reads no GDSII geometry, and ignores `position`, `rotation`, and `anchor`. See
  [`CHIPLET_FORMAT.md`](CHIPLET_FORMAT.md). Only the window uses them, to make the layout of an
  assembly from KiCad (`layout.py`, see [GUI.md](GUI.md#save-layout-and-stackup)).
- Exactly one `interposer` component is supported per assembly. There is no die-on-die stacking
  and no support for multiple interposers.
- `type: substrate` is not modeled at all.
- `type: die_array` is treated as a single instance. The array isn't expanded, since there's no
  XY placement to expand it across. It has no place in the layout, so it gets no heat sources.
- A die's heat sources keep their footprints for coarse thermal models only when the die is turned by a multiple
  of 90 degrees. An interposer can't bring a thermal export (its bumps are in no stackup of its own).
- The bumps are the shapes drawn on the bump layer in the layout (from KiCad), as they are drawn: each die's bumps
  are a derived layer, the bump shapes inside that die's underfill outline. `diameter` and the pitch of the bump
  file are not used. Bumps that are not drawn are not in the model.
