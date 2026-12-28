"""WELFARE ITEM 2: the limit board as laid out, hardware/limit/limit.kicad_pcb, read back from the committed file.

What must stand close stands close (`place_limit.needs`: each capacitor at its own chip, both of a pair in series, clamps, dividers), the ceramics that a bent board would crack keep
away from what bends it, and the two four-wire measurements carry nothing but their own signal.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware/gen"))

import place_limit as pl  # noqa: E402
from limit_net import LIMIT, Net, kids, parse, val  # noqa: E402

pytestmark = pytest.mark.kicad


class Placed:
    def __init__(self) -> None:
        self.tree = parse((LIMIT / "limit.kicad_pcb").read_text())
        self.at, self.pads, self.fp = {}, {}, {}
        for f in kids(self.tree, "footprint"):
            ref = next(p[2] for p in kids(f, "property") if p[1] == "Reference")
            x, y, *rot = (float(v) for v in kids(f, "at")[0][1:])
            self.at[ref], self.fp[ref] = (x, y, rot[0] if rot else 0.0), f[1]
            a = math.radians(self.at[ref][2])
            for p in kids(f, "pad"):
                px, py = (float(v) for v in kids(p, "at")[0][1:3])
                net = kids(p, "net")
                self.pads.setdefault((ref, p[1]), []).append((x + px * math.cos(a) + py * math.sin(a), y - px * math.sin(a) + py * math.cos(a), net[0][-1] if net else ""))
        self.names = {n[1]: n[2] for n in kids(self.tree, "net") if len(n) > 2}

    def net_of(self, item: list) -> str:
        v = val(item, "net")
        return self.names.get(v, v)


@pytest.fixture(scope="module")
def net() -> Net:
    return Net.read()


@pytest.fixture(scope="module")
def placed() -> Placed:
    return Placed()


def test_the_board_is_of_this_drawing(net, placed) -> None:
    assert {r for r in placed.at if not r.startswith("MH")} == set(net.parts)
    for (ref, pin), pads in placed.pads.items():
        if ref in net.parts and pin:
            assert {n for *_, n in pads} == {net.net.get((ref, pin), "")}, (ref, pin)
    for r, d in net.parts.items():
        assert placed.fp[r] == d["fp"], r


def test_everything_that_must_stand_close_does(net, placed) -> None:
    rules = pl.needs(net)
    whys = {why for *_, why in rules}
    assert {"its own chip's capacitor", "two in series", "a clamp at its chip", "a regulator's divider", "the limiter's loop", "four-wire measurement"} <= whys
    far = []
    for a, pa, b, pb, mm, why in rules:
        d = min(math.dist(p[:2], q[:2]) for p in placed.pads[a, pa] for q in placed.pads[b, pb])
        if d > mm + 0.01:
            far.append(f"{a}.{pa} to {b}.{pb}: {d:.1f} mm of {mm:g} ({why})")
    assert far == []


def test_no_chip_is_without_a_capacitor_in_that_list(net) -> None:
    """The list is made from the drawing's order; a chip that it forgot would pass unseen."""
    near = {b for a, _, b, _, _, why in pl.needs(net) if why == "its own chip's capacitor"}
    chips = {r for r, d in net.parts.items() if r[0] == "U"}
    assert chips - near == set()


def test_ceramics_in_series_stand_at_right_angles_and_away_from_what_bends(net, placed) -> None:
    pairs = {tuple(sorted((r, m))) for r in net.parts if (m := pl.mate(net, r))}
    assert len(pairs) == 2
    for a, b in pairs:
        assert (placed.at[a][2] - placed.at[b][2]) % 180 == 90, (a, b)
        for r in (a, b):
            x, y, _ = placed.at[r]
            body = 2.5  # mm from its middle to its own farthest edge, 1210
            assert min(x, y, pl.W - x, pl.H - y) - body >= 10, r
            for hx, hy in (*pl.HOLES, placed.at["H101"][:2]):
                assert math.dist((x, y), (hx, hy)) - body >= 10, r
            for plug in pl.PLUGS:
                assert min(math.dist((x, y), p[:2]) for (q, _), ps in placed.pads.items() if q == plug for p in ps) - body >= 10, (r, plug)


@pytest.mark.parametrize("chip, shunt", [("U101", "R103"), ("U104", "R104")])
def test_four_wire_tracks_carry_only_their_signal(net, placed, chip, shunt) -> None:
    """From the amplifier's pin to the inner side of its resistor's pad; no other copper of that net touches the track on its way."""
    segs = [(placed.net_of(s), tuple(float(v) for v in kids(s, "start")[0][1:3]), tuple(float(v) for v in kids(s, "end")[0][1:3]), val(s, "layer")) for s in kids(placed.tree, "segment")]
    vias = [(placed.net_of(v), tuple(float(u) for u in kids(v, "at")[0][1:3])) for v in kids(placed.tree, "via")]
    middle = sum(placed.pads[shunt, p][0][0] for p in "12") / 2
    for pin, pad in (("3", "1"), ("4", "2")):
        x, y, name = placed.pads[chip, pin][0]
        px, py, same = placed.pads[shunt, pad][0]
        assert name == same
        assert net.parts[shunt]["value"] == "75m"
        corner = next(e for n, s, e, _ in segs if n == name and math.dist(s, (x, y)) < 0.01)
        end = next(e for n, s, e, _ in segs if n == name and math.dist(s, corner) < 0.01)
        assert abs(px - middle) > abs(end[0] - middle) and abs(end[1] - py) < 0.1  # it meets the pad on the side that looks at the other pad
        own = [((x, y), corner), (corner, end)]
        for n, s, e, layer in segs:
            if n == name and layer == "F.Cu" and (s, e) not in [(o[0], o[1]) for o in own]:
                assert all(_apart(p, own) > 0.25 for p in (s, e)), (chip, pin, s, e)
        for n, at in vias:
            if n == name:
                assert _apart(at, own) > 0.4, (chip, pin, at)


def _apart(p: tuple[float, float], lines: list) -> float:
    """mm from a point to the nearest of the lines, but for the last half millimeter in the resistor's pad."""
    out = []
    for (x1, y1), (x2, y2) in lines:
        n2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
        t = max(0.0, min(1.0, ((p[0] - x1) * (x2 - x1) + (p[1] - y1) * (y2 - y1)) / n2)) if n2 else 0.0
        out.append(math.dist(p, (x1 + t * (x2 - x1), y1 + t * (y2 - y1))))
    return min(out)


def test_the_heat_switch_stands_at_the_drain_lead_in_that_leads_copper(net, placed) -> None:
    lead = placed.pads["Q101", "2"][0]
    chip = next(r for r, d in net.parts.items() if d["sym"] == "TMP302")
    assert lead[2] == net.net["Q101", "2"] == "LED_DRV"
    gap = min(math.dist(lead[:2], p[:2]) for (r, _), ps in placed.pads.items() if r == chip for p in ps) - 0.4 - 0.34  # the lead's own half and the pad's
    assert gap <= 2.0
    round_it = set()
    for z in kids(placed.tree, "zone"):
        if val(z, "net_name") == "LED_DRV" or placed.net_of(z) == "LED_DRV":
            pts = [(float(a), float(b)) for _, a, b in kids(kids(z, "polygon")[0], "pts")[0][1:]]
            if all(_inside(p, pts) for p in (lead[:2], (placed.at[chip][0] - 1.5, placed.at[chip][1]), (placed.at[chip][0] + 1.5, placed.at[chip][1]))):
                round_it.add(val(z, "layer"))
    assert {"F.Cu", "In1.Cu", "In2.Cu"} <= round_it


def _inside(p, pts) -> bool:
    odd = False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            odd = not odd
    return odd


def test_the_tabs_sensor_reaches_its_holes(net, placed) -> None:
    """Its wires are 27 mm at least; its place is the hole in the tab, 18 mm over the board at most (the transistor's leads bend for none of it)."""
    sensor = next(r for r, d in net.parts.items() if d["sym"] == "Thermistor_PTC")
    for pin in "12":
        assert math.hypot(math.dist(placed.pads[sensor, pin][0][:2], placed.pads["Q101", "2"][0][:2]), 18) < 25


V15 = {"E15V_SW", "E15V_FWD", "E15V_COOL", "DRV_15V", "E15V_LATCH", "E15V_IN", "CROW"}
PLUS = {"LED_A", "LED_M", "LED_S"}


def test_no_15_volts_within_a_millimeter_of_the_leds_plus(net, placed) -> None:
    """A bridge there goes round the limiter. The pads here; every track and area by KiCad's rule, which the next test proves."""
    from limit_rules import CLASSES, class_of
    assert V15 <= set(net.net.values()) and PLUS <= set(net.net.values())
    assert {class_of(n) for n in PLUS} == {"TAP"} and {class_of(n) for n in V15} <= {"DRIVER", "CROWBAR", "INPUT"} and len(CLASSES) == 7
    boxes = [(r, *b) for r, at in placed.at.items() if r in net.parts for b in pl.pad_boxes(net, r, *at)]
    near = []
    for r, n, a in boxes:
        for q, m, b in boxes:
            if n in PLUS and m in V15:
                gap = math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))
                near += [(r, n, q, m, round(gap, 2))] if gap < 1.0 else []
    assert near == []
    for plug in pl.PLUGS:  # and no plug has both
        have = {net.net.get((plug, str(p))) for p in range(1, 13)}
        assert not (have & PLUS and have & V15), plug


def test_kicad_itself_refuses_a_15_volt_track_by_the_leds_plus(placed, tmp_path) -> None:
    for name in ("limit.kicad_pro", "limit.kicad_dru"):
        (tmp_path / name).write_text((LIMIT / name).read_text())
    x, y, _ = placed.pads["J5", "1"][0]
    text, codes = (LIMIT / "limit.kicad_pcb").read_text(), {v: k for k, v in placed.names.items()}
    code = codes.get("E15V_SW", '"E15V_SW"')
    line = f'\t(segment (start {x - 4} {y - 1.9}) (end {x + 4} {y - 1.9}) (width 0.2) (layer "B.Cu") (net {code}) (uuid "00000000-0000-4000-8000-000000000001"))\n'
    end = text.rindex("\t(embedded_fonts no)")

    def says(board: str) -> list:
        (tmp_path / "limit.kicad_pcb").write_text(board)
        subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-error", "-o", str(tmp_path / "drc.json"), str(tmp_path / "limit.kicad_pcb")], check=True, capture_output=True)
        return [v for v in json.loads((tmp_path / "drc.json").read_text())["violations"] if "15 V by the LED's plus" in v["description"]]
    assert says(text) == []
    assert says(text[:end] + line + text[end:])


def test_the_chosen_resistors_stand_together(net, placed) -> None:
    x1, y1, x2, y2 = pl.COVER
    chosen = [r for r, d in net.parts.items() if re.match(r"R_(LIMIT|OVER|LOW|HIGH)", d["value"])]
    assert len(chosen) == 7
    for r in chosen:
        assert x1 < placed.at[r][0] < x2 and y1 < placed.at[r][1] < y2, r


# ---------------------------------------------------------------- the lamp's current runs in filled areas
WIDE = 2.0  # mm, the narrowest place on the way: 1.4 A warm 2 mm of 35 um copper by 1 K on an outer layer and 5 K on an inner one (COMPUTED, IPC-2221)
GRID = 0.1
WAYS = [("LED_S", "F.Cu", ("Q101", "3"), ("R103", "1")), ("LED_M", "F.Cu", ("R103", "2"), ("R104", "1")), ("LED_A", "F.Cu", ("R104", "2"), ("J5", "1")),
        ("LED_DRV", "In2.Cu", ("J4", "2"), ("Q101", "2")), ("LED_K", "In2.Cu", ("J5", "2"), ("J4", "6"))]


def raster(polys: list) -> np.ndarray:
    """Which grid points lie in one of the areas."""
    xs, ys = np.arange(0, pl.W, GRID), np.arange(0, pl.H, GRID)
    out = np.zeros((len(ys), len(xs)), bool)
    for pts in polys:
        odd = np.zeros_like(out)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True):
            if y1 != y2:
                rows = np.flatnonzero((y1 > ys) != (y2 > ys))
                cross = x1 + (ys[rows] - y1) * (x2 - x1) / (y2 - y1)
                odd[rows] ^= xs[None, :] < cross[:, None]
        out |= odd
    return out


def joined(area: np.ndarray, a: tuple[float, float], b: tuple[float, float], wide: float) -> bool:
    """Whether a disk `wide` across can go from one pad to the other without leaving the copper."""
    r = int(round(wide / 2 / GRID))
    free = area.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                free &= np.roll(area, (dy, dx), (0, 1))

    def near(p):
        ys, xs = np.nonzero(free)
        k = np.flatnonzero(np.hypot(xs * GRID - p[0], ys * GRID - p[1]) < wide / 2 + 1.0)
        return {(int(ys[i]), int(xs[i])) for i in k}
    goal, todo = near(b), list(near(a))
    seen = set(todo)
    while todo:
        y, x = todo.pop()
        if (y, x) in goal:
            return True
        for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= q[0] < free.shape[0] and 0 <= q[1] < free.shape[1] and free[q] and q not in seen:
                seen.add(q)
                todo.append(q)
    return False


@pytest.mark.parametrize("name, layer, a, b", WAYS)
def test_the_lamps_current_runs_in_filled_areas(placed, name, layer, a, b) -> None:
    """Not in a track, and through no neck: the copper as KiCad poured it, everything cut out of it already."""
    polys = [[(float(x), float(y)) for _, x, y in kids(f, "pts")[0][1:]] for z in kids(placed.tree, "zone") if placed.net_of(z) == name or val(z, "net_name") == name
             for f in kids(z, "filled_polygon") if val(f, "layer") == layer]
    assert polys, f"{name} is not poured"
    area, p, q = raster(polys), placed.pads[a][0], placed.pads[b][0]
    assert p[2] == q[2] == name
    assert joined(area, p[:2], q[:2], WIDE)
    # and it would tell: the same copper with a cut across it that leaves a neck of 1 mm
    cut = area.copy()
    mid = sorted((p[0], q[0]))
    x = int((mid[0] + mid[1]) / 2 / GRID)
    rows = np.flatnonzero(area[:, x])
    cut[:, x - 2:x + 3] = False
    cut[rows[0]:rows[0] + 10, x - 2:x + 3] = area[rows[0]:rows[0] + 10, x - 2:x + 3]
    assert not joined(cut, p[:2], q[:2], WIDE)


def shared_out_by_chance(zones: list[tuple[str, str, int, list]]) -> list:
    """Pairs of areas of two nets, (net, layer, priority, outline), on one layer and with one priority, whose outlines overlap or come within 0.5 mm."""
    near = round(0.5 / GRID)
    maps = [raster([pts]) for *_, pts in zones]
    wide = [np.logical_or.reduce([np.roll(m, (dy, dx), (0, 1)) for dy in range(-near, near + 1) for dx in range(-near, near + 1)]) for m in maps]
    return [(a[:3], b[:3]) for i, a in enumerate(zones) for j, b in enumerate(zones) if i < j and a[0] != b[0] and a[1:3] == b[1:3] and (wide[i] & maps[j]).any()]


def test_neighboring_areas_of_two_nets_have_two_priorities(placed) -> None:
    """KiCad 10 shares the copper of two such areas out by their uuids: made anew, the copper changes and its check stays clean (found on another board of the lab)."""
    zones = [(placed.net_of(z), layer, int(val(z, "priority") or 0), [(float(x), float(y)) for _, x, y in kids(kids(z, "polygon")[0], "pts")[0][1:]])
             for z in kids(placed.tree, "zone") if not kids(z, "keepout") for layer in [val(z, "layer")]]
    assert len(zones) >= 10 and all(layer.endswith(".Cu") for _, layer, _, _ in zones)
    assert shared_out_by_chance(zones) == []
    # and it would tell: every area with the priority of the ground pour
    assert {("GND", "F.Cu", 0), ("LED_A", "F.Cu", 0)} in [set(pair) for pair in shared_out_by_chance([(n, layer, 0, pts) for n, layer, _, pts in zones])]


def test_the_drivers_15_volts_run_wide_all_the_way(placed) -> None:
    """The router ended these tracks with a thin piece at some pads; the driver's whole current goes through."""
    wide = {}
    for s in kids(placed.tree, "segment"):
        wide.setdefault(placed.net_of(s), []).append(float(val(s, "width")))
    for net in ("E15V_FWD", "E15V_COOL", "E15V_LATCH", "DRV_15V"):
        assert min(wide[net]) >= 0.8, (net, min(wide[net]))
