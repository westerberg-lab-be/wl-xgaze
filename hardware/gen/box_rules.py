"""The main board's rules, in the two files KiCad reads: net classes and least sizes in box.kicad_pro, the rest in box.kicad_dru. gen_box.py writes both.

Widths are for copper of 35 um, outer layers, 20 K warmer (IPC-2221's formula, COMPUTED): 0.5 mm carries 2 A, 2.6 mm 6.4 A. What carries more than a
class's width bears lies in filled areas; the class is then the width of the taps to its pins.
"""

from __future__ import annotations

import re

# the fabricator's least, with room: 0.10 mm track and space, 0.15 mm drill, 0.15 mm ring (PCBWay's capabilities page, as wl-xmultitap read it on 2026-12-20)
LEAST = {"min_clearance": 0.15, "min_track_width": 0.15, "min_copper_edge_clearance": 0.5, "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
         "min_via_annular_width": 0.15, "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_silk_clearance": 0.0, "min_text_height": 0.8,
         "min_text_thickness": 0.08}
#: class -> (track, via, drill, nets as a regular expression, what it carries). The first that fits a net has it; the rest are Default.
CLASSES = {
    "ISLAND": (0.2, 0.6, 0.3, r"E[LR]_(CAMGND|ISO5V|RECT|S1|S2|BYP|EXP|EXP_I|EXP_P)", "the eye cameras' side of their isolators"),
    "INPUT": (1.0, 0.8, 0.4, r"24V_(RAW|F|IN|FET|HS|DAMP|LM_DAMP)|0V_RAW|\+24V|\+24V_LM", "up to 6.4 A, in filled areas"),
    "LED": (0.8, 0.8, 0.4, r"LED_A|LED_K", "WELFARE item 2: the eye lamp's pair, 1.4 A; its own class, for what must keep off it"),
    "LAMP": (0.8, 0.8, 0.4, r"LAMP_B\d_(SW24V|OUT24V|S24V|R24V|24V)", "0.98 A held, 2.3 at the first limit"),
    "MOTOR": (0.6, 0.6, 0.3, r"MOTOR_(24V|M24V)|BRAKE\d|M\d_[AB]\d", "0.5 A a phase, 1.6 at the limit"),
    "CAMERA": (0.5, 0.6, 0.3, r"CAM\d_(F24V|SW24V|24V)", "0.57 A at the limit"),
    "SWITCHED": (0.6, 0.6, 0.3, r"(5V|15V)_SW|24V_[SDB](5|15)|MCU_VREG_LX", "the converters' own, short"),
    "SUPPLY": (0.4, 0.6, 0.3, r"\+(3V3|5V|15V|1V1)|E15V_(SW|LATCH)|TX_\w+_[AK]|RX_\w+_VCC", "up to 1.4 A, in filled areas"),
    "QUIET": (0.2, 0.5, 0.2, r"LEVEL_(5V|BUF|F\d|OUT|RB)|LAMP_E_LEVEL|I_LED|I_LAMP_B\d|IMON24|LED_LIMIT_THR|DRIVER_TEMP|EXP_[LR]_RAW", "analog lines"),
}
DEFAULT = (0.2, 0.5, 0.2)
GAP = 2.0  # mm between an island and everything else, on every layer: against a ground loop, not against mains


def class_of(net: str) -> str:
    return next((name for name, (*_, nets, _) in CLASSES.items() if re.fullmatch(nets, net)), "Default")


def settings(nets: list[str]) -> dict:
    """net_settings of box.kicad_pro: each net's class by its name."""
    def one(name: str, track: float, via: float, drill: float, rank: int) -> dict:
        return {"name": name, "clearance": 0.15, "track_width": track, "via_diameter": via, "via_drill": drill, "priority": rank}

    return {"classes": [one("Default", *DEFAULT, 2147483647), *(one(n, *c[:3], i) for i, (n, c) in enumerate(CLASSES.items()))],
            "meta": {"version": 4}, "netclass_assignments": None,
            "netclass_patterns": [{"netclass": class_of(n), "pattern": n} for n in sorted(nets) if class_of(n) != "Default"]}


DRU = f"""(version 1)
# KiCad's report doesn't say which rules it read. This one warns on the first screw hole, so a report without it was made without this file.
(rule "box.kicad_dru in force"
  (condition "A.Reference == 'MH1' && A.Type == 'Pad'")
  (constraint assertion "A.Reference != 'MH1'")
  (severity warning))
# The input's outer transistor: the maker's own land leaves 0.14 mm between its gate and its source.
(rule "Q101 itself"
  (condition "A.Reference == 'Q101' && B.Reference == 'Q101'")
  (constraint clearance (min 0.13mm)))
# The eye cameras' 0 V and ours never meet: 2 mm on every layer, planes too. Pins that join nothing don't count. Each camera's island also keeps from the other's.
(rule "island gap"
  (condition "A.NetClass == 'ISLAND' && B.NetClass != 'ISLAND' && B.NetName != 'unconnected-*'")
  (constraint clearance (min {GAP}mm)))
(rule "island gap, left to right"
  (condition "A.NetName == 'EL_*' && A.NetClass == 'ISLAND' && B.NetName == 'ER_*' && B.NetClass == 'ISLAND'")
  (constraint clearance (min {GAP}mm)))
# Both cameras' lines and ours share the plate's plug: at its pins the gap is the plug's own, as in the cable behind it.
(rule "at the plate's plug"
  (condition "A.NetClass == 'ISLAND' && (A.intersectsCourtyard('J701') || B.intersectsCourtyard('J701'))")
  (constraint clearance (min 0.3mm)))
# The two static clamps from a camera's lines to the case: the gap inside the part is the part's own.
(rule "clamps themselves"
  (condition "(A.Reference == 'D608' && B.Reference == 'D608') || (A.Reference == 'D613' && B.Reference == 'D613')")
  (constraint clearance (min 0.3mm)))
# WELFARE item 2: 15 or 24 V on the eye lamp's LED goes round its limiter, about 90 W/m2 and more. 1 mm to every supply, and to what stands at half of one.
(rule "off the lamp's pair"
  (condition "A.NetClass == 'LED' && (B.NetClass == 'INPUT' || B.NetClass == 'LAMP' || B.NetClass == 'MOTOR' || B.NetClass == 'CAMERA' || B.NetClass == 'SWITCHED' || B.NetClass == 'SUPPLY' || B.NetName == '24VM_*' || B.NetName == 'E15V_FEED' || B.NetName == 'LEVEL_15V' || B.NetName == '*24V*_LIFT')")
  (constraint clearance (min 1.0mm)))
# Lines that carry a voltage as such keep off the converters' switching copper.
(rule "quiet lines"
  (condition "A.NetClass == 'QUIET' && B.NetClass == 'SWITCHED'")
  (constraint clearance (min 1.0mm)))
# Metal of a screw's head and of a standoff: 7 mm across, 0.2 of play. Copper there could touch the case.
(rule "under the screws"
  (condition "A.Reference == 'MH*' && B.Type != 'Footprint'")
  (constraint hole_clearance (min 2.2mm)))
"""
