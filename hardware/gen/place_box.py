"""Finds a place for every part of the eye box's board, and writes hardware/box/places.json.

By hand: the board's size, what stands on its edge, the holes, the big parts, and the region of each group (REGIONS). By search: everything
else. Each part goes where the lines to what is already placed are shortest; then every small part is lifted and set down again a few times.
What the search may never do, tests/test_box_layout.py holds on the finished board:
- a ceramic across 24 V keeps 10 mm from screws, edges and plugs (5 where ten can't be had), and the two of a pair stand at right angles, but where one is right at a chip's pin;
- the electronic fuse and the switches, which may heat without a limit ending it, keep 8 mm from every plug's plastic;
- nothing but the cameras' isolated parts stands on their two islands;
- what box_net.ties() names stands within its distance of the pin it serves.

    python3 hardware/gen/place_box.py [turns [start]]

Takes one to two minutes. **places.json isn't the bare result:** of start 6, C911, C912 and R887 changed places by hand, 3 mm that the search had left; then
C322 to C324, D109, D706, D807, R312 and U837 were set by hand, when the ADC's lines got their capacitors.
gen_box_pcb.py only reads the result, so the same places give the same board.
"""

from __future__ import annotations

import json
import re
import sys

import kicad_pcb as kp
import numpy as np
from box_net import BOX, GROUND, Net, order, owners, ties

W, H = 430.0, 100.0  # mm; the front edge, y = H, has every plug that leaves the case
STEP = 0.5  # mm, the grid parts are set on
CELL = 0.25
GAP = 0.15  # mm around each courtyard
SCREW = 4.0  # mm from a hole's center to the nearest part: a washer of 7 mm fits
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
    "J102": (3.8, 80.0, 0), "J103": (33.0, 88.0, 0), "J805": (136.0, 88.5, 0), "J806": (115.0, 81.0, 0), "J808": (115.0, 93.5, 0),
    "D613": (171.7, 74.3, 270), "D608": (190.0, 74.0, 270),  # the clamps from a camera's lines to the case stand across its island's border
    "J802": (151.5, 6.5, 0), "J803": (163.0, 6.5, 0), "J801": (197.5, 6.5, 0), "J804": (204.5, 6.5, 0),  # toward the limit's board and the driver, behind
    "U301": (243.0, 24.0, 0),  # room on all four sides, for its capacitors
    "U501": (238.0, 41.0, 270), "U502": (310.0, 41.0, 270),  # above the four channels each serves
    "U908": (79.0, 19.0, 0), "U909": (118.8, 19.0, 0), "U910": (79.0, 49.5, 0),
}
ISLANDS = {"ER": (148.0, 55.0, 174.0, 75.0), "EL": (176.0, 55.0, 202.0, 75.0)}  # with room before them for the clamps at the plug; the left camera at the right: so do its contacts lie in the plate's plug
ISLAND = re.compile(r"E([LR])_(CAMGND|ISO5V|RECT|S1|S2|BYP|EXP|EXP_I|EXP_P)$")
QUIET = {"GND", "CHASSIS"}
PLANES = {"+3V3", "+5V"}
SOFT = {"CGA5L3X7R1H475K160AE", "CGA4J3X7R1H105K125AE", "CGA3E2X7R1H104K080AE"}
#: short on purpose: a converter's switching node, its boost, what follows a switch
SHORT = re.compile(r"(5|15)V_(SW|BOOT|FB)|24V_[SD](5|15)|MCU_VREG_LX|E[LR]_(S1|S2|D1|D2)|E15V_SW")
#: each converter with what TI's example (SNVSB49, figure 12-2) sets around it: input pairs at both sides, each pair folded back beside itself so that
#: its loop closes at the chip's VIN and GND; coil and output capacitors behind; BOOT, VCC and feedback in front
CONVERTERS = {"U104": (20.5, 24.0), "U105": (41.0, 24.0)}
#: the behavior lamps' limiters and what sets and reads them (WELFARE item 2): a strip where nothing else may stand
LIMITERS, STRIP = (101, 28, 214, 99), (101, 33.5, 127, 77)
#: ... each a fixed block round its chip, the second turned round, so that its output looks at the plugs: x, y, rotation
BLOCKS = {"LAMP_B1": (110.6, 46.0, 0), "LAMP_B2": (110.6, 57.4, 180)}
HOT = {"TPS1H200AQDGNRQ1", "TPS26631RGER", "TPS26600RHFR", "CSD19537Q3"}


def region(n: Net, r: str) -> tuple[float, float, float, float]:
    """Where a part may stand, by its sheet and, in the sheets with channels, by its nets."""
    d = n.parts[r]
    nets = " ".join(sorted(n.ends(r) | (n.ends(m) if (m := pair_mate(n, r)) else set())))  # the second of a pair belongs where the first does
    isl = {m[1] for x in n.ends(r) if (m := ISLAND.match(x))}
    if isl and all(ISLAND.match(x) or x == "CHASSIS" for x in n.ends(r)):
        return ISLANDS["E" + isl.pop()]
    s = d["sheet"]
    if (d["mpn"].startswith("BAT54S") or (r[0] == "C" and re.search("I_LAMP_B|I_LED|LED_LIMIT_THR|LEVEL_RB", nets))) and any("U301" in n.on(x) for x in n.ends(r) - QUIET - PLANES):
        return (206, 1, 276, 60)  # the clamps of what comes from afar stand at the MCU
    if s == "lamps" and re.search(r"LAMP_B\d_(\w*24V\w*|RTN|ILIM|DVDT|AMP|I|MODE|FLT_C|LINE\w*)\b", nets):
        return LIMITERS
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
    turns, seed = (int(x) for x in (sys.argv[1:] + ["4", "6"][len(sys.argv) - 1:]))  # of twelve starts on 2026-12-28 the one nearest to every distance
    rng = np.random.default_rng(seed)
    n = Net.read()
    parts = [r for r in order() if n.parts[r]["fp"]]
    assert sorted(parts) == sorted(r for r, d in n.parts.items() if d["fp"])
    shapes = {r: shape_of(n, r) for r in parts}
    size = {r: (s[0][0][2] - s[0][0][0]) * (s[0][0][3] - s[0][0][1]) for r, s in shapes.items()}
    chip = {c: (r, net) for c, (r, net) in owners(n).items()}  # capacitor -> the chip or coil it serves, on which net
    limits = ties(n)
    first = {q: c for c in chip if (q := pair_mate(n, c))}  # the second of a pair -> the first, which stands at the pin

    fixed = dict(FIXED)
    st = [r for r in parts if n.parts[r]["fp"].endswith("HFBR_ST")]
    for i, r in enumerate(st):
        fixed[r] = (346 + 14 * (i + 0.5) + 3.81, H - FRONT["ST"], 270)  # its port looks along +x
    fixed[next(r for r in parts if r.startswith("H"))] = (*CASE_STUD, 0)
    fl = Floor()
    for r, (x, y, rot) in fixed.items():
        fl.add(r, shapes[r], x, y, rot)
    metal = [(x - SCREW, y - SCREW, x + SCREW, y + SCREW) for x, y in HOLES]
    screws = list(metal)
    screws.append(NOTICE)
    screws += [b for *_, b in labels(fl.boxes, n)]
    plugs = [r for r in parts if r.startswith("J") and not n.parts[r]["fp"].startswith("Jumper")]
    islands = list(ISLANDS.values())

    def cost(r, rot, xs, ys):
        c = np.zeros((len(ys), len(xs)))
        serves, on = chip.get(r, (None, ""))
        for net, px, py in shapes[r][rot][1]:
            others, used = fl.pads.get(net, []), []
            tied = next(((to, mm) for on_, to, mm in limits.get(r, []) if on_ == net and to in fl.at), None)
            w = 0.02 if net in QUIET else 0.06 if net in PLANES else 4.0 if SHORT.fullmatch(net) else 1.0
            if serves in fl.at and net == on:  # its own chip's pin, as near as can be; the pins already served count less
                w = 8.0 if size[r] < 12 else 3.0
                others = [p for p in others if p[2] == serves]
                used = [p for q in fl.at if q != r and chip.get(q, (None,))[0] == serves for p in fl.pads.get(net, []) if p[2] == q]
            elif r in first and first[r] in fl.at and net not in QUIET:
                w, others = 8.0, [p for p in others if p[2] == first[r]]
            elif GROUND.fullmatch(net) and (at := serves if r not in first else chip[first[r]][0]) in fl.at and (own := [p for p in others if p[2] == at]):
                w, others = 2.0, own  # and the way back to the chip's own ground is short
            elif net in QUIET:
                continue
            if not others:
                continue
            d = np.full(c.shape, 1e9)
            for ox, oy, _ in others:
                served = 3.0 * sum(np.hypot(u[0] - ox, u[1] - oy) < 4 for u in used)
                d = np.minimum(d, np.abs(xs[None, :] + px - ox) + np.abs(ys[:, None] + py - oy) + served)
            c += w * d
            if tied:  # pad to pad, and steeply dearer past the limit
                far = np.full(c.shape, 1e9)
                for ox, oy, q in fl.pads.get(net, []):
                    if q == tied[0]:
                        far = np.minimum(far, np.hypot(xs[None, :] + px - ox, ys[:, None] + py - oy))
                c += np.maximum(0, far - 0.8 * tied[1]) * 40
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
                    off(fl.boxes[p], 13.0)  # 8 for the heat; 5 more, so that its capacitors reach its pin and still keep 10
        return ~bad

    def best(r):
        reg = region(n, r)
        if (its := chip.get(first.get(r, r))) and region(n, its[0]) == LIMITERS:  # a supply's capacitor may go where its chip may
            reg = LIMITERS
        inside = reg in islands
        extra = [*screws, *([] if reg == LIMITERS else [STRIP]), (CUT[0] - EDGE, CUT[1], CUT[2], CUT[3] + EDGE), *([] if inside else islands), *([] if inside or any(ISLAND.match(x) for x in n.ends(r)) else [(a - 1.5, b - 1.5, c + 1.5, d + 1.5) for a, b, c, d in islands] + [
            (x - 3, y - 3, x + 3, y + 3) for net, p in fl.pads.items() if ISLAND.match(net) for x, y, q in p if q != "J701"])]  # 2 mm of gap from pad to pad
        s = fl.grid(extra)
        mate = pair_mate(n, r)
        rots = (0, 90, 180, 270)
        if mate in fl.at and min([mm for *_, mm in limits.get(first.get(r, r), [])], default=99) > 5:  # right at a chip the loop must be small; there they may lie side by side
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

    def turn_of(r):
        """A chip's own capacitors go right after it, the smallest first, before the room beside its pins is taken."""
        if r in first:
            return 5 if first[r] in fl.at else 0
        return max([5 - mm / 10 for _, to, mm in limits.get(r, []) if to in fl.at], default=0)

    def search(names, turns, spoken=True):
        left = list(names)
        luck = dict(zip(names, rng.random(len(names)) * (0.3 if seed else 0)))
        big = [r for r in left if r[0] == "U" or size[r] > 25]
        while left:
            def pull(r):
                waits = r in limits and not any(to in fl.at for _, to, _ in limits[r]) and any(to in left for _, to, _ in limits[r])
                links = sum(1 for net in n.ends(r) - QUIET - PLANES if fl.pads.get(net))
                own = turn_of(r)
                return (own > 0 or (r in big and not waits), own, -size[r] if own else 0, links / max(1, len(n.ends(r) - QUIET - PLANES)) + luck[r], size[r])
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
        mend(names, spoken)
        total = sum(min((abs(a[0] - b[0]) + abs(a[1] - b[1]) for b in p if b[2] != a[2]), default=0)
                    for net, p in fl.pads.items() if net not in QUIET | PLANES for a in p)
        spoken and print(f"{len(names)} parts: {total:.0f} mm from each pad to its nearest neighbor of the same net, summed over the board")
        return round(sum(over(r) for r in names), 1), total

    def over(r):
        """mm past each of a part's limits, summed."""
        out = 0.0
        for net, to, mm in limits.get(r, []):
            if r in fl.at and to in fl.at:
                own = [p for p in fl.pads[net] if p[2] == r]
                out += max(0.0, min(np.hypot(a[0] - b[0], a[1] - b[1]) for a in own for b in fl.pads[net] if b[2] == to) - mm)
        return out

    def tight(q):
        return min([mm for *_, mm in limits.get(first.get(q, q), [])], default=99)

    def mend(names, spoken):
        """What still stands past its limit gets its place: the smaller, looser parts around the pin are lifted, it is set down, then they are."""
        free = [r for r in names if r[0] not in "UJ"]
        for _ in range(4):
            for r in sorted((r for r in free if over(r) > 0.01), key=over, reverse=True):
                was = sum(over(q) for q in limits)
                net, to, mm = min((t for t in limits[r] if t[1] in fl.at), key=lambda t: t[2])
                mates = [q for q in (pair_mate(n, r),) if q in free]
                reach = mm + size[r] ** 0.5 / 2
                gone = [q for q in free if q != r and q not in mates and tight(q) > mm - 1e-9 and size[q] < 40 and any(
                    fl.boxes[q][0] < x + reach and fl.boxes[q][2] > x - reach and fl.boxes[q][1] < y + reach and fl.boxes[q][3] > y - reach for x, y, p in fl.pads[net] if p == to)]
                old = {q: fl.at[q] for q in (r, *mates, *gone)}
                for q in old:
                    fl.take(q)
                try:
                    for q in (r, *mates, *sorted(gone, key=lambda q: (tight(q), -size[q]))):
                        _, x, y, rot = best(q)
                        fl.add(q, shapes[q], x, y, rot)
                    worse = sum(over(q) for q in limits) > was - 0.05
                except SystemExit:
                    worse = True
                if worse:
                    for q in old:
                        if q in fl.at:
                            fl.take(q)
                    for q, at in old.items():
                        fl.add(q, shapes[q], *at)
        spoken and polish(free)
        spoken and print("past their limit, mm:", {r: round(over(r), 1) for r in names if over(r) > 0.01})

    def polish(free):
        """Round a chip that still has a part too far off: everything small is lifted and set down in many orders, and the best is kept."""
        def lines(names):
            return sum(min((abs(x - a) + abs(y - b) for a, b, p in fl.pads[net] if p != q), default=0) for q in names for net, ps in fl.pads.items() if net not in QUIET | PLANES
                       for x, y, p in ps if p == q)
        for u in sorted({to for r in free if over(r) > 0.01 for _, to, _ in limits[r]}):
            if not any(over(r) > 0.01 for r in free if any(to == u for _, to, _ in limits.get(r, []))):
                continue
            b = fl.boxes[u]
            lift = [q for q in free if size[q] < 30 and fl.boxes[q][0] < b[2] + 7 and fl.boxes[q][2] > b[0] - 7 and fl.boxes[q][1] < b[3] + 7 and fl.boxes[q][3] > b[1] - 7]
            mates = {q: pair_mate(n, q) for q in lift}
            lift += [m for m in mates.values() if m and m in free and m not in lift]
            kept = {q: fl.at[q] for q in lift}
            score = (round(sum(over(q) for q in limits), 2), lines(lift))
            for _ in range(80):
                luck = {q: rng.normal(0, 2.5) for q in lift}
                for q in lift:
                    fl.take(q)
                try:
                    for q in sorted(lift, key=lambda q: (tight(q) + luck[first.get(q, q)] + (0.1 if q in first else 0))):
                        _, x, y, rot = best(q)
                        fl.add(q, shapes[q], x, y, rot)
                    now = (round(sum(over(q) for q in limits), 2), lines(lift))
                except SystemExit:
                    now = (1e9, 0)
                if now < score:
                    score, kept = now, {q: fl.at[q] for q in lift}
                for q in lift:
                    if q in fl.at:
                        fl.take(q)
                for q, at in kept.items():
                    fl.add(q, shapes[q], *at)

    for u, (ux, uy) in CONVERTERS.items():
        name = next(x for x in n.ends(u) if x.endswith("V_SW"))[:-3]
        vin, out, drawn = n.net[(u, "2")], "+" + name, order()

        def one(net, kind, *more):
            return next(q for q in n.on(f"{name}_{net}") if q[0] == kind and all(m in n.ends(q) for m in more))
        coil = one("SW", "L")
        caps = [c for c, (q, _) in chip.items() if q == coil]
        pairs = sorted((c for c, (q, net) in chip.items() if q == u and net == vin), key=lambda c: (size[c], drawn.index(c)))
        across = {coil}  # stand upright: the coil, and one of the pair that isn't right at the pin
        put = {}  # part -> x, y, the net of the pad that looks at the point after it
        for c, (x, y, back) in zip(pairs, ((-3.3, -0.4, -2.5), (3.3, -0.4, -2.5), (-7.35, -0.4, -2.85), (7.35, -0.4, -2.85), (-7.35, 2.1, 5.75)), strict=True):
            put[c], put[pair_mate(n, c)] = (x, y, vin, 0, 0), (x, back, "GND", 0, 9 if back > 0 else 0)
            if back > 0:
                across.add(pair_mate(n, c))
        half, wide = shapes[coil][90][0][3], shapes[coil][90][0][2]
        cy = -3.75 - half
        put |= {one("BOOT", "C"): (-3.1, 1.5, f"{name}_BOOT", 0, 0), one("VCC", "C"): (0, 2.9, f"{name}_VCC", -9, 0), one("FB", "R", "GND"): (3.1, 1.5, f"{name}_FB", 0, 0),
                one("FB", "R", out): (3.1, 3.1, f"{name}_FB", 0, 0), one("FB", "C"): (3.1, 4.7, f"{name}_FB", 0, 0), coil: (0, cy, f"{name}_SW", 0, 0)}
        for c, (side, dy) in zip(caps, ((-1, -1.8), (1, -1.8), (-1, 1.5)), strict=True):
            put[c] = (side * (wide + 2.6), cy + dy, out, 0, cy)
        fl.add(u, shapes[u], ux, uy, 0)
        for r, (dx, dy, net, tx, ty) in put.items():
            turn = min((90, 270) if r in across else (0, 180), key=lambda q: min(np.hypot(dx + px - tx, dy + py - ty) for a, px, py in shapes[r][q][1] if a == net))
            fl.add(r, shapes[r], round(ux + dx, 3), round(uy + dy, 3), turn)
        for r in (u, *put):
            fixed[r] = fl.at[r]

    for p, (ux, uy, rot) in BLOCKS.items():
        def on(net, mpn="", *more):
            return next(q for q in n.on(f"{p}_{net}") if n.parts[q]["mpn"].startswith(mpn) and all(f"{p}_{m}" in n.ends(q) or m in n.ends(q) for m in more))
        u, amp = on("ILIM", "TPS26600"), on("I", "INA299")
        into, out = (next(c for c, (q, net) in chip.items() if q == u and net == f"{p}_{x}") for x in ("SW24V", "OUT24V"))
        d1, d2 = (q for q in n.on(f"{p}_OUT24V") if n.parts[q]["mpn"].startswith("PMEG"))
        put = {into: (-1.2, 4.45, f"{p}_SW24V", -9, 4.45), pair_mate(n, into): (2.5, 4.45, "GND", 9, 4.45), out: (-1.2, -4.45, f"{p}_OUT24V", -9, -4.45), pair_mate(n, out): (-1.2, -6.8, "GND", 9, -6.8),
               on("DVDT", "GCM"): (2.35, -4.2, f"{p}_DVDT", 0, -4.2), on("ILIM", "RC1206"): (5.35, -1.95, f"{p}_ILIM", 0, -1.95), on("MODE", "RC0603"): (4.6, 0.35, f"{p}_MODE", 0, 0.35),
               d1: (-6.4, -4.6, f"{p}_OUT24V", 0, -4.6), d2: (-6.4, -1.2, f"{p}_OUT24V", 0, -1.2), on("OUT24V", "WSL2512"): (-1.6, -10.0, f"{p}_OUT24V", -9, -10.0)}
        spin = -1 if rot else 1
        for r, (dx, dy, net, tx, ty) in {u: (0, 0, "", 0, 0), amp: (4.7, -9.9, "", 0, 0), **put}.items():
            turn = rot if not net else min((0, 180), key=lambda q: min(np.hypot(spin * dx + px - spin * tx, spin * dy + py - spin * ty) for a, px, py in shapes[r][q][1] if a == net))
            fl.add(r, shapes[r], round(ux + spin * dx, 3), round(uy + spin * dy, 3), turn)
            fixed[r] = fl.at[r]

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
    beside = (220 - SCREW, 81 - SCREW, 220 + SCREW, 81 + SCREW)
    screws.append(beside)
    metal.append(beside)
    switch = next(r for r in lanes[1] if n.parts[r]["mpn"] == "TPS1H200AQDGNRQ1")
    rest = [r for r in lanes[1] if r != switch]
    tries = []
    for rot in (0, 90, 180, 270):  # the switch by hand's reach: every turn at a few spots, and the channel that comes out best
        for x in (206.0, 209.0, 212.0, 215.0):
            for y in (62.0, 65.0, 68.0):
                fl.add(switch, shapes[switch], x, y, rot)
                try:
                    tries.append((*search(rest, 1, spoken=False), x, y, rot))
                except SystemExit:
                    pass
                for r in lanes[1]:
                    if r in fl.at:
                        fl.take(r)
    *_, x, y, rot = min(tries)
    fl.add(switch, shapes[switch], x, y, rot)
    search(rest, 5)
    screws[:] = here
    metal.remove(beside)
    for i in range(1, 9):
        for a, b in zip(lanes[1], lanes[i]):
            x, y, rot = fl.at[a]
            if i > 1:
                fl.add(b, shapes[b], x + 18 * (i - 1), y, rot)
            fixed[b] = fl.at[b]
    search([r for r in parts if r not in fl.at], turns)
    out = {r: [fl.at[r][0], fl.at[r][1], fl.at[r][2]] for r in sorted(fl.at)}
    (BOX / "places.json").write_text("{\n" + ",\n".join(f' "{r}": {json.dumps(v)}' for r, v in out.items()) + "\n}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
