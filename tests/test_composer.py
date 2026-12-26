# Tests for chiplet_xml_composer, on the shipped test stackups (copies of the latest IHP IntM4TM2 and SG13G2
# stackups) and examples. Needs gds2palace and chiplet-format-io.
#
# Run from the repo root:   python -m pytest

import copy
import json
import os
import xml.etree.ElementTree as ET

import pytest
import yaml

from gds2palace import gds_reader, stackup_reader
from chiplet_xml_composer import ComposeError, compose, composer
from chiplet_xml_composer.composer import _clean_interposer_variables, _unique_name, main

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TD = os.path.join(ROOT, "test_data")
EX = os.path.join(ROOT, "examples")
INTERPOSER = os.path.join(TD, "interposer_IntM4TM2.xml")
DIE = os.path.join(TD, "SG13G2_die.xml")
METHODS = os.path.join(TD, "interconnect_methods.json")
MATERIALS = os.path.join(TD, "connection_materials.json")
TWO_DIES = os.path.join(EX, "03_two_dies", "assembly.chiplet")
STACK_HEIGHT = 44.0      # cupillar_opt1: 28 um Cu + 16 um SnAg


def compose_two_dies(**kwargs):
    args = dict(chiplet_path=TWO_DIES, stackup_map={"intm4tm2": INTERPOSER, "sg13g2": DIE},
                attach_map={"die1": "Passive", "die2": "Passive"}, interconnect_methods_path=METHODS,
                connection_materials_path=MATERIALS, boundary_layer_map={"die1": 900, "die2": 901})
    args.update(kwargs)
    return compose(**args)


def resolved(tree, tmp_path, name="combined.xml", **overrides):
    """(xml root, dielectrics by name, metals by name) of a composed tree, read back by gds2palace."""
    path = os.path.join(str(tmp_path), name)
    ET.indent(tree, space="  ")
    tree.write(path, encoding="UTF-8", xml_declaration=True)
    _, dielectrics, metals = stackup_reader.read_substrate(path, variable_overrides=overrides or None)
    return (ET.parse(path).getroot(), {d.name: d for d in dielectrics.dielectrics},
            {m.name: m for m in metals.metals})


def die_dielectrics(dielectrics, boundary):
    return sorted((d for d in dielectrics.values() if str(d.gdsboundary) == str(boundary)), key=lambda d: d.zmin)


def write_chiplet(tmp_path, edit):
    """examples/03_two_dies/assembly.chiplet, changed by edit(document), written to tmp_path."""
    with open(TWO_DIES, encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    edit(doc)
    path = os.path.join(str(tmp_path), "assembly.chiplet")
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(doc, f, sort_keys=False)
    return path


# ---------- the shipped examples ----------

EXAMPLES = [
    ("01_direct_bond", ["--attach", "die1=Passive"]),
    ("02_flip_chip_cupillar", ["--attach", "die1=Passive", "--interconnect-methods", METHODS,
                               "--connection-materials", MATERIALS, "--boundary-layer", "die1=900"]),
    ("03_two_dies", ["--attach", "die1=Passive", "--attach", "die2=Passive", "--interconnect-methods", METHODS,
                     "--connection-materials", MATERIALS, "--boundary-layer", "die1=900",
                     "--boundary-layer", "die2=901"]),
]


@pytest.mark.parametrize("folder, flags", EXAMPLES)
def test_examples_are_reproduced(tmp_path, capsys, folder, flags):
    out = os.path.join(str(tmp_path), "combined.xml")
    argv = ["--chiplet-file", os.path.join(EX, folder, "assembly.chiplet"),
            "--stackup", f"intm4tm2={INTERPOSER}", "--stackup", f"sg13g2={DIE}", *flags, "-o", out]
    assert main(argv) == 0
    stdout = capsys.readouterr().out
    assert "WARNING" not in stdout and "no z-overlaps, no missing chiplet boundaries" in stdout
    with open(out, "rb") as f:
        new = f.read().replace(b"\r\n", b"\n")
    with open(os.path.join(EX, folder, "combined.xml"), "rb") as f:
        shipped = f.read().replace(b"\r\n", b"\n")
    assert new == shipped, f"examples/{folder}/combined.xml is not what the composer writes now"


# ---------- z-mounting of a connection stack (coord_frame_contract.md section 3.1) ----------

def test_die_body_starts_at_mount_plane_plus_stack_height(tmp_path):
    _, dielectrics, metals = resolved(compose_two_dies(), tmp_path)
    mount = metals["TopMetal2"].zmax                       # interposer's top metal = mount plane
    gap = dielectrics["Passive"].zmax - mount              # its oxide + passivation above that metal
    for die, boundary in (("die1", 1039), ("die2", 2039)):
        bond = dielectrics[f"{die}_bondline"]
        body = die_dielectrics(dielectrics, boundary)
        assert body[0].zmin == pytest.approx(mount + STACK_HEIGHT, abs=1e-6)
        assert bond.thickness == pytest.approx(STACK_HEIGHT - gap, abs=1e-6)
        cu, cap = metals[f"{die}_CuPillar"], metals[f"{die}_SnAgCap"]
        assert cu.zmin == pytest.approx(mount, abs=1e-6)
        assert cu.zmax - cu.zmin == pytest.approx(28.0, abs=1e-6)
        assert cap.zmin == pytest.approx(cu.zmax, abs=1e-6)
        # the cap ends on the die's pad: its bottommost metal after the flip
        pads = [m for m in metals.values() if not m.is_sheet and m not in (cu, cap) and int(m.layernum) >= int(str(boundary)[0]) * 1000
                and int(m.layernum) < (int(str(boundary)[0]) + 1) * 1000]
        assert cap.zmax == pytest.approx(min(m.zmin for m in pads), abs=1e-6)


# ---------- the bumps of each die ----------

def test_bumps_are_told_apart_by_the_underfill_outline():
    """In the layout, the bumps of both dies are on GDS layers 500 and 501."""
    folder = os.path.join(EX, "03_two_dies")
    _, dielectrics, metals = stackup_reader.read_substrate(os.path.join(folder, "combined.xml"))
    layers = {m.name: int(m.layernum) for m in metals.metals if m.name.startswith(("die1_", "die2_"))}
    assert layers == {"die1_CuPillar": 1500, "die1_SnAgCap": 1501, "die2_CuPillar": 2500, "die2_SnAgCap": 2501}
    polygons = gds_reader.read_gds(os.path.join(folder, "layout.gds"), metals.getlayernumbers(),
                                   purposelist=[0, 35], metals_list=metals,
                                   gds_boundary_layers=dielectrics.get_boundary_layers())
    found = {name: [p for p in polygons.polygons if int(p.layernum) == number] for name, number in layers.items()}
    assert {name: len(ps) for name, ps in found.items()} == dict.fromkeys(layers, 5)
    assert max(p.xmax for p in found["die1_CuPillar"]) < 590 < min(p.xmin for p in found["die2_CuPillar"])


def test_number_of_a_bump_layer_is_free(tmp_path):
    with open(DIE, encoding="utf-8") as f:
        text = f.read()
    die = os.path.join(str(tmp_path), "die.xml")
    with open(die, "w", encoding="utf-8") as f:
        f.write(text.replace('Layer="134"', 'Layer="500"'))     # 1500 and 2500 are metals of the dies
    info = {}
    compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die}, info=info,
                     boundary_layer_map={"die1": 900, "die2": 3501})
    numbers = [bump["model_gds"] for part in info.values() for bump in part["bumps"]]
    metal = [layer["gds"] for part in info.values() for layer in part["layers"]]
    assert len(set(numbers)) == 4 and not set(numbers) & ({500, 501, 900, 3501} | set(metal))


def test_stack_lower_than_interposer_dielectric_is_an_error(tmp_path):
    with open(METHODS, encoding="utf-8") as f:
        methods = json.load(f)
    for layer in methods["methods"]["cupillar_opt1"]["connection_stack"]["layers"]:
        layer["height"] = 0.9                               # 1.8 um in total, below the 1.9 um gap
    path = os.path.join(str(tmp_path), "methods.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(methods, f)
    with pytest.raises(ComposeError, match="inside the interposer"):
        compose_two_dies(interconnect_methods_path=path)


# ---------- interposer: outer AIR and Variables ----------

def test_interposer_air_removed_and_variables_cleaned(tmp_path):
    root, dielectrics, _ = resolved(compose_two_dies(), tmp_path)
    assert "Air" not in dielectrics
    assert {v.get("Name"): v.get("Value") for v in root.iter("Variable")} == {
        "interposer_total_thickness": "250", "interposer_bulk_thickness": "=interposer_total_thickness-12.71"}
    expressions = {(e.get("Name"), k, v) for e in root.iter() if e.tag != "Variable"
                   for k, v in e.attrib.items() if v.startswith("=")}
    assert expressions == {("Substrate_Interposer", "Thickness", "=interposer_bulk_thickness"),
                           ("LBE", "Zmax", "=interposer_bulk_thickness")}


def test_interposer_variable_stays_functional(tmp_path):
    tree = compose_two_dies()
    _, d250, m250 = resolved(copy.deepcopy(tree), tmp_path, "a.xml")
    _, d300, m300 = resolved(tree, tmp_path, "b.xml", interposer_total_thickness=300)
    assert d300["Substrate_Interposer"].thickness == pytest.approx(d250["Substrate_Interposer"].thickness + 50)
    for name in d250:
        if name != "Substrate_Interposer":
            assert d300[name].zmin == pytest.approx(d250[name].zmin + 50)
            assert d300[name].thickness == pytest.approx(d250[name].thickness)
    assert m300["die2_CuPillar"].zmin == pytest.approx(m250["die2_CuPillar"].zmin + 50)


def test_clean_interposer_variables_keeps_used_chain_and_renames():
    root = ET.fromstring(
        '<Stackup><Variables><Variable Name="a" Value="2"/><Variable Name="b" Value="=a*2 + interposer_a"/>'
        '<Variable Name="interposer_a" Value="1"/><Variable Name="c" Value="5"/><Variable Name="d" Value="=c+1"/>'
        '</Variables><ELayers><Dielectrics><Dielectric Name="X" Thickness="=( b + 3 )"/></Dielectrics></ELayers>'
        '</Stackup>')
    renames = _clean_interposer_variables(root, "interposer")
    assert renames == {"a": "interposer_a", "b": "interposer_b", "interposer_a": "interposer_interposer_a"}
    assert [v.get("Name") for v in root.iter("Variable")] == list(renames.values())
    assert root.find(".//Dielectric").get("Thickness") == "=( interposer_b + 3 )"
    variables = stackup_reader.variables_list()
    for el in root.iter("Variable"):
        variables.append(stackup_reader.variable(el))
    variables.resolve_all()
    assert float(stackup_reader.resolve_attr(root.find(".//Dielectric"), "Thickness", None, variables)) == 8.0


def test_clean_interposer_variables_keeps_what_a_limit_names():
    # mold_thickness has Min="=die_thickness": die_thickness is used nowhere else, but must stay (and be renamed),
    # or the combined file stops with an undefined variable
    root = ET.fromstring(
        '<Stackup><Variables><Variable Name="die_thickness" Value="200"/>'
        '<Variable Name="mold_thickness" Value="400" Min="=die_thickness" Max="=2 * limit"/>'
        '<Variable Name="limit" Value="500"/><Variable Name="unused" Value="1"/></Variables>'
        '<ELayers><Dielectrics><Dielectric Name="Mold" Thickness="=mold_thickness"/></Dielectrics></ELayers>'
        '</Stackup>')
    renames = _clean_interposer_variables(root, "ip")
    assert renames == {"die_thickness": "ip_die_thickness", "mold_thickness": "ip_mold_thickness",
                       "limit": "ip_limit"}
    mold = next(v for v in root.iter("Variable") if v.get("Name") == "ip_mold_thickness")
    assert (mold.get("Min"), mold.get("Max")) == ("=ip_die_thickness", "=2 * ip_limit")
    variables = stackup_reader.variables_list()
    for el in root.iter("Variable"):
        variables.append(stackup_reader.variable(el))
    variables.resolve_all()
    variables.check_allowed_values()


def test_clean_interposer_variables_drops_empty_block():
    root = ET.fromstring('<Stackup><Variables><Variable Name="air_thickness" Value="300"/></Variables>'
                         '<ELayers/></Stackup>')
    assert _clean_interposer_variables(root, "interposer") == {}
    assert root.find("Variables") is None


# ---------- --variable overrides and the thickness check ----------

def test_die_override_applies_to_that_die_only(tmp_path):
    root, dielectrics, metals = resolved(compose_two_dies(variable_overrides={"die1": {"total_thickness": 150}}),
                                         tmp_path)
    die1, die2 = die_dielectrics(dielectrics, 1039), die_dielectrics(dielectrics, 2039)
    assert sum(d.thickness for d in die1) == pytest.approx(150.0003, abs=1e-6)
    assert sum(d.thickness for d in die2) == pytest.approx(200.0003, abs=1e-6)
    lbe1 = next(m for m in metals.values() if m.layernum == "1157")          # die1's LBE spans its bulk + EPI
    assert lbe1.zmax - lbe1.zmin == pytest.approx(150 - 19.88 + 3.75, abs=1e-6)
    comments = [c.text for c in ET.parse(os.path.join(str(tmp_path), "combined.xml"),
                                         parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
                .getroot().iter(ET.Comment)]
    assert any("die1:" in c and "total_thickness=150 (override)" in c for c in comments)
    assert any("die2:" in c and "total_thickness=200," in c for c in comments)
    assert not any("--" in c for c in comments)


def test_interposer_override_sets_kept_variable():
    root = compose_two_dies(variable_overrides={"interposer": {"total_thickness": 300}}).getroot()
    assert {v.get("Name"): v.get("Value") for v in root.iter("Variable")}["interposer_total_thickness"] == "300"


@pytest.mark.parametrize("overrides, message", [
    ({"die3": {"total_thickness": 1}}, 'no interposer or die component "die3"'),
    ({"die1": {"thickness": 1}}, 'has no Variable "thickness"'),
    ({"die1": {"total_thickness": "abc"}}, "must be a number"),
])
def test_override_errors(overrides, message):
    with pytest.raises(ComposeError, match=message):
        compose_two_dies(variable_overrides=overrides)


def test_missing_stackup_names_the_candidates(monkeypatch, capsys):
    """Without --stackup for a technology, the message names gds2palace's stackups for it, if it has any"""
    monkeypatch.setattr(composer, "bundled_stackups", lambda: ["gp/SG13G2_FEM_200um.xml", "gp/SG13CMOS5L_300um.xml"])
    with pytest.raises(ComposeError) as e:
        compose_two_dies(stackup_map={"intm4tm2": INTERPOSER})
    assert str(e.value).endswith("which has no --stackup mapping (known: ['intm4tm2']). "
                                 "gds2palace has: gp/SG13G2_FEM_200um.xml")
    with pytest.raises(ComposeError) as e:
        compose_two_dies(stackup_map={"sg13g2": DIE})
    assert str(e.value).endswith("--stackup mapping (known: ['sg13g2'])")       # none for intm4tm2
    argv = ["--chiplet-file", TWO_DIES, "--stackup", f"intm4tm2={INTERPOSER}", "--attach", "die1=Passive",
            "--attach", "die2=Passive", "--interconnect-methods", METHODS, "--connection-materials", MATERIALS,
            "--boundary-layer", "die1=900", "--boundary-layer", "die2=901", "-o", "x.xml"]
    assert main(argv) == 1 and "gds2palace has: gp/SG13G2_FEM_200um.xml" in capsys.readouterr().out


def test_override_without_effect_warns():
    found = []
    compose_two_dies(variable_overrides={"interposer": {"air_thickness": 100}}, warnings=found)
    assert len(found) == 1 and "has no effect" in found[0]


def test_thickness_check(tmp_path):
    thickness = {"interposer": 250.0, "die1": 200.0, "die2": 150.0}

    def add_dimensions(doc):
        for component in doc["components"]:
            component["dimensions"] = {"width": 1000.0, "height": 1000.0, "thickness": thickness[component["id"]]}
    chiplet = write_chiplet(tmp_path, add_dimensions)
    found = []
    compose_two_dies(chiplet_path=chiplet, warnings=found)
    assert len(found) == 1 and 'component "die2"' in found[0] and "is 150 um" in found[0]
    found = []
    compose_two_dies(chiplet_path=chiplet, warnings=found, variable_overrides={"die2": {"total_thickness": 150}})
    assert found == []
    with pytest.warns(UserWarning, match='component "die2"'):          # no list given: Python warnings
        compose_two_dies(chiplet_path=chiplet)


# ---------- orientation ----------

def test_face_down_is_rejected(tmp_path):
    def set_face_down(doc):
        doc["components"][1]["orientation"] = "face_down"
    with pytest.raises(ComposeError, match='only "face_up"'):
        compose_two_dies(chiplet_path=write_chiplet(tmp_path, set_face_down))


# ---------- thermal data, die expressions, names ----------

def test_thermal_tables_and_die_expressions(tmp_path):
    # die: Metal1's thermal conductivity and one table point as expressions on a die-only variable
    die = ET.parse(DIE)
    droot = die.getroot()
    ET.SubElement(droot.find("Variables"), "Variable", Name="k_m", Value="237")
    next(m for m in droot.iter("Material") if m.get("Name") == "Metal1").set("ThermalConductivity", "=k_m")
    droot.find("Tables/Table/Point").set("Value", "=k_m/2")
    die_path = os.path.join(str(tmp_path), "die.xml")
    die.write(die_path)
    # interposer: a different table under the die table's name
    interposer = ET.parse(INTERPOSER)
    table = ET.SubElement(interposer.getroot().find("Tables"), "Table", Name="Si_vs_T_IHP")
    ET.SubElement(table, "Point", Temperature="300", Value="148")
    interposer_path = os.path.join(str(tmp_path), "interposer.xml")
    interposer.write(interposer_path)

    root = compose_two_dies(stackup_map={"intm4tm2": interposer_path, "sg13g2": die_path}).getroot()
    assert sorted(t.get("Name") for t in root.iter("Table")) == sorted(
        ["SiliconThermalCond", "Si_vs_T_IHP", "Si_vs_T_IHP_2"])
    materials = {m.get("Name"): m for m in root.iter("Material")}
    assert materials["Activ"].get("ThermalConductivityTable") == "Si_vs_T_IHP_2"       # die1
    assert materials["Activ_2"].get("ThermalConductivityTable") == "Si_vs_T_IHP_2"     # die2 shares it
    assert float(materials["Metal1"].get("ThermalConductivity")) == 237.0
    shared = next(t for t in root.iter("Table") if t.get("Name") == "Si_vs_T_IHP_2")
    assert float(shared.find("Point").get("Value")) == 118.5
    assert "k_m" not in {v.get("Name") for v in root.iter("Variable")}


# ---------- stackup format 4.0: tables in degC, thermal-only layers, temperature coefficients, Simulators ----------

def changed(tmp_path, source, name, edit):
    """A copy of a stackup, changed by edit(root)."""
    tree = ET.parse(source)
    edit(tree.getroot())
    path = os.path.join(str(tmp_path), name)
    tree.write(path)
    return path


def in_celsius(root):
    for table in root.iter("Table"):
        table.set("TemperatureUnit", "C")
        for point in table.iter("Point"):
            point.set("Temperature", f"{float(point.get('Temperature')) - 273.15:.6g}")


def silicon_points(tmp_path, tree):
    path = os.path.join(str(tmp_path), "combined.xml")
    tree.write(path)
    materials, _, _ = stackup_reader.read_substrate(path)
    table = next(m for m in materials.materials if m.name == "Activ").thermaltable
    return [(round(T, 3), k) for T, k in table.points]


def test_table_in_celsius_gives_the_same_conductivity(tmp_path):
    die = changed(tmp_path, DIE, "die.xml", in_celsius)
    kelvin = compose_two_dies()
    celsius = compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die})
    assert silicon_points(tmp_path, celsius) == silicon_points(tmp_path, kelvin)
    assert kelvin.getroot().get("schemaVersion") == "3.1"
    assert celsius.getroot().get("schemaVersion") == "4.0"      # an older gds2palace would read kelvin: it must warn


def test_same_numbers_in_celsius_and_kelvin_are_different_tables(tmp_path):
    def with_table(unit):
        def edit(root):
            table = next((t for t in root.iter("Table") if t.get("Name") == "Si_vs_T_IHP"), None)
            if table is None:
                table = ET.SubElement(root.find("Tables"), "Table", Name="Si_vs_T_IHP")
            for point in list(table):
                table.remove(point)
            for T, k in ((100, 120), (400, 90)):
                ET.SubElement(table, "Point", Temperature=str(T), Value=str(k))
            if unit:
                table.set("TemperatureUnit", unit)
        return edit

    interposer = changed(tmp_path, INTERPOSER, "interposer.xml", with_table(None))
    die = changed(tmp_path, DIE, "die.xml", with_table("C"))
    tree = compose_two_dies(stackup_map={"intm4tm2": interposer, "sg13g2": die})
    tables = {t.get("Name"): t.get("TemperatureUnit") for t in tree.getroot().iter("Table")}
    assert tables["Si_vs_T_IHP"] is None and tables["Si_vs_T_IHP_2"] == "C"
    assert silicon_points(tmp_path, tree) == [(373.15, 120.0), (673.15, 90.0)]


def test_same_table_in_celsius_and_kelvin_is_shared(tmp_path):
    def edit(root):
        table = copy.deepcopy(next(t for t in ET.parse(DIE).getroot().iter("Table") if t.get("Name") == "Si_vs_T_IHP"))
        root.find("Tables").append(table)

    interposer = changed(tmp_path, INTERPOSER, "interposer.xml", edit)
    die = changed(tmp_path, DIE, "die.xml", in_celsius)
    root = compose_two_dies(stackup_map={"intm4tm2": interposer, "sg13g2": die}).getroot()
    assert sorted(t.get("Name") for t in root.iter("Table")) == ["Si_vs_T_IHP", "SiliconThermalCond"]


def test_thermal_only_layer_comes_through(tmp_path):
    def edit(root):
        layers = root.find("ELayers/Layers")
        metal = next(l for l in layers if l.get("Name") == "Metal1")
        heat = copy.deepcopy(metal)            # the same GDSII layer as Metal1, as a resistor's heat source may have
        heat.set("Name", "HEAT_X")
        heat.set("Type", "thermal")
        layers.append(heat)

    die = changed(tmp_path, DIE, "die.xml", edit)
    root, _, metals = resolved(compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die}), tmp_path)
    assert root.get("schemaVersion") == "4.0"
    for heat, metal in (("HEAT_X", "Metal1"), ("HEAT_X_2", "Metal1_2")):
        assert metals[heat].type == "THERMAL"
        assert (metals[heat].layernum, metals[heat].zmin, metals[heat].zmax) == \
               (metals[metal].layernum, metals[metal].zmin, metals[metal].zmax)


def test_temperature_coefficients_need_format_4(tmp_path):
    def edit(root):
        material = next(m for m in root.iter("Material") if m.get("Name") == "Metal1")
        for key, value in dict(TC1="0.0037", TNom="25", TMin="-40", TMax="125").items():
            material.set(key, value)

    die = changed(tmp_path, DIE, "die.xml", edit)
    root = resolved(compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die}), tmp_path)[0]
    assert root.get("schemaVersion") == "4.0"
    assert next(m for m in root.iter("Material") if m.get("Name") == "Metal1").get("TC1") == "0.0037"


@pytest.mark.parametrize("interposer, die, combined", [
    (None, None, None),
    ("FEM_EM", None, "FEM_EM"),
    (None, "fem_thermal, FEM_EM", "FEM_EM FEM_thermal"),
    ("FDTD FEM_EM FEM_thermal", "FEM_EM FEM_thermal", "FEM_EM FEM_thermal"),
    ("FDTD", "FEM_EM", None),
])
def test_simulators_all_stackups_have_in_common(tmp_path, interposer, die, combined):
    def named(value):
        return lambda root: root.set("Simulators", value) if value else None

    warnings = []
    root = compose_two_dies(stackup_map={"intm4tm2": changed(tmp_path, INTERPOSER, "interposer.xml", named(interposer)),
                                         "sg13g2": changed(tmp_path, DIE, "die.xml", named(die))},
                            warnings=warnings).getroot()
    assert root.get("Simulators") == combined
    assert root.get("schemaVersion") == ("4.0" if combined else "3.1")
    if interposer == "FDTD":
        assert warnings == ["the stackups are made for different kinds of simulation (interposer: FDTD; die1: FEM_EM; "
                            "die2: FEM_EM). The combined stackup names none"]
    else:
        assert warnings == []


def test_priority_is_kept(tmp_path):
    # die: SiO2 and Metal1 with a Priority (where volumes overlap, the higher one wins)
    die = ET.parse(DIE)
    droot = die.getroot()
    next(d for d in droot.iter("Dielectric") if d.get("Name") == "SiO2").set("Priority", "2")
    next(l for l in droot.iter("Layer") if l.get("Name") == "Metal1").set("Priority", "-1")
    die_path = os.path.join(str(tmp_path), "die.xml")
    die.write(die_path)

    root = compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die_path}).getroot()
    assert sum(1 for d in root.iter("Dielectric") if d.get("Priority") == "2") == 2    # one per die
    assert sum(1 for l in root.iter("Layer") if l.get("Priority") == "-1") == 2
    assert root.get("schemaVersion") == "3.2"


def test_die_content_covers_what_gds2palace_reads():
    """A die's Dielectrics and Layers are written anew: every attribute that gds2palace reads must come through.
       When this fails, gds2palace knows something new: carry it over in compose() and add it to DIE_CONTENT."""
    for tag, attributes in stackup_reader.KNOWN_ATTRIBUTES.items():
        carried = composer.DIE_CONTENT.get(tag)
        assert carried is not None, f"<{tag}> of a die stackup is not carried into the combined stackup"
        if carried != "*":
            missing = sorted(set(attributes) - set(carried))
            assert not missing, f"{missing} of a die's <{tag}> are not carried into the combined stackup"


def test_what_a_die_stackup_loses_is_named(tmp_path, monkeypatch):
    die = ET.parse(DIE)
    droot = die.getroot()
    next(l for l in droot.iter("Layer") if l.get("Name") == "TopMetal2").set("Note", "mine")
    material = next(droot.iter("Material"))
    material.set("Note", "kept")
    ET.SubElement(droot, "Simulation", Mode="x")
    die_path = os.path.join(str(tmp_path), "die.xml")
    die.write(die_path)
    interposer = ET.parse(INTERPOSER)
    ET.SubElement(interposer.getroot(), "Simulation", Mode="kept")
    interposer_path = os.path.join(str(tmp_path), "interposer.xml")
    interposer.write(interposer_path)

    warnings = []
    root = compose_two_dies(stackup_map={"intm4tm2": interposer_path, "sg13g2": die_path},
                            warnings=warnings).getroot()
    assert warnings == ['die1, die2: die.xml has the attribute Note of Layer "TopMetal2" and the element '
                        '<Simulation>. gds2palace does not read them, and the combined stackup leaves them out']
    assert not any(l.get("Note") for l in root.iter("Layer"))
    assert [s.get("Mode") for s in root.iter("Simulation")] == ["kept"]       # the interposer's is all kept
    assert {m.get("Note") for m in root.iter("Material")} >= {"kept"}         # a Material is copied whole

    # a gds2palace newer than this tool: an attribute it reads, but compose() does not carry over yet
    die = ET.parse(DIE)
    next(l for l in die.getroot().iter("Layer") if l.get("Name") == "Metal1").set("Priority", "1")
    die.write(die_path)
    monkeypatch.setitem(composer.DIE_CONTENT, "Layer",
                        tuple(a for a in composer.DIE_CONTENT["Layer"] if a != "Priority"))
    warnings = []
    compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die_path}, warnings=warnings)
    assert len(warnings) == 1 and warnings[0].startswith('die1, die2: die.xml has the attribute Priority of Layer '
                                                         '"Metal1", which gds2palace reads, but this version')


def test_datatype_is_kept(tmp_path):
    # die: Metal1 read from GDS datatype 20 (the chiplet's layer offset goes on the layer number only)
    die = ET.parse(DIE)
    metal1 = next(l for l in die.getroot().iter("Layer") if l.get("Name") == "Metal1")
    number = int(metal1.get("Layer"))
    metal1.set("Datatype", "20")
    die_path = os.path.join(str(tmp_path), "die.xml")
    die.write(die_path)

    root = compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": die_path}).getroot()
    with_datatype = [l for l in root.iter("Layer") if l.get("Datatype") == "20"]
    assert len(with_datatype) == 2                                         # one per die
    assert sorted(int(l.get("Layer")) % 1000 for l in with_datatype) == [number, number]
    assert root.get("schemaVersion") == "3.2"


def test_direction_dependent_thermal_values(tmp_path):
    # die: Activ with a lateral value (expression) and a vertical table (ThermalConductivity.xy / .z)
    die = ET.parse(DIE)
    droot = die.getroot()
    ET.SubElement(droot.find("Variables"), "Variable", Name="k_lat", Value="140")
    activ = next(m for m in droot.iter("Material") if m.get("Name") == "Activ")
    table_name = activ.attrib.pop("ThermalConductivityTable")
    activ.set("ThermalConductivity.xy", "=k_lat")
    activ.set("ThermalConductivityTable.z", table_name)
    die_path = os.path.join(str(tmp_path), "die.xml")
    die.write(die_path)
    # interposer: a different table under the die table's name, so the die's table is renamed
    interposer = ET.parse(INTERPOSER)
    table = ET.SubElement(interposer.getroot().find("Tables"), "Table", Name=table_name)
    ET.SubElement(table, "Point", Temperature="300", Value="148")
    interposer_path = os.path.join(str(tmp_path), "interposer.xml")
    interposer.write(interposer_path)

    root = compose_two_dies(stackup_map={"intm4tm2": interposer_path, "sg13g2": die_path}).getroot()
    materials = {m.get("Name"): m for m in root.iter("Material")}
    assert materials["Activ"].get("ThermalConductivityTable.z") == f"{table_name}_2"
    assert float(materials["Activ"].get("ThermalConductivity.xy")) == 140.0
    assert root.get("schemaVersion") == "3.2"


def test_connection_material_thermal_conductivity(tmp_path):
    with open(MATERIALS, encoding="utf-8") as f:
        materials = json.load(f)
    for i, entry in enumerate(materials["materials"].values()):
        entry["thermal_conductivity"] = 10.0 + i
    path = os.path.join(str(tmp_path), "materials.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(materials, f)
    root = compose_two_dies(connection_materials_path=path).getroot()
    written = {m.get("Name"): m.get("ThermalConductivity") for m in root.iter("Material")}
    expected = {name: str(10.0 + i) for i, name in enumerate(materials["materials"])}
    for name in ("CuPillar", "SnAgSolder", "Underfill"):
        assert written[name] == expected[name]
    assert "Cu" not in written          # only what the bumps use
    assert sum(1 for m in root.iter("Material") if m.get("Name") == "CuPillar") == 1


def test_renamed_names_get_underscore_suffix():
    assert _unique_name({"a"}, "b") == "b"
    assert _unique_name({"a", "a_2"}, "a") == "a_3"
    names = {d.get("Name") for d in compose_two_dies().getroot().iter("Dielectric")}
    assert {"Passive", "Passive_2", "Passive_3", "SiO2_2", "SiO2_3", "EPI", "EPI_2"} <= names


def test_connection_material_thermal_conductivity_per_direction(tmp_path):
    # pillars in underfill, as one averaged layer: a lateral and a vertical value in the sidecar
    with open(MATERIALS, encoding="utf-8") as f:
        materials = json.load(f)
    materials["materials"]["Underfill"].update(thermal_conductivity_xy=0.6, thermal_conductivity_z=4.0)
    path = os.path.join(str(tmp_path), "materials.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(materials, f)
    tree = compose_two_dies(connection_materials_path=path)
    underfill = next(m for m in tree.getroot().iter("Material") if m.get("Name") == "Underfill")
    assert (underfill.get("ThermalConductivity.xy"), underfill.get("ThermalConductivity.z")) == ("0.6", "4.0")
    assert underfill.get("ThermalConductivity") is None
    assert tree.getroot().get("schemaVersion") == "3.2"
    out = os.path.join(str(tmp_path), "combined.xml")
    tree.write(out)
    read_materials, _, _ = stackup_reader.read_substrate(out)
    assert [spec.value for spec in read_materials.get_by_name("Underfill").thermal_xyz] == [0.6, 0.6, 4.0]


# ---------- legacy interposer stackup: absolute heights and <Substrate Offset> (schemaVersion 2.0) ----------

LEGACY_INTERPOSER = """<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="2.0">
  <Materials>
    <Material Name="Metal" Type="Conductor" Permittivity="1" DielectricLossTangent="0" Conductivity="3E7" Color="ff8000"/>
    <Material Name="LOWLOSS" Type="Resistor" Rs="1E-3" Color="ff0000"/>
    <Material Name="Passive" Type="Dielectric" Permittivity="6.6" DielectricLossTangent="0" Conductivity="0" Color="a0a0f0"/>
    <Material Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0" Conductivity="0" Color="fffcad"/>
    <Material Name="Substrate" Type="Semiconductor" Permittivity="11.9" DielectricLossTangent="0" Conductivity="2" Color="01e0ff"/>
    <Material Name="AIR" Type="Dielectric" Permittivity="1" DielectricLossTangent="0" Conductivity="0" Color="d0d0d0"/>
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="AIR" Material="AIR" Thickness="300.0" />
      <Dielectric Name="Passive" Material="Passive" Thickness="0.4" />
      <Dielectric Name="SiO2" Material="SiO2" Thickness="12.3103" />
      <Dielectric Name="Substrate" Material="Substrate" Thickness="250.0" />
    </Dielectrics>
    <Layers>
      <Substrate Offset="250.0"/>
      <Layer Name="Metal4" Type="conductor" Zmin="0.6400" Zmax="1.1300" Material="Metal" Layer="50" />
      <Layer Name="TopMetal2" Type="conductor" Zmin="7.8103" Zmax="10.8103" Material="Metal" Layer="134" />
      <Layer Name="BACKSIDEGND" Type="sheet" Zmin="-250" Zmax="-250" Material="LOWLOSS" Layer="211" />
    </Layers>
  </ELayers>
</Stackup>
"""
# the same with the substrate thickness as a Variable, which also sets the offset
LEGACY_WITH_VARIABLE = (LEGACY_INTERPOSER
                        .replace("<Materials>", '<Variables><Variable Name="sub" Value="250"/></Variables><Materials>', 1)
                        .replace('Thickness="250.0"', 'Thickness="=sub"').replace('Offset="250.0"', 'Offset="=sub"')
                        .replace('"-250"', '"=-sub"'))


def heights(dielectrics, metals):
    return {name: (e.zmin, e.zmax)
            for names in (dielectrics, metals) for name, e in names.items()}


def compose_legacy(tmp_path, text, **kwargs):
    """(heights in the interposer's own file without its top air, composed tree)"""
    path = os.path.join(str(tmp_path), "legacy.xml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    _, dielectrics, metals = stackup_reader.read_substrate(path)
    own = heights({d.name: d for d in dielectrics.dielectrics if d.name != "AIR"}, {m.name: m for m in metals.metals})
    return own, compose_two_dies(stackup_map={"intm4tm2": path, "sg13g2": DIE}, **kwargs)


@pytest.mark.parametrize("text", [LEGACY_INTERPOSER, LEGACY_WITH_VARIABLE])
def test_legacy_interposer_keeps_its_heights(tmp_path, text):
    own, tree = compose_legacy(tmp_path, text)
    root, dielectrics, metals = resolved(tree, tmp_path)
    combined = heights(dielectrics, metals)
    for name, height in own.items():
        assert combined[name] == pytest.approx(height, abs=1e-9)
    assert metals["TopMetal2"].zmax == pytest.approx(260.8103)
    for die in ("die1", "die2"):
        assert dielectrics[f"{die}_bondline"].zmax == pytest.approx(260.8103 + STACK_HEIGHT, abs=1e-6)
    assert root.find(".//Substrate") is None
    assert root.get("schemaVersion") == "3.0"          # the dies use Reference


def test_legacy_interposer_heights_are_written_exactly(tmp_path):
    root, _, _ = resolved(compose_legacy(tmp_path, LEGACY_INTERPOSER)[1], tmp_path)
    layers = {e.get("Name"): (e.get("Zmin"), e.get("Zmax")) for e in root.iter("Layer")}
    assert layers["Metal4"] == ("250.6400", "251.1300")
    assert layers["BACKSIDEGND"] == ("0.0", "0.0")


def test_legacy_interposer_offset_variable_stays_functional(tmp_path):
    # changed before composing, and later in the combined file
    _, tree = compose_legacy(tmp_path, LEGACY_WITH_VARIABLE, variable_overrides={"interposer": {"sub": 100}})
    for overrides, thickness in (({}, 100), ({"interposer_sub": 300}, 300)):
        _, dielectrics, metals = resolved(tree, tmp_path, **overrides)
        assert dielectrics["Substrate"].zmax == pytest.approx(thickness)
        assert metals["TopMetal2"].zmax == pytest.approx(thickness + 10.8103)
        assert metals["BACKSIDEGND"].zmin == pytest.approx(0)
        assert dielectrics["die1_bondline"].zmax == pytest.approx(thickness + 10.8103 + STACK_HEIGHT)


@pytest.mark.parametrize("offset", ['<Substrate Offset="350"/>', ""])
def test_air_below_the_interposer_is_kept(tmp_path, offset):
    # removing it would move the dielectrics down, but not the layers with absolute heights
    text = LEGACY_INTERPOSER.replace('Thickness="250.0" />', 'Thickness="250.0" />\n'
                                     '<Dielectric Name="AirBelow" Material="AIR" Thickness="100" />')
    text = text.replace('<Substrate Offset="250.0"/>', offset)
    if not offset:       # the same heights, without an offset
        for z in ("0.6400", "1.1300", "7.8103", "10.8103", "-250"):
            text = text.replace(f'"{z}"', f'"{float(z) + 350:.4f}"')
    own, tree = compose_legacy(tmp_path, text)
    _, dielectrics, metals = resolved(tree, tmp_path)
    assert "AIR" not in dielectrics and dielectrics["AirBelow"].zmax == pytest.approx(100)
    combined = heights(dielectrics, metals)
    for name, height in own.items():
        assert combined[name] == pytest.approx(height, abs=1e-9)


def test_legacy_die_sits_like_any_other(tmp_path):
    # the same stack as a die: absolute heights with an offset, flipped onto the interposer
    path = os.path.join(str(tmp_path), "die.xml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(LEGACY_INTERPOSER)
    tree = compose_two_dies(stackup_map={"intm4tm2": INTERPOSER, "sg13g2": path})
    _, dielectrics, metals = resolved(tree, tmp_path)
    seat = dielectrics["die1_bondline"].zmax
    top = 262.7103                                       # of the die's own stack, now at the seat
    assert metals["TopMetal2_2"].zmin == pytest.approx(seat + top - 260.8103, abs=1e-6)
    assert metals["BACKSIDEGND_2"].zmin == pytest.approx(seat + top, abs=1e-6)


# ---------- check of the interposer's heights in the combined stackup ----------

def test_moved_interposer_is_an_error(tmp_path, monkeypatch):
    def drop_offset(root):
        root.find("./ELayers/Layers").remove(root.find(".//Substrate"))
    monkeypatch.setattr(composer, "_bake_substrate_offset", drop_offset)
    with pytest.raises(ComposeError, match='Layer "BACKSIDEGND" of the interposer is at z = -250'):
        compose_legacy(tmp_path, LEGACY_INTERPOSER)


def test_unreadable_result_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(composer, "_bake_substrate_offset", lambda root: None)     # Offset + Reference
    with pytest.raises(ComposeError, match="cannot read the combined stackup"):
        compose_legacy(tmp_path, LEGACY_INTERPOSER)


@pytest.mark.parametrize("option", [["--boundary-layer", "die1=abc"], ["--boundary-layer", "die1"],
                                    ["--outline-layer", "die1=1.5"], ["--stackup", "sg13g2"],
                                    ["--variable", "die1=3"]])
def test_command_line_mistakes(capsys, option):
    """A mistake in an option is a message of the command line, not a traceback"""
    with pytest.raises(SystemExit) as stop:
        main(["--chiplet-file", "x.chiplet", "-o", "x.xml"] + option)
    assert stop.value.code == 2 and f"argument {option[0]}" in capsys.readouterr().err
