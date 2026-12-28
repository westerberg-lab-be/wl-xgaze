"""WELFARE ITEM 2: the limit board as laid out, hardware/limit/limit.kicad_pcb, read back from the committed file.

What must stand close stands close (`place_limit.needs`: each capacitor at its own chip, both of a pair in series, clamps, dividers), the ceramics that a bent board would crack keep
away from what bends it, and the two four-wire measurements carry nothing but their own signal.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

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


def test_the_chosen_resistors_stand_together_under_one_cover(net, placed) -> None:
    x1, y1, x2, y2 = pl.COVER
    chosen = [r for r, d in net.parts.items() if re.match(r"R_(LIMIT|OVER|LOW|HIGH)", d["value"])]
    assert len(chosen) == 7
    for r in chosen:
        assert x1 < placed.at[r][0] < x2 and y1 < placed.at[r][1] < y2, r
