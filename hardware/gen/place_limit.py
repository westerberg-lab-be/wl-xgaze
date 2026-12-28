"""Finds a place for every part of the limit board (WELFARE ITEM 2), and writes hardware/limit/places.json.

By hand (FIXED): the plugs, the screws, the power transistor on the case's wall, the two measuring resistors in line behind it. By search: everything else. A part goes where the
lines to what is already placed are shortest; then every part is lifted and set down again some times. `needs()` lists what must stand close, and how close: each capacitor at its own
chip's pin, both of a pair in series, each clamp, each regulator's divider, the limiter's own loop. tests/test_limit_layout.py asks the same list of the finished board.

Takes about a minute; gen_limit_pcb.py only reads the result, so the same places give the same board. Same method as the eye box's place_box.py.
"""

from __future__ import annotations

import json
import re
import sys
from functools import cache, partial

import kicad_pcb as kp
import numpy as np
from limit_net import LIMIT, Net, order
from limit_rules import class_of

W, H = 130.0, 46.0  # mm; y = 0 is the edge at the case's rear wall, y = H looks at the main board
STEP, CELL, GAP, EDGE = 0.5, 0.25, 0.25, 1.0
HOLES = ((4.5, 4.5), (4.5, 41.5), (125.5, 41.5))  # and H101, the one that joins the shield to the case
FIXED = {"H101": (125.5, 4.5, 0), "J5": (W - 10.0, 29.0, 90), "J4": (11.5, 41.1, 0), "J3": (33.0, 41.1, 0), "J1": (54.0, 37.5, 0), "J2": (66.0, 41.1, 0),
         "Q101": (34.0, 3.1, 0), "R103": (49.0, 11.0, 0), "R104": (60.0, 11.0, 0), "U101": (49.0, 5.5, 0), "U104": (60.0, 5.5, 0), 
         # the heat switch at the transistor's drain lead (its middle one), and the two holes for the sensor that is glued to its tab
         "U304": (36.54, 5.9, 0), "TH1": (25.5, 7.0, 0),
         # the two clamps at the LED's plug stand clear of the lamp's current, which passes between them
         "D101": (115.0, 25.0, 180), "D102": (113.5, 32.6, 180),
         "U105": (40.0, 20.5, 0),  # the search else sets it where its two clamps find no room
         # each regulator with its two ceramics in series, at right angles, 10 mm from edges and plugs
         "U301": (77.0, 15.5, 0), "C301": (83.0, 14.5, 0), "C302": (87.5, 16.5, 270), "U302": (77.0, 24.0, 0), "C305": (83.0, 23.0, 0), "C306": (87.5, 25.0, 270)}
COVER = (96.0, 10.0, 114.0, 33.0)  # the seven resistors a person chooses at sealing stand together here. The seal itself is on the cover of the whole board
CHOSEN = ("R_LIMIT_A", "R_LIMIT_B", "R_OVER", "R_LOW_A", "R_LOW_B", "R_HIGH_A", "R_HIGH_B")
QUIET = {"GND", "CHASSIS"}
RAILS = {"+3V3", "+10V5"}
PLUS, V15, APART = {"TAP"}, {"DRIVER", "CROWBAR", "INPUT"}, 1.0  # net classes, and the mm of bare board between them: 15 V on the LED's plus would go round the limiter
PLUGS = ("J1", "J2", "J3", "J4", "J5")
FAR = 10.0  # mm that a ceramic in a pair across 15 V keeps from screws, edges and plugs: a bent board cracks it. The other large ceramics keep 5.
LABELS = {"J3": "DRIVER: 15 V", "J4": "DRIVER: LED", "J1": "POWER", "J2": "SIGNALS", "J5": "LED"}


def chip_of(n: Net) -> dict[str, str]:
    """The chip each part was drawn after: whose capacitor it is."""
    out, last = {}, None
    for r in order():
        if r[0] == "U":
            last = r
        if last and n.parts[last]["sheet"] == n.parts[r]["sheet"]:
            out[r] = last
    return out


def mate(n: Net, r: str) -> str | None:
    """The other ceramic of a pair in series, or nothing."""
    mid = [x for x in n.ends(r) if "CMID" in x] if n.parts[r]["sym"] == "C" else []
    return next(q for q in n.on(mid[0]) if q != r) if mid else None


def needs(n: Net) -> list[tuple[str, str, str, str, float, str]]:
    """(part, pin, other part, its pin, most mm between the two pads' middles, why)."""
    own, out = chip_of(n), []

    def pins(r: str, net: str) -> list[str]:
        return sorted((p for (q, p), x in n.net.items() if q == r and x == net), reverse=n.parts[r]["sym"].startswith("TPS7A49"))  # its IN is 8; 5 only switches it on

    def need(a: str, b: str, net: str, mm: float, why: str) -> None:
        out.extend((a, pins(a, net)[0], b, p, mm, why) for p in pins(b, net)[:1])
    for r, d in n.parts.items():
        if d["sym"] == "C":
            hot = n.ends(r) - {"GND"}
            chip = own.get(r)
            for net in sorted(hot):
                if chip and net in n.ends(chip):
                    need(r, chip, net, 6.0 if "1210" in d["fp"] else 4.5, "its own chip's capacitor")
                if "CMID" in net:
                    a, b = n.on(net)
                    if r == a:
                        need(a, b, net, 6.0, "two in series")
    amp = next(r for r, d in n.parts.items() if d["sym"] == "OPA192")
    for r in n.parts:
        ends = n.ends(r)
        for fb in ("V10_FB", "V33_FB"):
            if r[0] == "R" and fb in ends:
                need(r, next(u for u in n.on(fb) if u[0] == "U"), fb, 5.0, "a regulator's divider")
        if r[0] in "RC" and ends & {"EA_IN", "EA_Z"}:
            for net in ends & {"EA_IN"}:
                need(r, amp, net, 5.0, "the limiter's loop")
        if n.parts[r]["sym"] == "BAT54" and "GND" in ends:
            net = next(x for x in sorted(ends) if x != "GND" and not x.startswith("unconnected"))
            need(r, next(u for u in n.on(net) if u[0] == "U"), net, 5.0, "a clamp at its chip")
    clamp = next(r for r in n.on("E15V_IN") if n.parts[r]["sym"] == "D_Schottky")
    need(clamp, next(r for r in n.on("E15V_IN") if n.parts[r]["sym"] == "C"), "E15V_IN", 9.0, "the clamp and the capacitor behind it")
    need(next(r for r in n.on("LED_A") if n.parts[r]["sym"] == "D_Schottky"), "J5", "LED_A", 12.0, "the clamp at the LED's plug")
    need(next(r for r in n.parts if n.parts[r]["sym"] == "ESD2CAN24"), "J5", "LED_A", 12.0, "the static clamp at the LED's plug")
    for u, shunt, net in (("LED_S", "LED_M", "LED_S"), ("LED_M", "LED_A", "LED_M")):
        chip = next(r for r in n.parts if n.parts[r]["sym"] == "INA299" and {u, shunt} <= n.ends(r))
        need(chip, next(r for r in n.on(u) if n.parts[r]["value"] == "75m" and shunt in n.ends(r)), net, 9.0, "four-wire measurement")
    return out


class Floor:
    def __init__(self) -> None:
        self.taken = np.zeros((int(H / CELL), int(W / CELL)), bool)
        self.pads: dict[str, list[tuple[float, float, str]]] = {}
        self.at: dict[str, tuple[float, float, int]] = {}
        self.boxes: dict[str, tuple[float, float, float, float]] = {}

    def add(self, r, shape, x, y, rot) -> None:
        b, pads = shape[rot]
        self.at[r], self.boxes[r] = (x, y, rot), (x + b[0], y + b[1], x + b[2], y + b[3])
        for net, px, py, _ in pads:
            self.pads.setdefault(net, []).append((x + px, y + py, r))

    def take(self, r) -> None:
        del self.at[r], self.boxes[r]
        for k in self.pads:
            self.pads[k] = [p for p in self.pads[k] if p[2] != r]

    def grid(self, extra=()) -> np.ndarray:
        self.taken[:] = False
        for b in (*self.boxes.values(), *extra):
            x1, y1, x2, y2 = (b[0] - GAP) / CELL, (b[1] - GAP) / CELL, (b[2] + GAP) / CELL, (b[3] + GAP) / CELL
            self.taken[max(0, int(np.floor(y1))):max(0, int(np.ceil(y2))), max(0, int(np.floor(x1))):max(0, int(np.ceil(x2)))] = True
        s = np.zeros((self.taken.shape[0] + 1, self.taken.shape[1] + 1), np.int32)
        s[1:, 1:] = self.taken.cumsum(0).cumsum(1)
        return s


def shape_of(n: Net, r: str) -> dict:
    """For each quarter turn: the courtyard, and (net, x, y, pin) of every pad."""
    lib, mod = n.parts[r]["fp"].split(":")
    c = kp.footprint_courtyard_bbox(lib, mod) or (-2.2, -1.2, 2.2, 1.2)
    pads = kp.footprint_pads(lib, mod)
    out = {}
    for rot in (0, 90, 180, 270):
        pts = [kp.place_point(0, 0, rot, x, y) for x in (c[0], c[2]) for y in (c[1], c[3])]
        b = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        out[rot] = (b, [(net, *kp.place_point(0, 0, rot, x, y), num) for num, at in pads.items() if (net := n.net.get((r, num))) for x, y, _ in at])
    return out


def pad_boxes(n: Net, r: str, x: float, y: float, rot: int) -> list[tuple[str, tuple[float, float, float, float]]]:
    """(net, its copper's box) of every pad of a part set down there."""
    lib, mod = n.parts[r]["fp"].split(":")
    out = []
    for child in kp._split_children(kp.extract_footprint(lib, mod)):
        num = re.match(r'\(pad "([^"]*)"', child)
        if num and (net := n.net.get((r, num[1]))):
            px, py, turn = kp._child_at(child)
            w, h = (float(v) for v in re.search(r"\(size ([\d.]+) ([\d.]+)\)", child).groups())
            w, h = (h, w) if (turn + rot) % 180 else (w, h)
            cx, cy = kp.place_point(x, y, rot, px, py)
            out.append((net, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)))
    return out


def labels(boxes: dict) -> list[tuple[str, float, float, tuple[float, float, float, float]]]:
    """What is printed at each plug, where, and the room it needs."""
    out = []
    for r, text in LABELS.items():
        x1, y1, x2, y2 = boxes[r]
        x, y = ((x1 + x2) / 2, y1 - 1.0) if r != "J5" else (x1 + 7.0, y1 - 1.0)
        half = 0.5 * len(text) + 0.3
        out.append((text, round(x, 3), round(y, 3), (x - half, y - 0.9, x + half, y + 0.9)))
    return out


def keep_free(n: Net) -> list[tuple[float, float, float, float]]:
    """Under the screws, where the lamp's current runs in filled areas, and where the four-wire tracks leave the two resistors."""
    out = [(x - 3.6, y - 3.6, x + 3.6, y + 3.6) for x, y in HOLES]
    out += [(41.8, 1.0, 45.4, 13.0), (52.8, 9.0, 56.2, 13.0), (63.6, 1.0, 66.3, 13.0), (63.6, 1.0, 119.0, 4.0), (115.6, 1.0, 119.0, 21.0)]
    out += [(33.4, 4.4, 39.7, 8.3)]  # the drain lead's copper round the heat switch
    out += [(47.3, 7.2, 50.7, 9.4), (58.3, 7.2, 61.7, 9.4)]
    return out


def main() -> int:
    n = Net.read()
    parts = order()
    assert sorted(parts) == sorted(n.parts)
    shapes = {r: shape_of(n, r) for r in parts}
    size = {r: (s[0][0][2] - s[0][0][0]) * (s[0][0][3] - s[0][0][1]) for r, s in shapes.items()}
    must: dict[str, list] = {}
    for a, pa, b, pb, mm, _ in needs(n):
        must.setdefault(a, []).append((pa, b, pb, mm))
        must.setdefault(b, []).append((pb, a, pa, mm))
    fl = Floor()
    for r, (x, y, rot) in FIXED.items():
        fl.add(r, shapes[r], x, y, rot)
    walls = keep_free(n) + [b for *_, b in labels(fl.boxes)]
    copper = {r: cache(partial(pad_boxes, n, r)) for r in parts}
    pad_of = {r: {rot: {num: (px, py) for _, px, py, num in s[rot][1]} for rot in s} for r, s in shapes.items()}

    def cost(r, rot, xs, ys):
        c = np.zeros((len(ys), len(xs)))
        seen = set()
        for net, px, py, num in shapes[r][rot][1]:
            others = [p for p in fl.pads.get(net, []) if p[2] != r]
            if not others or net in QUIET or (net, px) in seen:
                continue
            w = 0.05 if net in RAILS else 1.0
            d = np.full(c.shape, 1e9)
            for ox, oy, _ in others:
                d = np.minimum(d, np.abs(xs[None, :] + px - ox) + np.abs(ys[:, None] + py - oy))
            c += w * d
        for pin, other, opin, mm in must.get(r, ()):
            if other in fl.at:
                x0, y0, rot0 = fl.at[other]
                ox, oy = pad_of[other][rot0][opin]
                px, py = pad_of[r][rot][pin]
                d = np.hypot(xs[None, :] + px - x0 - ox, ys[:, None] + py - y0 - oy)
                c += 2.0 * d + 60.0 * np.maximum(0, d - mm + 0.4)
        return c

    def allowed(r, rot, xs, ys):
        """False where a large ceramic would stand too near to what bends the board."""
        near = FAR if mate(n, r) else 5.0 if n.parts[r]["sym"] == "C" and "1210" in n.parts[r]["fp"] else 0.0
        b = shapes[r][rot][0]
        bad = (xs[None, :] + b[0] < near) | (xs[None, :] + b[2] > W - near) | (ys[:, None] + b[1] < near) | (ys[:, None] + b[3] > H - near)
        if near:
            for q in [(x, y, x, y) for x, y in (*HOLES, FIXED["H101"][:2])] + [fl.boxes[p] for p in PLUGS]:
                bad = bad | ((xs[None, :] + b[2] > q[0] - near) & (xs[None, :] + b[0] < q[2] + near) & (ys[:, None] + b[3] > q[1] - near) & (ys[:, None] + b[1] < q[3] + near))
        for net, a in pad_boxes(n, r, 0.0, 0.0, rot):
            foe = V15 if class_of(net) in PLUS else PLUS if class_of(net) in V15 else set()
            for other in fl.at if foe else ():
                for net2, c in copper[other](*fl.at[other]):
                    if class_of(net2) in foe:
                        dx = np.maximum(0, np.maximum(c[0] - xs - a[2], xs + a[0] - c[2]))
                        dy = np.maximum(0, np.maximum(c[1] - ys - a[3], ys + a[1] - c[3]))
                        bad = bad | (np.hypot(dx[None, :], dy[:, None]) < APART + 0.05)
        return ~bad

    def best(r):
        other = mate(n, r)
        turns = tuple(k for k in (0, 90, 180, 270) if not other or other not in fl.at or (k - fl.at[other][2]) % 180 == 90)
        chosen = n.parts[r]["value"] in CHOSEN
        reg = COVER if chosen else (EDGE, EDGE, W - EDGE, H - EDGE)
        s = fl.grid(walls if chosen else [*walls, COVER] if n.parts[r]["sym"] == "TestPoint" else walls)
        found = None
        for rot in turns:
            b = shapes[r][rot][0]
            xs, ys = np.arange(np.ceil((reg[0] - b[0]) / STEP) * STEP, reg[2] - b[2] + 1e-6, STEP), np.arange(np.ceil((reg[1] - b[1]) / STEP) * STEP, reg[3] - b[3] + 1e-6, STEP)
            x1, x2 = np.floor((xs + b[0] - GAP) / CELL + 1e-6).astype(int), np.ceil((xs + b[2] + GAP) / CELL - 1e-6).astype(int)
            y1, y2 = np.floor((ys + b[1] - GAP) / CELL + 1e-6).astype(int), np.ceil((ys + b[3] + GAP) / CELL - 1e-6).astype(int)
            x1, y1, x2, y2 = np.maximum(x1, 0), np.maximum(y1, 0), np.minimum(x2, s.shape[1] - 1), np.minimum(y2, s.shape[0] - 1)
            free = s[np.ix_(y2, x2)] - s[np.ix_(y1, x2)] - s[np.ix_(y2, x1)] + s[np.ix_(y1, x1)] == 0
            free &= allowed(r, rot, xs, ys)
            if not free.any():
                continue
            c = np.where(free, cost(r, rot, xs, ys), 1e12)
            k = np.unravel_index(c.argmin(), c.shape)
            if found is None or c[k] < found[0] - 1e-9:
                found = (c[k], float(xs[k[1]]), float(ys[k[0]]), rot)
        if not found:
            raise SystemExit(f"no place left for {r} ({n.parts[r]['value']})")
        return found

    left = [r for r in parts if r not in fl.at]
    everyone = list(left)
    while left:
        def pull(r):
            links = sum(1 for net in n.ends(r) - QUIET - RAILS if fl.pads.get(net))
            return (n.parts[r]["sym"] != "TestPoint", r in must and any(o in fl.at for _, o, _, _ in must[r]), r[0] == "U" or size[r] > 25, links / max(1, len(n.ends(r) - QUIET - RAILS)), size[r])
        r = max(left, key=pull)
        _, x, y, rot = best(r)
        fl.add(r, shapes[r], x, y, rot)
        left.remove(r)
    for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 8):
        for r in everyone:
            both = [q for q in (r, mate(n, r)) if q]  # a pair is lifted together, or neither could ever turn
            for q in both:
                fl.take(q)
            for q in both:
                _, x, y, rot = best(q)
                fl.add(q, shapes[q], x, y, rot)

    def too_far() -> list[tuple[str, str, str]]:
        out = []
        for a, pa, b, pb, mm, why in needs(n):
            (xa, ya, ra), (xb, yb, rb) = fl.at[a], fl.at[b]
            d = float(np.hypot(xa + pad_of[a][ra][pa][0] - xb - pad_of[b][rb][pb][0], ya + pad_of[a][ra][pa][1] - yb - pad_of[b][rb][pb][1]))
            if d > mm:
                out.append((a, b, f"{a}.{pa} to {b}.{pb}: {d:.1f} mm of {mm:g} ({why})"))
        return out

    for k in range(24):  # where something ended too far from its chip: clear the ground round that chip, and set down first what was too far; every other time the chip itself moves too
        far = too_far()
        if not far:
            break
        first = [a for a, _, _ in far if a in everyone]
        chips = {b for _, b, _ in far}
        near = [r for r in everyone if r not in chips and r not in first and size[r] < 25 and any(np.hypot(fl.at[r][0] - fl.at[b][0], fl.at[r][1] - fl.at[b][1]) < 8 + k / 4 for b in chips)]
        near.sort(key=lambda r: (r not in must, -size[r], r))
        move = [*(sorted(b for b in chips if b in everyone) if k % 2 else ()), *first, *near]
        for r in move:
            fl.take(r)
        for r in move:
            _, x, y, rot = best(r)
            fl.add(r, shapes[r], x, y, rot)
    far = [text for *_, text in too_far()]
    total = sum(min((abs(a[0] - b[0]) + abs(a[1] - b[1]) for b in p if b[2] != a[2]), default=0) for net, p in fl.pads.items() if net not in QUIET | RAILS for a in p)
    print(f"{len(everyone)} parts, {total:.0f} mm from each pad to its nearest neighbor of the same net; too far: {far or 'none'}")
    out = {r: list(fl.at[r]) for r in sorted(fl.at)}
    (LIMIT / "places.json").write_text("{\n" + ",\n".join(f' "{r}": {json.dumps(v)}' for r, v in out.items()) + "\n}\n")
    return int(bool(far))


if __name__ == "__main__":
    sys.exit(main())
