"""What the eye box's sheets share: this repository's own symbols and footprints (library `wl-xgaze`), the part
number of every resistor, capacitor and coil, and `BoxSheet`, which places a part and names the net on each pin.

The copied `hub_common.Sheet` does the drawing. This file adds what differs here and changes no copy.

**Ceramic capacitors across 24 V** (the lab's rule of 2026-12-27): one that cracks can become a soft short, which
blows no fuse and heats strongly. So on every net of `V24` a ceramic is a type with soft ends, `c24()`; `c()` refuses
those nets, and tests/test_box_schematic.py holds the drawing to it. Before the electronic fuse two stand in series,
and across a camera's output there is none.
"""

from __future__ import annotations

from pathlib import Path

import box_models
import hub_common
import hub_lib
from hub_lib import BI, IN, NC, OC, OUT, PAS, PI, PO, Part, _n

LIB = "wl-xgaze"
LIBDIR = Path(__file__).resolve().parent.parent / "lib"

#: Every net that can carry the 24 V supply. The eight camera outputs are added below.
V24 = {"24V_RAW", "24V_F", "24V_IN", "24V_FET", "+24V", "+24V_LM", "24V_HS", "24V_S5", "24V_S15", "24V_D5", "24V_D15", "24V_B5", "24V_B15", "24V_DAMP", "24V_LM_DAMP"}
CAMERAS = range(1, 9)
V24 |= {f"CAM{i}_{n}" for i in CAMERAS for n in ("24V", "F24V")}
LAMPS = ("B1", "B2")
V24 |= {f"LAMP_{b}_{n}" for b in LAMPS for n in ("SW24V", "OUT24V", "S24V", "R24V", "24V")} | {f"CAM{i}_SW24V" for i in CAMERAS} | {"MOTOR_24V", "MOTOR_M24V", "BRAKE1", "BRAKE2"}

R0603 = "Resistor_SMD:R_0603_1608Metric"
R0402 = "Resistor_SMD:R_0402_1005Metric"
R2010 = "Resistor_SMD:R_2010_5025Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SOT235 = "Package_TO_SOT_SMD:SOT-23-5"
SOT236 = "Package_TO_SOT_SMD:SOT-23-6"

# --- The library's symbols. Each pin table is the maker's, read 2026-12-27; docs/hardware/parts.md has the links.
TPS1H200A = Part(
    "TPS1H200A-Q1", "U", "Package_SO:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias",
    "High-side switch, 4-40 V, 200 mOhm, adjustable current limit, fault flag, HVSSOP-8", "TI SLVSEE0E p.3",
    left=(_n("8", "VS", PI), _n("1", "IN", IN), _n("2", "DIAG_EN", IN), _n("5", "DELAY", PAS), _n("4", "CL", PAS)),
    right=(_n("7", "OUT", PO), _n("3", "FAULT", OC), _n("6", "GND", PI), _n("9", "PAD", PAS)))
LMR36015S = Part(
    "LMR36015SFB", "U", "Package_DFN_QFN:Texas_RNX0012C_VQFN-14-11-1EP_2x3mm_P0.5mm_EP0.25x1.825mm",
    "Buck converter, 4.2-60 V in, 1.5 A, 1 MHz, fixed frequency at every load, spread spectrum", "TI SNVSBV9 p.4",
    left=(_n("2", "VIN", PI), _n("10", "VIN", PAS), _n("9", "EN", IN), _n("5", "VCC", PO), _n("6", "AGND", PI),
          _n("1", "PGND", PI), _n("11", "PGND", PAS)),
    right=(_n("12", "SW", PO), _n("3", "NC", PAS), _n("4", "BOOT", PAS), _n("7", "FB", IN), _n("8", "PG", OC)))
TLV803E = Part("TLV803E", "U", SOT23, "Supply supervisor, open drain, active low, 200 ms, SOT-23, pin 1 = GND",
               "TI SBVS157 p.4, DBZ", left=(_n("3", "VDD", PI), _n("1", "GND", PI)), right=(_n("2", "RESET", OC),))
TLV803E_R = Part("TLV803E_R", "U", SOT23, "Supply supervisor, open drain, active low, 200 ms, SOT-23, pin 1 = RESET",
                 "TI SBVS157 p.4, DBZ, pinout R", left=(_n("3", "VDD", PI), _n("2", "GND", PI)),
                 right=(_n("1", "RESET", OC),))
ISO7720DW = Part(
    "ISO7720DW", "U", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm",
    "Two-channel digital isolator, both forward, high without input supply, wide SOIC-16", "TI SLLSEP3G p.6",
    left=(_n("3", "VCC1", PI), _n("4", "INA", IN), _n("5", "INB", IN), _n("1", "GND1", PI), _n("7", "GND1", PAS),
          _n("2", "NC", NC), _n("6", "NC", NC), _n("8", "NC", NC)),
    right=(_n("14", "VCC2", PI), _n("13", "OUTA", OUT), _n("12", "OUTB", OUT), _n("16", "GND2", PI),
           _n("9", "GND2", PAS), _n("10", "NC", NC), _n("11", "NC", NC), _n("15", "NC", NC)))
WE_PPTI = Part("760390014", "T", "wl-xgaze:T_Wuerth_WE-PPTI_1006", "Push-pull transformer, 1:1.3, 2500 V AC test, 475 uH",
               "Wuerth 760390014 rev. 009.002",
               left=(_n("1", "N1", PAS), _n("2", "N1N2", PAS), _n("3", "N2", PAS)),
               right=(_n("6", "N3", PAS), _n("5", "N3N4", PAS), _n("4", "N4", PAS)))
CHOKE = Part("ACM12V-701-2PL-TL00", "L", "wl-xgaze:L_TDK_ACM12V",
             "Common-mode choke, 8 A, 80 V, 700 Ohm at 100 MHz, 6 mOhm; windings 1-4 and 2-3", "TDK cmf_automotive_power_acm12v_en 20230907",
              left=(_n("1", "W1", PAS), _n("2", "W2", PAS)), right=(_n("4", "W1", PAS), _n("3", "W2", PAS)))
M12L = Part("859-LP5-103R004", "J", "", "M12 power socket for the panel, 5 contacts, L-coded, male, 63 V, 16 A",
            "NorComp 859-LP5-103R001 drawing rev. 8",
            left=(_n("1", "PLUS", PAS), _n("4", "PLUS", PAS), _n("2", "MINUS", PAS), _n("3", "MINUS", PAS)),
            right=(_n("5", "FE", PAS), _n("SH", "SHELL", PAS)))
M8 = Part("M8AS-06PFFR-SF8001", "J", "wl-xgaze:M8AS-06PFFR-SF8001",
          "M8 socket, 6 contacts, A-coded, female, 30 V, 1.5 A, board and panel, shell on its two tabs",
          "Amphenol LTW M8AS-XXPFFR-SF8001 rev. D",
          left=tuple(_n(str(i), str(i), PAS) for i in range(1, 7)), right=(_n("SH", "SHELL", PAS),))
HD26 = Part("181-026-213R561", "J", "Connector_Dsub:DSUB-26-HD_Socket_Horizontal_P2.29x2.54mm_EdgePinOffset8.35mm_Housed_MountingHolesOffset10.89mm",
            "D-sub socket, 26 contacts in three rows, female, right angle, 3 A, 250 V", "NorComp 181-YYY-213RYY1 rev. 18",
            left=tuple(_n(str(i), str(i), PAS) for i in range(1, 14)), right=(*(_n(str(i), str(i), PAS) for i in range(14, 27)), _n("SH", "SHELL", PAS)))
TN1215 = Part("TN1215-600B", "Q", "Package_TO_SOT_SMD:TO-252-3_TabPin2", "Thyristor, 600 V, 12 A, gate 2-15 mA, holds from 40 mA, DPAK",
              "ST DocID7475 rev. 11 pp.1-3", left=(_n("2", "A", PAS), _n("3", "G", IN)), right=(_n("1", "K", PAS),))
SWITCH = Part("S6A_HAND_SWITCH", "SW", "", "Hand switch on the case, two poles, off in the middle or at one side",
              "NOT FINAL: docs/hardware/parts.md", left=(_n("1", "A_IN", PAS), _n("3", "B_IN", PAS)),
              right=(_n("2", "A_ON", PAS), _n("4", "B_ON", PAS)))
def _dual(name: str, text: str, source: str) -> Part:
    # KiCad draws these as three units; one drawing with all six pins keeps a package and its supply together
    return Part(name, "U", SOT236, text, source, left=(_n("1", "1A", IN), _n("3", "2A", IN), _n("2", "GND", PI)),
                right=(_n("6", "1Y", OUT), _n("4", "2Y", OUT), _n("5", "VCC", PI)))


LVC2G17 = _dual("SN74LVC2G17", "Two buffers with Schmitt inputs, SOT-23-6", "TI SCES381 p.3")
LVC2G14 = _dual("SN74LVC2G14", "Two inverters with Schmitt inputs, SOT-23-6", "TI SCES200 p.3")
LVC1G74 = Part("SN74LVC1G74", "U", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm", "D flip-flop with preset and clear, VSSOP-8", "TI SCES794 p.3",
               left=(_n("1", "CLK", IN), _n("2", "D", IN), _n("7", "PRE_N", IN), _n("6", "CLR_N", IN), _n("4", "GND", PI)),
               right=(_n("5", "Q", OUT), _n("3", "Q_N", OUT), _n("8", "VCC", PI)))
LVC1G123 = Part("SN74LVC1G123", "U", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm", "Retriggerable one-shot with clear, VSSOP-8", "TI SCES586 p.3",
                left=(_n("1", "A_N", IN), _n("2", "B", IN), _n("3", "CLR_N", IN), _n("4", "GND", PI)),
                right=(_n("5", "Q", OUT), _n("7", "RCEXT", PAS), _n("6", "CEXT", PAS), _n("8", "VCC", PI)))
DB25 = Part("182-025-213R561", "J", "Connector_Dsub:DSUB-25_Socket_Horizontal_P2.77x2.84mm_EdgePinOffset7.70mm_Housed_MountingHolesOffset9.12mm",
            "D-sub socket, 25 contacts in two rows, female, right angle, 5 A", "NorComp 182-YYY-213RYY1 rev. 5",
            left=tuple(_n(str(i), str(i), PAS) for i in range(1, 14)), right=(*(_n(str(i), str(i), PAS) for i in range(14, 26)), _n("SH", "SHELL", PAS)))
M12B = Part("54-00354", "J", "", "M12 socket for the panel, 5 contacts, B-coded, female, on leads", "Tensility 54-00354",
            left=(_n("1", "24V", PAS), _n("2", "TRIGGER", PAS), _n("3", "0V", PAS)), right=(_n("4", "EMPTY", PAS), _n("5", "JOINED", PAS)))
_TIC_L = ("ERR", "RST_N", "SCL", "SDA", "GND", "TX", "RX", "RC", "5V_OUT", "GND")
_TIC_R = ("VIN", "GND", "A2", "A1", "B1", "B2")
TIC = Part("TIC_T500", "U", "wl-xgaze:Pololu_Tic_T500", "Pololu Tic T500, stepper controller board, soldered on its own pins", "Pololu 0J1747 p.3, 0J9773",
           left=tuple(_n(str(i + 1), n, PAS) for i, n in enumerate(_TIC_L)), right=tuple(_n(str(i + 11), n, PAS) for i, n in enumerate(_TIC_R)))
# The limit's board (limit_lib.py) uses both, there REF3425T
INA299 = Part("INA299", "U", SOT236, "Current-sense amplifier, gain 20, -2 to 80 V at its inputs, reference pin, SOT-23-6", "TI SBOSAK1A p.2",
              left=(_n("3", "IN+", IN), _n("4", "IN-", IN), _n("5", "REF", IN)), right=(_n("6", "VS", PI), _n("1", "OUT", OUT), _n("2", "GND", PI)))
REF3433T = Part("REF3433T", "U", SOT236, "Voltage reference, 3.3 V, 0.05 %, 10 mA, SOT-23-6, the T pinout", "TI SBAS804G p.4, figure 5-2",
                left=(_n("4", "IN", PI), _n("1", "NC", PAS), _n("3", "NC", PAS), _n("5", "NC", PAS)), right=(_n("6", "VOUT", PO), _n("2", "GND", PI)))
PARTS = (INA299, REF3433T, LVC1G74, LVC1G123, DB25, M12B, TIC, LVC2G17, LVC2G14, hub_lib.HFBR_1414TZ, hub_lib.HFBR_2412TZ, hub_lib.ESD2CAN24, TPS1H200A, LMR36015S, TLV803E, TLV803E_R, ISO7720DW,
         WE_PPTI, CHOKE, M12L, M8, HD26, SWITCH, TN1215)


def library_text() -> str:
    body = "\n".join(hub_lib.symbol_text(p) for p in PARTS).replace("wl-xmultitap:", f"{LIB}:")
    return f'(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "wl-xgaze-gen")\n\t(generator_version "10.0")\n{body}\n)\n'


def _footprint(name: str, descr: str, attr: str, body: tuple[float, float, float, float], pads: list[str], ears: float = 0) -> str:
    x0, y0, x1, y1 = body
    f = hub_lib._fmt

    def text(kind: str, value: str, y: float, layer: str) -> str:
        return (f'\t(property "{kind}" "{value}"\n\t\t(at {f((x0 + x1) / 2)} {f(y)} 0)\n\t\t(layer "{layer}")\n'
                "\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)")

    def rect(grow: float, layer: str, width: float, wide: float = 0) -> str:
        return (f"\t(fp_rect\n\t\t(start {f(x0 - grow - wide)} {f(y0 - grow)})\n\t\t(end {f(x1 + grow + wide)} {f(y1 + grow)})\n"
                f'\t\t(stroke\n\t\t\t(width {width})\n\t\t\t(type solid)\n\t\t)\n\t\t(fill no)\n\t\t(layer "{layer}")\n\t)')
    return "\n".join([f'(footprint "{name}"', "\t(version 20241229)", '\t(generator "wl-xgaze-gen")', '\t(layer "F.Cu")',
                      f'\t(descr "{descr}")', text("Reference", "REF**", y0 - 1.5, "F.SilkS"),
                      text("Value", name, y1 + 1.5, "F.Fab"), f"\t(attr {attr})", rect(0, "F.Fab", 0.1),
                      rect(0.5, "F.CrtYd", 0.05, ears), *pads, "\t(embedded_fonts no)", ")", ""])


def _hole(num: str, x: float, y: float, drill: float, pad: float) -> str:
    f = hub_lib._fmt
    return (f'\t(pad "{num}" thru_hole {"rect" if num == "1" else "circle"}\n\t\t(at {f(x)} {f(y)})\n\t\t(size {f(pad)} {f(pad)})\n'
            f'\t\t(drill {f(drill)})\n\t\t(layers "*.Cu" "*.Mask")\n\t)')


# Amphenol LTW's "PCB Layout", 6P (sheet 2): six holes of 1.0 mm, two of 3.0 mm for the shell's tabs. **The drawing does not
# number the holes.** The numbers here follow from its front view and the pins' right angle (the higher a contact, the farther
# its hole from the panel), so they are DERIVED: the first socket is rung out before it is soldered (parts.md).
# Origin between the tabs; the panel is toward +Y.
M8_HOLES = {"1": (-1.56, -0.9), "5": (1.56, -0.9), "6": (0.0, 0.0), "2": (-1.56, 0.9), "4": (1.56, 0.9), "3": (0.0, 1.8)}


def m8_footprint_text() -> str:
    pads = [_hole(n, x, y, 1.0, 1.4) for n, (x, y) in sorted(M8_HOLES.items())]
    pads += [_hole("SH", x, 0.0, 3.0, 4.0) for x in (-6.25, 6.25)]
    return _footprint("M8AS-06PFFR-SF8001", "Amphenol LTW M8 socket, 6 contacts, right angle, sheet 2; hole numbers derived",
                      "through_hole", (-6.4, -3.0, 6.4, 9.0), pads, ears=1.6)  # the tabs' pads reach past the body


def ppti_footprint_text() -> str:
    """Wuerth's recommended land pattern: six pads of 1.12 x 0.96 mm, the columns 9.14 mm apart, 2.54 mm pitch."""
    f = hub_lib._fmt
    at = {"1": (-4.57, -2.54), "2": (-4.57, 0.0), "3": (-4.57, 2.54), "4": (4.57, 2.54), "5": (4.57, 0.0), "6": (4.57, -2.54)}
    pads = [f'\t(pad "{n}" smd rect\n\t\t(at {f(x)} {f(y)})\n\t\t(size 1.12 0.96)\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n\t)'
            for n, (x, y) in at.items()]
    return _footprint("T_Wuerth_WE-PPTI_1006", "Wuerth WE-PPTI size 1006, recommended land pattern", "smd",
                      (-5.1, -3.37, 5.1, 3.37), pads)


def choke_footprint_text() -> str:
    """TDK's recommended land pattern: four pads, 14.0 mm over all, 7.6 mm between the columns, 2.7 mm high, the rows 5.2 mm apart."""
    f = hub_lib._fmt
    at = {"1": (-5.4, -2.6), "2": (-5.4, 2.6), "3": (5.4, 2.6), "4": (5.4, -2.6)}
    pads = [f'\t(pad "{n}" smd rect\n\t\t(at {f(x)} {f(y)})\n\t\t(size 3.2 2.7)\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n\t)'
            for n, (x, y) in at.items()]
    return _footprint("L_TDK_ACM12V", "TDK ACM12V common-mode choke, 12 x 11 x 6 mm, recommended land pattern", "smd",
                      (-6.15, -5.65, 6.15, 5.65), pads)


def tic_footprint_text() -> str:
    """Pololu's drawing, page 3, seen from above, origin at the board's middle: ten holes at the left, 2.54 mm apart, six at the right,
    3.50 mm apart, two for M2 screws. The small holes beside the six are not used."""
    w, h = 38.1, 26.7
    pads = [_hole(str(i + 1), 1.27 - w / 2, 1.27 + 2.54 * i - h / 2, 1.02, 1.7) for i in range(10)]
    pads += [_hole(str(i + 11), w / 2 - 3.81, h / 2 - 19.25 + 3.5 * i, 1.4, 2.2) for i in range(6)]
    f = hub_lib._fmt
    pads += [f'\t(pad "" np_thru_hole circle\n\t\t(at {f(x)} {f(y)})\n\t\t(size 2.2 2.2)\n\t\t(drill 2.2)\n\t\t(layers "*.Cu" "*.Mask")\n\t)'
             for x, y in ((w / 2 - 2.5, 2.5 - h / 2), (5.1 - w / 2, h / 2 - 2.5))]
    return _footprint("Pololu_Tic_T500", "Pololu Tic T500 (3135) on pins, 38.1 x 26.7 mm", "through_hole", (-w / 2, -h / 2 - 1.4, w / 2, h / 2), pads)


def footprints() -> dict[str, str]:
    copied = {"HFBR_ST": hub_lib.hfbr_footprint_text(), "C_0402_1005Metric_RPiWide": hub_lib.rpi_cap_footprint_text(),
              "L_Abracon_AOTA-B201610": hub_lib.rpi_inductor_footprint_text()}
    out = {f"{k}.kicad_mod": v.replace("wl-xmultitap-gen", "wl-xgaze-gen") for k, v in copied.items()}
    out["M8AS-06PFFR-SF8001.kicad_mod"] = m8_footprint_text()
    out["L_TDK_ACM12V.kicad_mod"] = choke_footprint_text()
    out["Pololu_Tic_T500.kicad_mod"] = tic_footprint_text()
    out["T_Wuerth_WE-PPTI_1006.kicad_mod"] = ppti_footprint_text()
    return out


def library() -> dict[Path, str]:
    out = {LIBDIR / f"{LIB}.kicad_sym": library_text()}
    out.update({LIBDIR / f"{LIB}.pretty" / k: v for k, v in footprints().items()})
    out.update({LIBDIR / f"{LIB}.3dshapes" / f"{k}.step": v for k, v in box_models.bodies().items()})
    return out


# --- Part numbers. Resistors: Yageo RC, 1 %; where a sheet asks 0.1 %, Yageo RT. Capacitors: Murata and TDK, X7R or C0G.
_CAPS = {
    ("100n", C0402): ("GRM155R71C104KA88D", "Murata Electronics"), ("100n", C0603): ("GCM188R71H104KA57D", "Murata Electronics"),
    ("47n", C0603): ("GCM188R71H473KA55D", "Murata Electronics"), ("470n", C0603): ("GCM188R71E474KA64D", "Murata Electronics"),
    ("1u", C0603): ("GCM188R71E105KA64D", "Murata Electronics"), ("10u", C0805): ("GRM21BZ71C106KE15L", "Murata Electronics"),
    ("4.7u", C0402): ("ZRB15XR61A475ME01D", "Murata Electronics"),
    ("4.7u", f"{LIB}:C_0402_1005Metric_RPiWide"): ("ZRB15XR61A475ME01D", "Murata Electronics"),
    ("22u 10V", C1210): ("GCM32ER71A226KE12L", "Murata Electronics"), ("22u 25V", C1210): ("GRM32ER71E226KE15L", "Murata Electronics"),
    ("100n C0G 5%", C1206): ("C3216C0G1H104J160AA", "TDK Corporation"),
    ("10n C0G", C0603): ("GRM1885C1H103JA01D", "Murata Electronics"), ("1n C0G", C0603): ("GRM1885C1H102JA01D", "Murata Electronics"),
    ("15p", C0402): ("GRM1555C1H150JA01D", "Murata Electronics"), ("22p", C0603): ("GCM1885C1H220JA16D", "Murata Electronics"),
}
#: Soft ends (TDK's "soft termination"), 50 V, X7R: the only ceramics that may stand across 24 V.
SOFT = {("4.7u 50V soft", C1206): ("CGA5L3X7R1H475K160AE", "TDK Corporation"),
        ("1u 50V soft", C0805): ("CGA4J3X7R1H105K125AE", "TDK Corporation"),
        ("100n 50V soft", C0603): ("CGA3E2X7R1H104K080AE", "TDK Corporation")}
BULK = ("1000u 35V", "Capacitor_THT:CP_Radial_D12.5mm_P5.00mm", "EKYA350ELL102MK20S", "Chemi-Con")
_COILS = {("10u", "Inductor_SMD:L_Bourns_SRP5030T"): ("SRP5030T-100M", "Bourns Inc."),
          ("2.2u", "Inductor_SMD:L_Bourns_SRP5030T"): ("SRP5030T-2R2M", "Bourns Inc."),
          ("22u", "Inductor_SMD:L_Bourns_SRP6060FA"): ("SRP6060FA-220M", "Bourns Inc.")}


def resistor_mpn(value: str, footprint: str, tolerance: str = "1%") -> str:
    code = hub_common._r_code(value)
    if (value, footprint) == ("0.51", R2010):
        return "CRM2010-FX-R510ELF"  # Yageo's RC series has none this small
    if tolerance == "0.1%":
        return {R0603: "RT0603BRD07{}L"}[footprint].format(code)
    return {R0603: "RC0603FR-07{}L", R0402: "RC0402FR-07{}L", "Resistor_SMD:R_1206_3216Metric": "RC1206FR-07{}L", R2010: "RC2010FK-07{}L", R2512: "CRM2512-FX-{}ELF"}[footprint].format(code.removeprefix("0").ljust(4, "0") if footprint == R2512 else code)  # Bourns writes four signs: 1R00, R510


class BoxSheet(hub_common.Sheet):
    def __init__(self, project: str, index: int, instance_path_prefix: str | None = None) -> None:
        super().__init__(project, index, instance_path_prefix)
        self.number = index  # nets are one namespace over all sheets
        self.sch.ref_counters.update({p: 100 * index for p in ("F", "T", "JP", "K")})  # else two sheets would each have an F1
        if index == 9:  # the lamps' sheet before it has more than a hundred resistors
            self.sch.ref_counters["R"] = 940

    def bought(self, lib: str, sym: str, value: str, nets: dict, footprint: str, prefix: str, mpn: str, maker: str,
               **more) -> str:
        """A part with its number and maker, as PCBWay's turnkey order needs it."""
        note, tol = more.pop("note", None), more.pop("tol", None)
        props = {"MPN": mpn, "Manufacturer": maker, **({"Tolerance": tol} if tol else {}), **({"Note": note} if note else {})}
        return self.part(lib, sym, value, nets, footprint, prefix, props, **more)

    def own(self, part: Part, nets: dict, mpn: str, maker: str, value: str | None = None, **more) -> str:
        fp = part.footprint.replace("wl-xmultitap:", f"{LIB}:")
        # without a footprint: on the case, joined by wires. KiCad would drop it from the netlist if it were marked "not on the board"
        return self.bought(LIB, part.name, value or mpn, nets, fp, part.ref, mpn, maker, **more)

    def r(self, value, a, b, footprint=R0603, props=None, dnp=False):
        tol = (props or {}).get("Tolerance", "1%")
        mpn = resistor_mpn(value, footprint, tol)
        p = {"MPN": mpn, "Manufacturer": "Bourns Inc." if mpn.startswith("CRM") else "YAGEO", "Tolerance": tol, **(props or {})}
        return super().r(value, a, b, footprint, p, dnp)

    def r01(self, value, a, b):
        return self.r(value, a, b, props={"Tolerance": "0.1%"})

    def c(self, value, a, b, footprint=C0603, props=None):
        assert not any(n in V24 or n.startswith("24VM_") for n in (a, b)), f"{value} on {a}/{b}: a ceramic across 24 V has soft ends, c24()"
        mpn, maker = _CAPS[(value, footprint)]
        return super().c(value, a, b, footprint, {"MPN": mpn, "Manufacturer": maker})

    def c24(self, value, a, b, footprint):
        """Always two in series, each good for the whole 24 V: one that fails leaves the other, so no single ceramic can heat. At 12 V each keeps 79 %."""
        assert {a, b} & V24
        mpn, maker = SOFT[(value, footprint)]
        mid = self.middle(a)
        return [super(BoxSheet, self).c(value, x, y, footprint, {"MPN": mpn, "Manufacturer": maker}) for x, y in ((a, mid), (mid, b))]

    def middle(self, net: str) -> str:
        """The point between two parts in series across 24 V."""
        self.middles = getattr(self, "middles", 0) + 1
        return f"24VM_{self.number}_{self.middles}"

    def l(self, value, a, b, footprint, props=None):
        mpn, maker = _COILS[(value, footprint)]
        return super().l(value, a, b, footprint, {"MPN": mpn, "Manufacturer": maker})

    def tp(self, net: str) -> str:
        return self.part("Connector", "TestPoint", net, {"1": net}, "TestPoint:TestPoint_Pad_D1.5mm", "TP")

    def tvs(self, sym: str, a: str, b: str, mpn: str) -> str:
        fp = "Diode_SMD:D_SMC" if mpn.startswith("5.0SMDJ") else "Diode_SMD:D_SMA"
        maker = "Bourns Inc." if mpn.startswith("5.0SMDJ") else "Vishay General Semiconductor"
        # one-way types are drawn as a Zener diode: pin 1 the cathode, at the line `a`
        return self.bought("Device", sym, mpn, {"1": a, "2": b}, fp, "D", mpn, maker)

    def below(self, net: str) -> str:
        """A Schottky that catches a lead's swing under 0 V."""
        return self.bought("Device", "D_Schottky", "PMEG6030EP", {"1": net, "2": "GND"}, "Diode_SMD:D_SOD-128", "D", "PMEG6030EP", "Nexperia USA Inc.")

    def ahead(self, a: str, b: str) -> str:
        """A Schottky in the way: what stands behind it keeps its charge while a short empties the supply before it."""
        return self.bought("Device", "D_Schottky", "PMEG6030EP", {"1": b, "2": a}, "Diode_SMD:D_SOD-128", "D", "PMEG6030EP", "Nexperia USA Inc.")

    def esd(self, a: str, b: str, to: str) -> str:
        """TI's two 24 V static clamps in one SOT-23, right at a connector: 3 pF, so no edge notices them."""
        return self.own(hub_lib.ESD2CAN24, {"1": a, "2": b, "3": to}, "ESD2CAN24DBZRQ1", "Texas Instruments")

    def gate(self, sym: str, nets: dict, mpn: str, rail: str = "+3V3", maker: str = "Texas Instruments", fp: str = SOT235,
             lib: str = "74xGxx") -> str:
        ref = self.bought(lib, sym, mpn, nets, fp, "U", mpn, maker)
        self.c("100n", rail, "GND")
        return ref

    def inverter(self, a: str, y: str) -> str:
        return self.gate("74LVC1G14", {"1": None, "2": a, "3": "GND", "4": y, "5": "+3V3"}, "SN74LVC1G14DBVR")

    def and2(self, a: str, b: str, y: str) -> str:
        return self.gate("74LVC1G08", {"1": a, "2": b, "3": "GND", "4": y, "5": "+3V3"}, "SN74LVC1G08DBVR")

    def and3(self, a: str, b: str, c: str, y: str) -> str:
        return self.gate("74LVC1G11", {"1": a, "3": b, "6": c, "2": "GND", "4": y, "5": "+3V3"}, "SN74LVC1G11DBVR", fp=SOT236)

    def and2_5v(self, a: str, b: str, y: str, rail: str = "+5V") -> str:
        """Out of 5 V, in from 3.3 V: its inputs read 2.0 V as high."""
        return self.gate("74AHCT1G08", {"1": a, "2": b, "3": "GND", "4": y, "5": rail}, "SN74AHCT1G08DBVR", rail=rail)

    def guard(self, alive: str, ok: str, out: str) -> str:
        """WELFARE. `out` is high only while `ok` is high and `alive` has had a rising edge in the last 25 to 41 ms: 1.0 to 1.1 x 332k x 100n,
        the capacitor -10/+10 % and 15 % less when hot or cold. What level `alive` rests at makes no difference
        after that; but `ok` coming up while `alive` is high gives one such pulse too (SCES586E, pin table). 8.2k hold `out` low without 3.3 V."""
        name = out.replace("GUARD_", "G")
        ref = self.own(LVC1G123, {"1": "GND", "2": alive, "3": ok, "4": "GND", "5": out, "6": f"{name}_C", "7": f"{name}_RC", "8": "+3V3"},
                       "SN74LVC1G123DCUR", "Texas Instruments")
        self.c("100n", "+3V3", "GND")
        self.r("332k", "+3V3", f"{name}_RC")
        self.c("100n", f"{name}_RC", f"{name}_C")
        self.r("8.2k", out, "GND")
        self.tp(out)
        return ref

    def compare(self, plus: str, minus: str, out: str) -> str:
        ref = self.bought("Comparator", "TLV7041DBV", "TLV7041", {"1": out, "2": "GND", "3": plus, "4": minus, "5": "+3V3"}, SOT235, "U",
                          "TLV7041DBVR", "Texas Instruments")
        self.c("100n", "+3V3", "GND")
        return ref

    def switch(self, vin: str, on: str, out: str, flag_n: str, limit: str, latch: str = "", lifted: bool = False) -> str:
        """TPS1H200A: high-side switch that limits at 2000 / R amperes (+-15 %) and tries again each second; with
        `latch`, a capacitor, it holds for 322 ms per uF, then stays off until its input has been low. Its input has a pull-down inside.
        Both inputs pass 10 k: they bear no more than the chip's own supply (TI p.4), and that may be gone while a gate or the 5 V is there.
        `lifted`: where a short can pull the supply under 0 V, TI's network in the ground pin too, 1 k beside a diode; so the chip bears -36 V."""
        cl = f"{out}_CL"
        ground, awake = "GND", f"{out}_AWAKE"
        self.r("10k", "+5V", awake)
        if on == "+5V":
            on = awake
        else:
            self.r("10k", on, f"{out}_ASK")
            on = f"{out}_ASK"
        if lifted:
            ground = f"{out}_LIFT"
            self.r("1k", ground, "GND")
            self.flag(ground)
            self.bought("Device", "D_Schottky", "PMEG6030EP", {"1": "GND", "2": ground}, "Diode_SMD:D_SOD-128", "D", "PMEG6030EP", "Nexperia USA Inc.")
        ref = self.own(TPS1H200A, {"8": vin, "1": on, "2": awake, "5": f"{out}_RETRY", "4": cl, "7": out, "3": flag_n, "6": ground, "9": ground},
                       "TPS1H200AQDGNRQ1", "Texas Instruments")
        if vin in ("+24V", "+24V_LM"):  # branches that several chips share: each has a pair of its own at its pin
            self.c24("1u 50V soft", vin, "GND", C0805)
        elif vin == "+15V":
            self.c("1u", vin, "GND")
        self.c(latch, f"{out}_RETRY", ground) if latch else self.r("100k", "+5V", f"{out}_RETRY")
        self.r(limit, cl, ground)
        self.r("10k", "+3V3", flag_n)
        return ref

    def damper(self, net: str, name: str, ohms: str, pairs: int) -> None:
        """What keeps a lead's swing down: pairs of 4.7 uF, 1.6 uF left of each at 24 V, behind one resistor. Ceramic, since a plug may be reversed."""
        self.r(ohms, net, name, R2010)
        for _ in range(pairs):
            self.c24("4.7u 50V soft", name, "GND", C1206)

    def xh(self, value: str, nets: tuple[str | None, ...]) -> str:
        n = len(nets)
        return self.bought("Connector_Generic", f"Conn_01x{n:02d}", value, {str(i + 1): net for i, net in enumerate(nets)},
                           f"Connector_JST:JST_XH_B{n}B-XH-A_1x{n:02d}_P2.50mm_Vertical", "J", f"B{n}B-XH-A", "JST")

    def plug(self, value: str, family: str, nets: tuple[str | None, ...]) -> str:
        """Every lead inside the case has a family of its own, so that none fits another's socket. By the drawings; UNVERIFIED until tried by hand."""
        n = len(nets)
        fp, mpn, maker = {
            "Micro-Fit": ("Connector_Molex:Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical", "43045-0412", "Molex"),
            "PicoBlade": ("Connector_Molex:Molex_PicoBlade_53047-0210_1x02_P1.25mm_Vertical", "53047-0210", "Molex"),
            "PH": ("Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", "B2B-PH-K-S", "JST"),
            "VH": ("Connector_JST:JST_VH_B4P-VH_1x04_P3.96mm_Vertical", "B4P-VH", "JST"),
            "MSTB": ("Connector_Phoenix_MSTB:PhoenixContact_MSTBA_2,5_4-G-5,08_1x04_P5.08mm_Horizontal", "1757268", "Phoenix Contact"),
        }[family]
        assert n == {"Micro-Fit": 4, "PicoBlade": 2, "PH": 2, "VH": 4, "MSTB": 4}[family]
        return self.bought("Connector_Generic", f"Conn_01x{n:02d}", value, {str(i + 1): net for i, net in enumerate(nets)}, fp, "J", mpn, maker)

    def from_afar(self, wire: str, inside: str, ohms: str = "10k", strong: bool = False) -> None:
        """A wire that a loose strand or another board's fault could put on 15 or 24 V: 10 k, then two diodes to the rails, so 2 mA at most come in. An output of ours: 1 k.
        `strong`: one of 0.75 W, where 24 V could stand there for good."""
        self.r(ohms, wire, inside, *(("Resistor_SMD:R_1206_3216Metric", {"MPN": "CRCW12061K00FKEAHP", "Manufacturer": "Vishay Dale"}) if strong else ()))
        self.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": inside, "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")

    def dual(self, part: Part, nets: dict, mpn: str) -> str:
        ref = self.own(part, nets, mpn, "Texas Instruments")
        self.c("100n", "+3V3", "GND")
        return ref

    def fuse(self, a: str, b: str) -> str:
        """The resettable fuse in every line that leaves for a camera (Bourns, 60 V, holds 50 mA, 2.8 to 20 Ohm)."""
        return self.bought("Device", "Polyfuse", "50mA 60V", {"1": a, "2": b}, "Fuse:Fuse_1206_3216Metric", "F",
                           "MF-NSMF005/60X-2", "Bourns Inc.")
