"""Sheet "fibers": the control pair with the PC, the barcode in, the left exposure out to wl-sync, a second position for it.

Receivers: HFBR-2412TZ, open collector, low while lit, pulled up to 3.3 V (2.2k: 1.5 mA of its 8). Each has its own 4.7 Ohm
and 10 uF from the 5 V, 0.05 V at 10 mA: 4.8 to 5.1 V of the 4.75 to 5.25 V it wants. **Control: dark = idle.** The receiver's
output is high in the dark, which is a UART's idle level.

Transmitters: HFBR-1414TZ from 5 V through 43 Ohm, 0.33 W, with a transistor below. **Dark in reset:** the control
line passes an inverter whose input is pulled up, the exposure's gate is pulled down.

The barcode goes from the receiver through one gate to the eight outputs: no program is in it, so it runs on while the MCU
restarts. JP401 says which level light means (Call 29): as made, light = high, wl-sync's "Light is the barcode high".
"""

from __future__ import annotations

import hub_lib
from box_lib import C0805, R2010, BoxSheet

TITLE = "fibers"
FILE = "fibers.kicad_sch"


def receiver(s: BoxSheet, name: str, out: str) -> None:
    s.r("4.7", "+5V", f"{name}_VCC")
    s.c("10u", f"{name}_VCC", "GND", C0805)
    s.c("100n", f"{name}_VCC", "GND")
    s.flag(f"{name}_VCC")
    s.own(hub_lib.HFBR_2412TZ, {"2": f"{name}_VCC", "3": "GND", "7": "GND", "6": out, "1": None, "4": None, "5": None, "8": None},
          "HFBR-2412TZ", "Broadcom", value=name)
    s.r("2.2k", "+3V3", out)


def transmitter(s: BoxSheet, name: str, gate: str, dnp: bool = False) -> None:
    s.r("43", "+5V", f"{name}_A", R2010, dnp=dnp)
    s.own(hub_lib.HFBR_1414TZ, {"2": f"{name}_A", "6": f"{name}_A", "7": f"{name}_A", "3": f"{name}_K", "1": None, "4": None,
                                "5": None, "8": None}, "HFBR-1414TZ", "Broadcom", value=name, dnp=dnp)
    s.bought("Transistor_FET", "Q_NMOS_GSD", "AO3400A", {"1": gate, "2": "GND", "3": f"{name}_K"}, "Package_TO_SOT_SMD:SOT-23",
             "Q", "AO3400A", "Alpha & Omega Semiconductor Inc.", dnp=dnp)
    if not dnp:
        s.c("10u", "+5V", "GND", C0805)


def build(s: BoxSheet) -> None:
    receiver(s, "RX_CONTROL", "CTRL_RX")
    s.r("10k", "+3V3", "CTRL_TX")
    s.gate("74LVC1G14", {"1": None, "2": "CTRL_TX", "3": "GND", "4": "CTRL_LIGHT", "5": "+3V3"}, "SN74LVC1G14DBVR")
    s.r("8.2k", "CTRL_LIGHT", "GND")
    transmitter(s, "TX_CONTROL", "CTRL_LIGHT")
    s.newline()
    receiver(s, "RX_BARCODE", "BARCODE_RX_N")
    s.part("Jumper", "SolderJumper_3_Bridged12", "LIGHT = HIGH", {"1": "+3V3", "2": "BARCODE_POL", "3": "GND"},
           "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", "JP", ref="JP401")
    s.gate("74LVC1G86", {"1": "BARCODE_RX_N", "2": "BARCODE_POL", "3": "GND", "4": "BARCODE", "5": "+3V3"}, "SN74LVC1G86DBVR")
    s.newline()
    s.note("The left exposure to wl-sync: 450 us of light from its start, made by a PIO program (Call 10); JP402 sends the raw signal, for the bench.")
    s.part("Jumper", "SolderJumper_3_Bridged12", "450 us / RAW", {"1": "EXP_TX_PIO", "2": "EXP_LIGHT", "3": "EXP_L_RAW"},
           "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", "JP", ref="JP402")
    s.r("8.2k", "EXP_LIGHT", "GND")
    transmitter(s, "TX_EXPOSURE", "EXP_LIGHT")
    transmitter(s, "TX_EXPOSURE_2", "EXP_LIGHT", dnp=True)
    for net in ("CTRL_RX", "CTRL_TX", "BARCODE", "EXP_LIGHT"):
        s.tp(net)
