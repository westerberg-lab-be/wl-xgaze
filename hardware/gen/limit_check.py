"""Sheet "check": WELFARE ITEM 2. Is the right LED there? No program is in it; the lamp's driver gets its 15 V only after a yes.

J1-1 comes on: 10 mA and 1 mA flow through the LED, its minus is held at 0 V, the driver has no supply. After 0.17 to 0.42 s one clock edge asks once:

    WINDOW    V_LOW < HALF < V_HIGH (half the LED's voltage), and J1-1 above 11.9 V: four open outputs on one line
    LED_OK    the latch. High: the 10 mA end, the LED's minus is let go, the driver gets its 15 V
    cleared   by a pulled plug (LED above 4.5 V), by the heat latch, or once J1-1 has been away for 0.2 to 0.8 s

**What differs from the first sums (second-limit.md, section 12), and why.**
1. **J1-1 "away" means under 2.5 V for a while, not under 11.9.** As first drawn, 11.9 V cleared the latch and started the wait again. But the box's switch limits its current: while it fills
   the driver's capacitors, or holds a shorted driver, J1-1 sinks far under 11.9 V. The lamp then never starts, or it goes dark and lights again by itself about twice a second. Now a dip
   changes nothing, the box's own switch gives up after its 0.15 s and stays off, and only a real off and on asks again.
2. **V_HIGH's chosen resistor stands at the top.** An empty or broken place there then means "too high for everything", so dark. V_LOW's stands at 0 V, dark as well.
3. **The heat latch clears this one too,** so that one shorted transistor in the 15 V does not keep a hot lamp lit.

One clock for each switching on. A plug pulled and put back: dark until J1-1 has been off.
"""

from __future__ import annotations

from box_lib import LVC1G74, LVC2G17
from limit_lib import R0805, TLV1702, TLV1704, LimitSheet

TITLE = "check"
FILE = "check.kicad_sch"
SEAL = "chosen at sealing: docs/hardware/limit-board.md"


def build(s: LimitSheet) -> None:
    s.note("WELFARE ITEM 2: THE TEST CURRENTS. 10 mA only until the latch says yes; 1 mA as long as J1-1 is on, so that a pulled plug shows at level 0 too.")
    s.high_side("E15V_SW", "TEST_A", "TESTING", "Q10MA")
    s.r("619", "TEST_A", "TEST_B", R0805)
    s.r("619", "TEST_B", "LED_S", R0805)
    s.bought("Device", "R", "12.4k", {"1": "E15V_SW", "2": "LED_S"}, "Resistor_SMD:R_1206_3216Metric", "R", "RC1206FR-0712K4L", "Yageo", note="this size for the 1 mm between the 15 V and the LED's plus")
    s.nmos("TESTING", "LED_K", "GND")
    s.newline()

    s.note("THE WINDOW. The four empty places are filled at sealing: empty is dark.")
    s.r01("10k", "LED_A", "HALF")
    s.r01("10k", "HALF", "GND")
    s.c("1u", "HALF", "GND")
    s.r01("10k", "REF25", "V_LOW")
    s.chosen("R_LOW_A", "V_LOW", "V_LOW_MID", SEAL)
    s.chosen("R_LOW_B", "V_LOW_MID", "GND", SEAL)
    s.chosen("R_HIGH_A", "REF25", "V_HIGH_MID", SEAL)
    s.chosen("R_HIGH_B", "V_HIGH_MID", "V_HIGH", SEAL)
    s.r01("10k", "V_HIGH", "GND")
    s.r("10k", "REF25", "V_OPEN")
    s.r("90.9k", "V_OPEN", "GND")
    s.r("37.4k", "E15V_SW", "J1_SEEN")
    s.r("10k", "J1_SEEN", "GND")
    s.ti(TLV1704, {"5": "HALF", "4": "V_LOW", "2": "WINDOW", "7": "V_HIGH", "6": "HALF", "1": "WINDOW", "9": "V_OPEN", "8": "HALF", "14": "PLUGGED",
                   "11": "J1_SEEN", "10": "REF25", "13": "WINDOW", "3": "+10V5", "12": "GND"}, "TLV1704AIPWR")
    s.c("100n", "+10V5", "GND")
    # Pulled up by the reference, which lives from the comparators' own 10.5 V: if that alone is missing, open outputs say "no" instead of "yes", and what was lit goes dark and
    # stays so. 2.5 V is a high for the two logic chips (2.0 at least).
    s.r("10k", "REF25", "WINDOW")
    s.r("10k", "REF25", "PLUGGED")
    s.newline()

    s.note("J1-1 IS THERE (over 2.5 V; it must be away for 0.2 to 0.8 s to count as off), then the wait, then the one clock edge. The other half: the limiter holds.")
    s.r("37.4k", "REF25", "V_ON")
    s.r("10k", "V_ON", "GND")
    s.r("10k", "+10V5", "V_HOLD_TOP")
    s.r("348k", "V_HOLD_TOP", "GND")  # 97 % of the 10.5 V: while it does not hold, the amplifier stands at its rail
    s.ti(TLV1702, {"3": "J1_SEEN", "2": "V_ON", "1": "ON_RAW", "5": "V_HOLD_TOP", "6": "EA_OUT", "7": "HOLDS", "8": "+10V5", "4": "GND"}, "TLV1702AIDGKR")
    s.c("100n", "+10V5", "GND")
    s.r("10k", "+3V3", "HOLDS")
    s.says("HOLDS", "LED_LIMIT_HOLD_N")
    s.r("10k", "+3V3", "ON_RAW")
    s.diode("ON_RAW", "ON_CAP")
    s.r("270k", "ON_CAP", "ON_RAW")
    s.c("1u", "ON_CAP", "GND")
    s.ti(LVC2G17, {"1": "ON_CAP", "6": "ON", "3": "WAIT_CAP", "4": "ASK", "5": "+3V3", "2": "GND"}, "SN74LVC2G17DBVR")
    s.c("100n", "+3V3", "GND")
    s.r("330k", "ON", "WAIT_CAP")
    s.diode("WAIT_CAP", "ON")
    s.c("1u", "WAIT_CAP", "GND")
    s.newline()

    s.note("THE LATCH, and the second transistor in the driver's 15 V (the first one is the heat latch's, sheet guard).")
    s.and3("ON", "PLUGGED", "HOT_OK", "KEEP")
    s.ti(LVC1G74, {"1": "ASK", "2": "WINDOW", "7": "+3V3", "6": "KEEP", "4": "GND", "5": "LED_GOOD", "3": "TESTING", "8": "+3V3"}, "SN74LVC1G74DCUR")
    s.c("100n", "+3V3", "GND")
    s.r("10k", "LED_GOOD", "GND")
    s.r("100k", "TESTING", "GND")  # neither gate floats if the 3.3 V alone is missing
    s.says("TESTING", "LED_OK")
    s.high_side("E15V_COOL", "DRV_15V", "LED_GOOD", "QGOOD")
    s.newline()
    for net in ("HALF", "V_LOW", "V_HIGH", "WINDOW", "PLUGGED", "ON", "ASK", "LED_GOOD", "DRV_15V"):
        s.tp(net)
