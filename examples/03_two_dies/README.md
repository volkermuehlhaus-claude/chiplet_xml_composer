# Example 03: two dies

Two identical dies, face down on one interposer. A ground-signal-ground line connects them, from
chip to chip.

<img src="model_3d.png" alt="3D view of two flip chips on an interposer" width="750">

*3D view, true to scale. The dies and the underfill are drawn transparent.*

Lifted off, you can see the line on the interposer:

<img src="model_exploded.png" alt="The same dies, lifted off the interposer" width="700">

## The assembly

[`assembly.chiplet`](assembly.chiplet) has two dies, `die1` and `die2`, with the same technology
and the same bumps:

```yaml
  - id: "die1"
    type: "die"
    technology: "sg13g2"
    orientation: "flip_chip"
    connection: "cupillar_opt1"
  - id: "die2"
    type: "die"
    technology: "sg13g2"
    orientation: "flip_chip"
    connection: "cupillar_opt1"
```

## Combine the stackups

As in example 02, but each die has its own `--attach` and `--boundary-layer`:

```bash
chiplet_xml_composer \
    --chiplet-file examples/03_two_dies/assembly.chiplet \
    --stackup intm4tm2=test_data/interposer_IntM4TM2.xml \
    --stackup sg13g2=test_data/SG13G2_die.xml \
    --attach die1=Passive --attach die2=Passive \
    --interconnect-methods test_data/interconnect_methods.json \
    --connection-materials test_data/connection_materials.json \
    --boundary-layer die1=900 --boundary-layer die2=901 \
    -o examples/03_two_dies/combined.xml
```

## The result

Both dies and the interposer have a `TopMetal2`. In [`combined.xml`](combined.xml) they are kept
apart by name and by GDS layer:

<img src="../../doc/images/two_dies.svg" alt="Three TopMetal2 layers with different names and GDS layers" width="750">

The stackup preview of setupEM shows one die at a time, and an overview of both:

| die1 | die2 | Overview |
|---|---|---|
| <img src="combined_preview_die1.png" alt="Stackup of die1" width="280"> | <img src="combined_preview_die2.png" alt="Stackup of die2" width="280"> | <img src="combined_preview_topology.png" alt="Overview of both dies" width="280"> |

## The layout

<img src="../../doc/images/layer_numbers.svg" alt="Layout with GDS layer numbers" width="850">

The bumps of both dies are on the same GDS layers, 500 and 501. The tool tells them apart by the
underfill outlines, see [The bumps of each die](../../doc/USAGE.md#the-bumps-of-each-die).

## Simulate

Load [`layout.gds`](layout.gds) and `combined.xml` in setupEM, with **Read this datatype
(purpose)** set to `0, 35` and **Dielectric stackup: oversize by** set to `0`, and add two ports:

| Port | GDS layer | Target layer | Direction |
|---|---|---|---|
| 1, on die1 | 201 | `TopMetal2_2` | x |
| 2, on die2 | 202 | `TopMetal2_3` | x |
