"""Where the parts of the eye box's board stand. The board is placed and NOT ROUTED: what a routed board must hold comes with its tracks (Task 26)."""

from __future__ import annotations

import collections
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
pytest.importorskip("numpy")
pytestmark = pytest.mark.kicad
BOARD = ROOT / "hardware" / "box" / "box.kicad_pcb"


class Placed:
    def __init__(self) -> None:
        import kicad_pcb as kp
        import place_box as pb
        from box_net import BOX, Net, kids, parse

        self.pb, self.n = pb, Net.read()
        self.at = json.loads((BOX / "places.json").read_text())
        self.box, self.pads = {}, {}
        for r, (x, y, rot) in self.at.items():
            b, pads = pb.shape_of(self.n, r)[rot]
            self.box[r] = (x + b[0], y + b[1], x + b[2], y + b[3])
            self.pads[r] = [(net, x + px, y + py) for net, px, py in pads]
        self.tree, self.kids, self.kp = parse(BOARD.read_text()), kids, kp
        self.plugs = [r for r in self.at if r.startswith("J") and "Jumper" not in self.n.parts[r]["fp"]]


@pytest.fixture(scope="module")
def placed() -> Placed:
    return Placed()


def apart(a, b) -> float:
    """The gap between two boxes, 0 if they touch."""
    return math.hypot(max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3]))


def test_the_board_is_the_generators_and_every_part_of_the_drawing_is_on_it(placed) -> None:
    import gen_box_pcb

    assert gen_box_pcb.main(["--check"]) == 0, "run gen_box_pcb.py"
    on = {next(p[2] for p in placed.kids(f, "property") if p[1] == "Reference") for f in placed.kids(placed.tree, "footprint")}
    want = {r for r, d in placed.n.parts.items() if d["fp"]}
    assert on == want | {f"MH{i + 1}" for i in range(len(placed.pb.HOLES))}
    # what has no place on the board is on the case, by wires
    assert {d["value"] for d in placed.n.parts.values() if not d["fp"]} == {"859-LP5-103R004", "S6A", "54-00354", "10k"}


def test_the_nets_on_the_board_are_the_drawings(placed) -> None:
    got = {}
    for f in placed.kids(placed.tree, "footprint"):
        ref = next(p[2] for p in placed.kids(f, "property") if p[1] == "Reference")
        for pad in placed.kids(f, "pad"):
            if net := placed.kids(pad, "net"):
                got[(ref, pad[1])] = net[0][-1]
    want = {k: v for k, v in placed.n.net.items() if placed.n.parts[k[0]]["fp"]}
    assert got == want


def test_kicad_finds_nothing_wrong_but_the_missing_tracks(tmp_path) -> None:
    out = tmp_path / "drc.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--format", "json", "-o", str(out), str(BOARD)], check=True, capture_output=True)
    found = json.loads(out.read_text())
    # KiCad's command line has no table of its own libraries here; five parts are on the case; a solder jumper is on no parts list
    loaded = [v for v in found["violations"] if v["type"] == "assertion_failure"]
    assert len(loaded) == 1 and "box.kicad_dru in force" in loaded[0]["description"]  # KiCad has read our rules
    known = {"assertion_failure", "lib_footprint_issues", "lib_footprint_mismatch", "missing_footprint", "footprint_symbol_mismatch"}
    left = [(v["type"], v["description"], [i["description"] for i in v["items"]]) for k in ("violations", "schematic_parity") for v in found[k] if v["type"] not in known]
    assert left == []
    assert sum(v["type"] == "missing_footprint" for v in found["schematic_parity"]) == 5
    assert found["unconnected_items"], "routed? Then this test and the README say too little"


@pytest.mark.parametrize("rule", ["island gap", "under the screws", "quiet lines"])
def test_the_boards_own_rules_catch_a_planted_fault(tmp_path, rule) -> None:
    text = BOARD.read_text()
    codes = {m[2]: m[1] for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', text, re.M)}

    def track(net, x1, y1, x2, y2):
        return f'\t(segment (start {x1} {y1}) (end {x2} {y2}) (width 0.2) (layer "B.Cu") (net {codes[net]}))\n'

    if rule == "island gap":
        more = track("EL_CAMGND", 150, 70, 160, 70) + track("GND", 150, 71.5, 160, 71.5)
    elif rule == "under the screws":
        more = track("GND", 0.8, 8.2, 9, 8.2)  # 3.1 mm from the hole's middle
    else:
        more = track("LEVEL_5V", 220, 50, 230, 50) + track("5V_SW", 220, 50.8, 230, 50.8)
    end = text.rindex("\t(embedded_fonts no)")
    (tmp_path / "box.kicad_pcb").write_text(text[:end] + more + text[end:])
    for f in ("box.kicad_pro", "box.kicad_dru"):
        (tmp_path / f).write_text((BOARD.parent / f).read_text())
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", str(tmp_path / "r.json"), str(tmp_path / "box.kicad_pcb")], check=True, capture_output=True)
    assert any(f"rule '{rule}'" in v["description"] for v in json.loads((tmp_path / "r.json").read_text())["violations"])


def test_no_part_stands_on_another_or_off_the_board(placed) -> None:
    boxes = list(placed.box.items())
    for i, (r, a) in enumerate(boxes):
        for q, b in boxes[i + 1:]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]), (r, q)
    W, H, cut = placed.pb.W, placed.pb.H, placed.pb.CUT
    front = {r for r in placed.at if r.startswith(("J5", "J701", "J901")) or placed.n.parts[r]["fp"].endswith("HFBR_ST")}
    for r, b in boxes:
        assert b[0] >= 0.5 and b[2] <= W - 0.5 and b[1] >= 0.5 and (r in front or b[3] <= H - 0.5), r
        assert not (b[2] > cut[0] - 0.5 and b[1] < cut[3] + 0.5), r
        for x, y in placed.pb.HOLES:
            assert apart(b, (x, y, x, y)) > 3.2, (r, x, y)


def test_every_plug_that_leaves_the_case_is_on_the_front_edge(placed) -> None:
    out = [r for r in placed.at if r.startswith(("J5", "J701", "J901")) or placed.n.parts[r]["fp"].endswith("HFBR_ST")]
    assert len(out) == 8 + 2 + 5
    order = sorted(out, key=lambda r: placed.at[r][0])
    assert order[:10] == ["J901", "J701", *(f"J50{i}" for i in range(1, 9))]
    for r in out:
        assert placed.box[r][3] > placed.pb.H - 0.5, r
    xs = [placed.at[f"J50{i}"][0] for i in range(1, 9)]
    assert {round(b - a, 6) for a, b in zip(xs, xs[1:])} == {18.0}


def soft_pairs(p: Placed) -> list[tuple[str, str]]:
    mids = collections.defaultdict(list)
    for r, d in p.n.parts.items():
        if d["mpn"] in p.pb.SOFT:
            mids[next(x for x in p.n.ends(r) if x.startswith("24VM_"))].append(r)
    assert all(len(v) == 2 for v in mids.values()) and len(mids) >= 14
    return [tuple(v) for v in mids.values()]


def test_the_two_ceramics_of_a_pair_stand_at_right_angles(placed) -> None:
    """One bend of the board is then unlikely to crack both. In the board's file, not only in the table of places."""
    turn = {next(p[2] for p in placed.kids(f, "property") if p[1] == "Reference"): float((placed.kids(f, "at")[0] + ["0"])[3]) for f in placed.kids(placed.tree, "footprint")}
    for a, b in soft_pairs(placed):
        assert (turn[a] - turn[b]) % 180 == 90, (a, b)


def test_24_v_ceramics_keep_their_distance(placed) -> None:
    """From screws, edges and plugs: 10 mm, never under 5."""
    near = {}
    W, H, cut = placed.pb.W, placed.pb.H, placed.pb.CUT
    screws = [(x, y, x, y) for x, y in placed.pb.HOLES] + [(*placed.pb.CASE_STUD,) * 2]
    for r in (r for pair in soft_pairs(placed) for r in pair):
        b = placed.box[r]
        near[r] = min([b[0], b[1], W - b[2], H - b[3], apart(b, cut)] + [apart(b, s) for s in screws] + [apart(b, placed.box[p]) for p in placed.plugs])
    assert min(near.values()) >= 5, sorted(near.items(), key=lambda kv: kv[1])[:4]
    assert [r for r, d in near.items() if d < 9.99] == [], "10 mm had room for every one"


def test_parts_that_may_heat_without_a_limit_ending_it_keep_off_the_plugs_plastic(placed) -> None:
    hot = [r for r, d in placed.n.parts.items() if d["mpn"] in placed.pb.HOT]
    assert len(hot) == 14 + 1 + 2 + 1
    for r in hot:
        assert min(apart(placed.box[r], placed.box[p]) for p in placed.plugs) >= 7.5, r


def test_only_the_cameras_side_stands_on_each_island(placed) -> None:
    for e, isle in placed.pb.ISLANDS.items():
        for r, b in placed.box.items():
            if apart(b, isle) > 0:
                continue
            nets = {net for net, x, y in placed.pads[r] if isle[0] <= x <= isle[2] and isle[1] <= y <= isle[3]}
            assert all(x.startswith(f"{e}_") or x == "CHASSIS" or x.startswith("unconnected-") for x in nets), (e, r, nets)
    # and nothing of the box within 5 mm of a camera's pad, except across the isolators and in the plug
    ours = [(x, y, r) for r, pads in placed.pads.items() for net, x, y in pads if not placed.pb.ISLAND.match(net) and net != "CHASSIS" and not net.startswith("unconnected-")]
    for r, pads in placed.pads.items():
        if r == "J701" or placed.n.parts[r]["sheet"] != "eyes":
            continue
        for net, x, y in pads:
            if placed.pb.ISLAND.match(net) and not net.endswith("_EXP_P"):
                assert min(math.hypot(x - a, y - b) for a, b, q in ours) >= 2.0, (r, net)


def test_regulators_stand_far_from_the_fiber_receivers(placed) -> None:
    coils = [r for r, d in placed.n.parts.items() if "SRP" in d["mpn"]]
    receivers = [r for r, d in placed.n.parts.items() if d["mpn"] == "HFBR-2412TZ"]
    assert len(coils) >= 4 and len(receivers) == 2
    assert min(apart(placed.box[a], placed.box[b]) for a in coils for b in receivers) > 200


def test_the_eight_cameras_channels_are_alike(placed) -> None:
    def lane(i):
        x = placed.at[f"J50{i}"][0]
        out = []
        for r in placed.at:
            if r[0] != "J" and any(f"CAM{i}_" in net for net in placed.n.ends(r)) and not placed.n.parts[r]["fp"].endswith("TSSOP-16_4.4x5mm_P0.65mm"):
                out.append((placed.n.parts[r]["fp"], placed.n.parts[r]["value"], round(placed.at[r][0] - x, 3), placed.at[r][1], placed.at[r][2]))
        return sorted(out)

    assert len(lane(1)) >= 14 and all(lane(i) == lane(1) for i in range(2, 9))


def test_each_chips_capacitor_stands_beside_it(placed) -> None:
    """A supply pin's nearest capacitor on the same net: within 6 mm for the converters and the MCU, 9 for the rest."""
    caps = [(net, x, y) for r, pads in placed.pads.items() if r.startswith("C") and "GND" in placed.n.ends(r) for net, x, y in pads if net != "GND"]
    far = {}
    for r, d in placed.n.parts.items():
        if r[0] != "U" or r not in placed.at or d["mpn"].startswith(("HFBR", "3135", "TPS1H200")):
            continue
        for net, x, y in placed.pads[r]:
            if net in ("+3V3", "+5V", "+1V1", "+15V") and any(c[0] == net for c in caps):
                gap = min(math.hypot(x - a, y - b) for n, a, b in caps if n == net)
                far[(r, net)] = max(far.get((r, net), 0), gap)
    late = {k: round(v, 1) for k, v in far.items() if v > (6 if placed.n.parts[k[0]]["mpn"].startswith(("SC1512", "LMR")) else 9)}
    assert late == {}


def test_the_model_people_look_at_is_this_boards() -> None:
    """The board's fingerprint stands in the STL's first line. After a change, commit the board and run hardware/gen/gen_box_model.py."""
    import hashlib

    first = (BOARD.parents[2] / "model/eye-box-board.stl").read_bytes()[:80].decode().strip()
    assert first.endswith(hashlib.sha256(BOARD.read_bytes()).hexdigest()[:16]), first
