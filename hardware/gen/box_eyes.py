"""Sheet "eyes": the two eye cameras' triggers out and exposures in. No supply and no barcode goes to them (C 4): their data card
powers them.

**Trigger:** both from one SN74LVC2T45, so that the two leave together; 32 mA each, and through 150 Ohm at least 14 mA are there at the
2.2 V that Line 1 calls high (it wants 5 and limits itself below 15). Each has its own return wire. Line 1 is isolated in the camera.

**Exposure:** Line 2 set as an inverted output, an open collector to the CAMERA'S ground. So each has a small supply of its own
(SN6505B, 1:1.3 transformer, 5 V regulator) and an isolator, and the camera's ground meets nothing of the box's, nor the
other eye's. 1.2k pulls the line up: 4.1 mA, under the 5 mA that keep the camera's output below 0.8 V. Exposing is low at the camera
and high at the MCU (EXP_L, EXP_R), and a cut wire, a camera without power or a dead isolated supply reads "not
exposing". 24 V on the line: a clamp holds 7.4 V until the resettable fuse trips, and 1k across the isolated 5 V takes the
4 mA that come through, so that the isolator never sees 6 V. The second channel tells the last one: its input is at the camera's ground, so it is low while the isolated
supply works, and the isolator makes it high when that is lost.

**The converters' frequency** is 363 to 517 kHz and spread by the chip itself; the regulator behind takes the ripple.
"""

from __future__ import annotations

from box_lib import C0603, C0805, ISO7720DW, LVC2G14, SOT23, SOT236, WE_PPTI, BoxSheet
from box_cameras import line

TITLE = "eyes"
FILE = "eyes.kicad_sch"


def exposure(s: BoxSheet, e: str) -> None:
    g, v = f"E{e}_CAMGND", f"E{e}_ISO5V"
    s.bought("Power_Management", "SN6505BDBV", "SN6505B",
             {"1": f"E{e}_D1", "2": "+5V", "3": f"E{e}_D2", "4": "GND", "5": "+5V", "6": "GND"}, SOT236, "U", "SN6505BDBVR",
             "Texas Instruments", note="CLK at 0 V: its own clock, spread")
    s.c("10u", "+5V", "GND", C0805)
    s.c("100n", "+5V", "GND")
    s.own(WE_PPTI, {"1": f"E{e}_D2", "2": "+5V", "3": f"E{e}_D1", "6": f"E{e}_S1", "5": g, "4": f"E{e}_S2"}, "760390014",
          "Wurth Elektronik")
    for half in (f"E{e}_S1", f"E{e}_S2"):  # both diodes of a package side by side would be 0.2 A; one a winding is enough
        s.bought("Device", "D_Schottky", "MBR0520", {"1": f"E{e}_RECT", "2": half}, "Diode_SMD:D_SOD-123", "D", "MBR0520LT1G",
                 "onsemi")
    s.c("10u", f"E{e}_RECT", g, C0805)
    s.c("100n", f"E{e}_RECT", g)
    s.flag(f"E{e}_RECT")
    s.flag(g)
    s.bought("Regulator_Linear", "LP2985-5.0", "LP2985-50", {"1": f"E{e}_RECT", "2": g, "3": f"E{e}_RECT", "4": f"E{e}_BYP", "5": v},
             "Package_TO_SOT_SMD:SOT-23-5", "U", "LP2985-50DBVR", "Texas Instruments")
    s.c("100n", f"E{e}_BYP", g)
    s.c("10u", v, g, C0805)
    s.r("1.2k", v, f"E{e}_EXP")
    s.r("1k", v, g)
    s.tvs("D_Zener", f"E{e}_EXP", g, "SMAJ6.0A-E3/61")
    s.r("1k", f"E{e}_EXP", f"E{e}_EXP_I")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": g, "3": f"E{e}_EXP_I", "2": v}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.own(ISO7720DW, {"3": v, "4": f"E{e}_EXP_I", "5": g, "1": g, "7": g, "2": None, "6": None, "8": None,
                      "14": "+3V3", "13": f"EXP_{e}_N", "12": f"ISO_{e}_LOST", "16": "GND", "9": "GND", "10": None, "11": None,
                      "15": None}, "ISO7720DWR", "Texas Instruments")
    s.c("100n", v, g)
    s.c("100n", "+3V3", "GND")
    s.fuse(f"E{e}_EXP", f"E{e}_EXP_P")
    s.esd(f"E{e}_EXP_P", g, "CHASSIS")
    s.newline()


def build(s: BoxSheet) -> None:
    s.bought("Logic_LevelTranslator", "SN74LVC2T45DCUR", "SN74LVC2T45",
             {"1": "+3V3", "2": "TRIG_EL", "3": "TRIG_ER", "4": "GND", "5": "+3V3", "6": "TRIG_ER_5V", "7": "TRIG_EL_5V", "8": "+5V"},
             "Package_SO:VSSOP-8_2.3x2mm_P0.5mm", "U", "SN74LVC2T45DCUR", "Texas Instruments", note="both eyes in one part")
    s.c("100n", "+3V3", "GND")
    s.c("100n", "+5V", "GND")
    s.c("1u", "+5V", "GND")
    for e in "LR":
        s.r("10k", f"TRIG_E{e}", "GND")
        line(s, f"TRIG_E{e}_5V", f"E{e}_TRIG", "150")
    s.esd("EL_TRIG", "ER_TRIG", "CHASSIS")
    s.newline()
    for e in "LR":
        exposure(s, e)
    # Low while a camera exposes, at the isolator; the MCU and the raw jumper get it high = exposing.
    s.dual(LVC2G14, {"1": "EXP_L_N", "6": "EXP_L", "3": "EXP_R_N", "4": "EXP_R", "2": "GND", "5": "+3V3"}, "SN74LVC2G14DBVR")
    s.r("33", "EXP_L", "EXP_L_RAW")
