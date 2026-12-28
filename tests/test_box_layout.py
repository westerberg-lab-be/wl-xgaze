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


@pytest.mark.parametrize("rule", ["island gap", "under the screws", "quiet lines", "off the lamp's pair"])
def test_the_boards_own_rules_catch_a_planted_fault(tmp_path, rule) -> None:
    text = BOARD.read_text()
    codes = {m[2]: m[1] for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', text, re.M)}

    def track(net, x1, y1, x2, y2):
        return f'\t(segment (start {x1} {y1}) (end {x2} {y2}) (width 0.2) (layer "B.Cu") (net {codes[net]}))\n'

    if rule == "island gap":
        more = track("EL_CAMGND", 150, 70, 160, 70) + track("GND", 150, 71.5, 160, 71.5)
    elif rule == "under the screws":
        more = track("GND", 0.8, 8.2, 9, 8.2)  # 3.1 mm from the hole's middle
    elif rule == "off the lamp's pair":  # WELFARE item 2: every kind of net that stands at 15 or 24 V, each 0.9 mm from the LED's plus or minus
        hot = ["+24V", "+24V_LM", "24V_IN", "24V_B15", "+15V", "E15V_FEED", "E15V_SW", "E15V_LATCH", "LEVEL_15V", "LAMP_B1_SW24V", "LAMP_B2_OUT24V", "LAMP_B1_R24V",
               "LAMP_B2_24V", "MOTOR_24V", "MOTOR_M24V", "BRAKE1", "M1_A1", "CAM3_F24V", "CAM8_24V", "24VM_1_1", "24V_S15_LIFT"]
        more = "".join(track(("LED_A", "LED_K")[i % 2], x, y, x + 3, y) + track(net, x, y + 1.1, x + 3, y + 1.1)
                       for i, net in enumerate(hot) for x, y in [(286 + 5 * (i % 7), 11 + 5 * (i // 7))])  # where the notice is printed: no copper
    else:
        more = track("LEVEL_5V", 220, 50, 230, 50) + track("5V_SW", 220, 50.8, 230, 50.8)
    end = text.rindex("\t(embedded_fonts no)")
    (tmp_path / "box.kicad_pcb").write_text(text[:end] + more + text[end:])
    for f in ("box.kicad_pro", "box.kicad_dru"):
        (tmp_path / f).write_text((BOARD.parent / f).read_text())
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", str(tmp_path / "r.json"), str(tmp_path / "box.kicad_pcb")], check=True, capture_output=True)
    found = [v for v in json.loads((tmp_path / "r.json").read_text())["violations"] if f"rule '{rule}'" in v["description"]]
    assert found
    if rule == "off the lamp's pair":
        seen = " ".join(i["description"] for v in found for i in v["items"])
        assert [net for net in hot if f"[{net}]" not in seen] == []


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
            assert apart(b, (x, y, x, y)) > 3.9, (r, x, y)  # a washer of 7 mm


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
    """One bend of the board is then unlikely to crack both. Right at a chip's pin the loop must be small, so there they may lie side by side, 10 mm from
    every screw, edge and plug (the test after this one). In the board's file, not only in the table of places."""
    turn = {next(p[2] for p in placed.kids(f, "property") if p[1] == "Reference"): float((placed.kids(f, "at")[0] + ["0"])[3]) for f in placed.kids(placed.tree, "footprint")}
    alike = [(a, b) for a, b in soft_pairs(placed) if (turn[a] - turn[b]) % 180 != 90]
    pins = [(net, x, y) for r, pads in placed.pads.items() if r[0] == "U" for net, x, y in pads if net not in placed.pb.QUIET]
    for pair in alike:
        assert min(math.hypot(x - a, y - b) for r in pair for net, x, y in placed.pads[r] for n, a, b in pins if n == net) <= 5, pair
        assert apart(placed.box[pair[0]], placed.box[pair[1]]) < 6, pair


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


#: Every kind of chip on the board: its supply pins by the makers' sheets, each with how far its nearest capacitor may stand, mm from pad to pad.
#: Written by hand, not taken from box_net.ties(), which the placement follows. 5 at 24 V: hardware/spice and parts.md, section 14.
SUPPLIES = {  # the switches' OUT needs none; what it feeds has its own
    "TPS26631RGER": {"5": 5, "17": 5, "18": 5}, "TPS1H200AQDGNRQ1": {"8": 5}, "LMR36015SFBRNXR": {"2": 5, "10": 5, "5": 4},
    "TPS26600RHFR": {"8": 5, "9": 5, "23": 5, "24": 5}, "TLV76733DRVT": {"4": 6, "6": 6, "1": 6, "2": 6}, "SC1512-A4": dict.fromkeys(
        ("10", "32", "51", "65", "15", "24", "29", "41", "5", "50", "59", "60", "64", "68", "69", "76", "61"), 5),
    "SN74LVC8T245PWR": {"1": 6, "23": 6, "24": 6}, "SN74LVC2T45DCUR": {"1": 6, "8": 6}, "SN6505BDBVR": {"2": 6}, "LP2985-50DBVR": {"1": 6, "5": 6},
    "ISO7720DWR": {"3": 6, "14": 6}, "SN74HC165PWR": {"16": 6}, "REF5050ID": {"2": 6, "6": 6}, "REF3433TIDBVR": {"4": 6, "6": 6}, "INA299A1IDBVR": {"6": 6}, "HFBR-2412TZ": {"2": 8},
    "SN74LVC1G123DCUR": {"8": 6}, "SN74LVC1G74DCUR": {"8": 6}, "TLV803EA29RDBZR": {"3": 6}, "TLV803EA43DBZR": {"3": 6},
    "SN74LVC2G17DBVR": {"5": 6}, "SN74LVC2G14DBVR": {"5": 6},
    **dict.fromkeys(("SN74LVC1G14DBVR", "TLV7041DBVR", "SN74LVC1G08DBVR", "SN74LVC1G86DBVR", "SN74AHCT1G08DBVR", "TLV9061IDBVR", "SN74LVC1G11DBVR",
                     "SN74LVC1G32DBVR", "SN74LVC1G17DBVR"), {"5": 6}),
}
BARE = {"TL431LIBIDBZR", "HFBR-1414TZ", "3135"}  # no supply pin of their own; an LED; a module with its own capacitors


def pin(p: Placed, r: str, number: str) -> list[tuple[float, float]]:
    """Where a chip's pad stands, by its number, from the footprint and the table of places."""
    x, y, rot = p.at[r]
    return [p.kp.place_point(x, y, rot, a, b) for a, b, _ in p.kp.footprint_pads(*p.n.parts[r]["fp"].split(":"))[number]]


def gap(p: Placed, at: list[tuple[float, float]], r: str, net: str) -> float:
    return min(math.hypot(x - a, y - b) for a, b in at for n, x, y in p.pads[r] if n == net)


def capacitors(p: Placed, net: str) -> list[str]:
    """What holds a net to 0 V: one capacitor, or two in series; not one behind a resistor."""
    ground = p.pb.GROUND
    out = []
    for c in p.n.on(net):
        far = next(iter(p.n.ends(c) - {net}), "")
        if c[0] == "C" and (ground.fullmatch(far) or any(q[0] == "C" and q != c and any(ground.fullmatch(x) for x in p.n.ends(q)) for q in p.n.on(far) if far.startswith("24VM_"))):
            out.append(c)
    return out


def missing_capacitors(p: Placed) -> dict:
    late = {}
    for r, d in p.n.parts.items():
        if r[0] != "U" or not d["fp"] or d["mpn"] in BARE:
            continue
        for number, mm in SUPPLIES[d["mpn"]].items():  # a KeyError names a chip nobody has thought about
            net = p.n.net[(r, number)]
            near = min((gap(p, pin(p, r, number), c, net) for c in capacitors(p, net)), default=math.inf)
            if near > mm + 1e-6:
                late[(r, number, net)] = round(near, 1)
    return late


def test_every_chips_capacitor_stands_at_its_supply_pin(placed) -> None:
    assert missing_capacitors(placed) == {}


def test_that_test_sees_a_capacitor_that_was_moved_away(placed) -> None:
    """The one before it skipped the pins on 24 V, and every pair in series: it passed while the converters' stood 48 mm off."""
    import copy
    for r, number in (("U104", "2"), ("U101", "17"), ("U823", "8"), ("U102", "8")):
        p = copy.copy(placed)
        p.pads = dict(placed.pads)
        for c in capacitors(p, p.n.net[(r, number)]):
            p.pads[c] = [(net, x + 40, y) for net, x, y in p.pads[c]]
        assert any(k[0] == r for k in missing_capacitors(p)), r


def test_a_converters_loops_are_short(placed) -> None:
    """TI, SNVSBV9, 12.1: switch to coil, BOOT, VCC and the divider at the chip, and 0 V of the input's capacitor at the chip's 0 V."""
    for r in [u for u, d in placed.n.parts.items() if d["mpn"] == "LMR36015SFBRNXR"]:
        for number, mm, kinds in (("12", 6, "L"), ("4", 4, "C"), ("5", 4, "C"), ("7", 6, "RC")):
            net = placed.n.net[(r, number)]
            around = [q for q in placed.n.on(net) if q[0] in kinds]
            assert around and all(gap(placed, pin(placed, r, number), q, net) <= mm for q in around), (r, net)
        vin = placed.n.net[(r, "2")]
        for a, g in (("2", "1"), ("10", "11")):  # both sides of the chip
            first = min(capacitors(placed, vin), key=lambda c: gap(placed, pin(placed, r, a), c, vin))
            mate = placed.pb.pair_mate(placed.n, first)
            assert gap(placed, pin(placed, r, a), first, vin) <= 3 and gap(placed, pin(placed, r, g), mate, "GND") <= 4, (r, a)


def test_what_sets_a_limit_or_clamps_a_line_stands_where_it_works(placed) -> None:
    """WELFARE item 2 for the lamps' limiters. The review of 382c328 found ILIM's resistor 11 mm off, plugs' clamps up to 70 and the crystal 13.9."""
    n, late = placed.n, {}

    def near(r, number, kinds, mm) -> None:
        net = n.net[(r, number)]
        for q in n.on(net):
            if q[0] in kinds and (d := gap(placed, pin(placed, r, number), q, net)) > mm + 1e-6:
                late[(r, q, net)] = round(d, 1)
    for r, d in n.parts.items():
        if d["mpn"] == "TPS26600RHFR":
            near(r, "19", "R", 5)
        elif d["mpn"] == "TPS26631RGER":
            near(r, "10", "R", 5)
        elif d["mpn"] == "TPS1H200AQDGNRQ1":
            near(r, "4", "R", 8)
        elif d["mpn"] == "INA299A1IDBVR":  # the lamp's current: the shunt at the amplifier
            assert {n.parts[q]["mpn"] for x in "34" for q in n.on(n.net[(r, x)]) if n.net[(r, "3")] in n.ends(q) and n.net[(r, "4")] in n.ends(q) and q != r} == {"WSL2512R1000DEA"}
            for x in "34":
                net = n.net[(r, x)]
                shunt = next(q for q in n.on(net) if n.parts[q]["mpn"] == "WSL2512R1000DEA")
                if (far := gap(placed, pin(placed, r, x), shunt, net)) > 10 + 1e-6:  # it is 6 mm long itself, so its far end can't be at 5
                    late[(r, shunt, net)] = round(far, 1)
        elif d["mpn"] == "SC1512-A4":
            for net, number in ((net, x) for (q, x), net in n.net.items() if q == r and net in ("I_LAMP_B1", "I_LAMP_B2", "I_LED", "LED_LIMIT_THR", "LEVEL_RB")):
                near(r, number, "C", 8)  # and its filter's capacitor at the converter
            near(r, "30", "Y", 8)
            near(r, "63", "L", 4)
        elif r[0] == "D" and d["mpn"].startswith(("SMAJ", "ESD2", "5.0SMDJ")):
            for net in {x for x in n.ends(r) if not placed.pb.GROUND.fullmatch(x) and x != "CHASSIS"}:
                for j in (q for q in placed.plugs if any(m == net for m, *_ in placed.pads[q])):
                    if (far := min(gap(placed, [(x, y)], r, net) for m, x, y in placed.pads[j] if m == net)) > 20:
                        late[(j, r, net)] = round(far, 1)
    assert late == {}


def test_the_model_people_look_at_is_this_boards() -> None:
    """The board's fingerprint stands in the STL's first line. After a change, commit the board and run hardware/gen/gen_box_model.py."""
    import hashlib

    first = (BOARD.parents[2] / "model/eye-box-board.stl").read_bytes()[:80].decode().strip()
    assert first.endswith(hashlib.sha256(BOARD.read_bytes()).hexdigest()[:16]), first
