# Examples

Six assemblies of dies on IHP's IntM4TM2 interposer. Each folder has a README that explains what you see.
Run the commands in the repository folder.

## The basics

Small, made-up assemblies, one idea each. The stackups are combined on the command line.

<table>
<tr>
<td width="33%" valign="top">
<a href="01_direct_bond/"><img src="images/01_direct_bond.png" alt="Example 01: a die face up on the interposer" width="100%"></a>
<h3><a href="01_direct_bond/">01 Direct bond</a></h3>
A die face up on the interposer. The simplest case.
</td>
<td width="33%" valign="top">
<a href="02_flip_chip_cupillar/"><img src="images/02_flip_chip_cupillar.png" alt="Example 02: a die face down on copper pillars" width="100%"></a>
<h3><a href="02_flip_chip_cupillar/">02 Flip chip</a></h3>
A die face down on copper pillars. Start here for EM simulation.
</td>
<td width="33%" valign="top">
<a href="03_two_dies/"><img src="images/03_two_dies.png" alt="Example 03: two dies with a connection from chip to chip" width="100%"></a>
<h3><a href="03_two_dies/">03 Two dies</a></h3>
A connection from chip to chip.
</td>
</tr>
</table>

## Step by step, from KiCad

Real layouts, from the KiCad export to the finished model, in the window. Each step with a picture.

<table>
<tr>
<td width="33%" valign="top">
<a href="04_from_kicad/"><img src="images/04_from_kicad.png" alt="Example 04: three copper pillars between interposer and die, with two ports" width="100%"></a>
<h3><a href="04_from_kicad/">04 EM simulation</a></h3>
IHP's assembly of two chips. How good is the connection from the interposer to a chip? From the KiCad export to
a model for setupEM, with the ports added in KLayout.
</td>
<td width="33%" valign="top">
<a href="05_thermal/"><img src="images/05_thermal.png" alt="Example 05: heat flux through the copper pillars, from the die down into the interposer" width="100%"></a>
<h3><a href="05_thermal/">05 Thermal simulation</a></h3>
A die with eight transistors, face down on copper pillars. How hot does each transistor get? From the die's
layout and the KiCad export to the temperature of each device, solved with Elmer.
</td>
<td width="33%" valign="top">
<a href="06_em_split/"><img src="images/06_em_split.png" alt="Example 06: the split dialog, die U1 from above with its two signal bumps marked" width="100%"></a>
<h3><a href="06_em_split/">06 EM, split at the bumps</a></h3>
A signal from probe to probe, through a resistor in the die. The resistor becomes ports in the die's own layout;
the assembly goes into two EM models, interposer and die, cut at the bumps and joined in setupEM; Create Circuit
puts the PDK resistor back for ngspice. Checked against the whole assembly in one model.
</td>
</tr>
</table>

## The stackups

All examples use the same two stackups: IHP's IntM4TM2 interposer (250 µm) and an SG13G2 die (200 µm).

<table>
<tr>
<td width="50%" align="center">
<a href="../test_data/interposer_IntM4TM2.xml"><img src="../test_data/interposer_IntM4TM2_preview.png" alt="Interposer stackup" width="100%"></a>
<b><a href="../test_data/interposer_IntM4TM2.xml">Interposer</a></b>
</td>
<td width="50%" align="center">
<a href="../test_data/SG13G2_die.xml"><img src="../test_data/SG13G2_die_preview.png" alt="Die stackup" width="100%"></a>
<b><a href="../test_data/SG13G2_die.xml">Die</a></b>
</td>
</tr>
</table>

Pictures on this page: [`tools/make_example_cards.py`](../tools/make_example_cards.py).
