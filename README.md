# chiplet_xml_composer

**Simulate chips on an interposer.** You have a stackup file for each chip and one for the
interposer. This tool combines them into one stackup file, so that you can simulate the whole
assembly with [setupEM](https://github.com/VolkerMuehlhaus/setupEM) or
[gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2).

<img src="examples/03_two_dies/model_3d.png" alt="Two dies on an interposer" width="700">

*Two SG13G2 dies, mounted face down on an IHP interposer. This is [example 03](examples/03_two_dies/).*

## Why this tool

IHP's [Open ADK](https://github.com/IHP-GmbH/IHP-Open-ADK) is the kit for designing chips on an interposer. You place
the dies in KiCad, export the assembly, check it with DRC and LVS, and look at it in 3D. For EM simulation, there are
stackup files for each technology on its own: for SG13G2 in gds2palace, for the interposer in its PDK.

What the kit does not give you is an EM model of the whole assembly. IHP's documentation says so itself:
"There is no committed path from the ADK into a solver in this release, and no interface for one is defined"
([Analysis and automation](https://github.com/IHP-GmbH/IHP-Open-ADK-docs/blob/996c6c17e454c8af826cbdc67a9631159cbfa0fb/docs/roadmap/02_analysis_and_automation.rst), release v2026.12). For IHP's own published
EM results, the stackups of the assemblies were "composed by hand"
([Multiphysics](https://github.com/IHP-GmbH/IHP-Open-ADK-docs/blob/996c6c17e454c8af826cbdc67a9631159cbfa0fb/docs/tools/08_multiphysics.rst)).

This tool fills that gap:

| An EM model of the assembly needs | The Open ADK has | chiplet_xml_composer adds |
|---|---|---|
| One stackup for interposer, bumps and all dies | a stackup per technology, and the height of each bump type | the combined stackup: each die at its height, turned over if it is a flip chip, with its own layer names and GDS numbers |
| One layout with all chips | the place of each die, and a GDS file per part | one GDS file for the simulation: dies placed and mirrored, each on its own layers, outlines added (in the window, for an assembly from KiCad) |
| Material values of the bumps | the names of the bump materials | their conductivities, for the usual bump metals |

The result is an ordinary stackup and layout for [setupEM](https://github.com/VolkerMuehlhaus/setupEM) and gds2palace.
Ports are added in KLayout with [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export), which knows
the layers of the assembly.

## How it works

<img src="doc/images/overview.svg" alt="Stackups, assembly and bumps go in, one combined stackup comes out" width="800">

The assembly is described in IHP's
[`.chiplet` format](https://github.com/IHP-GmbH/chiplet-system-spec). The tool combines the
**stackups**. You prepare the layout (GDS) of the assembly yourself, see
[Prepare the layout](doc/USAGE.md#4-prepare-the-layout). For an assembly from KiCad, the window
[makes it for you](doc/GUI.md#save-layout-and-stackup).

## Try it

Clone the repository and then, from within the repository, install it as a Python module with the GUI option enabled:

```bash
pip install -e ".[gui]"
chiplet_xml_composer_gui
```

<img src="doc/images/gui_window.png" alt="The window, with two dies on an interposer" width="700">

Choose your stackup files, pick how the dies are mounted, and save the result. See
[The window](doc/GUI.md).

Or use the command line:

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

Version 0.7.0: stackup format 4.0 (thermal tables in °C, layers for thermal models only), and the window suggests the
stackup files for each part's technology ([all changes](doc/CHANGES.md)). The installation needs Python and takes care of `gds2palace` (0.18.0 or newer) and IHP's
`.chiplet` reader. The window also needs [setupEM](https://github.com/VolkerMuehlhaus/setupEM); without it,
`pip install -e .` is enough.

## Examples

<table>
<tr>
<td width="50%" valign="top">
<a href="examples/01_direct_bond/"><img src="examples/images/01_direct_bond.png" alt="Example 01 Direct bond" width="400"></a><br>
<b><a href="examples/01_direct_bond/">01 Direct bond</a></b>: a die face up on the interposer
</td>
<td width="50%" valign="top">
<a href="examples/02_flip_chip_cupillar/"><img src="examples/images/02_flip_chip_cupillar.png" alt="Example 02 Flip chip" width="400"></a><br>
<b><a href="examples/02_flip_chip_cupillar/">02 Flip chip</a></b>: a die face down on copper pillars
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="examples/03_two_dies/"><img src="examples/images/03_two_dies.png" alt="Example 03 Two dies" width="400"></a><br>
<b><a href="examples/03_two_dies/">03 Two dies</a></b>: a connection from chip to chip
</td>
<td width="50%" valign="top">
<a href="examples/04_from_kicad/"><img src="examples/images/04_from_kicad.png" alt="Example 04 From KiCad" width="400"></a><br>
<b><a href="examples/04_from_kicad/">04 From KiCad</a></b>: step by step from a KiCad export to an EM model, with pictures
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="examples/05_thermal/"><img src="examples/images/05_thermal.png" alt="Example 05 Thermal" width="400"></a><br>
<b><a href="examples/05_thermal/">05 Thermal</a></b>: step by step to the temperature of each transistor of a die, solved with Elmer
</td>
<td width="50%" valign="top">
<a href="examples/06_em_split/"><img src="examples/images/06_em_split.png" alt="Example 06 EM split at the bumps" width="400"></a><br>
<b><a href="examples/06_em_split/">06 EM, split at the bumps</a></b>: the assembly in two EM models, interposer and die, joined in setupEM, the die's PDK resistor put back for ngspice, and checked against one model
</td>
</tr>
<tr>
<td colspan="2" align="center">
<b><a href="examples/">All examples</a></b>, with what each one shows
</td>
</tr>
</table>

## Documentation

- **[Questions from designers](FAQ.md):** short answers, from the first file to the result.
- **[The window](doc/GUI.md):** the easy way.
- **[User guide](doc/USAGE.md):** how it works, how to prepare the layout, and the command line.
- [Reference](doc/REFERENCE.md): all options, error messages, Python API.
- [Notes for AI agents](doc/FOR_AI_AGENTS.md): for an AI assistant that helps you, from the KiCad export to setupEM
  and back to the circuit, without the window; with the KLayout plug-in and the other tools.

For developers: [input file fields](doc/CHIPLET_FORMAT.md), [how it works
inside](doc/HOW_IT_WORKS.md). Run the tests with `python -m pytest`.
