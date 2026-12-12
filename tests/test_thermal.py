"""Tests of the heat sources of the dies in an assembly (chiplet_xml_composer.thermal, layout.save_layout(thermal=True)).

A die's thermal export is made here as klayout_em_export writes it (format 1): the die's layout flat, with a heat
source marker per device, its thermal map and its .tsimcfg. The assembly is that of test_layout.py: U1 a flip chip,
U2 turned by 90 degrees, both with the same die layout. The end-to-end check with a real export of the plug-in is
done by hand (see doc/HOW_IT_WORKS.md).
"""

import hashlib
import json
import os
import shutil
import time

import gdstk
import numpy as np
import pytest

from chiplet_xml_composer import layout, thermal
from chiplet_xml_composer.assembly import AssemblyError
from test_composer import DIE
from test_layout import CORNER, WHERE, opened, shapes

DEVICES = {"npn13G2@-60000,-100000": (202, (-70, -110, -50, -90), "Q1"),
           "npn13G2@60000,100000": (203, (50, 90, 70, 110), "Q2")}
POWER = 2e-3


def export(tmp_path, name="die_thermal", devices=DEVICES, region=None, power=POWER, stackup=DIE, layout_file=None,
           source=True, sha256=False, relative=False):
    """A thermal export of the die (gds/die.gds of test_layout.files): GDS, map and .tsimcfg; returns the map's path.
    region: x1, y1, x2, y2 of an exported region of the die, else the whole cell. sha256: the map's source has the
    layout's hash (klayout_em_export 0.9.0). relative: the paths in the map's source and the .tsimcfg are relative."""
    folder = os.path.join(str(tmp_path), "exports")
    os.makedirs(folder, exist_ok=True)
    layout_file = layout_file or os.path.join(str(tmp_path), "gds", "die.gds")
    die = next(c for c in gdstk.read_gds(layout_file).cells if c.name == "DIE")
    cell = gdstk.Cell("DIE")
    for p in die.get_polygons():
        cell.add(p)
    for p in die.get_paths():
        cell.add(*p.to_polygons())
    if region:
        window = gdstk.rectangle(region[:2], region[2:])
        kept = gdstk.Cell("DIE")
        for p in cell.polygons:
            kept.add(*gdstk.boolean(p, window, "and", layer=p.layer, datatype=p.datatype))
        cell = kept
    rows, sources = [], []
    for device, (layer, rect, instance) in devices.items():
        cell.add(gdstk.rectangle(rect[:2], rect[2:], layer=layer))                    # the heat source marker
        cell.add(gdstk.rectangle(rect[:2], rect[2:], layer=1))                        # Activ under it
        cell.add(gdstk.rectangle(rect[:2], rect[2:], layer=1, datatype=20))           # Activ.mask
        sources.append({"layer": layer, "device": device, "pcell": "npn13G2",
                        "params": {"model": "npn13G2", "Nx": "4"}, "bbox_um": list(rect), "area_um2": 0.68,
                        "polygons": 4, "heat_area_from": "shapes", "target_layer": "HEAT_TRANSISTOR",
                        "unheated_poly_um2": 0.0, "emitter_contact_um2": 0.2, "emitter_contact_layer": "Cont",
                        "from_pdk": True, "cut_by_region": False, "instance": instance, "lvs_name": instance[1:],
                        "footprint": {"rect_um": list(rect), "target_layer": "Activ", "from": "shape"}})
        rows.append({"source_layernum": layer, "target_layername": "HEAT_TRANSISTOR", "type": "source",
                     "power": power})
    box = cell.bounding_box()
    cell.add(gdstk.rectangle(*box, layer=201))
    rows.append({"source_layernum": 201, "target_layername": "BACKSIDEGND", "type": "constanttemp", "temp": 298.0})
    gds = os.path.join(folder, name + ".gds")
    library = gdstk.Library(unit=1e-6, precision=1e-9)
    library.add(cell)
    library.write_gds(gds)
    thermal_map = {"note": "test", "format": 1, "technology": "ihp_sg13", "gds": name + ".gds", "cellname": "DIE",
                   "target_layer": "HEAT_TRANSISTOR", "outline_layer": 201, "lvsdb": None, "user_markers": [],
                   "sources": sources}
    if source:
        thermal_map["source"] = {"layout": os.path.abspath(layout_file).replace("\\", "/"), "cell": "DIE",
                                 "size_bytes": os.path.getsize(layout_file),
                                 "modified": round(os.path.getmtime(layout_file), 3), "region_um": region,
                                 "plugin_version": "0.9.0"}
        if sha256:
            with open(layout_file, "rb") as f:
                thermal_map["source"]["sha256"] = hashlib.sha256(f.read()).hexdigest()
        if relative:
            thermal_map["source"]["layout"] = os.path.relpath(layout_file, folder)
    path = os.path.join(folder, name + "_thermalmap.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(thermal_map, f)
    if relative:            # the stackup next to the export: a relative path, also when tmp_path is on another drive
        shutil.copy(stackup, folder)
    with open(os.path.join(folder, name + ".tsimcfg"), "w", encoding="utf-8") as f:
        json.dump({"application": "setupThermal", "data_format": "1.0",
                   "saved_values": {"unit": 1e-6, "GdsFile": gds, "cellname": "DIE",
                                    "SubstrateFile": os.path.basename(stackup) if relative else stackup,
                                    "purpose": [0, 20]}, "thermal": rows}, f)
    return path


def material_file(tmp_path):
    """A material file with a thermal conductivity for the bump materials of test_layout's dies. Test values, no
    physical data."""
    from chiplet_xml_composer.assembly import Assembly
    shipped = Assembly().materials()
    names = ("Cu", "SnAg", "Underfill")
    data = {"materials": {name: dict(shipped[name], thermal_conductivity=float(n + 1)) for n, name in enumerate(names)}}
    path = os.path.join(str(tmp_path), "materials_thermal.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return path


def assembly(tmp_path, **options):
    a = opened(tmp_path)
    a.load_material_file(material_file(tmp_path))
    path = export(tmp_path, **options)
    for die in a.dies:
        die.thermal_export = path
    return a


def save(a, tmp_path, name="assembly.gds", **options):
    out = os.path.join(str(tmp_path), name)
    report = layout.save_layout(a, a.build(), out, thermal=True, simplify=False, **options)
    tsimcfg, map_path = layout.thermal_files(out)
    with open(tsimcfg, encoding="utf-8") as f, open(map_path, encoding="utf-8") as g:
        return out, report, json.load(f), json.load(g)


def placed_rect(name, rect):
    corners = np.array([CORNER + WHERE[name](x, y) for x in rect[::2] for y in rect[1::2]])
    return [round(float(v), 4) for v in np.concatenate([corners.min(axis=0), corners.max(axis=0)])]


def names(a, part_id):
    return thermal.layer_names(a.build().info[part_id])


# ---------- one save ----------

def test_two_dies_from_one_export(tmp_path):
    a = assembly(tmp_path)
    out, report, tsimcfg, merged = save(a, tmp_path)
    assert report["sources"] == {"U1": 2, "U2": 2} and report["without"] == [] and len(report["new"]) == 4
    assert merged["format"] == 2 and merged["gds"] == "assembly.gds" and merged["cellname"] == "ASSEMBLY"
    by = {(s["part"], s["instance"]): s for s in merged["sources"]}
    assert set(by) == {("U1", "U1.Q1"), ("U1", "U1.Q2"), ("U2", "U2.Q1"), ("U2", "U2.Q2")}
    offsets = {part: info["marker_offset"] for part, info in merged["parts"].items()}
    assert len(set(offsets.values())) == 2 and all(o % 1000 == 0 and o >= 3000 for o in offsets.values())
    # each export's path relative to the merged map, so the folder can move (the example in git)
    for info in merged["parts"].values():
        assert not os.path.isabs(info["thermal_export"])
        assert os.path.isfile(os.path.join(os.path.dirname(out), info["thermal_export"]))
    top, found = shapes(out)
    for (part, instance), s in by.items():
        layer, rect, _ = DEVICES[s["device"][3:]]
        assert s["layer"] == offsets[part] + layer
        # placed as the die's layout: U1 flipped, U2 turned
        assert s["bbox_um"] == placed_rect(part, rect) == s["footprint"]["rect_um"]
        (marker,) = found[s["layer"], 0]
        assert np.allclose(np.array(marker.bounding_box()).ravel(), s["bbox_um"])
        own = names(a, part)
        assert s["target_layer"] == own["HEAT_TRANSISTOR"] and s["footprint"]["target_layer"] == own["Activ"]
        assert s["emitter_contact_layer"] == own["Cont"]
    # the dies' layers on their numbers in the combined stackup, Activ.mask on datatype 20 too; no die outline marker
    info = a.build().info
    for part in ("U1", "U2"):
        activ = next(l["gds"] for l in info[part]["layers"] if l["source"] == "Activ")
        assert len(found[activ, 0]) == 2 and len(found[activ, 20]) == 2
    assert not any(layer == 201 for layer, _ in found)
    # the .tsimcfg: one row per source with the export's power, a placeholder boundary on the assembly's outline
    assert tsimcfg["application"] == "setupThermal" and tsimcfg["saved_values"]["purpose"] == [0, 20]
    assert tsimcfg["saved_values"]["cellname"] == "ASSEMBLY"
    rows = [r for r in tsimcfg["thermal"] if r["type"] == "source"]
    assert sorted(r["source_layernum"] for r in rows) == sorted(s["layer"] for s in by.values())
    assert all(r["power"] == POWER for r in rows)
    (boundary,) = [r for r in tsimcfg["thermal"] if r["type"] == "constanttemp"]
    assert boundary["source_layernum"] == merged["outline_layer"] and boundary["target_layername"] == ""
    assert (merged["outline_layer"], 0) in found
    assert any("boundary" in note for note in report["notes"])                 # the dies' boundaries not carried
    # the heat sources in the layer names, hidden
    lyp = open(layout.layers_path(out), encoding="utf-8").read()
    assert "heat sources (U1)" in lyp and "U1.Q1" in lyp


def test_a_save_without_thermal_is_as_before(tmp_path):
    a = assembly(tmp_path)
    out = os.path.join(str(tmp_path), "em.gds")
    assert layout.save_layout(a, a.build(), out, simplify=False) is None
    _, found = shapes(out)
    assert not any(layer > 2999 for layer, _ in found) and (1, 20) not in found
    assert not any(os.path.exists(f) for f in layout.thermal_files(out))


def test_a_die_without_export(tmp_path):
    a = assembly(tmp_path)
    a.part("U2").thermal_export = ""
    _, report, tsimcfg, merged = save(a, tmp_path)
    assert report["sources"] == {"U1": 2} and report["without"] == ["U2"]
    assert {s["part"] for s in merged["sources"]} == {"U1"}


def test_a_region_export_is_placed_by_the_layout(tmp_path):
    """The export of a region has another bounding box than the layout: the place comes from the layout."""
    a = assembly(tmp_path, region=[-90, -130, 0, 0], devices={"npn13G2@-60000,-100000": DEVICES[
        "npn13G2@-60000,-100000"]})
    _, report, _, merged = save(a, tmp_path)
    for s in merged["sources"]:
        assert s["bbox_um"] == placed_rect(s["part"], DEVICES["npn13G2@-60000,-100000"][1])
    assert any("region of the die" in note for note in report["notes"])
    # the region leaves two of the three pads out: their bumps land on no metal of the export
    assert any(note.startswith("In the thermal export: 2 bumps of") and "the metal TopMetal2" in note for note in report["notes"])


def test_simplify_leaves_the_dies_alone(tmp_path):
    a = assembly(tmp_path)
    plain, *_ = save(a, tmp_path, "plain.gds")
    out = os.path.join(str(tmp_path), "simple.gds")
    layout.save_layout(a, a.build(), out, thermal=True, simplify=True)
    _, before = shapes(plain)
    _, after = shapes(out)
    ip = {l["gds"] for l in a.build().info[a.interposer.id]["layers"]}
    bumps = {b["gds"] for info in a.build().info.values() for b in info["bumps"]}
    for key in before:
        if key[0] not in ip | bumps:
            assert sorted(np.round(p.area(), 6) for p in before[key]) == sorted(
                np.round(p.area(), 6) for p in after[key]), key


# ---------- checks of the export ----------

def test_a_stale_export_is_refused(tmp_path):
    a = assembly(tmp_path)
    die = os.path.join(str(tmp_path), "gds", "die.gds")
    later = time.time() + 60
    os.utime(die, (later, later))
    with pytest.raises(AssemblyError, match="changed after its thermal export"):
        save(a, tmp_path)


def test_the_hash_tells_a_copy_from_a_change(tmp_path):
    # a git checkout or a copy gives the layout a new time: with the layout's hash in the map, that is no change
    a = assembly(tmp_path, sha256=True, relative=True)
    die = os.path.join(str(tmp_path), "gds", "die.gds")
    later = time.time() + 60
    os.utime(die, (later, later))
    _, report, _, _ = save(a, tmp_path)
    assert report["sources"] == {"U1": 2, "U2": 2}
    assert not any("cannot be checked" in note or "stackup" in note for note in report["notes"])
    with open(die, "ab") as f:
        f.write(b"\0" * 2048)
    with pytest.raises(AssemblyError, match="not an export of the die's layout die.gds as it is now"):
        save(a, tmp_path)


def test_an_export_of_another_layout_or_stackup_is_refused(tmp_path):
    a = assembly(tmp_path)
    other = os.path.join(str(tmp_path), "gds", "other.gds")
    with open(os.path.join(str(tmp_path), "gds", "die.gds"), "rb") as f, open(other, "wb") as g:
        g.write(f.read())
    a.part("U1").thermal_export = export(tmp_path, "other_thermal", layout_file=other)
    with pytest.raises(AssemblyError, match="not of the die's layout"):
        save(a, tmp_path)

    a = assembly(tmp_path)
    changed = os.path.join(str(tmp_path), "changed.xml")
    with open(DIE, encoding="utf-8") as f, open(changed, "w", encoding="utf-8") as g:
        g.write(f.read().replace('Layer="8"', 'Layer="9"'))
    a.part("U1").thermal_export = export(tmp_path, "changed_thermal", stackup=changed)
    with pytest.raises(AssemblyError, match="layers differ"):
        save(a, tmp_path)


def test_bump_materials_need_a_thermal_conductivity(tmp_path):
    a = opened(tmp_path)
    for die in a.dies:
        die.thermal_export = export(tmp_path)
    with pytest.raises(AssemblyError, match="needs a thermal conductivity. Cu, SnAg, Underfill have none"):
        save(a, tmp_path)
    a.load_material_file(material_file(tmp_path))
    _, report, _, _ = save(a, tmp_path)
    assert report["sources"] == {"U1": 2, "U2": 2}


def test_an_export_without_source_gets_a_note(tmp_path):
    a = assembly(tmp_path, source=False)
    _, report, _, _ = save(a, tmp_path)
    assert any("does not say which layout" in note for note in report["notes"])


def test_not_an_export(tmp_path):
    with pytest.raises(AssemblyError, match="no thermal map"):
        thermal.read_export(os.path.join(str(tmp_path), "x.json"))
    a = assembly(tmp_path)
    _, _, _, merged = save(a, tmp_path)
    path = os.path.join(str(tmp_path), "assembly_thermalmap.json")
    with pytest.raises(AssemblyError, match="format 2"):
        thermal.read_export(path)


# ---------- saving again ----------

def test_powers_and_marker_blocks_across_saves(tmp_path):
    a = assembly(tmp_path)
    out, _, tsimcfg, merged = save(a, tmp_path)
    offsets = {part: info["marker_offset"] for part, info in merged["parts"].items()}
    # set in setupThermal for the assembly: U1.Q1 to 7 mW, the heat sink on BACKSIDEGND, a setting
    q1 = next(s["layer"] for s in merged["sources"] if s["instance"] == "U1.Q1")
    for row in tsimcfg["thermal"]:
        if row["source_layernum"] == q1:
            row["power"] = 7e-3
        if row["type"] == "constanttemp":
            row["target_layername"] = "BACKSIDEGND"
    tsimcfg["saved_values"]["refined_cellsize"] = 2.0
    with open(layout.thermal_files(out)[0], "w", encoding="utf-8") as f:
        json.dump(tsimcfg, f)
    # U2 gets an export of its own, with one more device and another power
    more = dict(DEVICES, **{"npn13G2@0,150000": (204, (-10, 140, 10, 160), "Q3")})
    a.part("U2").thermal_export = export(tmp_path, "u2_thermal", devices=more, power=5e-3)
    out, report, tsimcfg, merged = save(a, tmp_path)
    assert {part: info["marker_offset"] for part, info in merged["parts"].items()} == offsets
    power = {r["source_layernum"]: r["power"] for r in tsimcfg["thermal"] if r["type"] == "source"}
    by = {s["instance"]: s["layer"] for s in merged["sources"]}
    assert power[by["U1.Q1"]] == 7e-3 and power[by["U1.Q2"]] == POWER                   # kept
    assert power[by["U2.Q1"]] == power[by["U2.Q2"]] == power[by["U2.Q3"]] == 5e-3      # changed, new
    assert sorted(report["kept"]) == ["U1.Q1", "U1.Q2"] and report["new"] == ["U2.Q3"]
    assert sorted(report["changed"]) == ["U2.Q1", "U2.Q2"]
    assert tsimcfg["saved_values"]["refined_cellsize"] == 2.0
    (boundary,) = [r for r in tsimcfg["thermal"] if r["type"] == "constanttemp"]
    assert boundary["target_layername"] == "BACKSIDEGND"


def test_marker_offsets():
    class E:
        def __init__(self, highest):
            self.thermal_map = {"sources": [{"layer": highest}]}
            self.tsimcfg = {"thermal": []}
    exports = {"U1": E(1150), "U2": E(250)}
    offsets, own = thermal.marker_offsets(exports, {8, 1134, 2008}, None)
    assert own == 3000 and offsets == {"U1": 4000, "U2": 6000}               # U1 needs two blocks
    previous = {"format": 2, "parts": {"U2": {"marker_offset": 9000}}, "assembly_marker_offset": 3000}
    offsets, own = thermal.marker_offsets(exports, {8, 1134, 2008}, previous)
    assert own == 3000 and offsets == {"U1": 4000, "U2": 9000}
