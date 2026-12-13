"""Tests of an EM model split at the bumps (chiplet_xml_composer.split): the pieces' stackups, layouts and ports, the
setupEM pieces set, and the signal bumps in the settings file."""

import json
import os
import time

import gdstk
import numpy as np
import pytest

from chiplet_xml_composer import layout, split
from chiplet_xml_composer.assembly import Assembly, AssemblyError
from gds2palace import stackup_reader
from test_layout import CORNER, PADS, WHERE, opened

U1_PADS = [tuple(CORNER + WHERE["U1"](*pad)) for pad in PADS]
U2_PADS = [tuple(CORNER + WHERE["U2"](*pad)) for pad in PADS]


def exported(tmp_path, ports=None):
    """The assembly saved, and a model as klayout_em_export exports it. Returns (assembly, result, its .simcfg)."""
    a = opened(tmp_path)
    result = a.build()
    saved = os.path.join(str(tmp_path), "asm.gds")
    layout.save_layout(a, result, saved, simplify=False)
    return a, result, export(saved, ports)


def export(saved, ports=None):
    """The model of a saved layout as klayout_em_export exports it: <layout>_em.gds with the probe ports (default: a
    gap port on the interposer's pad, one on U1's), <layout>_em.simcfg. Returns the .simcfg."""
    library = gdstk.read_gds(saved)
    top = library.top_level()[0]
    x, y = U1_PADS[1]
    if ports is None:
        ports = [(1, "TopMetal2", (x + 30, y - 5, x + 30, y + 5), "X"), (2, "TopMetal2_3", (x - 30, y - 5, x - 30, y + 5), "X")]
    struct = []
    for number, target, (x1, y1, x2, y2), direction in ports:
        shape = gdstk.rectangle((x1, y1), (x2 + 0.5, y2), layer=200 + number)
        shape.set_gds_property(200, f"port:dir={direction};target={target};z0=50;v=1")
        top.add(shape)
        struct.append({"portnumber": number, "source_layernum": 200 + number, "target_layername": target,
                       "from_layername": None, "to_layername": None, "direction": direction, "port_Z0": 50.0,
                       "voltage": 1.0})
    base = os.path.splitext(saved)[0]
    library.write_gds(base + "_em.gds")
    simcfg = base + "_em.simcfg"
    with open(simcfg, "w") as f:
        json.dump({"application": "setupEM", "data_format": "1.0",
                   "saved_values": {"unit": 1e-6, "purpose": [0], "GdsFile": os.path.basename(base) + "_em.gds",
                                    "SubstrateFile": os.path.basename(base) + ".xml", "cellname": "ASSEMBLY",
                                    "fstop": 110.0}, "ports": struct}, f)
    with open(base + "_em_portmap.json", "w") as f:
        json.dump({"note": "made by the test", "technology": "ihp_sg13", "devices": {},
                   "ports": [{"port": p["portnumber"], "layer": p["source_layernum"], "in_simcfg": True}
                             for p in struct]}, f)
    return simcfg


def shapes(path, layer):
    return [p for p in gdstk.read_gds(path).top_level()[0].polygons if p.layer == layer]


def center(polygon):
    (x1, y1), (x2, y2) = polygon.bounding_box()
    return (x1 + x2) / 2, (y1 + y2) / 2


def test_bumps_of_the_model(tmp_path):
    a, result, simcfg = exported(tmp_path)
    bumps = split.model_bumps(result, simcfg)
    assert sorted(b.die for b in bumps) == ["U1"] * 3 + ["U2"] * 3
    assert all(abs(b.width - 44) < 0.5 for b in bumps)
    assert split.bump_at(bumps, U1_PADS[0]) is not None and split.bump_at(bumps, (0, 0)) is None


def test_split_at_one_signal_bump(tmp_path):
    a, result, simcfg = exported(tmp_path)
    done = split.split_model(a, result, simcfg, [U1_PADS[0]])
    assert done.path == os.path.join(str(tmp_path), "asm_split.simcfg")
    assert done.pieces == ["ip", "U1"] and done.ports == {"ip": 2, "U1": 2}
    assert done.notes == ["U2 has no signal bump: it stays whole in the model of ip."]
    folder = done.folder

    # stackups: every element where it was, the bondline and bumps of U1 cut, a cut plane in both
    _, whole_d, whole_m = stackup_reader.read_substrate(os.path.join(str(tmp_path), "asm.xml"))
    z = {e.name: (e.zmin, e.zmax) for e in whole_d.dielectrics + whole_m.metals}
    bumps = [z["U1_CuPillar"], z["U1_SnAgCap"]]
    cut = (bumps[0][0] + bumps[1][1]) / 2
    assert bumps[0][0] < cut < bumps[0][1]                       # in the copper pillar
    pieces = {}
    for name in done.pieces:
        _, d, m = stackup_reader.read_substrate(os.path.join(folder, name + ".xml"))
        pieces[name] = {e.name: (e.zmin, e.zmax) for e in d.dielectrics + m.metals}
    ip, u1 = pieces["ip"], pieces["U1"]
    assert np.allclose(ip["CUT_U1"], (cut, cut)) and np.allclose(u1["CUT_U1"], (cut, cut))
    assert np.allclose(ip["U1_bondline"], (z["U1_bondline"][0], cut)) and np.allclose(ip["U1_CuPillar"], (bumps[0][0], cut))
    assert "U1_SnAgCap" not in ip
    assert np.allclose(u1["U1_bondline"], (cut, z["U1_bondline"][1])) and np.allclose(u1["U1_CuPillar"], (cut, bumps[0][1]))
    assert np.allclose(u1["U1_SnAgCap"], bumps[1])
    for name, (zmin, zmax) in z.items():
        if name.startswith("U1_"):                                        # the bondline and bumps: above
            continue
        own = [p for p, info in result.info.items() if name in {d["name"] for d in info["dielectrics"]}
               | {l["name"] for l in info["layers"]}]
        piece = "U1" if own == ["U1"] else "ip"
        if own == ["U1"] or own in (["ip"], ["U2"]) or name.startswith("U2_"):
            assert np.allclose(pieces[piece][name], (zmin, zmax)), name     # U2 stays whole in the interposer's
            assert name not in pieces["ip" if piece == "U1" else "U1"], name

    # layouts: the signal bump gone in both, the ground bumps kept; the tube port on its middle
    for name in done.pieces:
        gds = os.path.join(folder, name + ".gds")
        left = [center(p) for p in gdstk.boolean(shapes(gds, 500), [], "or")]       # a bump: two halves
        assert not any(np.allclose(c, U1_PADS[0], atol=0.5) for c in left)
        assert any(np.allclose(c, U1_PADS[1], atol=0.5) for c in left)
        (tube,) = shapes(gds, 202)
        assert np.allclose(center(tube), U1_PADS[0], atol=0.01)
        (x1, y1), (x2, y2) = tube.bounding_box()
        assert abs((x2 - x1) - split.TUBE_SIZE * 44) < 0.5                 # the bump is narrower than its pad
        assert tube.get_gds_property(200).startswith("port:dir=")
    assert shapes(os.path.join(folder, "ip.gds"), 2134) == []              # U1's metal only in its own piece

    # ports: the probe ports in their chip's piece, the tube port the same in both, up in one, down in the other
    ip_ports = json.load(open(os.path.join(folder, "ip.simcfg")))["ports"]
    u1_ports = json.load(open(os.path.join(folder, "U1.simcfg")))["ports"]
    assert [(p["portnumber"], p["source_layernum"], p["target_layername"]) for p in ip_ports] == [
        (1, 201, "TopMetal2"), (2, 202, None)]
    assert (ip_ports[1]["from_layername"], ip_ports[1]["to_layername"], ip_ports[1]["direction"]) == ("TopMetal2", "CUT_U1", "z")
    assert [(p["portnumber"], p["target_layername"]) for p in u1_ports] == [(1, "TopMetal2_3"), (2, None)]
    assert (u1_ports[1]["from_layername"], u1_ports[1]["to_layername"], u1_ports[1]["direction"]) == ("CUT_U1", "TopMetal2_3", "-z")
    (shape,) = shapes(os.path.join(folder, "U1.gds"), 201)                # probe port 2 is U1's port 1
    assert "target=TopMetal2_3" in shape.get_gds_property(200)

    # the set
    data = json.load(open(done.path))
    section = data["pieces"]
    assert section["kind"] == "stacked" and section["folder"] == "asm_split_pieces" and "full" not in section
    assert data["saved_values"]["GdsFile"] == "asm_em.gds" and data["saved_values"]["model_basename"] == "asm_split"
    assert [p["name"] for p in section["pieces"]] == ["ip", "U1"]
    assert section["links"] == [{"bump": [round(v, 4) for v in U1_PADS[0]], "die": "U1", "ports": [["ip", 2], ["U1", 2]]}]
    assert section["external"] == [{"port": 1, "piece": "ip", "piece_port": 1, "layout_port": 1},
                                   {"port": 2, "piece": "U1", "piece_port": 1, "layout_port": 2}]
    piece = json.load(open(os.path.join(folder, "U1.simcfg")))
    assert piece["piece"] == "U1" and piece["piece_of"] == "asm_split.simcfg" and piece["wall_sides"] == []
    assert piece["saved_values"]["SubstrateFile"] == "U1.xml" and piece["saved_values"]["fstop"] == 110.0


def test_setupem_reads_the_set(tmp_path):
    piece_set = pytest.importorskip("setupEM.piece_set")
    a, result, simcfg = exported(tmp_path)
    done = split.split_model(a, result, simcfg, [U1_PADS[0], U2_PADS[2]])
    s = piece_set.PieceSet(done.path)
    assert s.stacked
    assert [r["piece"] for r in s.rows()] in (["ip", "U2", "U1"], ["ip", "U1", "U2"])
    for row in s.rows():
        assert os.path.basename(s.effective_values(row)["SubstrateFile"]) == row["piece"] + ".xml"


def test_two_dies_and_a_second_split(tmp_path):
    a, result, simcfg = exported(tmp_path)
    done = split.split_model(a, result, simcfg, [U1_PADS[0], U2_PADS[2]])
    assert sorted(done.pieces) == ["U1", "U2", "ip"] and not done.notes
    _, d, m = stackup_reader.read_substrate(os.path.join(done.folder, "ip.xml"))
    assert {"CUT_U1", "CUT_U2"} <= {e.name for e in m.metals}
    assert len(json.load(open(done.path))["pieces"]["links"]) == 2
    # again with one die: the other die's piece is gone
    done = split.split_model(a, result, simcfg, [U1_PADS[0]])
    assert not os.path.exists(os.path.join(done.folder, "U2.gds"))
    assert not os.path.exists(os.path.join(done.folder, "U2.simcfg"))


def test_what_cannot_be_split(tmp_path):
    a, result, simcfg = exported(tmp_path)
    with pytest.raises(AssemblyError, match="at least one signal bump"):
        split.split_model(a, result, simcfg, [])
    with pytest.raises(AssemblyError, match="No bump at"):
        split.split_model(a, result, simcfg, [(0.0, 0.0)])
    x, y = U1_PADS[1]
    data = json.load(open(simcfg))
    data["ports"][0].update(target_layername=None, from_layername="TopMetal2", to_layername="TopMetal2_3",
                            direction="z")
    json.dump(data, open(simcfg, "w"))
    with pytest.raises(AssemblyError, match="from one chip to another"):
        split.split_model(a, result, simcfg, [U1_PADS[0]])
    assert not os.path.exists(os.path.join(str(tmp_path), "asm_split.simcfg"))


def test_signal_bumps_in_the_settings_file(tmp_path):
    a = opened(tmp_path)
    a.signal_bumps = [[1.5, 2.5]]
    path = os.path.join(str(tmp_path), "mine.chiplet")
    a.save(path)
    b = Assembly()
    b.open(path)
    assert b.signal_bumps == [[1.5, 2.5]]


def test_nothing_written_when_it_stops(tmp_path):
    """Every check comes before the first file is written: no pieces, no set, no port map of a split that stopped"""
    a, result, simcfg = exported(tmp_path, ports=[])
    set_path, folder = split.files(os.path.join(str(tmp_path), "asm.gds"))
    with pytest.raises(AssemblyError, match="no ports"):
        split.split_model(a, result, simcfg, [U1_PADS[0]])
    a, result, simcfg = exported(tmp_path)
    rows = json.load(open(split.portmap_path(simcfg)))
    rows["ports"].pop()
    json.dump(rows, open(split.portmap_path(simcfg), "w"))
    with pytest.raises(AssemblyError, match="does not fit"):
        split.split_model(a, result, simcfg, [U1_PADS[0]])
    assert not os.path.exists(set_path) and not os.path.exists(folder)
    assert not os.path.exists(split.portmap_path(set_path))


def test_fingerprints_stay(tmp_path):
    """A piece that did not change keeps its fingerprint (setupEM uses its results again), also when its layout was
    written again: gdstk writes the time into the file. A change of the piece changes it."""
    import datetime
    a, result, simcfg = exported(tmp_path)

    def fingerprints():
        done = split.split_model(a, result, simcfg, [U1_PADS[0]])
        return {p["name"]: p["fingerprint"] for p in json.load(open(done.path))["pieces"]["pieces"]}

    first = fingerprints()
    time.sleep(1.1)                                       # gdstk's time in the file: in seconds
    gds = simcfg.replace(".simcfg", ".gds")
    gdstk.read_gds(gds).write_gds(gds, timestamp=datetime.datetime(2001, 2, 3))
    assert fingerprints() == first
    library = gdstk.read_gds(gds)
    library.top_level()[0].add(gdstk.rectangle((0, 0), (1, 1), layer=split.FIRST_PORT_LAYER))      # port 1, bigger
    library.write_gds(gds)
    changed = fingerprints()
    assert changed["ip"] != first["ip"] and changed["U1"] == first["U1"]
