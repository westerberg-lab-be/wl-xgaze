"""Sheet "plate": the lead to the eye cameras' plate (its signals only), the contact loop, and the slow flags.

**The plug** (the PI, 2026-12-27: two plugs, motors separate, both coded): a D-sub with 26 contacts in three rows, on the board. Both
exposures have a return each, the triggers one each beside them, the loop's contact lies between those two. The eye lamp's pair has two contacts a pole (3 A each). It comes
through the second limit's board. **Its minus lies away from the shell and from every 0 V** (since 28 December): a bridge there would lead the lamp's current past the driver's own
measurement. Around it are only the pair's plus, empty contacts and the LED's number with its own 0 V, which is open while the lamp is lit.

    row 1    1 left trigger   2 its 0 V   3 loop   4 0 V   5 right trigger   6 -   7 -   8, 9 lamp +
    row 2    10, 11 left exposure and its ground   12, 13 right one's   14 setup's source   15 the LED's number   16, 17 lamp -   18 -
    row 3    19 to 22 setup 0 to 3   23 -   24 the number's 0 V   25 -   26 -

**The loop is coded ("coded", the PI, 2026-12-27, who sees its place in the lamps' guards as drawn, welfare items 2 and 4):** the lead's plug
holds 10k between its two contacts, not a wire. With the 10k here that makes 1.65 V, and two comparators, not a program, say OK between
1.40 and 1.90 V only. No plug gives 3.3 V, a foreign cable that grounds its pins 0 V. Without it the eye lamp's two guards and the motors' guard are off
(sheets lamps, motors). The motors' plug has the same circuit; it holds off the motors only, as that plug may be out while recording.

**Setup:** four contacts, fed from SETUP_SRC and pulled down here, so an unplugged lead reads 0 (Call 11).

**The flags** that need no speed come in through five shift registers: 40 bits, read every tick.
"""

from __future__ import annotations

from box_cameras import line
from box_lib import HD26, SOT23, BoxSheet

TITLE = "plate"
FILE = "plate.kicad_sch"

#: The 40 slow flags, first in the MCU's word last. "" is a spare, tied to 0 V.
FLAGS = (*(f"CAM{i}_FLT_N" for i in range(1, 9)),
         "IN24_FLT_N", "PG5_N", "PG15_N", "HANDSW_ON_N", "SETUP0", "SETUP1", "SETUP2", "SETUP3",
         "LOOP_SIG_OK", "LOOP_MOTOR_OK", "LAMP_B1_FLT_N", "LAMP_B2_FLT_N", "LED_LIMIT_HOLD_N", "MOTOR_POWER_ON", "MOTOR_FLT_N", "E15_FLT_N",
         "LAMP_B1_ON", "LAMP_B2_ON", "LAMP_B1_SW_FLT_N", "LAMP_B2_SW_FLT_N", "LED_LIMIT_HOT_N", "LED_LIMIT_OVER_N", "E15V_SEEN", "B15_FLT_N",
         "B5_FLT_N", "ISO_L_LOST", "ISO_R_LOST", "LED_OK", "", "", "", "")
CHIPS = len(FLAGS) // 8


def coded_loop(s: BoxSheet, name: str) -> None:
    """`name`_OK is high only while the plug's own 10k stands between `name`_P and 0 V. The window's chain is each loop's own."""
    s.r("10k", "+3V3", f"{name}_P")
    s.r("100k", f"{name}_P", name)
    s.c("100n", name, "GND")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": name, "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.r("14k", "+3V3", f"{name}_HIGH")
    s.r("5.1k", f"{name}_HIGH", f"{name}_LOW")
    s.r("14k", f"{name}_LOW", "GND")
    s.compare(f"{name}_HIGH", name, f"{name}_OK")
    s.compare(name, f"{name}_LOW", f"{name}_OK")
    s.r("10k", "+3V3", f"{name}_OK")
    s.tp(f"{name}_OK")


def build(s: BoxSheet) -> None:
    s.own(HD26, {"1": "EL_TRIG", "2": "GND", "3": "LOOP_SIG_P", "4": "GND", "5": "ER_TRIG", "6": None, "7": None, "8": "LED_A", "9": "LED_A",
                 "10": "EL_EXP_P", "11": "EL_CAMGND", "12": "ER_EXP_P", "13": "ER_CAMGND", "14": "SETUP_SRC", "15": "LED_ID_P", "16": "LED_K",
                 "17": "LED_K", "18": None, "19": "SETUP0_P", "20": "SETUP1_P", "21": "SETUP2_P", "22": "SETUP3_P", "23": None,
                 "24": "LED_ID_GND", "25": None, "26": None, "SH": "CHASSIS"},
          "181-026-213R561", "NorComp", value="PLATE: SIGNALS")
    s.r("470", "+3V3", "SETUP_SRC")
    for i in range(4):
        s.r("10k", f"SETUP{i}_P", f"SETUP{i}")
        s.r("100k", f"SETUP{i}", "GND")
        s.c("100n", f"SETUP{i}", "GND")
    s.esd("SETUP0_P", "SETUP1_P", "CHASSIS")
    s.esd("SETUP2_P", "SETUP3_P", "CHASSIS")
    s.esd("SETUP_SRC", "LOOP_SIG_P", "CHASSIS")
    s.newline()
    coded_loop(s, "LOOP_SIG")
    s.newline()
    # WELFARE item 2: the number in the memory chip of the LED's own plug, one wire, probably 1-Wire (UNPROVEN until real LEDs are read).
    # No number, or another one than at sealing: the program keeps the lamp dark. The limit's board checks the LED by itself (LED_OK).
    line(s, "LED_ID", "LED_ID_P", "150")
    s.r("2.2k", "+3V3", "LED_ID_P_C")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": "LED_ID", "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.esd("LED_ID_P", "LED_ID_GND", "CHASSIS")
    # The chip's 0 V may be the LED's minus, inside the LED's plug (UNVERIFIED). Joined to ours, it would lead the lamp's current past the driver's own
    # measurement. So it is joined only while the driver has no supply: from about 3 V on, less than the LED needs, it is open.
    s.r("10k", "E15V_SW", "LED_ID_OFF")
    s.r("10k", "LED_ID_OFF", "GND")
    s.r("10k", "+3V3", "LED_ID_JOIN")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "LED_ID_OFF", "2": "GND", "3": "LED_ID_JOIN"}, SOT23, "Q", "BSS138", "onsemi")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "LED_ID_JOIN", "2": "GND", "3": "LED_ID_GND"}, SOT23, "Q", "BSS138", "onsemi")
    s.r("0", "LED_ID_GND", "GND", dnp=True)  # only once an ohmmeter has shown that the two are apart in the LED; then it can be read while lit
    s.newline()
    d = ("11", "12", "13", "14", "3", "4", "5", "6")  # D0 .. D7
    for k in range(CHIPS):
        eight = FLAGS[8 * k:8 * k + 8]
        serial_in = "GND" if k == 0 else f"FLAGS_CHAIN{k}"
        serial_out = "FLAGS_DATA" if k == CHIPS - 1 else f"FLAGS_CHAIN{k + 1}"
        s.bought("74xx", "74HC165", "SN74HC165",
                 {**{pin: (net or "GND") for pin, net in zip(d, eight)}, "1": "FLAGS_LOAD_N", "2": "FLAGS_CLK", "15": "GND",
                  "10": serial_in, "9": serial_out, "7": None, "8": "GND", "16": "+3V3"},
                 "Package_SO:TSSOP-16_4.4x5mm_P0.65mm", "U", "SN74HC165PWR", "Texas Instruments")
        s.c("100n", "+3V3", "GND")
    s.r("10k", "+3V3", "FLAGS_LOAD_N")
    s.r("10k", "FLAGS_CLK", "GND")
