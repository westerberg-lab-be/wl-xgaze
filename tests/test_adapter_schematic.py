"""The schematic of the eye box's PC adapter, as KiCad reads the committed file, and its circuits simulated.

Reasons and sources of every figure: docs/hardware/adapter-parts.md. The rule that matters most is "dark is idle": with no
power, no USB, no driver, or a PC asleep, the adapter sends no light. A light of 50 to 150 ms would reset the eye box.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
import adapter_kicad  # noqa: E402
import adapter_sim  # noqa: E402
import gen_adapter  # noqa: E402

SCH = ROOT / "hardware" / "adapter" / "eye-box-adapter.kicad_sch"
pytestmark = pytest.mark.kicad

#: The pins, copied by hand from the makers' tables, not from our symbols: CP2105 table 7, TPS2660 (PWP) section 6, TPS63000 section 6,
#: TPS22919 section 6, TLV803E (SLVSES2J, Figure 6-3: pinout R), SN74LVC1G97, SN74LVC1G17 (DBV), HFBR-1414TZ and 2412TZ (AV02-0176EN), AO3400A, TPD2E2U06 (DRL).
PINS = {
    "CP2105-F01-GM": {"2": "GND", "3": "USB_DP", "4": "USB_DM", "5": "+3V3", "6": "+3V3", "7": "+5V", "8": "+5V", "9": "BRIDGE_RST",
                      "12": "RXD", "13": "TXD", "16": "BRIDGE_VPP", "17": "AWAKE", "20": "SCI_RXD", "25": "GND"},
    "TPS26600PWPT": {"1": "VBUS", "2": "VBUS", "3": "VBUS", "5": "OVP", "6": "RTN", "8": "RTN", "9": "GND", "11": "FUSE_ILIM", "12": "FUSE_DVDT",
                     "15": "VSAFE", "16": "VSAFE", "17": "RTN"},
    "TPS63000DRCR": {"1": "+5V", "2": "BUCK_L2", "3": "GND", "4": "BUCK_L1", "5": "VSAFE", "6": "BUCK_EN", "7": "AWAKE", "8": "BUCK_VINA",
                     "9": "GND", "10": "BUCK_FB", "11": "GND"},
    "TPS22919DCKT": {"1": "+5V", "2": "GND", "3": "AWAKE", "5": "+5V_SW", "6": "+5V_SW"},
    "SN74LVC1G97DBVR": {"1": "AWAKE", "2": "GND", "3": "GND", "4": "LIGHT", "5": "+3V3", "6": "TXD"},
    "SN74LVC1G17DBVT": {"2": "RX_OC", "3": "GND", "4": "RXD", "5": "+3V3"},
    "HFBR-1414TZ": {"2": "TX_A", "3": "TX_K", "6": "TX_A", "7": "TX_A"},
    "HFBR-2412TZ": {"2": "RX_VCC", "3": "GND", "6": "RX_OC", "7": "GND"},
    "TLV803EA29RDBZR": {"1": "BRIDGE_RST", "2": "GND", "3": "+3V3"},
    "AO3400A": {"1": "LIGHT", "2": "GND", "3": "TX_K"},
}
#: The most each net can carry in service or with 24 V on the port, and the least any capacitor across it must be rated for.
NET_VOLTS = {"VBUS": 24 * 1.05, "VSAFE": 6.3, "+5V": 5.6, "+5V_SW": 5.6, "RX_VCC": 5.6, "+3V3": 3.6, "BUCK_VINA": 6.3, "BUCK_EN": 6.3,
             "BRIDGE_VPP": 6.6, "FUSE_DVDT": 5.0, "BUCK_FB": 5.6}
RATED = {"12105C106K4Z2A": 50, "08055C105K4Z2A": 50, "C0603X104K5RACTU": 50, "GCJ188R71E105KA01D": 25, "C0805X475K3RACTU": 25,
         "C0603C220J5GACTU": 50}


@pytest.fixture(scope="module")
def made():
    return gen_adapter.schematic()


@pytest.fixture(scope="module")
def net():
    return adapter_kicad.netlist(SCH)


@pytest.fixture(scope="module")
def comps():
    return adapter_kicad.components(SCH)


def ends(net, ref):
    return {n for (r, _), n in net.items() if r == ref}


def between(net, comps, a, b, letter):
    return sorted(comps[r]["value"] for r in comps if re.fullmatch(letter + r"\d+", r) and ends(net, r) == {a, b})


def test_the_committed_files_are_what_the_generator_writes(made):
    files, _ = made
    old = [n for n, t in files.items() if not (gen_adapter.OUT / n).exists() or (gen_adapter.OUT / n).read_text() != t]
    assert not old, f"run python3 hardware/gen/gen_adapter.py: {old}"


def test_kicads_rule_check_finds_nothing():
    assert adapter_kicad.erc(SCH) == []


def test_every_reference_once_and_no_part_lost(made, comps):
    """KiCad merges two symbols of one reference without a word, so the parts are counted in the generator, the file and the netlist."""
    _, parts = made
    refs = Counter(re.findall(r'\(property "Reference" "([A-Z]+\d+)"', SCH.read_text()))
    placed = {r: n for r, n in refs.items() if not r.startswith("PWR")}
    assert [r for r, n in placed.items() if n > 1] == []
    assert len({p.ref for p in parts.values()}) == len(parts)
    assert {p.ref for p in parts.values()} == set(comps) == set(placed)


def test_every_part_has_its_number_and_maker(comps):
    for ref, c in comps.items():
        if not ref.startswith("TP"):
            assert c.get("MPN") and c.get("Manufacturer"), f"{ref} {c['value']}"


def test_pins_are_the_makers(net, comps):
    for mpn, pins in PINS.items():
        ref, = (r for r, c in comps.items() if c.get("MPN") == mpn)
        got = {pin: n for (r, pin), n in net.items() if r == ref and not n.startswith("unconnected-")}
        assert got == pins, mpn


def test_light_needs_usb_awake_and_a_zero(net, comps):
    """The gate's truth, from the sheet's table (Y = B while C is low, Y = A while C is high), over every state of the two signals."""
    gate = PINS["SN74LVC1G97DBVR"]
    for awake in (0, 1):
        for txd in (0, 1):
            level = {"AWAKE": awake, "TXD": txd, "GND": 0}
            b, a, c = (level[gate[p]] for p in ("1", "3", "6"))
            assert (b if c == 0 else a) == (awake and not txd)
    # what the bridge does not drive rests on resistors: TXD high, AWAKE low, the light's gate low; no DTR, RTS or GPIO pin is joined to anything
    assert between(net, comps, "TXD", "+3V3", "R") == ["10k"]
    assert between(net, comps, "AWAKE", "GND", "R") == ["4.7k"] == between(net, comps, "LIGHT", "GND", "R")
    assert between(net, comps, "+5V_SW", "TX_A", "R") == ["43 0.75W"]
    assert {r for (r, _), n in net.items() if n == "TX_A"} == {r for r, c in comps.items() if c["value"] in ("43 0.75W", "HFBR-1414TZ")}
    # and the transmitter's own supply comes through the switch that AWAKE closes, by no other way (the coil and the indicators are loads)
    onto = {r for (r, _), n in net.items() if n == "+5V_SW"}
    assert {c for r in onto for c in (comps[r].get("MPN"),) if c and not c.startswith(("C0", "RC", "AC"))} == {
        "TPS22919DCKT", "LQM21PN1R0MC0D", "APA1606ZGCK", "APA1606SYCK"}


def test_awake_low_whatever_floats(comps):
    """The bridge's weak pull-up in reset (at most 50 uA) into the pull-down stays under every threshold AWAKE meets."""
    v = 50e-6 * 4.7e3 * 1.01
    assert v < 0.35      # TPS22919 VIL
    assert v < 0.4       # TPS63000 PS/SYNC VIL
    assert v < 0.84      # SN74LVC1G97 VT-, least at 3 V
    assert 10e-6 * 4.7e3 < 0.65     # the gate without power leaks at most 10 uA; AO3400A turns on at 0.65 V at the least


def test_the_bridge_is_held_in_reset_until_its_supply_stands(made, net, comps):
    """CP2105 table 4 asks for a supply that rises in 1 ms; ours takes longer, so a supervisor holds the reset pin low until it stands."""
    assert between(net, comps, "BRIDGE_RST", "+3V3", "R") == ["10k"]
    assert not [r for r in comps if r.startswith("C") and "BRIDGE_RST" in ends(net, r)]     # it would slow the hold after a quick re-plug
    for port in (4.4, 5.0, 5.25):
        for current in (4.0e-6, 5.5e-6):
            r = adapter_sim.start(made[1], port, current)
            assert r["ramp"] > 1e-3         # the reason for the part: were the supply quick enough, this test should be thought over
            assert r["at_3v0"] <= 0.3 and r["early"] == 0
            assert r["released"] - r["reached"] >= 0.1
        for gap in (0.005, 0.02, 0.2):      # out, and in again, with the capacitors still charged
            r = adapter_sim.start(made[1], port, gap=gap)
            assert r["fell_to"] < 3.0 and r["at_3v0"] <= 0.3 and r["early"] == 0
            assert r["released"] - r["reached"] >= 0.1
            assert adapter_sim.start(made[1], port, gap=gap, c_rst=1e-6)["at_3v0"] > 0.6    # a capacitor in its place would not hold


def test_every_port_pin_is_clamped(net, comps):
    esd = {n for r, c in comps.items() if c.get("MPN") == "TPD2E2U06DRLR" for n in ends(net, r)}
    assert {"CC1", "CC2", "USB_DP", "USB_DM", "GND"} <= esd
    assert between(net, comps, "VBUS", "GND", "D") == ["SMAJ26CA"]
    assert between(net, comps, "CC1", "GND", "R") == ["5.1k"] == between(net, comps, "CC2", "GND", "R")


def test_ceramics_across_the_supply_have_soft_ends_and_volts_to_spare(net, comps):
    soft = {"12105C106K4Z2A", "08055C105K4Z2A", "C0603X104K5RACTU", "GCJ188R71E105KA01D", "C0805X475K3RACTU"}
    for ref, c in comps.items():
        if not re.fullmatch(r"C\d+", ref):
            continue
        nets = ends(net, ref) - {"GND", "RTN"}
        assert RATED[c["MPN"]] >= 1.5 * max(NET_VOLTS[n] for n in nets), (ref, c["MPN"], nets)
        if "BUCK_FB" not in nets:
            assert c["MPN"] in soft, (ref, c["MPN"])


def test_capacitance_left_at_voltage_meets_what_each_chip_asks(made):
    p = made[1]
    left = {k: adapter_sim.left(q) for k, q in p.items() if q.ref.startswith("C") and q.mpn in adapter_sim.LEFT_AT_5V}
    assert left["buck_in"] + left["buck_in_b"] >= 4.7e-6            # TPS63000: "at least 4.7 uF"
    assert left["out_a"] + left["out_b"] >= 0.95 * 15e-6            # TPS63000: 15 uF nominal
    assert 1e-6 <= left["vdd_1u"] + left["vio_1u"] and 1.1 * 3.4e-6 <= 5e-6      # CP2105 VDD: 1 to 5 uF
    assert left["regin"] + left["out_a"] + left["out_b"] >= 1e-6    # CP2105 REGIN: 1 uF, on the same net
    assert left["in_100n"] + left["in_1u"] >= 0.1e-6                # TPS2660: 0.1 uF at least
    assert left["rx_100n"] >= 0.01e-6                               # HFBR-2412TZ: 0.01 to 0.1 uF at its pins


def test_five_volts_stay_inside_the_receivers_window(made):
    p = made[1]
    top, low = adapter_sim.value(p["fb_top"]), adapter_sim.value(p["fb_low"])
    least = 0.495 * (1 + top * 0.999 / (low * 1.001)) * 0.99        # reference 495 to 505 mV, 0.5 % each for line and load
    most = 0.505 * (1 + top * 1.001 / (low * 0.999)) * 1.01
    assert 4.75 < least - 0.03 and most < 5.25, (least, most)
    assert adapter_sim.SUPPLY["min"] <= least + 0.02 and adapter_sim.SUPPLY["max"] >= most - 0.01


@pytest.mark.ngspice
def test_light_is_strong_and_within_the_transmitters_limits(made):
    for supply, vf, tol in (("min", "max", 1.01), ("typ", "typ", 1.0), ("max", "min", 0.99)):
        r = adapter_sim.light(made[1], supply, vf, tol)
        assert 0.060 <= r["i_on"] <= 0.100, (supply, r)
        assert r["i_peak"] <= 0.100 and r["k_top"] < 30     # HFBR-1414TZ, lasting; AO3400A
        assert r["i_off"] < 20e-6
        assert abs(r["t_on"] - r["t_off"]) < 0.05e-6        # 5 % of a bit at 1 Mbaud


@pytest.mark.ngspice
def test_a_gate_stuck_on_cannot_reset_the_box_when_the_plug_is_pulled(made):
    assert adapter_sim.unplugged(made[1])["t_dark"] < 0.049


@pytest.mark.ngspice
def test_receiver_levels(made):
    for vdd, leak, vol, load in ((3.3, 250e-6, 0.5, 40e-12), (3.45, 5e-6, 0.4, 20e-12)):
        r = adapter_sim.receive(made[1], vdd, leak, vol, load)
        assert r["v_high"] > 1.87 + 0.5 and r["v_low"] < 0.84 - 0.2     # SN74LVC1G17 at 3 V
        assert r["t_rise"] < 0.1e-6


@pytest.mark.ngspice
def test_wrong_supplies_do_no_harm(made, net, comps):
    assert between(net, comps, "VBUS", "OVP_MID", "R") == ["49.9k"] == between(net, comps, "OVP_MID", "OVP", "R")
    assert between(net, comps, "OVP", "RTN", "R") == ["24.9k"]
    clamp, = (r for r, c in comps.items() if c.get("MPN") == "BZT52C7V5Q-7-F")
    assert (net[(clamp, "1")], net[(clamp, "2")]) == ("OVP_MID", "RTN")      # KiCad's pin 1 is the cathode
    least, most = adapter_sim.trips(made[1])
    assert 5.5 < least and most < 6.3
    assert adapter_sim.guard(made[1], 5.5)["v_ovp"] < 1.17
    for v in (24.0, 25.2):
        assert 1.3 < adapter_sim.guard(made[1], v)["v_ovp"] < 4.0
    assert -0.3 < adapter_sim.guard(made[1], -24.0)["v_ovp"]


@pytest.mark.ngspice
def test_no_surge_reaches_a_limit(made):
    """A live plug, a reversed one, a short at the supply, the fuse cutting off: with the board's own tracks and a cable of up to 3 uH."""
    for what, r in adapter_sim.surges(made[1]).items():
        assert r["step"] <= 20e-9, what
        assert -60 + 5.3 < r["v_low"] and r["v_top"] < 62, (what, r)        # TPS2660 IN, with its output still charged
        assert -0.3 < r["o_low"] and r["o_top"] < 4.0, (what, r)            # its OVP pin


@pytest.mark.ngspice
def test_a_dead_short_inside_swings_no_output_far_below_ground(made):
    """The fuse lets go at once: its diode takes most of the swing. The switch goes on feeding and limits: no input over its 6 V."""
    kept, bare = adapter_sim.shorts(made[1]), adapter_sim.shorts(made[1], catch=False)
    assert bare["fuse"]["o_low"] < -10 and kept["fuse"]["o_low"] > -6, (bare, kept)
    assert kept["fuse"]["i_top"] < 62 and kept["switch"]["i_top"] < 6.0, kept         # TPS2660 IN; TPS22919 VIN


def test_plugging_in_takes_no_more_than_usb_allows(made):
    for limit in (0.217, 0.255, 0.294):
        for port in (4.4, 5.0, 5.25):
            assert adapter_sim.inrush(made[1], limit, port)["over"] < 50e-6, (limit, port)
