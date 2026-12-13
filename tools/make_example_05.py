"""Make the files of examples/05_thermal from its inputs: the die's thermal export with its powers, the assembly's
thermal layout, the setupThermal file and model script, the Elmer result, and the pictures.

Needs a copy of klayout_em_export next to this repository, KLayout and IHP's PDK (the folder
klayout_em_export_pdk next to this repository, or --pdk), setupEM, and Elmer for the solve.

  python tools/make_example_05.py [--pdk FOLDER] [--no-solve] [--no-pictures]

The inputs (the die layout with its transistors, the KiCad files) come from tools/make_example_05_inputs.py.
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))

HERE = os.path.join(ROOT, "examples", "05_thermal")
INPUTS = os.path.join(HERE, "t582_assembly")
CHIPLETS = os.path.join(INPUTS, "chiplets")
DONE = os.path.join(HERE, "finished")
IMAGES = os.path.join(HERE, "images")
PDK = os.path.join(ROOT, "..", "klayout_em_export_pdk")

DIE = os.path.join(CHIPLETS, "T582_die.gds")
DIE_CELL = "T582_BEOL_D1_300u"
DIE_EXPORT = os.path.join(CHIPLETS, "T582_die_thermal.gds")
DIE_MAP = DIE_EXPORT[:-4] + "_thermalmap.json"
DIE_TSIMCFG = DIE_EXPORT[:-4] + ".tsimcfg"
POWERS = os.path.join(CHIPLETS, "T582_die_powers.csv")
CHIPLET = os.path.join(INPUTS, "outputs", "t582_assembly.chiplet")
MATERIALS = os.path.join(INPUTS, "bump_materials_thermal.json")
INTERPOSER_STACKUP = os.path.join(ROOT, "test_data", "interposer_IntM4TM2.xml")
DIE_STACKUP = os.path.join(ROOT, "test_data", "SG13G2_die.xml")
NAME = "t582_assembly_thermal"
LAYOUT = os.path.join(DONE, NAME + ".gds")
MODEL = os.path.join(DONE, NAME + ".py")

# What you choose in setupThermal for the assembly: the heat sink under the whole interposer, the mesh of the test
# case this example comes from, and coarse device models (a transistor's heat bars are a fraction of a micron wide:
# only a coarse model gets their temperature right with this mesh)
HEAT_SINK = {"target_layername": "BACKSIDEGND", "temp": 300.0}
SETTINGS = {"device_heat_sources": "coarse", "fill_factor_correction": False, "heat_flux_output": True,
            "iterative": False, "margin": 100.0, "merge_polygon_size": 0.5, "meshsize_max": 20.0,
            "preprocess_gds": True, "refined_cellsize": 2.0, "variable_overrides": {}}


def _json (path, data=None):
  if data is None:
    with open(path, encoding="utf-8") as f:
      return json.load(f)
  with open(path, "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, indent=4 if path.endswith(".tsimcfg") else 2)
    f.write("\n")


def _relative (path, start):
  return os.path.relpath(path, start).replace("\\", "/")


def export_die (pdk):
  """Step 2: the die's thermal export in KLayout, then its powers from a circuit simulation (powers file). The paths
  in the files are made relative, so that they work in any copy of the repository."""
  import em_cli
  result = em_cli.run({"command": "export_thermal", "gds": DIE, "cell": DIE_CELL, "stackup": DIE_STACKUP,
                       "out": DIE_EXPORT, "whole": True, "pdk": os.path.abspath(pdk)})
  if not result.get("ok", True) or result.get("error"):
    sys.exit(f"The thermal export of the die failed: {result.get('error')}")
  subprocess.run([sys.executable, "-m", "gds2palace.util_thermal_map", DIE_MAP, POWERS, DIE_TSIMCFG], check=True,
                 cwd=CHIPLETS)
  tsimcfg = _json(DIE_TSIMCFG)
  tsimcfg["saved_values"]["GdsFile"] = os.path.basename(DIE_EXPORT)
  tsimcfg["saved_values"]["SubstrateFile"] = _relative(DIE_STACKUP, CHIPLETS)
  _json(DIE_TSIMCFG, tsimcfg)
  thermal_map = _json(DIE_MAP)
  thermal_map["source"]["layout"] = os.path.basename(DIE)
  _json(DIE_MAP, thermal_map)
  print(f"die: {len(thermal_map['sources'])} heat sources, powers from {os.path.basename(POWERS)}")


def assembly ():
  """Steps 3 and 4: the KiCad export with its stackups, bump materials and the die's thermal export"""
  from chiplet_xml_composer.assembly import Assembly
  a = Assembly()
  a.open(CHIPLET)
  a.set_stackup(a.part("interposer"), INTERPOSER_STACKUP)
  a.set_stackup(a.part("U1"), DIE_STACKUP)
  a.load_material_file(MATERIALS)
  a.part("U1").thermal_export = DIE_MAP
  return a


def compose ():
  """Step 5: the layout for a thermal model, with the heat sources of the die"""
  from chiplet_xml_composer import layout
  a = assembly()
  result = a.build()
  if not result.ok() or result.problems:
    sys.exit("The assembly has problems: " + "; ".join(p.text for p in result.problems))
  os.makedirs(DONE, exist_ok=True)
  report = layout.save_layout(a, result, LAYOUT, thermal=True)
  print("saved for thermal:", report["sources"], "new:", len(report["new"]), "notes:", report["notes"])
  return report


def setup_thermal ():
  """Step 6, what you choose in setupThermal: the heat sink, the mesh, coarse device models. Writes the .tsimcfg
  (paths relative to it) and the model script, as setupThermal writes them."""
  from gds2palace import simulation_setup
  from setupEM.script_writer import thermal_script_text
  from chiplet_xml_composer import layout
  tsimcfg_path, _ = layout.thermal_files(LAYOUT)
  tsimcfg = _json(tsimcfg_path)
  for row in tsimcfg["thermal"]:
    if row["type"] == "constanttemp":
      row.update(HEAT_SINK)
  values = tsimcfg["saved_values"]
  values.update(SETTINGS)
  values["GdsFile"] = os.path.basename(LAYOUT)
  values["SubstrateFile"] = os.path.basename(layout.stackup_path(LAYOUT))
  tsimcfg["written_with"] = os.path.basename(MODEL)
  _json(tsimcfg_path, tsimcfg)

  objects = simulation_setup.all_thermal_objects()
  for row in tsimcfg["thermal"]:
    if row["type"] == "source":
      objects.add_heatsource(simulation_setup.heatsource(power=row["power"], source_layernum=row["source_layernum"],
                                                         target_layername=row["target_layername"]))
    else:
      objects.add_consttemp(simulation_setup.constanttemp(temp=row["temp"], source_layernum=row["source_layernum"],
                                                          target_layername=row["target_layername"]))
  text = thermal_script_text(dict(values), objects, for_export=True)
  # the files next to the script, wherever the repository is
  for key in ("GdsFile", "SubstrateFile"):
    text = text.replace(f"settings['{key}'] = '{values[key]}'",
                        f"settings['{key}'] = os.path.join(script_path, '{values[key]}')")
  with open(MODEL, "w", encoding="utf-8", newline="\n") as f:
    f.write(text + "\n")
  print("wrote", os.path.relpath(MODEL, ROOT))


def solve ():
  """Build the model (gmsh, no window) and solve it with Elmer; the table of device temperatures goes next to the
  layout. The model folder elmer_model/ is not in the repository."""
  sys.path.insert(0, os.path.join(ROOT, "..", "gds2palace_ihp_sg13g2", "scripts"))
  import check_elmer
  elmer = check_elmer.find_elmer_program("ElmerSolver")
  if elmer is None:
    sys.exit("No Elmer: set ELMER_HOME or put ElmerSolver on the PATH, or use --no-solve")
  with open(MODEL, encoding="utf-8") as f:
    text = f.read().replace("# settings['no_gui'] = True", "settings['no_gui'] = True")
  unattended = os.path.join(DONE, "_unattended_" + os.path.basename(MODEL))
  with open(unattended, "w", encoding="utf-8") as f:
    f.write(text)
  try:
    subprocess.run([sys.executable, unattended], check=True, cwd=DONE)
  finally:
    os.remove(unattended)
  run = os.path.join(DONE, "elmer_model", "_unattended_" + NAME + "_data")
  final = os.path.join(DONE, "elmer_model", NAME + "_data")
  if os.path.isdir(final):
    shutil.rmtree(final)
  os.replace(run, final)
  with open(os.path.join(final, "solve.log"), "w", encoding="utf-8") as log:
    subprocess.run([elmer], cwd=final, check=True, stdout=log, stderr=subprocess.STDOUT)
  subprocess.run([sys.executable, "-m", "gds2palace.util_thermal_devices", final], check=True)
  table = os.path.join(final, NAME + "_temperatures.csv")
  shutil.copy(table, DONE)
  print("wrote", os.path.relpath(os.path.join(DONE, os.path.basename(table)), ROOT))
  return final


def main ():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--pdk", default=PDK)
  parser.add_argument("--no-solve", action="store_true", help="no model and no Elmer run")
  parser.add_argument("--no-pictures", action="store_true")
  args = parser.parse_args()
  export_die(args.pdk)
  compose()
  setup_thermal()
  run = None if args.no_solve else solve()
  if not args.no_pictures:
    import make_example_05_pictures
    make_example_05_pictures.main(run)


if __name__ == "__main__":
  main()
