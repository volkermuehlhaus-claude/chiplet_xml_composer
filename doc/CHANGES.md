# Changes

## Highlights

- **Stackup format 4.0** (0.7.0): thermal tables in °C, layers for thermal models only and temperature coefficients of
  the dies come into the combined stackup. [How it works](HOW_IT_WORKS.md#stackup-format-40).
- **Stackups for the technology** (0.7.0): the window suggests gds2palace's stackup files for each part.
  [How it works](GUI.md#you-have-a-chiplet-file-from-kicad).
- **EM models split at the bumps** (0.6.0): one model for the interposer and one for each die, joined by setupEM.
  The dies' PDK devices become ports and are put back in the circuit by Create Circuit.
  [Example 06](../examples/06_em_split/).
- **Thermal models of an assembly** (0.5.0): the dies' heat sources come from their thermal exports.
  [Example 05](../examples/05_thermal/).
- **The window** (0.3.0): assemblies from KiCad, the layout of the whole assembly, on to KLayout and setupEM.
  [GUI.md](GUI.md).

## 0.7.0

Needs gds2palace 0.18.0 or newer.

**New**
- **Stackup format 4.0**: a die's thermal tables in °C, layers for thermal models only and temperature coefficients
  come into the combined stackup, which then says format 4.0. If the stackups name the kinds of simulation they are
  made for, the combined one names those they have in common. [How it works](HOW_IT_WORKS.md#stackup-format-40).
- **Stackups for the technology**: the picture shows each part's technology next to its name (**U1** sg13g2), its
  page shows where it comes from (the `.chiplet` file), and **Choose** lists
  the stackup files whose name has it first. When gds2palace has exactly one, the line at the bottom offers it with
  one click. [How it works](GUI.md#you-have-a-chiplet-file-from-kicad).
- The command line's message for a missing `--stackup` names gds2palace's stackup files for that technology.
- [Notes for AI agents](FOR_AI_AGENTS.md) for an assistant that helps a designer: the tools around the composer, what
  to ask first, and the whole way from the KiCad export to setupEM and setupThermal through the Python API and the
  KLayout plug-in, without the window.

**Fixes**
- Two thermal tables with the same name and the same numbers, one in °C and one in kelvin, are no longer taken for
  the same table.

## 0.6.0

**New**
- **Split at the bumps** (File menu, EM): the exported model of the assembly becomes a setupEM set of pieces, cut
  in the middle of the bumps. One Start Simulation runs them and joins the results. Needs setupEM 0.25.0.
  [How to use it](GUI.md#split-the-em-model-at-the-bumps).
- **Devices of the dies, for EM**: a die's EM export from the KLayout plug-in (0.9.0) brings its device ports
  and REF patches into the assembly. The split writes a port map, so Create Circuit puts the PDK models back on
  the joined result. [Devices of the dies, for EM](GUI.md#devices-of-the-dies-for-em).
- **Simulation: EM | Thermal** at the top of the right column: chosen first, for the whole assembly, kept with it.
- The file dialogs start in the folder the window was started in, until an assembly is open.
- A `.chiplet` file saved by the window has the bumps of the dies with their heights, and the technology names that
  chiplet-studio and the KiCad plug-in know (`sg13g2`, `intm4tm2`, ...). So chiplet-studio shows the dies at the
  same height. [Save your assembly](GUI.md#save-your-assembly). The `.chiplet` files of examples 02 and 03 have
  the bumps, too.
- If a `.chiplet` file gives other bump heights than the window, a hint says so: **Use the file's heights**.
- The window remembers the layout you saved last: after opening the assembly again, Split at the bumps and Open
  in setupEM go on from it.

**Fixes**
- A split that stops with a message writes nothing; before, the pieces could be written already.
- An unchanged piece keeps its fingerprint, so setupEM uses its results again. Before, every split looked like a
  change.
- A device's ports go into the saved area together, or not at all. A marked area that cuts through a device stops
  the save.
- The `.lyp` of an EM save lists the device ports: a second save no longer asks about ports that you didn't draw.
- Bumps drawn on datatype 0 are found in the Layout tab, as the save already took them.
- Command line: a mistyped option value or an output file that can't be written gives a message, not a traceback.
- A die's page shows its thermal export on two lines, name and heat sources, like the EM export; the name was cut
  off.

## 0.5.0

**New**
- Thermal save: the dies with a thermal export come from it, with their heat sources and powers; setupThermal
  opens with the model. [Example 05](../examples/05_thermal/).
- A die's export is checked against its layout, cell and stackup before the save.

## 0.4.2

- Solder values from NIST.

## 0.4.1

- The combined stackup names what a die's stackup loses in it.

## 0.4.0

- The window comes with IHP's bump file.

## 0.3.0

- The window: assemblies from KiCad, the layout of the assembly, layer names for KLayout.
  [Example 04](../examples/04_from_kicad/).

Older versions: see the git history.
