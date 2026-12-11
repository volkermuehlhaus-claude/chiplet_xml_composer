# Example 01: direct bond

A die on an interposer, face up, without bumps. This is the simplest case.

<img src="model_3d.png" alt="3D view of a die, face up on an interposer" width="650">

*3D view, true to scale. The die is drawn transparent.*

## The assembly

The silicon of the die sits on the topmost dielectric of the interposer, `Passive`. The pads of
the die are on the top side.

<img src="../../doc/images/direct_bond.svg" alt="Cross section of a die, face up on an interposer" width="700">

In [`assembly.chiplet`](assembly.chiplet), the die has neither `orientation` nor `connection`, so
it is face up and without bumps:

```yaml
  - id: "die1"
    type: "die"
    technology: "sg13g2"
```

## Combine the stackups

```bash
chiplet_xml_composer \
    --chiplet-file examples/01_direct_bond/assembly.chiplet \
    --stackup intm4tm2=test_data/interposer_IntM4TM2.xml \
    --stackup sg13g2=test_data/SG13G2_die.xml \
    --attach die1=Passive \
    -o examples/01_direct_bond/combined.xml
```

## The result

[`combined.xml`](combined.xml) in the stackup preview of setupEM:

<img src="combined_preview.png" alt="Combined stackup" width="560">

- **Below:** the interposer, unchanged.
- **Above:** the die. Its GDS layers are 1000 higher, so its `TopMetal2` is now on 1134.
- **New names:** layers that the interposer has, too, get a `_2`, such as `TopMetal2_2`.

## The layout

[`layout.gds`](layout.gds) has only the two outlines and some pads, to show where things are. Bond
wires and the glue under the die are not part of the model.

Next: [example 02](../02_flip_chip_cupillar/), a flip chip on bumps.
