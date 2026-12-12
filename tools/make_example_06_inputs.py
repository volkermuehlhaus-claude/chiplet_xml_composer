"""Make the input files of examples/06_em_split: the T582 die with a series resistor in its line, the interposer
layout with the copper pillars, and the .chiplet file. Run once; the files are in the repository, so you need not
run it.

The die and the interposer are cut from the same thermal test case as in example 05 (see make_example_05_inputs.py),
but the die gets no transistors. Instead, its TopMetal2 line between the two signal pillars is cut in the middle,
and a low-value RSIL resistor of IHP's PDK is put in series:

- rsil, 8 x 8 um: one square of 7 Ohm/sq (the PDK's sheet resistance), plus a contact resistance at each end
  (the PDK's model: 4.5 Ohm um / w), turned so that it runs along the line;
- at each end, a via stack of IHP's PDK from Metal1 up to TopMetal2, and a Metal1 piece to the resistor's contacts;
- around it, a window without any other metal, via or fill below TopMetal2: the ground plane on Metal5 under the
  line and the fill would otherwise short the resistor. Drawn for the EM model, not checked against the design rules.

Needs KLayout and IHP's PDK (the folder klayout_em_export_pdk next to this repository, or --pdk):

  python tools/make_example_06_inputs.py [--testcase FILE.gds] [--pdk FOLDER]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))
import em_cli  # noqa: E402

HERE = os.path.join(ROOT, "examples", "06_em_split", "t582_assembly")
EXAMPLE_05 = os.path.join(ROOT, "examples", "05_thermal", "t582_assembly")
TESTCASE = os.path.join(ROOT, "..", "gds2palace_ihp_sg13g2", "test_data", "thermal_simulation_using_Elmer_advanced_v2",
                        "interposer_active_combined_thermal_forEM_v3.gds")
PDK = os.path.join(ROOT, "..", "klayout_em_export_pdk")

# in the die's own frame: the line runs at y = 110 from the signal pad at x = 40 to the one at x = 390
CENTER = (215.0, 110.0)          # of the resistor body
SIZE = 8.0                       # its width and length, um: one square
STACK_GAP = 4.0                  # from the body's contacts to the middle of each via stack, um
WINDOW = (40.0, 24.0)            # width and height of the clearance window, um
KEEP = (134, 39, 41)             # layers the window leaves alone: TopMetal2, the outline, the pad openings

SCRIPT = r'''
import sys
sys.path.insert(0, {python!r})
from klayout_em_export import cli
cli.load_pdk({pdk!r})
import pya

source = pya.Layout()
source.read({testcase!r})
ly = pya.Layout()
ly.dbu = source.dbu
ly.technology_name = "sg13g2"
top = ly.create_cell("T582_BEOL_D1_300u")
top.copy_tree(source.cell("D1_T582_BEOL_D1_300u"))
for c in ly.each_cell():
    if c.name[:3] == "D1_":
        c.name = c.name[3:]
for li in list(ly.layer_indexes()):           # the die's layers back to their SG13G2 numbers, without the pillars
    info = ly.get_info(li)
    if info.layer < 1000:
        ly.clear_layer(li)
        ly.delete_layer(li)
for li in list(ly.layer_indexes()):
    info = ly.get_info(li)
    ly.set_info(li, pya.LayerInfo(info.layer - 1000, info.datatype))
top.flatten(-1, True)

cx, cy = {center!r}
size, gap = {size!r}, {gap!r}
wx, wy = {window!r}
dbu = ly.dbu


def box (x1, y1, x2, y2):
    return pya.Region(pya.DBox(x1, y1, x2, y2).to_itype(dbu))


# the window: nothing below TopMetal2 there
window = box(cx - wx / 2, cy - wy / 2, cx + wx / 2, cy + wy / 2)
for li in list(ly.layer_indexes()):
    if ly.get_info(li).layer in {keep!r}:
        continue
    shapes = top.shapes(li)
    left = pya.Region(shapes) - window
    shapes.clear()
    shapes.insert(left)

# the line, cut between the via stacks
left_x, right_x = cx - size / 2 - gap, cx + size / 2 + gap
tm2 = ly.layer(134, 0)
cut = pya.Region(top.shapes(tm2)) - box(left_x + 0.5, cy - 10, right_x - 0.5, cy + 10)
top.shapes(tm2).clear()
top.shapes(tm2).insert(cut)

# the resistor, turned to run along the line: body from cx - size/2 to cx + size/2
res = ly.create_cell("rsil", "SG13_dev", {{"w": f"{{size:g}}u", "l": f"{{size:g}}u"}})
top.insert(pya.DCellInstArray(res.cell_index(), pya.DTrans(1, False, cx + size / 2, cy - size / 2)))

# via stacks, Metal1 to TopMetal2, and the Metal1 pieces to the resistor's contacts
stack = ly.create_cell("via_stack", "SG13_dev", {{"b_layer": "Metal1", "t_layer": "TopMetal2", "vn_columns": 6,
                       "vn_rows": 6, "vt1_columns": 3, "vt1_rows": 3, "vt2_columns": 2, "vt2_rows": 2}})
m1 = ly.layer(8, 0)
for x in (left_x, right_x):
    top.insert(pya.DCellInstArray(stack.cell_index(), pya.DTrans(x, cy)))
    inner = cx - size / 2 - 0.1 if x < cx else cx + size / 2 + 0.1
    top.shapes(m1).insert(pya.DBox(min(x, inner), cy - size / 2, max(x, inner), cy + size / 2))

ly.write({die_gds!r})
with open({report!r}, "w") as f:
    f.write(f"stack {{stack.dbbox()}} resistor {{res.dbbox()}} die {{top.dbbox()}}\n")
'''


def main ():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--testcase", default=TESTCASE)
  parser.add_argument("--pdk", default=PDK)
  args = parser.parse_args()
  die_gds = os.path.join(HERE, "chiplets", "T582_die_rsil.gds")
  ip_gds = os.path.join(HERE, "outputs", "layout", "t582_assembly_interposer.gds")
  for path in (die_gds, ip_gds):
    os.makedirs(os.path.dirname(path), exist_ok=True)
  # the interposer is that of example 05
  shutil.copyfile(os.path.join(EXAMPLE_05, "outputs", "layout", "t582_assembly_interposer.gds"), ip_gds)
  with open(os.path.join(EXAMPLE_05, "outputs", "t582_assembly.chiplet"), encoding="utf-8") as f:
    chiplet = f.read()
  assert "../chiplets/T582_die.gds" in chiplet
  with open(os.path.join(HERE, "outputs", "t582_assembly.chiplet"), "w", encoding="utf-8", newline="\n") as f:
    f.write(chiplet.replace("../chiplets/T582_die.gds", "../chiplets/T582_die_rsil.gds"))
  with tempfile.TemporaryDirectory() as folder:
    path, report = os.path.join(folder, "make_inputs.py"), os.path.join(folder, "report.txt")
    script = SCRIPT.format(python=os.path.join(ROOT, "..", "klayout_em_export", "python"),
                           pdk=os.path.abspath(args.pdk), testcase=os.path.abspath(args.testcase), center=CENTER,
                           size=SIZE, gap=STACK_GAP, window=WINDOW, keep=KEEP, die_gds=die_gds, report=report)
    with open(path, "w", encoding="utf-8") as f:
      f.write(script)
    subprocess.run([em_cli.find_klayout(), "-zz", "-nc", "-rx", "-r", path], check=True, timeout=300)
    with open(report, encoding="utf-8") as f:
      print(f.read().strip())


if __name__ == "__main__":
  main()
