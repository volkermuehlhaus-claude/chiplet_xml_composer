# Tests of the assembly behind the GUI (assembly.py) and of its pictures (sketch.py). No Qt.

import io
import json
import os

import pytest
import yaml

from chiplet_xml_composer import composer, sketch
from chiplet_xml_composer.assembly import (
    Assembly, AssemblyError, gds_table, read_stack, save_stackup, stackup_variables)
from test_composer import DIE, EX, INTERPOSER, MATERIALS, METHODS, TWO_DIES, compose_two_dies

# the bump file that comes with the window: IHP's
SHIPPED_METHODS = os.path.join(os.path.dirname(composer.__file__), "data", "interconnect_methods.json")

# a file as KiCad's export writes it: more in it than the GUI knows
KICAD = {
    "format_version": "1.0",
    "assembly": {"name": "board", "units": "um"},
    "interposer": {"adapter": "intm4tm2"},
    "technologies": {"intm4tm2": {"dbu": 0.001}, "sg13g2": {"dbu": 0.001}},
    "components": [
        {"id": "ip", "type": "interposer", "technology": "intm4tm2", "anchor": "bbox_center"},
        {"id": "U2", "type": "die", "technology": "sg13g2", "orientation": "flip_chip", "connection": "cupillar_opt1",
         "anchor": "gds_origin", "position": {"x": 5.0, "y": 6.0, "z": 7.0}, "dimensions": {"thickness": 750.0}},
        {"id": "U1", "type": "die", "technology": "sg13g2", "orientation": "flip_chip", "connection": "cupillar_opt1",
         "anchor": "gds_origin", "position": {"x": 1.0, "y": 2.0, "z": 3.0}},
    ],
}


def make(*flipped, interposer=INTERPOSER, die=DIE):
    """An assembly with one die per value in flipped"""
    a = Assembly()
    a.set_stackup(a.interposer, interposer)
    for f in flipped:
        d = a.add_die()
        a.set_stackup(d, die)
        a.set_flipped(d, f)
    return a


def kicad(tmp_path, name="board.chiplet", **changes):
    path = os.path.join(str(tmp_path), name)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump({**KICAD, **changes}, f, sort_keys=False)
    return path


def read(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def fixes(assembly):
    return [p.fix for p in assembly.build().problems]


# ---------- the result ----------

@pytest.mark.parametrize("folder, flipped", [("01_direct_bond", [False]), ("02_flip_chip_cupillar", [True]),
                                             ("03_two_dies", [True, True])])
def test_result_is_that_of_the_examples(tmp_path, folder, flipped):
    """With the bump file of the examples, the window writes what the command line writes"""
    a = make(*flipped)
    a.load_bump_file(METHODS)
    result = a.build()
    assert result.ok() and not result.problems
    path = os.path.join(str(tmp_path), "combined.xml")
    save_stackup(result, path)
    assert read(path) == read(os.path.join(EX, folder, "combined.xml"))


def test_gds_table():
    rows = gds_table(make(True, True).build())
    number = {(r["part"], r["layer"]): (r["source_gds"], r["gds"], r["datatype"]) for r in rows}
    assert number["interposer", "TopMetal2"] == (134, 134, None)
    assert number["die1", "TopMetal2_2"] == (134, 1134, None)
    assert number["die2", "TopMetal2_3"] == (134, 2134, None)
    assert number["die2", "die2_CuPillar"] == (None, 500, 35)
    assert number["die1", "outline of the chip"] == (39, 1039, None)
    assert number["die1", "outline of the underfill"] == (None, 900, None)
    # a derived layer is not drawn, but the layers it is made of are
    assert ("die1", "RHIGH") not in number
    assert any(r["part"] == "die1" and r["layer"].startswith("for ") and r["gds"] == r["source_gds"] + 1000 for r in rows)


def without_outlines(tmp_path, path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = os.path.join(str(tmp_path), os.path.basename(path))
    with open(new, "w", encoding="utf-8") as f:
        f.write(text.replace(' Boundary="39"', ""))
    assert 'Boundary="' not in open(new, encoding="utf-8").read()
    return new


def test_stackups_without_outlines_get_them(tmp_path):
    """The stackups of gds2palace have no Boundary: without one, a die fills the whole model."""
    a = make(True, True, interposer=without_outlines(tmp_path, INTERPOSER), die=without_outlines(tmp_path, DIE))
    result = a.build()
    assert not result.problems
    expected = make(True, True).build()
    bounds = lambda r: {d.name: d.gdsboundary for d in r.dielectrics.dielectrics}
    assert bounds(result) == bounds(expected)
    assert result.info["die2"]["outlines"] == [(39, 2039)] and result.info["interposer"]["outlines"] == [(39, 39)]
    a.dies[1].outline_layer = 189
    bounds = {d.name: d.gdsboundary for d in a.build().dielectrics.dielectrics}
    assert bounds["EPI"] == "1039" and bounds["EPI_2"] == "2189"


def test_outline_is_kept_apart_from_the_other_layers(tmp_path):
    """A die without any common layer is moved, too, if its outline is on the interposer's layer."""
    with open(without_outlines(tmp_path, DIE), encoding="utf-8") as f:
        text = f.read()
    for number in range(1, 400):
        text = text.replace(f'Layer="{number}"', f'Layer="{number + 5000}"')
    die = os.path.join(str(tmp_path), "other.xml")
    with open(die, "w", encoding="utf-8") as f:
        f.write(text)
    info = make(True, die=die).build().info
    assert info["die1"]["outlines"] == [(39, 1039)]


def test_outline_layer_on_the_command_line(tmp_path):
    out = os.path.join(str(tmp_path), "c.xml")
    argv = ["--chiplet-file", TWO_DIES, "--stackup", "intm4tm2=" + without_outlines(tmp_path, INTERPOSER),
            "--stackup", "sg13g2=" + without_outlines(tmp_path, DIE), "--interconnect-methods", METHODS,
            "--connection-materials", MATERIALS]
    for die in ("die1", "die2"):
        argv += ["--attach", f"{die}=Passive", "--boundary-layer", f"{die}=90{die[-1]}"]
    assert composer.main(argv + ["-o", out]) == 0
    assert b'Boundary="39"' not in read(out)
    argv += ["--outline-layer", "interposer=39", "--outline-layer", "die1=39", "--outline-layer", "die2=39"]
    assert composer.main(argv + ["-o", out]) == 0
    assert all(f'Boundary="{n}"'.encode() in read(out) for n in (39, 1039, 2039))
    with pytest.raises(composer.ComposeError, match="no interposer or die"):
        compose_two_dies(outline_layers={"die9": 39})


def test_content_instead_of_files():
    with open(METHODS, encoding="utf-8") as f:
        methods = json.load(f)
    with open(MATERIALS, encoding="utf-8") as f:
        materials = json.load(f)
    with open(TWO_DIES, encoding="utf-8") as f:
        document = yaml.safe_load(f)

    def text(tree):
        out = io.BytesIO()
        tree.write(out)
        return out.getvalue()

    assert text(compose_two_dies()) == text(compose_two_dies(
        chiplet_path=document, interconnect_methods_path=methods, connection_materials_path=materials))


# ---------- problems and their fixes ----------

def test_first_steps():
    a = Assembly()
    assert fixes(a) == ["add_die", "stackup"] and not a.build().ok()
    a.add_die()
    assert fixes(a) == ["stackup", "stackup"]
    a.set_stackup(a.interposer, INTERPOSER)
    a.set_stackup(a.dies[0], DIE)
    assert a.build().ok() and a.dies[0].flipped and a.dies[0].bump == "cupillar_opt1"
    # the next die is like the last one
    second = a.add_die()
    assert (second.id, second.stackup, second.bump) == ("die2", a.dies[0].stackup, "cupillar_opt1")
    assert a.build().ok()


def test_bad_stackup_files(tmp_path):
    a = make(True)
    other = os.path.join(str(tmp_path), "other.xml")
    for text, message in (("<a/>", "not a stackup"), ("nonsense", "cannot be read")):
        with open(other, "w") as f:
            f.write(text)
        with pytest.raises(AssemblyError, match=message):
            a.set_stackup(a.dies[0], other)
    with pytest.raises(AssemblyError, match="does not exist"):
        a.set_stackup(a.dies[0], os.path.join(str(tmp_path), "nowhere.xml"))
    assert a.build().ok()           # nothing has changed
    # a file that gds2palace stops at: its message, and no exit
    with open(DIE, encoding="utf-8") as f:
        text = f.read()
    with open(other, "w", encoding="utf-8") as f:
        f.write(text)
    a.set_stackup(a.dies[0], other)
    with open(other, "w", encoding="utf-8") as f:
        f.write(text.replace('Reference="EPI"', 'Reference="NoSuchLayer"'))
    os.utime(other, (1, 1))         # the change is seen also within the resolution of the clock
    problem = a.build().problems[0]
    assert problem.fix == "stackup" and "NoSuchLayer" in problem.text


def test_unknown_bump_and_material(tmp_path):
    a = make(True)
    a.dies[0].bump = "microbump"
    problems = a.build().problems
    assert [(p.fix, p.part) for p in problems] == [("bump_file", "die1")]
    assert "microbump" in problems[0].text and ".chiplet" not in problems[0].text
    with open(METHODS, encoding="utf-8") as f:
        methods = json.load(f)
    stack = methods["methods"]["cupillar_opt1"]["connection_stack"]["layers"]
    methods["methods"] = {"microbump": {"connection_stack": {"layers": [{**stack[0], "material": "Cu-mix"}]}}}
    path = os.path.join(str(tmp_path), "methods.json")
    with open(path, "w") as f:
        json.dump(methods, f)
    a.load_bump_file(path)
    assert {"microbump", "cupillar_opt1", "vendorx_microbump"} <= set(a.bumps())     # in addition to the shipped
    assert [(p.fix, p.value) for p in a.build().problems] == [("material", "Cu-mix")]
    a.extra_materials["Cu-mix"] = {"type": "Conductor", "conductivity": 5e7}
    assert a.build().ok()
    with pytest.raises(AssemblyError, match="not a bump file"):
        a.load_bump_file(MATERIALS)


def test_shipped_bump_file_is_ihps():
    """All bump types of IHP's interposer PDK work without loading a file, materials included"""
    a = make(True)
    bumps = a.bumps()
    assert set(bumps) == {"cupillar_opt1", "cupillar_opt2", "cupillar_opt3", "sbump_sac305", "vendorx_microbump"}
    assert [(b["gds_layer"], b["gds_datatype"], b["height"]) for b in bumps["vendorx_microbump"]] == [
        (510, 35, 18.0), (511, 35, 6.0)]
    for name in bumps:
        a.dies[0].bump = name
        assert a.build().ok() and not a.build().problems, name


def test_unknown_bump_from_kicad(tmp_path):
    """The .chiplet file describes the bump, but has no GDS layers for it: the message says so"""
    stacks = {"microbump": {"layers": [{"name": "Post", "material": "Cu", "height": 10.0, "diameter": 20.0}]}}
    components = [dict(c, connection="microbump") if c["id"] == "U1" else c for c in KICAD["components"]]
    a = Assembly()
    a.open(kicad(tmp_path, connection_stacks=stacks, components=components))
    a.set_stackup(a.interposer, INTERPOSER)
    a.set_stackup(a.dies[0], DIE)
    problem = next(p for p in a.build().problems if p.fix == "bump_file")
    assert problem.part == "U1" and "has their height, but not their GDS layers" in problem.text


def test_known_materials(tmp_path):
    """The tool knows the usual bump metals, by more than one name"""
    a = make(True)
    with open(METHODS, encoding="utf-8") as f:
        methods = json.load(f)
    layers = methods["methods"]["cupillar_opt1"]["connection_stack"]["layers"]
    layers[0]["material"], layers[1]["material"] = "Copper", "sn96.5Ag3.5"
    path = os.path.join(str(tmp_path), "methods.json")
    with open(path, "w") as f:
        json.dump(methods, f)
    a.load_bump_file(path)
    result = a.build()
    assert result.ok() and a.materials_of(a.dies[0]) == ["Copper", "sn96.5Ag3.5", "Underfill"]
    written = {m.get("Name"): m.get("Conductivity") for m in result.tree.getroot().iter("Material")}
    assert (float(written["Copper"]), float(written["sn96.5Ag3.5"])) == (5.96e7, 8.13e6)

    # a file of the user goes first, the known ones fill the gaps
    path = os.path.join(str(tmp_path), "materials.json")
    with open(path, "w") as f:
        json.dump({"materials": {"Cu": {"type": "Conductor", "conductivity": 5e7}}}, f)
    a.load_material_file(path)
    assert a.materials()["Cu"]["conductivity"] == 5e7 and a.materials()["SnAg"]["conductivity"] == 8.13e6

    with open(os.path.join(os.path.dirname(composer.__file__), "data", "connection_materials.json"), "rb") as f, \
            open(MATERIALS, "rb") as g:
        assert json.load(f) == json.load(g)
    assert all(m.get("source") for m in Assembly().materials().values())


def test_bumps_of_different_height(tmp_path):
    a = make(True, True)
    with open(METHODS, encoding="utf-8") as f:
        methods = json.load(f)
    higher = json.loads(json.dumps(methods["methods"]["cupillar_opt1"]))
    higher["connection_stack"]["layers"][0]["height"] = 42.0
    methods["methods"]["cupillar_opt3"] = higher
    path = os.path.join(str(tmp_path), "methods.json")
    with open(path, "w") as f:
        json.dump(methods, f)
    a.load_bump_file(path)
    a.dies[1].bump = "cupillar_opt3"
    result = a.build()
    z = {m.name: m for m in result.metals.metals}
    assert result.ok() and not result.problems
    assert (z["die1_CuPillar"].thickness, z["die2_CuPillar"].thickness) == pytest.approx((28, 42))
    # the same GDS layers in the layout (those of KiCad), but not in the model
    for die, number in (("die1", "1500"), ("die2", "2500")):
        assert z[f"{die}_CuPillar"].layernum == number
        row = {"part": die, "layer": f"{die}_CuPillar", "source_gds": None, "gds": 500, "datatype": 35}
        assert row in gds_table(result)
    tips = [shape.tip for shape in sketch.assembly_scene(a, result).shapes]
    assert any(tip.startswith("die2_CuPillar\nGDS layer 500/35") for tip in tips)

    a.dies[1].bump = "cupillar_opt1"
    a.bump_heights["cupillar_opt1"] = [20.0, 10.0]        # for both dies
    result = a.build()
    z = {m.name: m for m in result.metals.metals}
    assert result.ok() and z["die2_CuPillar"].thickness == pytest.approx(20)


BOARD = """<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="2.0">
  <Materials>
    <Material Name="Copper" Type="Conductor" Conductivity="3.3e7"/>
    <Material Name="Board" Type="Dielectric" Permittivity="3.38"/>
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics><Dielectric Name="Board" Material="Board" Thickness="510"/></Dielectrics>
    <Layers>
      <Layer Name="Bottom" Type="Conductor" Zmin="-17" Zmax="0" Material="Copper" Layer="1"/>
      <Layer Name="Top" Type="Conductor" Zmin="510" Zmax="527" Material="Copper" Layer="10"/>
    </Layers>
  </ELayers>
</Stackup>
"""


def board(tmp_path):
    path = os.path.join(str(tmp_path), "board.xml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(BOARD)
    return path


def test_metal_that_sticks_out_of_the_die(tmp_path):
    """The bumps end on it, and keep their height."""
    a = make(True, die=board(tmp_path))
    result = a.build()
    assert result.ok() and not result.problems
    z = {m.name: m for m in result.metals.metals}
    d = {x.name: x for x in result.dielectrics.dielectrics}
    assert z["die1_SnAgCap"].zmax - z["TopMetal2"].zmax == pytest.approx(44)
    assert z["die1_SnAgCap"].thickness == pytest.approx(16)
    assert z["Top"].zmin == pytest.approx(z["die1_SnAgCap"].zmax, abs=1e-3)
    # the underfill fills the space around the metal, up to the board
    assert z["Top"].zmax == pytest.approx(d["die1_bondline"].zmax, abs=1e-3)
    assert d["Board"].zmin == pytest.approx(d["die1_bondline"].zmax)

    # the pictures show that, too
    for scene in (sketch.assembly_scene(a, result), sketch.connection_scene(a, a.dies[0], result)):
        underfill = next(s for s in scene.shapes if s.kind == "box" and s.fill == sketch.UNDERFILL)
        body = next(s for s in scene.shapes if s.kind == "box" and s.y + s.h == pytest.approx(underfill.y))
        assert body.fill == sketch.OXIDE


def test_metal_that_sticks_out_without_bumps(tmp_path):
    a = make(False, die=board(tmp_path))
    result = a.build()
    assert result.ok() and "sticks out 17 um" in result.problems[0].text


def test_underfill_layers(tmp_path):
    a = make(True, True)
    assert [a.underfill_layer_of(d) for d in a.dies] == [900, 901]
    a.dies[1].underfill_layer = 900
    assert [a.underfill_layer_of(d) for d in a.dies] == [901, 900]
    a.dies[0].underfill_layer = 900
    assert fixes(a) == ["underfill_layer"]
    a.dies[1].underfill_layer = a.free_underfill_layer()
    assert a.build().ok()
    a.dies[1].underfill_layer = 134
    result = a.build()
    assert [p.fix for p in result.problems] == ["underfill_layer"] and "TopMetal2" in result.problems[0].text
    # a number that a stackup uses is not chosen
    other = os.path.join(str(tmp_path), "interposer.xml")
    with open(INTERPOSER, encoding="utf-8") as f:
        text = f.read()
    with open(other, "w", encoding="utf-8") as f:
        f.write(text.replace('Layer="66"', 'Layer="900"'))
    a = make(True, True, interposer=other)
    assert [a.underfill_layer_of(d) for d in a.dies] == [901, 902] and a.build().ok()


def test_hints_do_not_block():
    a = make(True, False)
    a.dies[0].bump = ""
    a.dies[1].bump = "cupillar_opt1"
    result = a.build()
    assert result.ok() and [(p.part, p.error) for p in result.problems] == [("die1", False), ("die2", False)]


def test_flipping_changes_the_bumps():
    a = make(True)
    a.set_flipped(a.dies[0], False)
    assert a.dies[0].bump == ""
    a.set_flipped(a.dies[0], True)
    assert a.dies[0].bump == "cupillar_opt1"


def test_variables():
    assert [(v.name, v.value) for v in stackup_variables(DIE)] == [("total_thickness", 200.0)]
    a = make(True, True)
    a.dies[1].variables["total_thickness"] = 100.0
    result = a.build()
    z = {d.name: d.thickness for d in result.dielectrics.dielectrics}
    assert z["Substrate"] == pytest.approx(180.12) and z["Substrate_2"] == pytest.approx(80.12)


# ---------- files ----------

def test_save_and_open(tmp_path):
    a = make(True, False)
    a.dies[0].variables["total_thickness"] = 150.0
    a.dies[1].outline_layer = 189
    a.bump_heights["cupillar_opt1"] = [20.0, 10.0]
    assert a.needs_new_name()
    path = os.path.join(str(tmp_path), "my.chiplet")
    a.save(path)
    assert not a.needs_new_name() and not a.changed()
    b = Assembly()
    b.open(path)
    assert b.parts == a.parts and not b.foreign and not b.changed()
    out = [os.path.join(str(tmp_path), n) for n in ("a.xml", "b.xml")]
    save_stackup(a.build(), out[0])
    save_stackup(b.build(), out[1])
    assert read(out[0]) == read(out[1])
    with open(path, encoding="utf-8") as f:
        document = yaml.safe_load(f)
    assert document["assembly"]["name"] == "my"
    b.add_die()
    assert b.changed() and not b.needs_new_name()      # it is ours
    b.save()
    with open(path, encoding="utf-8") as f:
        assert len(yaml.safe_load(f)["components"]) == 4


def test_saved_file_works_on_the_command_line(tmp_path):
    a = make(True, True)
    path = os.path.join(str(tmp_path), "my.chiplet")
    a.save(path)
    out = os.path.join(str(tmp_path), "cli.xml")
    argv = ["--chiplet-file", path, "--interconnect-methods", SHIPPED_METHODS, "--connection-materials", MATERIALS,
            "-o", out]
    for part in a.parts:
        argv += ["--stackup", f"{part.technology}={part.stackup}"]
    for die in a.dies:
        argv += ["--attach", f"{die.id}=Passive", "--boundary-layer", f"{die.id}={a.underfill_layer_of(die)}"]
    assert composer.main(argv) == 0
    gui = os.path.join(str(tmp_path), "gui.xml")
    save_stackup(a.build(), gui)
    assert read(gui) == read(out)


# stackup files as gds2palace 0.17.0 ships them: the tests don't depend on the installed version
GDS2PALACE_STACKUPS = [os.path.join("gds2palace", name) for name in (
    "IntM4TM2_FEM_300um.xml", "SG13CMOS5L_300um.xml", "SG13G2_FEM_200um.xml", "SG13G2_FEM_200um_passi3D.xml",
    "SG13G2_FEM_300um.xml", "SG13G2_FEM_300um_passi3D.xml")]


def test_stackups_for_a_technology(monkeypatch):
    assert composer.name_words("x/SG13G2_FEM_200um.xml") == ["sg13g2", "fem", "200um"]
    monkeypatch.setattr(composer, "bundled_stackups", lambda: GDS2PALACE_STACKUPS)
    names = lambda technology: [os.path.basename(p) for p in composer.stackups_for(technology)]
    assert names("sg13g2") == ["SG13G2_FEM_200um.xml", "SG13G2_FEM_200um_passi3D.xml", "SG13G2_FEM_300um.xml",
                               "SG13G2_FEM_300um_passi3D.xml"]    # not SG13CMOS5L
    assert names("IntM4TM2") == ["IntM4TM2_FEM_300um.xml"]
    assert names("sg13") == names("") == names(None) == names("sky130") == []
    assert composer.stackups_for("sg13g2", [DIE, INTERPOSER]) == [DIE]    # SG13G2_die.xml


def test_file_from_kicad(tmp_path, monkeypatch):
    monkeypatch.setattr(composer, "bundled_stackups", lambda: GDS2PALACE_STACKUPS)
    path = kicad(tmp_path)
    before = read(path)
    a = Assembly()
    a.open(path)
    assert a.foreign and not a.changed() and [p.id for p in a.parts] == ["ip", "U2", "U1"]
    problems = a.build().problems                       # one per technology, with gds2palace's stackups for it
    assert [p.fix for p in problems] == ["use_stackup", "stackup"]
    assert problems[0].value == GDS2PALACE_STACKUPS[0] and problems[0].fix_label() == "Use IntM4TM2_FEM_300um.xml"
    assert problems[0].text.endswith("needs a stackup file (for ip). gds2palace has IntM4TM2_FEM_300um.xml.")
    assert problems[1].value == GDS2PALACE_STACKUPS[2:] and problems[1].fix_label() == "Choose stackup..."
    assert problems[1].text.endswith("gds2palace has SG13G2_FEM_200um.xml, SG13G2_FEM_200um_passi3D.xml, "
                                     "SG13G2_FEM_300um.xml and SG13G2_FEM_300um_passi3D.xml.")
    monkeypatch.setattr(composer, "bundled_stackups", lambda: [])
    assert fixes(a) == ["stackup", "stackup"] and a.build().problems[0].value is None
    a.set_stackup(a.interposer, INTERPOSER)
    a.set_stackup(a.dies[0], DIE)
    assert a.dies[1].stackup == a.dies[0].stackup       # the same technology
    result = a.build()
    assert result.ok() and [(p.part, p.fix) for p in result.problems] == [("U2", "thickness")]
    a.use_thickness(a.dies[0])
    assert a.dies[0].variables == {"total_thickness": 750.0} and not a.build().problems
    a.save()
    assert read(path) == before
    b = Assembly()
    b.open(path)
    assert b.foreign and b.parts == a.parts

    # exported again: one die more, another one moved
    components = json.loads(json.dumps(KICAD["components"]))
    components[1]["position"]["x"] = 99.0
    components.append({**components[2], "id": "U3"})
    kicad(tmp_path, components=components)
    b.reload()
    assert [p.id for p in b.parts] == ["ip", "U2", "U1", "U3"] and b.foreign and b.build().ok()
    assert b.dies[0].variables == {"total_thickness": 750.0} and b.dies[2].stackup == b.dies[0].stackup

    # changed here: only under another name, and the rest of the file is kept
    b.set_flipped(b.dies[0], False)
    assert b.needs_new_name()
    before = read(path)
    with pytest.raises(AssemblyError, match="another name"):
        b.save()
    copy = os.path.join(str(tmp_path), "copy.chiplet")
    b.save(copy)
    assert read(path) == before and not b.foreign
    with open(copy, encoding="utf-8") as f:
        document = yaml.safe_load(f)
    assert document["interposer"] == KICAD["interposer"] and document["technologies"] == KICAD["technologies"]
    u2 = document["components"][1]
    assert u2["position"]["x"] == 99.0 and u2["orientation"] == "face_up" and "connection" not in u2


# ---------- what other tools read in the .chiplet file (chiplet-studio) ----------

CUPILLAR = [{"name": "CuPillar", "material": "Cu", "height": 28.0, "diameter": 44.0},
            {"name": "SnAgCap", "material": "SnAg", "height": 16.0, "diameter": 44.0}]


def copy_of(path, folder, name):
    target = os.path.join(str(folder), name)
    with open(path, "rb") as f, open(target, "wb") as g:
        g.write(f.read())
    return target


def test_technology_names(tmp_path):
    """The names that chiplet-studio and the KiCad plug-in know, where the stackup file says it"""
    a = make(True, True, True)
    assert [p.technology for p in a.parts[:2]] == ["intm4tm2", "sg13g2"]      # interposer_IntM4TM2.xml, SG13G2_die.xml
    assert a.dies[1].technology == "sg13g2"                                     # the same file
    a.set_stackup(a.dies[1], copy_of(DIE, tmp_path, "SG13G2_other.xml"))
    assert a.dies[1].technology == "sg13g2_other"         # sg13g2 is that of another file: one stackup per technology
    a.set_stackup(a.dies[2], copy_of(DIE, tmp_path, "my_die.xml"))
    assert a.dies[2].technology == "my_die"
    assert a.build().ok()


def test_bumps_written(tmp_path):
    """A .chiplet file saved here has the bumps of the dies with the window's heights"""
    a = make(True, False)
    path = os.path.join(str(tmp_path), "new.chiplet")
    a.save(path)
    with open(path, encoding="utf-8") as f:
        document = yaml.safe_load(f)
    assert list(document["connection_stacks"]) == ["cupillar_opt1"]             # the face-up die has none
    assert document["connection_stacks"]["cupillar_opt1"]["layers"] == CUPILLAR
    assert list(document).index("connection_stacks") < list(document).index("components")

    a.bump_heights["cupillar_opt1"] = [30.0, 16.0]
    assert [l["height"] for l in a.to_document()["connection_stacks"]["cupillar_opt1"]["layers"]] == [30.0, 16.0]


def test_bumps_of_the_file_stay(tmp_path):
    """An entry of the file with the window's heights stays as it is, and so do the bump types no die uses"""
    stacks = {"cupillar_opt1": {"description": "from KiCad", "layers": CUPILLAR},
              "sbump_sac305": {"layers": [{"name": "SolderBall", "material": "SAC305", "height": 80.0}]}}
    a = Assembly()
    a.open(kicad(tmp_path, connection_stacks=stacks))
    assert a.to_document()["connection_stacks"] == stacks
    assert not [p for p in a.check() if "bumps cupillar_opt1" in p.text]


def test_other_bump_heights_in_the_file(tmp_path):
    """A hint, and the fix takes the file's heights"""
    layers = [dict(CUPILLAR[0], height=31.5), CUPILLAR[1]]
    a = Assembly()
    a.open(kicad(tmp_path, connection_stacks={"cupillar_opt1": {"layers": layers}}))
    hints = [p for p in a.check() if p.fix == "bump_heights"]
    assert len(hints) == 1 and not hints[0].error and hints[0].part == "U2" and hints[0].value == "cupillar_opt1"
    assert "CuPillar 31.5 µm" in hints[0].text and "CuPillar 28 µm" in hints[0].text
    assert hints[0].fix_label() == "Use the file's heights"

    a.use_file_bump_heights("cupillar_opt1")
    assert a.bump_heights == {"cupillar_opt1": [31.5, 16.0]}
    assert not [p for p in a.check() if "bumps cupillar_opt1" in p.text]

    # heights changed in the window: the hint again; the fix goes back to the file's, which are the bump file's
    a.open(kicad(tmp_path, connection_stacks={"cupillar_opt1": {"layers": CUPILLAR}}))
    a.bump_heights["cupillar_opt1"] = [30.0, 16.0]
    assert [p.fix for p in a.check() if "bumps cupillar_opt1" in p.text] == ["bump_heights"]
    a.use_file_bump_heights("cupillar_opt1")
    assert a.bump_heights == {}


def test_other_bump_layers_in_the_file(tmp_path):
    """Other layers than the bump file: a hint without a fix"""
    a = Assembly()
    a.open(kicad(tmp_path, connection_stacks={"cupillar_opt1": {"layers": CUPILLAR[:1]}}))
    hints = [p for p in a.check() if "bumps cupillar_opt1" in p.text]
    assert len(hints) == 1 and "other layers" in hints[0].text and hints[0].fix == "" and not hints[0].fix_label()


def test_other_components_stay(tmp_path):
    board = {"id": "pcb", "type": "substrate", "technology": "fr4"}
    a = Assembly()
    a.open(kicad(tmp_path, components=KICAD["components"] + [board]))
    a.remove_die("U1")
    ids = [c["id"] for c in a.to_document()["components"]]
    assert ids == ["ip", "U2", "pcb"] and a.changed()


def test_rename():
    a = make(True, True)
    a.rename("die2", "filter")
    assert a.part("filter") is a.dies[1] and a.build().info["filter"]["bumps"][0]["name"] == "filter_CuPillar"
    for name, message in (("die1", "already"), ("my die", "letters"), ("2nd", "letters")):
        with pytest.raises(AssemblyError, match=message):
            a.rename("filter", name)
    a.rename("filter", " ")                 # nothing typed
    assert a.dies[1].id == "filter"


@pytest.mark.parametrize("content, message", [
    ({"components": KICAD["components"][1:]}, "exactly one interposer"),
    ({"components": KICAD["components"][:1] * 2}, "exactly one interposer"),
    ({"components": KICAD["components"][:2] * 1 + KICAD["components"][1:2]}, "same name"),
    ({"components": [KICAD["components"][0], {**KICAD["components"][1], "orientation": "face_down"}]}, "face_down"),
    ({"assembly": {}}, "cannot be read"),
])
def test_bad_chiplet_files(tmp_path, content, message):
    a = make(True)
    with pytest.raises(AssemblyError, match=message):
        a.open(kicad(tmp_path, **content))
    assert a.build().ok()           # still the old one
    with pytest.raises(AssemblyError, match="cannot be read"):
        a.open(os.path.join(str(tmp_path), "nowhere.chiplet"))


def test_snapshot():
    a = make(True)
    before = a.snapshot()
    a.add_die()
    a.dies[0].variables["total_thickness"] = 1.0
    a.restore(before)
    assert len(a.dies) == 1 and not a.dies[0].variables


# ---------- the pictures ----------

def boxes(scene, part=None, net=None):
    return [s for s in scene.shapes if s.kind == "box" and part in (None, s.part) and net in (None, s.net)]


def touch(a, b):
    return a.x <= b.x + b.w + 0.01 and b.x <= a.x + a.w + 0.01 and a.y <= b.y + b.h + 0.01 and b.y <= a.y + a.h + 0.01


def test_flipping_turns_the_die_over():
    def silicon_and_metal(flipped):
        a = make(flipped)
        shapes = boxes(sketch.assembly_scene(a, a.build()), "die1")
        return (next(s.y for s in shapes if s.fill == sketch.SILICON),
                min(s.y for s in shapes if s.fill == sketch.METAL))

    silicon, metal = silicon_and_metal(True)
    assert silicon < metal             # y goes down
    silicon, metal = silicon_and_metal(False)
    assert silicon > metal


@pytest.mark.parametrize("count", [1, 2, 4])
def test_signal_path_is_unbroken(count):
    """From the line on the left, through all bumps and dies, to the line on the right."""
    a = make(*[True] * count)
    path = boxes(sketch.assembly_scene(a, a.build()), net="signal")
    reached, todo = [], [min(path, key=lambda s: s.x)]
    while todo:
        shape = todo.pop()
        reached.append(shape)
        todo += [s for s in path if s not in reached and s not in todo and touch(shape, s)]
    assert len(reached) == len(path)
    assert {s.part for s in path} == {"interposer"} | {d.id for d in a.dies}
    assert max(path, key=lambda s: s.x + s.w).part == "interposer"


def test_picture_has_the_names_of_the_combined_stackup():
    a = make(True, True)
    scene = sketch.assembly_scene(a, a.build())
    tips = "\n".join(s.tip for s in scene.shapes)
    assert "TopMetal2_3\nGDS layer 2134" in tips and "die1_SnAgCap\nGDS layer 501/35\n16 µm high" in tips
    assert set(scene.parts) == {"interposer", "die1", "die2"} and scene.add_button
    texts = [s.text for s in sketch.connection_scene(a, a.dies[1], a.build()).shapes]
    assert "TopMetal2_3" in texts and "GDS layer 2134" in texts and "44 µm" in texts
    # not known before all parts have a stackup
    texts = [s.text for s in sketch.connection_scene(a, a.dies[1], None).shapes]
    assert "GDS layer 134 in its own layout" in texts


def test_pictures_in_every_state():
    a = Assembly()
    for _ in range(2):
        assert sketch.assembly_scene(a).to_svg().startswith("<svg")
        a.add_die()
    assert sketch.connection_scene(a, a.dies[0]) is None
    for a in (make(False), make(True, False, True)):
        for die in a.dies:
            svg = sketch.connection_scene(a, die, a.build()).to_svg()
            assert die.id in svg
        assert "Bond wires" in sketch.assembly_scene(a, a.build()).to_svg()


def test_connection_chain():
    names = lambda chain: [m.name for m in chain]
    assert names(sketch.connection_chain(read_stack(DIE, flipped=True), "bottom")) == \
        ["TopMetal2", "TopVia2", "TopMetal1", "TopVia1", "Metal5"]         # not the MIM and its via
    assert names(sketch.connection_chain(read_stack(INTERPOSER), "top", 2)) == ["TopMetal2", "TopVia2", "TopMetal1"]


def test_titles_name_the_technology(tmp_path):
    """The picture shows each part's technology after its name, not bold; a part without one has nothing after it"""
    a = Assembly()
    a.open(kicad(tmp_path))
    titles = {s.text: s.after for s in sketch.assembly_scene(a).shapes if s.kind == "text" and s.bold}
    assert titles == {"ip": "  intm4tm2", "U2": "  sg13g2", "U1": "  sg13g2"}
    svg = sketch.assembly_scene(a).to_svg()
    assert '>U1<tspan font-weight="normal" fill="' in svg and ">  sg13g2</tspan></text>" in svg
    assert {s.text: s.after for s in sketch.assembly_scene(Assembly()).shapes if s.bold} == {"interposer": ""}
