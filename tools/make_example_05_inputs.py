"""Make the input files of examples/05_thermal: the die layout with its transistors, and a KiCad-like interposer
layout with the copper pillars. Run once; the files are in the repository, so you need not run it.

They are cut from the layout of a hand-made thermal test case, which has the interposer and the die in one cell
(die layers moved by +1000, the die already turned face down). This script undoes that:

- the die (cells D1_*): its layers back to the SG13G2 numbers, in the die's own frame, the pillars taken out
  (they belong to the interposer layout). Then eight npn13G2 transistors from IHP's PDK where the test case had two
  hand-drawn heat sources;
- the interposer (cells I1_*): as it is, without the test case's port markers, in a top cell INTERPOSER, with
  the copper pillars of U1 drawn as KiCad does (a cell CUPILLARS_U1, layers 500/35 and 501/35).

Needs KLayout and IHP's PDK (the folder klayout_em_export_pdk next to this repository, or --pdk):

  python tools/make_example_05_inputs.py [--testcase FILE.gds] [--pdk FOLDER]
"""
import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))
import em_cli  # noqa: E402

HERE = os.path.join(ROOT, "examples", "05_thermal", "t582_assembly")
TESTCASE = os.path.join(ROOT, "..", "gds2palace_ihp_sg13g2", "test_data", "thermal_simulation_using_Elmer_advanced_v2",
                        "interposer_active_combined_thermal_forEM_v3.gds")
PDK = os.path.join(ROOT, "..", "klayout_em_export_pdk")

# Where the die sits on the interposer: its frame is turned face down (mirrored left to right) with its origin here,
# in the interposer layout's coordinates. The test case placed the interposer's cell mirrored at x = 780.
DIE_ORIGIN_X = 780.0
PADS = [(x, y) for x in (40.0, 390.14) for y in (35.0, 110.0, 185.0)]     # pillar pads of the die, in its frame

# The transistors: npn13G2 with 4 emitters, origin points in the die's frame. Two groups, where the test case had
# its two heat sources (20 mW at 272..300 x 127..145 µm, 50 mW at 232..252 x 145..180 µm).
GROUP_A = [(274.35, 131.33), (287.6, 131.33), (274.35, 139.33), (287.6, 139.33)]
GROUP_B = [(236.35, 149.33), (236.35, 157.33), (236.35, 165.33), (236.35, 173.33)]

SCRIPT = r'''
import sys, math
sys.path.insert(0, {python!r})
from klayout_em_export import cli
cli.load_pdk({pdk!r})
import pya

source = pya.Layout()
source.read({testcase!r})


def copy (name, top_name):
    """A new layout whose cell top_name has the content and subcells of `name`, cell names without the test
    case's prefix"""
    ly = pya.Layout()
    ly.dbu = source.dbu
    ly.technology_name = "sg13g2"
    top = ly.create_cell(top_name)
    top.copy_tree(source.cell(name))
    for c in ly.each_cell():
        if c.name[:3] in ("D1_", "I1_"):
            c.name = c.name[3:]
    return ly, top


def drop (ly, keep):
    for li in list(ly.layer_indexes()):
        info = ly.get_info(li)
        if not keep(info):
            ly.clear_layer(li)
            ly.delete_layer(li)


def circle (ly, cell, layer, datatype, d):
    """a round shape as KiCad writes it: 256 corners"""
    r = d / 2
    points = [pya.DPoint(r * math.cos(2 * math.pi * i / 256), r * math.sin(2 * math.pi * i / 256)) for i in range(256)]
    cell.shapes(ly.layer(layer, datatype)).insert(pya.DPolygon(points))


# ---- the die: layers back to SG13G2 numbers, without the pillars
die, top = copy("D1_T582_BEOL_D1_300u", "T582_BEOL_D1_300u")
drop(die, lambda info: info.layer >= 1000)
for li in list(die.layer_indexes()):
    info = die.get_info(li)
    die.set_info(li, pya.LayerInfo(info.layer - 1000, info.datatype))
for x, y in {group_a!r} + {group_b!r}:
    device = die.create_cell("npn13G2", "SG13_dev", {{"Nx": 4}})
    top.insert(pya.DCellInstArray(device.cell_index(), pya.DTrans(x, y)))
die.write({die_gds!r})

# ---- the interposer, as KiCad's export: top cell INTERPOSER, the pillars of U1 in a cell of their own
ip, ip_top = copy("I1_T582_BEOL_I1_2x300u", "INTERPOSER")
drop(ip, lambda info: not 1201 <= info.layer <= 1204)
pillar = ip.create_cell("CUPILLAR_44um_opt1")
for layer in (500, 501):
    circle(ip, pillar, layer, 35, 44.0)
pillars = ip.create_cell("CUPILLARS_U1")
for x, y in {pads!r}:
    pillars.insert(pya.DCellInstArray(pillar.cell_index(), pya.DTrans({die_x!r} - x, y)))
ip_top.insert(pya.CellInstArray(pillars.cell_index(), pya.Trans()))
ip.write({ip_gds!r})
print("die", top.dbbox(), "interposer", ip_top.dbbox())
'''


def main ():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--testcase", default=TESTCASE)
  parser.add_argument("--pdk", default=PDK)
  args = parser.parse_args()
  die_gds = os.path.join(HERE, "chiplets", "T582_die.gds")
  ip_gds = os.path.join(HERE, "outputs", "layout", "t582_assembly_interposer.gds")
  for path in (die_gds, ip_gds):
    os.makedirs(os.path.dirname(path), exist_ok=True)
  script = SCRIPT.format(python=os.path.join(ROOT, "..", "klayout_em_export", "python"), pdk=os.path.abspath(args.pdk),
                         testcase=os.path.abspath(args.testcase), group_a=GROUP_A, group_b=GROUP_B, pads=PADS,
                         die_x=DIE_ORIGIN_X, die_gds=die_gds, ip_gds=ip_gds)
  with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "make_inputs.py")
    with open(path, "w", encoding="utf-8") as f:
      f.write(script)
    subprocess.run([em_cli.find_klayout(), "-zz", "-nc", "-rx", "-r", path], check=True, timeout=300)


if __name__ == "__main__":
  main()
