"""Sheet "motors": WELFARE ITEM 4. The relay, three controllers in the box, and the motors' plug.

**The motors have no power unless all of this holds:** the hand switch is on; the relay's pin is driven; its guard has edges on ALIVE_M; the
reset sheet says the MCU and its supplies are well; the plate's signal plug AND the motors' plug each show their own 10k. A missing or a
wrong resistor, a broken wire, a short, or a foreign cable opens the relay, with no program in it.

Behind the relay stands an electronic switch with the same command and a limit of 1.4 A: if the relay's contact ever welds, the motors are still dead.
MOTOR_POWER_ON tells the program what is behind the contact, whatever it asked for.

**The controllers** (Pololu Tic T500, soldered on their own pins, two screws each) stop at their end switches by themselves: normally closed contacts to 0 V, so a
broken wire reads "at the end". One serial line for all three, 5 V, and quiet while they have no power; their answers pass an AND gate. Their ERR lines are joined: an
error of one stops all.

**The plug** (the PI: 25 contacts, coded):

    row 1   1 to 4 motor 1 (A1 A2 B1 B2)   5, 6 motor 2 (A1 A2)   7 brake 1   8 brakes' 0 V   9, 10, 11 switches 1F 1R 2F   12 0 V   13 the loop's 0 V
    row 2   14, 15 motor 2 (B1 B2)   16 to 19 motor 3   20 brake 2   21 switches' 0 V   22, 23, 24 switches 2R 3F 3R   25 loop

In a D-sub contact n touches n-1 and n+1, and n+13 and n+12. So between the motors' wires and the switches stand the brakes and two contacts of 0 V, and the
loop's contact touches 0 V and one switch only. The brakes' contacts are empty until a slide needs them (two resistors, not fitted).
"""

from __future__ import annotations

from box_lib import C1206, DB25, R0603, SOT23, TIC, BoxSheet
from box_plate import coded_loop

TITLE = "motors"
FILE = "motors.kicad_sch"

#: contact of the plug: net
PLUG = {1: "M1_A1", 2: "M1_A2", 3: "M1_B1", 4: "M1_B2", 5: "M2_A1", 6: "M2_A2", 7: "BRAKE1", 8: "GND", 9: "SW1F_P", 10: "SW1R_P", 11: "SW2F_P", 12: "GND", 13: "GND",
        14: "M2_B1", 15: "M2_B2", 16: "M3_A1", 17: "M3_A2", 18: "M3_B1", 19: "M3_B2", 20: "BRAKE2", 21: "GND", 22: "SW2R_P", 23: "SW3F_P", 24: "SW3R_P", 25: "LOOP_MOTOR_P"}


def controller(s: BoxSheet, i: int) -> None:
    five = f"M{i}_5V"
    s.own(TIC, {"1": "MOTOR_ERR", "2": None, "3": f"M{i}_SWF", "4": f"M{i}_SWR", "5": "GND", "6": f"M{i}_TX", "7": f"M{i}_RX", "8": None, "9": five, "10": "GND",
                "11": "MOTOR_M24V", "12": "GND", "13": f"M{i}_A2", "14": f"M{i}_A1", "15": f"M{i}_B1", "16": f"M{i}_B2"}, "3135", "Pololu Corporation")
    s.tvs("D_Zener", five, "GND", "SMAJ5.0A-E3/61")  # its own 5 V are gone without the motors' power; what a wire of the plate's plug brings then ends here
    s.r("1k", "MOTOR_LINE", f"M{i}_RX")
    s.r("100k", f"M{i}_TX", "GND")
    for way in "FR":  # 24 V on the wire: 4.7k let 4 mA into the clamp
        s.r("4.7k", f"SW{i}{way}_P", f"M{i}_SW{way}")
        s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": f"M{i}_SW{way}", "2": five}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.esd(f"SW{i}F_P", f"SW{i}R_P", "CHASSIS")


def build(s: BoxSheet) -> None:
    s.note("WELFARE ITEM 4: THE MOTORS' POWER. Hand switch, relay, electronic switch; the guard asks for edges, the reset's yes and both plugs' own resistors.")
    s.and3("GUARDS_OK_B", "LOOP_SIG_OK", "LOOP_MOTOR_OK", "CLR_M")
    s.guard("ALIVE_M", "CLR_M", "GUARD_M")
    s.and2("MOTOR_RELAY", "GUARD_M", "MOTOR_ON")
    s.r("8.2k", "MOTOR_ON", "GND")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "MOTOR_ON", "2": "GND", "3": "RELAY_COIL"}, SOT23, "Q", "BSS138", "onsemi")
    s.bought("Relay", "G5LE-1", "G5LE-14 DC24", {"1": "+24V_LM", "3": "MOTOR_24V", "4": None, "2": "+24V_LM", "5": "RELAY_COIL"},
             "Relay_THT:Relay_SPDT_Omron-G5LE-1", "K", "G5LE-14 DC24", "Omron")
    s.bought("Diode", "1N4148W", "1N4148W", {"1": "+24V_LM", "2": "RELAY_COIL"}, "Diode_SMD:D_SOD-123", "D", "1N4148W-7-F", "Diodes Incorporated")
    s.flag("MOTOR_24V")
    s.r("100k", "MOTOR_24V", "MOTOR_SENSE")
    s.r("15k", "MOTOR_SENSE", "GND")
    s.gate("74LVC1G17", {"1": None, "2": "MOTOR_SENSE", "3": "GND", "4": "MOTOR_POWER_ON", "5": "+3V3"}, "SN74LVC1G17DBVR")
    s.switch("MOTOR_24V", "MOTOR_ON", "MOTOR_M24V", "MOTOR_FLT_N", "1.43k", latch="100n", lifted=True)
    for _ in range(2):
        s.c24("4.7u 50V soft", "MOTOR_24V", "GND", C1206)  # 3.2 uF is left: less swings over 42 V when the relay closes, or a short ends
    s.tvs("D_Zener", "MOTOR_M24V", "GND", "SMAJ26A-E3/61")
    s.r("4.7k", "MOTOR_M24V", "GND", "Resistor_SMD:R_1206_3216Metric")  # empties the controllers' capacitors
    s.newline()
    s.and2_5v("MOTOR_TX", "MOTOR_POWER_ON", "MOTOR_LINE")
    s.and3("M1_TX", "M2_TX", "M3_TX", "MOTOR_RX")
    for i in (1, 2, 3):
        controller(s, i)
    s.newline()
    s.own(DB25, {**{str(n): net for n, net in PLUG.items()}, "SH": "CHASSIS"}, "182-025-213R561", "NorComp", value="PLATE: MOTORS")
    for n in (1, 2):
        s.r("0", "MOTOR_M24V", f"BRAKE{n}", R0603, dnp=True)
        s.tvs("D_Zener", f"BRAKE{n}", "GND", "SMAJ26A-E3/61")
    coded_loop(s, "LOOP_MOTOR")
    s.esd("LOOP_MOTOR_P", "LOOP_MOTOR_P", "CHASSIS")
