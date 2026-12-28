"""The symbols and footprints of the eye box's PC adapter that KiCad 10.0.5 lacks, written into
hardware/adapter/lib/ by gen_adapter.py.

- CP2105: no symbol in KiCad's library. Pins from Silicon Labs' data sheet, Rev. 1.2, Table 7 and
  Figure 2; its QFN-24 land pattern (Table 9) is KiCad's stock footprint named below.
- HFBR-1414TZ, HFBR-2412TZ: wl-xmultitap's pin tables (hub_lib.py, unchanged), with the footprint
  below in place of theirs, which has no silkscreen and draws its body at pin 1.
- HFBR_ST: Broadcom AV02-0176EN, the package drawing on p. 10. Two columns of four pins on 2.54 mm.
  Seen from above with the port to the right, pins 1-4 run down the back column and 8-5 down the
  front one. The origin is on the port's axis at the back column; +X points out of the port. The
  body's face, which meets the end plate, is at x = +8.89.
- AO3400A: KiCad's symbol derives from another in a way the copied kicad_sch.py cannot flatten.
- TPS22919DCK: KiCad's symbol types the discharge pin QOD as an output, and the data sheet's own way
  to use it (SLVSEN5B section 5: tied straight to VOUT) then fails the rule check.
- TLV803E_R: the supply supervisor with pin 1 = RESET, as on the eye box's main board; TI SLVSES2J, Figure 6-3.
- L_Bourns_SRP3212A: wl-xmultitap's, from Bourns' recommended layout (hub_lib.py, unchanged).
"""

from __future__ import annotations

import dataclasses

import adapter_bodies
import hub_lib
from hub_lib import BI, IN, NC, OC, OUT, PAS, PI, PO, Part, _fmt, _head, _n, _rect

LIB = "eye-box-adapter"
QFN24 = "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias"

CP2105 = Part(
    "CP2105", "U", QFN24, "USB 2.0 full-speed to two UARTs, QFN-24", "Silicon Labs CP2105 Rev. 1.2, Table 7",
    left=(_n("7", "REGIN", PI), _n("8", "VBUS", IN), _n("6", "VDD", PO), _n("5", "VIO", PI), None,
          _n("3", "D+", BI), _n("4", "D-", BI), None, _n("9", "~{RST}", BI), _n("16", "VPP", PAS), None,
          _n("2", "GND", PI), _n("25", "EP", PAS)),
    right=(_n("13", "TXD_ECI", OUT), _n("12", "RXD_ECI", IN), _n("11", "RTS_ECI", OUT), _n("10", "CTS_ECI", IN),
           _n("17", "SUSPEND_ECI", OUT), _n("15", "GPIO0_ECI", BI), _n("14", "GPIO1_ECI", BI), None,
           _n("21", "TXD_SCI", OUT), _n("20", "RXD_SCI", IN), _n("19", "RTS_SCI", OUT), _n("18", "CTS_SCI", IN),
           _n("1", "SUSPEND_SCI", OUT), _n("24", "GPIO0_SCI", BI), _n("23", "GPIO1_SCI", BI),
           _n("22", "GPIO2_SCI", BI)),
)
AO3400A = Part(
    "AO3400A", "Q", "Package_TO_SOT_SMD:SOT-23", "N-channel MOSFET, 30 V, specified at a 2.5 V gate, SOT-23",
    "Alpha & Omega AO3400A, p. 1", left=(_n("1", "G", IN), None), right=(_n("3", "D", PAS), _n("2", "S", PAS)),
)
TPS22919 = Part(
    "TPS22919DCK", "U", "Package_TO_SOT_SMD:SOT-363_SC-70-6", "5.5 V, 1.5 A load switch, controlled rise, SC-70-6",
    "TI SLVSEN5B, section 5", left=(_n("1", "IN", PI), _n("3", "ON", IN), None, _n("2", "GND", PI)),
    right=(_n("6", "VOUT", PO), _n("5", "QOD", PAS), None, _n("4", "NC", NC)),
)
TLV803E_R = Part(
    "TLV803E_R", "U", "Package_TO_SOT_SMD:SOT-23", "Supply supervisor, open drain, active low, SOT-23, pin 1 = RESET",
    "TI SLVSES2J, Figure 6-3 (DBZ, pinout R)", left=(_n("3", "VDD", PI), _n("2", "GND", PI)), right=(_n("1", "RESET", OC),),
)
HFBR = [dataclasses.replace(p, footprint=f"{LIB}:HFBR_ST") for p in (hub_lib.HFBR_1414TZ, hub_lib.HFBR_2412TZ)]
PARTS = [CP2105, AO3400A, TPS22919, TLV803E_R, *HFBR]

BACK, FACE, HALF = -3.81, 8.89, 6.35  # the body, from the origin (12.7 mm deep and wide)
NOSE = FACE + 14.5                    # the ST port's end: 27.2 mm over all
PIN, HOLE = 1.8, 1.1                  # pad and drill; the drawing asks a hole of 1.02 mm or more


def hfbr_pads() -> dict[str, tuple[float, float]]:
    ys = [-3.81, -1.27, 1.27, 3.81]
    return {**{str(i + 1): (0.0, y) for i, y in enumerate(ys)}, **{str(8 - i): (2.54, y) for i, y in enumerate(ys)}}


def _line(x0, y0, x1, y1, layer="F.SilkS", width=0.15) -> str:
    return (f"\t(fp_line\n\t\t(start {_fmt(x0)} {_fmt(y0)})\n\t\t(end {_fmt(x1)} {_fmt(y1)})\n"
            f'\t\t(stroke\n\t\t\t(width {_fmt(width)})\n\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t)')


def hfbr_text() -> str:
    pads = [f'\t(pad "{n}" thru_hole {"rect" if n == "1" else "circle"}\n\t\t(at {_fmt(x)} {_fmt(y)})\n'
            f'\t\t(size {PIN} {PIN})\n\t\t(drill {HOLE})\n\t\t(layers "*.Cu" "*.Mask")\n\t)'
            for n, (x, y) in sorted(hfbr_pads().items())]
    s = 0.15  # the silkscreen line stands this far outside the body, and ends well short of its face
    end = 5.5
    return "\n".join([
        *_head("HFBR_ST", "Broadcom HFBR-x41xTZ, threaded ST port, 8 pins, AV02-0176EN p. 10", "fiber ST HFBR Broadcom",
               "through_hole", -HALF - 1.5, HALF + 1.5),
        _rect(BACK, -HALF, FACE, HALF, "F.Fab", 0.1),
        _rect(FACE, -4.9, NOSE, 4.9, "F.Fab", 0.1),
        _rect(BACK - 0.5, -HALF - 0.5, FACE, HALF + 0.5, "F.CrtYd", 0.05),
        _line(BACK - s, -HALF - s, end, -HALF - s), _line(BACK - s, HALF + s, end, HALF + s),
        _line(BACK - s, -HALF - s, BACK - s, HALF + s),
        *pads, "\t(embedded_fonts no)", _model("HFBR_ST"), ")", ""])


def _model(name: str) -> str:
    return (f'\t(model "${{KIPRJMOD}}/lib/{LIB}.3dshapes/{name}.step"\n\t\t(offset\n\t\t\t(xyz 0 0 0)\n\t\t)\n'
            "\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)")


def library() -> dict[str, str]:
    """Every library file, by its path under hardware/adapter/lib/."""
    body = "\n".join(hub_lib.symbol_text(p) for p in PARTS)
    return {
        f"{LIB}.kicad_sym": '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "eye-box-adapter-gen")\n'
                            f'\t(generator_version "10.0")\n{body}\n)\n',
        f"{LIB}.pretty/HFBR_ST.kicad_mod": hfbr_text(),
        f"{LIB}.pretty/L_Bourns_SRP3212A.kicad_mod": hub_lib.srp3212a_footprint_text().replace(
            "\t(embedded_fonts no)", "\t(embedded_fonts no)\n" + _model("L_Bourns_SRP3212A")),
        f"{LIB}.3dshapes/HFBR_ST.step": adapter_bodies.hfbr(BACK, FACE, HALF, hfbr_pads()),
        f"{LIB}.3dshapes/L_Bourns_SRP3212A.step": adapter_bodies.inductor(),
    }
