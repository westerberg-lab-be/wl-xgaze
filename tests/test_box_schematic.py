"""The eye box's schematic, as KiCad reads it (Task 22): hardware/gen/gen_box.py makes it, `kicad-cli` checks and exports it, and
every test below asks that netlist. Only the test for doubled references reads the .kicad_sch text.

The input's behavior is simulated in ngspice with the values the netlist has (hardware/spice/box_input.py says what its models are).

WELFARE items 2 and 4: `test_run_pin_...`, `test_the_supervisor_and_the_reset_...`, `test_every_lamp_and_relay_pin_...`, `test_the_hand_switch_...`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BOX = ROOT / "hardware" / "box"
SHEETS = ["box", "power", "reset", "mcu", "fibers", "cameras", "eyes", "plate"]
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
    assert {box.net[(ref, at[g])]: g for g in at if g not in pins["spare"]["gpio"]} == pins["gpio"]
    assert all(box.is_nothing(ref, at[g]) for g in pins["spare"]["gpio"])
    assert sorted([*pins["gpio"].values(), *pins["spare"]["gpio"]]) == list(range(48))
    for net, numbers in pins["fixed"].items():
        assert {box.net[(ref, str(n))] for n in numbers} == {net}
    assert [pins["gpio"][f"TRIG_B{i}"] for i in CAMERAS] + [pins["gpio"]["TRIG_EL"], pins["gpio"]["TRIG_ER"]] == list(range(10))
    assert all(pins["gpio"][n] >= 40 for n in ("LEVEL_RB", "I_LAMP_B1", "I_LAMP_B2", "IMON24", "V24_LM_SENSE", "I_LED"))  # the ADC's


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
    assert (got, bit) == (want, 24)


def test_every_supply_output_has_its_own_fuse_and_flag(box) -> None:
    flags = set()
    for i in CAMERAS:
        switch = [r for r in box.on(f"CAM{i}_24V") if box.parts[r]["mpn"] == "TPS1H200AQDGNRQ1"]
        assert len(switch) == 1, i
        r = switch[0]
        assert box.pin(r, "OUT") == f"CAM{i}_24V" and box.pin(r, "VS") == "+24V"
        assert box.pin(r, "IN") == box.pin(r, "DIAG_EN") == "+5V"  # no program and no reset takes a camera's supply away
        assert box.pin(r, "FAULT") == f"CAM{i}_FLT_N" and box.on(f"CAM{i}_FLT_N", sym="74HC165")
        flags.add(box.pin(r, "FAULT"))
        limit = 0.8 * 2500 / ohms(box.parts[box.between(box.pin(r, "CL"), "GND", "R")[0]]["value"])
        assert 0.6 < limit < 0.8
    assert len(flags) == 8
    assert len(box.refs(mpn="TPS1H200AQDGNRQ1")) == 8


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
    lines = {box.net[(plate, str(n))] for n in range(1, 27) if not box.is_nothing(plate, str(n))} - {"GND", "CHASSIS", "LED_A", "LED_K"}
    assert lines <= case_clamped, lines - case_clamped
    assert [box.parts[d]["mpn"] for d in box.between("24V_F", "0V_RAW", "D")] == ["SMCJ28CA-E3/57T"]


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
        drivers = [r for r, _ in box.nodes[f"GUARDS_OK_{way}"] if r.startswith("U")]
        assert drivers == gate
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
    bridges = [r for r in box.on("+24V") if "+24V_LM" in box.ends(r)]
    assert sorted(box.parts[r]["value"] for r in bridges) == ["HAND SWITCH", "S6A"]
    sw = next(r for r in bridges if r.startswith("SW"))
    assert box.pin(sw, "A_IN") == "+24V" and box.pin(sw, "A_ON") == "+24V_LM"
    assert {box.pin(sw, "B_IN"), box.pin(sw, "B_ON")} == {"HANDSW_ON_N", "GND"}  # closed = on, so a broken wire reads "off"
    assert box.between("+3V3", "HANDSW_ON_N", "R")
    assert ohms(box.parts[box.between("+24V_LM", "V24_LM_SENSE", "R")[0]]["value"]) >= 100e3
    fifteen = next(r for r in box.refs(mpn="LMR36015SFBRNXR") if box.pin(r, "PG") == "PG15_N")
    assert box.between("+24V_LM", box.net[(fifteen, "2")], "L")  # the eye lamp's 15 V comes from behind the switch
    five = next(r for r in box.refs(mpn="LMR36015SFBRNXR") if box.pin(r, "PG") == "PG5_N")
    assert box.between("+24V", box.net[(five, "2")], "L")  # the cameras' triggers and the MCU go on


def test_the_loop_says_ok_for_its_own_resistor_only(box) -> None:
    top, mid, low = (ohms(box.parts[box.between(a, b, "R")[0]]["value"]) for a, b in
                     (("+3V3", "LOOP_HIGH"), ("LOOP_HIGH", "LOOP_LOW"), ("LOOP_LOW", "GND")))
    total = top + mid + low
    window = (3.3 * low / total, 3.3 * (low + mid) / total)
    feed = ohms(box.parts[box.between("+3V3", "LOOP_SIG_P", "R")[0]]["value"])
    at = {plug: 3.3 * plug / (plug + feed) for plug in (0.0, 1e3, 4.7e3, 9.9e3, 10.1e3, 22e3, 1e9)}
    assert [window[0] < v < window[1] for v in at.values()] == [False, False, False, True, True, False, False]
    u = box.on("LOOP_SIG_OK", mpn="TLV7041DBVR")
    assert {(box.net[(r, "3")], box.net[(r, "4")]) for r in u} == {("LOOP_HIGH", "LOOP_SIG"), ("LOOP_SIG", "LOOP_LOW")}


def test_every_capacitor_across_24_v_has_soft_ends(box) -> None:
    """The lab's rule of 2026-12-27; and none across a camera's output, and none alone before the electronic fuse."""
    import box_lib

    soft = {mpn for mpn, _ in box_lib.SOFT.values()}
    seen = 0
    for ref, d in box.parts.items():
        if ref.startswith("C") and box.ends(ref) & box_lib.V24:
            seen += 1
            assert d["mpn"] in soft or d["mpn"] == box_lib.BULK[2], f"{ref} {d['mpn']} on {sorted(box.ends(ref))}"
            assert not box.ends(ref) & {f"CAM{i}_24V" for i in CAMERAS}
            assert box.ends(ref) not in ({"24V_IN", "GND"}, {"24V_F", "0V_RAW"}, {"24V_RAW", "0V_RAW"})
    assert seen >= 16
    # and the list of 24 V nets misses none: every net that a 24 V part's supply pin or coil joins to one of them
    assert {n for n in box.nodes if n.startswith(("24V", "+24V")) or re.fullmatch(r"CAM\d_24V", n)} == box_lib.V24


def footprint_dir() -> Path:
    for p in (os.environ.get("KICAD10_FOOTPRINT_DIR"), "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints", "/usr/share/kicad/footprints"):
        if p and Path(p).is_dir():
            return Path(p)
    pytest.fail("KiCad's footprints are not found: KICAD10_FOOTPRINT_DIR")


def test_symbol_pins_match_footprint_pads(box) -> None:
    pads = {}
    for ref, d in box.parts.items():
        if not d["fp"]:
            assert d["sym"] in ("859-LP5-103R004", "S6A_HAND_SWITCH"), f"{ref} has no footprint"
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
    missing = {d["mpn"] for d in box.parts.values() if d["mpn"] and not d["mpn"].startswith(("RC0", "RT0", "RC2"))} - set(re.findall(r"[^\s|`,;()]+", text))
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
    bulk = [c for c in box.between("+24V", "GND", "C") if box.parts[c]["sym"] == "C_Polarized"]
    return box_input.Values((r("24V_IN", "IN_UVLO"), r("IN_UVLO", "GND")), (r("24V_IN", "IN_OVP"), r("IN_OVP", "GND")), r("IN_ILIM", "GND"),
                            farads(box.parts[box.between("IN_DVDT", "GND", "C")[0]]["value"]), farads(box.parts[bulk[0]]["value"]))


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
        assert max(r[2] for r in rows) < 28.6, name  # behind the input nothing sees more, however slowly it rises
        assert max(r[2] for r in up if r[1] < 20) < 0.1
        assert any(26.0 < r[1] < 28.9 and r[2] < r[1] - 0.3 for r in up)
        assert rows[-1][2] < 20
    # the simulation is held to the drawing's reversed path: the outer transistor's gate and body, as KiCad has them
    q = box.refs(mpn="CSD19537Q3")[0]
    assert box.net[(q, "1")] == "24V_IN" and box.net[(q, "5")] == "24V_FET"
    rows = sim.run(sim.bench(v, sim.TYPICAL, "0 0 0.3 -24 0.4 -24", 2e-5, 0.4), "v(src)", "v(out)", "i(vs)")
    assert min(r[2] for r in rows) > -0.05 and max(abs(r[3]) for r in rows) < 0.005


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
