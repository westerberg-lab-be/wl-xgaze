"""The board of the eye box's PC adapter: outline, places, tracks, copper areas, print and rules.

The board slides into a bought case, Hammond 1455C801 (docs/hardware/adapter-parts.md, "The case"), so its outline
is the case's: 50 mm wide in the slots, with a 40 mm tongue at each end that reaches the end plate past
the plastic frame. The middle of the fiber ports and of the USB socket is the middle of the board's
width. x runs from the USB end to the fiber end, y down; millimeters.

Four layers: parts and most tracks on the front, some tracks on the back, two unbroken ground planes
between. The electronic fuse's own ground (RTN) has its own copper on the front and back and touches
GND nowhere: joining them would end the protection against a reversed supply (TI SLVSDG2G, layout).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import adapter_kicad
import kicad_pcb as kp
from adapter_lib import FACE
from adapter_route import F, LAYER, DRILL, VIA, Pad, Router
from adapter_schematic import NAME

TITLE, REVISION, DATE = "eye box USB adapter", "rev A", "2026-12-28"
LENGTH, WIDTH = 81.6, 50.0
TONGUE, SHOULDER = 40.0, 2.0          # the tongue's width, and how far it stands out
OVER = 0.3                            # the fiber ports' faces stand this far past the board's end
RAIL = 2.3                            # copper keeps this far from the edges that run in the slots
CLEAR_SIDE = 3.5                      # and the parts on the front this far (the screw channels overhang)
EDGE = 0.5
CLEARANCE, TRACK_MIN = 0.15, 0.15
AXIS = {"tx": 14.0, "rx": 36.0}       # the fiber ports' middles, 11 mm either side of the board's

#: Two stock footprints name a 3D body KiCad 10.0.5 does not ship; these are its own bodies of the same package.
BODIES = {"TSSOP-16-1EP_4.4x5mm_Pitch0.65mm_EP3.4x5mm.step": "HTSSOP-16-1EP_4.4x5mm_P0.65mm_EP3.4x5mm.step",
          "Texas_DRC0010J.step": "VSON-10-1EP_3x3mm_P0.5mm_EP1.65x2.4mm.step"}

PORT_X = round(LENGTH + OVER - FACE, 3)
AT: dict[str, tuple[float, float, float]] = {
    "usb": (3.675, 25.0, 270), "esd_data": (12.4, 25.0, 0), "esd_cc": (12.0, 29.6, 0),
    "cc1": (10.4, 32.6, 90), "cc2": (13.4, 32.6, 90),
    "tvs": (10.6, 18.1, 90), "in_1u": (13.0, 8.3, 90), "in_100n": (15.8, 8.1, 90),
    "fuse": (21.5, 11.5, 0),
    "ovp_top": (10.7, 12.65, 270), "ovp_mid": (13.7, 12.65, 90), "ovp_low": (16.7, 12.65, 270), "ovp_clamp": (15.0, 16.6, 0),
    "dvdt": (27.4, 11.6, 0), "ilim": (27.4, 13.4, 0),
    "buck_l": (33.4, 11.6, 90), "buck": (38.2, 11.4, 0), "buck_in": (35.6, 16.2, 270), "buck_in_b": (32.3, 16.2, 270), "buck_in_100n": (38.3, 15.2, 270),
    "out_a": (35.7, 7.1, 90), "out_b": (32.4, 7.1, 90), "out_100n": (38.2, 7.7, 90),
    "fb_low": (45.2, 10.0, 0), "fb_top": (45.2, 7.4, 180), "fb_ff": (45.2, 5.5, 180),
    "vina_100n": (45.2, 12.6, 0), "vina": (45.2, 15.2, 0), "en_hold": (42.0, 15.6, 90), "en_wait": (45.2, 17.0, 0),
    "pre_r": (40.4, 19.4, 0), "pre_d": (45.6, 19.4, 180),
    "bridge": (25.0, 25.0, 0), "vio_1u": (20.0, 27.4, 180), "vdd_100n": (20.0, 29.4, 180), "vdd_1u": (20.0, 31.4, 180),
    "regin": (24.0, 30.4, 270), "rst": (26.0, 30.4, 90), "vpp": (30.6, 24.8, 0), "awake_down": (30.6, 21.8, 0),
    "sci_rxd": (25.9, 20.2, 270), "txd_up": (30.6, 28.2, 0),
    "sw_in": (48.7, 8.3, 90), "switch": (51.4, 9.0, 0),
    "tx_4u7": (55.2, 8.6, 270), "tx_100n": (57.4, 8.6, 270), "tx_r": (62.6, 11.4, 0),
    "gate": (56.6, 16.4, 0), "gate_100n": (56.6, 19.4, 0), "light_down": (61.6, 17.4, 90), "fet": (64.8, 16.2, 0),
    "tx": (PORT_X, AXIS["tx"], 0), "rx": (PORT_X, AXIS["rx"], 0),
    "rx_l": (60.6, 33.0, 0), "rx_4u7": (61.2, 36.0, 270), "rx_100n": (63.7, 36.0, 270),    # 5 mm from the port's body, which a plug pulls at
    "rx_up": (62.4, 39.6, 0), "buffer": (57.0, 39.6, 180), "buffer_100n": (57.0, 42.3, 180),
    "ready_led": (1.1, 13.0, 90), "ready_r": (4.6, 10.2, 0),
    "to_box_led": (1.1, 36.0, 90), "to_box_r": (61.0, 21.0, 0),
    "from_box_led": (1.1, 41.0, 90), "from_box_r": (52.0, 38.6, 180),
    "tp_light": (57.2, 23.4, 0), "tp_txk": (66.2, 21.6, 0), "tp_rxoc": (65.6, 43.6, 0),
    "catch_fuse": (27.6, 7.2, 90),
    "sup": (29.9, 32.2, 0), "sup_1u": (29.9, 35.0, 0), "tp_rst": (34.0, 34.0, 0),
}
#: Test pads: a row along the lower edge, each with its net's name over it; three stand at their parts instead.
PADS_ROW = ["tp_gnd1", "tp_vbus", "tp_vsafe", "tp_3v3", "tp_5v", "tp_awake", "tp_txd", "tp_sw", "tp_rxd", "tp_gnd2"]
PAD_TEXT = {"tp_gnd1": "GND", "tp_vbus": "VBUS", "tp_vsafe": "VSAFE", "tp_5v": "5V", "tp_3v3": "3V3", "tp_awake": "AWAKE",
            "tp_sw": "5V SW", "tp_txd": "TXD", "tp_light": "LIGHT", "tp_txk": "TXK", "tp_rxoc": "RXOC", "tp_rxd": "RXD",
            "tp_gnd2": "GND", "tp_rst": "RST"}
for k, role in enumerate(PADS_ROW):
    AT[role] = (11.0 + 4.6 * k, 44.6, 0)
FIDUCIALS = {"FID1": (7.0, 7.0), "FID2": (66.0, 5.6), "FID3": (60.6, 45.0)}

RTN_AREA = [(15.6, 13.2), (17.4, 13.2), (17.4, 4.0), (25.4, 4.0), (25.4, 10.6), (29.6, 10.6), (29.6, 17.6), (15.6, 17.6)]
OUTLINE = [(0, (WIDTH - TONGUE) / 2), (SHOULDER, (WIDTH - TONGUE) / 2), (SHOULDER, 0), (LENGTH - SHOULDER, 0),
           (LENGTH - SHOULDER, (WIDTH - TONGUE) / 2), (LENGTH, (WIDTH - TONGUE) / 2), (LENGTH, (WIDTH + TONGUE) / 2),
           (LENGTH - SHOULDER, (WIDTH + TONGUE) / 2), (LENGTH - SHOULDER, WIDTH), (SHOULDER, WIDTH),
           (SHOULDER, (WIDTH + TONGUE) / 2), (0, (WIDTH + TONGUE) / 2)]

POWER = (0.6, 0.4, 0.3, 0.25)
SIGNAL = (0.2, 0.15)
#: The nets in the order they are joined, each with the widths it may use.
ORDER: list[tuple[str, tuple[float, ...], str | None]] = [
    ("BUCK_L1", POWER, None), ("BUCK_L2", POWER, None), ("USB_DP", SIGNAL, "usb"), ("USB_DM", SIGNAL, "usb"),
    ("CC1", SIGNAL, None), ("CC2", SIGNAL, None),
    ("BUCK_FB", SIGNAL, "buck"), ("BUCK_VINA", (0.25, 0.2), "buck"), ("BUCK_EN", SIGNAL, "buck"), ("PRE", (0.4, 0.3), None), ("OVP", SIGNAL, "fuse"), ("OVP_MID", SIGNAL, None),
    ("FUSE_ILIM", SIGNAL, None), ("FUSE_DVDT", SIGNAL, None), ("BRIDGE_VPP", (0.25, 0.2), None), ("BRIDGE_RST", SIGNAL, None),
    ("SCI_RXD", SIGNAL, None), ("TX_A", POWER, "tx"), ("LIGHT", (0.3, 0.25, 0.2), "gate"), ("RX_OC", (0.25, 0.2), "rx"),
    ("RX_VCC", POWER, "rx"), ("LED_READY", SIGNAL, None), ("LED_TO", SIGNAL, None), ("LED_FROM", SIGNAL, None),
    ("VSAFE", POWER, "fuse"), ("VBUS", POWER, "usb"), ("TX_K", POWER, "tx"), ("+5V", POWER, "buck"), ("+5V_SW", POWER, "switch"),
    ("+3V3", (0.4, 0.3, 0.25), "bridge"), ("TXD", SIGNAL, "bridge"), ("RXD", SIGNAL, "bridge"), ("AWAKE", SIGNAL, "bridge"),
]

CANARY = f"{NAME}.kicad_dru in force"


def project_text() -> str:
    base = {"name": "Default", "clearance": CLEARANCE, "track_width": 0.2, "via_diameter": VIA, "via_drill": DRILL,
            "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.2,
            "diff_pair_via_gap": 0.25, "bus_width": 12, "wire_width": 6, "line_style": 0, "priority": 2147483647,
            "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    rules = {"min_clearance": CLEARANCE, "min_track_width": TRACK_MIN, "min_copper_edge_clearance": EDGE,
             "min_via_diameter": 0.5, "min_through_hole_diameter": 0.2, "min_via_annular_width": 0.15,
             "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_silk_clearance": 0.0, "min_text_height": 0.8,
             "min_text_thickness": 0.12}
    return json.dumps({
        "board": {"design_settings": {
            "defaults": {"copper_line_width": 0.2, "silk_line_width": 0.15, "silk_text_size_h": 1.0,
                         "silk_text_size_v": 1.0, "silk_text_thickness": 0.15},
            "rules": rules, "track_widths": [0.0, 0.2, 0.3, 0.4, 0.6],
            "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": VIA, "drill": DRILL}]}},
        "meta": {"filename": f"{NAME}.kicad_pro", "version": 3},
        "net_settings": {"classes": [base], "meta": {"version": 4}, "netclass_patterns": []},
        "schematic": {},
    }, indent=2, sort_keys=True) + "\n"


def rules_text() -> str:
    power = " || ".join(f"A.NetName == '{n}'" for n in ("VBUS", "VSAFE", "+5V", "+5V_SW", "+3V3", "TX_A", "TX_K"))
    return f"""(version 1)
# Made by hardware/gen/adapter_board.py; edit that, never this.

# Names this file in every report made with it: one warning, on U101.
(rule "{CANARY}"
  (severity warning)
  (condition "A.Type == 'Footprint' && A.Reference == 'U101'")
  (constraint assertion "A.Reference != 'U101'"))

(rule "supply tracks"
  (condition "A.Type == 'Track' && ({power})")
  (constraint track_width (min 0.25mm)))

# The fuse's own ground beside anything else, but for the pins of the fuse itself and the parts on it.
(rule "RTN apart from GND"
  (condition "A.NetName == 'RTN' && B.NetName == 'GND' && (A.Type == 'Zone' || B.Type == 'Zone')")
  (constraint clearance (min 0.3mm)))

# The USB socket's own land pattern (GCT USB4105, drawing B4) has its posts' holes 0.19 mm from its pads.
(rule "USB socket's own holes"
  (condition "A.memberOfFootprint('J101') && B.memberOfFootprint('J101')")
  (constraint hole_clearance (min 0.19mm)))

# The middle pads of the bridge and the converter sit in the ground area whole: their vias have no room for four spokes,
# and the converter's heat leaves through its pad.
(rule "middle pads solid"
  (condition "A.Type == 'Pad' && ((A.Reference == 'U103' && A.Pad_Number == '25') || (A.Reference == 'U102' && A.Pad_Number == '11'))")
  (constraint zone_connection solid))

(rule "edge"
  (constraint edge_clearance (min {EDGE}mm)))
"""


Box = tuple[float, float, float, float]


# -- the parts' pads, as placed ------------------------------------------------------------------------
_PAD = re.compile(r'\(pad "([^"]*)" (\w+) (\w+)\s*\(at ([-\d. ]+)\)\s*\(size ([\d.]+) ([\d.]+)\)', re.S)


def pads_of(ref: str, libname: str, modname: str, x: float, y: float, rot: float, nets: dict) -> list[Pad]:
    out = []
    block = kp.extract_footprint(libname, modname)
    own = re.search(r"\n\t\(clearance ([\d.]+)\)", block)
    for child in kp._split_children(block):
        m = _PAD.match(child)
        if not m:
            continue
        num, kind = m[1], m[2]
        layers = re.search(r'\(layers ([^)]*)\)', child)[1]
        on = tuple(i for i, n in LAYER.items() if f'"{n}"' in layers or '"*.Cu"' in layers)
        if not on:
            continue
        lx, ly, *turn = (float(v) for v in m[4].split())
        px, py = kp.place_point(x, y, rot, lx, ly)
        w, h = float(m[5]), float(m[6])
        if round((rot + (turn[0] if turn else 0)) / 90) % 2:
            w, h = h, w
        d = re.search(r'\(drill (?:oval )?([\d.]+)', child)
        out.append(Pad(ref, num, nets.get(num), round(px, 4), round(py, 4), w, h, on, float(d[1]) if d else 0.0,
                       kind != "np_thru_hole", m[3] == "circle", float(own[1]) if own else 0.0))
    return out


def printed(libname: str, modname: str, x: float, y: float, rot: float) -> list[Box]:
    """The boxes round a footprint's own lines and marks on the silkscreen, as placed."""
    out = []
    for child in kp._split_children(kp.extract_footprint(libname, modname)):
        if child.startswith(("(fp_line", "(fp_poly", "(fp_rect")) and '"F.SilkS"' in child:
            pts = [kp.place_point(x, y, rot, float(a), float(b)) for a, b in
                   re.findall(r"\((?:start|end|xy) ([-\d.]+) ([-\d.]+)\)", child)]
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            out.append((min(xs) - 0.1, min(ys) - 0.1, max(xs) + 0.1, max(ys) + 0.1))
    return out


# -- print ---------------------------------------------------------------------------------------------
def text_box(text: str, x: float, y: float, size: float) -> Box:
    """A little more than KiCad's stroke font covers, for text centered at (x, y)."""
    w = 0.95 * size * len(text) + 0.15
    return x - w / 2, y - 0.75 * size, x + w / 2, y + 0.75 * size


def _meet(a: Box, b: Box, gap: float = 0.0) -> bool:
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


class Print:
    """Places every reference beside its part where it meets no pad, part or other text."""

    def __init__(self, solid: list[Box]):
        self.solid = solid
        self.used: list[Box] = []

    def free(self, box: Box) -> bool:
        inside = 0.4 < box[0] and box[2] < LENGTH - 0.4 and 1.8 < box[1] and box[3] < WIDTH - 1.8
        return inside and not any(_meet(box, s, 0.1) for s in self.solid) and not any(_meet(box, u, 0.15) for u in self.used)

    def fixed(self, text: str, x: float, y: float, size: float) -> tuple[str, float, float, float]:
        box = text_box(text, x, y, size)
        assert self.free(box), f"print {text!r} at {x}, {y} meets {[s for s in self.solid + self.used if _meet(box, s, 0.1)]}"
        self.used.append(box)
        return text, x, y, size

    def beside(self, ref: str, part: Box) -> tuple[float, float, int]:
        """(x, y, angle): the nearest free place, level text before upright."""
        size = 0.8
        long, high = text_box(ref, 0, 0, size)[2] * 2, 1.2
        cx, cy = (part[0] + part[2]) / 2, (part[1] + part[3]) / 2
        for gap in (0.15, 0.4, 0.8, 1.3, 1.9, 2.6):
            for angle, w, h in ((0, long, high), (90, high, long)):
                for slide in (0, 0.5, -0.5, 1.0, -1.0, 1.7, -1.7, 2.5, -2.5):
                    for x, y in ((cx + slide, part[1] - gap - h / 2), (cx + slide, part[3] + gap + h / 2),
                                 (part[0] - gap - w / 2, cy + slide), (part[2] + gap + w / 2, cy + slide)):
                        box = x - w / 2, y - h / 2, x + w / 2, y + h / 2
                        if self.free(box):
                            self.used.append(box)
                            return round(x, 3), round(y, 3), angle
        raise RuntimeError(f"no room for {ref}")


def _zone(net: str, code: int, layer: str, pts, name: str, priority: int, clearance: float, solid: bool = False) -> str:
    body = " ".join(f"(xy {kp._fmt(x)} {kp._fmt(y)})" for x, y in pts)
    return (f'\t(zone\n\t\t(net {code})\n\t\t(net_name "{net}")\n\t\t(layer "{layer}")\n\t\t(uuid "{kp.uid()}")\n'
            f'\t\t(name "{name}")\n\t\t(hatch edge 0.5)\n\t\t(priority {priority})\n'
            f'\t\t(connect_pads{" yes" if solid else ""}\n\t\t\t(clearance {clearance})\n\t\t)\n\t\t(min_thickness 0.25)\n'
            f'\t\t(filled_areas_thickness no)\n\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.4)\n'
            f'\t\t\t(island_removal_mode 0)\n\t\t)\n\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)')


def _track(net: int, layer: int, x0, y0, x1, y1, w) -> str:
    return (f'\t(segment\n\t\t(start {kp._fmt(x0)} {kp._fmt(y0)})\n\t\t(end {kp._fmt(x1)} {kp._fmt(y1)})\n\t\t(width {w:g})\n'
            f'\t\t(layer "{LAYER[layer]}")\n\t\t(net {net})\n\t\t(uuid "{kp.uid()}")\n\t)')


def _via(net: int, x, y) -> str:
    return (f'\t(via\n\t\t(at {kp._fmt(x)} {kp._fmt(y)})\n\t\t(size {VIA})\n\t\t(drill {DRILL})\n\t\t(layers "F.Cu" "B.Cu")\n'
            f'\t\t(net {net})\n\t\t(uuid "{kp.uid()}")\n\t)')


def route(parts) -> Router:
    pads: list[Pad] = []
    for role, p in parts.items():
        lib, mod = p.footprint.split(":")
        pads += pads_of(p.ref, lib, mod, *AT[role], p.nets)
    for ref, (x, y) in FIDUCIALS.items():
        pads.append(Pad(ref, "1", None, x, y, 2.0, 2.0, (F,)))
    mid0, mid1 = (WIDTH - TONGUE) / 2, (WIDTH + TONGUE) / 2
    r = Router(LENGTH, WIDTH, pads, [(EDGE, mid0 + EDGE, LENGTH - EDGE, mid1 - EDGE),
                                     (SHOULDER + EDGE, RAIL, LENGTH - SHOULDER - EDGE, WIDTH - RAIL)])
    ref = {role: p.ref for role, p in parts.items()}
    r.to_plane("GND", (0.4, 0.3, 0.2), only={ref["awake_down"]})    # hemmed in once the signals about it are laid
    for net, widths, first in ORDER:
        r.net(net, widths, first=ref.get(first))
    r.net("RTN", (0.4, 0.3, 0.2), first=ref["fuse"])
    r.to_plane("GND", (0.4, 0.3, 0.2, 0.15))
    xs, ys = [q[0] for q in RTN_AREA], [q[1] for q in RTN_AREA]
    r.no_vias.append((min(xs) - 0.6, min(ys) - 0.6, max(xs) + 0.6, max(ys) + 0.6))
    r.stitch("GND", 6.0)
    return r


def build(parts, folder: Path) -> str:
    """The board file's text, its copper areas filled by KiCad. `folder` holds the project's other files."""
    assert set(AT) == set(parts), f"places and parts differ: {sorted(set(AT) ^ set(parts))}"
    kp.seed_uuids("wl-xgaze/eye-box-adapter/board")
    r = route(parts)

    b = kp.Board(project=NAME, width=LENGTH, height=WIDTH, sch_filename=f"{NAME}.kicad_sch", copper_layers=4,
                 silk_stroke_min=0.15)
    b.edge_poly(OUTLINE)
    # where the parts, their pads and the vias are, for the print
    probe = kp.Board(project=NAME, width=LENGTH, height=WIDTH, copper_layers=4)
    for role, p in parts.items():
        probe.place(*p.footprint.split(":"), p.ref, p.value, *AT[role])
    kp.seed_uuids("wl-xgaze/eye-box-adapter/board")
    named = adapter_kicad.netlist(folder / f"{NAME}.kicad_sch")  # KiCad's own names, the unused pins' too
    solid = list(probe.courtyards.values()) + [(p.x - p.w / 2, p.y - p.h / 2, p.x + p.w / 2, p.y + p.h / 2) for p in r.pads]
    for role, p in parts.items():
        solid += printed(*p.footprint.split(":"), *AT[role])
    ink = Print(solid)
    lines = [ink.fixed(*t) for t in print_lines()]
    at = {role: (AT[role][0], AT[role][1] - 1.7, 0) if role in PAD_TEXT else ink.beside(p.ref, probe.courtyards[p.ref])
          for role, p in sorted(parts.items(), key=lambda kv: (kv[0] in PAD_TEXT, kv[0] != "buck", kv[1].ref))}
    for role, p in parts.items():
        b.place(*p.footprint.split(":"), p.ref, p.value, *AT[role],
                pad_nets={n: named[(p.ref, n)] for n in p.nets}, sch_uuid=p.uuid, ref_at=at[role][:2], ref_angle=at[role][2])
        text = b.footprints_text[-1]
        if p.mpn:
            text = text.replace(" exclude_from_bom", "", 1).replace("\t\t(property \"Description\"", "".join(
                f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.Fab")\n\t\t\t(hide yes)\n\t\t\t(uuid "{kp.uid()}")\n'
                f'\t\t\t(effects (font (size 1 1) (thickness 0.15)))\n\t\t)\n' for k, v in (("MPN", p.mpn), ("Manufacturer", p.maker)))
                + "\t\t(property \"Description\"", 1)
        else:  # a test pad: its net's name is printed instead of its number
            text = text.replace('(layer "F.SilkS")\n\t\t\t(uuid', '(layer "F.Fab")\n\t\t\t(uuid', 1)
        for wrong, right in BODIES.items():
            text = text.replace(wrong, right)
        b.footprints_text[-1] = text
    for name, (x, y) in FIDUCIALS.items():
        b.place("Fiducial", "Fiducial_1mm_Mask2mm", name, "Fiducial", x, y, board_only=True)
        b.footprints_text[-1] = b.footprints_text[-1].replace('(layer "F.SilkS")\n\t\t\t(uuid', '(layer "F.Fab")\n\t\t\t(uuid', 1)
    for t in lines:
        b.silk_text(*t)
    for text, x, y, size in back_lines():
        b.silk_text(text, x, y, size, layer="B.SilkS")
    for net, layer, x0, y0, x1, y1, w in r.tracks:
        b.graphics_text.append(_track(b.net_code(net), layer, x0, y0, x1, y1, w))
    for net, x, y in r.vias:
        b.graphics_text.append(_via(b.net_code(net), x, y))
    layers = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
    for k, (y0, y1) in enumerate(((0, RAIL), (WIDTH - RAIL, WIDTH)), 1):
        b.keepout_rect(SHOULDER, y0, LENGTH - SHOULDER, y1, f"CASE_SLOT_{k}", layers)
    e = EDGE + 0.1
    lo, hi = (WIDTH - TONGUE) / 2 + e, (WIDTH + TONGUE) / 2 - e
    ground = [(e, lo), (SHOULDER + e, lo), (SHOULDER + e, RAIL + 0.1), (LENGTH - SHOULDER - e, RAIL + 0.1),
              (LENGTH - SHOULDER - e, lo), (LENGTH - e, lo), (LENGTH - e, hi), (LENGTH - SHOULDER - e, hi),
              (LENGTH - SHOULDER - e, WIDTH - RAIL - 0.1), (SHOULDER + e, WIDTH - RAIL - 0.1), (SHOULDER + e, hi), (e, hi)]
    for layer in ("F.Cu", "B.Cu"):
        b.zones_text.append(_zone("RTN", b.net_code("RTN"), layer, RTN_AREA, f"RTN_{layer[0]}", 2, 0.3, solid=True))
    for layer in layers:
        b.zones_text.append(_zone("GND", b.net_code("GND"), layer, ground, f"GND_{layer.split('.')[0]}", 0, 0.2))
    path = folder / f"{NAME}.kicad_pcb"
    path.write_text(dated(b.render()))
    adapter_kicad.run("pcb", "drc", "--refill-zones", "--save-board", "-o", str(folder / "fill.rpt"), str(path))
    return path.read_text()


def dated(text: str) -> str:
    """A KiCad file with its title, date and revision, which KiCad hands on to the order files."""
    paper = text.index("\n", text.index("\t(paper ")) + 1
    return (text[:paper] + f'\t(title_block\n\t\t(title "wl-xgaze {TITLE}")\n\t\t(date "{DATE}")\n\t\t(rev "{REVISION.split()[1]}")\n\t)\n'
            + text[paper:])


def print_lines() -> list[tuple[str, float, float, float]]:
    """The front's words: what plugs where, the board's name and version, the test pads' nets."""
    out = [("USB-C 5V", 5.0, 31.2, 1.0), ("TO PC", 5.0, 32.9, 1.0), ("READY", 4.9, 13.0, 1.0), ("TO BOX", 5.6, 36.0, 1.0), ("FROM BOX", 6.6, 41.0, 1.0),
           ("FIBER OUT TO BOX", 71.0, 23.6, 1.2),
           ("FIBER IN FROM BOX", 70.8, 27.3, 1.2),
           ("wl-xgaze", 44.0, 24.6, 2.0), (TITLE, 44.0, 28.0, 1.3), (REVISION, 44.0, 30.6, 1.3), (DATE, 44.0, 32.7, 1.0)]
    out += [(PAD_TEXT[r], AT[r][0], AT[r][1] - 1.7, 0.8) for r in PAD_TEXT]
    return out


def back_lines() -> list[tuple[str, float, float, float]]:
    return [("wl-xgaze", 41.0, 21.0, 2.0), (f"{TITLE} {REVISION}", 41.0, 24.5, 1.5),
            ("USB-C TO PC", 9.0, 32.5, 1.2), ("FIBER OUT TO BOX", 58.0, 14.0, 1.2), ("FIBER IN FROM BOX", 58.0, 36.0, 1.2),
            ("Hardware: CERN-OHL-P-2.0", 41.0, 28.5, 1.0), ("unit no.", 26.0, 36.0, 1.2)]
