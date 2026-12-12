# Example 04: from KiCad to a simulation

Two chips were placed on an interposer in KiCad. How good is the connection from the interposer to
a chip? In this example, we go from the KiCad export to a model that answers this question.

<img src="images/7_model.png" alt="3D view of the finished model: three copper pillars between interposer and die" width="700">

*This is where we will end up: three copper pillars between the interposer and chip U1. True to scale.*

> **Where the data comes from:** the assembly and its layouts are from **IHP**, their example
> **[two_die_interposer](https://github.com/IHP-GmbH/ADK-Tools/tree/fba4b8fe50073c74d56624e9de9fa174805facf2/examples/two_die_interposer)**
> in [ADK-Tools](https://github.com/IHP-GmbH/ADK-Tools). It is not our design, and we did not change the files.
> More under [Data source](#data-source).

## The way in one picture

<img src="../../doc/images/files.svg" alt="The files, from KiCad to the S-parameters, and the program that makes each of them" width="850">

The composer makes one layout and one stackup from all chips (steps 1 to 5). In KLayout, you add the
ports (step 6). Then setupEM opens with the model (step 7). In this example, the files are called
`two_die_interposer` instead of `demo`. More under
[Which file comes from where](../../doc/GUI.md#which-file-comes-from-where).

## Before you start

- Install the window: `pip install -e ".[gui]"` in the repository folder.
- For steps 6 and 7, you need [KLayout](https://www.klayout.de) with
  [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export).
- Get the layout of the two chips. It is too large for this repository (35 MB), so this command
  downloads it from IHP:

  ```bash
  python examples/04_from_kicad/get_die_layout.py
  ```

## Step 1: Open the KiCad export

Start `chiplet_xml_composer_gui`, choose **File > Open**, and open
[`two_die_interposer/outputs/two_die_interposer.chiplet`](two_die_interposer/outputs/two_die_interposer.chiplet).

<img src="images/1_open.png" alt="The window after opening the file: an interposer and two dies, still empty" width="750">

The window already knows a lot: there are two dies, U1 and U2, both flip chips, each with its own
type of bumps. But it does not know yet what the chips are made of. That is not in KiCad's file. The
bottom line tells you what to do next.

## Step 2: Say what the chips are made of

Follow the bottom line. It asks for:

1. **The stackup of the interposer:** choose [`interposer_IntM4TM2.xml`](../../test_data/interposer_IntM4TM2.xml)
   in the folder `test_data`.
2. **The stackup of the dies:** choose [`SG13G2_die.xml`](../../test_data/SG13G2_die.xml), in the same
   folder. Both dies use it.
3. **The bump file:** choose [`interconnect_methods.json`](interconnect_methods.json) in the folder of
   this example. U2 has a bump type that the window does not come with.
4. **The thickness:** IHP's file has other values than our stackups. Accept IHP's: click **Use 300 µm**,
   then **Use 750 µm** twice.

<img src="images/2_assembly.png" alt="The window with the complete assembly, the bottom line is green" width="750">

The bottom line is green, and tells you what comes next. You can see why U2 sits lower than U1: its bumps are only 24 µm high, those
of U1 are 44 µm.

## Step 3: Look at it from above

Go to the **Layout** tab.

<img src="images/3_layout.png" alt="The interposer with the two dies from above" width="750">

This is IHP's layout, put together: the interposer, the dies at their places and mirrored as flip
chips, and 116 bumps. No bump is red, so all of them land on their pads.

## Step 4: Choose what to simulate

The interposer is 6.5 mm wide. Simulating everything would take far too long, and we only want to
know about one connection.

Zoom in to the top of U1, with the mouse wheel. The three bumps there are a ground-signal-ground
connection. **Drag a rectangle around them.** About 260 × 110 µm is right, it need not be exact.

<img src="images/4_area.png" alt="A rectangle around the three bumps at the top of U1" width="750">

## Step 5: Save layout and stackup

Choose **File > Save layout and stackup**, and leave **Simplify the shapes** on.

<img src="images/5_save.png" alt="The dialog for saving the layout" width="400">

After a few seconds, you have three files that belong together:

| File | What is in it |
|---|---|
| `two_die_interposer_layout.gds` | interposer and U1 inside your rectangle, ready for the simulation |
| `two_die_interposer_layout.xml` | the stackup for it: interposer, bumps and U1 |
| `two_die_interposer_layout.lyp` | names and colors of the layers, for KLayout |

U2 is in none of them: your rectangle does not reach it.

The window then tells you how to go on:

<img src="images/5_next.png" alt="After saving: next, add the ports in KLayout" width="430">

## Step 6: Add the ports

We want to know what happens between the interposer and the chip. So we need a port at each end: one
on the interposer, one on the chip.

1. Click **Open in KLayout**. Press **F2** there to see all of the layout.
2. Look at the list of layers: they have names, and you see only what you need: the top metals, the bumps, and your
   rectangle. If you see a long list of SG13G2 layers instead, choose **File > Load Layer Properties** and open the
   `.lyp` file from step 5.

   <img src="images/6_layers.png" alt="KLayout with the saved layout: the Layers list has a group for the interposer, for U1 and for the bumps, with the layer names of the combined stackup" width="750">

   *The Layers list, as the composer made it: a group for each part, with the names of the combined stackup. The
   layers of U1 end in `_2` or `_3`: each name may occur only once in the assembly, and the interposer and U2 use
   some of the same names. Shown are only the metals where
   ports go, the bumps, and your rectangle (red).*
3. Look at the EM panel: its stackup is the `.xml` file from step 5. If it is another one, choose that file there.
4. Press **EM Port**. Hold **Shift** and click into the gap where the picture shows **port 1**. The
   dialog shows **Target layer** `TopMetal2`, the metal of the interposer. Press OK.
5. Do the same for **port 2**. Its target layer is `TopMetal2_3`, the metal of U1.

<img src="images/6_ports.png" alt="Where the two ports are" width="700">

*Orange: the interposer. Blue: the chip. Brown: the bumps. Red: the ports.*

The panel may say that it found no ground. That is all right: these two ports have their ground next to
them, at the other side of the gap.

Now press **Export for EM...**. Your rectangle is already the region to export.

## Step 7: Simulate

setupEM opens with your model. Set your frequency range, and you are ready to start.

What you simulate now is the model at the top of this page. Its S-parameters tell you how well the
three pillars carry your signal.

The model is small: meshing it takes less than a minute. We have not run the simulation itself, so
there is no result here to compare with.

## Take a shortcut

You want to skip some steps? The folder [`finished`](finished/) has what you get on the way:

| Start at | With |
|---|---|
| Step 6, in KLayout | [`assembly.gds`](finished/assembly.gds), [`assembly.xml`](finished/assembly.xml) and [`assembly.lyp`](finished/assembly.lyp) |
| Step 7, in setupEM | [`assembly_em.simcfg`](finished/assembly_em.simcfg), with the ports |

## Data source

| Files | Source | License |
|---|---|---|
| everything in `two_die_interposer/` | IHP, [ADK-Tools, example two_die_interposer](https://github.com/IHP-GmbH/ADK-Tools/tree/fba4b8fe50073c74d56624e9de9fa174805facf2/examples/two_die_interposer) (version fba4b8f, 2 Dec 2026) | [GPL 3.0](https://github.com/IHP-GmbH/ADK-Tools/blob/fba4b8fe50073c74d56624e9de9fa174805facf2/LICENSE) |
| `interconnect_methods.json` | IHP, [IHP-Interconnect-IntM4TM2](https://github.com/IHP-GmbH/IHP-Interconnect-IntM4TM2/blob/e258d13ae04b58d8c808a2166a85f41945ba6592/manifest/interconnect_methods.json) (version e258d13) | [Apache 2.0](interconnect_methods.LICENSE.txt) |

These files are unchanged. IHP made the assembly to test their tools. The bumps of U2, `vendorx_microbump`, are
marked as a demo by IHP and are not a real product.

The files in `finished/` and the pictures are made from IHP's layouts, with
[`make_example_04.py`](../../tools/make_example_04.py).
