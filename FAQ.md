# Questions from designers

Short answers, with links to the details. The window and its steps: [GUI.md](doc/GUI.md). The command line:
[USAGE.md](doc/USAGE.md).

**Getting started**
- [What do I get out of this tool?](#what-do-i-get-out-of-this-tool)
- [What do I need before I start?](#what-do-i-need-before-i-start)
- [Window or command line?](#window-or-command-line)

**The assembly**
- [What changes when a die is a flip chip?](#what-changes-when-a-die-is-a-flip-chip)
- [How are the bumps modelled?](#how-are-the-bumps-modelled)
- [The tool warns that my die's thickness differs. Which one is right?](#the-tool-warns-that-my-dies-thickness-differs-which-one-is-right)
- [Where do the bump material values come from?](#where-do-the-bump-material-values-come-from)

**EM simulation**
- [Do I simulate the whole assembly?](#do-i-simulate-the-whole-assembly)
- [Where do the ports go?](#where-do-the-ports-go)
- [One model, or split at the bumps?](#one-model-or-split-at-the-bumps)
- [My die has transistors or resistors. What happens to them?](#my-die-has-transistors-or-resistors-what-happens-to-them)
- [Why should the sweep start at 0 GHz?](#why-should-the-sweep-start-at-0-ghz)
- [I changed the die. What do I have to do again?](#i-changed-the-die-what-do-i-have-to-do-again)

**Thermal simulation**
- [Can I get the temperature of my transistors?](#can-i-get-the-temperature-of-my-transistors)

**Limits and problems**
- [What can't the tool do?](#what-cant-the-tool-do)
- [Something is missing in the model. Where do I look?](#something-is-missing-in-the-model-where-do-i-look)

## Getting started

### What do I get out of this tool?

An EM or thermal model of chips on an interposer. Each chip has its own stackup file; a model of the assembly
needs one stackup with all of them, each die at its height, and one layout with all chips in place. The tool makes
both. setupEM, gds2palace and the KLayout plug-in then treat them like the files of a single chip.

### What do I need before I start?

- The `.chiplet` file of the assembly, as KiCad exports it with IHP's Open ADK. It says which dies there are, where
  they sit and how they are mounted.
- A gds2palace stackup file (`.xml`) for each technology: the interposer and each die. Stackup files for SG13G2
  come with gds2palace; the folder `test_data` has the ones of the examples.
- The layout (GDS) of each chip. The `.chiplet` file names them.

[Example 04](examples/04_from_kicad/) goes from a KiCad export to an EM model, step by step.

### Window or command line?

The window, in most cases. It places the dies' layouts, saves the layout of the assembly with its stackup, and
leads you on to KLayout and setupEM. The command line only combines the stackups: you put the layout together
yourself. It is meant for scripts and for assemblies that don't come from KiCad.

## The assembly

### What changes when a die is a flip chip?

The die lies face down: its top metal is at the bottom, next to the bumps, and its substrate is on top. The tool
turns the die's stackup upside down, and the window mirrors its layout. Choose **Flip chip** on the die's page, or
write `orientation: flip_chip` in the `.chiplet` file.

### How are the bumps modelled?

As they are drawn. The bump shapes in the interposer's layout (layers 500 and 501 for copper pillars, from KiCad)
become vias between the interposer's top metal and the die's. Their heights come from the bump file of the Open
ADK; their size and position come from the drawing. A bump that is not drawn is not in the model. Around the bumps,
the gap between die and interposer is filled with underfill, inside the die's outline.

If the `.chiplet` file gives the bumps other heights, the window says so and uses its own. **Use the file's heights**
takes those of the `.chiplet` file.

### The tool warns that my die's thickness differs. Which one is right?

The `.chiplet` file gives the die's thickness, and so does its stackup. The tool uses the stackup and warns when
the two differ. Find out which one your die really has. If a variable of the stackup changes the die's thickness
one to one, such as the substrate thickness, the window offers to set it so that the die gets the `.chiplet` value
(**Use … µm**).

### Can I open the assembly in chiplet-studio?

Yes. A `.chiplet` file from KiCad stays as it is: the window never changes it. A `.chiplet` file that the window
saves has the bumps with their heights and the technology names that chiplet-studio knows (`sg13g2`, `intm4tm2`), so
the dies sit at the same height there. It has no die positions, though: those come from KiCad.

### Where do the bump material values come from?

From the bump materials file. The one that comes with the window has conductivities for the usual bump metals,
each with its source. For a thermal model, the materials also need a thermal conductivity. For the solder cap and
the underfill there is no single right value: use your supplier's data sheet. In [example 05](examples/05_thermal/),
the SnAg and underfill values are best guesses without a source, and the file says so.

## EM simulation

### Do I simulate the whole assembly?

Usually only a part of it: the path you want S-parameters for. In the window's **Layout** tab, drag the area. The
saved layout holds that area, with a small margin so that lines cross its edge, and only the dies in it. Fewer
shapes mean fewer unknowns and a shorter run.

### Where do the ports go?

In KLayout, on the saved layout of the assembly, with the plug-in klayout_em_export: the same port tools as for a
single chip. The window writes the layer names for KLayout and shows only the layers where ports make sense. Draw
the probe ports where your measurement or your circuit connects, then press **Export for EM**.

If you plan to split the model at the bumps, draw each port on the metal of one chip, not from one chip to the
other.

### One model, or split at the bumps?

**One model** holds everything, including the coupling between die and interposer. It is the reference, and it
gets big.

**Split at the bumps** makes one model for the interposer and one for each die, cut in the middle of the bumps.
setupEM runs them and joins them. Each chip gets the mesh it needs, and a change in the die only means simulating
the die again. What the split can't show is the coupling across the cut, and the cut adds a ground plane that the
real assembly doesn't have. In [example 06](examples/06_em_split/), the joined result and the whole assembly in
one model agree closely; check it once for your own assembly in the same way, by simulating it whole.

### My die has transistors or resistors. What happens to them?

Not simulated as drawn: an EM solver can't simulate a transistor, and a resistor's PDK model knows more than its
drawn layers. As for a single chip, the KLayout plug-in replaces each device by ports, and **Create Circuit** puts
the PDK model back between them after the simulation.

In an assembly, you do the replacing in the die's own layout: **Replace All**, then **Export for EM** of the whole
die. On the die's page, choose that export in the **Devices** row. The device ports then travel with the die into
the assembly, through the split, into the joined result. [Example 06](examples/06_em_split/) shows the whole way.

A die without devices on the simulated path needs none of this.

### Why should the sweep start at 0 GHz?

Create Circuit needs the EM result at DC, and so does every circuit simulation with a bias point. With a start at
0 GHz, gds2palace adds two low frequencies and takes the DC point from them. With a start at 1 GHz, the DC point is
extrapolated and can be far off: a connection that isn't there can show up as a resistance.

### I changed the die. What do I have to do again?

- With devices: export the die for EM again in KLayout. The composer checks that the export fits the die's layout
  and refuses an old one.
- Save the layout and stackup again, export the assembly for EM in KLayout, and split again. Your probe ports are
  in the layout file: a new save asks before it replaces them.
- In setupEM, a piece that did not change keeps its results; only the changed die is simulated again.

## Thermal simulation

### Can I get the temperature of my transistors?

Yes. Choose **Thermal** under **Simulation**, at the top of the window's right column. Each die brings its heat sources from its own thermal export,
made in KLayout with the plug-in (**Export for Thermal**), with the power of each device. The composer places them
in the assembly, and setupThermal runs the model with Elmer. The result is the temperature of each device, by name.
The bumps and the underfill need thermal conductivities, see
[above](#where-do-the-bump-material-values-come-from). [Example 05](examples/05_thermal/) goes from the die's
layout to the temperature of each transistor.

## Limits and problems

### What can't the tool do?

Dies on top of dies, more than one interposer, and package substrates. A die array in the `.chiplet` file counts as
one die. More in [HOW_IT_WORKS.md](doc/HOW_IT_WORKS.md#known-v1-limitations).

### Something is missing in the model. Where do I look?

- **Bumps are missing:** they must be drawn, and inside the outline of their die's underfill. The window's
  **Layout** tab shows each bump and says when one misses the metal of a chip.
- **A die fills the whole model:** its outline layer is missing in the layout.
- **A metal is missing:** its GDS layer in the layout is not the one in the combined stackup. The **GDS layers**
  tab lists them all.

More in [USAGE.md](doc/USAGE.md#11-if-something-goes-wrong) and in the
[messages of the reference](doc/REFERENCE.md#error-messages).
