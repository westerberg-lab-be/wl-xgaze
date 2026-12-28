"""The limit board's rules, in the two files KiCad reads: net classes and least sizes in limit.kicad_pro, the rest in limit.kicad_dru. gen_limit.py writes both. WELFARE ITEM 2.

Same method and same fabricator's figures as the eye box's box_rules.py. The lamp's current, 1.4 A at most for long, lies in filled areas; its class is the width of the taps.
"""

from __future__ import annotations

import re

LEAST = {"min_clearance": 0.15, "min_track_width": 0.15, "min_copper_edge_clearance": 0.5, "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
         "min_via_annular_width": 0.15, "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_silk_clearance": 0.0, "min_text_height": 0.8, "min_text_thickness": 0.08}
#: class -> (track, via, drill, nets as a regular expression, what it carries)
CLASSES = {
    "LAMP": (0.8, 0.8, 0.4, r"LED_(DRV|K)|DAMP\d", "the lamp's current: 1.4 A for long, more for microseconds"),
    "TAP": (0.25, 0.5, 0.2, r"LED_(A|S|M)", "the lamp's current too, but all of it in filled areas (a test holds that); tracks of these nets only lead to what measures"),
    "DRIVER": (0.8, 0.8, 0.4, r"E15V_(SW|FWD|COOL)|DRV_15V", "what the lamp's driver takes: 1.4 A"),
    "CROWBAR": (0.8, 0.8, 0.4, r"E15V_LATCH|CROW", "amperes for microseconds, then 1 A until the fuse opens"),
    "INPUT": (0.4, 0.6, 0.3, r"E15V_IN", "the same 1 A at worst, and it must fit a pin of 0.65 mm pitch"),
    "SHIELD": (0.8, 0.8, 0.4, r"CHASSIS", "the cable's shield, to the case by one screw"),
    "SUPPLY": (0.3, 0.6, 0.3, r"\+(3V3|10V5)|E15V_IN_CMID\d", "milliamperes"),
}
DEFAULT = (0.2, 0.5, 0.2)


def class_of(net: str) -> str:
    return next((name for name, (*_, nets, _) in CLASSES.items() if re.fullmatch(nets, net)), "Default")


def settings(nets: list[str]) -> dict:
    """net_settings of limit.kicad_pro: each net's class by its name."""
    def one(name: str, track: float, via: float, drill: float, rank: int) -> dict:
        return {"name": name, "clearance": 0.15, "track_width": track, "via_diameter": via, "via_drill": drill, "priority": rank}

    return {"classes": [one("Default", *DEFAULT, 2147483647), *(one(n, *c[:3], i) for i, (n, c) in enumerate(CLASSES.items()))],
            "meta": {"version": 4}, "netclass_assignments": None,
            "netclass_patterns": [{"netclass": class_of(n), "pattern": n} for n in sorted(nets) if class_of(n) != "Default"]}


DRU = """(version 1)
# KiCad's report doesn't say which rules it read. This one warns on the first screw hole, so a report without it was made without this file.
(rule "limit.kicad_dru in force"
  (condition "A.Reference == 'MH1' && A.Type == 'Pad'")
  (constraint assertion "A.Reference != 'MH1'")
  (severity warning))
# Metal of a screw's head and of a standoff: 7 mm across, 0.2 of play. Copper there could touch the case.
(rule "under the screws"
  (condition "A.Reference == 'MH*' && B.Type != 'Footprint'")
  (constraint hole_clearance (min 2.2mm)))
# The board measures the lamp's current in the LED's plus. 15 V that touched it would go round the limiter: up to 90 W/m2 for 0.15 s (SIMULATED), the box's switch ends it.
(rule "15 V by the LED's plus"
  (condition "A.NetClass == 'TAP' && (B.NetClass == 'DRIVER' || B.NetClass == 'CROWBAR' || B.NetClass == 'INPUT')")
  (constraint clearance (min 1.0mm)))
# The case and our 0 V meet nowhere on this board. The static clamp's own pins stand closer.
(rule "case gap"
  (condition "A.NetClass == 'SHIELD' && B.NetClass != 'SHIELD' && !A.intersectsCourtyard('D101') && !B.intersectsCourtyard('D101')")
  (constraint clearance (min 0.4mm)))
"""
