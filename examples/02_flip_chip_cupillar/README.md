# Example 02: flip chip on copper pillars

A die on an interposer, face down, connected by copper pillar bumps. A ground-signal-ground line
goes from the die to the interposer.

<img src="model_3d.png" alt="3D view of a flip chip on an interposer" width="700">

*3D view, true to scale. The die and the underfill are drawn transparent.*

Lifted off, you can see what connects to what:

<img src="model_exploded.png" alt="The same die, lifted off the interposer" width="620">

## The assembly

In [`assembly.chiplet`](assembly.chiplet), the die is flipped and has a bump type:

```yaml
  - id: "die1"
    type: "die"
    technology: "sg13g2"
    orientation: "flip_chip"
    connection: "cupillar_opt1"
```

The bump type `cupillar_opt1` is IHP's copper pillar: 28 µm copper and 16 µm solder, 44 µm in
total. It is defined in [`interconnect_methods.json`](../../test_data/interconnect_methods.json).
The materials are in [`connection_materials.json`](../../test_data/connection_materials.json).

## Combine the stackups

```bash
chiplet_xml_composer \
    --chiplet-file examples/02_flip_chip_cupillar/assembly.chiplet \
    --stackup intm4tm2=test_data/interposer_IntM4TM2.xml \
    --stackup sg13g2=test_data/SG13G2_die.xml \
    --attach die1=Passive \
    --interconnect-methods test_data/interconnect_methods.json \
    --connection-materials test_data/connection_materials.json \
    --boundary-layer die1=900 \
    -o examples/02_flip_chip_cupillar/combined.xml
```

<img src="../../doc/images/options.svg" alt="What each option is for" width="800">

## The result

[`combined.xml`](combined.xml) in the stackup preview of setupEM:

<img src="combined_preview.png" alt="Combined stackup" width="560">

- **Below:** the interposer, unchanged.
- **Middle:** the underfill, `die1_bondline`, with the two bump layers. In the layout they are on GDS
  layers 500 and 501, [not on 1500 and 1501](../../doc/USAGE.md#the-bumps-of-each-die).
- **Above:** the die, upside down. Its silicon is now on top, and its `TopMetal2_2` is at the
  bottom, on the bumps.

The bottom of the die is 44 µm above the top metal of the interposer. The sketch shows why the
underfill is only 42.1 µm thick:

<img src="../../doc/images/bump_height.svg" alt="Bump height" width="680">

## Simulate

Load [`layout.gds`](layout.gds) and `combined.xml` in setupEM, with **Read this datatype
(purpose)** set to `0, 35` and **Dielectric stackup: oversize by** set to `0`, and add two ports:

| Port | GDS layer | Target layer | Direction |
|---|---|---|---|
| 1, on the die | 201 | `TopMetal2_2` | x |
| 2, on the interposer | 202 | `TopMetal2` | x |

Next: [example 03](../03_two_dies/), two dies.
