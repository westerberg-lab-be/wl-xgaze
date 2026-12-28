"""Sheet "guard": WELFARE ITEM 2. The two plugs to the main board, the board's own supplies, and the heat latch.

**Supplies:** 10.5 V and 3.3 V from J1's third contact, which stays on while the lamp is dark, and 2.5 V for every threshold from the 10.5 V. Nothing comes from the main board's 5 or 3.3 V, so
none of its faults moves the limit. The 5 V of the first sums are gone: the limiter's amplifier and the reference take 10.5 V, so the limiter can't lose the one and keep the other.

**Heat:** a switch chip beside the transistor's middle lead, set to 90 C by two resistors. The lead is some kelvin cooler than the tab (ESTIMATE; the bench sets it). Too hot, or the 3.3 V
missing for a moment: the latch opens the driver's 15 V and stays so. It also starts so after every loss of power. CLEAR sets it back, by its rising edge, only while J1-1 is off
and the chip is cool again. The transistor in the 15 V is another one than the LED check's.
"""

from __future__ import annotations

from box_lib import LVC1G74, TLV803E_R
from limit_lib import MCR08B, R2512, REF3425T, TMP302, LimitSheet

TITLE = "guard"
FILE = "guard.kicad_sch"
# contact for contact as on the main board. The two 15 V stand across the corner from each other; between lines that differ stands 0 V, and the last four only answer
POWER = ("E15V_SW", "GND", "GND", "E15V_LATCH")
SIGNALS = ("LED_LIMIT_CLEAR", "GND", "LED_LIMIT_FULL", "GND", "I_LED", "GND", "LED_LIMIT_THR", "GND", "LED_LIMIT_OVER_N", "LED_LIMIT_HOLD_N", "LED_OK", "LED_LIMIT_HOT_N")


def build(s: LimitSheet) -> None:
    s.note("WELFARE ITEM 2: THE PLUGS TO THE MAIN BOARD. Pin for pin its plugs LIMIT: POWER and LIMIT: SIGNALS (hardware/gen/box_lamps.py); a test compares both drawings.")
    s.bought("Connector_Generic", "Conn_01x04", "LIMIT: POWER", {str(i + 1): n for i, n in enumerate(POWER)}, "Connector_Molex:Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical", "J",
             "43045-0412", "Molex", ref="J1")
    s.plug("J2", "LIMIT: SIGNALS", SIGNALS)
    for net in ("E15V_LATCH", "GND"):
        s.flag(net)
    s.newline()

    s.note("THE BOARD'S OWN SUPPLIES. Across the 15 V every ceramic is two in series.")
    s.schottky("E15V_LATCH", "E15V_IN")  # a short in the cable then can't pull the regulators' inputs under 0 V (they bear -0.3), nor empty their capacitors
    s.flag("E15V_IN")
    s.regulator("E15V_IN", "+10V5", "78.7k", "V10")
    s.regulator("E15V_IN", "+3V3", "17.8k", "V33")
    # A broken divider or a shorted transistor in a regulator would lift its rail to the whole 15 V and spoil the limiter's own chips, whose limits are 13.2 and 4 to 6 V.
    # Then the thyristor shorts this board's supply: every latch loses its power, so dark; the main board's self-resetting fuse opens; dark until a person has had the hand switch off.
    # The plain diode shuts the lamp's transistor at that same moment, through no chip that the failure may have spoiled. 3.3 Ohm keep the first pulse, out of this board's own
    # capacitors, under the 8 A that the thyristor bears, at 24 V too.
    s.power_r("3.3", "E15V_IN", "CROW", R2512, "CRCW25123R30FKEGHP", "Vishay Dale", "pulse-proof")
    s.bought("Diode", "1N4148W", "1N4148W", {"1": "CROW", "2": "GATE"}, "Diode_SMD:D_SOD-123", "D", "1N4148W-7-F", "Diodes Incorporated")
    s.ti(MCR08B, {"2": "CROW", "3": "CROW_G", "1": "GND"}, "MCR08BT1G", maker="Littelfuse Inc.")
    s.zener("CROW_G", "+10V5", "12V", "MMSZ5242BT1G")
    s.zener("CROW_G", "+3V3", "5.1V", "MMSZ5231BT1G")
    s.r("1k", "CROW_G", "GND")
    s.c("10n C0G", "CROW_G", "GND")
    s.newline()

    s.ti(REF3425T, {"4": "+10V5", "1": None, "3": None, "5": None, "6": "REF25", "2": "GND"}, "REF3425TIDBVR")
    s.c("100n", "+10V5", "GND")
    s.c("1u", "REF25", "GND")
    s.newline()

    s.note("THE HEAT LATCH, and the first transistor in the driver's 15 V.")
    s.ti(TMP302, {"5": "+3V3", "1": "TRIP0", "6": "TRIP1", "4": "GND", "3": "COOL_N", "2": "GND"}, "TMP302CDRLR")
    s.c("100n", "+3V3", "GND")
    s.r("10k", "TRIP0", "GND")  # both low: 90 C. Joined to 3.3 V by the empty places: + 5 and + 10
    s.r("10k", "TRIP1", "GND")
    s.r("0", "+3V3", "TRIP0", dnp=True)
    s.r("0", "+3V3", "TRIP1", dnp=True)
    s.ti(TLV803E_R, {"1": "COOL_N", "2": "GND", "3": "+3V3"}, "TLV803EA29RDBZR")
    s.c("100n", "+3V3", "GND")
    # The second sensor is glued to the transistor's own tab, not held by its clip: a transistor that does not touch the wall passes 150 C inside before the switch on this board has
    # felt it. 100 Ohm at most when cold, 1.3k at 95 C, over 4k at 105 C; its wire broken or never fitted is "hot" too. It stands at 0 V, not at the 3.3 V, so that a wire touching the
    # tab (the driver's plus) can only make dark: the one reads "hot", the other shorts the driver's output. The gate stands the 15 V of a failed driver then.
    s.bought("Device", "Thermistor_PTC", "PTC 90C on the transistor", {"1": "TAB_HOT", "2": "GND"}, "Connector_Wire:SolderWire-0.25sqmm_1x02_P4.2mm_D0.65mm_OD1.7mm", "TH", "PTCSL03T091DT1E",
             "Vishay", note="glued on by hand, sleeves on its leads; better, if it can be had: TDK B59100M1090A070, insulated, same curve")
    s.r("2.7k", "+3V3", "TAB_HOT")
    s.c("100n", "TAB_HOT", "GND")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "TAB_HOT", "2": "GND", "3": "COOL_N"}, "Package_TO_SOT_SMD:SOT-23", "Q", "BSS138LT1G", "onsemi", note="20 V at its gate")
    s.r("10k", "+3V3", "COOL_N")
    s.r("10k", "LED_LIMIT_CLEAR", "CLEAR_IN")
    s.c("100n", "CLEAR_IN", "GND")
    s.nmos("ON", "CLEAR_IN", "GND")
    s.gate("74LVC1G17", {"1": None, "2": "CLEAR_IN", "3": "GND", "4": "CLEAR", "5": "+3V3"}, "SN74LVC1G17DBVR")
    s.ti(LVC1G74, {"1": "CLEAR", "2": "+3V3", "7": "+3V3", "6": "COOL_N", "4": "GND", "5": "HOT_OK", "3": "HOT", "8": "+3V3"}, "SN74LVC1G74DCUR")
    s.c("100n", "+3V3", "GND")
    s.r("10k", "HOT_OK", "GND")
    s.says("HOT", "LED_LIMIT_HOT_N")
    s.r("100k", "HOT", "GND")
    # Ahead of both transistors a Schottky: a short in the cable to the main board would else empty the driver's own capacitors through them, some 40 A (SIMULATED; they
    # bear 27). It costs the driver 0.3 to 0.5 V of its 15. The other one keeps the driver's lead from swinging far under 0 V when a transistor opens.
    s.schottky("E15V_SW", "E15V_FWD")
    s.high_side("E15V_FWD", "E15V_COOL", "HOT_OK", "QCOOL")
    s.schottky("GND", "DRV_15V")
    s.newline()
    for net in ("E15V_SW", "E15V_LATCH", "+10V5", "+3V3", "COOL_N", "HOT_OK", "GND", "GND"):
        s.tp(net)
