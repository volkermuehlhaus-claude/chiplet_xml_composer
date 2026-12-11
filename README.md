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
**stackups** only: you prepare the layout (GDS) of the assembly yourself, see
[Prepare the layout](doc/USAGE.md#4-prepare-the-layout).

## Try it

```bash
pip install -e .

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
`.chiplet` reader.

## Examples

| | | |
|---|---|---|
| [<img src="examples/01_direct_bond/model_3d.png" alt="Example 01" width="260">](examples/01_direct_bond/) | [<img src="examples/02_flip_chip_cupillar/model_3d.png" alt="Example 02" width="260">](examples/02_flip_chip_cupillar/) | [<img src="examples/03_two_dies/model_3d.png" alt="Example 03" width="260">](examples/03_two_dies/) |
| **[01 Direct bond](examples/01_direct_bond/)**: a die face up on the interposer | **[02 Flip chip](examples/02_flip_chip_cupillar/)**: a die face down on copper pillars | **[03 Two dies](examples/03_two_dies/)**: a connection from chip to chip |

## Documentation

- **[User guide](doc/USAGE.md):** start here.
- [Reference](doc/REFERENCE.md): all options, error messages, Python API.

For developers: [input file fields](doc/CHIPLET_FORMAT.md), [how it works
inside](doc/HOW_IT_WORKS.md), [notes for AI agents](doc/FOR_AI_AGENTS.md). Run the tests with
`python -m pytest`.
