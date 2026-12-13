# Example 06: an assembly in two EM models, split at the bumps

A die sits face down on copper pillars, on an interposer. A signal runs from a GSG probe pad on the interposer,
up a pillar into the die, through a PDK resistor in the die, down another pillar and back to a probe pad. What are its
S-parameters, from probe to probe?

<img src="images/challenges.svg" alt="Side view along the signal line, not to scale: a GSG probe on a pad at each end of the interposer's line, the die upside down on two pillars in the middle, its line with the rsil between the pillars, the signal's way dashed. Marked: 1, the signal crosses two chips through the pillars (here: cut in the middle of the bumps, joined by setupEM); 2, the die needs a fine mesh and the interposer a coarse one (here: two models, a changed die simulated again alone); 3, a PDK device in the die, whose PDK model knows more than its drawn layers (here: the resistor becomes two ports, Create Circuit puts the model back)" width="900">

In this example, we simulate it in two pieces: the interposer and the die, cut in the middle of the bumps. setupEM
runs both and joins them. The resistor is a device of IHP's PDK. As for a single chip, it is not simulated as
drawn: the KLayout plug-in replaces it by two ports, and Create Circuit puts the PDK's resistor model back between
them in the circuit. At the end, we check the result against the whole assembly in one model.

> **Where the data comes from:** the interposer and the die are IHP's T582 test layouts, the same as in
> [example 05](../05_thermal/). For this example, we put a resistor into the die's line. More under
> [Data source](#data-source).

## Why split at the bumps?

A die is designed and changed on its own, and its model is where the detail is: thin metals, vias, devices. The
interposer is big and changes rarely. In two models, each chip gets the mesh it needs, and a change in the die
only means simulating the die again.

The cut goes through the middle of the bumps, with a ground plane over the die's outline:

<img src="images/cut.svg" alt="Side view of one bump group, ground, signal, ground. Left: the assembly with the cut at mid bump height. Right: the two models, the die piece above with the upper halves of the ground pillars and a tube port pointing down to its cut plane, the interposer piece below with the lower halves and a tube port pointing up to its cut plane; the two tube ports are joined" width="900">

- **Ground bumps** stay copper, from each chip up to the cut plane, where they meet the ground plane.
- **Signal bumps** are taken out. In their place, each model gets a port from its chip's metal to the cut plane:
  the four side walls of a square, a *tube port*. The interposer's tube port points up, the die's points down.
- **Joining** connects each tube port of the interposer with the die's port at the same bump.

What the split can't show: coupling across the cut between the two chips, and the ground plane itself is not in
the real assembly. For bumps that are close to each other, both are small, as the comparison at the end shows.

## Why the resistor becomes ports

An EM solver computes the wiring: lines, vias, bumps. A PDK device is better described by its PDK model, which
knows more than its drawn layers: the resistor's contact resistance, its width correction, its temperature
behaviour. For transistors there is no choice: an EM solver can't simulate them at all.

So the EM model and the circuit share the work, as the KLayout plug-in does it for a single chip:

1. In the die's own layout, the plug-in replaces each device by ports: the device's shapes go, a small patch
   (*REF patch*) takes their place, and a port runs from each device terminal down to the patch.
2. The EM model has these ports like any other port.
3. Create Circuit puts the PDK's device model between them, in a SPICE subcircuit of the EM result.

In an assembly, the composer takes the die from its own EM export, with the ports and the REF patch. So the
device ports travel with the die: into the assembly, through the split into the die's piece, and into the joined
result.

## Before you start

- Install the window: `pip install -e ".[gui]"` in the repository folder. This brings setupEM (0.25.0 or newer)
  and gds2palace (0.16.0 or newer).
- For steps 1, 4 and 7: [KLayout](https://www.klayout.de) with the plug-in
  [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export), 0.9.0 or newer, and
  [IHP's PDK](https://github.com/IHP-GmbH/IHP-Open-PDK) in KLayout.
- For step 7: [snp2le](https://pypi.org/project/snp2le/), which Create Circuit uses for the equivalent circuit,
  in the Python that the plug-in runs it with.
- For step 6: [Palace](https://github.com/awslabs/palace), the EM solver, on Linux (setupEM starts it there).
- For step 8: [ngspice](https://ngspice.sourceforge.io), with IHP's PDK set up for it: `PDK_ROOT` and `PDK` set,
  as the PDK describes it.

Every step's result is in this folder, so you can start anywhere. See [Take a shortcut](#take-a-shortcut).

## Step 1: Replace the resistor, in the die's own layout

Open the die's layout,
[`t582_assembly/chiplets/T582_die_rsil.gds`](t582_assembly/chiplets/T582_die_rsil.gds), in KLayout. Then, in the
plug-in's EM panel:

1. Choose the die's stackup: **EM > Stackup...**,
   [`SG13G2_die.xml`](../../test_data/SG13G2_die.xml) in the folder `test_data`.
2. Open the details of the **Devices** line. Leave **include resistors** ticked and press **Replace All**.
3. Save the die: **File > Save**.
4. Press **Export for EM...** and export the whole die. This writes `T582_die_rsil_em.gds`, its `.simcfg` and its
   port map [`T582_die_rsil_em_portmap.json`](t582_assembly/chiplets/T582_die_rsil_em_portmap.json), next to the
   die.

The die in this folder is already saved after Replace All. To see the resistor as drawn, press **Undo Replace**.

The resistor is gone. In its place: the REF patch, and a port from each end of the Metal1 down to it.

<img src="images/1_die_ports.png" alt="The die's EM export around the resistor, from above: the two TopMetal2 line ends, a via stack down to Metal1 at each, the Metal1 pieces towards the middle, the REF patch where the rsil was, and the ports P1 (MINUS) and P2 (PLUS) on the patch's left and right edges" width="560">

The port map names the device behind these two ports: an `rsil` with w = 8 µm and l = 8 µm.

Add no other ports to the die, neither at its pads nor at its bumps. This export is not a model that you
simulate: it only brings the die, with its device ports, into the composer. The ports for the simulation come
later: the probe ports on the whole assembly (step 4), the ports at the bumps from the split (step 5). Any other
port in the die's export is left out by the composer, with a note when you save.

## Step 2: Open the KiCad export

Start `chiplet_xml_composer_gui`, choose **File > Open**, and open
[`t582_assembly/outputs/t582_assembly.chiplet`](t582_assembly/outputs/t582_assembly.chiplet).

1. Under **Simulation**, at the top of the right column, choose **EM**.
2. Follow the bottom line and choose the stackups: for the interposer
   [`interposer_IntM4TM2.xml`](../../test_data/interposer_IntM4TM2.xml), for the die
   [`SG13G2_die.xml`](../../test_data/SG13G2_die.xml), both in the folder `test_data`.
3. On U1's page, in the **Devices** row: **Choose > From an EM export...**, and pick the die's port map from step 1,
   `T582_die_rsil_em_portmap.json`.

<img src="images/2_die_page.png" alt="The window with Simulation EM chosen at the top of the right column and U1 selected: flip chip on copper pillars cupillar_opt1, its stackup SG13G2_die.xml, and in the Devices row the EM export T582_die_rsil_em with 1 device, 2 ports" width="750">

The Devices row says what the die brings along: 1 device, 2 ports.

## Step 3: Save the layout for EM simulation

Go to the **Layout** tab and drag the area to simulate: from the third column of probe pads at the left end to
the third at the right end, with the die in the middle. That is the part of the line in IHP's EM test case.

<img src="images/3_layout.png" alt="The Layout tab: the interposer strip with its probe pads, die U1 in the middle with its six pillars, the interposer's line to the pillars and the die's line between them, and the marked area as a red dashed box" width="750">

The note at the bottom is right, as in example 05: the die reaches over the interposer strip by 15 µm on both
sides. The test case is drawn like this.

Choose **File > Save layout and stackup**. Leave **Simplify the shapes** ticked. The window proposes
`t582_assembly_layout.gds`; we saved it as `t582_assembly.gds`, and the file names below follow from that. The
composer writes the assembly's layout and stackup: [`t582_assembly.gds`](finished/t582_assembly.gds) and
[`t582_assembly.xml`](finished/t582_assembly.xml). U1 comes from its EM export: without the resistor, with the REF
patch and the two device ports.

<img src="images/3_saved.png" alt="After saving: next, add the ports in KLayout; U1: 1 device replaced by 2 ports; after the simulation, Create Circuit in KLayout puts the PDK models of the devices back between their ports" width="460">

## Step 4: The probe ports, in KLayout

Click **Open in KLayout**. The probe ports are drawn once, on the whole assembly: the split in step 5 takes them
along into the model where they belong.

If you start here with [`finished/t582_assembly.gds`](finished/t582_assembly.gds): it already has the four probe
ports. Look at them, or delete them and draw them again; don't add a second set.

At each end of the line, a GSG probe touches three pads: ground, signal, ground. In the model, that is two ports
per end, one in each gap between the signal pad and a ground pad:

<img src="images/ports.svg" alt="The assembly from above with the six ports of its export: P1 and P2 in the gaps of the left GSG probe pads, P3 and P4 at the right ones, and P5 and P6 at the rsil in the die, between the two signal bumps; at the signal bumps the tube ports of the split, without numbers. Enlarged: the left probe end, with P1 pointing from the signal pad up to the ground pad and P2 down to the other ground pad; and the rsil, with P5 (PLUS) and P6 (MINUS) at the ends of the Metal1, on the edges of the REF patch" width="900">

1. Press **EM Port**, hold **Shift** and click into the gap above the left signal pad. The target layer is
   `TopMetal2`, the interposer's top metal. That is **port 1**.
2. Do the same in the gap below it: **port 2**. In its settings, set the direction to **-Y**, so that both ports
   point from the signal pad to a ground pad.
3. The same at the right end: **port 3** above (Y), **port 4** below (-Y).
4. Look at the **Devices** line: it counts the die's resistor as replaced in its own layout, with its two ports.
5. Press **Export for EM...**. This writes the model of the whole assembly,
   [`t582_assembly_em.simcfg`](finished/t582_assembly_em.simcfg), with its layout `t582_assembly_em.gds` and its
   port map. It has six ports: your four probe ports, then the resistor's two, as ports 5 and 6.

You draw only P1 to P4. P5 and P6 come with the die's EM export from step 1. The tube ports at the signal bumps
are not ports of the export: the split makes them in step 5, and the join connects them again.

## Step 5: Split at the bumps

Back in the composer, the bottom line now offers the next step:

<img src="images/5_ready.png" alt="The composer after the export in KLayout: the bottom line says Next: simulate it in setupEM, or split it at the bumps, with the button Split at the bumps" width="750">

Press **Split at the bumps...** (or choose it in the **File** menu). The dialog shows the die's part of the
assembly from above, with the bumps of the exported model.

**Click the two signal bumps**, the middle one of each group of three. The dialog counts: 2 signal bumps become
ports, 4 ground bumps stay copper.

<img src="images/5_split.png" alt="The split dialog: die U1 from above, the two signal bumps in the middle row marked red, the four ground bumps brown, the interposer line from both sides and the die's line between the signal bumps, with the gap for the resistor" width="650">

Between the two signal bumps you see the die's line, with a gap in the middle: that is where the resistor sits.
Press **Split**.

The composer writes one file for setupEM, [`t582_assembly_split.simcfg`](finished/t582_assembly_split.simcfg),
the two pieces in [`t582_assembly_split_pieces/`](finished/t582_assembly_split_pieces/), and a port map for
Create Circuit, [`t582_assembly_split_portmap.json`](finished/t582_assembly_split_portmap.json):

| Piece | What is in it | Ports, numbered in the piece |
|---|---|---|
| `interposer` | the interposer, the ground pillars up to the cut | 1 to 4: the probe ports; 5, 6: tube ports up to the cut |
| `U1` | the die, the ground pillars from the cut up | 1, 2: the resistor's ports; 3, 4: tube ports down from the cut |

The resistor's ports stay ports of the whole: in the joined result they are ports 5 and 6, as in the export of
step 4. Each piece has its own layout (`.gds`), its own stackup (`.xml`, cut at the bumps) and its own settings
(`.simcfg`). Your marks are kept: a second split starts with them.

<img src="images/5_done.png" alt="After the split: next, simulate it in setupEM; setupEM opens the split model with its pieces interposer and U1 in the list of models, and Start Simulation runs them one after another and joins the results" width="460">

## Step 6: Simulate in setupEM

Click **Open in setupEM**. setupEM shows the two pieces on its **Create Model** tab:

<img src="images/6_setupem.png" alt="setupEM's Create Model tab with the pieces of t582_assembly_split: interposer, the interposer with the bumps up to the cut, and U1, the die with its bumps from the cut up" width="750">

Their frequencies, mesh and solver settings are the same for both. Set them on the **Create Model** tab before you
start: **0** to 110 GHz in steps of 1 GHz, mesh 5 µm, order 2, and a margin of 50 µm with 50 µm of air around the
model (instead of the defaults). The unknowns and times below are for these settings.

> **Warning: start the sweep at 0 GHz.** Create Circuit (step 7) needs the EM result at DC. With a start at 0 GHz,
> gds2palace adds two low frequencies (10 and 20 MHz) and takes the DC point from them. With a start at 1 GHz,
> the DC point is extrapolated from 1 and 2 GHz, and it can be far off. In this example, such a start put between
> 63 kΩ and 2 MΩ between the resistor's two ports, where nothing connects them; from 0 GHz, it is over 400 MΩ, as
> it should be. In a circuit with transistors, a wrong DC point shifts the bias.

Press **Start Simulation**. setupEM runs the interposer and the die one after another and joins them into one
6-port: the four probe ports and the resistor's two. **Join Pieces** joins the pieces' results again, without a
run.

On a 16-core Linux machine, Palace took the following. (We ran the model scripts that setupEM writes for the
pieces on that machine through gds2palace_mcp, then joined the results with **Join Pieces**; Start Simulation does
the same in one go.)

| Piece | Unknowns | Peak memory (as in Palace's log) | Time |
|---|---|---|---|
| `U1` | 536,000 | 4.8 G | 56 s |
| `interposer` | 914,000 | 7.7 G | 2 min 7 s |

## Where we are now

After step 6, there is one EM result of the whole path, joined from the two pieces:
`t582_assembly_split_dc_deembedded.s6p`, in `palace_model/t582_assembly_split_data/output/t582_assembly_split/`
next to the split's `.simcfg`. It has six ports:

- **1 to 4:** the probe ports, two per GSG probe end.
- **5 and 6:** the two ends of the resistor, in the die.

It holds everything an EM solver computes well: the lines, the via stacks, the bumps, from the probe pads up to
the resistor's ends. What it does not hold is the resistor itself: between ports 5 and 6 there is only the REF
patch. On its own, this result is not yet the line you built.

Left to do:

- **Step 7:** put the PDK's resistor model between ports 5 and 6. This gives a circuit with the four probe ports
  as its pins.
- **Step 8:** drive the circuit as the measurement does, one GSG probe at each end, and simulate it: the
  S-parameters from probe to probe.

## Step 7: Put the resistor back: Create Circuit, in KLayout

Putting the resistor back is a circuit simulator's job, and any circuit simulator with IHP's PDK models can do it.
How depends on whether it can read the S-parameter file itself:

- **ngspice**, used here, can't. So the EM result first becomes a circuit of its own, an equivalent circuit fitted
  to the S-parameters. Create Circuit does that, and puts the PDK's resistor next to it. That is this step.
- **A simulator with an S-parameter simulation**, such as Qucs-S, can. There, you place the `.s6p` file as a
  6-port block in your schematic, connect the resistor between its ports 5 and 6, join ports 1 and 2 and ports 3
  and 4 for the two GSG probes, and simulate. No fit is needed; steps 7 and 8 become one schematic.

What Create Circuit does with the files, and where step 8 takes over:

<img src="images/circuit.svg" alt="Flowchart of step 7: the joined EM result, the split's port map and IHP's PDK go into Create Circuit, which first fits the six-port EM result with snp2le and then wires the PDK's rsil between ports 5 and 6. Out comes one subcircuit with the four probe ports as pins. In step 8 the testbench includes it and ngspice writes the GSG S-parameters." width="900">

In KLayout, choose **EM > Create Circuit from EM Result...**:

1. **Port map**: the split's port map from step 5, `t582_assembly_split_portmap.json`. The **EM result** is filled
   in: the joined result, `t582_assembly_split_dc_deembedded.s6p`.
2. **Simulator**: ngspice, EM model by snp2le.
3. **IHP PDK**: the `ihp-sg13g2` folder of your PDK.
4. Press **Create**.

The circuit, `t582_assembly_split_dc_deembedded_ngspice.cir` next to the EM result, is one subcircuit with four
pins, the probe ports. Inside: the EM result as an equivalent circuit (fitted by snp2le), and the PDK's `rsil`
between ports 5 and 6, with the width and length of the die's resistor.

The result line names the fit order: Create Circuit makes the equivalent circuit larger until it fits the EM
result closely. Here it took order 10. More in the
[plug-in's guide](https://github.com/VolkerMuehlhaus/klayout_em_export/blob/main/doc/userguide/klayout_em_export_userguide.md#creating-the-circuit).

## Step 8: Simulate the circuit in ngspice

The testbench [`tb_gsg_ngspice.cir`](finished/tb_gsg_ngspice.cir) puts one 50 Ω GSG probe at each end: it joins
port 1 with port 2 and port 3 with port 4, as a GSG probe drives both gaps at once. It computes the S-parameters
from 1 to 110 GHz, and the PDK's `rsil` alone at DC, for comparison.

In the folder `finished`, copy the PDK's ngspice settings next to the testbench and run it:

```bash
cp $PDK_ROOT/$PDK/libs.tech/ngspice/.spiceinit .
ngspice -b tb_gsg_ngspice.cir
```

It writes [`t582_gsg_ngspice.s2p`](finished/t582_gsg_ngspice.s2p), and prints the resistor alone:

```text
r_rsil = 8.116372e+00
```

8.1 Ω: the sheet, 7 Ω for one square, and the contact resistance at both ends.

From probe to probe:

| | |
|---|---|
| series resistance at DC | 10.4 Ω |
| series resistance at 1 GHz | 11.4 Ω |
| S21 at 10 GHz | −1.38 dB |
| S21 at 100 GHz | −2.64 dB |

At DC, the resistor is 8.1 Ω of the 10.4 Ω. The other 2.3 Ω are the wiring around it: Metal1, the via stacks, the
bumps and the lines on die and interposer. Above DC, the series resistance rises steeply up to about 3 GHz
(12.9 Ω there) and then stays near 13 Ω. The rise comes from the wiring: the EM result with an ideal 8.1 Ω
resistor between ports 5 and 6 shows the same rise.

## Check: the whole assembly in one model

Does the split give the right answer? To check, we simulated the whole assembly in one model, with the same
ports and settings, and made its circuit the same way: Create Circuit with the port map of step 4's export and
the whole assembly's result. This is not part of the normal way: it is in a folder of its own,
[`finished/whole_assembly_check/`](finished/whole_assembly_check/), with its testbench
[`tb_gsg_ngspice_whole.cir`](finished/whole_assembly_check/tb_gsg_ngspice_whole.cir).
[`compare.py`](finished/whole_assembly_check/compare.py) compares the two, first as EM results, then as circuits:

<img src="finished/whole_assembly_check/split_vs_whole.png" alt="S11 and S21 of the circuits from GSG probe to GSG probe, split and joined against the whole assembly, magnitude, phase and difference, 1 to 110 GHz: the curves lie on top of each other" width="900">

| Frequencies | Largest difference, EM results (36 S-parameters) | Largest difference, circuits (GSG) |
|---|---|---|
| up to 10 GHz | 0.002 | 0.006 |
| up to 30 GHz | 0.006 | 0.010 |
| up to 110 GHz | 0.014 | 0.024 |

The split and joined model gives the same answer as the whole assembly, both as EM results and with the resistor
put back: S21 within 0.09 dB up to 110 GHz. S11 is below −10 dB everywhere; its dip near 100 GHz moves a little.
The series resistance at DC is 10.42 Ω split and 10.45 Ω whole. At 1 GHz, where it still rises steeply with
frequency, it is 11.4 Ω split and 12.0 Ω whole.

The whole assembly had 1,233,000 unknowns, 10.6 G of peak memory and 4 min 7 s. Here, the split isn't faster: the
two pieces together took 3 min 3 s. Its gain is that each chip is a model of its own, and that a change in the die
only needs the die again.

## Without devices to replace

Not every die has PDK devices on the path you simulate: a die with only lines, an inductor or a transformer has
nothing to replace. Then the way is shorter:

- **Step 1 falls away.** The die needs no EM export. On its page, the **Devices** row stays at *as drawn (no EM
  export)*, and the composer takes the die from its own layout.
- **Steps 2 to 6 stay the same.** The export of step 4 has only your probe ports, and the joined result is a
  4-port.
- **Steps 7 and 8 are optional.** The joined result is already the answer, from probe to probe: use it in your
  circuit simulator directly, or make a circuit of it with Create Circuit and the split's port map, as in step 7.
  Without devices, the start at 0 GHz still matters if you make a circuit of it.

A die whose resistors you leave in the EM model on purpose (**include resistors** unticked in step 1, or no EM
export at all) gets them as sheets of their drawn size, with the stackup's sheet resistance. That misses the
PDK's contact resistance and width correction, so their values come out too low (`rhigh` and `rppd` by about
10 % in the plug-in's resistor test). A die with transistors
always needs step 1 because an EM solver can't simulate them.

## Take a shortcut

| Start at | With |
|---|---|
| Step 2, in the composer | the die's EM export [`t582_assembly/chiplets/T582_die_rsil_em_portmap.json`](t582_assembly/chiplets/T582_die_rsil_em_portmap.json) |
| Step 4, in KLayout | [`finished/t582_assembly.gds`](finished/t582_assembly.gds), [`.xml`](finished/t582_assembly.xml) and [`.lyp`](finished/t582_assembly.lyp) |
| Step 5, in the composer | the exported model [`finished/t582_assembly_em.simcfg`](finished/t582_assembly_em.simcfg), with the probe ports |
| Step 6, in setupEM | [`finished/t582_assembly_split.simcfg`](finished/t582_assembly_split.simcfg) |
| Step 6, without the window | the model scripts in [`finished/t582_assembly_split_pieces/`](finished/t582_assembly_split_pieces/), run in that folder |
| Step 7, in KLayout | [`finished/t582_assembly_split_portmap.json`](finished/t582_assembly_split_portmap.json), after the simulation |
| The check | [`finished/whole_assembly_check/whole_assembly.simcfg`](finished/whole_assembly_check/whole_assembly.simcfg) |

The Palace models and results are not in the repository (`palace_model` folders are ignored by git), and so
neither are the circuits of step 7, which are written next to the results. If you work through the steps in this
folder, your own files (such as `t582_assembly_layout.gds`) show up as new files in git: work in a copy of the
folder, or delete them afterwards. To make everything else in this folder:

```bash
python tools/make_example_06.py
```

It needs KLayout, IHP's PDK and klayout_em_export next to this repository, and setupEM.

## Data source

| Files | Source |
|---|---|
| the layouts of interposer and die | IHP's T582 test layouts, from a thermal test case of gds2palace (`thermal_simulation_using_Elmer_advanced_v2`), as in [example 05](../05_thermal/) |
| the resistor in the die | added by us: an `rsil` pcell of [IHP's PDK](https://github.com/IHP-GmbH/IHP-Open-PDK), with via stacks, in a gap cut into the die's TopMetal2 line |
| the probe ports | the same four gap ports as IHP's EM test case of this line |
| the KiCad file [`t582_assembly.chiplet`](t582_assembly/outputs/t582_assembly.chiplet) | the one of example 05, with the die's layout changed |

The inputs are made with [`tools/make_example_06_inputs.py`](../../tools/make_example_06_inputs.py), everything
else with [`tools/make_example_06.py`](../../tools/make_example_06.py), the pictures and sketches with
[`tools/make_example_06_pictures.py`](../../tools/make_example_06_pictures.py).
