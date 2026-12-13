"""Make the files of examples/06_em_split from its inputs, by the steps of its README and through the same code as
the buttons: the die's EM export with its resistor replaced (step 1, KLayout), the assembly's layout for EM
(steps 2 and 3, the composer), the probe ports and the assembly's export (step 4, KLayout), the model split at the
bumps (step 5) and the setupEM settings and model scripts (step 6), plus the whole assembly as a separate check.

Needs a copy of klayout_em_export next to this repository, KLayout and IHP's PDK (the folder klayout_em_export_pdk
next to this repository, or --pdk), and setupEM. Not made here: the Palace runs and the join (step 6), Create Circuit
(step 7) and ngspice (step 8), see the README.

  python tools/make_example_06.py [--pdk FOLDER]

The inputs (the die with its resistor, the KiCad files) come from tools/make_example_06_inputs.py.
"""
import argparse
import json
import os
import shutil
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "..", "klayout_em_export", "tools"))

HERE = os.path.join(ROOT, "examples", "06_em_split")
INPUTS = os.path.join(HERE, "t582_assembly")
CHIPLET = os.path.join(INPUTS, "outputs", "t582_assembly.chiplet")
DONE = os.path.join(HERE, "finished")
CHECK = os.path.join(DONE, "whole_assembly_check")
PDK = os.path.join(ROOT, "..", "klayout_em_export_pdk")
INTERPOSER_STACKUP = os.path.join(ROOT, "test_data", "interposer_IntM4TM2.xml")
DIE_STACKUP = os.path.join(ROOT, "test_data", "SG13G2_die.xml")
NAME = "t582_assembly"
# Step 1, in KLayout on the die's own layout: Replace All, save the die, Export for EM of the whole die
DIE = os.path.join(INPUTS, "chiplets", "T582_die_rsil.gds")
DIE_EM = os.path.join(INPUTS, "chiplets", "T582_die_rsil_em.gds")
LAYOUT = os.path.join(DONE, NAME + ".gds")

# Step 3: the area to simulate, from probe pad to probe pad (interposer coordinates, um)
AREA = (-10.0, -10.0, 1140.0, 230.0)
# Step 4: the probe ports, GSG at both ends: a gap port from the signal pad to the ground tab above (direction Y)
# and below it (-Y, set by hand in the port's settings), so that the two of a GSG pair can be joined as one port
PROBE_PORTS = [(39.5, 143.0, "Y"), (39.5, 77.0, "-Y"), (1089.5, 143.0, "Y"), (1089.5, 77.0, "-Y")]
# Step 5: the signal pillars, the middle row of each pillar group
SIGNAL_Y = 110.0
# Step 6: what you choose in setupEM, for the pieces and for the whole assembly alike
SETTINGS = {"fstart": 0.0, "fstop": 110.0, "fstep": 1.0, "refined_cellsize": 5.0, "order": 2, "margin": 50.0,
            "air_around": 50.0}


def _json (path, data=None):
  if data is None:
    with open(path, encoding="utf-8") as f:
      return json.load(f)
  with open(path, "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, indent=4)
    f.write("\n")


FORGET_STACKUP = r"""
import sys
sys.path.insert(0, {python!r})
from klayout_em_export import cli
layout, cell = cli.open_layout({{"gds": {gds!r}, "pdk": {pdk!r}}})
layout.remove_meta_info(cli.META_STACKUP)
layout.write({gds!r})
"""


def forget_stackup (gds, pdk):
  """Take the stackup's path out of a layout that the plug-in saved: it keeps the path in the layout's meta info, and
  a path of this computer does not belong in the repository. Opened as the plug-in opens it, with the PDK, so that its
  pcells (the replaced devices, for Undo Replace) are kept. A user chooses the stackup in KLayout (README step 1), or
  the plug-in takes the one next to the assembly's layout."""
  import subprocess
  import tempfile
  import em_cli
  with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "forget_stackup.py")
    with open(path, "w", encoding="utf-8") as f:
      f.write(FORGET_STACKUP.format(python=os.path.join(ROOT, "..", "klayout_em_export", "python"), gds=gds,
                                    pdk=os.path.abspath(pdk)))
    subprocess.run([em_cli.find_klayout(), "-zz", "-nc", "-rx", "-r", path], check=True, timeout=300)


def die_export (pdk):
  """Step 1, in KLayout on the die's own layout: Replace All (with the resistors), File > Save, then Export for EM of
  the whole die"""
  import em_cli
  common = {"gds": DIE, "stackup": DIE_STACKUP, "pdk": os.path.abspath(pdk)}
  result = em_cli.run(dict(common, command="devices", action="replace", resistors=True, whole=True, output=DIE,
                           overwrite=True))
  if not result.get("ok"):
    sys.exit(f"Replace All failed: {result.get('error')}")
  print("devices:", [(d["pcell"], d["replaced"]) for d in result["devices"]])
  forget_stackup(DIE, pdk)
  result = em_cli.run(dict(common, command="export", out=DIE_EM, whole=True))
  if not result.get("ok"):
    sys.exit(f"The die's export failed: {result.get('error')}")
  # paths next to the files, wherever the repository is (the composer reads them from the export's folder)
  base = os.path.splitext(DIE_EM)[0]
  folder = os.path.dirname(DIE_EM)
  portmap = _json(base + "_portmap.json")
  portmap["source"]["layout"] = os.path.basename(DIE)
  _json(base + "_portmap.json", portmap)
  simcfg = _json(base + ".simcfg")
  for key in ("GdsFile", "SubstrateFile"):
    simcfg["saved_values"][key] = os.path.relpath(simcfg["saved_values"][key], folder).replace("\\", "/")
  _json(base + ".simcfg", simcfg)
  print("die exported:", os.path.relpath(DIE_EM, ROOT), len(portmap["devices"]), "device(s),",
        sum(1 for r in portmap["ports"] if r.get("device")), "device port(s)")
  return base + "_portmap.json"


def assembly (die_export_path):
  """Step 2: the KiCad export with its stackups; EM, with the die's EM export"""
  from chiplet_xml_composer.assembly import Assembly
  a = Assembly()
  a.open(CHIPLET)
  a.simulation = "em"
  a.set_stackup(a.part("interposer"), INTERPOSER_STACKUP)
  a.set_stackup(a.part("U1"), DIE_STACKUP)
  a.part("U1").em_export = die_export_path
  a.layout_area = AREA
  return a


def compose (a):
  """Step 3: Save layout and stackup, for EM, of the marked area"""
  from chiplet_xml_composer import layout
  result = a.build()
  if not result.ok() or result.problems:
    sys.exit("The assembly has problems: " + "; ".join(p.text for p in result.problems))
  os.makedirs(DONE, exist_ok=True)
  report = layout.save_layout(a, result, LAYOUT, a.layout_area, simplify=True)
  print("saved", os.path.relpath(LAYOUT, ROOT), report)
  return result


def ports_and_export (pdk):
  """Step 4, in KLayout: the probe ports, then Export for EM"""
  import em_cli
  from chiplet_xml_composer import layout
  common = {"gds": LAYOUT, "stackup": layout.stackup_path(LAYOUT), "pdk": os.path.abspath(pdk)}
  for x, y, direction in PROBE_PORTS:
    result = em_cli.run(dict(common, command="add_inplane_port", x=x, y=y, metal="TopMetal2", reach=30, output=LAYOUT,
                             overwrite=True))
    if not result.get("ok"):
      sys.exit(f"No port at {x}, {y}: {result.get('error')}")
    if direction != "Y":
      result = em_cli.run(dict(common, command="set_port", port=result["port"], direction=direction, output=LAYOUT,
                               overwrite=True))
      if not result.get("ok"):
        sys.exit(f"Port at {x}, {y}: {result.get('error')}")
    print("port", result.get("port"), result.get("settings"))
  forget_stackup(LAYOUT, pdk)
  out = os.path.splitext(LAYOUT)[0] + "_em.gds"
  result = em_cli.run(dict(common, command="export", out=out))
  if not result.get("ok"):
    sys.exit(f"The export failed: {result.get('error')}")
  model = layout.exported_model(LAYOUT)
  data = _json(model)
  for key in ("GdsFile", "SubstrateFile"):            # next to it, wherever the repository is
    data["saved_values"][key] = os.path.basename(data["saved_values"][key])
  _json(model, data)
  portmap = _json(os.path.splitext(model)[0] + "_portmap.json")
  portmap["source"]["layout"] = os.path.basename(LAYOUT)
  _json(os.path.splitext(model)[0] + "_portmap.json", portmap)
  print("exported", os.path.relpath(model, ROOT), len(data["ports"]), "ports")
  return model


def split (a, result, model):
  """Step 5: Split at the bumps, the two signal pillars clicked"""
  from chiplet_xml_composer import split as splitting
  bumps = splitting.model_bumps(result, model)
  signal = [list(b.center) for b in bumps if abs(b.center[1] - SIGNAL_Y) < 1]
  done = splitting.split_model(a, result, model, signal, layout=LAYOUT)
  print("split:", done.pieces, done.ports, done.notes)
  return done


def settings (done, model):
  """Step 6, what you choose in setupEM: the same settings for the split model and for the whole assembly, which is
  checked on its own, in a folder of its own"""
  data = _json(done.path)
  data["saved_values"].update(SETTINGS)
  _json(done.path, data)
  os.makedirs(CHECK, exist_ok=True)
  whole = _json(model)
  values = whole["saved_values"]
  values.update(SETTINGS)
  for key in ("GdsFile", "SubstrateFile"):
    values[key] = "../" + os.path.basename(values[key])
  values["model_basename"] = "whole_assembly"
  path = os.path.join(CHECK, "whole_assembly.simcfg")
  _json(path, whole)
  print("whole assembly check:", os.path.relpath(path, ROOT))


MODEL_SCRIPTS = r"""
import os, sys
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([])
for k in ("information", "warning", "critical"):
    setattr(QMessageBox, k, staticmethod(lambda *a, **kw: QMessageBox.Ok))
module = __import__("setupEM.setupEM", fromlist=["MainWindow"])
module.get_preference = lambda app_name, key, default=None: default
w = module.MainWindow()

def write(path):
    w.modeleditor_tab.create_model_text()           # what setupEM's Create Model writes
    with open(path, "w", encoding="utf-8") as f:
        f.write(w.modeleditor_tab.model_edit.toPlainText())
    print("model script", os.path.basename(path))

set_file, check_file = sys.argv[1:3]
w.load_configuration_from_file(set_file)
tab = w.create_model_tab
for i in range(tab.runs_table.rowCount()):
    tab.runs_table.selectRow(i)
    write(os.path.join(os.path.splitext(set_file)[0] + "_pieces", w.current_piece["piece"] + ".py"))
w._script_dirty = False; w._config_baseline = None
w.load_configuration_from_file(check_file)
write(os.path.splitext(check_file)[0] + ".py")
w._script_dirty = False; w._config_baseline = None; w.close()
"""


def model_scripts (done):
  """Step 6, in setupEM: the model scripts, as Start Simulation writes them (for the pieces and the check)"""
  import subprocess
  check = os.path.join(CHECK, "whole_assembly.simcfg")
  env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
  subprocess.run([sys.executable, "-c", MODEL_SCRIPTS, done.path, check], check=True, env=env, timeout=600)
  # paths next to the scripts, wherever the repository is
  for folder in (done.folder, CHECK):
    for name in os.listdir(folder):
      if not name.endswith(".py"):
        continue
      path = os.path.join(folder, name)
      with open(path, encoding="utf-8") as f:
        text = f.read()
      for key in ("GdsFile", "SubstrateFile"):
        for line in text.splitlines():
          if line.startswith(f"settings['{key}'] = '"):
            target = line.split("'")[3]
            if not os.path.isabs(target):
              continue
            relative = os.path.relpath(target, folder).replace("\\", "/")
            parts = ", ".join(repr(p) for p in relative.split("/"))
            text = text.replace(line, f"settings['{key}'] = os.path.join(script_path, {parts})")
      if ROOT.replace("\\", "/") in text or ROOT in text:
        sys.exit(f"{name} still has a path of this computer")
      with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main ():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--pdk", default=PDK)
  args = parser.parse_args()
  a = assembly(die_export(args.pdk))
  result = compose(a)
  model = ports_and_export(args.pdk)
  done = split(a, result, model)
  settings(done, model)
  model_scripts(done)


if __name__ == "__main__":
  main()
