"""Tests of the layout of an assembly (chiplet_xml_composer.layout)."""

import copy
import os
from collections import Counter
from xml.etree import ElementTree

import gdstk
import numpy as np
import pytest

from chiplet_xml_composer import layout
from chiplet_xml_composer.assembly import Assembly, AssemblyError, save_stackup
from gds2palace import stackup_reader
from test_assembly import KICAD, kicad, read
from test_composer import DIE, INTERPOSER

PADS = [(-60, -100), (-60, 100), (60, 100)]        # of the die, in its own layout: not symmetric
CORNER = np.array([1000.0, -2000.0])               # of the interposer's layout
# where the dies are in the file, and where their pads are then. U1: a flip chip. U2: one that is turned by
# 90 degrees, and whose place is that of its middle, (10, 20) in its own layout.
PLACES = {"U1": dict(anchor="gds_origin", position={"x": 300.0, "y": 300.0, "z": 0.0}),
          "U2": dict(anchor="bbox_center", position={"x": 700.0, "y": 300.0, "z": 0.0}, rotation={"z": 90.0})}
WHERE = {"U1": lambda x, y: (300 - x, 300 + y),
         "U2": lambda x, y: (700 - (y - 20), 300 - (x - 10))}


def box(x, y, size, layer, datatype=0):
    return gdstk.rectangle((x - size / 2, y - size / 2), (x + size / 2, y + size / 2), layer=layer, datatype=datatype)


def die_gds(path):
    library = gdstk.Library()
    pad = library.new_cell("pad")
    pad.add(box(0, 0, 60, 134), box(0, 0, 60, 126), box(0, 0, 60, 41))
    pad.add(*[box(x, y, 0.9, 133) for x in (-2, 0, 2) for y in (-2, 0, 2)])
    die = library.new_cell("DIE")
    die.add(gdstk.rectangle((-90, -130), (110, 170), layer=39, datatype=4))
    die.add(*[gdstk.Reference(pad, p) for p in PADS])
    die.add(box(0, 0, 10, 134, 22), gdstk.FlexPath([(-60, -100), (-60, 100)], 4, layer=134))
    die.add(gdstk.Label("text", (0, 0), layer=134))
    other = library.new_cell("OTHER")
    other.add(box(0, 0, 5, 134))
    library.write_gds(path)


def interposer_gds(path, shift=0.0, extra=()):
    library = gdstk.Library()
    cell = library.new_cell("INTERPOSER")
    cell.add(gdstk.rectangle(CORNER, CORNER + (1000, 600), layer=235))
    for where in WHERE.values():
        for i, pad in enumerate(PADS):
            x, y = CORNER + where(*pad)
            cell.add(box(x, y, 60, 134), box(x, y, 35, 9, 35))
            x += shift if i == 0 else 0
            cell.add(*[gdstk.ellipse((x, y), 22, tolerance=1e-3, layer=n, datatype=35) for n in (500, 501)])
    cell.add(*extra)
    library.write_gds(path)


def files(tmp_path, places=PLACES, **options):
    """The files of an assembly from KiCad. Returns the path of the .chiplet file."""
    os.makedirs(os.path.join(str(tmp_path), "gds"), exist_ok=True)
    interposer_gds(os.path.join(str(tmp_path), "gds", "ip.gds"), **options)
    die_gds(os.path.join(str(tmp_path), "gds", "die.gds"))
    components = copy.deepcopy(KICAD["components"])
    for comp in components:
        comp.pop("dimensions", None)
        if comp["type"] == "die":
            comp.update(copy.deepcopy(places.get(comp["id"], {})), layout="gds/die.gds", top_cell="DIE")
            if comp["id"] not in places:
                comp.pop("position")
        else:
            comp["layout"] = "gds/ip.gds"
    return kicad(tmp_path, components=components)


def stackups(a):
    a.set_stackup(a.interposer, INTERPOSER)
    a.set_stackup(a.dies[0], DIE)
    return a


def opened(tmp_path, **options):
    a = Assembly()
    a.open(files(tmp_path, **options))
    return stackups(a)


def shapes(path):
    """The only top cell, and (layer, datatype) -> shapes"""
    (top,) = gdstk.read_gds(path).top_level()
    found = {}
    for p in top.get_polygons():
        found.setdefault((p.layer, p.datatype), []).append(p)
    return top, found


def centers(polygons):
    return sorted(tuple(np.round((np.array(p.bounding_box()[0]) + p.bounding_box()[1]) / 2, 3)) for p in polygons)


# ---------- from above ----------

def test_view(tmp_path):
    v = layout.view(opened(tmp_path))
    assert not v.notes and not v.missing and v.complete
    assert [(p.id, p.kind, p.metal) for p in v.parts] == [
        ("ip", "interposer", "TopMetal2"), ("U2", "die", "TopMetal2"), ("U1", "die", "TopMetal2")]
    assert Counter(b.die for b in v.bumps) == {"U1": 3, "U2": 3} and not any(b.problem for b in v.bumps)
    parts = {p.id: p for p in v.parts}
    assert np.allclose(parts["ip"].outline.min(axis=0), CORNER)
    assert np.allclose(parts["ip"].outline.max(axis=0), CORNER + (1000, 600))
    # 200 x 300, around (10, 20) of the die. U2 lies on its side.
    for name, low, high in (("U1", (190, 170), (390, 470)), ("U2", (550, 200), (850, 400))):
        assert np.allclose(parts[name].outline.min(axis=0), CORNER + low)
        assert np.allclose(parts[name].outline.max(axis=0), CORNER + high)
        assert len(parts[name].polygons) == 4            # three pads and a line, no fill, no inner metal


def test_bumps_without_a_connection(tmp_path):
    v = layout.view(opened(tmp_path, shift=-40))
    assert v.complete and sorted(v.notes) == [
        "1 bump of U1 misses the metal TopMetal2 of U1.", "1 bump of U1 misses the metal TopMetal2 of ip.",
        "1 bump of U2 misses the metal TopMetal2 of ip."]           # on U2, it is still on the line
    assert sum(bool(b.problem) for b in v.bumps) == 2

    extra = gdstk.ellipse(CORNER + (480, 50), 22, layer=500, datatype=35)
    v = layout.view(opened(tmp_path, extra=[extra]))
    assert v.notes == ["1 bump on GDS layer 500/35 is under no die that uses this bump type."]

    a = opened(tmp_path)
    a._bumps = copy.deepcopy(a._bumps)
    a._bumps["layer_registry"]["CuPillar"]["gds_layer"] = 510
    assert "U1 has no bumps on GDS layer 510/35 of the interposer layout." in layout.view(a).notes


def test_bumps_on_datatype_0(tmp_path):
    """Bumps drawn on datatype 0 instead of the bump file's 35: the view finds them as the save takes them"""
    a = opened(tmp_path)
    path = os.path.join(str(tmp_path), "gds", "ip.gds")
    library = gdstk.read_gds(path)
    for p in library.top_level()[0].polygons:
        if p.layer in (500, 501):
            p.datatype = 0
    library.write_gds(path)
    v = layout.view(a)
    assert not v.notes and Counter(b.die for b in v.bumps) == {"U1": 3, "U2": 3}
    saved = os.path.join(str(tmp_path), "asm.gds")
    layout.save_layout(a, a.build(), saved, simplify=False)
    assert len([p for p in gdstk.read_gds(saved).top_level()[0].get_polygons() if p.layer == 500]) == 12


def test_dies_at_the_wrong_place(tmp_path):
    a = opened(tmp_path)
    a.part("U2").position = (450.0, 300.0)
    assert "U2 and U1 overlap." in layout.view(a).notes
    a.part("U2").position = (900.0, 300.0)
    assert "U2 reaches over the edge of the interposer." in layout.view(a).notes


def test_something_is_missing(tmp_path):
    a = opened(tmp_path, places={"U1": PLACES["U1"]})
    v = layout.view(a)
    assert not v.complete and [p.id for p in v.parts] == ["ip", "U1"]
    assert v.notes[0].startswith("U2 has no place")
    with pytest.raises(AssemblyError, match="U2 has no place"):
        layout.save_layout(a, a.build(), os.path.join(str(tmp_path), "out.gds"))
    assert layout.has_places(a)
    a.remove_die("U1")
    assert not layout.has_places(a)

    a = opened(tmp_path)
    a.part("U1").layout = os.path.join(str(tmp_path), "gone.gds")
    v = layout.view(a)
    assert v.missing == ["U1"] and v.notes == ["The layout file gone.gds of U1 was not found."] and len(v.parts) == 2
    a.part("U1").layout = DIE                  # no GDS file
    assert layout.view(a).missing == ["U1"]
    a.interposer.layout = ""
    assert not layout.view(a).parts

    a = opened(tmp_path)
    a.add_die()
    assert a.dies[-1].position is None and not layout.view(a).complete


# ---------- the layout for the simulation ----------

def test_save_everything(tmp_path):
    a = opened(tmp_path)
    out = os.path.join(str(tmp_path), "out.gds")
    layout.save_layout(a, a.build(), out, simplify=False)
    top, found = shapes(out)
    u1, u2 = (1000, 2000) if a.dies[0].id == "U1" else (2000, 1000)
    assert top.name == "ASSEMBLY"
    # U1 and U2 have their own layers. Nothing else: no fill, no layer that is in no stackup, no text.
    assert set(found) == {(39, 0), (134, 0), (500, 0), (501, 0), (900, 0), (901, 0)} | {
        (n + u, 0) for n in (39, 126, 133, 134) for u in (u1, u2)}
    assert not gdstk.read_gds(out).top_level()[0].get_labels()
    for u, name in ((u1, "U1"), (u2, "U2")):
        expected = sorted(tuple(np.round(CORNER + WHERE[name](*pad), 3)) for pad in PADS)
        assert centers(found[126 + u, 0]) == expected
        assert len(found[133 + u, 0]) == 27 and len(found[134 + u, 0]) == 4
        (outline,), (underfill,) = found[39 + u, 0], found[900 if a.dies[0].id == name else 901, 0]
        assert np.allclose(outline.bounding_box(), underfill.bounding_box())
    assert len(found[500, 0]) == 12                       # as drawn: gdstk stores each circle as two halves


def test_save_an_area(tmp_path):
    a = opened(tmp_path)
    out = os.path.join(str(tmp_path), "out.gds")
    # one pad of U1 is inside, (360, 200), and one of U2 is cut
    area = tuple(np.concatenate([CORNER + (300, 120), CORNER + (620, 420)]))
    layout.save_layout(a, a.build(), out, area, simplify=False)
    top, found = shapes(out)
    u1 = 1000 if a.dies[0].id == "U1" else 2000
    assert not top.references
    (region,) = found[800, 0]
    assert np.allclose(region.bounding_box(), np.reshape(area, (2, 2)))
    low, high = np.array(top.bounding_box())
    assert np.allclose(low, np.array(area[:2]) - layout.MARGIN) and np.allclose(high, np.array(area[2:]) + layout.MARGIN)
    assert tuple(CORNER + (360, 200)) in centers(found[126 + u1, 0])
    (outline,) = found[39 + u1, 0]
    assert np.allclose(outline.bounding_box()[0], CORNER + (280, 170))      # cut on the left, whole at the bottom


def test_stackup_of_an_area(tmp_path):
    """Only the dies that are in the layout: gds2palace makes a dielectric without its outline as large as the model"""
    a = opened(tmp_path)
    result = a.build()
    out = os.path.join(str(tmp_path), "out.gds")
    layout.save_layout(a, result, out, simplify=False)
    with open(layout.stackup_path(out), "rb") as f:
        whole = f.read()
    save_stackup(result, os.path.join(str(tmp_path), "all.xml"))
    assert whole.replace(b"\r\n", b"\n") == read(os.path.join(str(tmp_path), "all.xml"))

    area = tuple(np.concatenate([CORNER + (300, 120), CORNER + (420, 420)]))          # U1 alone
    layout.save_layout(a, result, out, area, simplify=False)
    _, found = shapes(out)
    _, dielectrics, metals = stackup_reader.read_substrate(layout.stackup_path(out))
    full = result
    mine = full.info["U1"]
    number = {m.name: m.layernum for m in full.metals.metals}
    assert {d.name for d in dielectrics.dielectrics} == {d["name"] for p in ("ip", "U1") for d in full.info[p]["dielectrics"]} | {"U1_bondline"}
    assert {m.name: m.layernum for m in metals.metals} == {
        n["name"]: number[n["name"]] for p in ("ip", "U1") for n in full.info[p]["layers"]} | {
        b["name"]: number[b["name"]] for b in mine["bumps"]}
    z = {d.name: (d.zmin, d.zmax) for d in full.dielectrics.dielectrics}
    assert all(np.allclose(z[d.name], (d.zmin, d.zmax)) for d in dielectrics.dielectrics)
    # every dielectric has its outline in the layout
    assert {int(d.gdsboundary) for d in dielectrics.dielectrics} <= {layer for layer, _ in found}

    area = tuple(np.concatenate([CORNER + (10, 10), CORNER + (60, 60)]))              # no die
    layout.save_layout(a, result, out, area, simplify=False)
    assert len(stackup_reader.read_substrate(layout.stackup_path(out))[1].dielectrics) == len(full.info["ip"]["dielectrics"])
    with pytest.raises(AssemblyError, match="beside"):
        layout.save_layout(a, result, out, (0, 0, 10, 10))


def test_simplify(tmp_path):
    a = opened(tmp_path)
    out = os.path.join(str(tmp_path), "out.gds")
    layout.save_layout(a, a.build(), out, simplify=True)
    _, found = shapes(out)
    assert all(len(p.points) == 8 for p in found[500, 0] + found[501, 0]) and len(found[500, 0]) == 6
    for u in (1000, 2000):
        assert len(found[133 + u, 0]) == 3                # one via per pad
        assert len(found[39 + u, 0]) == 1
    assert (900, 0) in found and (39, 0) in found


def test_layer_names_for_klayout(tmp_path):
    a = opened(tmp_path)
    out = os.path.join(str(tmp_path), "out.gds")
    layout.save_layout(a, a.build(), out, (1000, -2000, 2000, -1400), simplify=False)
    _, found = shapes(out)
    entries = {tuple(int(n) for n in e.findtext("source").split("@")[0].split("/")): e
               for e in ElementTree.parse(layout.layers_path(out)).iter("group-members")}
    assert set(entries) == set(found)                        # every layer has a name
    with open(layout.layers_path(out), "rb") as f:           # klayout_em_export looks for this, and loads the file
        assert b"made by chiplet_xml_composer" in f.read(1000)
    names = {key: e.findtext("name") for key, e in entries.items()}
    shown = {names[key] for key, e in entries.items() if e.findtext("visible") == "true"}
    metals = stackup_reader.read_substrate(layout.stackup_path(out))[2].metals
    tops = {int(m.layernum): m.name for m in metals}
    assert names[134, 0] == "TopMetal2  (ip)" and names[1134, 0] == tops[1134] + "  (U2)"
    assert shown == {names[key, 0] for key in (134, 1134, 2134, 500, 800)}


def test_example_from_kicad():
    """examples/04_from_kicad: IHP's files, and what we made from them"""
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(INTERPOSER))), "examples", "04_from_kicad")
    a = Assembly()
    a.open(os.path.join(folder, "two_die_interposer", "outputs", "two_die_interposer.chiplet"))
    stackups(a)                                       # the bump types are those of the window
    for part in a.parts:
        a.use_thickness(part)
    result = a.build()
    assert result.ok() and not result.problems
    text = ElementTree.tostring(layout.stackup_for(result, {"interposer", "U1"}).getroot(), encoding="unicode")
    with open(os.path.join(folder, "finished", "assembly.xml"), encoding="utf-8") as f:
        shipped = f.read()
    assert ElementTree.canonicalize(text) == ElementTree.canonicalize(shipped), "run tools/make_example_04.py"
    v = layout.view(a)
    if os.path.isfile(a.dies[0].layout):             # it is not in the repository
        assert v.complete and not v.notes and len(v.bumps) == 116
    else:
        assert v.missing == ["U2", "U1"]


def test_files_of_a_chip_are_never_replaced(tmp_path):
    a = opened(tmp_path)
    with pytest.raises(AssemblyError, match="die.gds is a file of U"):
        layout.save_layout(a, a.build(), a.dies[0].layout)
    a.interposer.stackup = os.path.join(str(tmp_path), "stack.xml")
    with open(INTERPOSER, "rb") as f, open(a.interposer.stackup, "wb") as g:
        g.write(f.read())
    with pytest.raises(AssemblyError, match="stack.xml is a file of ip"):
        layout.save_layout(a, a.build(), os.path.join(str(tmp_path), "stack.gds"))


# ---------- files ----------

def test_files_remember_the_layout(tmp_path):
    a = opened(tmp_path)
    a.layout_area = (1.0, 2.0, 3.0, 4.0)
    a.part("U1").layout = os.path.join(str(tmp_path), "other.gds")
    a.save()
    b = Assembly()
    b.open(a.path)
    assert b.layout_area == (1.0, 2.0, 3.0, 4.0)
    assert b.part("U1").layout == a.part("U1").layout and b.part("U2").layout == a.part("U2").layout

    folder = os.path.join(str(tmp_path), "elsewhere")      # the same files, seen from there
    os.mkdir(folder)
    a.save(os.path.join(folder, "copy.chiplet"))
    c = Assembly()
    c.open(a.path)
    assert [os.path.normcase(p.layout) for p in c.parts] == [os.path.normcase(p.layout) for p in b.parts]
    assert c.part("U2").position == (700.0, 300.0) and c.part("U2").rotation == 90


def test_layout_in_a_folder_named_by_a_variable(tmp_path, monkeypatch):
    path = files(tmp_path)
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("gds/die.gds", "${CHIPS}/die.gds")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    monkeypatch.setenv("CHIPS", os.path.join(str(tmp_path), "gds"))
    a = Assembly()
    a.open(path)
    assert layout.view(stackups(a)).complete
