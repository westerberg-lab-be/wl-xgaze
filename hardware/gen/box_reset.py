"""Sheet "reset": WELFARE ITEMS 2 AND 4. What forces every lamp's and the motors' guard off, with no program in it.

1. **The held break.** The PC's fiber lit without a pause for 50 to 150 ms resets the MCU (Call 12). While it is lit,
   HOLD_CHG charges 470 nF through 330k; past half of 3.3 V the comparator pulls RUN low. Nominal
   0.693 x 330k x 470n = 107 ms. With the capacitor at -10 %/+10 % and 15 % less when hot or cold, the resistor's 1 %, the
   threshold's 2 % and the diode's leakage, it lies between 78 and 122 ms (COMPUTED; Task 24 simulates it).
   One dark bit empties it through 1k. A stream of zero bytes at 1 Mbaud is dark for 1 us in 10: it settles near
   0.7 V, far under the threshold of 1.65 V.
2. **The supervisors.** One watches 3.3 V (2.93 V), one 5 V (4.38 V). Either pulls SUP_N low for as long as its rail is low
   and 200 ms more. SUP_N pulls RUN low through a diode, so no other part has to work for that, and RUN never pulls SUP_N.
3. **Two outputs, each through packages of its own:** GUARDS_OK_A and GUARDS_OK_B are high only while RUN and SUP_N both
   are. Task 23 gives one way off of every lamp A and the other B, so that no single part here holds both open. Each has a
   pull-down: a dead 3.3 V reads as "off".

RUN is pulled low by the comparator, by the diode and by the debug plug, and by nothing else; only 10k pulls it up.
"""

from __future__ import annotations

from box_lib import LVC2G17, SOT23, SOT235, TLV803E, TLV803E_R, BoxSheet

TITLE = "reset"
FILE = "reset.kicad_sch"


def build(s: BoxSheet) -> None:
    s.note("WELFARE ITEMS 2 AND 4. The held break, the two supervisors and what they force off (hardware/gen/box_reset.py).")
    s.gate("74LVC1G14", {"1": None, "2": "CTRL_RX", "3": "GND", "4": "HOLD_LIT", "5": "+3V3"}, "SN74LVC1G14DBVR")
    s.r("330k", "HOLD_LIT", "HOLD_CHG")
    s.c("470n", "HOLD_CHG", "GND")
    s.r("1k", "HOLD_DIS", "HOLD_LIT")
    s.bought("Diode", "1N4148W", "1N4148W", {"1": "HOLD_DIS", "2": "HOLD_CHG"}, "Diode_SMD:D_SOD-123", "D", "1N4148W-7-F",
             "Diodes Incorporated")
    s.r("100k", "+3V3", "HOLD_REF")
    s.r("100k", "HOLD_REF", "GND")
    s.bought("Comparator", "TLV7041DBV", "TLV7041", {"1": "RUN", "2": "GND", "3": "HOLD_REF", "4": "HOLD_CHG", "5": "+3V3"},
             SOT235, "U", "TLV7041DBVR", "Texas Instruments")
    s.c("100n", "+3V3", "GND")
    s.r("10k", "+3V3", "RUN")
    s.newline()
    s.own(TLV803E_R, {"3": "+3V3", "2": "GND", "1": "SUP_N"}, "TLV803EA29RDBZR", "Texas Instruments",
          note="pinout R: pin 1 RESET, pin 2 GND, unlike its neighbor's")
    s.own(TLV803E, {"3": "+5V", "1": "GND", "2": "SUP_N"}, "TLV803EA43DBZR", "Texas Instruments")
    for rail in ("+3V3", "+5V"):  # each asks for 0.1 uF at least, and a 100 nF part keeps 0.09
        s.c("1u", rail, "GND")
    s.r("10k", "+3V3", "SUP_N")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "RUN", "3": "SUP_N", "2": None}, SOT23, "D", "BAT54SLT1G", "onsemi",
             note="one of its two diodes is used")
    s.newline()
    for way in "AB":
        s.dual(LVC2G17, {"1": "RUN", "6": f"RUN_S{way}", "3": "SUP_N", "4": f"SUP_S{way}", "2": "GND", "5": "+3V3"},
               "SN74LVC2G17DBVR")
        s.gate("74LVC1G08", {"1": f"RUN_S{way}", "2": f"SUP_S{way}", "3": "GND", "4": f"GUARDS_OK_{way}", "5": "+3V3"},
               "SN74LVC1G08DBVR")
        s.r("8.2k", f"GUARDS_OK_{way}", "GND")
        s.tp(f"GUARDS_OK_{way}")
    s.tp("RUN")
    s.tp("SUP_N")
    s.tp("HOLD_CHG")
