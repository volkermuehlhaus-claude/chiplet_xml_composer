# Example 05: how hot do the transistors get?

A die with eight transistors sits face down on copper pillars, on an interposer. The transistors make heat.
How hot does each of them get? In this example, we go from the die's layout and the KiCad export to the
temperature of each transistor, solved with Elmer.

<img src="images/7_heat_flux_y110.png" alt="Heat flux in a cut through the die, the pillars and the interposer: the arrows run from the transistors into the die's silicon, down the copper pillars and into the interposer" width="750">

*This is where we will end up: the way of the heat. It spreads into the die's silicon, goes down the copper
pillars and into the interposer. Arrows: direction of the heat flow. Color: how much heat flows (W/m²).*

> **Where the data comes from:** the interposer and the die are IHP's T582 test layouts, from a thermal test case
> of gds2palace. For this example, we put eight real transistors on the die and made the KiCad file ourselves.
> More under [Data source](#data-source).

## The way in one picture

<img src="images/files.svg" alt="The files, from the die's layout and the KiCad export to the temperature of each transistor, and the program that makes each of them" width="850">

There are two ways in, and they meet in the composer:

1. **The die, on its own (KLayout).** Only the die's own layout knows its transistors. The KLayout plug-in finds
   them there and writes a heat source for each, with its power.
2. **The assembly (composer).** The KiCad export says where the die sits and on which bumps. The composer puts
   the die's heat sources into the assembly: at the right place, on the right layers, with their names.
3. **The thermal model (setupThermal, Elmer).** You choose where the heat leaves the assembly, and run it.

Why not find the transistors in the assembly's layout? Because they are no longer there: the composer's layout
is made for simulation, flattened and renamed. The transistors (pcells) are only in the die's own layout. So each
die is exported in its own layout, where everything works, and the composer moves the result into the assembly.

> **Thermal and EM take the devices from the same place: the die's own layout.** Here, each transistor becomes a
> heat source in the die's thermal export. For an EM model, each device becomes ports in the die's EM export, and the
> circuit simulator puts the PDK model back between them. That is why the window asks you first what you simulate:
> **Simulation: Thermal** here, EM in [example 06](../06_em_split/), which replaces a resistor this way.

## Before you start

- Install the window: `pip install -e ".[gui]"` in the repository folder. This brings setupEM (with setupThermal)
  and gds2palace.
- For step 1: [KLayout](https://www.klayout.de) with [IHP's PDK](https://github.com/IHP-GmbH/IHP-Open-PDK) (for the
  transistor pcells) and the plug-in [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export).
- For step 6: [Elmer](https://www.elmerfem.org), the solver.

You don't need all of them: every step's result is in this folder, so you can start anywhere. See
[Take a shortcut](#take-a-shortcut).

## Step 1: The die and its transistors

Open [`t582_assembly/chiplets/T582_die.gds`](t582_assembly/chiplets/T582_die.gds) in KLayout. This is the die as
designed: six pads for the copper pillars, and eight transistors.

<img src="images/2_die.png" alt="The die from above: six pads at the edges, the eight transistors in a box near the middle" width="650">

The transistors are `npn13G2` pcells of IHP's PDK, each with four emitters. Four of them get 12.5 mW each, the
other four 5 mW each. That is 70 mW together.

<img src="images/2_transistors.png" alt="The eight transistors: four in a column on the left with 12.5 mW each, four in a block on the right with 5 mW each" width="650">

## Step 2: Export the die for thermal simulation

In KLayout, choose **EM > Thermal > Export for Thermal...**. The plug-in finds the eight transistors and puts each
one's heat source on a GDS layer of its own: 202 to 209.

<img src="images/2_export.png" alt="The die's thermal export: the eight transistors, each with its heat source on its own layer, 202 to 209" width="650">

It writes three files next to the layout:

| File | What is in it |
|---|---|
| [`T582_die_thermal.gds`](t582_assembly/chiplets/T582_die_thermal.gds) | the die, with a heat source for each transistor |
| [`T582_die_thermal_thermalmap.json`](t582_assembly/chiplets/T582_die_thermal_thermalmap.json) | which heat source is which transistor, and from which layout |
| [`T582_die_thermal.tsimcfg`](t582_assembly/chiplets/T582_die_thermal.tsimcfg) | the setupThermal file of the die, with a power for each transistor |

**The powers** come from your circuit simulation. Here they are in
[`T582_die_powers.csv`](t582_assembly/chiplets/T582_die_powers.csv), one line per transistor:

```text
device, power
npn13G2@236350,149330, 12.5m
npn13G2@274350,131330, 5m
...
```

The names are the ones the export gives the transistors: the pcell and its position in nm, since this layout has
no netlist. With a netlist, they are the instance names. Load the file with **Load powers...** in setupThermal and
save, or on the command line:

```bash
python -m gds2palace.util_thermal_map T582_die_thermal_thermalmap.json T582_die_powers.csv T582_die_thermal.tsimcfg
```

## Step 3: Open the KiCad export

Start `chiplet_xml_composer_gui`, choose **File > Open**, and open
[`t582_assembly/outputs/t582_assembly.chiplet`](t582_assembly/outputs/t582_assembly.chiplet).

<img src="images/3_open.png" alt="The window after opening the file: the interposer and die U1, flip chip on copper pillars, still without stackups" width="750">

The window knows from KiCad that there is one die, U1, face down on copper pillars (`cupillar_opt1`). First,
choose **Thermal** under **Simulation**, at the top of the right column: it tells the window that the dies bring their heat
sources. Then follow the bottom line:

1. **The stackup of the interposer:** [`interposer_IntM4TM2.xml`](../../test_data/interposer_IntM4TM2.xml) in the
   folder `test_data`.
2. **The stackup of the die:** [`SG13G2_die.xml`](../../test_data/SG13G2_die.xml), in the same folder.
3. **The heat sources of the die:** select U1, then **Heat sources: Choose > From a thermal export...**, and open the die's
   `T582_die_thermal_thermalmap.json` from step 2.
4. **How well the bumps carry heat:** the bump materials need a thermal conductivity. Click
   **Load material file...** in the Materials row and open
   [`bump_materials_thermal.json`](t582_assembly/bump_materials_thermal.json).

<img src="images/3_die_page.png" alt="The window with U1 selected: its stackup, flip chip, bumps cupillar_opt1, heat sources from the thermal export (8), and the materials Cu, SnAg and Underfill" width="750">

The window checks that the export belongs to the die: same layout, not changed since the export, same stackup.
If you change the die's layout later, it tells you to export again.

> **The bump materials:** copper 400 W/mK (bulk copper, CRC Handbook), the SnAg cap 58 W/mK, the underfill
> 0.3 W/mK. **The SnAg and underfill values have no source:** they are best guesses, and the file says so. Use your
> supplier's values when you know them.

## Step 4: Save the layout for thermal simulation

Go to the **Layout** tab.

<img src="images/4_layout.png" alt="The Layout tab: the interposer from above with die U1 on it, and its six pillars" width="750">

The note at the bottom is right: U1 is 390 µm tall and the interposer strip only 360 µm, so the die reaches over
it by 15 µm on both sides. The test case is drawn like this. A note doesn't stop anything.

Choose **File > Save layout and stackup**. The dialog says that it saves the layout for a thermal simulation, as
chosen under **Simulation**:

<img src="images/4_save.png" alt="The save dialog: layout for a thermal simulation, with the heat sources of the dies" width="420">

The composer writes the assembly's layout and stackup, and puts the die's heat sources into them. It then tells
you what's next:

<img src="images/4_next.png" alt="After saving: next, setupThermal. U1 has 8 heat sources" width="430">

## Step 5: What the composer did with the heat sources

The die's export is made in the die's own frame: face up, with its own layer numbers. In the assembly, the die is
turned upside down, sits at its place, and its layers have new numbers, since the interposer uses some of the
same ones. The composer translates each heat source:

<img src="images/frames.svg" alt="One transistor in the die's export and in the assembly: name, heat source layer, silicon layer, position and power" width="800">

- **the name** gets the die's name in front: `U1.npn13G2@236350,149330`. Two copies of one die stay apart.
- **the layer** of the heat source moves into a block of its own: 202 becomes 3202.
- **the position** is mirrored and moved, exactly as the die's layout is placed.
- **the power** stays as it is.

<img src="images/5_assembly.png" alt="The assembly's layout from above: the interposer, die U1 between the two vertical lines, and its heat sources on layers 3202 to 3209" width="850">

The combined stackup has the interposer at the bottom, the bumps with the underfill, and U1 upside down on top.
The layers of U1 end in `_2` where the interposer has a layer of the same name.

<img src="images/5_stackup.png" alt="Stackup of the assembly: the die's substrate and wiring on top, upside down, the underfill with the copper pillars, the interposer's wiring and substrate at the bottom" width="550">

## Step 6: The thermal model

Click **Open in setupThermal**. The **Thermal Sources + Boundaries** tab lists U1's eight transistors with their
names and powers:

<img src="images/6_setupthermal.png" alt="setupThermal with the eight heat sources of U1, their names and powers, and the heat sink at 300 K" width="750">

What to set:

1. **Where the heat leaves:** the last row is the boundary on the assembly's outline, still without a target layer.
   Choose `BACKSIDEGND`, the back of the interposer, at 300 K. That is the heat sink.
2. **The device models:** on the **Mesh** tab, set **Device heat sources** to **coarse**. Each transistor is then
   meshed as a simple block, and its temperature comes from a correction made for this transistor type. See
   [Coarse or fine?](#coarse-or-fine) below.
3. **The mesh**, also on the **Mesh** tab: **Mesh size at heat sources** 2 µm and **Mesh cell maximum size** 20 µm
   (instead of 5 and 100). The numbers below are for this mesh.
4. **Result output:** tick **Heat flux and temperature gradient**, for the heat flux pictures in [The way of the heat](#the-way-of-the-heat).

Then create the model and run it. Meshing takes about a minute, Elmer about two (97,000 nodes, on a laptop).

## Step 7: The temperature of each transistor

After the run, setupThermal writes the temperature of each transistor into
[`t582_assembly_thermal_temperatures.csv`](finished/t582_assembly_thermal_temperatures.csv), relative to the heat
sink at 300 K:

| Transistor | Power | Temperature rise | Hottest point |
|---|---|---|---|
| `U1.npn13G2@236350,149330` | 12.5 mW | 62.0 K | 67.2 K |
| `U1.npn13G2@236350,157330` | 12.5 mW | 64.2 K | 69.4 K |
| `U1.npn13G2@236350,165330` | 12.5 mW | 64.2 K | 69.4 K |
| `U1.npn13G2@236350,173330` | 12.5 mW | 61.9 K | 67.1 K |
| `U1.npn13G2@274350,131330` | 5 mW | 33.5 K | 35.4 K |
| `U1.npn13G2@274350,139330` | 5 mW | 33.8 K | 35.6 K |
| `U1.npn13G2@287600,131330` | 5 mW | 33.1 K | 35.0 K |
| `U1.npn13G2@287600,139330` | 5 mW | 33.2 K | 35.1 K |

The names are those of the die's export, with `U1.` in front. Here they are the pcell and its position, as this
layout has no netlist (step 2); with a netlist, they are your instance names, and you can use them for the
temperature of each instance in the next circuit simulation. The two middle transistors of the 12.5 mW column are 2 K hotter than the two at its
ends: they have hot neighbours on both sides.

More than half of a transistor's temperature rise happens within a few micrometers of it: the die as a whole gets
only about 15 K warmer. The silicon around the transistors is the plane in the picture below. The temperature in the
transistors themselves is higher still: the coarse model shows their blocks, and the table adds what happens
inside them.

This picture and the ones below come from setupThermal's own field viewer. After your run, press **View fields
(Built-in)...** on the Create Model tab, and you look at your assembly the same way: turn it, cut it open anywhere,
and choose temperature or heat flux.

<img src="images/7_temperature_plane.png" alt="Temperature in the plane of the transistors: the die is about 315 K, the transistors are hot spots, the interposer around it stays at 300 K" width="650">

## The way of the heat

The heat has to get from the transistors, at the die's surface facing down, to the back of the interposer.

<img src="images/heat_path.svg" alt="Sketch of the heat path: transistors at the die's surface facing down, spreading in the die's silicon, crossing the gap through wiring, underfill and pillars, into the interposer and its back side" width="700">

A cut through the hot transistors shows where the temperature drops:

<img src="images/7_temperature_cut.png" alt="Temperature in a cut through the hot transistors: the die is warm, the step to the cold interposer is at the gap with the pillars" width="650">

The die's silicon is almost evenly warm: silicon conducts heat well and spreads it. The big step is at the gap
between die and interposer. The underfill there conducts heat about 1000 times worse than copper. So the heat
looks for the copper pillars.

You see it in the heat flux. A cut through the middle row of pillars, next to the transistors:

<img src="images/7_heat_flux_y110.png" alt="Heat flux in a cut through the middle row of pillars" width="750">

From the transistors, the heat spreads into the die's silicon (up in the picture, since the die is upside down).
Then it comes back down through the die's wiring and runs along the die's metal line to the two pillars. It goes
down the pillars and spreads into the interposer. The interposer's own lines carry some of it to the sides.

And a cut through the outer row of pillars, away from the transistors:

<img src="images/7_heat_flux_y35.png" alt="Heat flux in a cut through the outer row of pillars: the arrows point from the die's silicon into the pillars and down into the interposer" width="750">

Here the heat comes from the die's silicon above and funnels into the pillars. The underfill between them stays
dark blue: it carries almost nothing. Each pillar is a small chimney.

The colors span four decades (40 dB), from 2.5·10⁴ to 2.5·10⁸ W/m². The arrows are longer for more heat flux, on
a log scale over three decades. The field viewer also runs from the command line, which is how the pictures here were
saved, with exactly these views:

```bash
fieldViewer --run-path finished/elmer_model/t582_assembly_thermal_data --source elmer_thermal \
  --array "temperature flux" --log-range-db 40 --arrows --arrow-length log3 --arrow-size 2.5 \
  --clip-axis Y --clip-position 110 --view-axis Y- --focus 565 110 330 --zoom 2.8
```

Without `--screenshot`, it opens the window, where you can turn and move the view.

## Coarse or fine?

A transistor makes its heat in a few very thin layers, less than 0.1 µm. A model of a whole assembly can't mesh
that finely everywhere. The **coarse** device model meshes the transistor as a block, and adds a correction
for what happens inside. It was made for this transistor type, against fine models.

To be sure, we ran this assembly once more with the transistors meshed in full detail, with 0.03 µm cells at the
heat sources, and also with the in-between steps:

| Model | Mesh at the transistors | Nodes | Rise, 12.5 mW | Rise, 5 mW |
|---|---|---|---|---|
| **coarse** (this example) | **2 µm** | 97,000 | **61.9 to 64.2 K** | **33.1 to 33.8 K** |
| detailed | 2 µm | 97,000 | 42.6 to 44.6 K | 25.8 to 26.7 K |
| detailed | 0.5 µm | 109,000 | 49.9 to 52.0 K | 28.6 to 29.3 K |
| detailed | 0.25 µm | 120,000 | 53.4 to 55.7 K | 30.0 to 30.6 K |
| **detailed** | **0.03 µm** | 243,000 | **60.3 to 62.5 K** | **32.4 to 33.1 K** |

The detailed model only gets there with a very fine mesh: at 2 µm, it is 30 % too cool, since the mesh can't
resolve the thin heat sources. The coarse model gets within 3 % of the finest one with a coarse mesh, and errs on
the hot side. For a whole chip with hundreds of transistors, only the coarse model is practical.

Why this is so, and how the correction was made: the study
[transistor_meshsize](https://github.com/VolkerMuehlhaus/thermal_simulation_IHP/blob/main/testcases/transistor_meshsize/README.md)
in thermal_simulation_IHP.

## Take a shortcut

You want to skip some steps? Every step's result is in this folder:

| Start at | With |
|---|---|
| Step 3, in the composer | the die's export [`T582_die_thermal_thermalmap.json`](t582_assembly/chiplets/T582_die_thermal_thermalmap.json), with the powers |
| Step 6, in setupThermal | [`finished/t582_assembly_thermal.tsimcfg`](finished/t582_assembly_thermal.tsimcfg), with the heat sink and the coarse models |
| Step 6, without the window | the model script [`finished/t582_assembly_thermal.py`](finished/t582_assembly_thermal.py) |
| Step 7, the result | [`finished/t582_assembly_thermal_temperatures.csv`](finished/t582_assembly_thermal_temperatures.csv) |

The Elmer model itself (90 MB) is not in the repository. To make it, and everything else in this folder:

```bash
python tools/make_example_05.py
```

It needs Elmer, KLayout with IHP's PDK, and klayout_em_export next to this repository. With `--no-solve`, it
stops before Elmer.

## Data source

| Files | Source |
|---|---|
| the layouts of interposer and die | IHP's T582 test layouts, from a thermal test case of gds2palace (`thermal_simulation_using_Elmer_advanced_v2`) |
| the eight transistors on the die | added by us: `npn13G2` pcells of [IHP's PDK](https://github.com/IHP-GmbH/IHP-Open-PDK), in the place of the test case's two hand-drawn heat sources (20 mW and 50 mW) |
| the KiCad file [`t582_assembly.chiplet`](t582_assembly/outputs/t582_assembly.chiplet) | made by us, in the format of [example 04](../04_from_kicad/), for this assembly |
| the bump materials | the window's materials, with thermal conductivities: copper from the CRC Handbook; SnAg and underfill best guesses without a source |

The inputs are made from the test case with
[`tools/make_example_05_inputs.py`](../../tools/make_example_05_inputs.py), everything else with
[`tools/make_example_05.py`](../../tools/make_example_05.py). The die's powers have the same total as in the test
case, 70 mW.
