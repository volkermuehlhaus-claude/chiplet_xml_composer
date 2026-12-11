# chiplet_xml_composer

**Simulate chips on an interposer.** You have a stackup file for each chip and one for the
interposer. This tool combines them into one stackup file, so that you can simulate the whole
assembly with [setupEM](https://github.com/VolkerMuehlhaus/setupEM) or
[gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2).

<img src="examples/03_two_dies/model_3d.png" alt="Two dies on an interposer" width="700">

*Two SG13G2 dies, mounted face down on an IHP interposer. This is [example 03](examples/03_two_dies/).*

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

The installation needs Python and takes care of `gds2palace` (0.13.0 or newer) and IHP's
`.chiplet` reader. The window also needs [setupEM](https://github.com/VolkerMuehlhaus/setupEM); without it,
`pip install -e .` is enough.

## Examples

| | | |
|---|---|---|
| [<img src="examples/01_direct_bond/model_3d.png" alt="Example 01" width="260">](examples/01_direct_bond/) | [<img src="examples/02_flip_chip_cupillar/model_3d.png" alt="Example 02" width="260">](examples/02_flip_chip_cupillar/) | [<img src="examples/03_two_dies/model_3d.png" alt="Example 03" width="260">](examples/03_two_dies/) |
| **[01 Direct bond](examples/01_direct_bond/)**: a die face up on the interposer | **[02 Flip chip](examples/02_flip_chip_cupillar/)**: a die face down on copper pillars | **[03 Two dies](examples/03_two_dies/)**: a connection from chip to chip |

**[04 From KiCad](examples/04_from_kicad/)** is a story with pictures: step by step from a KiCad export to the
simulation model.

## Documentation

- **[The window](doc/GUI.md):** the easy way.
- **[User guide](doc/USAGE.md):** how it works, how to prepare the layout, and the command line.
- [Reference](doc/REFERENCE.md): all options, error messages, Python API.

For developers: [input file fields](doc/CHIPLET_FORMAT.md), [how it works
inside](doc/HOW_IT_WORKS.md), [notes for AI agents](doc/FOR_AI_AGENTS.md). Run the tests with
`python -m pytest`.
