"""Sheet "lamps": WELFARE ITEM 2. The eye lamp's level and supply, and the two behavior lamps, each with two ways off.

**A guard** (`BoxSheet.guard`) is on only while the program's main loop gives edges on an ALIVE pin, at least one in 25 ms, and while the
reset sheet says that the MCU and its supplies are well. Each way off has a guard in a package of its own:

    eye lamp        way A: the level is 0           GUARD_EA   ALIVE_E, GUARDS_OK_A, the plate's loop
                    way B: the driver has no 15 V   GUARD_EB   ALIVE_E, GUARDS_OK_B, the plate's loop
    behavior lamps  way A: the line is low          GUARD_BA   ALIVE_B, GUARDS_OK_A
                    way B: the lamp has no 24 V     GUARD_BB   ALIVE_B, GUARDS_OK_B
    "held on"       only with                       GUARD_BS   ALIVE_S, GUARDS_OK_A

The case's hand switch stands ahead of both supplies (sheet power).

**The eye lamp's level:** a gate that runs from a 5.000 V reference of its own (0.05 %, 3 ppm/K) turns the PWM into 0 or 5 V, so no fault of the program gives more than 5.003 V, whatever the box's 5 V do; two filters of 47 us (3.4 kHz
each); a follower. PWM at 73 kHz (2048 steps) leaves 0.3 % of ripple, and from full scale it falls under 1 % in 0.35 ms (COMPUTED).
**The second limit** sits on a sealed board of its own, with the driver's supply and the lamp's current in it. This board gives it 15 V behind way B's switch,
15 V for its latch, and eight signals, one of them its own check of the LED. A cut wire reads "holding", "hot", "over" and lowers its threshold. Too hot: it opens the driver's supply by itself and
stays so until a person has confirmed. Over: warns only (the PI, 2026-12-27).
The lamp's pair comes from that board to a plug beside the plate's signal plug; it joins nothing else here.
**The 15 V:** the driver takes 15 VA at most (Thorlabs 20947-D02 p.14), 1.0 A. The switch limits at 1.21 A (1.03 to 1.39), under the converter's 1.5 A, so the driver's own
capacitors are charged slowly and the 15 V stay up.
If it limits for 0.15 s it stays off until its input has been low, so that this limit and the lamp's own never make the lamp blink. The lamps' switches do the same after 32 ms.

**A behavior lamp has one line (the PI's design of 2026-12-27, passed on by wl-xspectator): a pulse is a flash, held on is steady.**
The one-shot, for each lamp its own:
- A rising TRIG sets the flip-flop, and a capacitor charges: 41.2k x 100n = 4.12 ms, C0G, 5 %.
- FLASH = flip-flop AND trigger AND "capacitor under 0.265 x 3.3 V". That ends the light 1.27 ms after the start at the latest (1.19 to 1.35).
- At 0.886 x 3.3 V, after 8.96 ms (8.2 to 9.6), the flip-flop is cleared and the capacitor emptied. Until it is down to 0.04 x 3.3 V, the clear
  stays, so a line that toggles fast cannot start the next flash early. Never more light than 1.35 in 8.2 ms, 17 %.
- HOLD = trigger AND the STEADY pin AND its guard: only this passes the one-shot by.
Then the line passes the lamp's enable: way A's guard AND "this lamp has its 24 V" (over about 12 V), so it is low when the supply is off.

**The current:** TPS26600, 12 / 13k = 0.92 A (0.87 to 0.98), a PLACEHOLDER in one resistor, large enough to change by hand: 40.2k is
0.30 A, 8.06k is 1.49 A, and everything on the way is good for 1.5 A. It holds and does not trip. If "held on" fails on, this limit and
the lamp's own hold the lamp at its steady level. Ahead of it stands the switch of way B, another type. Its slope at the start
is I(dVdT) x gain / C, whatever the lamp's capacitor is: 4 to 5.5 uA x 23.75 to 25.5 / 1 uF (+-10 %, X7R +-15 % over temperature) = 75 to 183
V/s, typically 116. So 24 V +-5 % take 0.13 to 0.34 s, typically 0.21, and a lamp's 1330 uF, 1600 at most, draw 0.10 to 0.29 A. The program holds the trigger
low for 0.5 s after switching on.
**Too hot, it stays off** (MODE by 402k, TI's Table 1) until its supply has been away: the hand switch, or the program, which must wait for a person.
**Its RTN is not 0 V.** RTN and the pad stand on copper of their own with all that hangs on them; only GND, pin 17, is on 0 V (TI, 9.3.5.5: joined,
a reversed input destroys it). What the MCU reads from there comes through 10k and a clamp.
"""

from __future__ import annotations

from box_lib import C0603, C0805, C1206, INA299, LAMPS, M12B, SOT23, R2512, BoxSheet
from box_cameras import line

TITLE = "lamps"
FILE = "lamps.kicad_sch"


def divider(s: BoxSheet, net: str, top: str, bottom: str, out: str) -> None:
    s.r(top, net, out)
    s.r(bottom, out, "GND")


def eye(s: BoxSheet) -> None:
    s.note("WELFARE ITEM 2: THE EYE LAMP. Way A: the level through a gate that its guard holds at 0. Way B: the driver's 15 V, a guard of its own.")
    for way in "AB":
        s.and2(f"GUARDS_OK_{way}", "LOOP_SIG_OK", f"CLR_E{way}")
        s.guard("ALIVE_E", f"CLR_E{way}", f"GUARD_E{way}")
    s.newline()
    s.bought("Reference_Voltage", "REF5050AD", "REF5050", {"1": None, "2": "LEVEL_15V", "3": None, "4": "GND", "5": None, "6": "LEVEL_5V", "7": None, "8": None},
             "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "U", "REF5050ID", "Texas Instruments")
    s.r("470", "+15V", "LEVEL_15V")  # it bears 18 V: with 1 uF this keeps out what a failed converter brings in the microseconds before the watch has it
    s.flag("LEVEL_15V")
    s.c("1u", "LEVEL_15V", "GND")
    s.c("10u", "LEVEL_5V", "GND", C0805)
    s.and2_5v("LAMP_E_LEVEL", "GUARD_EA", "LEVEL_PWM", "LEVEL_5V")
    s.r("4.7k", "LEVEL_PWM", "LEVEL_F1")
    s.c("10n C0G", "LEVEL_F1", "GND", C0603)
    s.r("47k", "LEVEL_F1", "LEVEL_F2")
    s.c("1n C0G", "LEVEL_F2", "GND", C0603)
    s.bought("Amplifier_Operational", "TLV9061xDBV", "TLV9061", {"1": "LEVEL_BUF", "2": "GND", "3": "LEVEL_F2", "4": "LEVEL_BUF", "5": "LEVEL_5V"},
             "Package_TO_SOT_SMD:SOT-23-5", "U", "TLV9061IDBVR", "Texas Instruments")
    s.c("100n", "LEVEL_5V", "GND")
    s.r("100", "LEVEL_BUF", "LEVEL_OUT")
    s.r("8.2k", "LEVEL_OUT", "GND")
    divider(s, "LEVEL_OUT", "10k", "15k", "LEVEL_RB")  # 5 V reads 3.0 V
    s.newline()
    s.and2("LAMP_E_SUPPLY", "GUARD_EB", "E15V_ON")
    s.r("8.2k", "E15V_ON", "GND")
    s.switch("+15V", "E15V_ON", "E15V_SW", "E15_FLT_N", "1.65k", latch="470n")
    s.r("4.7k", "E15V_SW", "GND")
    s.below("E15V_SW")  # a short in the wire to the limit's board would pull it to -50 V, and a gate in the plate's sheet hangs on it
    divider(s, "E15V_SW", "100k", "22k", "E15V_SEEN")
    s.r01("10k", "+3V3", "DRIVER_TEMP")  # warns before the driver's 40 C; an open lead reads as "cold beyond belief"
    s.c("100n", "DRIVER_TEMP", "GND")
    s.plug("DRIVER: WARMTH", "PicoBlade", ("DRIVER_TEMP", "GND"))
    s.bought("Device", "Thermistor_NTC", "10k", {"1": "DRIVER_TEMP", "2": "GND"}, "", "RT", "NTCALUG03A103G", "Vishay BC Components", tol="2%",
             note="on the wall beside the lamp's driver, on its own leads")
    # A thyristor on the limit's board may short this branch: 8.2 Ohm hold it to 0.8 to 1.3 A until the fuse opens (within 0.2 s at 1 A), so the 15 V stay up.
    s.bought("Device", "R", "8.2", {"1": "+15V", "2": "E15V_FEED"}, R2512, "R", "CRCW25128R20JNEGHP", "Vishay Dale", note="pulse-proof", tol="5%")
    s.bought("Device", "Polyfuse", "120mA 30V", {"1": "E15V_FEED", "2": "E15V_LATCH"}, "Fuse:Fuse_1206_3216Metric", "F", "MF-NSMF012-2", "Bourns Inc.")
    s.plug("LIMIT: POWER", "Micro-Fit", ("E15V_SW", "GND", "GND", "E15V_LATCH"))  # two rows: the two 15 V stand diagonally, 0 V beside each
    s.xh("LIMIT: SIGNALS", ("LIM_CLEAR", "GND", "LIM_FULL", "GND", "LIM_I_LED", "GND", "LIM_THR", "GND",
                            "LIM_OVER_N", "LIM_HOLD_N", "LIM_OK", "LIM_HOT_N"))  # 9 to 12: outputs of the limit's board only
    # If that board's 3.3 V regulator shorts through, 15 V come in here; the MCU gives the edges for both ways off, so none of it may reach a pin.
    # The limit's board drives the four through 2.6k in all; 33k leave 2.9 V of its 3.2, where the register asks for 2.4. No cable reads "no".
    for wire, inside in {"LIM_OK": "LED_OK", "LIM_HOLD_N": "LED_LIMIT_HOLD_N", "LIM_HOT_N": "LED_LIMIT_HOT_N", "LIM_OVER_N": "LED_LIMIT_OVER_N"}.items():
        s.r("33k", wire, "GND")  # LED_OK high: the LED's forward voltage is right. That board holds the lamp dark by itself; this says why
        s.from_afar(wire, inside)
    s.from_afar("LIM_I_LED", "I_LED")
    s.from_afar("LIM_THR", "LED_LIMIT_THR")
    s.from_afar("LIM_CLEAR", "LED_LIMIT_CLEAR", "1k")
    s.from_afar("LIM_FULL", "LED_LIMIT_FULL", "1k")
    s.plug("DRIVER: LEVEL", "PH", ("LEVEL_OUT", "GND"))
    s.plug("LAMP'S PAIR", "MSTB", ("LED_A", "LED_K", None, "CHASSIS"))  # a strand from the LED's minus to 0 V would lead its current past the driver's own measurement: an empty contact between


def one_shot(s: BoxSheet, b: str) -> None:
    from box_lib import LVC1G74
    p = f"LAMP_{b}"
    s.own(LVC1G74, {"1": f"{p}_TRIG", "2": "+3V3", "7": "+3V3", "6": f"{p}_CLR_N", "4": "GND", "5": f"{p}_RUN", "3": f"{p}_REST", "8": "+3V3"},
          "SN74LVC1G74DCUR", "Texas Instruments")
    s.c("100n", "+3V3", "GND")
    s.r01("41.2k", "+3V3", f"{p}_RAMP")
    s.c("100n C0G 5%", f"{p}_RAMP", "GND", C1206)
    s.r("22", f"{p}_RAMP", f"{p}_DIS")
    s.bought("Transistor_FET", "Q_NMOS_GSD", "BSS138", {"1": f"{p}_REST", "2": "GND", "3": f"{p}_DIS"}, SOT23, "Q", "BSS138", "onsemi")
    s.r01("100k", "+3V3", f"{p}_SHORT")
    s.r01("36k", f"{p}_SHORT", "GND")
    s.compare(f"{p}_SHORT", f"{p}_RAMP", f"{p}_IN_TIME")
    s.r("10k", "+3V3", f"{p}_IN_TIME")
    s.r01("100k", "+3V3", f"{p}_LONG")
    s.r01("100k", f"{p}_LONG", "GND")
    s.r("4.7k", f"{p}_LONG", f"{p}_CLR_N")
    s.compare(f"{p}_LONG", f"{p}_RAMP", f"{p}_CLR_N")
    s.r("10k", "+3V3", f"{p}_CLR_N")


def behavior(s: BoxSheet, b: str) -> None:
    p = f"LAMP_{b}"
    s.note(f"WELFARE ITEM 2: BEHAVIOR LAMP {b[1]}. One-shot, held on, enable; then the supply: switch (way B), current limit, socket.")
    one_shot(s, b)
    s.newline()
    s.and3(f"{p}_RUN", f"{p}_IN_TIME", f"{p}_TRIG", f"{p}_FLASH")
    s.and3(f"{p}_STEADY", "GUARD_BS", f"{p}_TRIG", f"{p}_HOLD")
    s.gate("74LVC1G32", {"1": f"{p}_FLASH", "2": f"{p}_HOLD", "3": "GND", "4": f"{p}_WANT", "5": "+3V3"}, "SN74LVC1G32DBVR")
    s.and2("GUARD_BA", f"{p}_ON", f"{p}_ENABLE")
    s.r("8.2k", f"{p}_ENABLE", "GND")  # the next gate runs from 5 V: without 3.3 V its inputs would float
    s.and2_5v(f"{p}_WANT", f"{p}_ENABLE", f"{p}_5V")
    line(s, f"{p}_5V", f"{p}_LINE", "150")
    s.r("10k", f"{p}_LINE", "GND")
    divider(s, f"{p}_LINE", "10k", "15k", f"{p}_TRIG_RB")
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": f"{p}_TRIG_RB", "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")
    s.newline()
    s.and2(f"{p}_SUPPLY", "GUARD_BB", f"{p}_SW_ON")
    s.r("8.2k", f"{p}_SW_ON", "GND")
    s.switch("+24V_LM", f"{p}_SW_ON", f"{p}_SW24V", f"{p}_SW_FLT_N", "1k", latch="100n", lifted=True)  # 2.0 A: above any limit that may be set below
    s.c24("1u 50V soft", f"{p}_SW24V", "GND", C0805)  # the limiter asks for 0.1 uF at each side
    # RTN apart from 0 V: a pinched wire pulls the supply to -10 V, and TI (SLVSDG2G, 9.3.5.5): with the two joined, "permanently damaged".
    rtn = f"{p}_RTN"
    s.flag(rtn)
    s.r("402k", f"{p}_MODE", rtn)
    s.bought("Power_Management", "TPS26600RHF", "TPS26600RHF",
             {**{str(n): None for n in (*range(1, 8), 11, 16, 21)}, "8": f"{p}_SW24V", "9": f"{p}_SW24V", "10": rtn, "12": rtn, "13": f"{p}_MODE", "14": None,
              "15": rtn, "17": "GND", "18": None, "19": f"{p}_ILIM", "20": f"{p}_DVDT", "22": f"{p}_FLT_C", "23": f"{p}_OUT24V", "24": f"{p}_OUT24V", "25": rtn},
             "Package_DFN_QFN:Texas_RHF0024A_VQFN-24-1EP_4x5mm_P0.5mm_EP2.65x3.65mm_ThermalVias", "U", "TPS26600RHFR", "Texas Instruments",
             note="Only pin 17 at 0 V. MODE by 402k: holds the limit, and once too hot stays off; UVLO and OVP at RTN: its own 15 V and 33 V. The 1 uF at dVdT sets the start: X7R, 10 % or better")
    s.c24("1u 50V soft", f"{p}_OUT24V", "GND", C0805)
    # A short in the lead swings it under 0 V, and the limiter's output bears -0.3 V: two Schottkys at the plug, 1 Ohm, and two at the chip.
    # Two resistors, so that one can be bridged: 0.4 V more for the lamp (it asks for 21 V), and -0.32 instead of -0.28 V at the chip.
    # The lamp's current, to about 2 %: a limit that is lost shows in it (0.81 A at most is right, 0.87 is not). IMON is 9 % off. The shunt is part of the Ohm.
    shunt = {"MPN": "WSL2512R1000DEA", "Manufacturer": "Vishay Dale", "Tolerance": "0.5%"}
    s.r("0.1", f"{p}_OUT24V", f"{p}_S24V", R2512, shunt)
    s.own(INA299, {"3": f"{p}_OUT24V", "4": f"{p}_S24V", "5": "GND", "6": f"{p}_AMP", "1": f"{p}_I", "2": "GND"}, "INA299A1IDBVR", "Texas Instruments")
    s.r("2.2k", "+5V", f"{p}_AMP", "Resistor_SMD:R_1206_3216Metric")  # 0.65 mA: 3.5 V left, it asks for 2.7. An input shorted through to here feeds 9 mA into the 5 V
    s.c("100n", f"{p}_AMP", "GND")
    s.flag(f"{p}_AMP")
    # Its output shorted to 24 V: 21 mA through the diode, which the 100 Ohm at the 3.3 V take. Not 10 k: the ADC's own input draws (100 k at least)
    s.from_afar(f"{p}_I", f"I_{p}", "1k", strong=True)
    s.c("1n C0G", f"I_{p}", "GND")
    s.r("0.43", f"{p}_S24V", f"{p}_R24V", R2512)
    s.r("0.51", f"{p}_R24V", f"{p}_24V", R2512)
    for net in (f"{p}_OUT24V", f"{p}_24V"):
        s.below(net)
        s.below(net)
    s.flag(f"{p}_24V")
    s.r("13k", f"{p}_ILIM", rtn, "Resistor_SMD:R_1206_3216Metric")
    s.c("1u", f"{p}_DVDT", rtn)  # sets the slope of the start: X7R, 10 % or better
    s.r("10k", "+3V3", f"{p}_FLT_C")
    s.from_afar(f"{p}_FLT_C", f"{p}_FLT_N")
    s.tvs("D_Zener", f"{p}_24V", "GND", "SMAJ26A-E3/61")
    divider(s, f"{p}_24V", "100k", "15k", f"{p}_SENSE")
    s.gate("74LVC1G17", {"1": None, "2": f"{p}_SENSE", "3": "GND", "4": f"{p}_ON", "5": "+3V3"}, "SN74LVC1G17DBVR")
    s.plug(f"LAMP {b[1]}", "VH", (f"{p}_24V", "GND", "GND", f"{p}_LINE"))  # 24 V not beside the line: joined, the lamp would stay lit past way A
    s.own(M12B, {"1": f"{p}_24V", "2": f"{p}_LINE", "3": "GND", "4": None, "5": "GND"}, "54-00354", "Tensility International Corp",
          note="on the case; its leads end in the plug beside")


def build(s: BoxSheet) -> None:
    eye(s)
    s.note("WELFARE ITEM 2: THE BEHAVIOR LAMPS' GUARDS, on edges from other pins than the eye lamp's.")
    s.guard("ALIVE_B", "GUARDS_OK_A", "GUARD_BA")
    s.guard("ALIVE_B", "GUARDS_OK_B", "GUARD_BB")
    s.guard("ALIVE_S", "GUARDS_OK_A", "GUARD_BS")
    for b in LAMPS:
        behavior(s, b)
    s.esd("LAMP_B1_LINE", "LAMP_B2_LINE", "CHASSIS")
