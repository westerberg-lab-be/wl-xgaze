"""Sheet "plate": the lead to the eye cameras' plate (its signals only), the contact loop, and the slow flags.

**The plug** (the PI, 2026-12-27: two plugs, motors separate, both coded): a D-sub with 26 contacts in three rows, on the board. Both
triggers and exposures have a return each. The eye lamp's pair has three contacts a pole at one end of the plug, with empty contacts between
it and everything else (Task 23 leads it through the second limit); the loop's contact lies between two of 0 V.

    row 1    1 left trigger   2 return   3 right trigger   4 return   5 loop   6 loop's 0 V   7 -   8, 9 lamp +
    row 2    10, 11 left exposure and its ground   12, 13 right one's   14 setup's source   15, 16 -   17 lamp +   18 lamp -
    row 3    19 to 22 setup 0 to 3   23, 24 -   25, 26 lamp -

**The loop is coded ("coded", the PI, 2026-12-27, who sees its place in the lamps' guards as drawn, welfare items 2 and 4):** the lead's plug
holds 10k between its two contacts, not a wire. With the 10k here that makes 1.65 V, and two comparators, not a program, say OK between
1.40 and 1.90 V only. No plug gives 3.3 V, a foreign cable that grounds its pins 0 V. LOOP_SIG_OK goes to a flag and waits for
Task 23.

**Setup:** four contacts, fed from SETUP_SRC and pulled down here, so an unplugged lead reads 0 (Call 11).

**The flags** that need no speed come in through three shift registers: 24 bits, read every tick.
"""

from __future__ import annotations

from box_lib import HD26, SOT23, SOT235, BoxSheet

TITLE = "plate"
FILE = "plate.kicad_sch"

#: The 24 slow flags, first in the MCU's word last. "" is a spare, tied to 0 V.
FLAGS = (*(f"CAM{i}_FLT_N" for i in range(1, 9)),
         "IN24_FLT_N", "PG5_N", "PG15_N", "HANDSW_ON_N", "SETUP0", "SETUP1", "SETUP2", "SETUP3",
         "LOOP_SIG_OK", "LOOP_MOTOR_OK", "LAMP_B1_FLT_N", "LAMP_B2_FLT_N", "LED_LIMIT_HOLD_N", "MOTOR_POWER_ON", "", "")
FOR_TASK_23 = ("LOOP_MOTOR_OK", "LAMP_B1_FLT_N", "LAMP_B2_FLT_N", "LED_LIMIT_HOLD_N", "MOTOR_POWER_ON")


def build(s: BoxSheet) -> None:
    s.own(HD26, {"1": "EL_TRIG", "2": "GND", "3": "ER_TRIG", "4": "GND", "5": "LOOP_SIG_P", "6": "GND", "7": None, "8": "LED_A", "9": "LED_A",
                 "10": "EL_EXP_P", "11": "EL_CAMGND", "12": "ER_EXP_P", "13": "ER_CAMGND", "14": "SETUP_SRC", "15": None, "16": None,
                 "17": "LED_A", "18": "LED_K", "19": "SETUP0_P", "20": "SETUP1_P", "21": "SETUP2_P", "22": "SETUP3_P", "23": None,
                 "24": None, "25": "LED_K", "26": "LED_K", "SH": "CHASSIS"},
          "181-026-213R561", "NorComp", value="PLATE: SIGNALS")
    s.tp("LED_A")  # Task 23 leads the pair through the second limit's board
    s.tp("LED_K")
    s.r("470", "+3V3", "SETUP_SRC")
    for i in range(4):
        s.r("10k", f"SETUP{i}_P", f"SETUP{i}")
        s.r("100k", f"SETUP{i}", "GND")
        s.c("100n", f"SETUP{i}", "GND")
    s.esd("SETUP0_P", "SETUP1_P", "CHASSIS")
    s.esd("SETUP2_P", "SETUP3_P", "CHASSIS")
    s.esd("SETUP_SRC", "LOOP_SIG_P", "CHASSIS")
    s.newline()
    s.r("10k", "+3V3", "LOOP_SIG_P")
    s.r("100k", "LOOP_SIG_P", "LOOP_SIG")
    s.c("100n", "LOOP_SIG", "GND")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": "LOOP_SIG", "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.r("14k", "+3V3", "LOOP_HIGH")
    s.r("5.1k", "LOOP_HIGH", "LOOP_LOW")
    s.r("14k", "LOOP_LOW", "GND")
    for plus, minus in (("LOOP_HIGH", "LOOP_SIG"), ("LOOP_SIG", "LOOP_LOW")):
        s.bought("Comparator", "TLV7041DBV", "TLV7041", {"1": "LOOP_SIG_OK", "2": "GND", "3": plus, "4": minus, "5": "+3V3"},
                 SOT235, "U", "TLV7041DBVR", "Texas Instruments")
        s.c("100n", "+3V3", "GND")
    s.r("10k", "+3V3", "LOOP_SIG_OK")
    s.tp("LOOP_SIG_OK")
    s.newline()
    d = ("11", "12", "13", "14", "3", "4", "5", "6")  # D0 .. D7
    for k in range(3):
        eight = FLAGS[8 * k:8 * k + 8]
        serial_in = "GND" if k == 0 else f"FLAGS_CHAIN{k}"
        serial_out = "FLAGS_DATA" if k == 2 else f"FLAGS_CHAIN{k + 1}"
        s.bought("74xx", "74HC165", "SN74HC165",
                 {**{pin: (net or "GND") for pin, net in zip(d, eight)}, "1": "FLAGS_LOAD_N", "2": "FLAGS_CLK", "15": "GND",
                  "10": serial_in, "9": serial_out, "7": None, "8": "GND", "16": "+3V3"},
                 "Package_SO:TSSOP-16_4.4x5mm_P0.65mm", "U", "SN74HC165PWR", "Texas Instruments")
        s.c("100n", "+3V3", "GND")
    s.r("10k", "+3V3", "FLAGS_LOAD_N")
    s.r("10k", "FLAGS_CLK", "GND")
    for net in FOR_TASK_23:  # Task 23 drives these; until then each reads "off" or "fault"
        s.r("10k", net, "GND")
        s.tp(net)
