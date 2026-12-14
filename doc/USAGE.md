# User guide

This guide is for chip designers who want to simulate an assembly: one or more chips (dies) on an
interposer.

1. [What the tool does](#1-what-the-tool-does)
2. [What you need](#2-what-you-need)
3. [Combine the stackups](#3-combine-the-stackups)
4. [Prepare the layout](#4-prepare-the-layout)
5. [Simulate](#5-simulate)
6. [Face up or flip chip](#6-face-up-or-flip-chip)
7. [Where the die sits](#7-where-the-die-sits)
8. [Several dies](#8-several-dies)
9. [Change a thickness](#9-change-a-thickness)
10. [Thermal simulation](#10-thermal-simulation)
11. [If something goes wrong](#11-if-something-goes-wrong)

## 1. What the tool does

For a single chip, the stackup file tells the EM simulator which layers there are, how thick they
are and what they are made of. For an assembly, you need all of this in one file: the interposer,
the bumps, and every die on top of it, turned upside down if it is mounted as a flip chip.

`chiplet_xml_composer` builds that file for you.

<img src="images/overview.svg" alt="Stackups, assembly and bumps go in, one combined stackup comes out" width="800">

On the command line, it only combines **stackups**. How the layout must look is shown in
[Prepare the layout](#4-prepare-the-layout). For assemblies from KiCad, [the window](GUI.md#save-layout-and-stackup)
can make the layout, too.

## 2. What you need

| File | What it says | Where it comes from |
|---|---|---|
| **Interposer stackup** (XML) | layers and materials of the interposer | the same file you use to simulate the interposer alone |
| **Die stackup** (XML), one per technology | layers and materials of the die | the same file you use to simulate the die alone |
| **Assembly** (`.chiplet`) | which dies there are, face up or flipped, and with which bumps | IHP's assembly tools, or write it yourself (see below) |
| **Bump types** (JSON) | height and GDS layer of each bump part | IHP's `interconnect_methods.json`. The window comes with it, see [Other bumps](GUI.md#other-bumps) |
| **Bump materials** (JSON) | conductivity of copper and solder, permittivity of the underfill | [`connection_materials.json`](../test_data/connection_materials.json) is a start: check the values |

The last two files are only needed for dies on bumps.
The materials file must have every material name of the bump file. The one we ship knows the names in
IHP's bump file (`Cu`, `SnAg`, `SAC305`) and some other usual bump metals.

Older stackup files that use `<Substrate Offset>` are fine, too.

A small `.chiplet` file is quickly written. This one puts one flipped SG13G2 die on an interposer:

```yaml
format_version: "1.0"

technologies:
  intm4tm2:
    description: "IHP IntM4TM2 silicon interposer"
  sg13g2:
    description: "IHP SG13G2 die"

components:
  - id: "interposer"
    type: "interposer"
    technology: "intm4tm2"

  - id: "die1"
    type: "die"
    technology: "sg13g2"
    orientation: "flip_chip"        # or face_up
    connection: "cupillar_opt1"     # the bump type; leave it out for a die without bumps
```

## 3. Combine the stackups

**The easy way** is [the window](GUI.md): no `.chiplet` file and no options needed. This chapter shows
the command line.

Run this in the repository folder. It is [example 02](../examples/02_flip_chip_cupillar/):

```bash
chiplet_xml_composer \
    --chiplet-file examples/02_flip_chip_cupillar/assembly.chiplet \
    --stackup intm4tm2=test_data/interposer_IntM4TM2.xml \
    --stackup sg13g2=test_data/SG13G2_die.xml \
    --attach die1=Passive \
    --interconnect-methods test_data/interconnect_methods.json \
    --connection-materials test_data/connection_materials.json \
    --boundary-layer die1=900 \
    -o combined.xml
```

This picture shows what each option is for:

<img src="images/options.svg" alt="Cross section of a bump connection, with the option that sets each part" width="850">

- **`--stackup`**: the stackup file of each technology. The name before the `=` is the technology
  name in the `.chiplet` file.
- **`--attach`**: the dielectric of the interposer that the die goes on, usually its topmost one.
  The name is the one in the interposer's stackup file.
- **`--boundary-layer`**: a GDS layer number that is not used in any of your stackups. You will draw
  the outline of the underfill on it.

At the end, the tool checks the result. This is what you want to see:

```
wrote combined.xml
  detected 0 chiplet(s): []
  no z-overlaps, no missing chiplet boundaries
```

`0 chiplet(s)` is normal for a single die. The number only counts dies that share a place on the
interposer, so it is 2 for two dies.

**Look at the result** before you go on. Open `combined.xml` in setupEM and click **Show
stackup**:

<img src="../examples/02_flip_chip_cupillar/combined_preview.png" alt="Combined stackup in setupEM" width="560">

From bottom to top: the interposer, the underfill (`die1_bondline`) with the bumps, and the die
upside down. The numbers in brackets are the GDS layers.

## 4. Prepare the layout

The simulator finds every metal by its GDS layer number. Two chips from the same technology use
the same numbers, so in the combined stackup the dies get new ones:

| Part of the layout | GDS layers |
|---|---|
| Interposer | unchanged |
| First die | its own numbers **+ 1000** |
| Second die | its own numbers **+ 2000**, and so on |
| Bumps | from the bump file: 500 (Cu pillar) and 501 (SnAg cap), datatype 35. The same for all dies |
| Underfill | the number you gave with `--boundary-layer` |

In [the window](GUI.md), the **GDS layers** tab lists all numbers.

<img src="images/layer_numbers.svg" alt="Top view of an assembly layout with its GDS layer numbers" width="850">

To build the layout:

1. **Draw the outlines.** Each part needs one: interposer (39), dies (1039, 2039) and underfill
   (900, 901). The underfill outline is usually the same as the die's. The stackup of a die must name
   its outline layer (`Boundary=`). If it does not, add `--outline-layer die1=39`.
2. **Place the interposer layout** as it is.
3. **Place each die layout** with its new layer numbers. A flipped die must be mirrored:

   <img src="images/mirror.svg" alt="A flipped die is mirrored left to right" width="700">

4. **Draw the bumps**: the same shape on 500 and on 501. Each bump must be inside the underfill
   outline of its die, or it will be missing in the model.
5. **Draw the ports** as usual.

Not sure about a number? Every `Layer=` and `Boundary=` in `combined.xml` is a number the layout
must use. The bumps are the exception, see [The bumps of each die](#the-bumps-of-each-die).

Examples 02 and 03 come with a finished `layout.gds` that you can look at.

## 5. Simulate

The combined stackup is used like any other. In setupEM, on the **Input Files** tab:

1. Choose the assembly layout and `combined.xml`.
2. Set **Read this datatype (purpose)** to `0, 35`. The bumps are on datatype 35. (In a layout saved
   from the window, everything is on datatype 0: leave it at `0`.)

Each die gets exactly the size of its outline in the layout. The setting **Dielectric stackup: oversize
by** does not change that. For space around the model, use **Air layer thickness around stackup**.
This needs gds2palace 0.15.0 or newer: older versions add the oversize around every die, so that the dies
become too large.

Set up ports and mesh as usual. The port target layers are the new names, for example
`TopMetal2_2` for the top metal of the first die.

**Split at the bumps.** An assembly from KiCad can also be simulated in pieces: the window splits the exported model
at the bumps, into one model for the interposer and one for each die. setupEM runs them and joins the results. See
[Split the EM model at the bumps](GUI.md#split-the-em-model-at-the-bumps) and [example 06](../examples/06_em_split/).

**Devices** of a die come from the die's own export of the KLayout plug-in, as for a single chip: for EM, its
devices replaced by ports (Create Circuit puts the PDK models back), for thermal, its heat sources. Choose EM or
thermal first, under **Simulation** at the top of the window's right column. See [Devices of the dies, for EM](GUI.md#devices-of-the-dies-for-em).

## 6. Face up or flip chip

<img src="images/orientation.svg" alt="Face up: silicon on the interposer. Flip chip: metals face the interposer." width="750">

This is set in the `.chiplet` file. Without `orientation`, a die is face up. With `flip_chip`, the
tool turns the stackup of the die upside down.

A die without `connection` has no bumps. It sits directly on the interposer. Bond wires and the
glue under the die are not part of the model.

## 7. Where the die sits

The bump height is measured from the **top metal of the interposer**, because that is where the
bump stands. This is IHP's rule for `.chiplet` files.

<img src="images/bump_height.svg" alt="The bump height goes from the top metal of the interposer to the bottom of the die" width="720">

In the example, the bump is 28 µm copper plus 16 µm solder, so the bottom of the die is 44 µm
above the top metal. The underfill is a little thinner, because the bump stands in the opening of
the interposer's passivation.

IHP gives solder heights **before** reflow, as plated. The SG13G2 layout rules (section 6.9.2) say
that reflow makes the SnAg cap of a copper pillar 1.4 to 1.7 times as high: the 16 µm cap of the
example becomes 22 to 27 µm. The height after the die is joined to the interposer is not given. If you
know it, change the height in the bump file.

If the metal sticks out of the die, as on a circuit board, the bump ends on that metal.

## 8. Several dies

Add each die to the `.chiplet` file, and give each one its own `--attach` and `--boundary-layer`.
See [example 03](../examples/03_two_dies/).

Dies of the same technology have the same layer names. To keep them apart, the tool renames the
copies and moves their GDS layers:

<img src="images/two_dies.svg" alt="TopMetal2 appears three times, with different names and GDS layers" width="750">

Names that only one part uses stay as they are.

### The bumps of each die

In the layout, the bumps of all dies are on the same GDS layers, 500 and 501. These are IHP's numbers,
and IHP's KiCad plugin uses them, too.

In the model, each die has bumps of its own, so every die can have another bump type. The tool tells
them apart by the underfill outlines: the bumps of `die1` are the shapes inside the underfill outline
of `die1`.

This is why the stackup preview shows other numbers for the bumps, such as `die1_CuPillar (1500)`.
Don't draw anything on these.

## 9. Change a thickness

IHP's stackup files have a variable for the chip thickness. Set it for one part with `--variable`:

```bash
    --variable die1:total_thickness=150 \
    --variable interposer:total_thickness=300 \
```

The name after the colon must be a variable in that part's stackup file.

For the interposer, you can also change it later. The variable is still in `combined.xml`, named
`interposer_total_thickness`, and shows up in setupEM under **Override stackup Variables**. The
thickness of a die is fixed once the stackups are combined.

## 10. Thermal simulation

The thermal data of your stackups is kept. The only thing missing is the bumps and the underfill:
add their `thermal_conductivity` (W/mK) to the bump materials file. For example, for copper:

```json
"CuPillar": {
  "type": "Conductor",
  "conductivity": 59600000.0,
  "thermal_conductivity": ...,
  "source": "..."
}
```

The file we ship does not have these values, because we have no reliable source for them. In the window, open your
file with **Materials > Load material file...** on a die's page; on the command line, give it with
`--connection-materials`. A thermal save of the layout stops as long as a bump material has no thermal
conductivity. [Example 05](../examples/05_thermal/) has such a file, with best guesses and their sources.

The heat sources of the dies come from each die's own thermal export in KLayout: the window places these exports
in the assembly and merges their heat sources, names and powers into one setupThermal file. See
[Save the layout for a thermal model](GUI.md#save-the-layout-for-a-thermal-model).

## 11. If something goes wrong

| What you see | What to do |
|---|---|
| `uses technology "X", which has no --stackup mapping` | Add `--stackup X=file.xml`. The message names the stackup files of gds2palace for it, if there are any. |
| `has no --attach mapping` | Add `--attach die1=...` with a dielectric of the interposer. |
| `has no --boundary-layer mapping` | Add `--boundary-layer die1=900`, or another GDS layer that no stackup uses. |
| `Material "X" ... has no entry` | Add this material to the bump materials file. |
| `dimensions.thickness ... but its stackup ... is ... thick` (warning) | The `.chiplet` file and your stackup disagree. Find out which one is right. |
| `Dielectrics ... overlap` from gds2palace | Usually a missing outline in the layout, see [Prepare the layout](#4-prepare-the-layout). Without it, the underfill covers everything. With gds2palace 0.14.0 or older, it can also be the oversize or a die in the stackup that is not in the layout: update gds2palace. |
| A metal is missing in the model | Its GDS layer in the layout is not the one in `combined.xml`. |
| A die fills the whole model | Its stackup names no outline layer. Add `--outline-layer die1=39` with the layer of its outline. |
| Bumps are missing in the model | Add datatype 35, see [Simulate](#5-simulate). Or they are not inside the underfill outline of their die. |

All other messages are in the [reference](REFERENCE.md#error-messages).

**What the tool cannot do (yet):** dies on top of dies, more than one interposer, and package
substrates. The command line doesn't place the layout either: the window does, see
[GUI.md](GUI.md#save-layout-and-stackup).
