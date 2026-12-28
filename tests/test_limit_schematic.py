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


def test_the_case_stud_carries_the_shield(limit) -> None:
    assert limit.net[(one(limit, value="CASE STUD"), "1")] == "CHASSIS"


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


def test_the_supervisor_watches_the_3_volts_and_nothing_else(limit) -> None:
    chip = next(r for r in limit.refs() if limit.parts[r]["mpn"] == "TLV803EA29RDBZR")
    assert [limit.net[(chip, p)] for p in "123"] == ["COOL_N", "GND", "+3V3"]  # pinout R: RESET, GND, VDD


def test_the_sensor_on_the_transistors_tab_trips_the_heat_latch(limit) -> None:
    """Too hot, or its wire broken: COOL_N low, the latch that only a person ends. And a wire of it that touches the tab, the driver's plus, may not read "cold" nor bring current to the LED."""
    sensor = one(limit, sym="Thermistor_PTC")
    assert {limit.net[(sensor, p)] for p in "12"} == {"TAB_HOT", "GND"} and limit.parts[sensor]["mpn"] == "PTCSL03T091DT1E"
    q = next(r for r in limit.on("TAB_HOT", sym="Q_NMOS_GSD"))
    assert [limit.net[(q, p)] for p in "123"] == ["TAB_HOT", "GND", "COOL_N"] and limit.parts[q]["mpn"] == "BSS138LT1G"  # 20 V at its gate: the tab stands at 15 V with a failed driver
    (up,), low, high = value(limit, "+3V3", "TAB_HOT"), 3.29 * 0.973, 3.29 * 1.027
    # its sheet: on between 0.85 and 1.5 V at 1 mA; here a third of that current is enough (0.1 V less), and at 60 C another 0.1 V less (ESTIMATE, both on the cautious side)
    assert high * 550 / (550 + 0.99 * up) < 0.85 - 0.2  # 85 C at its tab: stays on
    assert low * 4000 / (4000 + 1.01 * up) > 1.5 + 0.2  # 105 C: dark
    assert low > 1.5 + 0.2  # its wire broken. The tab itself, at 2.3 V or more when the LED is lit, trips it as well: simulated, limit_runs.py cases
    assert {limit.parts[r]["sym"] for r in limit.on("TAB_HOT")} == {"Thermistor_PTC", "Q_NMOS_GSD", "R", "C"}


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


def test_the_self_tests_limits_tell_a_dead_limiter_from_a_sound_one() -> None:
    """docs/hardware/limit-board.md gives these limits to the main board's program, as differences: light asked for with FULL low (held), and again with FULL high (through)."""
    sys.path.insert(0, str(ROOT / "hardware/spice"))
    import limit_runs

    page = (ROOT / "docs/hardware/limit-board.md").read_text()
    for amps in (0.511, 0.653, 0.87, 1.088, 1.305):
        at = limit_runs.selftest(amps, asked=10.0)
        assert at["dead"] > 1.8 * at["high"] and at["board"] * 0.9 < at["high"]
        assert f"| {amps:g} A | {1e3 * at['high']:.0f} mV | {1e3 * at['dead']:.0f} mV |" in page.replace("**", "")
    assert limit_runs.OFF > 2 * limit_runs.Reader().step + 0.001  # a sound board passes the last step
    at = limit_runs.selftest(1.088, asked=10.0)
    assert abs(at["board"] - 0.0329) < 0.0005 and abs(at["amps"] - 0.0228) < 0.0004  # as simulated from the drawing
    assert f"{1e3 * at['zero low']:.0f} to {1e3 * at['zero high']:.0f} mV" in page
    # with 5 W/m2 instead, or an input of the controller that lets twice as much leak: the first is tighter, the second changes nothing in a difference
    assert limit_runs.selftest(1.088, asked=5.0)["dead"] < 0.5 * at["dead"]
    assert limit_runs.selftest(1.088, reader=limit_runs.Reader(leak=2e-6))["high"] == at["high"]
    small, big = limit_runs.Reader().share
    assert abs(small - 0.892) < 0.001 and abs(big - 0.990) < 0.001


def test_every_part_number_fits_its_value(limit) -> None:
    """Value, tolerance, size, voltage and maker, read out of the number itself (part_numbers.py)."""
    from limit_net import Net as Full
    from part_numbers import faults

    parts = Full.read().parts  # with every field
    assert faults(parts) == []
    r = one(limit, value="8.66k")
    wrong = {**parts, r: {**parts[r], "mpn": limit.parts[one(limit, value="26.1k")]["mpn"]}}
    assert any(f.startswith(f"{r} 8.66k") and "the number says 2.61e+04" in f for f in faults(wrong))


def test_a_resistor_on_the_legs_shuts_the_transistor_when_its_gate_joint_opens(limit) -> None:
    """Soldered to Q101's gate and source legs themselves: on the board it would sit on the wrong side of that joint."""
    from limit_net import on_the_legs

    [(ref, legs)] = on_the_legs().items()
    q = one(limit, mpn="IXTP15N50L2")
    assert legs == {"value": "100k", "mpn": "MBA02040C1003FCT00", "pins": {"1": limit.net[(q, "1")], "2": limit.net[(q, "3")]}}
    assert ref not in limit.parts and {legs["pins"]["1"], legs["pins"]["2"]} == {"GATE", "LED_S"}


# ---------------------------------------------------------------- every pin and every value
# Each part with a direction or more than two pins, by its maker's own pin order: the independent review checked these pins against the makers' tables (2026-12-28). "-" is a pin that stays empty.
WIRED = """
IXTP15N50L2     GATE LED_DRV LED_S                                            | gate drain source: the driver's plus comes in at the tab
BC817-40LT1G    PEAK_B LED_A GATE                                             | base emitter collector: takes the gate down when the two 0.075 Ohm drop more than its base needs
INA299A1IDBVR   I_LIM GND LED_S LED_M VOFS +10V5                              | out gnd in+ in- ref vs: the limiter's own measurement
INA299A1IDBVR   I_MON GND LED_M LED_A VOFS +3V3                               | the same, for the main board
OPA192IDBVR     EA_OUT GND THR EA_IN +10V5                                    | out v- in+ in- v+
TLV9062IDR      VOFS VOFS VOFS_DIV GND THR THR_BUF THR_BUF +3V3               | out1 in1- in1+ v- in2+ in2- out2 v+
INA301A1IDGKR   +3V3 - OVER_SET GND GND OVER_N OVER_M OVER_P                  | vs out limit gnd reset(low: follows) alert in- in+
AO3400A         FULL_G GND LOWER                                              | gate source drain
AO3400A         LOWER VOFS LOWER_D                                            | FULL low: the threshold is pulled down
AO3400A         TESTING GND Q10MA_PULL                                        | 10 mA only in the test
AO3400A         TESTING GND LED_K                                             | and its way to 0 V, only in the test
AO3400A         HOLDS GND LED_LIMIT_HOLD_N_X                                  |
AO3400A         TESTING GND LED_OK_X                                          |
AO3400A         HOT GND LED_LIMIT_HOT_N_X                                     |
AO3400A         LED_GOOD GND QGOOD_PULL                                       |
AO3400A         HOT_OK GND QCOOL_PULL                                         |
AO3400A         ON GND CLEAR_IN                                               | no CLEAR while the lamp's supply is on
BSS138LT1G      TAB_HOT GND COOL_N                                            |
AO3401A         Q10MA_G E15V_SW TEST_A                                        | gate source drain
AO3401A         QCOOL_G E15V_FWD E15V_COOL                                    |
AO3401A         QGOOD_G E15V_COOL DRV_15V                                     |
TLV1704AIPWR    WINDOW WINDOW +10V5 V_LOW HALF HALF V_HIGH HALF V_OPEN REF25 J1_SEEN GND WINDOW PLUGGED | out2 out1 v+ in1- in1+ in2- in2+ in3- in3+ in4- in4+ v- out4 out3
TLV1702AIDGKR   ON_RAW V_ON J1_SEEN GND V_HOLD_TOP EA_OUT HOLDS +10V5         | out1 in1- in1+ v- in2+ in2- out2 v+
SN74LVC2G17DBVR ON_CAP GND WAIT_CAP ASK +3V3 ON                               | 1a gnd 2a 2y vcc 1y
SN74LVC1G17DBVR - CLEAR_IN GND CLEAR +3V3                                     | nc a gnd y vcc
SN74LVC1G11DBVR ON GND PLUGGED KEEP +3V3 HOT_OK                               | a gnd b y vcc c
SN74LVC1G74DCUR ASK WINDOW TESTING GND LED_GOOD KEEP +3V3 +3V3                | clk d q- gnd q clr- pre- vcc: Q- is "testing"
SN74LVC1G74DCUR CLEAR +3V3 HOT GND HOT_OK COOL_N +3V3 +3V3                    |
TPS7A4901DGNR   +10V5 V10_FB - GND E15V_IN V10_NR - E15V_IN GND               | out fb nc gnd en nr dnc in pad
TPS7A4901DGNR   +3V3 V33_FB - GND E15V_IN V33_NR - E15V_IN GND                |
REF3425TIDBVR   - GND - +10V5 - REF25                                         | nc gnd nc in nc out: the T pinout
TMP302CDRLR     TRIP0 GND COOL_N GND +3V3 TRIP1                               | tripset0 gnd out- hystset(low: 5 K) vs tripset1
TLV803EA29RDBZR COOL_N GND +3V3                                               | reset- gnd vdd: the R pinout
MCR08BT1G       GND CROW CROW_G                                               | cathode anode gate
ESD2CAN24DBZRQ1 LED_A LED_K CHASSIS                                           | strikes go to the case, not to 0 V
PMEG6030EP      LED_A GND                                                     | cathode anode
PMEG6030EP      DRV_15V GND                                                   |
PMEG6030EP      E15V_IN E15V_LATCH                                            |
PMEG6030EP      E15V_FWD E15V_SW                                              |
BAT54LT1G       GND - OVER_P                                                  | anode, empty, cathode
BAT54LT1G       GND - OVER_M                                                  |
BAT54LT1G       ON_RAW - ON_CAP                                               | on at once, off slowly
BAT54LT1G       WAIT_CAP - ON                                                 | the wait begins anew each time
1N4148W-7-F     CROW GATE                                                     | cathode anode
MMSZ5242BT1G    +10V5 CROW_G                                                  | cathode anode
MMSZ5231BT1G    +3V3 CROW_G                                                   |
B6B-XH-A        DRV_15V DRV_15V - - GND GND                                   |
B7B-XH-A        LED_DRV LED_DRV LED_DRV - LED_K LED_K LED_K                   |
1757268         LED_A LED_K - CHASSIS                                         |
"""
FREE = {("TPS7A4901DGNR", 3)}  # "Not internally connected. This pin can either be left open or tied to GND" (SBVS121E, pin functions): the only fault of 1123 that no test here sees


def test_every_pin_goes_where_its_maker_says(limit) -> None:
    want = sorted(tuple(line.split("|")[0].split()) for line in WIRED.strip().splitlines())
    pins: dict = {}
    for (r, p), n in limit.net.items():
        pins.setdefault(r, {})[int(p)] = "-" if n.startswith("unconnected-") or (limit.parts[r]["mpn"], int(p)) in FREE else n
    have = sorted((limit.parts[r]["mpn"], *(n for _, n in sorted(at.items()))) for r, at in pins.items() if limit.parts[r]["mpn"] in {w[0] for w in want} or r[0] in "UQD" or r.startswith("SCR"))
    assert have == want


def cap(net: Net, a: str, b: str = "GND") -> list[float]:
    return sorted(farads(net.parts[r]["value"]) for r in net.between(a, b, "C"))


def test_the_limiters_loop_and_what_takes_the_first_peak(limit) -> None:
    """The loop was simulated with these values. Slower, and the first peak grows; faster, and it may swing."""
    assert cap(limit, "EA_OUT", "EA_Z") == pytest.approx([1e-9])
    assert "C0G" in limit.parts[limit.between("EA_OUT", "EA_Z", "C")[0]]["value"]
    assert value(limit, "EA_Z", "EA_IN") == [100] and value(limit, "LED_S", "PEAK_B") == [100]
    for shunt in (limit.between("LED_S", "LED_M", "R"), limit.between("LED_M", "LED_A", "R")):
        assert [limit.parts[r]["value"] for r in shunt] == ["75m"]
    dampers = [r for r in limit.on("LED_DRV") if limit.parts[r]["value"] == "2.2"]
    assert len(dampers) == 2
    for r in dampers:
        (mid,) = limit.ends(r) - {"LED_DRV"}
        assert cap(limit, mid) == pytest.approx([47e-6])
        (c,) = limit.between(mid, "GND", "C")
        assert limit.net[(c, "1")] == mid  # its plus


def test_the_two_test_currents(limit) -> None:
    """10 mA for the question, 1 mA for as long as the lamp's supply is on. Through resistors only: no chip can make them more, and the 10 mA have a transistor of their own."""
    led = 2.5
    (a,), (b,), (small,) = value(limit, "TEST_A", "TEST_B"), value(limit, "TEST_B", "LED_S"), value(limit, "E15V_SW", "LED_S")
    assert 9.5e-3 < (15 - led) / (a + b) < 10.5e-3 and 0.9e-3 < (15 - led) / small < 1.1e-3
    assert {limit.parts[r]["sym"] for r in limit.on("TEST_A")} == {"R", "Q_PMOS_GSD"} and {limit.parts[r]["sym"] for r in limit.on("TEST_B")} == {"R"}
    assert (15 - led) ** 2 / (a + b) / 2 < 0.125 * 0.6  # W in each, 0805


def test_the_windows_dividers_and_waits(limit) -> None:
    for a, b in (("LED_A", "HALF"), ("HALF", "GND"), ("REF25", "V_LOW"), ("V_HIGH", "GND")):
        assert value(limit, a, b) == [10e3], (a, b)
    (a,), (b,) = value(limit, "REF25", "V_OPEN"), value(limit, "V_OPEN", "GND")
    assert 4.4 < 2 * 2.5 * b / (a + b) < 4.6  # over the LED's voltage when lit, under what an open plug shows
    assert cap(limit, "HALF") == pytest.approx([1e-6])  # with 5k: 5 ms, so a strike on the cable is no "plug pulled"
    assert value(limit, "+3V3", "ON_RAW") == [10e3]
    assert 0.2 < value(limit, "ON_RAW", "ON_CAP")[0] * cap(limit, "ON_CAP")[0] < 0.35
    assert 0.25 < value(limit, "ON", "WAIT_CAP")[0] * cap(limit, "WAIT_CAP")[0] < 0.4  # long enough for the window's filter and every rail
    (a,), (b,) = value(limit, "+10V5", "V_HOLD_TOP"), value(limit, "V_HOLD_TOP", "GND")
    assert 0.96 < b / (a + b) < 0.98


def test_the_rails_and_what_watches_them(limit) -> None:
    for rail, fb, nr, volts in (("+10V5", "V10_FB", "V10_NR", 10.5), ("+3V3", "V33_FB", "V33_NR", 3.3)):
        (a,), (b,) = value(limit, rail, fb), value(limit, fb, "GND")
        assert 1.185 * (1 + a / b) == pytest.approx(volts, rel=0.01), rail
        assert cap(limit, nr) == pytest.approx([10e-9])
        assert cap(limit, rail)[-1] == pytest.approx(10e-6)  # its own output capacitor, 2.2 uF at least by its sheet
    mids = {n for n in limit.nodes if "CMID" in n}
    assert len(mids) == 2
    for mid in mids:
        assert cap(limit, "E15V_IN", mid) == cap(limit, mid) == pytest.approx([10e-6])
    assert cap(limit, "REF25") == pytest.approx([1e-6])  # 0.1 to 10 uF by its sheet
    # the thyristor's gate: 1k takes the Zeners' leakage, 10 nF the spikes
    assert value(limit, "CROW_G", "GND") == [1e3] and cap(limit, "CROW_G") == pytest.approx([10e-9])
    assert value(limit, "E15V_IN", "CROW") == [3.3]


def test_every_supply_pin_has_its_100_nanofarads(limit) -> None:
    for rail, more in (("+10V5", [1e-6]), ("+3V3", [])):  # 1 uF beside the reference's own input
        chips = [r for r in limit.on(rail) if r[0] == "U" and not limit.parts[r]["mpn"].startswith("TPS7A49")]
        assert len(chips) >= 5
        assert [c for c in cap(limit, rail) if c < 5e-6] == pytest.approx([100e-9] * len(chips) + more), rail


def test_the_small_resistors_and_filters(limit) -> None:
    """Pull-ups and gates at 10k and 100k: far from what a chip's leakage moves (microamperes), and far from what a chip's output can't carry (milliamperes)."""
    for a, b in (("REF25", "WINDOW"), ("REF25", "PLUGGED"), ("+3V3", "COOL_N"), ("GND", "TRIP0"), ("GND", "TRIP1"), ("LED_GOOD", "GND"), ("HOT_OK", "GND")):
        assert value(limit, a, b) == [10e3], (a, b)
    assert value(limit, "TESTING", "GND") == value(limit, "HOT", "GND") == [100e3]
    assert value(limit, "E15V_SW", "Q10MA_G") == [10e3] and value(limit, "Q10MA_G", "Q10MA_PULL") == [15e3]
    # what leaves on J2 stands behind 1k: a short there takes nothing from the limiter
    assert value(limit, "THR_BUF", "LED_LIMIT_THR") == value(limit, "I_MON", "I_LED") == value(limit, "LED_LIMIT_FULL", "FULL_G") == [1e3]
    for net in ("THR", "VOFS_DIV", "TAB_HOT", "CLEAR_IN"):
        assert cap(limit, net) == pytest.approx([100e-9]), net
    # OVER warns at 1.39 A while its chosen resistor is missing: 80 uA into this one, gain 20, 0.075 Ohm
    (fixed,) = value(limit, "OVER_SET", "GND")
    assert 80e-6 * fixed / 20 / 0.075 == pytest.approx(1.39, rel=0.01)
    assert [limit.parts[r]["value"] for r in limit.between("OVER_SET", "GND", "R") if limit.parts[r]["dnp"]] == ["R_OVER"]
    for trip in ("TRIP0", "TRIP1"):  # the empty places that would raise the trip by 5 and 10 K
        (r,) = limit.between("+3V3", trip, "R")
        assert limit.parts[r]["dnp"] and limit.parts[r]["value"] == "0"


def test_no_node_of_the_simulations_bench_has_a_nets_name(limit) -> None:
    """ngspice does not tell capitals apart: a source named like a net would hold that net. One did (`tab_hot`, 2026-12-28), and the runs it spoiled looked right. Only the plugs' nets are shared."""
    import limit as model
    import limit_runs as runs
    from dataclasses import replace
    parts = model.drawing()
    nets = {n.lower() for p in parts.values() for n in p.pins.values()} - {"0"}
    plugs = {n.lower() for (r, _), n in limit.net.items() if r in ("J1", "J2", "J3", "J4", "J5")}
    for name, (around, extra) in runs.CASES.items():
        text = model.deck({}, replace(around, bench=""), runs.Seal(), 0.1, **{k: v for k, v in extra.items() if k != "stop"}).lower()
        lines = [x for x in text.splitlines() if not x.startswith("*")]
        assert set(re.findall(r"[a-z_0-9+]+", "\n".join(lines))) & nets <= plugs, name
