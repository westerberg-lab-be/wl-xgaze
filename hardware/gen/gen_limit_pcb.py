"""Writes hardware/limit/limit.kicad_pcb, not routed: outline, holes, every part at its place, the filled areas and the four-wire tracks. WELFARE ITEM 2.

The nets come from KiCad's own netlist of the drawing, the places from hardware/limit/places.json (place_limit.py). Run gen_limit.py first. route_limit.py routes from here.
"""

from __future__ import annotations

import json
import math
import re

import kicad_pcb as kp
from limit_net import LIMIT, Net
from place_limit import COVER, HOLES, H, W, labels

OWN = "${KIPRJMOD}/lib/wl-limit.3dshapes/"
#: Footprint -> body, where KiCad 10.0.5's library names one that it does not have
BODY = {"HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm": "${KICAD10_3DMODEL_DIR}/Package_SO.3dshapes/VSSOP-8_3x3mm_P0.65mm.step",
        "Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical": OWN + "Molex_43045-0412.step"}
OUTER = 0.6  # mm, copper to the board's edge


def _pts(x1: float, y1: float, x2: float, y2: float) -> list[tuple[float, float]]:
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def areas(b: kp.Board) -> list[tuple[str, str, list, int, bool]]:
    """(net, layer, outline, priority, solid at the pads). The lamp's current runs in these areas, not in tracks."""
    whole = _pts(OUTER, OUTER, W - OUTER, H - OUTER)
    out = [("GND", layer, whole, 0, False) for layer in ("F.Cu", "In1.Cu", "B.Cu")] + [("+3V3", "In2.Cu", whole, 0, False)]
    plus, minus = b.pad_pos("J5", "1")[1], b.pad_pos("J5", "2")[1]
    # LED minus, from the LED's plug to the driver's, on the second inner layer
    out.append(("LED_K", "In2.Cu", [(19.5, 33.0), (112.0, 33.0), (112.0, minus - 2.3), (122.0, minus - 2.3), (122.0, minus + 2.3), (115.5, minus + 2.3), (115.5, 36.5), (28.5, 36.5), (28.5, 43.0), (19.5, 43.0)], 5, True))
    # From the driver's plug along the left edge to the transistor's middle pin, on the same layer
    out.append(("LED_DRV", "In2.Cu", [(10.2, 43.0), (18.0, 43.0), (18.0, 27.0), (10.0, 27.0), (6.0, 23.0), (6.0, 13.0), (14.0, 5.0), (28.0, 5.0), (30.2, 7.2), (37.9, 7.2), (37.6, 1.0), (8.6, 1.0), (1.0, 8.6), (1.0, 37.4), (10.2, 37.4)], 5, True))
    # Copper of the drain lead round the heat switch, on three layers: the lead is the way by which the transistor's heat reaches it if its tab does not touch the wall
    d = b.pad_pos("Q101", "2")[0]
    for layer in ("F.Cu", "In1.Cu", "In2.Cu"):
        out.append(("LED_DRV", layer, [(d - 1.2, 1.0), (d + 1.2, 1.0), (d + 1.2, 4.4), (39.7, 4.4), (39.7, 8.3), (33.4, 8.3), (33.4, 4.4), (d - 1.2, 4.4)], 7, True))
    # The areas end at the middle of the two resistors' pads, so the four-wire tracks (`sense`) leave from the free inner side
    s1, m1, m2, a2 = (b.pad_pos(r, p)[0] for r, p in (("R103", "1"), ("R103", "2"), ("R104", "1"), ("R104", "2")))
    q = b.pad_pos("Q101", "3")[0] - 1.0
    out.append(("LED_S", "F.Cu", [(q, 1.0), (s1, 1.0), (s1, 13.0), (42.0, 13.0), (42.0, 5.0), (q, 5.0)], 5, True))
    out.append(("LED_M", "F.Cu", _pts(m1, 9.0, m2, 13.0), 5, True))
    out.append(("LED_A", "F.Cu", [(a2, 13.0), (a2, 1.0), (113.0, 1.0), (113.0, plus - 1.6), (115.0, plus - 1.6), (115.0, plus - 3.7), (117.3, plus - 3.7), (117.3, plus - 1.6), (121.6, plus - 1.6), (121.6, plus + 1.6), (117.5, plus + 1.6),
                                (117.5, 33.8), (109.8, 33.8), (109.8, 4.2), (66.5, 4.2), (66.5, 13.0)], 5, True))
    return out


def ways(b: kp.Board) -> list[tuple[str, str, float, list]]:
    """(net, layer, width, middle line): the lamp's current, 1.4 A, laid down before anything else is routed, so that no track or via of another net cuts the areas in two.
    Without it a trial left LED_S and LED_A joined by nothing but thin tracks, and LED_DRV through a neck of 0.6 mm."""
    def at(ref: str, pin: str) -> tuple[float, float]:
        return b.pad_pos(ref, pin)
    s, s1, m1, m2, a2 = at("Q101", "3"), at("R103", "1"), at("R103", "2"), at("R104", "1"), at("R104", "2")
    d, k, dk, a, dd = at("Q101", "2"), at("J5", "2"), at("J4", "6"), at("J5", "1"), at("J4", "2")
    return [("LED_S", "F.Cu", 2.2, [s, (43.6, s[1]), (43.6, s1[1]), s1]),
            ("LED_M", "F.Cu", 2.8, [m1, m2]),
            ("LED_A", "F.Cu", 2.4, [a2, (65.0, a2[1]), (65.0, 2.5), (111.4, 2.5), (111.4, a[1]), a]),
            ("LED_DRV", "In2.Cu", 2.4, [dd, (dd[0], 32.0), (3.4, 23.0), (3.4, 13.2), (13.6, 3.0), (29.4, 3.0), (32.3, 5.9), (d[0], 5.9), d]),
            ("LED_K", "In2.Cu", 2.6, [dk, (dk[0], 34.75), (113.75, 34.75), (113.75, k[1]), k])]


def helped(b: kp.Board) -> tuple[list[tuple[str, str, float, list]], list[tuple[str, tuple[float, float], float, float]]]:
    """Ways for what the router left open in one trial or another once the lamp's copper lay fixed, and room at the main plug: the long runs go on the second inner layer, in the +3V3 plane. (as `ways`), (net, via, size, drill)."""
    def at(ref: str, pin: str) -> tuple[float, float]:
        return b.pad_pos(ref, pin)
    y, left, right, up = 32.2, 54.0, 76.4, (50.0, 19.2)
    plug, tp, r1, q1, r5 = at("J1", "1"), at("TP301", "1"), at("R201", "1"), at("Q201", "2"), at("R205", "1")
    u, r3 = at("U307", "5"), at("R314", "1")
    lines = [("E15V_SW", "B.Cu", 1.2, [plug, (left, y)]), ("E15V_SW", "F.Cu", 0.8, [tp, (left, y - 0.2), (left, y), (left + 1.2, y)]),
             ("E15V_SW", "In2.Cu", 0.8, [(left, y), (right, y)]), ("E15V_SW", "F.Cu", 0.6, [r1, (right, y), q1]),
             ("E15V_SW", "In2.Cu", 0.8, [(left, y), (up[0] - 1.0, y - 6.0), (up[0] - 1.0, up[1] + 1.0), up]), ("E15V_SW", "F.Cu", 0.8, [up, r5]),
             ("HOT_OK", "F.Cu", 0.2, [u, (u[0], 8.9)]), ("HOT_OK", "In2.Cu", 0.2, [(u[0], 8.9), (u[0] + 1.6, 10.5), (r3[0] - 3.3, 10.5), (r3[0], 7.2)]), ("HOT_OK", "F.Cu", 0.2, [(r3[0], 7.2), r3])]
    up4, near_d = (59.4, 30.0), (73.0, 17.9)
    lines += [("E15V_LATCH", "B.Cu", 0.8, [at("J1", "4"), (59.4, 38.1), up4]), ("E15V_LATCH", "In2.Cu", 0.8, [up4, (71.5, 17.9), near_d]), ("E15V_LATCH", "F.Cu", 0.8, [near_d, at("D301", "2")])]
    # The heat switch stands inside the drain's copper: the ways out of its six pins, as a trial found them. Its 0 V and its supply leave that copper on the back
    (x0, y0), (x4, y4), (x5, y5), cap = at("U304", "2"), at("U304", "4"), at("U304", "5"), at("C312", "1")
    trip0, cool, trip1 = at("U304", "1"), at("U304", "3"), at("U304", "6")
    supply, zero, edge, set1 = (38.2, y5), (38.1, 6.6), (38.3, 8.9), (38.2, 4.7)
    lines += [("+3V3", "F.Cu", 0.2, [(x5, y5), supply]), ("+3V3", "B.Cu", 0.3, [supply, (37.9, y5), (36.5, 7.3), (36.5, cap[1])]), ("+3V3", "F.Cu", 0.3, [(36.5, cap[1]), cap]),
              ("GND", "F.Cu", 0.2, [(x0, y0), (36.3, y0), (36.8, y4), (x4, y4), (37.5, y4), (37.8, 6.7), (38.0, 6.7), zero]), ("GND", "B.Cu", 0.2, [zero, (38.3, 6.8), edge]),
              ("TRIP1", "F.Cu", 0.2, [trip1, (37.5, trip1[1]), set1]),
              ("TRIP0", "F.Cu", 0.2, [trip0, (35.4, trip0[1]), (34.7, 4.7), (33.0, 4.7)]), ("COOL_N", "F.Cu", 0.2, [cool, (35.4, cool[1]), (34.1, 5.1), (33.0, 5.1)])]
    # The plug to the main board: room beside each 0 V pin, so that its heat spokes on the outer layers find the pour; a track of another net went round pin 4 and left one
    lines += [("GND", layer, 0.4, [(x, y0 - 2.0), (x, y0 + 2.0)]) for p in ("2", "4", "6") for x, y0 in [at("J2", p)] for layer in ("F.Cu", "B.Cu")]
    return lines, [("E15V_SW", p, 0.8, 0.4) for p in ((left, y), (left + 1.2, y), (right, y), up)] + [("E15V_LATCH", p, 0.8, 0.4) for p in (up4, near_d)] + [
        ("+3V3", supply, 0.5, 0.2), ("+3V3", (36.5, cap[1]), 0.6, 0.3), ("GND", zero, 0.5, 0.2), ("GND", edge, 0.5, 0.2), ("TRIP1", set1, 0.5, 0.2)] + [("HOT_OK", p, 0.5, 0.2) for p in ((u[0], 8.9), (r3[0], 7.2))]


def through(code: int, at: tuple[float, float], size: float, drill: float) -> str:
    return (f'\t(via\n\t\t(at {kp._fmt(at[0])} {kp._fmt(at[1])})\n\t\t(size {size})\n\t\t(drill {drill})\n\t\t(layers "F.Cu" "B.Cu")\n\t\t(locked yes)\n'
            f'\t\t(net {code})\n\t\t(uuid "{kp.uid()}")\n\t)\n')


def sense(b: kp.Board) -> list[tuple[str, tuple[float, float], tuple[float, float]]]:
    """The four-wire measurement: each amplifier's two inputs go to the inner sides of its resistor's pads, by tracks that carry nothing else. (net, from, to)."""
    out = []
    for chip, r, left, right in (("U101", "R103", "LED_S", "LED_M"), ("U104", "R104", "LED_M", "LED_A")):
        for pin, pad, net, side in (("3", "1", left, 1), ("4", "2", right, -1)):
            (x, y), (px, py) = b.pad_pos(chip, pin), b.pad_pos(r, pad)
            out += [(net, (x, y), (x, py)), (net, (x, py), (px + side * 0.4, py))]
    return out


def track(code: int, a: tuple[float, float], b: tuple[float, float], width: float = 0.2, layer: str = "F.Cu") -> str:
    ends = f"(start {kp._fmt(a[0])} {kp._fmt(a[1])})\n\t\t(end {kp._fmt(b[0])} {kp._fmt(b[1])})"
    return f'\t(segment\n\t\t{ends}\n\t\t(width {width})\n\t\t(locked yes)\n\t\t(layer "{layer}")\n\t\t(net {code})\n\t\t(uuid "{kp.uid()}")\n\t)\n'


def zone(net: str, code: int, layer: str, pts: list, priority: int, solid: bool) -> str:
    body = " ".join(f"(xy {kp._fmt(x)} {kp._fmt(y)})" for x, y in pts)
    return (f'\t(zone\n\t\t(net {code})\n\t\t(net_name "{net}")\n\t\t(layer "{layer}")\n\t\t(uuid "{kp.uid()}")\n\t\t(name "{net} {layer}")\n\t\t(hatch edge 0.5)\n'
            f"\t\t(priority {priority})\n\t\t(connect_pads{' yes' if solid else ''}\n\t\t\t(clearance 0.2)\n\t\t)\n\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n"
            f"\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.4)\n\t\t\t(island_removal_mode 0)\n\t\t)\n"
            f"\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)\n")


def board(filled: bool = True, poured: bool = True) -> str:
    """`poured`: with 0 V on the outer layers too. The router gets the board without, so it ties every 0 V pin to the inner plane."""
    n = Net.read()
    at = json.loads((LIMIT / "places.json").read_text())
    assert set(at) == set(n.parts), f"places.json is not of this drawing: {sorted(set(at) ^ set(n.parts))[:10]}. Run place_limit.py"
    kp.seed_uuids("wl-xgaze/limit")
    b = kp.Board("limit", W, H, "limit.kicad_sch", copper_layers=4, silk_stroke_min=0.15)
    b.edge_poly(_pts(0, 0, W, H))
    pins: dict[str, dict[str, str]] = {}
    for (r, p), net in n.net.items():
        pins.setdefault(r, {})[p] = net
    for r in sorted(at):
        d, (x, y, rot) = n.parts[r], at[r]
        lib, mod = d["fp"].split(":")
        have = kp.footprint_pads(lib, mod)
        c = kp.footprint_courtyard_bbox(lib, mod) or (0, 0, 0, 0)
        mid = kp.place_point(x, y, rot, (c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
        b.place(lib, mod, r, d["value"], x, y, rot, {p: v for p, v in pins.get(r, {}).items() if p in have}, ref_at=mid, ref_angle=0, dnp=d["dnp"],
                sch_path=d["path"], sheetname=f"/{d['sheet']}/", sheetfile=f"{d['sheet']}.kicad_sch")
        body = next((b for k, b in BODY.items() if mod.startswith(k)), None)
        if body:
            b.footprints_text[-1], n_models = re.subn(r'\(model "[^"]*"', lambda _, to=body: f'(model "{to}"', b.footprints_text[-1])
            assert n_models == 1, mod
        size = min(0.8, max(0.3, (max(c[2] - c[0], c[3] - c[1])) / (len(r) + 1)))
        text = b.footprints_text[-1].replace('(layer "F.SilkS")', '(layer "F.Fab")', 1).replace("(font (size 0.8 0.8) (thickness 0.15))", f"(font (size {size:.2f} {size:.2f}) (thickness {size * 0.15:.3f}))", 1)
        more = "".join(f'\t\t(property "{k}" "{kp._escape(v)}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.Fab")\n\t\t\t(hide yes)\n\t\t\t(uuid "{kp.uid()}")\n'
                       "\t\t\t(effects (font (size 1 1) (thickness 0.15)))\n\t\t)\n" for k, v in d["fields"].items())
        b.footprints_text[-1] = text.replace("\t\t(path ", more + "\t\t(path ", 1)
    for i, (x, y) in enumerate(HOLES):
        b.place("MountingHole", "MountingHole_3.2mm_M3", f"MH{i + 1}", "M3", x, y, board_only=True)
        b.footprints_text[-1] = b.footprints_text[-1].replace('(layer "F.SilkS")', '(layer "F.Fab")', 1)
        b.keepout_poly([(x + 3.85 * math.cos(k * math.pi / 12), y + 3.85 * math.sin(k * math.pi / 12)) for k in range(24)], f"under the screw MH{i + 1}", ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"))
    for text, x, y, _ in labels(b.courtyards):
        b.silk_text(text, x, y, 1.0)
    text = b.render()
    if not filled:
        return text
    codes = {}
    for line in text.splitlines():
        if line.startswith("\t(net ") and line.endswith('")'):
            k, name = line[6:-2].split(' "', 1)
            codes[name] = int(k)
    end = text.rindex("\t(embedded_fonts no)")
    tracks = "".join(track(codes[net], p, q) for net, p, q in sense(b))
    tracks += "".join(track(codes[net], p, q, wide, layer) for net, layer, wide, line in [*ways(b), *helped(b)[0]] for p, q in zip(line, line[1:], strict=False) if p != q)
    tracks += "".join(through(codes[net], p, size, drill) for net, p, size, drill in helped(b)[1])
    return text[:end] + tracks + "".join(zone(net, codes[net], layer, pts, rank, solid) for net, layer, pts, rank, solid in areas(b) if poured or not (net == "GND" and layer != "In1.Cu")) + text[end:]


if __name__ == "__main__":
    (LIMIT / "limit.kicad_pcb").write_text(board())
    print("wrote limit.kicad_pcb, not routed", COVER)
