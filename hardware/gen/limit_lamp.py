"""Sheet "lamp": WELFARE ITEM 2. The lamp's current: driver, damper, transistor, two measurements, LED.

    driver's plus (J4) -> transistor -> 0.075 Ohm (limiter) -> 0.075 Ohm (measurement) -> LED's plus (J5)

**The limiter.** An amplifier of gain 20 reads the first 0.075 Ohm, 1.5 V per ampere. While that is under the threshold the control amplifier stands at its 10.5 V and
the transistor is a piece of wire (0.5 Ohm); at the threshold it takes the gate back, so the current is held there. No 10.5 V, no gate drive: the gate falls through 100k, dark.

**A zero of 0.2 V.** TI promises the amplifier's output only down to 80 mV (SBOSAK1A p.4; typically it reaches 0), and the self-test's threshold is 15 to 40 mV.
So both amplifiers and the threshold's divider stand on 0.2 V (VOFS) instead of on 0. It cancels in the limit. At the main board: I = (I_MON - 0.2 V) / 1.5, and a cut wire
reads 0 V, which no current gives.

**The threshold:** 2.5 V, 1.00k, the chosen resistor (two in series), then 10.0k (two of 20.0k side by side) down to VOFS.

    limit = 2.3008 V x 10 / (11 + R) / 1.5          R in kOhm        R = 23.008 / (1.5 x limit) - 11

The chosen resistor stands **at the top**, not at 0 V as in the first sums: a place still empty, or a joint that breaks, is dark, and both chosen parts shorted give 1.39 A at most, not 1.67.
FULL low or open joins 20 Ohm from behind the 1.00k to VOFS: the threshold falls to 2.0 to 2.1 %, whatever was chosen.

**The peak catcher:** an NPN across both 0.075 Ohm takes the gate down from about 4 A on, faster than the loop.
**The damper:** 2.2 Ohm and 47 uF, twice. Without one the loop swings when the driver is shorted through its coil (SIMULATED).
**OVER:** a chip and a threshold of its own (80 uA x R), from the second 0.075 Ohm. Fixed 26.1k alone is 1.39 A; the chosen one beside it takes it down to 105 % of the limit. It warns only (the PI).
Its inputs bear only -0.3 V: a Schottky at the plug, 10 Ohm, and a second one at each input. Both amplifiers of the 1.5 V/A bear -12 V and stand at the resistors directly.
"""

from __future__ import annotations

import hub_common
from box_lib import SOT23
from limit_lib import INA299, INA301, OPA192, R2512, TLV9062, LimitSheet

TITLE = "lamp"
FILE = "lamp.kicad_sch"
SEAL = "chosen at sealing: docs/hardware/limit-board.md"


def build(s: LimitSheet) -> None:
    s.note("WELFARE ITEM 2: THE LAMP'S CURRENT. Driver's plus, damper, transistor on the case's wall, limiter's 0.075 Ohm, measurement's 0.075 Ohm, LED's plus.")
    s.plug("J3", "DRIVER: 15 V", ("DRV_15V", "DRV_15V", None, None, "GND", "GND"))
    s.plug("J4", "DRIVER: LED", ("LED_DRV", "LED_DRV", "LED_DRV", None, "LED_K", "LED_K", "LED_K"))
    s.bought("Connector_Generic", "Conn_01x04", "LAMP'S PAIR", {"1": "LED_A", "2": "LED_K", "3": None, "4": "CHASSIS"}, "Connector_Phoenix_MSTB:PhoenixContact_MSTBA_2,5_4-G-5,08_1x04_P5.08mm_Horizontal",
             "J", "1757268", "Phoenix Contact", ref="J5")
    s.esd("LED_A", "LED_K", "CHASSIS")
    s.part("Mechanical", "MountingHole_Pad", "CASE STUD", {"1": "CHASSIS"}, "MountingHole:MountingHole_3.2mm_M3_Pad_Via", "H")  # else the cable's shield would end at nothing
    s.schottky("GND", "LED_A")  # a short in the LED's lead, let go, swings LED_A under 0 V; one chip here bears no more than -0.3 V
    for i in (1, 2):
        s.power_r("2.2", "LED_DRV", f"DAMP{i}", R2512, "CRCW25122R20FKEGHP", "Vishay Dale", "pulse-proof")
        s.bought("Device", "C_Polarized", "47u 35V", {"1": f"DAMP{i}", "2": "GND"}, "Capacitor_SMD:CP_Elec_6.3x5.8", "C", "EEH-ZA1V470P", "Panasonic Electronic Components")
    s.bought("Transistor_FET", "Q_NMOS_GDS", "IXTP15N50L2", {"1": "GATE", "2": "LED_DRV", "3": "LED_S"}, "Package_TO_SOT_THT:TO-220-3_Vertical", "Q", "IXTP15N50L2",
             "Littelfuse/IXYS", note="its tab is the driver's plus: insulating pad and sleeve to the case's wall")
    s.shunt("LED_S", "LED_M")
    s.shunt("LED_M", "LED_A")
    s.newline()

    s.note("THE LIMITER. Everything here runs from the 10.5 V alone: without them the gate has no drive.")
    s.ti(INA299, {"3": "LED_S", "4": "LED_M", "5": "VOFS", "6": "+10V5", "1": "I_LIM", "2": "GND"}, "INA299A1IDBVR")
    s.c("100n", "+10V5", "GND")
    s.r("10k", "I_LIM", "EA_IN")
    s.r("100", "EA_IN", "EA_Z")
    s.c("1n C0G", "EA_Z", "EA_OUT")
    s.ti(OPA192, {"3": "THR", "4": "EA_IN", "5": "+10V5", "1": "EA_OUT", "2": "GND"}, "OPA192IDBVR")
    s.c("100n", "+10V5", "GND")
    s.c("1u", "+10V5", "GND")
    s.r("220", "EA_OUT", "GATE")
    s.r("100k", "GATE", "GND")
    s.r("100", "LED_S", "PEAK_B")
    s.bought("Transistor_BJT", "Q_NPN_BEC", "BC817-40", {"1": "PEAK_B", "2": "LED_A", "3": "GATE"}, SOT23, "Q", "BC817-40LT1G", "onsemi")
    s.newline()

    s.note("THE THRESHOLD, and its zero of 0.2 V. The two empty places are the ones a person fills at sealing: empty is dark. The seal is on the cover of the WHOLE board: many parts here set the limit (R110, R113, R114, THR, BRIDGE).")
    s.r01("1k", "REF25", "THR_TOP")
    s.chosen("R_LIMIT_A", "THR_TOP", "THR_MID", SEAL)
    s.chosen("R_LIMIT_B", "THR_MID", "THR", SEAL)
    for _ in range(2):
        s.r01("20k", "THR", "VOFS")
    s.c("100n", "THR", "GND")
    s.r01("100k", "REF25", "VOFS_DIV")
    s.r01("8.66k", "VOFS_DIV", "GND")
    s.c("100n", "VOFS_DIV", "GND")
    s.ti(TLV9062, {"3": "VOFS_DIV", "2": "VOFS", "1": "VOFS", "5": "THR", "6": "THR_BUF", "7": "THR_BUF", "8": "+3V3", "4": "GND"}, "TLV9062IDR")
    s.c("100n", "+3V3", "GND")
    s.r("1k", "THR_BUF", "LED_LIMIT_THR")
    s.r("1k", "LED_LIMIT_FULL", "FULL_G")
    s.r("10k", "FULL_G", "GND")
    s.nmos("FULL_G", "LOWER", "GND")
    s.r("10k", "+3V3", "LOWER")
    s.nmos("LOWER", "LOWER_D", "VOFS")
    s.r01("20", "THR_TOP", "LOWER_D")
    s.newline()

    s.note("THE SEPARATE MEASUREMENT, from the second 0.075 Ohm: the current for the main board, and OVER, which only warns.")
    s.ti(INA299, {"3": "LED_M", "4": "LED_A", "5": "VOFS", "6": "+3V3", "1": "I_MON", "2": "GND"}, "INA299A1IDBVR")
    s.c("100n", "+3V3", "GND")
    s.r("1k", "I_MON", "I_LED")
    s.ti(INA301, {"8": "OVER_P", "7": "OVER_M", "3": "OVER_SET", "5": "GND", "1": "+3V3", "2": None, "6": "OVER_N", "4": "GND"}, "INA301A1IDGKR")
    s.c("100n", "+3V3", "GND")
    for net, pin in (("LED_M", "OVER_P"), ("LED_A", "OVER_M")):
        s.r("10", net, pin)
        s.diode("GND", pin)
    s.r01("26.1k", "OVER_SET", "GND")
    s.chosen("R_OVER", "OVER_SET", "GND", "chosen at sealing, 105 % of the limit; empty it warns from 1.39 A on")
    s.r("2.7k", "+3V3", "OVER_N")
    s.r("820", "OVER_N", "LED_LIMIT_OVER_N")
    s.newline()
    s.note("TEST POINTS, and the two holes for the bridge of the sealing's step B: a wire there takes the limiter out. Never with an animal in the booth.")
    for net in ("REF25", "VOFS", "THR", "I_LIM", "I_MON", "EA_OUT", "GATE", "LED_S", "LED_M", "LED_A", "LED_K"):
        s.tp(net)
    for net, name in (("LED_DRV", "BRIDGE A"), ("LED_S", "BRIDGE B")):
        s.part("Connector", "TestPoint", name, {"1": net}, "TestPoint:TestPoint_THTPad_D3.0mm_Drill1.5mm", "TP")
    on_the_legs(s)


def on_the_legs(s: LimitSheet) -> None:
    """The one part that no pad holds: a person solders it to the transistor's own gate and source legs, above the board. If the gate's joint to the board opens, the gate goes to its source: dark.
    Drawn last and with uuids of its own, so the board's other parts keep theirs. KiCad's "on board: no" keeps it off the layout."""
    was = hub_common._prefix[0], hub_common._counter[0]
    hub_common.restart("wl-xgaze/limit/on-the-legs")
    s.newline()
    s.note("ON THE LEGS OF THE TRANSISTOR, not on the board (docs/hardware/limit-mounting.md): it shuts the transistor if the gate's joint to the board opens. A sleeve keeps it off the middle leg.")
    ref = s.part("Device", "R", "100k", {"1": "GATE", "2": "LED_S"}, "", "R", {"MPN": "MBA02040C1003FCT00", "Manufacturer": "Vishay Beyschlag", "Note": "Q101: soldered across its gate and source legs by hand"})
    hub_common._prefix[0], hub_common._counter[0] = was
    mine = next(i for i, text in enumerate(s.sch.body) if f'(property "Reference" "{ref}"' in text)
    assert s.sch.body[mine].count("(on_board yes)") == 1
    s.sch.body[mine] = s.sch.body[mine].replace("(on_board yes)", "(on_board no)")
