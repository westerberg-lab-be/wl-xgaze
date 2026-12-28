"""What the limit board's sheets share: its own symbols (library `wl-limit`, in hardware/limit/lib) and `LimitSheet`, which places a part.

WELFARE ITEM 2. The board is a project of its own, so nothing of the eye box's library changes for it. Pin tables are the makers', read 2026-12-27;
docs/hardware/limit-parts.md has the links.
"""

from __future__ import annotations

from pathlib import Path

import hub_lib
from box_lib import C0603, C1210, LVC1G74, LVC2G17, R0603, SOT23, SOT235, SOT236, TLV803E_R, BoxSheet, resistor_mpn
from hub_common import _r_code
from hub_lib import IN, NC, OC, OUT, PAS, PI, PO, Part, _n

LIB = "wl-limit"
LIMIT = Path(__file__).resolve().parent.parent / "limit"

R0805 = "Resistor_SMD:R_0805_2012Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
DGK = "Package_SO:VSSOP-8_3x3mm_P0.65mm"

INA299 = Part("INA299", "U", SOT236, "Current-sense amplifier, gain 20, -2 to 80 V at its inputs, reference pin, SOT-23-6", "TI SBOSAK1A p.2",
              left=(_n("3", "IN+", IN), _n("4", "IN-", IN), _n("5", "REF", IN)), right=(_n("6", "VS", PI), _n("1", "OUT", OUT), _n("2", "GND", PI)))
INA301 = Part("INA301", "U", DGK, "Current-sense amplifier, gain 20, with a comparator and its own 80 uA for the threshold, VSSOP-8", "TI SBOS713A p.3",
              left=(_n("8", "IN+", IN), _n("7", "IN-", IN), _n("3", "LIMIT", PAS), _n("5", "RESET", IN)),
              right=(_n("1", "VS", PI), _n("2", "OUT", OUT), _n("6", "ALERT_N", OC), _n("4", "GND", PI)))
OPA192 = Part("OPA192", "U", SOT235, "Operational amplifier, 36 V, 10 MHz, rail to rail, SOT-23-5", "TI OPA192, pin configuration, DBV",
              left=(_n("3", "+IN", IN), _n("4", "-IN", IN)), right=(_n("5", "V+", PI), _n("1", "OUT", OUT), _n("2", "V-", PI)))
REF3425T = Part("REF3425T", "U", SOT236, "Voltage reference, 2.5 V, 0.05 %, SOT-23-6, the T pinout", "TI SBAS804G p.4, figure 5-2",
                left=(_n("4", "IN", PI), _n("1", "NC", PAS), _n("3", "NC", PAS), _n("5", "NC", PAS)), right=(_n("6", "VOUT", PO), _n("2", "GND", PI)))
TPS7A4901 = Part("TPS7A4901", "U", "Package_SO:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias", "Linear regulator, 3 to 36 V in, 150 mA, adjustable, HVSSOP-8",
                 "TI SBVS121E p.4", left=(_n("8", "IN", PI), _n("5", "EN", IN), _n("6", "NR/SS", PAS), _n("7", "DNC", NC)),
                 right=(_n("1", "OUT", PO), _n("2", "FB", IN), _n("3", "NC", PAS), _n("4", "GND", PI), _n("9", "PAD", PAS)))
TMP302 = Part("TMP302", "U", "Package_TO_SOT_SMD:SOT-563", "Temperature switch, open drain, low when too hot, SOT-563", "TI SBOS488E p.3",
              left=(_n("5", "VS", PI), _n("1", "TRIPSET0", IN), _n("6", "TRIPSET1", IN), _n("4", "HYSTSET", IN)), right=(_n("3", "OUT", OC), _n("2", "GND", PI)))
TLV1704 = Part("TLV1704", "U", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "Four comparators with open outputs, 2.2 to 36 V, TSSOP-14", "TI SBOS589, pin functions, PW",
               left=(_n("5", "1IN+", IN), _n("4", "1IN-", IN), _n("7", "2IN+", IN), _n("6", "2IN-", IN), _n("9", "3IN+", IN), _n("8", "3IN-", IN),
                     _n("11", "4IN+", IN), _n("10", "4IN-", IN)),
               right=(_n("3", "V+", PI), _n("2", "1OUT", OC), _n("1", "2OUT", OC), _n("14", "3OUT", OC), _n("13", "4OUT", OC), _n("12", "V-", PI)))
TLV1702 = Part("TLV1702", "U", DGK, "Two comparators with open outputs, 2.2 to 36 V, VSSOP-8", "TI SBOS589, pin functions, DGK",
               left=(_n("3", "1IN+", IN), _n("2", "1IN-", IN), _n("5", "2IN+", IN), _n("6", "2IN-", IN)),
               right=(_n("8", "V+", PI), _n("1", "1OUT", OC), _n("7", "2OUT", OC), _n("4", "V-", PI)))
TLV9062 = Part("TLV9062", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Two operational amplifiers, 5 V, rail to rail, SOIC-8", "TI TLV9062, pin configuration, D",
               left=(_n("3", "1IN+", IN), _n("2", "1IN-", IN), _n("5", "2IN+", IN), _n("6", "2IN-", IN)),
               right=(_n("8", "V+", PI), _n("1", "1OUT", OUT), _n("7", "2OUT", OUT), _n("4", "V-", PI)))
BAT54 = Part("BAT54", "D", SOT23, "Schottky diode, 30 V, 200 mA, SOT-23", "onsemi BAT54LT1/D", left=(_n("1", "A", PAS), _n("2", "NC", NC)), right=(_n("3", "K", PAS),))
# Littelfuse MCR08BT1/D rev. 7 p.1: 0.8 A, 200 V, 8 A for half a cycle, gate 0.2 mA and 0.8 V at most, holds down to 5 mA at most
MCR08B = Part("MCR08B", "SCR", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "Thyristor, 200 V, 0.8 A, sensitive gate, SOT-223", "Littelfuse MCR08BT1/D rev. 7 p.1, pin assignment",
              left=(_n("2", "A", PAS), _n("3", "G", IN)), right=(_n("1", "K", PAS),))
PARTS = (MCR08B, INA299, INA301, OPA192, REF3425T, TPS7A4901, TMP302, TLV1704, TLV1702, TLV9062, BAT54, LVC1G74, LVC2G17, TLV803E_R, hub_lib.ESD2CAN24)


def library_text() -> str:
    body = "\n".join(hub_lib.symbol_text(p) for p in PARTS).replace("wl-xmultitap:", f"{LIB}:")
    return f'(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "wl-xgaze-gen")\n\t(generator_version "10.0")\n{body}\n)\n'


_TI = "Texas Instruments"
_AOS = "Alpha & Omega Semiconductor Inc."


class LimitSheet(BoxSheet):
    """As the eye box's sheets, with this board's library and the few parts that only it has."""

    def ti(self, part: Part, nets: dict, mpn: str, **more) -> str:
        return self.bought(LIB, part.name, mpn, nets, part.footprint, part.ref, mpn, more.pop("maker", _TI), **more)

    def r(self, value, a, b, footprint=R0603, props=None, dnp=False):
        if footprint == R0805:
            tol = (props or {}).get("Tolerance", "1%")
            mpn = ("RT0805BRD07{}L" if tol == "0.1%" else "RC0805FR-07{}L").format(_r_code(value))
            return self.part("Device", "R", value, {"1": a, "2": b}, footprint, "R", {"MPN": mpn, "Manufacturer": "YAGEO", "Tolerance": tol, **(props or {})}, dnp=dnp)
        return super().r(value, a, b, footprint, props, dnp)

    def power_r(self, value: str, a: str, b: str, footprint: str, mpn: str, maker: str, note: str) -> str:
        """A resistor that is not one of the usual small ones: its own number, all of them 1 %."""
        return self.part("Device", "R", value, {"1": a, "2": b}, footprint, "R", {"MPN": mpn, "Manufacturer": maker, "Tolerance": "1%", "Note": note})

    def chosen(self, name: str, a: str, b: str, note: str) -> str:
        """A place for a resistor that a person picks at sealing: 0.1 %, 0805, empty when the board arrives. **Every such
        place but R_OVER's, which only warns, is dark while empty.**"""
        return self.part("Device", "R", name, {"1": a, "2": b}, R0805, "R", {"Note": note}, dnp=True)

    def shunt(self, a: str, b: str) -> str:
        return self.power_r("75m", a, b, R2512, "WSL2512R0750FEA", "Vishay Dale", "1 %, 1 W, 75 ppm/K; four-wire at its pads")

    def nmos(self, gate: str, drain: str, source: str) -> str:
        return self.bought("Transistor_FET", "Q_NMOS_GSD", "AO3400A", {"1": gate, "2": source, "3": drain}, SOT23, "Q", "AO3400A", _AOS)

    def pmos(self, gate: str, drain: str, source: str) -> str:
        return self.bought("Transistor_FET", "Q_PMOS_GSD", "AO3401A", {"1": gate, "2": source, "3": drain}, SOT23, "Q", "AO3401A", _AOS)

    def high_side(self, source: str, drain: str, on: str, name: str) -> str:
        """A P-FET from `source` to `drain`, on while the logic line `on` is high. 10 k and 15 k give its gate 0.4 of the supply: 6 V at 15, and 9.6 of the 12 allowed if the 15 V should rise to 24."""
        q = self.pmos(f"{name}_G", drain, source)
        self.r("10k", source, f"{name}_G")
        self.r("15k", f"{name}_G", f"{name}_PULL")
        self.nmos(on, f"{name}_PULL", "GND")
        return q

    def c10(self, a: str, b: str) -> str:
        return self.bought("Device", "C", "10u 50V", {"1": a, "2": b}, C1210, "C", "C3225X7R1H106K250AC", "TDK Corporation")

    def across_15v(self, net: str) -> None:
        """Two in series, each good for the whole voltage: a cracked one leaves the other, so none can heat (the lab's rule for 24 V, kept here for 15)."""
        mid = f"{net}_CMID{self.next_pair()}"
        self.c10(net, mid)
        self.c10(mid, "GND")

    def next_pair(self) -> int:
        self.pairs = getattr(self, "pairs", 0) + 1
        return self.pairs

    def regulator(self, vin: str, out: str, top: str, name: str) -> str:
        """TPS7A4901: 1.185 V x (1 + top / 10k)."""
        u = self.ti(TPS7A4901, {"8": vin, "5": vin, "6": f"{name}_NR", "7": None, "1": out, "2": f"{name}_FB", "3": "GND", "4": "GND", "9": "GND"}, "TPS7A4901DGNR")
        self.across_15v(vin)
        self.c("10n C0G", f"{name}_NR", "GND", C0603)
        self.r(top, out, f"{name}_FB")
        self.r("10k", f"{name}_FB", "GND")
        self.c10(out, "GND")
        return u

    def schottky(self, a: str, k: str) -> str:
        """3 A, 60 V, the type the main board has."""
        return self.bought("Device", "D_Schottky", "PMEG6030EP", {"1": k, "2": a}, "Diode_SMD:D_SOD-128", "D", "PMEG6030EP", "Nexperia USA Inc.")

    def zener(self, a: str, k: str, volts: str, mpn: str) -> str:
        return self.bought("Device", "D_Zener", volts, {"1": k, "2": a}, "Diode_SMD:D_SOD-123", "D", mpn, "onsemi")

    def esd(self, a: str, b: str, to: str) -> str:
        return self.ti(hub_lib.ESD2CAN24, {"1": a, "2": b, "3": to}, "ESD2CAN24DBZRQ1")

    def diode(self, a: str, k: str) -> str:
        return self.ti(BAT54, {"1": a, "2": None, "3": k}, "BAT54LT1G", maker="onsemi")

    def says(self, bad_when_high: str, line: str) -> None:
        """An answer to the main board on which low wins and means "no": 2.7 k up, a transistor down, 820 Ohm to the plug. Any two of the four lines joined then both read "no"."""
        self.r("2.7k", "+3V3", f"{line}_X")
        self.nmos(bad_when_high, f"{line}_X", "GND")
        self.r("820", f"{line}_X", line)

    def plug(self, ref: str, value: str, nets: tuple[str | None, ...]) -> str:
        """JST XH, as on the main board."""
        n = len(nets)
        return self.bought("Connector_Generic", f"Conn_01x{n:02d}", value, {str(i + 1): net for i, net in enumerate(nets)},
                           f"Connector_JST:JST_XH_B{n}B-XH-A_1x{n:02d}_P2.50mm_Vertical", "J", f"B{n}B-XH-A", "JST", ref=ref)
