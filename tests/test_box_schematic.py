"""The eye box's schematic, as KiCad reads it (Tasks 22 and 23): hardware/gen/gen_box.py makes it, `kicad-cli` checks and exports it, and
every test below asks that netlist. Only the test for doubled references reads the .kicad_sch text.

The input's behavior is simulated in ngspice with the values the netlist has (hardware/spice/box_input.py says what its models are).

WELFARE items 2 and 4: `test_run_pin_...`, `test_the_supervisor_and_the_reset_...`, `test_every_lamp_and_relay_pin_...`, `test_the_hand_switch_...`,
and the part named after them.
"""

from __future__ import annotations

import itertools
import json
import math
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BOX = ROOT / "hardware" / "box"
SHEETS = ["box", "power", "reset", "mcu", "fibers", "cameras", "eyes", "plate", "lamps", "motors"]
CAMERAS = range(1, 9)
sys.path[:0] = [str(ROOT / "hardware" / "gen"), str(ROOT / "hardware" / "spice")]

pytestmark = pytest.mark.kicad

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse(text: str) -> list:
    stack: list[list] = [[]]
    for m in _TOKEN.finditer(text):
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m.group(3) if m.group(3) is not None else m.group(4))
    assert len(stack) == 1 and len(stack[0]) == 1, "unbalanced s-expression"
    return stack[0][0]


def kids(node: list, key: str) -> list:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def val(node: list, key: str) -> str:
    found = kids(node, key)
    return found[0][1] if found and len(found[0]) > 1 else ""


class Net:
    """The netlist: parts[ref], net[(ref, pin)], nodes[net]."""

    def __init__(self, tree: list) -> None:
        self.parts, self.net, self.nodes, self.libpins = {}, {}, {}, {}
        for c in kids(kids(tree, "components")[0], "comp"):
            fields = {val(f, "name"): f[2] for g in kids(c, "fields") for f in kids(g, "field") if len(f) > 2 and isinstance(f[2], str)}
            src = kids(c, "libsource")[0]
            self.parts[val(c, "ref")] = {"value": val(c, "value"), "fp": val(c, "footprint"), "sym": val(src, "part"), "lib": val(src, "lib"),
                                         "sheet": val(kids(c, "sheetpath")[0], "names").strip("/") or "box", "mpn": fields.get("MPN", ""),
                                         "maker": fields.get("Manufacturer", ""), "dnp": any(val(p, "name") == "dnp" for p in kids(c, "property"))}
        for lp in kids(kids(tree, "libparts")[0], "libpart"):
            self.libpins[(val(lp, "lib"), val(lp, "part"))] = {val(p, "num"): (val(p, "name"), val(p, "type")) for g in kids(lp, "pins") for p in kids(g, "pin")}
        for n in kids(kids(tree, "nets")[0], "net"):
            name = val(n, "name")
            self.nodes[name] = [(val(x, "ref"), val(x, "pin")) for x in kids(n, "node")]
            self.net.update({node: name for node in self.nodes[name]})

    def refs(self, **want: str) -> list[str]:
        return [r for r, d in self.parts.items() if all(d[k] == v for k, v in want.items())]

    def on(self, net: str, **want: str) -> list[str]:
        return sorted({r for r, _ in self.nodes[net] if all(self.parts[r][k] == v for k, v in want.items())})

    def ends(self, ref: str) -> set[str]:
        return {n for (r, _), n in self.net.items() if r == ref}

    def between(self, a: str, b: str, prefix: str = "") -> list[str]:
        return [r for r in self.on(a) if r.startswith(prefix) and self.ends(r) == {a, b}]

    def pin(self, ref: str, name: str) -> str:
        d = self.parts[ref]
        return next(self.net[(ref, n)] for n, (nm, _) in self.libpins[(d["lib"], d["sym"])].items() if nm == name)

    def is_nothing(self, ref: str, pin: str) -> bool:
        return len(self.nodes[self.net[(ref, pin)]]) == 1


def ohms(value: str) -> float:
    m = re.fullmatch(r"([\d.]+)([kM]?)", value)
    return float(m[1]) * {"": 1, "k": 1e3, "M": 1e6}[m[2]]


def in_series(box, a: str, b: str, kind: str) -> list[str]:
    """The parts of a kind that stand two and two in series between a and b, both of each pair, checked to be twins."""
    out = []
    for mid in {n for r in box.on(a) if r.startswith(kind) for n in box.ends(r)} - {a}:
        if mid.startswith("24VM_"):
            pair = [r for x in (a, b) for r in box.between(x, mid, kind)]
            assert len(pair) == 2 and box.parts[pair[0]]["mpn"] == box.parts[pair[1]]["mpn"], (a, mid, pair)
            out += pair
    return out


def behind_10k(box, net: str) -> str:
    """What feeds a pin through its one 10k; nothing else but that pin's chip and this resistor is on `net`."""
    r, = (r for r in box.on(net) if not r.startswith("U"))
    assert box.parts[r]["value"] == "10k" and len([u for u in box.on(net) if u.startswith("U")]) == 1, net
    return (box.ends(r) - {net}).pop()


def farads(value: str) -> float:
    m = re.match(r"([\d.]+)([pnu])", value)
    return float(m[1]) * {"p": 1e-12, "n": 1e-9, "u": 1e-6}[m[2]]


@pytest.fixture(scope="module")
def box(tmp_path_factory) -> Net:
    out = tmp_path_factory.mktemp("net") / "box.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(BOX / "box.kicad_sch")],
                   check=True, capture_output=True)
    return Net(parse(out.read_text()))


def test_no_two_parts_share_a_reference(box) -> None:
    """KiCad merges them without a word: two sheets' F1 became one fuse with four pins (2026-12-27)."""
    found = [r for f in BOX.glob("*.kicad_sch") for r in re.findall(r'\(reference "([A-Z]+\d+)"\)', f.read_text())]
    assert len(found) == len(set(found)) and set(box.parts) <= set(found)


def test_the_files_are_the_generators() -> None:
    done = subprocess.run([sys.executable, str(ROOT / "hardware/gen/gen_box.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_erc_is_clean(box, tmp_path) -> None:
    out = tmp_path / "erc.json"
    subprocess.run(["kicad-cli", "sch", "erc", "--format", "json", "--severity-all", "-o", str(out), str(BOX / "box.kicad_sch")],
                   check=True, capture_output=True)
    erc = json.loads(out.read_text())
    # kicad-cli without a person's own library table cannot look up KiCad's libraries, and says so once a symbol; nothing else passes
    found = [(s["path"], v["severity"], v["description"], [i["description"] for i in v["items"]]) for s in erc["sheets"] for v in s["violations"]
             if not v["description"].startswith("The current configuration does not include the")]
    assert found == []
    assert len(erc["sheets"]) == len(SHEETS)
    assert {d["sheet"] for d in box.parts.values()} == set(SHEETS) - {"box"}  # a sheet KiCad cannot open has no error and no part


def test_pinmap_matches_the_netlist(box) -> None:
    pins = tomllib.loads((BOX / "pinmap.toml").read_text())
    ref = pins["mcu"]["ref"]
    assert box.parts[ref]["value"] == pins["mcu"]["part"]
    names = box.libpins[(box.parts[ref]["lib"], box.parts[ref]["sym"])]
    at = {int(re.match(r"GPIO(\d+)", nm)[1]): num for num, (nm, _) in names.items() if nm.startswith("GPIO")}
    assert len(at) == 48
    assert {box.net[(ref, at[g])]: g for g in at} == pins["gpio"]
    assert sorted(pins["gpio"].values()) == list(range(48))
    for net, numbers in pins["fixed"].items():
        assert {box.net[(ref, str(n))] for n in numbers} == {net}
    assert [pins["gpio"][f"TRIG_B{i}"] for i in CAMERAS] + [pins["gpio"]["TRIG_EL"], pins["gpio"]["TRIG_ER"]] == list(range(10))
    assert all(pins["gpio"][n] >= 40 for n in ("LEVEL_RB", "I_LAMP_B1", "I_LAMP_B2", "IMON24", "V24_LM_SENSE", "I_LED", "LED_LIMIT_THR", "DRIVER_TEMP"))  # the ADC's


def test_the_flags_come_out_in_the_order_the_pinmap_says(box) -> None:
    want = tomllib.loads((BOX / "pinmap.toml").read_text())["flags"]
    chip = next(r for r in box.refs(sym="74HC165") if box.net[(r, "9")] == "FLAGS_DATA")
    got, bit = {}, 0
    while chip:
        for pin in ("6", "5", "4", "3", "14", "13", "12", "11"):  # D7 leaves first
            if box.net[(chip, pin)] != "GND":
                got[box.net[(chip, pin)]] = bit
            bit += 1
        before = box.net[(chip, "10")]
        chip = next((r for r in box.refs(sym="74HC165") if box.net[(r, "9")] == before), None)
    assert (got, bit) == (want, 40)


def test_every_supply_output_has_its_own_fuse_and_flag(box) -> None:
    flags = set()
    for i in CAMERAS:
        switch = [r for r in box.on(f"CAM{i}_SW24V") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1"]
        assert len(switch) == 1, i
        r = switch[0]
        assert box.pin(r, "OUT") == f"CAM{i}_SW24V" and box.pin(r, "VS") == f"CAM{i}_F24V"
        assert box.pin(r, "IN") == box.pin(r, "DIAG_EN") and behind_10k(box, box.pin(r, "IN")) == "+5V"  # no program and no reset takes a camera's supply away
        assert box.pin(r, "FAULT") == f"CAM{i}_FLT_N" and box.on(f"CAM{i}_FLT_N", sym="74HC165")
        flags.add(box.pin(r, "FAULT"))
        limit = 0.8 * 2500 / ohms(box.parts[box.between(box.pin(r, "CL"), "GND", "R")[0]]["value"])
        assert 0.45 < limit < 0.55
    assert len(flags) == 8
    assert len(box.refs(mpn="TPS1H200AQDGNRQ1")) == 8 + 6  # and the driver's 15 V, two lamps, the motors, the two converters


def test_eight_sockets_wired_alike(box) -> None:
    assert len(box.refs(sym="M8AS-06PFFR-SF8001")) == 8
    for i in CAMERAS:
        j = f"J5{i:02d}"
        assert [box.net[(j, p)] for p in "12346"] == [f"CAM{i}_24V", f"CAM{i}_TRIG", "GND", f"CAM{i}_BARC", "GND"]
        assert box.is_nothing(j, "5") and box.net[(j, "SH")] == "CHASSIS"


def through(box: Net, start: str, port: str) -> list[str]:
    """The parts in a row from a driver's net to the plug's: a resistor, then the resettable fuse."""
    mid = f"{port}_C"
    r, f = box.between(start, mid, "R"), box.between(mid, port, "F")
    assert len(r) == 1 and len(f) == 1, (start, port)
    assert box.parts[f[0]]["mpn"] == "MF-NSMF005/60X-2"
    assert [box.parts[d]["mpn"] for d in box.between(mid, "GND", "D")] == ["SMAJ5.0A-E3/61"]
    return [r[0], f[0]]


def test_the_eight_triggers_and_barcodes(box) -> None:
    drivers = box.refs(mpn="SN74LVC8T245PWR")
    assert len(drivers) == 2
    out = dict(zip([str(n) for n in range(3, 11)], [str(n) for n in range(21, 13, -1)]))
    for i in CAMERAS:
        for net, source in ((f"TRIG_B{i}", f"TRIG_B{i}"), (f"BARC_B{i}", "BARCODE")):
            u, b = next((r, p) for r, p in box.nodes[f"{net}_5V"] if r in drivers)
            a = next(p for p, q in out.items() if q == b)
            assert box.net[(u, a)] == source
        assert box.between(f"TRIG_B{i}", "GND", "R")  # low while the MCU is in reset
        # 14 mA into Line 1 and its return at 2.2 V would be the least a camera wants 5 of; 24 V on the line stays harmless
        assert ohms(box.parts[through(box, f"TRIG_B{i}_5V", f"CAM{i}_TRIG")[0]]["value"]) == 150
        assert ohms(box.parts[through(box, f"BARC_B{i}_5V", f"CAM{i}_BARC")[0]]["value"]) == 120
    for u in drivers:
        assert box.net[(u, "2")] == "+3V3" and box.net[(u, "22")] == "GND"
        assert sum(box.net[(u, a)].startswith("TRIG") for a in out) == 4  # 100 mA a package


def test_the_eye_drivers_are_one_part_and_carry_15_ma(box) -> None:
    u = box.refs(mpn="SN74LVC2T45DCUR")
    assert len(u) == 1  # both eyes from one part, so they leave together
    assert {box.net[(u[0], "6")], box.net[(u[0], "7")]} == {"TRIG_EL_5V", "TRIG_ER_5V"}
    for e in "LR":
        r = ohms(box.parts[through(box, f"TRIG_E{e}_5V", f"E{e}_TRIG")[0]]["value"])
        # Line 1 is high from 2.2 V and limits itself below 15 mA; the part drives 32 mA; 4.9 V is the 5 V at its least less the driver's drop
        assert (4.9 - 2.2) / (r + 20) > 0.0149 and 5.25 / r <= 0.036


def test_no_supply_and_no_barcode_goes_to_an_eye_camera(box) -> None:
    j = box.refs(mpn="181-026-213R561")
    assert len(j) == 1
    nets = {box.net[(j[0], str(n))] for n in range(1, 27)}
    rails = {"+24V", "+24V_LM", "+15V", "+5V", "+3V3", "24V_IN", "EL_ISO5V", "ER_ISO5V"}
    assert not nets & rails and not any(re.search("BARC|24V", n) for n in nets)
    assert {"EL_TRIG", "ER_TRIG", "EL_EXP_P", "ER_EXP_P", "EL_CAMGND", "ER_CAMGND"} <= nets
    assert ohms(box.parts[box.between("+3V3", "SETUP_SRC", "R")[0]]["value"]) >= 330  # a short in the lead cannot load the 3.3 V


def test_each_exposure_ground_meets_no_other_net(box) -> None:
    across = {"760390014", "ISO7720DWR", "ESD2CAN24DBZRQ1", "181-026-213R561"}
    for e, other in ("LR", "RL"):
        own = {n for n in box.nodes if n.startswith(f"E{e}_") and n != f"E{e}_TRIG" and not n.endswith(("_TRIG_C", "_D1", "_D2"))}
        for ref in {r for n in own for r, _ in box.nodes[n]}:
            if box.parts[ref]["mpn"] in across:
                continue
            assert box.ends(ref) <= own, f"{ref} joins {sorted(box.ends(ref))}"
        for ref in box.on(f"E{e}_CAMGND"):
            assert f"E{other}_CAMGND" not in box.ends(ref) or box.parts[ref]["mpn"] == "181-026-213R561"
        iso = [r for r in box.refs(mpn="ISO7720DWR") if box.net[(r, "1")] == f"E{e}_CAMGND"]
        assert len(iso) == 1 and box.net[(iso[0], "13")] == f"EXP_{e}_N" and box.net[(iso[0], "12")] == f"ISO_{e}_LOST"
        assert box.net[(iso[0], "5")] == f"E{e}_CAMGND"  # low while the isolated supply works, high once it is lost
        pull = ohms(box.parts[box.between(f"E{e}_ISO5V", f"E{e}_EXP", "R")[0]]["value"])
        assert 5.1 / pull < 0.005  # the camera's output stays under 0.8 V up to 5 mA


def test_every_port_has_surge_protection_at_its_connector(box) -> None:
    case_clamped = {n for r in box.refs(mpn="ESD2CAN24DBZRQ1") if box.net[(r, "3")] == "CHASSIS" for n in (box.net[(r, "1")], box.net[(r, "2")])}
    for i in CAMERAS:
        assert {f"CAM{i}_TRIG", f"CAM{i}_BARC"} <= case_clamped
        assert [box.parts[d]["mpn"] for d in box.between(f"CAM{i}_24V", "GND", "D")] == ["SMAJ26A-E3/61"]
    plate = box.refs(mpn="181-026-213R561")[0]
    motors = box.refs(mpn="182-025-213R561")[0]
    assert {box.net[(motors, str(n))] for n in range(1, 26) if box.net[(motors, str(n))].startswith(("SW", "LOOP"))} <= case_clamped
    assert {"LAMP_B1_LINE", "LAMP_B2_LINE"} <= case_clamped
    for net in ("LAMP_B1_24V", "LAMP_B2_24V", "MOTOR_M24V", "BRAKE1", "BRAKE2"):  # a motor's wires are held by its controller to its 24 V
        assert [box.parts[d]["mpn"] for d in box.between(net, "GND", "D") if box.parts[d]["mpn"] != "PMEG6030EP"] == ["SMAJ26A-E3/61"]
    lines = {box.net[(plate, str(n))] for n in range(1, 27) if not box.is_nothing(plate, str(n))} - {"GND", "CHASSIS", "LED_A", "LED_K"}
    assert lines <= case_clamped, lines - case_clamped
    assert [box.parts[d]["mpn"] for d in in_series(box, "24V_IN", "GND", "D")] == ["5.0SMDJ24CA"] * 2


def test_fe_of_the_supply_plug_meets_no_net(box) -> None:
    j = box.refs(sym="859-LP5-103R004")
    assert len(j) == 1
    assert box.is_nothing(j[0], "5")
    assert box.net[(j[0], "1")] == box.net[(j[0], "4")] == "24V_RAW" and box.net[(j[0], "2")] == box.net[(j[0], "3")] == "0V_RAW"
    assert box.net[(j[0], "SH")] == "CHASSIS"


def test_0_v_meets_the_case_at_one_point_only(box) -> None:
    joins = [r for r in box.on("CHASSIS") if box.ends(r) & {"GND", "0V_RAW", "EL_CAMGND", "ER_CAMGND"}
             and box.parts[r]["mpn"] != "ESD2CAN24DBZRQ1" and not r.startswith("J")]
    assert len(joins) == 1 and box.parts[joins[0]]["sym"] == "NetTie_2"


def test_every_io_cables_shield_meets_the_box_and_is_open_at_the_camera(box) -> None:
    for j in box.refs(sym="M8AS-06PFFR-SF8001"):
        assert box.net[(j, "SH")] == "CHASSIS"
    assert "CHASSIS" in box.ends(box.refs(mpn="181-026-213R561")[0])
    text = (ROOT / "docs/hardware/parts.md").read_text()
    assert "shield joined at the box, open at the camera" in text  # the lead's table: how each lead is made


def test_every_fiber_receiver_has_its_pull_up(box) -> None:
    rx = box.refs(mpn="HFBR-2412TZ")
    assert len(rx) == 2
    for r in rx:
        pulls = [ohms(box.parts[x]["value"]) for x in box.between("+3V3", box.net[(r, "6")], "R")]
        assert len(pulls) == 1 and 3.4 / pulls[0] < 0.008
        assert box.net[(r, "2")] not in ("+5V", "+3V3")  # through its own resistor
        assert box.between("+5V", box.net[(r, "2")], "R") and box.between(box.net[(r, "2")], "GND", "C")


def test_the_fibers_are_dark_in_reset(box) -> None:
    fets = {box.net[(r, "3")]: box.net[(r, "1")] for r in box.refs(mpn="AO3400A")}
    tx = box.refs(mpn="HFBR-1414TZ")
    assert len(tx) == 3 and sum(box.parts[r]["dnp"] for r in tx) == 1
    assert {fets[box.net[(r, "3")]] for r in tx} == {"CTRL_LIGHT", "EXP_LIGHT"}
    inv = [r for r in box.on("CTRL_LIGHT", mpn="SN74LVC1G14DBVR")]
    assert len(inv) == 1 and box.net[(inv[0], "2")] == "CTRL_TX" and box.between("+3V3", "CTRL_TX", "R")
    assert box.between("EXP_LIGHT", "GND", "R")


def test_run_pin_driven_only_by_the_reset_circuit_the_supervisor_and_swd(box) -> None:
    pulls_low = {}
    for r, p in box.nodes["RUN"]:
        d = box.parts[r]
        pulls_low.setdefault(d["mpn"] or d["sym"], []).append((r, p))
    assert set(pulls_low) == {"SC1512-A4", "TLV7041DBVR", "RC0603FR-0710KL", "BAT54SLT1G", "RC0603FR-07100RL", "SN74LVC2G17DBVR", "TestPoint"}
    assert len(pulls_low["TLV7041DBVR"]) == 1 and pulls_low["TLV7041DBVR"][0][1] == "1"
    assert [p for _, p in pulls_low["BAT54SLT1G"]] == ["1"]  # the anode: the supervisors pull RUN, RUN never pulls them
    assert box.net[(pulls_low["BAT54SLT1G"][0][0], "3")] == "SUP_N"
    assert {p for _, p in pulls_low["SN74LVC2G17DBVR"]} == {"1"}  # inputs
    assert box.between("RUN", "SWD_RESET", "R") and [box.parts[r]["value"] for r in box.on("SWD_RESET") if r.startswith("J")] == ["RESET BY SWD"]
    assert box.between("+3V3", "RUN", "R")


def test_the_held_break_resets_between_50_and_150_ms_and_never_on_zero_bytes(box) -> None:
    r = ohms(box.parts[box.between("HOLD_LIT", "HOLD_CHG", "R")[0]]["value"])
    c = farads(box.parts[box.between("HOLD_CHG", "GND", "C")[0]]["value"])
    empty = ohms(box.parts[box.between("HOLD_DIS", "HOLD_LIT", "R")[0]]["value"])
    top = ohms(box.parts[box.between("+3V3", "HOLD_REF", "R")[0]]["value"])
    low = ohms(box.parts[box.between("HOLD_REF", "GND", "R")[0]]["value"])
    share = low / (top + low)
    from math import log

    t = -r * c * log(1 - share)
    assert 0.050 < t * 0.9 * 0.85 * 0.97 and t * 1.1 * 1.03 < 0.150  # capacitor, its temperature, resistors and threshold
    # a zero byte at 1 Mbaud: lit 9 us, dark 1 us, emptied through 1k and a diode's 0.6 V; the level where both balance
    v = 0.0
    for _ in range(400_000):
        v += (3.3 - v) * 9e-6 / (r * c)
        v -= max(0.0, v - 0.7) * 1e-6 / (empty * c)
    assert v < 0.8 * 3.3 * share
    comp = box.on("HOLD_CHG", mpn="TLV7041DBVR")
    assert len(comp) == 1 and box.net[(comp[0], "4")] == "HOLD_CHG" and box.net[(comp[0], "3")] == "HOLD_REF"


def test_the_supervisor_and_the_reset_force_both_guard_lines_off_through_parts_of_their_own(box) -> None:
    """WELFARE item 2 and 4."""
    watch = {box.pin(r, "VDD"): r for r in box.refs(maker="Texas Instruments") if box.parts[r]["mpn"].startswith("TLV803E")}
    assert set(watch) == {"+3V3", "+5V"}
    assert all(box.pin(r, "RESET") == "SUP_N" and box.pin(r, "GND") == "GND" for r in watch.values())
    used = []
    for way in "AB":
        gate = [r for r in box.on(f"GUARDS_OK_{way}", mpn="SN74LVC1G08DBVR") if box.net[(r, "4")] == f"GUARDS_OK_{way}"]
        assert len(gate) == 1
        sources = set()
        for pin in ("1", "2"):  # both must be high
            net = box.net[(gate[0], pin)]
            buf = box.on(net, mpn="SN74LVC2G17DBVR")
            assert len(buf) == 1
            sources.add(box.net[(buf[0], {"6": "1", "4": "3"}[next(p for r, p in box.nodes[net] if r == buf[0])])])
            used.append(buf[0])
        assert sources == {"RUN", "SUP_N"}
        used.append(gate[0])
        for r, p in box.nodes[f"GUARDS_OK_{way}"]:  # nothing else drives it: gates' and guards' inputs only
            assert not r.startswith("U") or r == gate[0] or p in {"SN74LVC1G123DCUR": "3"}.get(box.parts[r]["mpn"], GATES.get(box.parts[r]["mpn"], ("",))[0])
        assert [ohms(box.parts[r]["value"]) for r in box.between(f"GUARDS_OK_{way}", "GND", "R")] == [8200]
    assert len(set(used)) == 4  # two packages a way, none shared


def test_every_lamp_and_relay_pin_is_held_low(box) -> None:
    """WELFARE items 2 and 4: with the MCU in reset, dead or missing they are all off."""
    pins = tomllib.loads((BOX / "pinmap.toml").read_text())["gpio"]
    held = [n for n in pins if re.match(r"ALIVE_|MOTOR_RELAY|LAMP_.*_(TRIG|SUPPLY|STEADY|LEVEL)$", n)]
    assert len(held) == 13
    for net in held:
        assert [ohms(box.parts[r]["value"]) for r in box.between(net, "GND", "R")] == [8200], net
        assert not box.between("+3V3", net, "R")


def test_the_hand_switch_cuts_the_lamps_and_the_motors_supply_itself(box) -> None:
    """WELFARE items 2 and 4: from +24V to +24V_LM leads one way, the switch's contact; and the MCU can see it but not feed it."""
    assert [r for r in box.on("+24V") if "+24V_LM" in box.ends(r)] == []
    way, = box.between("+24V", "24V_HS")
    assert box.parts[way]["mpn"] == "WSL2512R0220FEA" and set(box.on("24V_HS")) - {way} == set(box.on("24V_HS")) & set(box.on("+24V_LM"))
    bridges = [r for r in box.on("24V_HS") if "+24V_LM" in box.ends(r)]
    assert sorted(box.parts[r]["value"] for r in bridges) == ["HAND SWITCH", "S6A"]
    sw = next(r for r in bridges if r.startswith("SW"))
    assert box.pin(sw, "A_IN") == "24V_HS" and box.pin(sw, "A_ON") == "+24V_LM"
    assert {box.pin(sw, "B_IN"), box.pin(sw, "B_ON")} == {"HANDSW_P", "GND"}  # closed = on, so a broken wire reads "off"
    assert box.between("+3V3", "HANDSW_P", "R") and box.between("HANDSW_P", "HANDSW_ON_N", "R") and not box.between("+3V3", "HANDSW_ON_N", "R")
    # all that the MCU's pin could feed back, through the divider into what empties the branch: under 2 V, and no lamp, driver or relay starts there
    up, empties = (ohms(box.parts[box.between("+24V_LM", x, "R")[0]]["value"]) for x in ("V24_LM_SENSE", "GND"))
    assert 3.4 * empties / (up + empties) < 2
    fifteen = next(r for r in box.refs(mpn="LMR36015SFBRNXR") if box.pin(r, "PG") == "PG15_N")
    ahead = {n: next(r for r in box.on(n) if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1") for n in ("24V_S5", "24V_S15")}
    assert box.pin(ahead["24V_S15"], "VS") == "+24V_LM" and box.between("24V_S15", "24V_D15", "D") and box.between("24V_D15", box.net[(fifteen, "2")], "L")  # the eye lamp's 15 V comes from behind the switch
    five = next(r for r in box.refs(mpn="LMR36015SFBRNXR") if box.pin(r, "PG") == "PG5_N")
    assert box.pin(ahead["24V_S5"], "VS") == "+24V" and box.between("24V_S5", "24V_D5", "D") and box.between("24V_D5", box.net[(five, "2")], "L")  # the cameras' triggers and the MCU go on


@pytest.mark.parametrize("loop", ["LOOP_SIG", "LOOP_MOTOR"])
def test_a_missing_shorted_or_wrong_coding_resistor_reads_not_ok(box, loop) -> None:
    """WELFARE items 2 and 4. 0 Ohm: shorted; a billion: missing, a broken wire or no plug."""
    top, mid, low = (ohms(box.parts[box.between(a, b, "R")[0]]["value"]) for a, b in
                     (("+3V3", f"{loop}_HIGH"), (f"{loop}_HIGH", f"{loop}_LOW"), (f"{loop}_LOW", "GND")))
    total = top + mid + low
    window = (3.3 * low / total, 3.3 * (low + mid) / total)
    feed = ohms(box.parts[box.between("+3V3", f"{loop}_P", "R")[0]]["value"])
    at = {plug: 3.3 * plug / (plug + feed) for plug in (0.0, 1e3, 4.7e3, 9.9e3, 10.1e3, 22e3, 1e9)}
    assert [window[0] < v < window[1] for v in at.values()] == [False, False, False, True, True, False, False]
    u = box.on(f"{loop}_OK", mpn="TLV7041DBVR")
    assert {(box.net[(r, "3")], box.net[(r, "4")]) for r in u} == {(f"{loop}_HIGH", loop), (loop, f"{loop}_LOW")}


def test_every_capacitor_across_24_v_has_soft_ends(box) -> None:
    """The lab's rule of 2026-12-27; and none across a camera's output, and none alone before the electronic fuse."""
    import box_lib

    soft = {mpn for mpn, _ in box_lib.SOFT.values()}
    seen = 0
    for ref, d in box.parts.items():
        if ref.startswith("C") and box.ends(ref) & box_lib.V24:
            seen += 1
            assert d["mpn"] in soft or d["mpn"] == box_lib.BULK[2], f"{ref} {d['mpn']} on {sorted(box.ends(ref))}"
            assert not box.ends(ref) & {f"CAM{i}_{n}" for i in CAMERAS for n in ("24V", "SW24V")}
            assert not box.ends(ref) & {"GND", "0V_RAW"}, ref  # never one alone
    assert seen >= 16
    # and the list of 24 V nets misses none: every net that a 24 V part's supply pin or coil joins to one of them
    assert {n for n in box.nodes if (re.search("24V", n) and not n.endswith(("_CL", "_RETRY", "_LIFT", "_AWAKE", "_ASK")) and not n.startswith("24VM_")) or n in ("BRAKE1", "BRAKE2")} == box_lib.V24


# --------------------------------------------------------------------------------------------------
# WELFARE items 2 and 4: the ways off, worked out on the netlist
# --------------------------------------------------------------------------------------------------

GATES = {"SN74LVC1G08DBVR": (("1", "2"), "4", all), "SN74AHCT1G08DBVR": (("1", "2"), "4", all), "SN74LVC1G11DBVR": (("1", "3", "6"), "4", all),
         "SN74LVC1G32DBVR": (("1", "2"), "4", any)}
#: What has to be true at once for a lamp to be lit: the net of way A, and of way B
WAYS = {"eye lamp": ("LEVEL_PWM", "E15V_ON"), "behavior lamp 1": ("LAMP_B1_5V", "LAMP_B1_SW_ON"), "behavior lamp 2": ("LAMP_B2_5V", "LAMP_B2_SW_ON")}


def logic(box: Net, given: dict[str, bool], edges: set[str], stuck: str = "") -> dict[str, bool]:
    """Every gate's and guard's output. `given`: nets that something else drives; `edges`: pins that move; `stuck`: a part whose outputs are all high."""
    at = dict(given)
    for _ in range(30):
        new = dict(at)
        for r, d in box.parts.items():
            if d["mpn"] in GATES:
                ins, out, rule = GATES[d["mpn"]]
                if box.net[(r, out)] in given:
                    continue
                new[box.net[(r, out)]] = r == stuck or rule(at.get(box.net[(r, p)], False) for p in ins)
            elif d["mpn"] == "SN74LVC1G123DCUR":
                assert box.net[(r, "1")] == "GND"
                new[box.net[(r, "5")]] = r == stuck or (at.get(box.net[(r, "3")], False) and box.net[(r, "2")] in edges)
        if new == at:
            return at
        at = new
    raise AssertionError("the logic does not settle")


PINS_HIGH = {n: True for b in "12" for n in (f"LAMP_B{b}_TRIG", f"LAMP_B{b}_STEADY", f"LAMP_B{b}_SUPPLY", f"LAMP_B{b}_ON", f"LAMP_B{b}_RUN", f"LAMP_B{b}_IN_TIME")}
PINS_HIGH |= {"LAMP_E_LEVEL": True, "LAMP_E_SUPPLY": True, "MOTOR_RELAY": True}
WELL = {"GUARDS_OK_A": True, "GUARDS_OK_B": True, "LOOP_SIG_OK": True, "LOOP_MOTOR_OK": True}
ALIVE = {"ALIVE_E", "ALIVE_B", "ALIVE_S", "ALIVE_M"}


def lit(at: dict[str, bool]) -> set[str]:
    return {lamp for lamp, ways in WAYS.items() if all(at[w] for w in ways)}


def test_everything_can_be_on_when_all_is_well(box) -> None:
    at = logic(box, PINS_HIGH | WELL, ALIVE)
    assert lit(at) == set(WAYS) and at["MOTOR_ON"]


def test_no_edges_no_light_and_no_motor_whatever_the_pins_rest_at(box) -> None:
    at = logic(box, PINS_HIGH | WELL, set())
    assert not any(at[w] for ways in WAYS.values() for w in ways) and not at["MOTOR_ON"]


def test_supervisor_and_run_force_every_guard_off(box) -> None:
    at = logic(box, PINS_HIGH | WELL | {"GUARDS_OK_A": False, "GUARDS_OK_B": False}, ALIVE)
    assert not any(at[w] for ways in WAYS.values() for w in ways) and not at["MOTOR_ON"]
    assert all(at[n] is False for n in at if n.startswith("GUARD_"))


@pytest.mark.parametrize("cause", ["the program hangs", "a reset"])
def test_no_single_part_keeps_a_lamp_lit(box, cause) -> None:
    """Each part in turn has all its outputs high, a one-shot and a comparator too (PINS_HIGH has those already): each lamp still has a way off."""
    well, edges = (WELL, set()) if cause == "the program hangs" else ({**WELL, "GUARDS_OK_A": False, "GUARDS_OK_B": False}, ALIVE)
    parts = [r for r in box.parts if r.startswith("U")]
    assert len(parts) > 80
    for r in parts:
        broken = dict(well)
        if cause == "a reset":  # a part of the reset sheet that fails says "well" on the one path it stands in
            for way in "AB":
                if any(box.parts[r]["sheet"] == "reset" and n in (f"GUARDS_OK_{way}", f"RUN_S{way}", f"SUP_S{way}") for n in box.ends(r)):
                    broken[f"GUARDS_OK_{way}"] = True
        assert lit(logic(box, PINS_HIGH | broken, edges, r)) == set(), f"{r} {box.parts[r]['mpn']}"


def test_the_two_ways_off_have_a_guard_each_in_packages_of_their_own(box) -> None:
    guard = {box.net[(r, "5")]: r for r in box.refs(mpn="SN74LVC1G123DCUR")}
    assert set(guard) == {"GUARD_EA", "GUARD_EB", "GUARD_BA", "GUARD_BB", "GUARD_BS", "GUARD_M"} and len(set(guard.values())) == 6
    assert {g: box.net[(r, "2")] for g, r in guard.items()} == {"GUARD_EA": "ALIVE_E", "GUARD_EB": "ALIVE_E", "GUARD_BA": "ALIVE_B",
                                                              "GUARD_BB": "ALIVE_B", "GUARD_BS": "ALIVE_S", "GUARD_M": "ALIVE_M"}
    for g, r in guard.items():
        rc = [n for n in box.ends(r) if n.endswith("_RC")][0]
        t = ohms(box.parts[box.between("+3V3", rc, "R")[0]]["value"]) * farads(box.parts[box.between(rc, rc[:-3] + "_C", "C")[0]]["value"])
        assert 0.020 < t * 0.99 * 0.9 * 0.85 and t * 1.1 * 1.1 * 1.01 < 0.050, g  # the guard's 20 to 50 ms over the chip's and the parts' limits
        assert [ohms(box.parts[x]["value"]) for x in box.between(g, "GND", "R")] == [8200]


def test_no_edge_for_the_behavior_lamps_reaches_the_eye_lamps_guards(box) -> None:
    assert lit(logic(box, PINS_HIGH | WELL, ALIVE - {"ALIVE_E"})) == {"behavior lamp 1", "behavior lamp 2"}
    assert lit(logic(box, PINS_HIGH | WELL, ALIVE - {"ALIVE_B"})) == {"eye lamp"}
    assert box.on("ALIVE_E", mpn="SN74LVC1G123DCUR") and not set(box.on("ALIVE_E", mpn="SN74LVC1G123DCUR")) & set(box.on("ALIVE_B", mpn="SN74LVC1G123DCUR"))


def test_the_signal_plugs_loop_holds_off_eye_lamp_and_motors_the_motor_plugs_the_motors_only(box) -> None:
    at = logic(box, PINS_HIGH | WELL | {"LOOP_SIG_OK": False}, ALIVE)
    assert not at["LEVEL_PWM"] and not at["E15V_ON"] and not at["MOTOR_ON"] and lit(at) == {"behavior lamp 1", "behavior lamp 2"}
    at = logic(box, PINS_HIGH | WELL | {"LOOP_MOTOR_OK": False}, ALIVE)
    assert not at["MOTOR_ON"] and lit(at) == set(WAYS)  # that plug may be out while recording


def test_held_on_needs_its_own_pin_and_guard(box) -> None:
    after = {f"LAMP_B{b}_{n}": False for b in "12" for n in ("RUN", "IN_TIME")}  # the one-shot's time is over
    assert logic(box, PINS_HIGH | WELL | after, ALIVE)["LAMP_B1_5V"]
    assert not logic(box, PINS_HIGH | WELL | after | {"LAMP_B1_STEADY": False}, ALIVE)["LAMP_B1_5V"]
    assert not logic(box, PINS_HIGH | WELL | after, ALIVE - {"ALIVE_S"})["LAMP_B1_5V"]
    assert logic(box, PINS_HIGH | WELL, ALIVE - {"ALIVE_S"})["LAMP_B1_5V"]  # flashes go on without it


def test_a_lamps_line_is_low_while_its_supply_is_off(box) -> None:
    for b, other in ("12", "21"):
        at = logic(box, PINS_HIGH | WELL | {f"LAMP_B{b}_ON": False}, ALIVE)
        assert not at[f"LAMP_B{b}_5V"] and at[f"LAMP_B{other}_5V"]
        r1, r2 = (ohms(box.parts[box.between(x, y, "R")[0]]["value"]) for x, y in ((f"LAMP_B{b}_24V", f"LAMP_B{b}_SENSE"), (f"LAMP_B{b}_SENSE", "GND")))
        assert 28.0 * r2 / (r1 + r2) < 5.5 and 20 * r2 / (r1 + r2) > 2.3  # high at any allowed supply, and never too much for the gate


def test_every_flash_passes_the_one_shot_and_its_times_hold(box) -> None:
    from math import log

    def r(a: str, b: str) -> float:
        return ohms(box.parts[box.between(a, b, "R")[0]]["value"])
    for p in ("LAMP_B1", "LAMP_B2"):
        want = [r_ for r_ in box.on(f"{p}_WANT", mpn="SN74LVC1G32DBVR")][0]
        assert {box.net[(want, "1")], box.net[(want, "2")]} == {f"{p}_FLASH", f"{p}_HOLD"}
        c = farads(box.parts[box.between(f"{p}_RAMP", "GND", "C")[0]]["value"])
        rc = r("+3V3", f"{p}_RAMP") * c
        short = r(f"{p}_SHORT", "GND") / (r(f"{p}_SHORT", "GND") + r("+3V3", f"{p}_SHORT"))
        up, down, back = r("+3V3", f"{p}_LONG"), r(f"{p}_LONG", "GND"), r(f"{p}_LONG", f"{p}_CLR_N")
        over = 1 / (1 / up + 1 / (back + r("+3V3", f"{p}_CLR_N")))
        high = down / (down + over)
        under = 1 / (1 / down + 1 / back)
        left = under / (under + up)
        off = 0.008 / 3.2  # the comparator's offset

        def t(level: float, start: float = 0.0) -> float:
            return rc * log((1 - start) / (1 - level))
        flash = t(short - off) * 0.948, t(short + off) * 1.052
        assert 1.05e-3 < flash[0] and 1.15e-3 < flash[0] and flash[1] < 1.40e-3
        wait = t(high - off, left + off) * 0.948, t(high + off) * 1.052
        assert 8.0e-3 < wait[0] and wait[1] < 9.8e-3
        assert flash[1] / wait[0] < 0.175
        ff = box.on(f"{p}_CLR_N", mpn="SN74LVC1G74DCUR")[0]
        assert [box.net[(ff, x)] for x in "12567"] == [f"{p}_TRIG", "+3V3", f"{p}_RUN", f"{p}_CLR_N", "+3V3"] and box.net[(ff, "3")] == f"{p}_REST"
        q = [x for x in box.on(f"{p}_REST", mpn="BSS138")][0]
        assert box.net[(q, "3")] == f"{p}_DIS" and box.net[(q, "2")] == "GND"  # empties it to 0 V: a diode would stop above `left`


def test_level_cannot_exceed_the_5v_rail(box) -> None:
    gate, buf = box.on("LEVEL_PWM", mpn="SN74AHCT1G08DBVR")[0], box.refs(mpn="TLV9061IDBVR")[0]
    assert box.net[(gate, "5")] == box.net[(buf, "5")] == "LEVEL_5V"
    ref = [r for r, p in box.nodes["LEVEL_5V"] if r.startswith("U") and r not in (gate, buf)]
    assert [box.parts[r]["mpn"] for r in ref] == ["REF5050ID"] and box.net[(ref[0], "2")] == "LEVEL_15V" and box.net[(ref[0], "6")] == "LEVEL_5V"
    assert 5 * (1 + 0.0005 + 3e-6 * 60 + 100e-6) < 5.005  # accuracy, 60 K, aging and load
    assert not any("+5V" in box.ends(x) for x in box.on("LEVEL_5V"))
    assert box.net[(buf, "4")] == box.net[(buf, "1")] == "LEVEL_BUF"  # a follower: gain 1
    assert box.between("LEVEL_OUT", "GND", "R")
    top, low = (ohms(box.parts[box.between(a, b, "R")[0]]["value"]) for a, b in (("LEVEL_OUT", "LEVEL_RB"), ("LEVEL_RB", "GND")))
    assert 5.25 * low / (top + low) < 3.3


def test_every_lamps_power_comes_from_the_one_dc_input_through_the_hand_switch(box) -> None:
    for b in "12":
        sw = next(r for r in box.on(f"LAMP_B{b}_SW24V") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
        limit = box.on(f"LAMP_B{b}_OUT24V", mpn="TPS26600RHFR")
        assert box.pin(sw, "VS") == "+24V_LM" and box.between(box.pin(sw, "IN"), f"LAMP_B{b}_SW_ON", "R")
        assert len(limit) == 1 and box.net[(limit[0], "8")] == f"LAMP_B{b}_SW24V"  # a current limit apart from its switch, another type
        amps = 12 / (ohms(box.parts[box.between(f"LAMP_B{b}_ILIM", f"LAMP_B{b}_RTN", "R")[0]]["value"]) / 1e3)
        assert 0.85 < amps * 0.94 and amps * 1.06 < 1.0  # holds, and does not trip
    e = next(r for r in box.on("E15V_SW") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
    assert box.pin(e, "VS") == "+15V" and behind_10k(box, box.pin(e, "IN")) == "E15V_ON"


def test_led_current_and_the_drivers_15_v_pass_the_second_limits_board(box) -> None:
    pair = {"LAMP'S PAIR", "PLATE: SIGNALS"}  # from the limit's own plug straight to the plate; nothing else here touches it
    assert {box.parts[r]["value"] for r in box.on("LED_A")} == {box.parts[r]["value"] for r in box.on("LED_K")} == pair
    power, signals = box.refs(value="LIMIT: POWER")[0], box.refs(value="LIMIT: SIGNALS")[0]
    assert [box.net[(power, str(n))] for n in range(1, 5)] == ["E15V_SW", "GND", "GND", "E15V_LATCH"]
    assert [box.net[(signals, str(n))] for n in range(1, 13)] == [
        "LIM_CLEAR", "GND", "LIM_FULL", "GND", "LIM_I_LED", "GND", "LIM_THR", "GND", "LIM_OVER_N", "LIM_HOLD_N", "LIM_OK", "LIM_HOT_N"]
    # that board's 3.3 V regulator shorted through puts 15 V, 19 for a moment, on any of these: no pin but behind a resistor and a clamp to our rails
    inside = {"LIM_CLEAR": "LED_LIMIT_CLEAR", "LIM_FULL": "LED_LIMIT_FULL", "LIM_I_LED": "I_LED", "LIM_THR": "LED_LIMIT_THR", "LIM_OVER_N": "LED_LIMIT_OVER_N",
              "LIM_HOLD_N": "LED_LIMIT_HOLD_N", "LIM_OK": "LED_OK", "LIM_HOT_N": "LED_LIMIT_HOT_N"}
    for wire, net in inside.items():
        assert [r for r in box.on(wire) if r[0] in "UQD"] == [], wire
        series, = box.between(wire, net, "R")
        assert (19.1 - 3.3) / ohms(box.parts[series]["value"]) < 0.02
        assert [{box.net[(d, p)] for p in "12"} for d in box.on(net) if box.parts[d]["sym"] == "BAT54S"] == [{"GND", "+3V3"}], net
        assert (box.between(wire, "GND", "R") or box.between(net, "GND", "R")) and not box.between("+3V3", net, "R") and not box.between("+3V3", wire, "R")  # a cut wire reads as a fault, and lowers the threshold
    assert sum((19.1 - 3.3) / ohms(box.parts[box.between(w, n, "R")[0]]["value"]) for w, n in inside.items()) < 0.045
    # Yes and no, that board: 1.8k up, 820 in series, 1 %, its 3.3 V 3 % low, ours 3 % high; SN74HC165: 0.7 and 0.3 of its supply, 1 uA; the clamp's leak, 10 uA taken
    for wire in ("LIM_OVER_N", "LIM_HOLD_N", "LIM_OK", "LIM_HOT_N"):
        assert box.on(inside[wire], sym="74HC165")
        down, series = (ohms(box.parts[box.between(wire, x, "R")[0]]["value"]) for x in ("GND", inside[wire]))
        yes = 3.3 * 0.97 * down * 0.99 / (down * 0.99 + 2620 * 1.01) - 11e-6 * (2620 + series)
        assert yes > 0.7 * 3.3 * 1.03 + 0.3 and (down + series) * 11e-6 < 0.3 * 3.3 * 0.97 - 0.3, wire
    amps = 2000 / ohms(box.parts[box.between("E15V_SW_CL", "GND", "R")[0]]["value"])
    assert amps * 0.85 > 15 / 15 and amps * 1.15 < 1.5 - 0.05  # over the driver's 15 VA, under what the converter gives
    assert [box.parts[r]["mpn"] for r in box.between("E15V_FEED", "E15V_LATCH", "F")] == ["MF-NSMF012-2"]
    # its thyristor shorts that branch if a rail there rises: enough current to open the fuse, and less than the converter gives, so our 15 V stay up
    ahead = ohms(box.parts[box.between("+15V", "E15V_FEED", "R")[0]]["value"])
    assert 15.75 / (ahead + 2.2 + 1.35) < 1.5 and 14.25 / (ahead + 2.2 + 8.5) > 2 * 0.29


def test_contact_4_of_a_behavior_lamps_plug_stays_empty(box) -> None:
    """WELFARE item 2: on a bare Thorlabs unit the matching pin is the LED's minus; a wire there could light a loose LED."""
    for j in box.refs(mpn="54-00354"):
        assert [box.net[(j, n)] for n in "35"] == ["GND", "GND"] and box.is_nothing(j, "4")
        plug = next(r for r in box.on(box.net[(j, "1")]) if box.parts[r]["value"].startswith("LAMP "))
        lead = {"1": "1", "2": "4", "3": "2", "5": "3"}  # the lead between them, contact of the socket on the case: contact of the plug on the board
        assert all(box.net[(j, a)] == box.net[(plug, b)] for a, b in lead.items()) and len(set(lead.values())) == 4


def test_the_leds_number_has_a_line_of_its_own_that_stands_the_lamps_voltage(box) -> None:
    """WELFARE item 2: one wire and its 0 V in the signal plug, away from the LED's pair; a strand of the pair on it harms no pin."""
    j = box.refs(mpn="181-026-213R561")[0]
    assert box.net[(j, "15")] == "LED_ID_P" and box.net[(j, "24")] == "LED_ID_GND"
    assert [sum(box.net[(j, str(n))] == net for n in range(1, 27)) for net in ("LED_A", "LED_K")] == [2, 2]
    assert len(box.between("LED_ID_P", "LED_ID_P_C", "F")) == 1
    assert [box.parts[d]["mpn"] for d in box.between("LED_ID_P_C", "GND", "D")] == ["SMAJ5.0A-E3/61"]
    up, series = (ohms(box.parts[box.between(a, "LED_ID_P_C", "R")[0]]["value"]) for a in ("+3V3", "LED_ID"))
    assert 3.47 * series / (series + up) < 0.3 and 3.47 / up < 0.004  # our low is low for the chip, and the chip can pull it low
    assert (9.2 - 3.3) / series < 0.05 and "LED_ID" in {box.net[(d, "3")] for d in box.refs(sym="BAT54S")}


def test_the_chip_in_the_leds_plug_meets_our_0_v_only_while_the_driver_has_no_supply(box) -> None:
    """WELFARE item 2: its 0 V may be the LED's minus. Joined while lit, the lamp's current could pass the driver's own measurement by."""
    ways = [r for r in box.on("LED_ID_GND") if not r.startswith(("J", "D"))]
    link = [r for r in ways if r.startswith("R")]
    gate = [r for r in ways if r.startswith("Q")]
    assert len(ways) == 2 and box.parts[link[0]]["dnp"] and box.ends(link[0]) == {"LED_ID_GND", "GND"}
    assert [box.net[(gate[0], n)] for n in "123"] == ["LED_ID_JOIN", "GND", "LED_ID_GND"]
    off = [q for q in box.on("LED_ID_JOIN", mpn="BSS138") if q != gate[0]]
    assert [box.net[(off[0], n)] for n in "123"] == ["LED_ID_OFF", "GND", "LED_ID_JOIN"]
    a, b = (ohms(box.parts[box.between(x, "LED_ID_OFF", "R")[0]]["value"]) for x in ("E15V_SW", "GND"))
    assert 1.5 * (a + b) / b < 3.1 and 15.75 * b / (a + b) < 20  # open from under the LED's own voltage on; the gate stands 20 V


def test_a_behavior_camera_never_gets_30_v(box) -> None:
    """Basler: 'a maximum of 30 VDC must not be exceeded'. All tolerances at their worst together, and the 14 us in which the input is still open."""
    top, low = (box.parts[box.between(a, b, "R")[0]] for a, b in (("24V_IN", "IN_OVP"), ("IN_OVP", "GND")))
    assert top["mpn"].startswith("RT0603BRD") and low["mpn"].startswith("RT0603BRD")
    off = 0.001 + 25e-6 * 60  # 0.1 %, and 25 ppm/K over 60 K
    r1, r2 = ohms(top["value"]) * (1 + off), ohms(low["value"]) * (1 - off)
    steady = 1.224 * (r1 + r2) / r2 + 150e-9 * r1
    amps = 2 * 18e3 / ohms(box.parts[box.between("IN_ILIM", "GND", "R")[0]]["value"]) * 1.07
    assert [box.parts[r]["mpn"] for r in in_series(box, "+24V", "GND", "C") if box.parts[r]["sym"] == "C_Polarized"] == ["EKYA350ELL102MK20S"] * 2
    surge = amps * (14e-6 / (0.8 * 500e-6) + 0.04)
    late = 0.02 * (r1 + r2) / r2  # the sheet's delay counts from 20 mV over the threshold
    assert steady < 28.0 and steady + surge + late < 29.3
    # and from below: a good brick, 24 V and 5 % more, is never cut off
    assert 1.176 * (ohms(top["value"]) * (1 - off) / (ohms(low["value"]) * (1 + off)) + 1) - 150e-9 * r1 > 25.2 + 0.8


def test_the_input_carries_everything_at_once_and_lets_go_before_the_brick(box) -> None:
    """COMPUTED at the 160 W brick's lowest, 24 V less 3 %: two lamps steady at their limit's most, eight cameras, the eye lamp's driver at its most, a motor."""
    lamps = 2 * 12e3 / ohms(box.parts[box.between("LAMP_B1_ILIM", "LAMP_B1_RTN", "R")[0]]["value"]) * 1.06
    recording = lamps + (8 * 5.8 + 5 + 15 / 0.9) / 23.2
    limit = 18e3 / ohms(box.parts[box.between("IN_ILIM", "GND", "R")[0]]["value"])
    assert recording + 6 / 23.2 < 0.93 * limit * 0.96  # 4 % left even then
    assert limit * 1.07 < 1.05 * 160 / 24 and 4.17 < recording  # the box gives way before the brick; a 100 W one is too small
    fuse, = box.refs(sym="Fuse")
    assert box.parts[fuse]["mpn"] == "0453007.MR" and limit * 1.07 < 7
    assert 2 * limit * 1.07 * 27.9e-6 * ohms(box.parts[box.between("IMON24", "GND", "R")[0]]["value"]) * 1.05 < 3.3


def test_no_4_pin_m8_anywhere_and_24_v_leaves_on_four_kinds_of_plug_only(box) -> None:
    """The lamps' bare LED units end in a male 4-pin M8 without any limit of their own: 24 V must never be on one."""
    allowed = {"M8AS-06PFFR-SF8001", "54-00354", "859-LP5-103R004", "S6A"}
    live = {"+24V", "+24V_LM", "24V_RAW", "24V_IN"} | {f"CAM{i}_{n}" for i in CAMERAS for n in ("24V", "SW24V")} | {f"LAMP_B{b}_{n}" for b in "12" for n in ("24V", "R24V", "S24V", "OUT24V", "SW24V")}
    for r, p in box.parts.items():
        assert not re.search(r"M8\w*-0?4", p["mpn"] + p["value"] + p["fp"]), r
        if r.startswith("J") and box.ends(r) & live:
            assert p["mpn"] in allowed or p["fp"].startswith(("Connector_Phoenix_MC:", "Connector_JST:JST_VH")), (r, p["mpn"])  # the others: on the board, inside the case


def test_a_camera_may_be_plugged_in_live(box) -> None:
    """SIMULATED: under 30 V at the camera whatever its capacitor, with leads of 1 to 10 m, and with a contact that bounces."""
    import hot_plug

    for i in CAMERAS:
        both = [ohms(box.parts[r]["value"]) for r in box.between(f"CAM{i}_SW24V", f"CAM{i}_24V", "R")]
        assert both == [22, 22]
        assert [ohms(box.parts[r]["value"]) for r in box.between("+24V", f"CAM{i}_F24V", "R")] == [1]
        assert box.parts[box.between(f"CAM{i}_SW24V_CL", "GND", "R")[0]]["value"] == "4.02k"
    ohm = 12 * 0.99
    brick, failing = 25.2, 27.9
    for m in (1, 2, 3, 5, 10):
        assert hot_plug.highest(brick, ohm, m, 1e-6) < 30 and hot_plug.highest(failing, ohm, m, 1e-6) < 30
        if m <= 5:  # and without the switch's help
            assert hot_plug.highest(brick, ohm, m, None) < 29
        assert all(hot_plug.highest(brick, ohm, m, 1e-6, bounces=5, seed=k) < 30 for k in range(3))
    assert hot_plug.highest(brick, 0, 3, 1e-6) > 30  # without the resistors it isn't so
    # and the camera keeps its 12 V: lowest supply that stays on, longest and thinnest lead (0.14 mm2), 5.2 W; the switch's least limit
    volts, r = 1.09 * 18 * 0.995, 12 * 1.01 + 0.5 + 10 * 0.26
    at_camera = (volts + (volts**2 - 4 * r * 5.2) ** 0.5) / 2
    assert at_camera > 13 and 5.2 / at_camera < 0.8 * 2500 / 4020 * 0.8
    assert (0.8 * 2500 / 4020 * 1.2) ** 2 * 12 / 2 < 2.2  # W in each of the two, for as long as a fault lasts just under the limit


def test_the_lamps_branch_is_good_for_any_limit_up_to_1_5_a(box) -> None:
    for b in "12":
        r, = box.between(f"LAMP_B{b}_ILIM", f"LAMP_B{b}_RTN", "R")
        assert "1206" in box.parts[r]["fp"]  # changed by hand
        ahead = 2000 / ohms(box.parts[box.between(f"LAMP_B{b}_SW24V_CL", f"LAMP_B{b}_SW24V_LIFT", "R")[0]]["value"])
        assert ahead * 0.9 > 1.5 * 1.09
        assert 1.5 * 1.09 * 20 * ohms(box.parts[box.between(f"LAMP_B{b}_OUT24V", f"LAMP_B{b}_S24V", "R")[0]]["value"]) < 3.3


def test_a_lamps_current_is_read_finely_enough_to_miss_a_lost_limit_never(box) -> None:
    """WELFARE ITEM 2, COMPUTED, 5 to 60 C, nothing calibrated: 0.81 A at most is right, 0.87 A and more is a lost limit. TI SBOSAK1A, SBAS804G, Vishay 30100,
    RP2350 table 1685 (9 effective bits; its linearity isn't published, so the whole of one such step is counted as an error)."""
    for b in "12":
        p = f"LAMP_B{b}"
        shunt, = box.between(f"{p}_OUT24V", f"{p}_S24V", "R")
        amp, = box.on(f"{p}_I", mpn="INA299A1IDBVR")
        assert [box.net[(amp, n)] for n in "345621"] == [f"{p}_OUT24V", f"{p}_S24V", "GND", f"{p}_AMP", "GND", f"{p}_I"]
        assert box.parts[shunt]["mpn"] == "WSL2512R1000DEA"
        ohm = ohms(box.parts[shunt]["value"])
        out, = box.between(f"{p}_I", f"I_{p}", "R")

        def off(amps: float) -> list[float]:
            volts = amps * ohm * 20
            return [0.5 + 75e-4 * 35, 0.25 + 10e-4 * 35, 100 * (200e-6 + 24 * 1e-5 * 0.316) / (amps * ohm), 0.05 + 6e-4 * 35,
                    100 * 3.3 / 2**9 / volts, 50 * ohms(box.parts[out]["value"]) / 100e3]  # the last: 0 to 1 % less, the program adds the half
        assert sum(x * x for x in off(0.7)) ** 0.5 < 1.2 and sum(off(0.7)) < 2.8  # %
        assert 0.81 * (1 + sum(off(0.81)) / 100) < 0.87 * (1 - sum(off(0.87)) / 100) - 0.01
        assert 2 * 0.95 * ohm < 0.2
    ref, = box.refs(mpn="REF3433TIDBVR")
    mcu, = box.refs(mpn="SC1512-A4")
    assert box.net[(ref, "6")] == box.net[(mcu, "59")] == "ADC_3V3" and box.net[(ref, "4")] == "ADC_REF_IN"


def test_a_spoiled_amplifier_or_reference_lifts_no_rail(box) -> None:
    """WELFARE ITEM 2: any two pins shorted inside. 24 V then stand at the amplifier's output or supply; the light only falls, for its inputs lie behind the limiter."""
    bleed, = [r for r in box.between("+3V3", "GND", "R") if ohms(box.parts[r]["value"]) < 1e3]
    takes = 3.27 / ohms(box.parts[bleed]["value"])
    for b in "12":
        p = f"LAMP_B{b}"
        assert [r for r in box.on(f"{p}_AMP") if r[0] != "#"] and {n for r in box.on(f"{p}_AMP") if r[0] == "R" for n in box.ends(r)} == {f"{p}_AMP", "+5V"}
        feed, = box.between("+5V", f"{p}_AMP", "R")
        out, = box.between(f"{p}_I", f"I_{p}", "R")
        assert clamped(box, f"I_{p}", "1k") and set(box.on(f"{p}_I")) == {out, *box.on(f"{p}_I", mpn="INA299A1IDBVR")}
        assert (24.72 - 3.4) / ohms(box.parts[out]["value"]) < 0.8 * takes and 24.72**2 / ohms(box.parts[out]["value"]) < 0.85 * 0.75
        assert box.parts[out]["mpn"] == "CRCW12061K00FKEAHP"
        assert 4.9 - 0.65e-3 * ohms(box.parts[feed]["value"]) > 2.7 + 0.5 and (24.72 - 4.9) ** 2 / ohms(box.parts[feed]["value"]) < 0.8 * 0.25
        assert (24.72 - 4.9) / ohms(box.parts[feed]["value"]) < takes  # the 3.3 V regulator draws that much from the 5 V for the bleed alone
    into, = box.between("+5V", "ADC_REF_IN", "R")
    assert (5.12 - 3.27 - 0.24) / ohms(box.parts[into]["value"]) < 1.05 * takes and any(box.net[(d, "2")] == "+3V3" and box.net[(d, "3")] == "ADC_3V3" for d in box.on("ADC_3V3", sym="BAT54S"))
    assert 5.12**2 / ohms(box.parts[into]["value"]) > 0 and 4.9 - 5e-3 * ohms(box.parts[into]["value"]) > 3.3 + 0.5


#: What TDK's curves leave of a part at 12 V, half of a pair's 24, with -10 % and 5 % for warmth (sheets of 2017 and 2020)
LEFT_12V = {"CGA5L3X7R1H475K160AE": 4.7e-6 * 0.79 * 0.855, "CGA4J3X7R1H105K125AE": 1e-6 * 0.78 * 0.855}


def test_capacitors_keep_what_their_chips_ask_for(box) -> None:
    def left(net: str) -> float:
        return sum(LEFT_12V.get(box.parts[r]["mpn"], 0) for r in in_series(box, net, "GND", "C")) / 4  # two of each pair, and a pair is half of one
    for net in ("24V_B5", "24V_B15"):
        assert left(net) > 4.7e-6 + 2 * 0.22e-6  # LMR36015: 4.7 uF, and 0.22 at each side
        assert len([r for r in in_series(box, net, "GND", "C") if box.parts[r]["mpn"] == "CGA4J3X7R1H105K125AE"]) == 4
    for b in "12":
        assert left(f"LAMP_B{b}_SW24V") > 0.1e-6 and left(f"LAMP_B{b}_OUT24V") > 0.1e-6  # TPS26600: 0.1 uF at IN and at OUT
    assert left("24V_IN") > 0.1e-6 and left("+24V") > 0.1e-6  # TPS26631
    for rail in ("+3V3", "+5V"):  # TLV803E: 0.1 uF at least, and a 100 nF part may have 0.09
        assert [r for r in box.between(rail, "GND", "C") if box.parts[r]["sheet"] == "reset" and farads(box.parts[r]["value"]) == 1e-6]


def test_the_programs_cut_of_the_input_is_not_fitted_and_would_be_on_without_a_program(box) -> None:
    cut = [r for r in box.on("IN_SHDN_N") if r.startswith("Q")]
    assert len(cut) == 1 and box.parts[cut[0]]["dnp"] and [box.net[(cut[0], n)] for n in "123"] == ["IN_CUT", "GND", "IN_SHDN_N"]
    assert len(box.on("IN_SHDN_N")) == 2 and box.between("IN_CUT", "GND", "R")  # nothing else at the chip's pin: open means on


def test_no_single_part_that_half_shorts_heats_with_the_whole_inputs_power(box) -> None:
    """Across 24 V, up to the branches' own limits, capacitors and clamps are two in series. What is left there: chips, each behind or being a limit."""
    whole = {"24V_RAW", "24V_F", "24V_IN", "24V_DAMP", "24V_FET", "+24V", "+24V_LM", "24V_LM_DAMP", "MOTOR_24V", *(f"CAM{i}_F24V" for i in CAMERAS)}
    alone = {r for n in whole for r in box.on(n) if not r.startswith("J") and len(box.ends(r)) == 2 and box.ends(r) & {"GND", "0V_RAW"} and r[0] in "CDL"}
    assert alone == set(), alone
    assert {box.parts[r]["mpn"] for n in ("+24V", "+24V_LM") for r in box.on(n) if r.startswith("U")} == {"TPS26631RGER", "TPS1H200AQDGNRQ1"}
    most = {"24V_S5": 17, "24V_S15": 37, **{f"CAM{i}_SW24V": 15 for i in CAMERAS}}
    for net, watts in most.items():  # 24 V times the limit's most
        r = ohms(box.parts[box.between(f"{net}_CL", "24V_S15_LIFT" if net == "24V_S15" else "GND", "R")[0]]["value"])
        assert 24 * 2000 / r * (1.2 if 2000 / r < 0.51 else 1.15) < watts, net
    # and none of these limits holds its load back: 5 V at 5 W, 15 V at the driver's 15 VA and the latch's 50 mA, efficiency 0.85 and 0.9, 19.5 V
    assert 0.85 * 2000 / 3300 > 5 / 0.85 / 19.5 and 0.85 * 2000 / 1500 > 1.1 * 15.75 / 0.9 / 19.5


def test_motor_supply_and_brakes_pass_only_through_the_relay(box) -> None:
    """WELFARE item 4."""
    k = box.refs(sym="G5LE-1")[0]
    assert box.net[(k, "1")] == "+24V_LM" and box.net[(k, "3")] == "MOTOR_24V" and box.is_nothing(k, "4")  # 3: open at rest
    assert [r for r in box.on("+24V_LM") if "MOTOR_24V" in box.ends(r)] == [k]
    sw = next(r for r in box.on("MOTOR_M24V") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
    assert box.pin(sw, "VS") == "MOTOR_24V" and box.between(box.pin(sw, "IN"), "MOTOR_ON", "R")  # so a welded contact alone powers nothing
    assert all(box.net[(r, "11")] == "MOTOR_M24V" for r in box.refs(sym="TIC_T500")) and len(box.refs(sym="TIC_T500")) == 3
    for n in "12":
        feed = box.between("MOTOR_M24V", f"BRAKE{n}", "R")
        assert len(feed) == 1 and box.parts[feed[0]]["dnp"]  # empty until a slide has a brake
    q = [r for r in box.on("RELAY_COIL") if r.startswith("Q")]
    assert len(q) == 1 and box.net[(q[0], "1")] == "MOTOR_ON"
    assert box.on("MOTOR_POWER_ON", sym="74HC165") and "MOTOR_SENSE" in box.ends(box.on("MOTOR_POWER_ON", mpn="SN74LVC1G17DBVR")[0])


def test_the_end_switches_stop_the_motors_without_the_program(box) -> None:
    for i in "123":
        tic = box.on(f"M{i}_SWF", sym="TIC_T500")[0]
        assert box.net[(tic, "3")] == f"M{i}_SWF" and box.net[(tic, "4")] == f"M{i}_SWR"
        for way in "FR":
            series = ohms(box.parts[box.between(f"SW{i}{way}_P", f"M{i}_SW{way}", "R")[0]]["value"])
            assert 5.25 * series / (series + 40e3) < 0.8 and 28.0**2 / series < 0.2  # a closed switch reads low; 24 V on the wire heat little
        assert box.on(f"M{i}_RX", sym="TIC_T500") and not {"+3V3", "+5V"} & box.ends(tic)
    shift = box.on("MOTOR_LINE", mpn="SN74AHCT1G08DBVR")[0]
    assert {box.net[(shift, "1")], box.net[(shift, "2")]} == {"MOTOR_TX", "MOTOR_POWER_ON"}  # 5 V, over the 4 V that a Tic needs; low without its power


def test_no_harmful_neighbors_in_the_plates_plugs(box) -> None:
    """Contacts that a bent pin or a stray strand joins. A motor's wire or a brake's touches no switch and no loop, the lamp's pair nothing else."""
    import kicad_pcb as kp

    def near(plug: str, n: int) -> set[int]:
        """By the footprint's own holes: in the plug with 26 contacts the middle row stands half a step to the other side than in the one with 25."""
        spots = {int(k): v[0][:2] for k, v in kp.footprint_pads(*box.parts[plug]["fp"].split(":")).items() if k.isdigit()}
        return {c for c, at in spots.items() if c != n and math.dist(at, spots[n]) < 3.4}
    motors, signals = box.refs(mpn="182-025-213R561")[0], box.refs(mpn="181-026-213R561")[0]
    net = {n: box.net[(motors, str(n))] for n in range(1, 26)}
    hot = [n for n in net if re.match(r"M\d_|BRAKE", net[n])]
    assert len(hot) == 14
    for n in hot:
        assert not {net[c] for c in near(motors, n) if re.match("SW|LOOP", net[c])}, n
    assert {net[c] for c in near(motors, 25)} <= {"GND", "SW3R_P"}
    net = {n: box.net[(signals, str(n))] for n in range(1, 27)}
    pair = {"LED_A", "LED_K"}
    for n in (n for n in net if net[n] in pair):  # the number's 0 V is open while the lamp is lit; its line has a fuse and a clamp
        assert all(net[c] in pair or box.is_nothing(signals, str(c)) or (net[n] == "LED_K" and net[c] in ("LED_ID_P", "LED_ID_GND")) for c in near(signals, n)), n
        if net[n] == "LED_K":  # nor the shell: a strand from the minus to 0 V would lead the lamp's current past the driver's own measurement
            assert n in range(12, 18), n
    # and no plug that holds the pair holds 15 or 24 V at all: there it would go round the lamp's limiter
    for j in {r for net_ in pair for r in box.on(net_) if r[0] == "J"}:
        held = {x for (r, _), x in box.net.items() if r == j}
        assert not [x for x in held if re.search(r"24V|15V|BRAKE|^M\d_[AB]|_LINE", x)], j
    lamp = box.refs(value="LAMP'S PAIR")[0]
    assert [box.net[(lamp, n)] for n in "124"] == ["LED_A", "LED_K", "CHASSIS"] and box.is_nothing(lamp, "3")
    assert (net[2], net[3], net[4]) == ("GND", "LOOP_SIG_P", "GND")


def test_the_table_of_the_plates_contacts_is_the_drawings(box) -> None:
    rows = re.findall(r"^\| (\d+) \| (?:`(\w+)` )?([^|]*) \| (?:`(\w+)` )?([^|]*) \|$", (ROOT / "docs/hardware/parts.md").read_text().split("### Which contact is what")[1].split("**The LED's minus")[0], re.M)
    assert [int(r[0]) for r in rows] == list(range(1, 27))
    for number, signal, said, motor, told in rows:
        for mpn, net, words in (("181-026-213R561", signal, said), ("182-025-213R561", motor, told)):
            j, = box.refs(mpn=mpn)
            if (j, number) not in box.net:
                assert words == "—" and not net
            else:
                assert box.is_nothing(j, number) and words == "empty" if not net else box.net[(j, number)] == net, (j, number)


def test_setup_pins_read_0_with_the_plug_out(box) -> None:
    assert all(box.between(f"SETUP{i}", "GND", "R") and not box.between("+3V3", f"SETUP{i}", "R") for i in range(4))


# --------------------------------------------------------------------------------------------------
# WELFARE items 2 and 4: the faults that would reach both ways off at once (the review of 2026-12-28)
# --------------------------------------------------------------------------------------------------

def test_the_lamps_limiters_keep_their_own_return_apart_from_0_v(box) -> None:
    """TI SLVSDG2G 9.3.5.5: with RTN on GND a reversed input destroys the chip, and a pinched wire to the hand switch reverses it."""
    for b in "12":
        p = f"LAMP_B{b}"
        u, = box.on(f"{p}_OUT24V", mpn="TPS26600RHFR")
        assert {n: box.net[(u, n)] for n in ("10", "12", "15", "25")} == dict.fromkeys(("10", "12", "15", "25"), f"{p}_RTN") and box.net[(u, "17")] == "GND"
        assert [n for n in range(1, 26) if box.net[(u, str(n))] == "GND"] == [17]
        around = [r for r in box.on(f"{p}_RTN") if r != u and not r.startswith("#")]
        assert sorted(box.parts[r]["value"] for r in around) == ["13k", "1u", "402k"] and not any("GND" in box.ends(r) for r in around)
        assert {(box.ends(r) - {f"{p}_RTN"}).pop() for r in around} == {f"{p}_{n}" for n in ("ILIM", "DVDT", "MODE")}
        assert box.net[(u, "13")] == f"{p}_MODE"  # 402k: too hot once, off until its supply has been away (TI, "MODE Pin Configuration")
        assert box.is_nothing(u, "18")  # IMON: 9 % off, and read no more
        for raw, read in ((f"{p}_FLT_C", f"{p}_FLT_N"),):  # it follows RTN under 0 V
            assert set(box.on(raw)) - {u} - set(box.between("+3V3", raw, "R")) - set(box.between(raw, f"{p}_RTN", "R")) == set(box.between(raw, read, "R"))
            assert clamped(box, read)
    fuse, = box.refs(mpn="TPS26631RGER")
    assert box.net[(fuse, "8")] == box.net[(fuse, "25")] == "GND" and "RTN" not in {n for n, _ in box.libpins[(box.parts[fuse]["lib"], box.parts[fuse]["sym"])].values()}


def clamped(box, net: str, ohm: str = "10k") -> bool:
    """10k to the wire, and a diode to each rail of 3.3 V."""
    return any(box.net[(d, "3")] == net and box.net[(d, "1")] == "GND" and box.net[(d, "2")] == "+3V3" for d in box.on(net, sym="BAT54S")) and any(
        box.parts[r]["value"] == ohm for r in box.on(net) if r.startswith("R"))


WATCHED = {"+5V": ("24V_S5", 5.12, 6.0, "SMAJ5.0A-E3/61"), "+15V": ("24V_S15", 15.3, 18.0, "SMAJ15A-E3/61")}


@pytest.mark.parametrize("rail", WATCHED)
def test_a_rail_that_rises_shorts_its_converters_supply_and_the_switch_ahead_stays_off(box, rail) -> None:
    branch, most, least, clamp = WATCHED[rail]
    n = rail[1:]
    top, low = (ohms(box.parts[box.between(a, b, "R")[0]]["value"]) for a, b in ((rail, f"{n}_OV"), (f"{n}_OV", "GND")))
    for ref in (2.495 * 0.995 - 0.017, 2.495 * 1.005 + 0.017):  # TI SLVSDQ6A 7.5: 0.5 %, 17 mV over temperature
        assert most * 1.03 < ref * (1 + top / low * 0.998) and ref * (1 + top / low * 1.002) + 0.4e-6 * top < least
    u, = box.on(f"{n}_OV", mpn="TL431LIBIDBZR")
    assert [box.net[(u, p)] for p in "123"] == [f"{n}_OV_K", f"{n}_OV", "GND"]  # its own divider, not the converter's
    q, = box.refs(mpn="MMBT3906LT1G") and [q for q in box.refs(mpn="MMBT3906LT1G") if box.net[(q, "2")] == rail]
    assert box.net[(q, "1")] == f"{n}_OV_B" and box.net[(q, "3")] == f"{n}_OV_C"
    base = ohms(box.parts[box.between(f"{n}_OV_B", f"{n}_OV_K", "R")[0]]["value"])
    hold = ohms(box.parts[box.between(rail, f"{n}_OV_B", "R")[0]]["value"])
    gate = ohms(box.parts[box.between(f"{n}_OV_C", f"{n}_OV_G", "R")[0]]["value"])
    trip = 2.495 * (1 + top / low)
    into = (trip - 0.3 - 1.3) / gate - 1.3 / 1e3
    assert into > 2 * 0.015 and (trip - 0.9 - 2.5) / base - 0.9 / hold > into / 30  # ST: 15 mA light it; the transistor has ten times the drive it needs or so
    assert 0.6 / hold > 1e-3 and (trip - 0.6) / base < 0.018  # TL431LI: up to 1 mA before it switches must not open the transistor; 18 mA at most
    t, = [t for t in box.refs(mpn="TN1215-600B-TR") if box.net[(t, "2")] == branch]
    assert box.net[(t, "3")] == f"{n}_OV_G" and box.net[(t, "1")] == "GND"
    sw, = [s for s in box.on(branch, mpn="TPS1H200AQDGNRQ1")]
    assert box.pin(sw, "OUT") == branch
    delay, = [r for r in box.on(box.pin(sw, "DELAY")) if r != sw]
    assert delay.startswith("C") and box.parts[delay]["value"] == "47n"  # gives up after 15 ms, and stays off until its input was low
    assert behind_10k(box, box.pin(sw, "IN")) == {"+5V": "+24V", "+15V": "+24V_LM"}[rail]  # so only a pulled plug, or the hand switch, brings it back
    assert 0.8 * 2000 / 3300 > 2 * 0.04  # its limit keeps the thyristor lit: ST, 40 mA
    assert [box.parts[d]["mpn"] for d in box.between(rail, "GND", "D")] == [clamp]


@pytest.mark.ngspice
def test_how_far_a_rail_rises(box) -> None:
    """SIMULATED, a converter's transistor shorted. The 3.3 V regulator bears 18 V, the eye lamp's reference stands behind 470 Ohm and 1 uF."""
    import rails

    # what is left of the rail's three capacitors at its voltage: ASSUMED 0.68 of 22 uF at 5 V and 0.45 at 15 V; the clamps at their sheet's upper corner
    assert rails.rise(limit=0.70, inside=5.4e-6, coil=10e-6, held=45e-6, rail=5.12, top=12.7e3, bottom=1e4, clamp=(7.07, 0.049))["rail"] < 8
    assert rails.rise(limit=1.53, inside=5.4e-6, coil=22e-6, held=30e-6, rail=15.2, top=56.2e3, bottom=1e4, clamp=(18.5, 0.36))["rail"] < 19.5
    for step in (5e-8, 2.5e-8):
        five = rails.rise(limit=0.70, inside=5.4e-6, coil=10e-6, held=45e-6, rail=5.12, top=12.7e3, bottom=1e4, clamp=(6.4, 0.064), step=step)
        fifteen = rails.rise(limit=1.53, inside=5.4e-6, coil=22e-6, held=30e-6, rail=15.2, top=56.2e3, bottom=1e4, clamp=(16.7, 0.47), step=step)
        assert five["rail"] < 7.5 and five["switch"] < 1.5 and five["after"] < 5.2
        assert fifteen["rail"] < 18.5 and fifteen["switch"] < 1.5
    # a dead watch: the clamp alone holds it, until the switch ahead gives up
    assert rails.rise(limit=0.70, inside=5.4e-6, coil=10e-6, held=45e-6, rail=5.12, top=12.7e3, bottom=1e4, clamp=(6.4, 0.064), watch=False)["rail"] < 7.5
    # and with neither it goes far: what the review found
    assert rails.rise(limit=0.70, inside=5.4e-6, coil=10e-6, held=45e-6, rail=5.12, top=12.7e3, bottom=1e4, clamp=None, watch=False)["rail"] > 12
    three, = box.refs(mpn="TLV76733DRVT")
    assert {box.net[(three, p)] for p in "46"} == {"+5V"} and box.net[(three, "1")] == "+3V3"
    ref, = box.refs(mpn="REF5050ID")
    assert box.net[(ref, "2")] == "LEVEL_15V" and [box.parts[r]["value"] for r in box.between("+15V", "LEVEL_15V", "R")] == ["470"]
    assert [box.parts[c]["value"] for c in box.between("LEVEL_15V", "GND", "C")] == ["1u"]


def test_what_the_clamps_bring_in_does_not_lift_the_3_3_v(box) -> None:
    """The regulator can't take current back, and the MCU may be in reset: a resistor always takes more than every lasting fault brings. MCU: 3.63 V at most."""
    drain, = (r for r in box.between("+3V3", "GND", "R") if ohms(box.parts[r]["value"]) < 1000)
    takes = 3.3 / (ohms(box.parts[drain]["value"]) * 1.01)
    into = 3.3 + 0.24  # and the clamp's diode
    limit = 3 * (12.7 - into) / 10e3  # the limit board's regulator shorted through: three contacts, 42 ms
    number = (7.07 - into) / ohms(box.parts[box.between("LED_ID", "LED_ID_P_C", "R")[0]]["value"])  # the lamp's lead on the LED's number: SMAJ5.0A's upper corner
    strand = (27.4 - into) / 10e3  # 24 V on one line from afar
    assert limit + number + strand < takes, (limit, number, strand, takes)
    assert 3.4 ** 2 / 100 < 0.25 / 2 and box.parts[drain]["fp"].endswith("R_1206_3216Metric")


def test_no_single_part_both_raises_a_rail_and_silences_its_watch(box) -> None:
    for rail in WATCHED:
        n = rail[1:]
        watch = {r for net in (f"{n}_OV", f"{n}_OV_K", f"{n}_OV_B", f"{n}_OV_C", f"{n}_OV_G") for r in box.on(net)}
        buck = next(r for r in box.refs(mpn="LMR36015SFBRNXR") if f"{n}_FB" in box.ends(r))
        makes = {buck, *box.on(f"{n}_FB"), *box.on(f"{n}_SW"), *box.on(f"{n}_BOOT"), *box.on(f"{n}_VCC")}
        assert len(watch) >= 9 and not watch & makes


HARD = re.compile(r"\+24V|24V_|\+15V|E15V|LAMP_B\d_24V|CAM\d_24V|BRAKE|MOTOR_M24V|M\d_[AB]\d|LED_[AK]$")


def test_a_strand_between_two_neighbors_puts_no_supply_on_a_chip(box) -> None:
    """Every plug and header. Beside a contact that can carry more than 5 V stands 0 V, nothing, another such one, or a line with a resistor and a
    clamp of its own before any chip."""
    neighbors = {"43045-0412": lambda a, b: (int(a) + int(b)) != 5}  # two rows of two: only the diagonal is apart
    seen = 0
    for j in [r for r in box.parts if r.startswith("J") and r[:2] != "JP" and box.parts[r]["mpn"] not in ("182-025-213R561", "181-026-213R561", "54-00354")]:
        pins = {p: n for (r, p), n in box.net.items() if r == j and p.isdigit()}
        near = neighbors.get(box.parts[j]["mpn"], (lambda a, b: True) if box.parts[j]["mpn"].startswith("M8AS") else (lambda a, b: abs(int(a) - int(b)) == 1))
        for a, x in pins.items():
            for b, y in pins.items():
                if a != b and near(a, b) and HARD.match(x) and x != y and not HARD.match(y) and y not in ("GND", "CHASSIS", "0V_RAW") and not box.is_nothing(j, b):
                    seen += 1
                    chips = [u for u in box.on(y) if u.startswith("U") and box.parts[u]["mpn"] != "ESD2CAN24DBZRQ1"]
                    assert chips == [], (j, x, y, chips)
    assert seen >= 16
    hand, power = box.refs(value="HAND SWITCH")[0], box.refs(value="LIMIT: POWER")[0]
    hand = next(r for r in box.refs(value="HAND SWITCH") if r.startswith("J"))
    assert [box.net[(hand, str(n))] for n in range(1, 5)] == ["24V_HS", "+24V_LM", "GND", "HANDSW_P"] and clamped(box, "HANDSW_ON_N")
    assert box.net[(power, "1")] == "E15V_SW" and box.net[(power, "4")] == "E15V_LATCH"  # joined, the lasting 15 V would pass way B by
    for b in "12":
        plug = box.refs(value=f"LAMP {b}")[0]
        assert abs(1 - next(int(p) for p in "234" if box.net[(plug, p)] == f"LAMP_B{b}_LINE")) > 1  # joined, 24 V would hold the lamp on past way A


def test_no_plug_inside_the_case_fits_anothers_socket(box) -> None:
    """By family: UNVERIFIED until tried by hand. In a family that comes twice, the two do the same, or the smaller one does no harm in the larger."""
    inside = {}
    for r, d in box.parts.items():
        if r.startswith("J") and d["fp"].startswith("Connector_") and "Dsub" not in d["fp"] and "SH_SM" not in d["fp"]:
            inside.setdefault(re.sub(r"_1x\d\d.*|_2x\d\d.*", "", d["fp"].split(":")[0] + ":" + re.sub(r"(B)\d+(P|B)", r"\1n\2", d["fp"].split(":")[1]).replace("_5-G", "_n-G").replace("_4-G", "_n-G")), set()).add(d["value"])
    assert sorted(map(sorted, inside.values())) == [["24V IN", "HAND SWITCH"], ["DRIVER: LEVEL"], ["DRIVER: WARMTH"], ["LAMP 1", "LAMP 2"], ["LAMP'S PAIR"], ["LIMIT: POWER"], ["LIMIT: SIGNALS"]]
    # the hand switch's plug in the 24 V socket, at either end: its contacts join plus with plus, or 0 V with nothing
    plus = {"1", "2"}
    src = next(r for r in box.refs(value="24V IN"))
    assert {p for p in "12345" if box.net[(src, p)] == "24V_RAW"} == plus and box.is_nothing(src, "3")


def test_no_input_is_driven_past_a_supply_that_may_be_gone(box) -> None:
    """TPS1H200A bears no more at IN and DIAG_EN than at its supply (TI p.4); the 15 V, the lamps' branch and the motors' are off every day."""
    for u in box.refs(mpn="TPS1H200AQDGNRQ1"):
        assert all(box.net[(u, p)] == box.pin(u, "VS") or behind_10k(box, box.net[(u, p)]) for p in "12")


#: Nets that feed something and can be off while the box is on, and what ties each to 0 V: ohms at most, or a clamp
SWITCHED = {"+24V_LM": 10e3, "24V_S15": None, "+15V": 70e3, "LEVEL_15V": None, "LEVEL_5V": None, "E15V_SW": 4.7e3, "MOTOR_24V": 120e3, "MOTOR_M24V": 4.7e3,
            **{f"LAMP_B{b}_24V": 120e3 for b in "12"}, **{f"M{i}_5V": "SMAJ5.0A-E3/61" for i in (1, 2, 3)}, **{f"CAM{i}_24V": "SMAJ26A-E3/61" for i in CAMERAS}}


def test_no_supply_that_is_off_floats_with_a_wire_at_it(box) -> None:
    """What is off is tied down, and what a wire may bring passes a resistor first."""
    for net, tie in SWITCHED.items():
        if isinstance(tie, str):
            assert tie in {box.parts[d]["mpn"] for d in box.between(net, "GND", "D")}, net
        elif tie:
            down = [r for r in box.on(net) if r.startswith("R")]
            paths = [ohms(box.parts[r]["value"]) + sum(ohms(box.parts[q]["value"]) for q in box.between((box.ends(r) - {net}).pop(), "GND", "R")[:1])
                     for r in down if "GND" in box.ends(r) or box.between((box.ends(r) - {net}).pop(), "GND", "R")]
            assert paths and min(paths) <= tie, (net, paths)
        else:
            assert not [j for j in box.on(net) if j.startswith("J")], net  # no plug at it
    for i in (1, 2, 3):
        for way in "FR":
            assert [box.parts[r]["value"] for r in box.between(f"SW{i}{way}_P", f"M{i}_SW{way}", "R")] == ["4.7k"]
    unfitted = {r for r, d in box.parts.items() if d["dnp"]}
    assert {box.parts[r]["value"] for r in unfitted} == {"0", "BSS138", "43", "TX_EXPOSURE_2", "AO3400A"}  # whatever is added here needs a look at its floating side


def test_without_3v3_alone_a_lamps_line_stays_low(box) -> None:
    """Its last gate runs from 5 V; the gates before it would float."""
    for b in "12":
        assert [ohms(box.parts[r]["value"]) for r in box.between(f"LAMP_B{b}_ENABLE", "GND", "R")] == [8200]


def footprint_dir() -> Path:
    for p in (os.environ.get("KICAD10_FOOTPRINT_DIR"), "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints", "/usr/share/kicad/footprints"):
        if p and Path(p).is_dir():
            return Path(p)
    pytest.fail("KiCad's footprints are not found: KICAD10_FOOTPRINT_DIR")


def test_the_two_limits_of_the_eye_lamp_in_a_row_end_cleanly(box) -> None:
    """WELFARE item 2, SIMULATED: the driver failed, both limits at work. Held steady, then dark for good if the box's is the lower one; never on and off."""
    import two_limits

    sw = next(r for r in box.on("E15V_SW") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
    held = [box.parts[r]["value"] for r in box.between(box.pin(sw, "DELAY"), "GND", "C")]
    assert held == ["470n"] and not box.between("+5V", box.pin(sw, "DELAY"), "R")  # latches off; the other setting would try again each second
    for b in "12":
        other = next(r for r in box.on(f"LAMP_B{b}_SW24V") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
        assert box.between(box.pin(other, "DELAY"), box.net[(other, "6")], "C")
    for low in (1.03, 1.21, 1.39):
        for box_us, lamp_us in ((5, 20), (100, 1), (20, 5)):
            for henry, farad in ((10e-6, 10e-6), (100e-6, 10e-6), (10e-6, 1e-3), (100e-6, 1e-3)):
                end = two_limits.run(low, 1.305, box_us, lamp_us, henry, farad)
                what = (low, box_us, lamp_us, henry, farad, end)
                assert (end.dark or low > 1.305) and not end.lit_again, what  # a large capacitor may end it at the start, with the higher limit too
                assert end.ripple < 0.05 and end.held < 1.32, what


def test_symbol_pins_match_footprint_pads(box) -> None:
    pads = {}
    for ref, d in box.parts.items():
        if not d["fp"]:
            assert d["sym"] in ("859-LP5-103R004", "S6A_HAND_SWITCH", "54-00354", "Thermistor_NTC"), f"{ref} has no footprint"
            continue
        lib, name = d["fp"].split(":")
        if d["fp"] not in pads:
            folder = ROOT / "hardware/lib/wl-xgaze.pretty" if lib == "wl-xgaze" else footprint_dir() / f"{lib}.pretty"
            pads[d["fp"]] = {p[1] for p in kids(parse((folder / f"{name}.kicad_mod").read_text()), "pad")} - {"", "MP"}
        assert set(box.libpins[(d["lib"], d["sym"])]) == pads[d["fp"]], f"{ref} {d['sym']} on {d['fp']}"


def test_every_part_can_be_bought(box) -> None:
    by_hand = {"NetTie_2", "TestPoint", "MountingHole_Pad", "SolderJumper_3_Bridged12"}
    assert [r for r, d in box.parts.items() if d["sym"] not in by_hand and not (d["mpn"] and d["maker"])] == []
    text = (ROOT / "docs/hardware/parts.md").read_text()
    missing = {d["mpn"] for d in box.parts.values() if d["mpn"] and not d["mpn"].startswith(("RC0", "RT0", "RC1", "RC2"))} - set(re.findall(r"[^\s|`,;()]+", text))
    # numbers with a space in them are looked up whole
    assert {m for m in missing if m not in text} == set()


def test_no_light_on_the_board(box) -> None:
    """The box stands in a dark booth, and cameras see near infrared."""
    lit = [r for r, d in box.parts.items() if d["sym"].upper().startswith(("LED", "WS28", "HFBR_14")) or "LED" in d["fp"].upper().split(":")[-1].split("_")]
    assert lit == []
    assert {box.parts[r]["sym"] for r in box.parts if "1414" in box.parts[r]["mpn"]} == {"HFBR-1414TZ"}  # their light stays in the fiber


# --------------------------------------------------------------------------------------------------
# The input, simulated
# --------------------------------------------------------------------------------------------------


def input_values(box: Net):
    import box_input

    def r(a: str, b: str) -> float:
        return ohms(box.parts[box.between(a, b, "R")[0]]["value"])
    bulk = [c for c in in_series(box, "+24V", "GND", "C") if box.parts[c]["sym"] == "C_Polarized"]
    return box_input.Values((r("24V_IN", "IN_UVLO"), r("IN_UVLO", "GND")), (r("24V_IN", "IN_OVP"), r("IN_OVP", "GND")), r("IN_ILIM", "GND"),
                            farads(box.parts[box.between("IN_DVDT", "GND", "C")[0]]["value"]), farads(box.parts[bulk[0]]["value"]) / 2)


@pytest.mark.ngspice
def test_the_24_v_input_is_off_outside_its_range_and_survives_a_reversed_plug(box) -> None:
    """0 to 30 V and back, slowly, at the chip's least, typical and greatest thresholds; then every voltage the wrong way round."""
    import box_input as sim

    v = input_values(box)
    for name, corner in sim.CORNERS.items():
        rows = sim.run(sim.bench(v, corner, "0 0 0.6 30 1.2 0", 2e-5, 1.2), "v(src)", "v(out)")
        up = [r for r in rows if r[0] <= 0.6]
        on = next(r[1] for r in up if r[2] > 1)
        assert 20.5 < on < 22.8, (name, on)  # 24 V less 5 % is on in every corner; 12 V and 19 V supplies never are
        assert max(r[2] for r in rows) < 28.2, name  # behind the input nothing sees more, however slowly it rises
        assert max(r[2] for r in up if r[1] < 20) < 0.1
        assert any(26.0 < r[1] < 28.9 and r[2] < r[1] - 0.3 for r in up)
        assert rows[-1][2] < 20
    # the simulation is held to the drawing's reversed path: the outer transistor's gate and body, as KiCad has them
    q = box.refs(mpn="CSD19537Q3")[0]
    assert box.net[(q, "1")] == "24V_IN" and box.net[(q, "5")] == "24V_FET"
    rows = sim.run(sim.bench(v, sim.TYPICAL, "0 0 0.3 -24 0.4 -24", 2e-5, 0.4), "v(src)", "v(out)", "i(vs)")
    assert min(r[2] for r in rows) > -0.05 and max(abs(r[3]) for r in rows) < 0.005


@pytest.mark.ngspice
def test_the_inputs_chip_stands_a_plug_pushed_in_live_and_a_short_it_ends(box) -> None:
    """SIMULATED, up to 24 V and 5 %, either way round. The chip stands 67 V and -60 V. The two clamps in series begin late, since each must stand 24 V alone."""
    import box_input as sim

    # what TDK's curve leaves at 24 V a part (-53 %), -10 %, warm; two of a pair
    assert {box.parts[r]["mpn"] for r in in_series(box, "24V_DAMP", "GND", "C")} == {"CGA5L3X7R1H475K160AE"}
    damper = len(in_series(box, "24V_DAMP", "GND", "C")) / 4 * 4.7e-6 * 0.47 * 0.855
    ohm, = (ohms(box.parts[r]["value"]) for r in box.between("24V_IN", "24V_DAMP", "R"))
    def peak(circuit, *a, **kw) -> float:
        return max(r[1] for r in sim.run(circuit(*a, **kw), "v(sys)"))
    v = input_values(box)
    for volts in (25.2, -25.2):
        for lead in (1e-6, 3e-6, 6e-6):
            rows = sim.run(sim.bench(v, sim.HIGH, f"0 0 1e-5 0 1.01e-5 {volts} 1e-3 {volts}", 2e-8, 2e-4, lead=lead), "v(sys)")
            assert max(r[1] for r in rows) < 45 and min(r[1] for r in rows) > -45, (volts, lead)
    for lead in (0.3e-6, 0.6e-6, 1e-6, 3e-6, 8e-6):
        assert 35 < peak(sim.after_a_short, lead, damper=damper, ohm=ohm) < 0.85 * 67, lead
    assert peak(sim.after_a_short, 0.6e-6, damper=1e-12) > 67  # what the damper is there for


@pytest.mark.ngspice
def test_no_switch_chip_sees_more_than_it_stands_when_it_ends_a_short_or_a_contact_closes(box) -> None:
    """SIMULATED with what is left of each pair and with tracks as long as the layout allows; TPS1H200A stands 42 V at its supply. Its sheet doesn't state
    the current it lets through before it opens, so this must hold up to 100 A for 1 us, and with twice the inductance that is expected. Nor does it say
    how fast that current ends: 100 ns is taken; at 20 ns the chip's own clamp (45 to 65 V) would have to hold it (parts.md, section 14)."""
    import pairs

    def left(net: str) -> float:
        return sum(LEFT_12V.get(box.parts[r]["mpn"], 0) for r in in_series(box, net, "GND", "C")) / 4

    fed = {box.net[(r, "8")] for r in box.refs(mpn="TPS1H200AQDGNRQ1")}
    cams = {f"CAM{i}_F24V" for i in CAMERAS}
    assert fed == {"+24V", "+24V_LM", "MOTOR_24V", "+15V"} | cams  # a chip on another net needs its own case here
    assert {left(n) for n in cams} == {left("CAM1_F24V")}
    ahead, = {ohms(box.parts[r]["value"]) for i in CAMERAS for r in box.between("+24V", f"CAM{i}_F24V", "R")}
    ohm, = (ohms(box.parts[r]["value"]) for r in box.between("+24V_LM", "24V_LM_DAMP", "R"))
    damper = (ohm, left("24V_LM_DAMP"))
    for amps in (20, 50, 100):
        for henry in (20e-9, 70e-9, 140e-9, 280e-9):  # the copper to a camera's chip
            assert pairs.after_a_short(henry, left("CAM1_F24V"), amps, ahead=ahead) < 42, (amps, henry)
        for henry in (20e-9, 40e-9):  # the 5 V converter's switch, beside the bulk capacitors
            assert pairs.after_a_short(henry, left("+24V"), amps) < 42, (amps, henry)
        for henry in (0.2e-6, 0.5e-6, 1e-6, 2e-6):  # the wires to the hand switch and back
            assert pairs.after_a_short(henry, left("+24V_LM"), amps, damper) < 36, (amps, henry)
        for henry in (50e-9, 100e-9, 200e-9, 400e-9):
            assert pairs.at_the_motors(henry, left("MOTOR_24V"), amps) < 36, (amps, henry)
        assert pairs.after_a_short(20e-9, 10e-6, amps) < 42  # +15V: 66 uF, 10 if 85 % were lost; taken at 27.4 V, so far too harsh
    for henry in (0.2e-6, 0.5e-6, 1e-6, 2e-6):
        assert pairs.closing(henry, left("+24V_LM"), damper) < (36 if henry < 2e-6 else 39), henry
    for henry in (50e-9, 100e-9, 200e-9, 400e-9):
        assert pairs.at_the_motors(henry, left("MOTOR_24V")) < 36.5, henry
    # what was there until 27 December
    small = 0.1 * LEFT_12V["CGA4J3X7R1H105K125AE"] / 2
    assert pairs.after_a_short(70e-9, small, 50) > 60 and pairs.at_the_motors(1e-7, small) > 50


def test_a_behavior_lamps_supply_rises_slowly_whatever_its_capacitor_is(box) -> None:
    """COMPUTED from TI SLVSDG2: slope = I(dVdT) x gain / C. The program waits 0.5 s, and the start draws far less than the limit."""
    for b in "12":
        c, = box.between(f"LAMP_B{b}_DVDT", f"LAMP_B{b}_RTN", "C")
        assert box.parts[c]["mpn"] == "GCM188R71E105KA64D"  # X7R, 10 %
        nominal = farads(box.parts[c]["value"])
        slow, fast = 4e-6 * 23.75 / (nominal * 1.1 * 1.15), 5.5e-6 * 25.5 / (nominal * 0.9 * 0.85)
        assert 25.2 / slow < 0.35 and 1600e-6 * fast < 0.30


def test_a_short_in_a_lamps_lead_never_pulls_the_limiters_output_far_under_0_v(box) -> None:
    """SIMULATED: a short at the socket or at the end of 1 to 5 m, let go at any moment or never. TPS26600's OUT bears -0.3 to 62 V. A diode can't hold
    -0.3 V at amperes, so a second pair stands behind 1 Ohm and carries only what is left; TI's own remedy is one Schottky (SLVSDG2, 11.1)."""
    import outputs

    for b in "12":
        out, plug = f"LAMP_B{b}_OUT24V", f"LAMP_B{b}_24V"
        mid = f"LAMP_B{b}_R24V"
        ohm = sum(ohms(box.parts[r]["value"]) for x, y in ((out, mid.replace("_R", "_S")), (mid.replace("_R", "_S"), mid), (mid, plug)) for r in box.between(x, y, "R"))
        for net in (out, plug):
            assert [box.net[(d, "1")] for d in box.between(net, "GND", "D") if box.parts[d]["mpn"] == "PMEG6030EP"] == [net] * 2  # cathode up
    near = sum(LEFT_12V.get(box.parts[r]["mpn"], 0) for r in in_series(box, "LAMP_B1_OUT24V", "GND", "C")) / 4
    for henry in (5e-8, 0.7e-6, 2e-6, 5e-6):
        for opens in (True, False):
            for let_go in (None, 7e-7, 3e-6, 2.5e-5):
                top, low = outputs.swing(henry=henry, near=near, ohm=ohm, schottky=2, short=1, let_go=let_go, opens=opens)
                assert top < 0.85 * 62 and low > -0.3, (henry, opens, let_go, top, low)
        for moved in ("plugged", "pulled"):
            top, low = outputs.swing(henry=henry, near=near, ohm=ohm, schottky=2, stop=2e-4, **{moved: 1e-6})
            assert top < 0.85 * 62 and low > -0.3, (henry, moved)
    assert outputs.swing(henry=5e-8, near=near, short=1, let_go=3e-7)[1] < -2.5  # as it was drawn until 27 December


@pytest.mark.ngspice
def test_no_short_pulls_a_chips_supply_under_what_it_stands(box) -> None:
    """SIMULATED: a dead short in any wire that leaves the 24 V side, the hand switch's too. The electronic fuse's output and the converters bear -0.3 V, the
    lamps' limiter -60 at its input; a TPS1H200A bears -36 at its supply, but only with TI's network in its ground pin, 1 k beside a diode."""
    import supplies

    lifted = {"24V_S15", "LAMP_B1_SW24V", "LAMP_B2_SW24V", "MOTOR_M24V"}
    for chip in box.refs(mpn="TPS1H200AQDGNRQ1"):
        out, ground = box.pin(chip, "OUT"), box.net[(chip, "6")]
        assert (out in lifted) == (ground != "GND") == (box.net[(chip, "8")] in ("+24V_LM", "MOTOR_24V")), out
        if ground != "GND":
            assert [box.parts[r]["value"] for r in box.between(ground, "GND", "R")] == ["1k"]
            assert [box.net[(r, "1")] for r in box.between(ground, "GND", "D")] == ["GND"]  # cathode at 0 V
            assert box.net[(chip, "9")] == ground and box.between(f"{out}_CL", ground, "R")
            assert [box.parts[r]["value"] for n in ("1", "2") for r in box.on(box.net[(chip, n)]) if r.startswith("R")] == ["10k", "10k"]
    for n in ("5", "15"):
        assert [box.net[(r, "1")] for r in box.between(f"24V_S{n}", f"24V_D{n}", "D")] == [f"24V_D{n}"]
    for short, feeds in itertools.product(supplies.SHORTS, (True, False)):  # the electronic fuse goes on feeding at its limit, or has let go
        for henry in (3e-8, 1e-7, 3e-7, 6e-7):
            low = {node: at[0] for node, at in supplies.extremes(short, henry, 100, feeds=feeds).items()}
            assert min(low["bus"], low["camvs"], low["b5"], low["b15"], low["v15"]) > 0, (short, henry)
            assert min(low["lm"], low["mot"]) > -30 and low["sw24"] > -30, (short, henry)
            assert low["out24"] > -0.3, (short, henry)  # against its own RTN; -0.297 comes out, so nothing is left: to measure on the first board
    assert supplies.extremes("wire to the hand switch", 6e-7, 100, cured=False)["bus"][0] < -2  # what was there until 27 December
    assert supplies.extremes("wire to the hand switch", 3e-8, 100, cured=False)["b5"][0] < -10


@pytest.mark.ngspice
def test_a_shorted_wire_at_the_other_switches_outputs(box) -> None:
    """SIMULATED, 6 to 100 A let through for 1 us. TPS1H200A's OUT: 42 V at most, no limit below in its table, and a clamp of its own for coils. What else
    hangs on the net counts: at the 15 V a transistor's gate, +-20 V, through 10k."""
    import box_input
    import outputs

    assert [box.net[(d, "1")] for d in box.between("E15V_SW", "GND", "D")] == ["E15V_SW"]
    for amps, feeds in itertools.product((6, 100), (0, 0.6)):
        for let_go in (None, 1e-7, 3e-6):
            for henry in (1e-7, 3e-7, 1e-6, 3e-6):
                top, low = outputs.behind_a_switch(15.75, henry, amps, schottky=True, let_go=let_go, feeds=feeds, tracks=box_input.IDEAL)
                assert top < 18 and low > -5, (amps, henry)  # at the diode and in the lead: what the limit's board gets
                top, _ = outputs.behind_a_switch(15.75, henry, amps, schottky=True, let_go=let_go, feeds=feeds)
                assert top < 18, (amps, henry)  # the chip's own pin goes lower for nanoseconds; TI names no limit there, and its clamp takes it
            for henry in (5e-8, 1e-6, 5e-6):
                top, low = outputs.behind_a_switch(27.4, henry, amps, ohm=11, clamp=True, let_go=let_go, feeds=feeds)
                assert top < 0.85 * 42 and low > -15, (amps, henry)
    assert outputs.behind_a_switch(15.75, 1e-6, 100)[1] < -40  # without the diode


@pytest.mark.ngspice
def test_the_simulated_peaks_do_not_hang_on_the_time_step(box) -> None:
    """The worst case of each script once more at half the step, and at a quarter: a figure that still moves by half a volt isn't one."""
    import box_input as sim
    import outputs
    import pairs
    import supplies

    cases = {"input": lambda: max(r[1] for r in sim.run(sim.after_a_short(8e-6), "v(sys)")), "5 V switch": lambda: pairs.after_a_short(4e-8, 1.6e-6, 100),
             "camera": lambda: pairs.after_a_short(2.8e-7, 0.33e-6, 20, ahead=1), "relay": lambda: pairs.at_the_motors(2e-7, 3.17e-6),
             "limiter": lambda: outputs.swing(henry=7e-7, near=0.33e-6, ohm=1.02, schottky=2, short=1),
             "supply": lambda: supplies.extremes("lamp's lead", 3e-7, 100)["out24"]}
    for name, figure in cases.items():
        _, finer = sim.settled(figure, within=0.05 if name in ("limiter", "supply") else 0.5)
        assert finer <= 4, name


def test_a_behavior_lamp_gets_its_voltage(box) -> None:
    """COMPUTED: what is left at the lamp's end of 5 m at 0.8 A. The lamp's design asks for 21 V, and no dip under 19. The brick at 24 V - 3 %, chips at the
    most their sheets give when hot. With all else on it is 20.6 V, accepted by the lamp's design (2026-12-28): a little less steady light."""
    def at_the_lamp(bus: float, hand: float, series: float, lead: float = 0.0345 * 1.1) -> float:  # 0.5 mm2, Ohm/m, warm
        volts = 23.28 - bus * (0.048 + 0.012 + 0.012 + 0.020 + 0.053 + 0.010)  # 1 m of 1 mm2 with plugs, fuse, choke, outer transistor, chip, copper
        volts -= hand * (0.022 + 0.020 + 0.6 * 0.019)  # the resistor before the hand switch, the switch and its wires
        return volts - 0.8 * (0.400 + 0.250 + series * 1.01 + 0.04 + 2 * 5 * lead)  # TPS1H200A at 150 C, TPS26600 at 125, copper and contacts

    series = sum(ohms(box.parts[r]["value"]) for x, y in (("OUT24V", "S24V"), ("S24V", "R24V"), ("R24V", "24V")) for r in box.between(f"LAMP_B1_{x}", f"LAMP_B1_{y}", "R"))
    assert at_the_lamp(1.9, 1.7, series) > 21  # the two lamps and the box itself
    # 20.5965 V since the shunt came (0.1 + 0.43 Ohm for 0.51), told to the lamp's design
    assert at_the_lamp(5.2, 3.4, series) > 20.59 and at_the_lamp(5.2, 3.4, series / 2) > 21.0  # everything
    # the other lamp starts, the motors reach their limit and a camera is plugged in, all at once
    assert at_the_lamp(5.2 + 0.27 + 1.61 + 0.6, 3.4 + 0.27 + 1.61, series) > 19.5


def test_no_analog_line_starves_the_converter(box) -> None:
    """WELFARE item 2: the RP2350's sheet gives its ADC's input 100k at 500,000 conversions a second, a matter of charge. So each line has a capacitor that
    gives it (1 pF from it shifts it by a small part of a step at 9 bits), and few ohms ahead: the leakage, 1 uA at the most, stays under 2 steps."""
    pins = tomllib.loads((BOX / "pinmap.toml").read_text())["gpio"]
    ahead = {"I_LAMP_B1": 1e3, "I_LAMP_B2": 1e3, "V24_LM_SENSE": 991, "I_LED": 11e3, "LED_LIMIT_THR": 11e3, "LEVEL_RB": 6e3, "DRIVER_TEMP": 10e3}
    assert {net for net, n in pins.items() if n >= 40} - set(ahead) == {"IMON24"}  # for information only, and its chip is 8 % off by itself
    for net, r in ahead.items():
        caps = [farads(box.parts[c]["value"]) for c in box.between(net, "GND", "C")]
        assert caps and 1e-12 * 3.3 / sum(caps) < 0.6 * 3.3 / 512 and 1e-6 * r < 2 * 3.3 / 512, net
    for net in ("I_LAMP_B1", "I_LAMP_B2", "V24_LM_SENSE", "I_LED", "LED_LIMIT_THR"):  # where more than 3.8 V could stand after one fault
        assert [d for d in box.on(net, mpn="BAT54SLT1G") if [box.net[(d, x)] for x in "132"] == ["GND", net, "+3V3"]], net


def test_the_voltage_at_a_lamp_is_known_well_enough(box) -> None:
    """WELFARE item 2, COMPUTED: the voltage at a lamp's output, from the branch's and the lamp's current at 0.9 A, 5 to 60 C. The check of a lamp's own limit
    counts only above some voltage. As independent errors 0.25 V; every one at its worst 0.5."""
    (up,), (low,) = (box.between(*x, "R") for x in (("+24V_LM", "V24_LM_SENSE"), ("V24_LM_SENSE", "GND")))
    assert all(box.parts[r]["mpn"].startswith("RT0603BRD07") for r in (up, low))  # B: 0.1 %, D: 25 ppm/K
    up, low = (ohms(box.parts[r]["value"]) for r in (up, low))
    volts, amperes, times = 24.7, 0.9, (up + low) / low
    assert 32 < 3.3 * times < 40 and 28.3**2 / (up + low) ** 2 * up < 0.75 * 0.1  # what the input lets through is read; the resistor's 0.1 W
    errors = [volts * 0.002, volts * 0.0018, 3.3 * times / 512, volts * 0.0007,  # the resistors, warm; one step at 9 bits; the reference
              volts * up * low / (up + low) / 100e3 / 2,  # the input's draw, 100k at the least, half of it added by the program
              amperes * (0.65 - 0.30) / 2,  # both switches, cold and typical to hot and worst
              amperes * 1.04 * 0.0135, amperes * 0.02, 0.025 * amperes * 1.6]  # the resistors behind them, copper, the current's own error
    assert sum(e * e for e in errors) ** 0.5 < 0.25 and sum(errors) < 0.53, errors  # 0.50 at 23.3 V and 0.8 A


def test_the_two_bulk_capacitors_share_the_voltage(box) -> None:
    """COMPUTED: one leaks 0.01 CV, the most its sheet allows, the other nothing; resistors 5 % apart; at the start 20 % apart in capacitance."""
    mid = next(n for r in box.refs(mpn="EKYA350ELL102MK20S") for n in box.ends(r) if n.startswith("24VM_"))
    top, bottom = (ohms(box.parts[box.between(n, mid, "R")[0]]["value"]) for n in ("+24V", "GND"))
    leak, volts = 0.01 * 1000 * 35 * 1e-6, 27.4
    for a, b in ((top * 1.05, bottom * 0.95), (bottom * 1.05, top * 0.95)):
        most = (volts / b + leak) / (1 / a + 1 / b)
        assert most < 0.8 * 35
    assert volts * 1.2 / 2 < 0.8 * 35


@pytest.mark.ngspice
def test_a_failed_brick_never_lifts_the_24_v_past_what_the_parts_behind_stand(box) -> None:
    """The brick jumps to 45 V, quick or slow. Behind the input: never above 30 V; TPS1H200A stands 40, a camera is made for 24."""
    import box_input as sim

    v = input_values(box)
    for rise in (1e-5, 1e-4, 1e-3, 1e-2):
        rows = sim.run(sim.bench(v, sim.HIGH, f"0 0 1e-3 24 0.08 24 {0.08 + rise} 45 {0.082 + rise} 45", 2e-6, 0.082 + rise), "v(out)", "v(fet)")
        assert max(r[1] for r in rows) < 30, rise
        assert max(r[2] for r in rows) < 60, rise  # the chip's own 60 V
        assert rows[-1][1] < 24, rise
