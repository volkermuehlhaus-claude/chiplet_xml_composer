# Examples

| | | |
|---|---|---|
| [<img src="01_direct_bond/model_3d.png" alt="Example 01" width="260">](01_direct_bond/) | [<img src="02_flip_chip_cupillar/model_3d.png" alt="Example 02" width="260">](02_flip_chip_cupillar/) | [<img src="03_two_dies/model_3d.png" alt="Example 03" width="260">](03_two_dies/) |
| **[01 Direct bond](01_direct_bond/)**: a die face up on the interposer. The simplest case. | **[02 Flip chip](02_flip_chip_cupillar/)**: a die face down on copper pillars. Start here for EM simulation. | **[03 Two dies](03_two_dies/)**: a connection from chip to chip. |

<a href="04_from_kicad/"><img src="04_from_kicad/images/7_model.png" alt="Example 04" width="400"></a>

**[04 From KiCad](04_from_kicad/)**: IHP's assembly of two chips, step by step from the KiCad export to
the simulation model. The window does the work, and makes the layout, too.

The examples use the same two stackups, IHP's IntM4TM2 interposer (250 µm) and an SG13G2 die
(200 µm):

| [Interposer](../test_data/interposer_IntM4TM2.xml) | [Die](../test_data/SG13G2_die.xml) |
|---|---|
| <img src="../test_data/interposer_IntM4TM2_preview.png" alt="Interposer stackup" width="400"> | <img src="../test_data/SG13G2_die_preview.png" alt="Die stackup" width="400"> |

Run the commands in the repository folder.
