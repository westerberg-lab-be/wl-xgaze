"""WELFARE ITEM 2: the limit board's schematic, as KiCad reads it. hardware/gen/gen_limit.py makes it; every test asks the netlist `kicad-cli` exports.

What the circuit does over time and with a fault in it is simulated: tests/test_limit_spice.py.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_box_schematic import BOX, Net, farads, ohms, parse

ROOT = Path(__file__).resolve().parent.parent
LIMIT = ROOT / "hardware" / "limit"
SHEETS = ["limit", "lamp", "check", "guard"]

pytestmark = pytest.mark.kicad


def netlist(sch: Path, out: Path) -> Net:
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sch)], check=True, capture_output=True)
    return Net(parse(out.read_text()))


@pytest.fixture(scope="module")
def limit(tmp_path_factory) -> Net:
    return netlist(LIMIT / "limit.kicad_sch", tmp_path_factory.mktemp("net") / "limit.net")


@pytest.fixture(scope="module")
def box(tmp_path_factory) -> Net:
    return netlist(BOX / "box.kicad_sch", tmp_path_factory.mktemp("net") / "box.net")


def one(net: Net, **want: str) -> str:
    found = net.refs(**want)
    assert len(found) == 1, (want, found)
    return found[0]


def plug(net: Net, name: str) -> dict[str, str]:
    ref = one(net, value=name)
    return {p: n for (r, p), n in net.net.items() if r == ref}


def far(limit: Net, box: Net, net: str) -> str:
    """What the main board calls the contact on which this board has that net: its plug's side may stand behind a resistor and have a name of its own."""
    return {here: plug(box, "LIMIT: SIGNALS")[p] for p, here in plug(limit, "LIMIT: SIGNALS").items()}[net]


def value(net: Net, a: str, b: str) -> list[float]:
    """The fitted resistors between two nets, in Ohm, but for the two 0.075."""
    return sorted(ohms(net.parts[r]["value"]) for r in net.between(a, b, "R") if not net.parts[r]["dnp"] and net.parts[r]["value"] != "75m")


def test_the_files_are_the_generators() -> None:
    done = subprocess.run([sys.executable, str(ROOT / "hardware/gen/gen_limit.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_no_two_parts_share_a_reference(limit) -> None:
    found = [r for f in LIMIT.glob("*.kicad_sch") for r in re.findall(r'\(reference "([A-Z]+\d+)"\)', f.read_text())]
    assert len(found) == len(set(found)) and set(limit.parts) <= set(found)


def test_erc_is_clean(limit, tmp_path) -> None:
    out = tmp_path / "erc.json"
    subprocess.run(["kicad-cli", "sch", "erc", "--format", "json", "--severity-all", "-o", str(out), str(LIMIT / "limit.kicad_sch")], check=True, capture_output=True)
    erc = json.loads(out.read_text())
    # as in test_box_schematic.py: only the missing library table of a machine without one passes
    found = [(s["path"], v["severity"], v["description"], [i["description"] for i in v["items"]]) for s in erc["sheets"] for v in s["violations"]
             if not v["description"].startswith("The current configuration does not include the")]
    assert found == []
    assert len(erc["sheets"]) == len(SHEETS)
    assert {d["sheet"] for d in limit.parts.values()} == set(SHEETS) - {"limit"}


@pytest.mark.parametrize("name", ["LIMIT: POWER", "LIMIT: SIGNALS", "LAMP'S PAIR"])
def test_both_ends_of_a_plug_agree(limit, box, name) -> None:
    """Contact for contact, from the two generated drawings; and the same header, so a straight cable fits."""
    here, there = plug(limit, name), plug(box, name)
    assert set(here) == set(there) and len(here) >= 3
    for p, net in here.items():
        if net.startswith("unconnected-"):
            assert there[p].startswith("unconnected-"), p
        elif there[p] != net:  # the main board's own name before its resistor: behind that one resistor the net has ours, and no other contact leads there
            assert len(value(box, there[p], net)) == 1 and value(box, there[p], net)[0] in (1e3, 10e3), (p, net, there[p])
            assert [q for q, n in there.items() if n != "GND" and value(box, n, net)] == [p], net
    assert limit.parts[one(limit, value=name)]["mpn"] == box.parts[one(box, value=name)]["mpn"] != ""


def test_a_cable_fits_one_plug_only(limit, box) -> None:
    mine = [limit.parts[r]["sym"] for r in limit.refs() if limit.parts[r]["sym"].startswith("Conn_")]
    assert sorted(mine) == ["Conn_01x04", "Conn_01x04", "Conn_01x06", "Conn_01x07", "Conn_01x12"]
    theirs = {box.parts[r]["mpn"] for r in box.refs() if box.parts[r]["mpn"].endswith("B-XH-A")}
    for name in ("DRIVER: 15 V", "DRIVER: LED"):
        assert limit.parts[one(limit, value=name)]["mpn"] not in theirs


def test_the_lamps_current_has_one_way(limit) -> None:
    """Driver's plus, transistor, limiter's resistor, measurement's resistor, LED. Nothing else joins two of these nets."""
    power = one(limit, mpn="IXTP15N50L2")
    assert [limit.net[(power, p)] for p in "123"] == ["GATE", "LED_DRV", "LED_S"]  # gate, drain, source (DS100054B p.1)
    for a, b in (("LED_S", "LED_M"), ("LED_M", "LED_A")):
        assert [limit.parts[r]["mpn"] for r in limit.between(a, b, "R")] == ["WSL2512R0750FEA"]
    path = {"LED_DRV", "LED_S", "LED_M", "LED_A"}
    for r in limit.parts:
        if len(limit.ends(r) & path) > 1:
            assert limit.parts[r]["mpn"] in ("IXTP15N50L2", "WSL2512R0750FEA", "INA299A1IDBVR", "INA301A1IDGKR"), r


def test_the_limiter_lives_and_dies_with_one_supply(limit) -> None:
    """What drives the gate has the 10.5 V and nothing else, so a lost supply is a dark lamp."""
    amp = one(limit, sym="OPA192")
    sense = next(r for r in limit.refs(sym="INA299") if limit.net[(r, "3")] == "LED_S")
    ref = one(limit, sym="REF3425T")
    assert limit.net[(amp, "5")] == limit.net[(sense, "6")] == limit.net[(ref, "4")] == "+10V5"
    assert limit.net[(sense, "4")] == "LED_M" and limit.net[(sense, "5")] == "VOFS"
    assert limit.net[(amp, "3")] == "THR" and value(limit, limit.net[(sense, "1")], limit.net[(amp, "4")]) == [10e3]
    assert value(limit, limit.net[(amp, "1")], "GATE") == [220] and value(limit, "GATE", "GND") == [100e3]
    top, bottom = value(limit, "+10V5", "V10_FB"), value(limit, "V10_FB", "GND")
    assert 10.3 < 1.185 * (1 + top[0] / bottom[0]) < 10.7
    assert not {"+5V", "+3.3V", "+24V"} & set(limit.nodes) and "+3V3" not in plug(limit, "LIMIT: SIGNALS").values()  # nothing of the main board's


def threshold(limit: Net, chosen: float) -> float:
    """The limit in A with `chosen` Ohm in the two empty places, from the drawing's values."""
    top, low = value(limit, "REF25", "THR_TOP"), value(limit, "THR", "VOFS")
    a, b = value(limit, "REF25", "VOFS_DIV"), value(limit, "VOFS_DIV", "GND")
    vofs = 2.5 * b[0] / (a[0] + b[0])
    down = low[0] * low[1] / (low[0] + low[1])
    return (2.5 - vofs) * down / (down + top[0] + chosen) / (20 * 0.075)


def test_the_limit_is_what_the_page_says(limit) -> None:
    import limit as model
    for amps in (0.511, 0.653, 0.870, 1.088, 1.305):
        assert threshold(limit, model.r_limit(amps)) == pytest.approx(amps, rel=2e-3)
    assert threshold(limit, 0) < 1.40  # both places shorted
    assert threshold(limit, 1e12) < 1e-6  # empty, or a joint broken: dark


def test_every_place_a_person_fills_is_empty_and_dark(limit) -> None:
    empty = {limit.parts[r]["value"]: limit.ends(r) for r in limit.refs(dnp=True) if limit.parts[r]["value"].startswith("R_")}
    assert set(empty) == {"R_LIMIT_A", "R_LIMIT_B", "R_LOW_A", "R_LOW_B", "R_HIGH_A", "R_HIGH_B", "R_OVER"}
    assert empty["R_LIMIT_A"] | empty["R_LIMIT_B"] == {"THR_TOP", "THR_MID", "THR"}
    assert empty["R_LOW_A"] | empty["R_LOW_B"] == {"V_LOW", "V_LOW_MID", "GND"}  # open: V_LOW rises, everything is "too low"
    assert empty["R_HIGH_A"] | empty["R_HIGH_B"] == {"REF25", "V_HIGH_MID", "V_HIGH"}  # open: V_HIGH falls, everything is "too high"
    assert value(limit, "REF25", "V_LOW") == value(limit, "V_HIGH", "GND") == [10e3]


def test_full_low_or_open_is_the_low_level(limit) -> None:
    """FULL -> transistor -> LOWER -> transistor -> 20 Ohm to VOFS. A broken wire, a dead main board: the low level."""
    first = next(r for r in limit.on("FULL_G", sym="Q_NMOS_GSD"))
    second = next(r for r in limit.on("LOWER_D", sym="Q_NMOS_GSD"))
    assert [limit.net[(first, p)] for p in "123"] == ["FULL_G", "GND", "LOWER"]
    assert [limit.net[(second, p)] for p in "123"] == ["LOWER", "VOFS", "LOWER_D"]
    assert value(limit, "FULL_G", "GND") == [10e3] and value(limit, "+3V3", "LOWER") == [10e3] and value(limit, "THR_TOP", "LOWER_D") == [20]
    assert 0.015 < 20 / (20 + value(limit, "REF25", "THR_TOP")[0]) < 0.025


def test_two_transistors_from_two_latches_stand_in_the_drivers_15_v(limit) -> None:
    heat, led = (next(r for r in limit.refs(sym="Q_PMOS_GSD") if limit.net[(r, "3")] == d) for d in ("E15V_COOL", "DRV_15V"))
    assert limit.net[(heat, "2")] == "E15V_FWD" and limit.net[(led, "2")] == "E15V_COOL"
    clamp = next(r for r in limit.refs(sym="D_Schottky") if limit.net[(r, "1")] == "DRV_15V")
    assert set(limit.on("DRV_15V")) == {led, clamp, one(limit, value="DRIVER: 15 V"), one(limit, value="DRV_15V")}
    pulls = {}
    for fet in (heat, led):
        gate, source = limit.net[(fet, "1")], limit.net[(fet, "2")]
        assert value(limit, source, gate) == [10e3]
        node = next(n for r in limit.on(gate) if r.startswith("R") for n in limit.ends(r) - {gate, source})
        assert value(limit, gate, node) == [15e3]  # 0.4 of the supply: under the gate's 12 V even at 24
        pull = next(r for r in limit.on(node, sym="Q_NMOS_GSD"))
        assert limit.net[(pull, "2")] == "GND"
        pulls[fet] = limit.net[(pull, "1")]
    assert pulls == {heat: "HOT_OK", led: "LED_GOOD"}
    latches = {limit.net[(r, "5")] for r in limit.refs(sym="SN74LVC1G74")}
    assert latches == {"HOT_OK", "LED_GOOD"} and all(value(limit, net, "GND") == [10e3] for net in latches)


def test_the_latch_asks_once_and_is_cleared_by_plug_heat_and_switch(limit) -> None:
    latch = next(r for r in limit.refs(sym="SN74LVC1G74") if limit.net[(r, "5")] == "LED_GOOD")
    assert [limit.net[(latch, p)] for p in "12673"] == ["ASK", "WINDOW", "KEEP", "+3V3", "TESTING"]
    gate = one(limit, sym="74LVC1G11")
    assert {limit.net[(gate, p)] for p in "136"} == {"ON", "PLUGGED", "HOT_OK"} and limit.net[(gate, "4")] == "KEEP"
    four = one(limit, sym="TLV1704")
    assert [[limit.net[(four, p)] for p in ps.split()] for ps in ("5 4 2", "7 6 1", "9 8 14", "11 10 13")] == [
        ["HALF", "V_LOW", "WINDOW"], ["V_HIGH", "HALF", "WINDOW"], ["V_OPEN", "HALF", "PLUGGED"], ["J1_SEEN", "REF25", "WINDOW"]]  # + - out
    # "J1-1 is there" is asked at 2.5 V, not at 11.9: the box's switch lets it sink while it limits
    two = one(limit, sym="TLV1702")
    a, b = value(limit, "REF25", "V_ON"), value(limit, "V_ON", "GND")
    c, d = value(limit, "E15V_SW", "J1_SEEN"), value(limit, "J1_SEEN", "GND")
    assert (limit.net[(two, "3")], limit.net[(two, "2")]) == ("J1_SEEN", "V_ON")
    assert 2.3 < 2.5 * b[0] / (a[0] + b[0]) * (c[0] + d[0]) / d[0] < 2.7


def test_heat_is_latched_by_hardware_and_cleared_only_with_the_lamp_off(limit) -> None:
    latch = next(r for r in limit.refs(sym="SN74LVC1G74") if limit.net[(r, "5")] == "HOT_OK")
    assert [limit.net[(latch, p)] for p in "1267"] == ["CLEAR", "+3V3", "COOL_N", "+3V3"]
    assert {limit.parts[r]["mpn"] for r in limit.on("COOL_N") if r.startswith("U")} == {"TMP302CDRLR", "TLV803EA29RDBZR", "SN74LVC1G74DCUR"}
    block = next(r for r in limit.on("CLEAR_IN", sym="Q_NMOS_GSD"))
    assert [limit.net[(block, p)] for p in "123"] == ["ON", "GND", "CLEAR_IN"]
    assert value(limit, "LED_LIMIT_CLEAR", "CLEAR_IN") == [10e3]


def test_the_sensor_on_the_transistors_tab_goes_through_the_supervisor(limit) -> None:
    """Too hot, wire broken, 3.3 V too low: all three pull COOL_N, and so set the latch that only a person ends. The sensor must not take anything from the supervisor's own job."""
    chip = next(r for r in limit.refs() if limit.parts[r]["mpn"] == "TLV803EA29RDBZR")
    assert [limit.net[(chip, p)] for p in "123"] == ["COOL_N", "GND", "TAB_COOL"]  # pinout R: RESET, GND, VDD
    sensor = one(limit, sym="Thermistor_PTC")
    assert {limit.net[(sensor, p)] for p in "12"} == {"+3V3", "TAB_COOL"} and limit.parts[sensor]["mpn"] == "PTCSL03T091DT1E"
    (up,), (down,) = value(limit, "+3V3", "TAB_COOL"), value(limit, "TAB_COOL", "GND")
    falls, rises = (2.93 * 0.98, 2.93 * 1.02), 2.93 * 1.02 * 1.015  # its sheet: 2 % and 0.9 to 1.5 % of hysteresis, -40 to 125 C
    low, high = 3.29 * 0.973, 3.29 * 1.027  # the 3.3 V: 2.5 % of the regulator over everything, 0.2 % of its divider

    def seen(supply: float, ptc: float | None, off: float) -> float:
        top = up * (1 + off) if ptc is None else 1 / (1 / ptc + 1 / (up * (1 + off)))
        return supply * down * (1 - off) / (down * (1 - off) + top)
    assert seen(low, 250, 0.01) > rises  # cold, at most 250 Ohm up to 70 C: it starts, with every error one way
    assert seen(low, 550, 0.01) > falls[1]  # 85 C at its tab: stays on
    assert seen(high, 4000, -0.01) < falls[0]  # 105 C: dark, with every error the other way
    assert 1.7 < seen(low, None, 0.01) and seen(high, None, -0.01) < falls[0]  # wire broken or never fitted: dark, and the supervisor is awake to say so
    assert falls[0] < 2.95 and falls[1] * (1 + 250 / down) < 3.08  # as a guard of the 3.3 V it now acts between 2.87 and 3.06 V instead of 2.87 and 2.99: never later than before


ANSWERS = {"LED_LIMIT_HOLD_N": "LED_LIMIT_HOLD_N_X", "LED_LIMIT_OVER_N": "OVER_N", "LED_LIMIT_HOT_N": "LED_LIMIT_HOT_N_X", "LED_OK": "LED_OK_X"}


@pytest.mark.parametrize("bad, good", [(a, b) for a in ANSWERS for b in ANSWERS if a != b])
def test_two_answers_joined_both_read_no(limit, box, bad, good) -> None:
    """A loose strand between two of the four lines: the one that says "no" (at most 120 Ohm to 0 V) pulls the other under the 0.9 V that a 74HC165 at 3.3 V takes for a 0."""
    down = 120 + 1.01 * value(limit, ANSWERS[bad], bad)[0]  # every resistor 1 % off, the worse way
    up = 0.99 * (value(limit, "+3V3", ANSWERS[good])[0] + value(limit, ANSWERS[good], good)[0])
    loads = sum(1 / value(box, far(limit, box, n), "GND")[0] for n in (bad, good))
    assert 3.4 / up / (1 / up + 1 / down + loads) < 0.75


def test_every_answer_is_pulled_low_by_an_open_output(limit) -> None:
    for line, inner in ANSWERS.items():
        ends = [(r, p) for (r, p), n in limit.net.items() if n == inner and r[0] in "UQ"]
        assert len(ends) == 1, line
    for net, line in (("TESTING", "LED_OK_X"), ("HOT", "LED_LIMIT_HOT_N_X"), ("HOLDS", "LED_LIMIT_HOLD_N_X")):
        q = next(r for r in limit.on(line, sym="Q_NMOS_GSD"))
        assert [limit.net[(q, p)] for p in "123"] == [net, "GND", line]
        if net == "HOLDS":  # high while the limiter's amplifier has come down from its rail; and high too if the comparator has lost its supply
            u = one(limit, sym="TLV1702")
            assert [limit.net[(u, p)] for p in "567"] == ["V_HOLD_TOP", "EA_OUT", "HOLDS"] and value(limit, "+3V3", "HOLDS") == [10e3]
            continue
        latch = next(r for r in limit.refs(sym="SN74LVC1G74") if limit.net.get((r, "3")) == net)
        assert limit.net[(latch, "5")] == {"TESTING": "LED_GOOD", "HOT": "HOT_OK"}[net]


def test_the_flags_reach_the_main_boards_inputs(limit, box) -> None:
    """The pull-ups work against the main board's 33k: they must still be a 1 there, with 0.3 V to spare."""
    for net, inner in ANSWERS.items():
        up, series, down = value(limit, "+3V3", inner)[0], value(limit, inner, net)[0], value(box, far(limit, box, net), "GND")[0]
        # worst: our 3.3 V at 3.17 (regulator 2.5 %, its two resistors 1 %), theirs at 3.4, whose 1 begins at 0.7 of it; every resistor 1 % off
        assert 3.17 * 0.99 * down / (0.99 * down + 1.01 * (up + series)) > 0.7 * 3.4 + 0.3
    for net in ("LED_LIMIT_FULL", "LED_LIMIT_CLEAR"):
        assert value(box, net, "GND"), net


def test_no_single_ceramic_stands_across_the_15_v(limit) -> None:
    hot = {"E15V_SW", "E15V_LATCH", "E15V_IN", "E15V_FWD", "E15V_COOL", "DRV_15V", "LED_DRV"}
    for r in limit.refs(sym="C"):
        assert not (limit.ends(r) & hot and "GND" in limit.ends(r)), r
    middles = [n for r in limit.on("E15V_IN", sym="C") for n in limit.ends(r) - {"E15V_IN"}]
    assert len(middles) == 2 and all(len(limit.between(mid, "GND", "C")) == 1 for mid in middles)


def test_a_shorted_cable_cannot_pull_a_chip_under_0_v(limit) -> None:
    """A Schottky ahead of the regulators, and one ahead of the driver's 15 V, so that a short does not empty the driver through two small transistors; one at the LED's plug, 10 Ohm and one at each input of the chip that bears only -0.3 V."""
    both = {limit.net[(r, "1")]: limit.net[(r, "2")] for r in limit.refs(sym="D_Schottky")}  # cathode: anode
    assert both == {"LED_A": "GND", "E15V_IN": "E15V_LATCH", "E15V_FWD": "E15V_SW", "DRV_15V": "GND"}
    chip = one(limit, sym="INA301")
    for pin, net in (("8", "LED_M"), ("7", "LED_A")):
        at = limit.net[(chip, pin)]
        assert value(limit, net, at) == [10] and [limit.net[(r, "1")] for r in limit.on(at, sym="BAT54")] == ["GND"]
    assert {limit.parts[r]["sym"] for r in limit.on("E15V_LATCH")} == {"D_Schottky", "Conn_01x04", "TestPoint"}


def test_every_chip_has_its_capacitor(limit) -> None:
    supply = {"INA299": "6", "INA301": "1", "OPA192": "5", "REF3425T": "4", "TLV1704": "3", "TLV1702": "8", "TLV9062": "8", "TMP302": "5", "SN74LVC1G74": "8", "SN74LVC2G17": "5"}
    want: dict[str, int] = {}
    for r, d in limit.parts.items():
        if d["sym"] in supply:
            net = limit.net[(r, supply[d["sym"]])]
            want[net] = want.get(net, 0) + 1
    assert set(want) == {"+10V5", "+3V3"}
    for net, n in want.items():
        assert len([r for r in limit.between(net, "GND", "C") if farads(limit.parts[r]["value"]) >= 99e-9]) >= n, net


def test_no_net_ends_in_nothing(limit) -> None:
    """A mistyped name gives a net with one end. Pins left open on purpose carry KiCad's own names."""
    assert {n: nodes for n, nodes in limit.nodes.items() if len(nodes) == 1 and not n.startswith("unconnected-")} == {}


def test_the_cables_shield_reaches_the_case_and_never_0_v(limit):
    """The LED cable's shield and the static clamp go to the case through one screw; 0 V meets the case on the main board only."""
    assert set(limit.on("CHASSIS")) == {one(limit, value="CASE STUD"), one(limit, sym="ESD2CAN24"), one(limit, value="LAMP'S PAIR")}
    assert not limit.refs(sym="NetTie_2")


def test_a_rail_that_runs_away_shorts_the_boards_own_supply(limit):
    """Each rail has its Zener to the one thyristor behind the main board's fuse: 12 V for the 10.5, 5.1 for the 3.3."""
    scr = one(limit, sym="MCR08B")
    assert (limit.net[(scr, "1")], limit.net[(scr, "2")]) == ("GND", "CROW")
    gate = limit.net[(scr, "3")]
    assert {limit.net[(z, "1")]: limit.parts[z]["value"] for z in limit.refs(sym="D_Zener") if limit.net[(z, "2")] == gate} == {"+10V5": "12V", "+3V3": "5.1V"}
    series = next(r for r in limit.on("CROW", sym="R"))
    assert set(limit.ends(series)) == {"CROW", "E15V_IN"} and 23.0 / ohms(limit.parts[series]["value"]) < 8  # A, its half-cycle figure, with the 15 V at 24
    quick = next(r for r in limit.on("CROW", sym="1N4148W"))
    assert [limit.net[(quick, p)] for p in "12"] == ["CROW", "GATE"]  # shuts the lamp's transistor through no chip


def test_without_the_comparators_supply_the_answer_is_no(limit):
    """Open outputs pulled up by another supply would say "yes" for any LED once their own chip has none."""
    for net in ("WINDOW", "PLUGGED"):
        up = [r for r in limit.refs(sym="R") if net in limit.ends(r)]
        assert len(up) == 1 and set(limit.ends(up[0])) == {net, "REF25"}
    assert limit.net[(one(limit, sym="REF3425T"), "4")] == limit.net[(one(limit, sym="TLV1704"), "3")] == "+10V5"


def test_no_gate_floats(limit):
    """Every N-FET that a chip drives has a resistor to 0 V or to a supply at its gate. ON alone has none: its transistor only holds CLEAR down, and floating it can light nothing."""
    for q in limit.refs(sym="Q_NMOS_GSD"):
        gate = limit.net[(q, "1")]
        assert any(limit.ends(r) & {"GND", "+3V3"} for r in limit.refs(sym="R") if gate in limit.ends(r)) or gate == "ON", (q, gate)


def test_no_strand_joins_the_leds_minus_to_the_shield(limit) -> None:
    """LED minus on 0 V leads the current past the driver's own measurement; then only this board's limit holds. So a contact stays empty between LED minus and the shield."""
    j = one(limit, value="LAMP'S PAIR")
    assert [limit.net[(j, p)] for p in ("1", "2", "4")] == ["LED_A", "LED_K", "CHASSIS"]
    assert limit.net[(j, "3")].startswith("unconnected-")


def test_the_self_tests_window_for_i_led_leaves_out_both_faults() -> None:
    """docs/hardware/limit-board.md gives these limits to the main board's program: under them no current flows, over them something passes by the limiter (1.69 V with the transistor shorted)."""
    sys.path.insert(0, str(ROOT / "hardware/spice"))
    import limit_runs

    at = limit_runs.selftest(1.088)
    assert at["no current"] + 0.010 < at["low"] < at["want"] < at["high"] < 0.25
    assert abs(at["want"] - 0.2314) < 0.0005 and abs(at["amps"] - 0.0228) < 0.0004  # as simulated from the drawing
