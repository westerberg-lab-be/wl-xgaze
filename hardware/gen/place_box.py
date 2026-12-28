"""Finds a place for every part of the eye box's board, and writes hardware/box/places.json.

By hand: the board's size, what stands on its edge, the holes, the big parts, and the region of each group (REGIONS). By search: everything
else. Each part goes where the lines to what is already placed are shortest; then every small part is lifted and set down again a few times.
What the search may never do, tests/test_box_layout.py holds on the finished board:
- a ceramic across 24 V keeps 10 mm from screws, edges and plugs (5 where ten can't be had), and the two of a pair stand at right angles;
- the electronic fuse and the switches, which may heat without a limit ending it, keep 8 mm from every plug's plastic;
- nothing but the cameras' isolated parts stands on their two islands.

Takes about a minute. gen_box_pcb.py only reads the result, so the same places give the same board.
"""

from __future__ import annotations

import json
import re
import sys

import kicad_pcb as kp
import numpy as np
from box_net import BOX, Net, order

W, H = 430.0, 100.0  # mm; the front edge, y = H, has every plug that leaves the case
STEP = 0.5  # mm, the grid parts are set on
CELL = 0.25
GAP = 0.15  # mm around each courtyard
EDGE = 1.0
HOLES = ((5, 5), (55, 5), (143, 5), (215, 5), (322, 5), (5, 94), (202, 81), (274, 81), (346, 81), (425, 43), (425, 94))
CUT = (328.0, 0.0, 430.0, 38.0)  # no board here: the driver's own vented room stands in this corner of the case
OUTLINE = ((0, 0), (CUT[0], 0), (CUT[0], CUT[3]), (W, CUT[3]), (W, H), (0, H))
NOTICE = (284.0, 9.0, 326.0, 27.0)  # printed words
CASE_STUD = (24.0, 93.0)
FRONT = {"M8": 7.5, "D26": 13.43, "D25": 10.54, "ST": 8.89}  # from pin 1 to the board's edge

# x of each plug, from the left: power 0-25, hand switch 25-53, motors to 113, two lamps to 157, signals to 202, cameras to 346, fibers to 416
FIXED: dict[str, tuple[float, float, float]] = {
    "J901": (99.6, H - FRONT["D25"], 0), "J701": (188.1, H - FRONT["D26"], 0),
    **{f"J5{i:02d}": (202 + 18 * (i - 0.5), H - FRONT["M8"], 0) for i in range(1, 9)},
    "J102": (3.8, 80.0, 0), "J103": (33.0, 88.0, 0), "J805": (139.0, 90.0, 0), "J806": (115.0, 83.0, 0), "J808": (115.0, 95.0, 0),
    "J802": (151.0, 7.0, 0), "J803": (165.5, 7.0, 0), "J801": (195.0, 7.0, 0), "J804": (206.0, 7.0, 0),  # toward the limit's board and the driver, behind
   
    "U301": (243.0, 24.0, 0),  # room on all four sides, for its capacitors
    "U908": (80.0, 19.0, 0), "U909": (120.0, 19.0, 0), "U910": (80.0, 49.5, 0),
}
ISLANDS = {"EL": (144.0, 63.0, 171.0, 83.0), "ER": (173.0, 63.0, 200.0, 83.0)}
ISLAND = re.compile(r"E([LR])_(CAMGND|ISO5V|RECT|S1|S2|BYP|EXP|EXP_I|EXP_P)$")
QUIET = {"GND", "CHASSIS"}
PLANES = {"+3V3", "+5V"}
SOFT = {"CGA5L3X7R1H475K160AE", "CGA4J3X7R1H105K125AE", "CGA3E2X7R1H104K080AE"}
HOT = {"TPS1H200AQDGNRQ1", "TPS26631RGER", "TPS26600RHFR", "CSD19537Q3"}


def region(n: Net, r: str) -> tuple[float, float, float, float]:
    """Where a part may stand, by its sheet and, in the sheets with channels, by its nets."""
    d, nets = n.parts[r], " ".join(sorted(n.ends(r)))
    isl = {m[1] for x in n.ends(r) if (m := ISLAND.match(x))}
    if isl and all(ISLAND.match(x) or x == "CHASSIS" for x in n.ends(r)):
        return ISLANDS["E" + isl.pop()]
    s = d["sheet"]
    if s == "power":
        return (1, 1, 60, 99)
    if s == "motors":
        return (56, 1, 141, 82)
    if s == "cameras":
        m = re.search(r"CAM(\d)_|TRIG_B(\d)|BARC_B(\d)", nets)
        chan = {int(x) for g in re.findall(r"CAM(\d)_|TRIG_B(\d)|BARC_B(\d)", nets) for x in g if x}
        if m and len(chan) == 1:
            i = chan.pop()
            return (202 + 18 * (i - 1), 46, 202 + 18 * i, 92)
        return (204, 34, 328, 56)
    return {"lamps": (138, 1, 214, 62), "eyes": (138, 36, 214, 92), "plate": (138, 1, 226, 99), "mcu": (218, 1, 270, 44),
            "reset": (262, 1, 327, 44), "fibers": (346, 55, 429, 99)}[s]


LABELS = {"J102": "24V IN", "J103": "HAND SWITCH", "J901": "MOTORS", "J806": "LAMP 1", "J808": "LAMP 2", "J805": "EYE LAMP'S PAIR", "J701": "PLATE: SIGNALS",
          "J802": "LIMIT: POWER", "J803": "LIMIT: SIGNALS", "J801": "WARMTH", "J804": "LEVEL", **{f"J50{i}": f"CAM {i}" for i in range(1, 9)}}


def labels(boxes: dict, n: Net) -> list[tuple[str, float, float, tuple[float, float, float, float]]]:
    """What is printed at each plug, where, and the room it needs: behind the plug, or before it at the back edge."""
    out = []
    names = LABELS | {r: d["value"].replace("_", " ") for r, d in n.parts.items() if d["fp"].endswith("HFBR_ST")}
    for r, text in names.items():
        x1, y1, x2, _ = boxes[r]
        x, y = round((x1 + x2) / 2, 3), round(y1 - 1.0, 3)
        half = 0.5 * len(text) + 0.3
        out.append((text, x, y, (x - half, y - 0.9, x + half, y + 0.9)))
    return out


class Floor:
    def __init__(self) -> None:
        self.taken = np.zeros((int(H / CELL), int(W / CELL)), bool)
        self.pads: dict[str, list[tuple[float, float, str]]] = {}
        self.at: dict[str, tuple[float, float, float]] = {}
        self.boxes: dict[str, tuple[float, float, float, float]] = {}

    def mark(self, b, on=True) -> None:
        x1, y1, x2, y2 = (int(round(v / CELL)) for v in b)
        self.taken[max(0, y1):max(0, y2), max(0, x1):max(0, x2)] = on

    def add(self, r, shape, x, y, rot) -> None:
        b, pads = shape[rot]
        self.at[r], self.boxes[r] = (x, y, rot), (x + b[0], y + b[1], x + b[2], y + b[3])
        for net, px, py in pads:
            self.pads.setdefault(net, []).append((x + px, y + py, r))
        self.redraw()

    def take(self, r) -> None:
        del self.at[r], self.boxes[r]
        for k in self.pads:
            self.pads[k] = [p for p in self.pads[k] if p[2] != r]
        self.redraw()

    def redraw(self) -> None:
        self.dirty = True

    def grid(self, extra=()) -> np.ndarray:
        self.taken[:] = False
        for b in (*self.boxes.values(), *extra):
            x1, y1, x2, y2 = (b[0] - GAP) / CELL, (b[1] - GAP) / CELL, (b[2] + GAP) / CELL, (b[3] + GAP) / CELL
            self.taken[max(0, int(np.floor(y1))):max(0, int(np.ceil(y2))), max(0, int(np.floor(x1))):max(0, int(np.ceil(x2)))] = True
        s = np.zeros((self.taken.shape[0] + 1, self.taken.shape[1] + 1), np.int32)
        s[1:, 1:] = self.taken.cumsum(0).cumsum(1)
        return s


def shape_of(n: Net, r: str) -> dict:
    """For each quarter turn: the courtyard, and (net, x, y) of every pad."""
    lib, mod = n.parts[r]["fp"].split(":")
    c = kp.footprint_courtyard_bbox(lib, mod) or (-2.2, -1.2, 2.2, 1.2)
    pads = kp.footprint_pads(lib, mod)
    out = {}
    for rot in (0, 90, 180, 270):
        pts = [kp.place_point(0, 0, rot, x, y) for x in (c[0], c[2]) for y in (c[1], c[3])]
        b = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        out[rot] = (b, [(net, *kp.place_point(0, 0, rot, x, y)) for num, at in pads.items() if (net := n.net.get((r, num))) for x, y, _ in at])
    return out


def pair_mate(n: Net, r: str) -> str | None:
    if n.parts[r]["mpn"] not in SOFT:
        return None
    mid = next(x for x in n.ends(r) if x.startswith("24VM_"))
    return next(q for q in n.on(mid) if q != r and n.parts[q]["mpn"] in SOFT)


def main() -> int:
    n = Net.read()
    parts = [r for r in order() if n.parts[r]["fp"]]
    assert sorted(parts) == sorted(r for r, d in n.parts.items() if d["fp"])
    shapes = {r: shape_of(n, r) for r in parts}
    size = {r: (s[0][0][2] - s[0][0][0]) * (s[0][0][3] - s[0][0][1]) for r, s in shapes.items()}
    before = {}  # the chip each part was drawn after: whose capacitor it is
    last = None
    for r in parts:
        if r[0] == "U":
            last = r
        before[r] = last if last and n.parts[last]["sheet"] == n.parts[r]["sheet"] else None

    fixed = dict(FIXED)
    st = [r for r in parts if n.parts[r]["fp"].endswith("HFBR_ST")]
    for i, r in enumerate(st):
        fixed[r] = (346 + 14 * (i + 0.5) + 3.81, H - FRONT["ST"], 270)  # its port looks along +x
    fixed[next(r for r in parts if r.startswith("H"))] = (*CASE_STUD, 0)
    fl = Floor()
    for r, (x, y, rot) in fixed.items():
        fl.add(r, shapes[r], x, y, rot)
    metal = [(x - 3.45, y - 3.45, x + 3.45, y + 3.45) for x, y in HOLES]
    screws = list(metal)
    screws.append(NOTICE)
    screws += [b for *_, b in labels(fl.boxes, n)]
    plugs = [r for r in parts if r.startswith("J") and not n.parts[r]["fp"].startswith("Jumper")]
    islands = list(ISLANDS.values())

    def cost(r, rot, xs, ys):
        c = np.zeros((len(ys), len(xs)))
        chip = before[r]
        two = len(n.ends(r)) == 2
        for net, px, py in shapes[r][rot][1]:
            others = fl.pads.get(net, [])
            w = 0.02 if net in QUIET else 0.06 if net in PLANES else 1.0
            if r[0] == "C" and chip and two and net not in QUIET and (mine := [p for p in others if p[2] == chip]):
                others, w = mine, 2.0  # its own chip's pin; the ones already served count less
                used = [p for q in fl.at if q[0] == "C" and before.get(q) == chip and q != r for p in fl.pads.get(net, []) if p[2] == q]
            else:
                used = []
            if not others or net in QUIET:
                continue
            d = np.full(c.shape, 1e9)
            for ox, oy, _ in others:
                served = 3.0 * sum(np.hypot(u[0] - ox, u[1] - oy) < 2.6 for u in used)
                d = np.minimum(d, np.abs(xs[None, :] + px - ox) + np.abs(ys[:, None] + py - oy) + served)
            c += w * d
        return c

    def allowed(r, rot, xs, ys, near):
        b = shapes[r][rot][0]
        bad = np.zeros((len(ys), len(xs)), bool)

        def off(q, dist):
            bad[:] |= ((xs[None, :] + b[2] > q[0] - dist) & (xs[None, :] + b[0] < q[2] + dist)
                       & (ys[:, None] + b[3] > q[1] - dist) & (ys[:, None] + b[1] < q[3] + dist))
        if n.parts[r]["mpn"] in SOFT:
            for q in metal + [fl.boxes[p] for p in plugs if p in fl.boxes] + [(CASE_STUD[0] - 3.5, CASE_STUD[1] - 3.5, CASE_STUD[0] + 3.5, CASE_STUD[1] + 3.5)]:
                off(q, near)
            bad |= (xs[None, :] + b[0] < near) | (xs[None, :] + b[2] > W - near) | (ys[:, None] + b[1] < near) | (ys[:, None] + b[3] > H - near)
        if n.parts[r]["mpn"] in HOT:
            for p in plugs:
                if p in fl.boxes:
                    off(fl.boxes[p], 8.0)
        return ~bad

    def best(r):
        reg = region(n, r)
        inside = reg in islands
        extra = [*screws, (CUT[0] - EDGE, CUT[1], CUT[2], CUT[3] + EDGE), *([] if inside else islands)]
        s = fl.grid(extra)
        mate = pair_mate(n, r)
        rots = (0, 90, 180, 270)
        if mate in fl.at:
            rots = tuple(q for q in rots if (q - fl.at[mate][2]) % 180 == 90)
        for grow, near in ((0, 10.0), (0, 5.0), (12, 10.0), (12, 5.0), (30, 5.0)):
            found = None
            if inside and grow:
                break
            for rot in rots:
                b = shapes[r][rot][0]
                lo_x, hi_x = max(reg[0] - grow, EDGE) - b[0], min(reg[2] + grow, W - EDGE) - b[2]
                lo_y, hi_y = max(reg[1] - grow, EDGE) - b[1], min(reg[3] + grow, H - EDGE) - b[3]
                xs, ys = np.arange(np.ceil(lo_x / STEP) * STEP, hi_x + 1e-6, STEP), np.arange(np.ceil(lo_y / STEP) * STEP, hi_y + 1e-6, STEP)
                if not len(xs) or not len(ys):
                    continue
                x1, x2 = np.floor((xs + b[0] - GAP) / CELL + 1e-6).astype(int), np.ceil((xs + b[2] + GAP) / CELL - 1e-6).astype(int)
                y1, y2 = np.floor((ys + b[1] - GAP) / CELL + 1e-6).astype(int), np.ceil((ys + b[3] + GAP) / CELL - 1e-6).astype(int)
                x1, y1 = np.maximum(x1, 0), np.maximum(y1, 0)
                x2, y2 = np.minimum(x2, s.shape[1] - 1), np.minimum(y2, s.shape[0] - 1)
                free = s[np.ix_(y2, x2)] - s[np.ix_(y1, x2)] - s[np.ix_(y2, x1)] + s[np.ix_(y1, x1)] == 0
                free &= allowed(r, rot, xs, ys, near)
                if not free.any():
                    continue
                c = np.where(free, cost(r, rot, xs, ys), 1e12)
                k = np.unravel_index(c.argmin(), c.shape)
                if found is None or c[k] < found[0] - 1e-9:
                    found = (c[k], float(xs[k[1]]), float(ys[k[0]]), rot)
            if found:
                return found
        raise SystemExit(f"no place left for {r} ({n.parts[r]['value']}) in {reg}")

    def channel(r):
        x = region(n, r)
        return round((x[0] - 202) / 18) + 1 if n.parts[r]["sheet"] == "cameras" and x[2] - x[0] == 18 else 0

    def serves(r):
        """A capacitor from a supply pin of its own chip to 0 V, and the chip has its place: it goes next, before the room beside the pin is taken."""
        return r[0] == "C" and before[r] in fl.at and bool(n.ends(r) & QUIET) and bool((n.ends(r) - QUIET) & n.ends(before[r]))

    def search(names, turns):
        left = list(names)
        big = [r for r in left if r[0] == "U" or size[r] > 25]
        while left:
            def pull(r):
                links = sum(1 for net in n.ends(r) - QUIET - PLANES if fl.pads.get(net))
                return (2 if serves(r) else r in big, bool(pair_mate(n, r) in fl.at), links / max(1, len(n.ends(r) - QUIET - PLANES)), size[r])
            r = max(left, key=pull)
            _, x, y, rot = best(r)
            fl.add(r, shapes[r], x, y, rot)
            left.remove(r)
        for turn in range(turns):
            for r in names:
                if turn == turns - 1 and r in big:
                    continue  # the last round is for what stands around the chips
                old = fl.at[r]
                fl.take(r)
                try:
                    _, x, y, rot = best(r)
                except SystemExit:
                    x, y, rot = old
                fl.add(r, shapes[r], x, y, rot)
        total = sum(min((abs(a[0] - b[0]) + abs(a[1] - b[1]) for b in p if b[2] != a[2]), default=0)
                    for net, p in fl.pads.items() if net not in QUIET | PLANES for a in p)
        print(f"{len(names)} parts: {total:.0f} mm from each pad to its nearest neighbor of the same net, summed over the board")

    # the two chips that stand across each island's border: the camera's side of each looks at the island
    for e, (x1, y1, x2, _) in ISLANDS.items():
        across = [r for r in parts if r not in fl.at and any(p.startswith(f"{e}_CAMGND") for p in n.ends(r)) and region(n, r) not in islands and n.parts[r]["sheet"] == "eyes"]
        x = x1 + 1
        for r in sorted(across, key=lambda r: -size[r])[:2]:
            def side(rot):
                p = shapes[r][rot][1]
                ours = [y for net, _, y in p if ISLAND.match(net)]
                rest = [y for net, _, y in p if not ISLAND.match(net)]
                return sum(ours) / len(ours) - sum(rest) / len(rest)
            rot = max(shapes[r], key=side)
            b = shapes[r][rot][0]
            fl.add(r, shapes[r], round((x - b[0]) / STEP) * STEP + STEP, round((y1 - b[3] + 1.5) / STEP) * STEP, rot)
            fixed[r] = fl.at[r]
            x += b[2] - b[0] + 1.5
        islands_y = max(fl.boxes[r][3] for r in across[:2])
        assert islands_y <= y1 + 2.6
    # the eight cameras' channels are alike: the first is worked out, with a screw at either side, and copied 18 mm on
    lanes = {i: [r for r in parts if r not in fixed and channel(r) == i] for i in range(1, 9)}
    assert len({tuple((n.parts[r]["fp"], n.parts[r]["value"]) for r in v) for v in lanes.values()}) == 1
    here = list(screws)
    beside = (220 - 3.45, 81 - 3.45, 220 + 3.45, 81 + 3.45)
    screws.append(beside)
    metal.append(beside)
    search(lanes[1], 6)
    screws[:] = here
    metal.remove(beside)
    for i in range(1, 9):
        for a, b in zip(lanes[1], lanes[i]):
            x, y, rot = fl.at[a]
            if i > 1:
                fl.add(b, shapes[b], x + 18 * (i - 1), y, rot)
            fixed[b] = fl.at[b]
    search([r for r in parts if r not in fl.at], int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    out = {r: [fl.at[r][0], fl.at[r][1], fl.at[r][2]] for r in sorted(fl.at)}
    (BOX / "places.json").write_text("{\n" + ",\n".join(f' "{r}": {json.dumps(v)}' for r, v in out.items()) + "\n}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
