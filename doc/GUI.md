# The window

Combine your stackups without a command line. You see the assembly as a picture while you build it.

<img src="images/gui_window.png" alt="The window, with two dies on an interposer" width="850">

## Start it

```bash
pip install -e ".[gui]"
chiplet_xml_composer_gui
```

To look around first, choose an example with **File > Open example**.

Start it in the folder of your assembly: the file dialogs start there. Once an assembly is open, they start in its
folder. `chiplet_xml_composer_gui my_assembly.chiplet` opens a file at once.

## Four steps

### 1. Choose the stackups

A new assembly has an interposer and one die. Give each its stackup file: drop the file on it, or click it and choose
the file. These are the same files you use to simulate the chips alone.

<img src="images/gui_start.png" alt="A new assembly: drop the stackup files here" width="700">

The line at the bottom always tells you what to do next.

### 2. Set up the dies

Click a die, and set it up on the right:

- **Mounting:** face up or flip chip
- **Bumps:** the bump type, or *no bumps*
- **Total thickness:** shown if the stackup file has a variable for it

More dies? Click **Add die** in the picture.

The drawing at the lower right shows one bump enlarged, with layer names, GDS layers and heights.

> The metal in the pictures is only an example, to show what is connected to what. Point at it with the mouse to see
> the whole path from chip to chip. It is not your layout.

### 3. Save the result

When the bottom line is green, choose **File > Save stackup only**. **File > Open in setupEM** saves it and opens it
there.

The **Stackup** tab shows the combined stackup first, as setupEM will show it.

### 4. Draw the layout

The dies get new GDS layers, so that the simulator can tell them apart. The **GDS layers** tab lists all of them:

<img src="images/gui_gds_layers.png" alt="Table of the GDS layers of each part" width="700">

How to use them: [Prepare the layout](USAGE.md#4-prepare-the-layout). If your assembly comes from KiCad, the window
[makes the layout for you](#save-layout-and-stackup).

## Save your assembly

**File > Save** writes two files. Keep them together:

| File | What is in it |
|---|---|
| `name.chiplet` | the dies, how they are mounted, and the bumps |
| `name.chiplet.settings.json` | the stackup files and all other settings |

The settings file also remembers the layout you saved last (**File > Save layout and stackup**). When you open the
assembly again, the window goes on from it: **Split at the bumps** and **Open in setupEM** take it and its exported
model, without saving the layout again. If you change the assembly after that save, it asks for a new save.

The `.chiplet` file is also read by IHP's other tools, such as [chiplet-studio](https://github.com/IHP-GmbH/chiplet-studio).
So that they show the dies at the same height, the window writes the bumps the dies use, with their heights. A
technology is named `sg13g2`, `sg13cmos5l` or `intm4tm2` when the stackup file's name has it
(`SG13G2_FEM_200um.xml`): those are the names the other tools know. A second, different stackup file of the same
technology gets its own name, from the file's name.

## You have a .chiplet file from KiCad

Open it, or drop it on the window. Dies, mounting and bumps are read from it. You only choose the stackup files.

The file names each part's technology, e.g. `sg13g2`, but not its stackup file. The picture shows it next to the
part's name, and **Choose** lists the stackup files whose name has it first. When gds2palace has exactly one of them,
the line at the bottom offers it: **Use IntM4TM2_FEM_250um.xml**. Check that it is the one you want: the name says
nothing about the chip's thickness.

- **You export it again from KiCad:** the window notices and reads it again. Your stackups stay.
- **You change the assembly in the window:** it is saved as a copy. Your KiCad file is never changed.

A `.chiplet` file that you make in the window has no die positions. You cannot use it to place dies in KiCad.

### EM or thermal: choose first

At the top of the right column, above the selected part, **Simulation: EM | Thermal** says what you simulate. It
holds for the whole assembly, whatever part is selected. Choose it before you set up the dies: it decides what each
die brings into the model from its own layout. Next to the buttons, the window names the program the model goes
to (setupEM or setupThermal); the buttons' tooltip says what becomes of the dies' devices.

- **EM:** the die's devices become ports, from its EM export. A die's page shows **Devices**.
- **Thermal:** the die's devices become heat sources, from its thermal export. A die's page shows **Heat sources**.

**File > Save layout and stackup** saves the layout for the simulation you chose, and the menu follows it: **Split
at the bumps** is only for EM, and **Open in setupEM** becomes **Open in setupThermal**. You can switch at any time:
each die keeps both of its exports, and the choice is saved with the assembly.

### Save layout and stackup

KiCad's file says where the dies are, and which GDS file each of them has. From these, the window makes the layout for
the simulation. [Example 04](../examples/04_from_kicad/) shows it step by step, with files to try it.

1. **Open the Layout tab.** It shows the assembly from above: the bumps, and the metal they land on.

   <img src="images/gui_layout.png" alt="The Layout tab, with an area marked for the simulation" width="700">

   Bumps that miss their pad are red. Below the picture, you read what is wrong.
2. **Drag a rectangle** around the part you want to simulate. Without one, the complete chips are saved.
3. **Choose File > Save layout and stackup.** This saves three files that belong together: the layout (`.gds`), its stackup (`.xml`), and
   the names and colors of its layers for KLayout (`.lyp`). The stackup has only the dies that are in the layout.
4. **Click Open in KLayout, and add the ports there.** The window offers this after saving. Place a port with
   **EM Port** at each end of your connection.
5. **Press Export for EM in KLayout.** setupEM opens with your model and its ports.

For steps 4 and 5, KLayout needs the plug-in
[klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export). Everything is prepared for it: your rectangle
is the export region, the stackup is chosen, the layers have names, and only the metals where ports belong are shown.
With an older version of the plug-in, choose the stackup yourself: the `.xml` file that has the same name as the layout.
If the layers have no names, choose **File > Load Layer Properties** and open the `.lyp` file.

**File > Open in setupEM** needs the ports, too. Without them, it sends you to KLayout first. **File > Save stackup
only** saves the stackup of the complete assembly: you do not need it here.

The saved layout is ready for the simulation: dies placed and mirrored, each on its own GDS layers, outlines added, and
all layers left out that the stackup does not use. Everything is on datatype 0.

The dies' devices go in as each die's EM export brings them, see [Devices of the dies, for EM](#devices-of-the-dies-for-em).

**Simplify the shapes** turns round bumps into octagons, merges via arrays, and fills the small openings in wide metal.
[gds_prepare_for_EM](https://github.com/VolkerMuehlhaus/gds_prepare_for_EM) does this. The simulation is then much
faster.

### Split the EM model at the bumps

The exported model is the whole assembly in one model. You can also split it at the bumps: one model for the
interposer, one for each die. setupEM simulates them one after another and joins the results into the S-parameters
of the whole assembly. Each chip gets a model of its own, and a change in a die only needs that die again.
[Example 06](../examples/06_em_split/) shows it step by step, with a check against the whole assembly.

1. **Save the layout, add the ports in KLayout and press Export for EM**, as above. Draw each port on the metal of
   one chip.
2. **Back in the window, press Split at the bumps...** in the bottom line, or choose it in the **File** menu.
3. **Click the signal bumps.** The other bumps are ground. Press **Split**.

   <img src="../examples/06_em_split/images/5_split.png" alt="The split dialog: a die from above, two signal bumps marked red, the ground bumps brown" width="600">
4. **Click Open in setupEM**, set your frequencies, and press **Start Simulation**.

What the split does:

- **The cut** goes through the middle of the bumps, with a ground plane over the die's outline (`CUT_U1`).
- **Ground bumps** stay copper, from each chip up to the cut.
- **Each signal bump** is taken out. In its place, each model has a port from its chip's metal to the cut: the four
  side walls of a square, 70 % as wide as the bump (a *tube port*). The join connects the two ports of a bump.
- **Your ports** go into the model of their chip. A port from one chip to another can't be split: the window says
  which one.
- **A die without a signal bump** is not split: it stays whole in the interposer's model.
- **Device ports** of a die stay in the die's model. They are ports of the joined result, like yours.

It writes `<name>_split.simcfg`, the file that setupEM opens, and the pieces in `<name>_split_pieces/`, each with its
own layout, stackup and settings. Your exported model `<name>_em.simcfg` stays as it is: open it in setupEM to
simulate the whole assembly in one model, for example as a check. The signal bumps you clicked are saved with the
assembly, so a second split starts with them. Next to the split, `<name>_split_portmap.json` is the port map of the
joined result: Create Circuit in KLayout finds the joined result from it, and puts the dies' PDK devices back.

What a split model can't show: coupling across the cut between the two chips. And the ground plane at the cut is
not in the real assembly. In example 06, the joined EM result and the whole assembly differ by at most 0.014 in S,
up to 110 GHz.

### Save the layout for a thermal model

For a thermal model of the assembly, the heat sources of the dies come from the dies themselves. In the assembly
layout, KLayout can't recognise the devices: the layout is flat, and the dies' layers have other numbers. So:

1. **Choose Thermal** at the top of the right column (**Simulation**). The die pages then show the **Heat sources** row, and the save
   makes a thermal model.
2. **Give the bumps a thermal conductivity**: **Materials > Load material file...**, see
   [Other bumps](#other-bumps). The save stops with a message as long as a bump material has none.
3. **Export each die for thermal in KLayout**, on the die's own layout with the die's own stackup (**Export for
   Thermal** of [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export), 0.9.0 or newer). Each
   device becomes a heat source, with its schematic name if you chose an LVS database. You can load the powers
   there already.
4. **Choose the export for the die**: on the die's page, **Heat sources > Choose > From a thermal export...**, and
   open its `<name>_thermalmap.json`. Two dies of one layout can use the same export.
5. **File > Save layout and stackup.** Besides the layout, stackup and layer names, this saves `<name>.tsimcfg`
   for setupThermal and `<name>_thermalmap.json`.
6. **Click Open in setupThermal.** Choose where the heat leaves the assembly (the boundary on the assembly's
   outline has no target layer yet), check the powers, and run.

[Example 05](../examples/05_thermal/) shows it step by step, from the die's layout to the temperature of each
transistor, with files to try it.

The dies with an export are taken from their export, with everything the thermal model needs (the emitter
windows, the unheated resistor poly), and placed as their layouts are. Their heat sources keep their names, with
the die in front (`U1.Q1`), and their powers. Only the interposer and the bumps are simplified. A die without an
export is placed as usual, without heat sources.

Before it saves, the window checks each export: it must be an export of the die's layout and cell, made after its
last change, with the die's stackup. If not, export the die again. A copy of the files, or a fresh git checkout, is
fine: the export knows the content of the layout, not only its time. When you save again, powers that you set in
setupThermal for the assembly are kept, unless the die's own export brings a new power for that device; the window
lists what changed. A powers file of one die is loaded with the die's name, see
[thermal_model_files.md](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/file_formats/thermal_model_files.md#an-assembly-of-dies-format-2).

A thermal layout is not for EM: it has the heat source markers, and the dies are not simplified. For ports and EM,
choose **EM** under **Simulation** and save the layout again.

### Devices of the dies, for EM

An EM solver can't simulate a transistor, and it computes a PDK resistor from its drawn sheet, without the PDK's
corrections. So, as for a single chip, each device is replaced by ports at its pins, and the circuit simulator puts
the PDK model back between them. This needs the die's own layout: in the assembly's layout, KLayout can't recognise
the devices (the layout is flat, and the dies' layers have other numbers). Thermal has the same reason for its
exports.

1. **In KLayout, on the die's own layout** with the die's own stackup: **Replace All** (tick the resistors, if you
   want them as PDK models too), save the die, and **Export for EM** of the whole die
   ([klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export) 0.9.0 or newer).
2. **Choose the export for the die**: on the die's page, **Devices > Choose > From an EM export...**, and open its
   `<name>_portmap.json`.
3. **Save the layout and add your ports** as usual. The die comes from its export: without the devices' shapes,
   with a small ground patch under each device (`REF_FOR_TRANSISTOR`) and a port at each pin. The device ports take
   the port layers from 299 down, so your ports come first in the export.
4. **After the simulation, Create Circuit in KLayout** puts the PDK models back: on `<name>_em_portmap.json` for the
   whole assembly, or on `<name>_split_portmap.json` for the split one.

Before it saves, the window checks the export as it does for thermal: an export of the whole die, of its layout as
it is now, with its stackup. A die without an EM export goes in as it is drawn: a resistor as its resistive layer,
a transistor only as its drawn layers, without ports. [Example 06](../examples/06_em_split/) replaces a resistor this
way, through the split, up to the circuit.

### Which file comes from where

<img src="images/files.svg" alt="The files, from KiCad to the S-parameters, and the program that makes each of them" width="850">

Orange is a layout, green is a stackup. The name tells you who made a file:

| Name | Made by | What is in it |
|---|---|---|
| `demo_layout.*` | the composer | The chips in one layout, and their stackup. Your ports are saved here, too: this is the layout that you draw in. |
| `demo_layout_em.*` | KLayout, with **Export for EM** | What setupEM opens. The layout is made again with every export, so do not draw in it. The `.py` file is the model script, from setupEM. |
| `demo_layout_split.simcfg`, `demo_layout_split_pieces/` | the composer, with **Split at the bumps** | The model split at the bumps: one file for setupEM, and a model for each chip. Made again with every split. |
| `palace_model` | setupEM, Palace | The simulation. The results are the `.s2p` files, some folders further down. |

- **Use a new folder for each simulation.** You choose it when you save the layout. All that follows goes there by itself.
- **Do not rename or move it.** The `.simcfg` file remembers the complete paths.
- **Changed something in KiCad or the composer?** Save the layout again, then go through KLayout again. Nothing is
  updated by itself.

## Other bumps

The window comes with the bump types of IHP's interposer PDK: the copper pillars `cupillar_opt1` to `cupillar_opt3`,
the solder ball `sbump_sac305`, and IHP's demo bump `vendorx_microbump`. They come from IHP's
[interconnect_methods.json](https://github.com/IHP-GmbH/IHP-Interconnect-IntM4TM2/blob/e258d13ae04b58d8c808a2166a85f41945ba6592/manifest/interconnect_methods.json)
(version e258d13, Apache 2.0 license), which has the height and the GDS layers of each bump part.

For other bumps, choose **Load bump file...** at the end of the **Bumps** list, and open the `interconnect_methods.json`
that describes them, for example from your bump vendor. Its bump types come in addition to IHP's. A `.chiplet` file
from KiCad also lists the bumps, with their heights, but not their GDS layers. So the window still needs the bump file.
If the `.chiplet` file gives other heights than the window, a hint says so. The model uses the window's heights;
**Use the file's heights** takes those of the `.chiplet` file instead.

That file has no conductivities. The window knows the usual metals and fills in their values: copper, solders with
tin-silver, SAC305, tin-lead or gold-tin, pure tin, gold and indium. It only asks for a material that it does not know.

To see or change a value, click the material under **Materials**. Choose another one from the list, or enter your own
value. For a thermal model, the bump materials and the underfill also need a thermal conductivity: choose **Load
material file...** at the end of the **Materials** row, and open a file with your values (see
[USAGE.md](USAGE.md#10-thermal-simulation)). Its materials replace those of the same name.

<img src="images/gui_material.png" alt="The list of bump materials" width="500">

Every die can have another bump type. In the layout, draw each bump inside the underfill outline of its die.

## Under More

Rarely needed. The window fills these in for you:

| Setting | Meaning |
|---|---|
| **Sits on** | The dielectric of the interposer that the die goes on. |
| **... height** | The height of each part of the bump, for example if you know the solder height after reflow. |
| **Underfill outline** | The GDS layer where you draw the outline of the underfill. |
| **Chip outline** | The GDS layer of the chip outline in the part's own layout. Used if the stackup file does not name one. |
