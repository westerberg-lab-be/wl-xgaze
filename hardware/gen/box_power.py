"""Sheet "power": the 24 V input, the two switching regulators, the 3.3 V, and the hand switch's branch.

The input, from the socket inward: fuse, surge clamp, common-mode choke, then an electronic fuse (TPS26631) with an outer
transistor that blocks a reversed supply. It is on between UVLO and OVP only. Dividers, 0.1 %, the chip's own references
over temperature (TI SLVSE94G p.8):

    on      (340k + 20k) / 20k  x 1.176 / 1.2   / 1.224 V  = 21.2 / 21.6 / 22.0 V rising
    off     the same            x 1.09  / 1.122 / 1.15  V  = 19.6 / 20.2 / 20.7 V falling
    too high (442k + 20k) / 20k x 1.176 / 1.2   / 1.224 V  = 27.2 / 27.7 / 28.3 V rising, back at 25.2 to 26.6 V

Current limit 18 / 4.02k = 4.48 A (+-7 %), twice that for 25 ms. The start: 20.8e3 x 24 V x 47 nF = 23 ms, so the
470 uF take 0.5 A.

**Welfare items 2 and 4:** `+24V_LM` is the supply of every lamp and of the motors, and it passes the hand switch on the
case. The 15 V for the eye lamp's driver is made from it, so the switch darkens that lamp too, with no program's help. The
switch stands ahead of the two ways off that each lamp has; it replaces neither.
"""

from __future__ import annotations

from box_lib import C0603, C0805, C1206, C1210, BULK, LMR36015S, M12L, SWITCH, WE_SL5, BoxSheet

TITLE = "power"
FILE = "power.kicad_sch"
SRP50 = "Inductor_SMD:L_Bourns_SRP5030T"
SRP60 = "Inductor_SMD:L_Bourns_SRP6060FA"


def header(s: BoxSheet, poles: int, value: str, nets: dict) -> str:
    fp = f"Connector_Phoenix_MC:PhoenixContact_MC_1,5_{poles}-G-3.81_1x{poles:02d}_P3.81mm_Horizontal"
    return s.bought("Connector_Generic", f"Conn_01x{poles:02d}", value, nets, fp, "J", {4: "1803293", 5: "1803303"}[poles],
                    "Phoenix Contact")


def buck(s: BoxSheet, vin: str, local: str, out: str, bottom: str, coil: tuple[str, str], cout: str, pg: str) -> None:
    """TI's Design 2 (SNVSBV9, Table 10-5): 1 MHz at every load, so no bursts at light load, and spread over +-4 % or so."""
    s.l("2.2u", vin, local, SRP50)  # its own input filter: 2.2 uH into 4.7 uF, 50 kHz, damped by the 470 uF behind it
    s.c24("4.7u 50V soft", local, "GND", C1206)
    s.c24("100n 50V soft", local, "GND", C0603)
    s.c24("100n 50V soft", local, "GND", C0603)
    s.flag(local)
    p = out.replace("+", "")
    s.own(LMR36015S, {"2": local, "10": local, "9": local, "5": f"{p}_VCC", "6": "GND", "1": "GND", "11": "GND",
                      "12": f"{p}_SW", "3": f"{p}_SW", "4": f"{p}_BOOT", "7": f"{p}_FB", "8": pg},
          "LMR36015SFBRNXR", "Texas Instruments")
    s.c("1u", f"{p}_VCC", "GND")
    s.c("100n", f"{p}_BOOT", f"{p}_SW")
    s.l(coil[0], f"{p}_SW", out, coil[1])
    s.r01("100k", out, f"{p}_FB")
    s.r01(bottom, f"{p}_FB", "GND")
    s.c("22p", out, f"{p}_FB")
    for _ in range(3):
        s.c(cout, out, "GND", C1210)
    s.r("10k", "+3V3", pg)
    s.flag(out)


def build(s: BoxSheet) -> None:
    s.note("24 V IN. Contacts 1 and 4 plus, 2 and 3 minus, FE to nothing (Call 28). A steady voltage outside about 20 to 28 V",
           "leaves everything behind +24V off; a reversed one too. Arithmetic: this module's text and docs/hardware/parts.md.")
    s.own(M12L, {"1": "24V_RAW", "4": "24V_RAW", "2": "0V_RAW", "3": "0V_RAW", "5": None, "SH": "CHASSIS"},
          "859-LP5-103R004", "NorComp", note="on the case; wires to the 5-pole header")
    header(s, 5, "24V IN", {"1": "24V_RAW", "2": "24V_RAW", "3": None, "4": "0V_RAW", "5": "0V_RAW"})
    s.bought("Device", "Fuse", "5A 125V", {"1": "24V_RAW", "2": "24V_F"}, "Fuse:Fuse_Littelfuse-NANO2-451_453", "F",
             "0453005.MR", "Littelfuse Inc.")
    s.tvs("D_TVS", "24V_F", "0V_RAW", "SMCJ28CA-E3/57T")
    s.own(WE_SL5, {"1": "24V_F", "4": "24V_IN", "2": "0V_RAW", "3": "GND"}, "744273501", "Wurth Elektronik")
    # Two in series: one that cracks into a short leaves the other. Nothing but the brick limits a soft short here.
    s.c24("1u 50V soft", "24V_IN", "24V_MID", C0805)
    s.c24("1u 50V soft", "24V_MID", "GND", C0805)
    s.bought("Transistor_FET", "Q_NMOS_SSSGD_AvalancheRated", "CSD19537Q3",
             {"1": "24V_IN", "2": "24V_IN", "3": "24V_IN", "4": "IN_BGATE", "5": "24V_FET"},
             "Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET", "Q", "CSD19537Q3", "Texas Instruments")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "IN_DRV", "2": "24V_IN", "3": "IN_BGATE"},
             "Package_TO_SOT_SMD:SOT-23", "Q", "BSS138", "onsemi")
    s.bought("Power_Management", "TPS26630RGE", "TPS26631RGE",
             {"1": "24V_FET", "2": "24V_FET", "3": "IN_BGATE", "4": "IN_DRV", "5": "24V_IN", "6": "IN_UVLO", "7": "IN_OVP",
              "8": "GND", "9": "IN_DVDT", "10": "IN_ILIM", "11": "GND", "12": None, "13": "IMON24", "14": "IN24_FLT_N",
              "15": "IN_PGTH", "16": None, "17": "+24V", "18": "+24V", **{str(n): None for n in range(19, 25)}, "25": "GND"},
             "Package_DFN_QFN:Texas_RGE0024H_VQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias", "U", "TPS26631RGER",
             "Texas Instruments", note="MODE at 0 V: tries again by itself; SHDN open: on")
    for net in ("24V_IN", "24V_FET"):
        s.flag(net)
    s.r01("340k", "24V_IN", "IN_UVLO")
    s.r01("20k", "IN_UVLO", "GND")
    s.r01("442k", "24V_IN", "IN_OVP")
    s.r01("20k", "IN_OVP", "GND")
    s.r("4.02k", "IN_ILIM", "GND")
    s.c("47n", "IN_DVDT", "GND")
    s.r("499k", "+24V", "IN_PGTH")
    s.r("56k", "IN_PGTH", "GND")
    s.r("12.1k", "IMON24", "GND")  # 27.9 uA/A: 1.0 V at 3 A, 3.0 V at the 9 A the chip lets through for 25 ms
    s.r("10k", "+3V3", "IN24_FLT_N")
    s.bought("Device", "C_Polarized", BULK[0], {"1": "+24V", "2": "GND"}, BULK[1], "C", BULK[2], BULK[3])
    s.c24("4.7u 50V soft", "+24V", "GND", C1206)
    s.newline()

    s.note("THE HAND SWITCH (welfare items 2 and 4): the lamps' and the motors' 24 V passes it. Its second contact tells the MCU:",
           "closed = on, so a broken wire reads off. V24_LM_SENSE sees the branch itself: 24 V there while the contact says off",
           "is a welded switch. Neither can feed power back: 150k and 10k.")
    header(s, 4, "HAND SWITCH", {"1": "+24V", "2": "+24V_LM", "3": "HANDSW_ON_N", "4": "GND"})
    s.own(SWITCH, {"1": "+24V", "2": "+24V_LM", "3": "HANDSW_ON_N", "4": "GND"}, "S6A", "NKK Switches",
          note="NOT FINAL; on the case, by wires")
    s.r("10k", "+3V3", "HANDSW_ON_N")
    s.r("150k", "+24V_LM", "V24_LM_SENSE")
    s.r("10k", "V24_LM_SENSE", "GND")
    s.c("100n", "V24_LM_SENSE", "GND")
    s.r("10k", "+24V_LM", "GND")  # empties the branch once the switch is off
    s.flag("+24V_LM")
    s.newline()

    buck(s, "+24V", "24V_B5", "+5V", "24.9k", ("10u", SRP50), "22u 10V", "PG5_N")  # 5.02 V
    s.newline()
    buck(s, "+24V_LM", "24V_B15", "+15V", "7.15k", ("22u", SRP60), "22u 25V", "PG15_N")  # 14.99 V, behind the hand switch
    s.newline()
    # 3.3 V: linear, 6.5 uV rms, 250 mA: the core, the receivers' pull-ups and the ADC's reference are quiet.
    s.bought("Regulator_Linear", "LP5907MFX-3.3", "LP5907MFX-3.3", {"1": "+5V", "2": "GND", "3": "+5V", "4": None, "5": "+3V3"},
             "Package_TO_SOT_SMD:SOT-23-5", "U", "LP5907MFX-3.3/NOPB", "Texas Instruments")
    s.c("1u", "+5V", "GND")
    s.c("10u", "+3V3", "GND", C0805)
    s.note("The box's 0 V meets the case here and nowhere else (the design of 2026-12-19, 5.2).")
    s.part("Device", "NetTie_2", "0V TO CASE", {"1": "GND", "2": "CHASSIS"}, "NetTie:NetTie-2_SMD_Pad2.0mm", "NT")
    s.part("Mechanical", "MountingHole_Pad", "CASE STUD", {"1": "CHASSIS"}, "MountingHole:MountingHole_3.2mm_M3_Pad_Via", "H")
    s.flag("CHASSIS")
    s.flag("GND")
    for net in ("+24V", "+24V_LM", "+15V", "+5V", "+3V3", "GND"):
        s.tp(net)
