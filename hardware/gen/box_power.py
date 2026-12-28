"""Sheet "power": the 24 V input, the two switching regulators, the 3.3 V, and the hand switch's branch.

The input, from the socket inward: fuse, surge clamp, common-mode choke, then an electronic fuse (TPS26631) with an outer
transistor that blocks a reversed supply. It is on between UVLO and OVP only. Dividers, 0.1 %, the chip's own references
over temperature (TI SLVSE94G p.8):

    on      (340k + 20k) / 20k  x 1.176 / 1.2   / 1.224 V  = 21.2 / 21.6 / 22.0 V rising
    off     the same            x 1.09  / 1.122 / 1.15  V  = 19.6 / 20.2 / 20.7 V falling
    too high (427k + 20k) / 20k x 1.176 / 1.2   / 1.224 V  = 26.3 / 26.8 / 27.4 V rising, back at 24.4 to 25.7 V

Current limit 18 / 3k = 6.0 A (+-7 %), under a 160 W brick's own 7.0 A, twice that for 25 ms. The start: 20.8e3 x 24 V x 47 nF = 23 ms, so the
500 uF take 0.5 A.

**A part that half shorts** heats without blowing a fuse. Across the 24 V, before the limit and behind it, every capacitor and clamp is two in
series, and each converter, camera, lamp and the motors have a limit of their own (docs/hardware/parts.md, section 1).

**Welfare items 2 and 4:** `+24V_LM` is the supply of every lamp and of the motors, and it passes the hand switch on the
case. The 15 V for the eye lamp's driver is made from it, so the switch darkens that lamp too, with no program's help. The
switch stands ahead of the two ways off that each lamp has; it replaces neither.

**Never more than 30 V at a camera's plug** (Basler's page, read 2026-12-27). With the resistors' 0.1 % and 25 ppm/K and the pin's 150 nA the
cut-off is at 27.6 V at most; until the chip has opened, 12.8 A for 14 us lift the 500 uF by at most 1.0 V. A test adds it up.
"""

from __future__ import annotations

from box_lib import C0603, C0805, C1206, C1210, BULK, R2512, SOT23, LMR36015S, M12L, SWITCH, CHOKE, TN1215, BoxSheet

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
    s.l("2.2u", vin, local, SRP50)  # its own input filter: 2.2 uH into 6 uF, 44 kHz, damped by the 500 uF behind it
    for _ in range(3):  # TI asks for 4.7 uF that are left at 24 V: a pair keeps 1.57
        s.c24("4.7u 50V soft", local, "GND", C1206)
    for _ in range(2):  # and for 0.22 at each side: a pair keeps 0.33
        s.c24("1u 50V soft", local, "GND", C0805)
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


def watch(s: BoxSheet, rail: str, branch: str, top: str, gate: str, base: str, clamp: str) -> None:
    """WELFARE ITEMS 2 AND 4. A rail that rises (a broken divider, a converter's transistor shorted) shorts the converter's own supply and stays dark.

    TL431LI, 0.5 %, sees the rail through a divider of its own, a transistor lights the thyristor across `branch`, ahead of the converter; the switch
    before that limits, gives up after 15 ms and stays off until its input has been low. Nothing here can raise a rail: each part that fails either
    does nothing, or leaves the box dark. The clamp takes what the converter's capacitors still bring."""
    name = rail.replace("+", "")
    s.r01(top, rail, f"{name}_OV")
    s.r01("10k", f"{name}_OV", "GND")
    s.c("1n C0G", f"{name}_OV", "GND")
    s.bought("Reference_Voltage", "TL431DBZ", "TL431LIB", {"1": f"{name}_OV_K", "2": f"{name}_OV", "3": "GND"}, SOT23, "U", "TL431LIBIDBZR", "Texas Instruments")
    s.r("470", rail, f"{name}_OV_B")
    s.r(base, f"{name}_OV_B", f"{name}_OV_K")
    s.bought("Transistor_BJT", "Q_PNP_BEC", "MMBT3906", {"1": f"{name}_OV_B", "2": rail, "3": f"{name}_OV_C"}, SOT23, "Q", "MMBT3906LT1G", "onsemi")
    s.r(gate, f"{name}_OV_C", f"{name}_OV_G")
    s.r("1k", f"{name}_OV_G", "GND")
    s.c("10n C0G", f"{name}_OV_G", "GND")
    s.own(TN1215, {"2": branch, "3": f"{name}_OV_G", "1": "GND"}, "TN1215-600B-TR", "STMicroelectronics")
    s.tvs("D_Zener", rail, "GND", clamp)


def build(s: BoxSheet) -> None:
    s.note("24 V IN. Contacts 1 and 4 plus, 2 and 3 minus, FE to nothing (Call 28). A steady voltage outside about 20 to 28 V",
           "leaves everything behind +24V off; a reversed one too. Arithmetic: this module's text and docs/hardware/parts.md.")
    s.own(M12L, {"1": "24V_RAW", "4": "24V_RAW", "2": "0V_RAW", "3": "0V_RAW", "5": None, "SH": "CHASSIS"},
          "859-LP5-103R004", "NorComp", note="on the case; wires to the 5-pole header")
    header(s, 5, "24V IN", {"1": "24V_RAW", "2": "24V_RAW", "3": None, "4": "0V_RAW", "5": "0V_RAW"})
    s.bought("Device", "Fuse", "7A 125V", {"1": "24V_RAW", "2": "24V_F"}, "Fuse:Fuse_Littelfuse-NANO2-451_453", "F",
             "0453007.MR", "Littelfuse Inc.")
    s.own(CHOKE, {"1": "24V_F", "4": "24V_IN", "2": "0V_RAW", "3": "GND"}, "ACM12V-701-2PL-TL00", "TDK Corporation")
    # Nothing but the brick limits a soft short here. So everything across the 24 V is two in series, each good for the whole of it.
    mid = s.middle("24V_IN")
    s.tvs("D_TVS", "24V_IN", mid, "5.0SMDJ24CA")  # each stands 24 V alone, so one may fail; together they begin at 53.4 V, and the chip stands 67
    s.tvs("D_TVS", mid, "GND", "5.0SMDJ24CA")
    s.c24("1u 50V soft", "24V_IN", "GND", C0805)
    # Since the clamps begin late, this keeps the lead's swing off the chip when it opens on a dead short.
    s.damper("24V_IN", "24V_DAMP", "1", 4)
    s.bought("Transistor_FET", "Q_NMOS_SSSGD_AvalancheRated", "CSD19537Q3",
             {"1": "24V_IN", "2": "24V_IN", "3": "24V_IN", "4": "IN_BGATE", "5": "24V_FET"},
             "Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET", "Q", "CSD19537Q3", "Texas Instruments")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "IN_DRV", "2": "24V_IN", "3": "IN_BGATE"},
             "Package_TO_SOT_SMD:SOT-23", "Q", "BSS138", "onsemi")
    s.bought("Power_Management", "TPS26630RGE", "TPS26631RGE",
             {"1": "24V_FET", "2": "24V_FET", "3": "IN_BGATE", "4": "IN_DRV", "5": "24V_IN", "6": "IN_UVLO", "7": "IN_OVP",
              "8": "GND", "9": "IN_DVDT", "10": "IN_ILIM", "11": "GND", "12": "IN_SHDN_N", "13": "IMON24", "14": "IN24_FLT_N",
              "15": "IN_PGTH", "16": None, "17": "+24V", "18": "+24V", **{str(n): None for n in range(19, 25)}, "25": "GND"},
             "Package_DFN_QFN:Texas_RGE0024H_VQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias", "U", "TPS26631RGER",
             "Texas Instruments", note="MODE at 0 V: tries again by itself; SHDN open: on")
    s.c24("1u 50V soft", "+24V", "GND", C0805)  # at its OUT; the bulk stands further off
    # The program's cut of the input, NOT FITTED: the reviewer decides (docs/hardware/parts.md, section 1). Without it the pin is open, and the box is on.
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": "IN_CUT", "2": "GND", "3": "IN_SHDN_N"}, "Package_TO_SOT_SMD:SOT-23", "Q", "BSS138", "onsemi",
             dnp=True)
    for net in ("24V_IN", "24V_FET"):
        s.flag(net)
    s.r01("340k", "24V_IN", "IN_UVLO")
    s.r01("20k", "IN_UVLO", "GND")
    s.r01("427k", "24V_IN", "IN_OVP")  # a behavior camera must never get more than 30 V
    s.r01("20k", "IN_OVP", "GND")
    s.r("3k", "IN_ILIM", "GND")
    s.c("47n", "IN_DVDT", "GND")
    s.r("499k", "+24V", "IN_PGTH")
    s.r("56k", "IN_PGTH", "GND")
    s.r("8.2k", "IMON24", "GND")  # 27.9 uA/A: 1.1 V at 5 A, 2.9 V at the 12.8 A the chip lets through for 25 ms
    s.r("10k", "+3V3", "IN24_FLT_N")
    mid = s.middle("+24V")
    for a, b in (("+24V", mid), (mid, "GND")):  # 500 uF; the resistors share the voltage out
        s.bought("Device", "C_Polarized", BULK[0], {"1": a, "2": b}, BULK[1], "C", BULK[2], BULK[3])
        s.r("22k", a, b)
    s.c24("4.7u 50V soft", "+24V", "GND", C1206)
    s.newline()

    s.note("THE HAND SWITCH (welfare items 2 and 4): the lamps' and the motors' 24 V passes it. Its second contact tells the MCU:",
           "closed = on, so a broken wire reads off. V24_LM_SENSE sees the branch itself: 24 V there while the contact says off",
           "is a welded switch. Neither can feed power back: a pin of 3.3 V pushes 0.3 mA through 10k into a branch that 10k empties.")
    # in this order a strand between two neighbors never puts 24 V on the MCU's line; between 1 and 2 it is a bridged switch, which the program has to refuse
    header(s, 4, "HAND SWITCH", {"1": "24V_HS", "2": "+24V_LM", "3": "GND", "4": "HANDSW_P"})
    # A pinched wire empties 400 uF through the wire's own inductance, and that would end at -3 V; the electronic fuse's output bears -0.3. These 22 mOhm
    # stand between, so it stays above 0. They cost the lamps 75 mV.
    s.bought("Device", "R", "22m", {"1": "+24V", "2": "24V_HS"}, R2512, "R", "WSL2512R0220FEA", "Vishay Dale", tol="1%")
    s.flag("24V_HS")
    s.own(SWITCH, {"1": "24V_HS", "2": "+24V_LM", "3": "HANDSW_P", "4": "GND"}, "S6A", "NKK Switches",
          note="NOT FINAL; on the case, by wires")
    s.r("10k", "+3V3", "HANDSW_P")
    s.from_afar("HANDSW_P", "HANDSW_ON_N")
    # Low in ohms: the ADC's input may draw through as little as 100k, and behind 150k and 10k that read up to 8.6 % too little. Now 1 %. Full scale 33.3 V.
    s.r01("10k", "+24V_LM", "V24_LM_SENSE")
    s.r01("1.1k", "V24_LM_SENSE", "GND")
    s.c("100n", "V24_LM_SENSE", "GND")
    s.r("10k", "+24V_LM", "GND")  # empties the branch once the switch is off
    # The wires to the hand switch and back: closing it, or a short that a chip ends, would swing the branch over the 42 V its chips stand.
    for _ in range(2):
        s.c24("4.7u 50V soft", "+24V_LM", "GND", C1206)
    s.damper("+24V_LM", "24V_LM_DAMP", "0.51", 8)
    s.flag("+24V_LM")
    s.newline()

    # A limit of their own for both converters: a part in them that half shorts gets 17 or 37 W at most, not the whole input's.
    s.switch("+24V", "+24V", "24V_S5", "B5_FLT_N", "3.3k", latch="47n")  # 0.61 A; it needs 0.3. Once it gives up: dark until the plug has been out
    s.tp("B5_FLT_N")
    s.switch("+24V_LM", "+24V_LM", "24V_S15", "B15_FLT_N", "1.5k", latch="47n", lifted=True)  # 1.33 A; it needs 0.9. Dark until the hand switch has been off
    # a short that empties the supply would swing the converters' input filters to -20 V, and they bear -0.3
    s.ahead("24V_S5", "24V_D5")
    s.ahead("24V_S15", "24V_D15")
    s.flag("24V_D5")
    s.flag("24V_D15")
    s.newline()
    buck(s, "24V_D5", "24V_B5", "+5V", "24.9k", ("10u", SRP50), "22u 10V", "PG5_N")  # 5.02 V
    s.newline()
    buck(s, "24V_D15", "24V_B15", "+15V", "7.15k", ("22u", SRP60), "22u 25V", "PG15_N")  # 14.99 V, behind the hand switch
    s.newline()
    s.note("WELFARE ITEMS 2 AND 4: NO RAIL MAY RISE. At 5.66 and 16.5 V a thyristor shorts the converter's own supply, and the switch ahead stays off.")
    watch(s, "+5V", "24V_S5", "12.7k", "100", "390", "SMAJ5.0A-E3/61")  # 5.60 to 5.73 V: over the converter's 5.12, under the 6 V of the weakest chips
    watch(s, "+15V", "24V_S15", "56.2k", "330", "2.2k", "SMAJ15A-E3/61")  # 16.3 to 16.7 V: the reference bears 18
    s.newline()
    # 3.3 V: linear, and it bears 18 V, so whatever the 5 V do, the guards keep their supply. 60 uV rms, a twelfth of the ADC's step.
    s.bought("Regulator_Linear", "TLV76733DRVx", "TLV76733", {"1": "+3V3", "2": "+3V3", "3": "GND", "4": "+5V", "5": "GND", "6": "+5V", "7": "GND"},
             "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_ThermalVias", "U", "TLV76733DRVT", "Texas Instruments")
    s.c("1u", "+5V", "GND")
    s.c("10u", "+3V3", "GND", C0805)
    # WELFARE items 2 and 4: the regulator can't take current back. What a fault feeds in through the clamps to +3V3 goes here, also while the MCU is in
    # reset or the 5 V are gone; without it 3 mA for 42 ms from the limit's board would lift +3V3 by volts, and the MCU bears 3.63 V.
    s.r("100", "+3V3", "GND", "Resistor_SMD:R_1206_3216Metric")
    s.note("The box's 0 V meets the case here and nowhere else (the design of 2026-12-19, 5.2).")
    s.part("Device", "NetTie_2", "0V TO CASE", {"1": "GND", "2": "CHASSIS"}, "NetTie:NetTie-2_SMD_Pad2.0mm", "NT")
    s.part("Mechanical", "MountingHole_Pad", "CASE STUD", {"1": "CHASSIS"}, "MountingHole:MountingHole_3.2mm_M3_Pad_Via", "H")
    # the lower resistor of the branch's divider open: 2 mA through 10k. Without the pair the pin would stand at 3.9 V; it bears 3.8
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": "V24_LM_SENSE", "2": "+3V3"}, "Package_TO_SOT_SMD:SOT-23", "D", "BAT54SLT1G", "onsemi")
    s.flag("CHASSIS")
    s.flag("GND")
    for net in ("+24V", "+24V_LM", "+15V", "+5V", "+3V3", "GND"):
        s.tp(net)
