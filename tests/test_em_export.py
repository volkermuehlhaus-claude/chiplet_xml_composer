"""Tests of the dies' devices in an EM model of an assembly (chiplet_xml_composer.em, layout.save_layout with
Part.em_export, the port map of a split).

A die's EM export is made here as klayout_em_export writes it after Replace All and Export for EM of the whole die:
the die's layout flat, a REF_FOR_TRANSISTOR patch (layer 300) and two via ports of one resistor (zero-width lines on
layers 201 and 202, with the port settings and the device tag as GDS properties), its .simcfg and its port map with
the devices table. The assembly is that of test_layout.py: U1 a flip chip, U2 turned by 90 degrees, both with the
same die layout. The end-to-end check with a real export of the plug-in is example 06 (tools/make_example_06.py).
"""

import hashlib
import json
import os

import gdstk
import numpy as np
import pytest

from chiplet_xml_composer import em, layout, split
from chiplet_xml_composer.assembly import AssemblyError
from test_composer import DIE
from test_layout import CORNER, WHERE, opened
from test_split import U1_PADS, export as probe_export

DEVICE = "rsil@20000,-30000"           # the resistor's origin in the die's layout, dbu 1 nm
LINES = {201: ("MINUS", (10.0, -30.0, 10.0, -26.0)), 202: ("PLUS", (30.0, -30.0, 30.0, -26.0))}
REF = (8.0, -31.0, 32.0, -25.0)


def die_export (tmp_path, region=None, devices=True, other_port=False, sha256=True):
    """An EM export of the die (gds/die.gds of test_layout.files). Returns the port map's path."""
    folder = os.path.join(str(tmp_path), "exports")
    os.makedirs(folder, exist_ok=True)
    layout_file = os.path.join(str(tmp_path), "gds", "die.gds")
    die = next(c for c in gdstk.read_gds(layout_file).cells if c.name == "DIE")
    cell = gdstk.Cell("DIE")
    for p in die.get_polygons():
        cell.add(p)
    cell.add(gdstk.rectangle(REF[:2], REF[2:], layer=300))
    rows = []
    for layer, (terminal, (x1, y1, x2, y2)) in LINES.items():
        line = gdstk.Polygon([(x1, y1), (x1, y2), (x2, y2), (x2, y1)], layer=layer)
        line.set_gds_property(200, "port:dir=Z;from=Metal1;to=REF_FOR_TRANSISTOR;z0=50;v=1")
        line.set_gds_property(202, f"device:{DEVICE}:{terminal}")
        cell.add(line)
        rows.append({"port": layer - 200, "layer": layer, "layout_port": layer - 200, "layout_layer": layer,
                     "in_simcfg": True, "settings": " Z Metal1 -> REF_FOR_TRANSISTOR, Z0 50 Ohm", "direction": "Z",
                     "device": DEVICE, "terminal": terminal, "net": layer - 201, "ground_net": False,
                     "signal_layer": "Metal1"})
    if other_port:
        cell.add(gdstk.rectangle((0, 0), (0.5, 4), layer=203))
        rows.append({"port": 3, "layer": 203, "layout_port": 3, "layout_layer": 203, "in_simcfg": True,
                     "settings": " X on TopMetal2, Z0 50 Ohm"})
    library = gdstk.Library(unit=1e-6, precision=1e-9)
    library.add(cell)
    library.write_gds(os.path.join(folder, "die_em.gds"))
    with open(layout_file, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    portmap = {"note": "test", "ports": rows, "technology": "ihp_sg13",
               "devices": {DEVICE: {"pcell": "rsil", "params": {"w": "8u", "l": "8u"}}} if devices else {},
               "source": {"layout": os.path.relpath(layout_file, folder).replace("\\", "/"), "cell": "DIE",
                          "size_bytes": os.path.getsize(layout_file), "modified": os.path.getmtime(layout_file),
                          "sha256": digest if sha256 else None, "region_um": region, "plugin_version": "0.9.0"}}
    path = os.path.join(folder, "die_em_portmap.json")
    with open(path, "w") as f:
        json.dump(portmap, f)
    with open(os.path.join(folder, "die_em.simcfg"), "w") as f:
        json.dump({"application": "setupEM", "saved_values": {"GdsFile": "die_em.gds", "SubstrateFile": DIE,
                                                             "cellname": "DIE", "purpose": [0]}, "ports": []}, f)
    return path


def saved (tmp_path, **options):
    """The assembly with U1's EM export, saved for EM. Returns (assembly, result, path, report)."""
    a = opened(tmp_path)
    a.part("U1").em_export = die_export(tmp_path, **options)
    result = a.build()
    path = os.path.join(str(tmp_path), "asm.gds")
    report = layout.save_layout(a, result, path, simplify=False)
    return a, result, path, report


def polygons (path):
    return gdstk.read_gds(path).top_level()[0].get_polygons()


def value (polygon, key):
    v = polygon.get_gds_property(key)
    return v.rstrip("\0") if isinstance(v, str) else v


def test_read_and_check (tmp_path):
    a = opened(tmp_path)
    path = die_export(tmp_path)
    for given in (path, path.replace("_portmap.json", ".simcfg"), path.replace("_portmap.json", ".gds")):
        export = em.read_export(given)
        assert export.map_path == path and export.cellname == "DIE" and len(export.device_rows()) == 2
    chip = layout._all_chips(a)["U1"]
    assert em.check_export(a.part("U1"), chip.cell.name, export) == ([], [])
    with pytest.raises(AssemblyError, match="was not found"):
        em.read_export(os.path.join(str(tmp_path), "nothing_portmap.json"))


def test_check_problems (tmp_path):
    a = opened(tmp_path)
    chip = layout._all_chips(a)["U1"]
    problems, notes = em.check_export(a.part("U1"), "OTHER", em.read_export(die_export(tmp_path)))
    assert any("the assembly places OTHER" in p for p in problems)
    problems, _ = em.check_export(a.part("U1"), chip.cell.name, em.read_export(die_export(tmp_path,
                                                                                         region=[0, 0, 10, 10])))
    assert any("export the whole die for EM" in p for p in problems)
    _, notes = em.check_export(a.part("U1"), chip.cell.name,
                               em.read_export(die_export(tmp_path, other_port=True, devices=False)))
    assert any("not device ports (3)" in n for n in notes) and any("guess it" in n for n in notes)
    export = em.read_export(die_export(tmp_path))
    with open(a.part("U1").layout, "ab") as f:                 # the die changed after its export
        f.write(b"\0" * 2048)
    problems, _ = em.check_export(a.part("U1"), chip.cell.name, export)
    assert any("export the die for EM again" in p for p in problems)
    a.part("U1").em_export = export.map_path
    with pytest.raises(AssemblyError, match="export the die for EM again"):
        layout.save_layout(a, a.build(), os.path.join(str(tmp_path), "asm.gds"), simplify=False)


def test_device_ports_in_the_assembly (tmp_path):
    a, result, path, report = saved(tmp_path)
    assert report["devices"] == {"U1": 1} and report["ports"] == {"U1": 2} and report["without"] == ["U2"]
    ports = {p.layer: p for p in polygons(path) if 201 <= p.layer <= 299}
    assert sorted(ports) == [298, 299]                         # from 299 down: the probe ports drawn later come first
    names = {e.get("Name"): int(e.get("Layer")) for e in result.tree.getroot().iter("Layer")}
    die_names = {v: k for k, v in layout._thermal.layer_names(result.info["U1"]).items()}
    metal1, ref = layout._thermal.layer_names(result.info["U1"])["Metal1"], \
        layout._thermal.layer_names(result.info["U1"])["REF_FOR_TRANSISTOR"]
    assert die_names[metal1] == "Metal1" and ref in names
    x, y = (np.array(WHERE["U1"](20.0, -30.0)) + CORNER) * 1000
    for layer, terminal in ((299, "MINUS"), (298, "PLUS")):
        polygon = ports[layer]
        assert value(polygon, 200) == f"port:dir=Z;from={metal1};to={ref};z0=50;v=1"
        assert value(polygon, 202) == f"device:rsil@{round(x)},{round(y)}:{terminal}"
        assert json.loads(value(polygon, 205)) == {"pcell": "rsil", "params": {"w": "8u", "l": "8u"}}
    # the lines where the flip chip puts them: x mirrored
    for layer, (terminal, (x1, y1, x2, y2)) in LINES.items():
        line = ports[{"MINUS": 299, "PLUS": 298}[terminal]]
        expected = sorted(tuple(np.round(CORNER + WHERE["U1"](px, py), 6)) for px, py in ((x1, y1), (x2, y2)))
        assert sorted({tuple(np.round(p, 6)) for p in line.points}) == expected
    # the REF patch on the die's REF_FOR_TRANSISTOR layer, where the die is
    patch = [p for p in polygons(path) if p.layer == names[ref]]
    (u1, v1), (u2, v2) = patch[0].bounding_box()
    corners = [CORNER + WHERE["U1"](px, py) for px, py in ((REF[0], REF[1]), (REF[2], REF[3]))]
    assert len(patch) == 1 and np.allclose(sorted([u1, u2]), sorted(c[0] for c in corners))


def test_em_save_without_exports (tmp_path):
    a = opened(tmp_path)
    assert layout.save_layout(a, a.build(), os.path.join(str(tmp_path), "asm.gds"), simplify=False) is None


def test_split_with_device_ports (tmp_path):
    """The device ports go to the die's piece as ports of the joined result; the set's port map is the exported
    model's, for Create Circuit"""
    a, result, path, _ = saved(tmp_path)
    x, y = U1_PADS[1]
    simcfg = probe_export(path, [(1, "TopMetal2", (x + 30, y - 5, x + 30, y + 5), "X")])
    # the exported model as the plug-in writes it: the device ports after the probe port, with their device
    data = json.load(open(simcfg))
    library = gdstk.read_gds(path.replace(".gds", "_em.gds"))
    rows = json.load(open(path.replace(".gds", "_em_portmap.json")))
    for number, layer in ((2, 298), (3, 299)):
        shape = next(p for p in library.top_level()[0].polygons if p.layer == layer)
        names = dict(item.split("=") for item in value(shape, 200)[5:].split(";"))
        data["ports"].append({"portnumber": number, "source_layernum": layer, "target_layername": None,
                              "from_layername": names["from"], "to_layername": names["to"], "direction": "Z",
                              "port_Z0": 50.0, "voltage": 1.0})
        rows["ports"].append({"port": number, "layer": layer, "in_simcfg": True,
                              "device": value(shape, 202).split(":")[1], "terminal": value(shape, 202).split(":")[2]})
    json.dump(data, open(simcfg, "w"))
    json.dump(rows, open(path.replace(".gds", "_em_portmap.json"), "w"))
    done = split.split_model(a, result, simcfg, [U1_PADS[0]])
    section = json.load(open(done.path))["pieces"]
    external = {e["port"]: e["piece"] for e in section["external"]}
    assert external == {1: "ip", 2: "U1", 3: "U1"}
    portmap = json.load(open(split.portmap_path(done.path)))
    assert [r["port"] for r in portmap["ports"]] == [1, 2, 3] and "joined result" in portmap["note"]
    # a port map that does not fit the model: an error, not a wrong circuit
    rows["ports"].pop()
    json.dump(rows, open(path.replace(".gds", "_em_portmap.json"), "w"))
    with pytest.raises(AssemblyError, match="does not fit"):
        split.split_model(a, result, simcfg, [U1_PADS[0]])


def test_settings_file_keeps_choices (tmp_path):
    a = opened(tmp_path)
    a.part("U1").em_export = die_export(tmp_path)
    a.simulation = "thermal"
    a.save(a.path)
    b = type(a)()
    b.open(a.path)
    assert b.simulation == "thermal" and b.part("U1").em_export == a.part("U1").em_export


def test_device_and_the_marked_area (tmp_path):
    """A device's ports go in together: a marked area without the device leaves it out, one that cuts through it
    stops the save (Create Circuit could not put the device back)"""
    a = opened(tmp_path)
    a.part("U1").em_export = die_export(tmp_path)
    result = a.build()
    path = os.path.join(str(tmp_path), "asm.gds")
    minus, plus = (CORNER + WHERE["U1"](x, -28.0) for x in (10.0, 30.0))

    def area (*points, margin=3.0):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)

    report = layout.save_layout(a, result, path, area(minus, plus), simplify=False)
    assert report["ports"] == {"U1": 2}
    with pytest.raises(AssemblyError, match="cuts through rsil"):
        layout.save_layout(a, result, os.path.join(str(tmp_path), "cut.gds"), area(minus), simplify=False)
    assert not os.path.exists(os.path.join(str(tmp_path), "cut.gds"))
    report = layout.save_layout(a, result, path, area(minus + (0, 60)), simplify=False)
    assert report["ports"] == {"U1": 0} and any("rsil is outside the marked area" in n for n in report["notes"])
    assert not [p for p in polygons(path) if 201 <= p.layer <= 299]


def test_device_ports_in_the_layer_names (tmp_path):
    """The .lyp lists the device ports: a new save doesn't take them for ports drawn in KLayout since"""
    _, _, path, _ = saved(tmp_path)
    assert not layout.has_ports(path)
    text = open(layout.layers_path(path), encoding="utf-8").read()
    assert "<source>299/0@1</source>" in text and "rsil MINUS  (U1)" in text and "device ports" in text
