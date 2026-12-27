"""A small router for the adapter's board: joins each net's pads on F.Cu and B.Cu, the same way every run.

Grid search (A*) on a 0.1 mm grid with 45-degree steps. Every other net's copper is kept away by the
clearance plus half the track; a via also keeps from holes and from pads. A net grows from its first
pad to whichever of its pads is nearest, tries its widths in turn (wide first) and the wider clearance
first, and stops the build if a pad cannot be reached: nothing is left unjoined quietly. KiCad's own
rule check is the judge of the result, not this file.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import numpy as np

STEP = 0.1
F, B = 0, 1
LAYER = {F: "F.Cu", B: "B.Cu"}
VIA, DRILL = 0.6, 0.3
HOLE_GAP = 0.25     # hole to copper of another net, and hole to hole
VIA_COST = 2.5      # mm of track a via is worth


@dataclass(frozen=True)
class Pad:
    ref: str
    num: str
    net: str | None
    x: float
    y: float
    w: float
    h: float
    layers: tuple[int, ...]
    drill: float = 0.0
    plated: bool = True
    round: bool = False      # a circle: its corners hold no copper
    clear: float = 0.0       # the clearance its footprint asks for, if more than the board's


@dataclass
class Router:
    width: float
    height: float
    pads: list[Pad]
    allowed: list[tuple[float, float, float, float]]  # copper may be inside the union of these boxes
    tracks: list[tuple[str, int, float, float, float, float, float]] = field(default_factory=list)
    vias: list[tuple[str, float, float]] = field(default_factory=list)
    no_vias: list[tuple[float, float, float, float]] = field(default_factory=list)
    joined: dict = field(default_factory=dict)   # (ref, pad) -> the narrowest track used to reach it

    def __post_init__(self):
        self.nx, self.ny = round(self.width / STEP) + 1, round(self.height / STEP) + 1

    # -- pictures of what is in the way ---------------------------------------------------------------
    def _box(self, a, x0, y0, x1, y1):
        i0, i1 = max(0, math.ceil(x0 / STEP - 1e-6)), min(self.nx - 1, math.floor(x1 / STEP + 1e-6))
        j0, j1 = max(0, math.ceil(y0 / STEP - 1e-6)), min(self.ny - 1, math.floor(y1 / STEP + 1e-6))
        if i0 <= i1 and j0 <= j1:
            a[i0:i1 + 1, j0:j1 + 1] = True

    def _capsule(self, a, x0, y0, x1, y1, r):
        i0, i1 = max(0, math.floor((min(x0, x1) - r) / STEP)), min(self.nx - 1, math.ceil((max(x0, x1) + r) / STEP))
        j0, j1 = max(0, math.floor((min(y0, y1) - r) / STEP)), min(self.ny - 1, math.ceil((max(y0, y1) + r) / STEP))
        if i0 > i1 or j0 > j1:
            return
        gx, gy = np.meshgrid(np.arange(i0, i1 + 1) * STEP, np.arange(j0, j1 + 1) * STEP, indexing="ij")
        dx, dy = x1 - x0, y1 - y0
        n = dx * dx + dy * dy
        t = np.clip(((gx - x0) * dx + (gy - y0) * dy) / n, 0, 1) if n else 0.0
        a[i0:i1 + 1, j0:j1 + 1] |= np.hypot(gx - x0 - t * dx, gy - y0 - t * dy) < r - 1e-6

    def _pad(self, a, p: Pad, grow: float):
        """A pad's rounded outline grown by `grow`: four boxes' worth of straight side, round corners."""
        hw, hh = p.w / 2, p.h / 2
        self._box(a, p.x - hw - grow + 1e-6, p.y - hh, p.x + hw + grow - 1e-6, p.y + hh)
        self._box(a, p.x - hw, p.y - hh - grow + 1e-6, p.x + hw, p.y + hh + grow - 1e-6)
        for sx in (-1, 1):
            for sy in (-1, 1):
                self._capsule(a, p.x + sx * hw, p.y + sy * hh, p.x + sx * hw, p.y + sy * hh, grow)

    def blocked(self, net: str, w: float, clr: float):
        """(tracks[layer], vias): grid points where the middle of a track or a via may not be."""
        inside = np.zeros((self.nx, self.ny), bool)
        inside_via = inside.copy()
        for x0, y0, x1, y1 in self.allowed:
            self._box(inside, x0 + w / 2, y0 + w / 2, x1 - w / 2, y1 - w / 2)
            self._box(inside_via, x0 + VIA / 2, y0 + VIA / 2, x1 - VIA / 2, y1 - VIA / 2)
        t = [~inside, ~inside]
        t = [t[0].copy(), t[1].copy()]
        v = ~inside_via
        for p in self.pads:
            other = p.net != net or p.net is None
            for layer in p.layers:
                if other:
                    self._pad(t[layer], p, w / 2 + max(clr, p.clear))
            if other:
                self._pad(v, p, VIA / 2 + max(clr, p.clear))
            else:  # no via in a pad to be soldered: it would drink the solder
                self._pad(v, p, VIA / 2 + 0.05)
            if p.drill:
                self._capsule(v, p.x, p.y, p.x, p.y, p.drill / 2 + DRILL / 2 + HOLE_GAP)
                if not p.plated:
                    for layer in (F, B):
                        self._pad(t[layer], p, w / 2 + HOLE_GAP)
        for n, layer, x0, y0, x1, y1, tw in self.tracks:
            if n != net:
                self._capsule(t[layer], x0, y0, x1, y1, tw / 2 + w / 2 + clr)
                self._capsule(v, x0, y0, x1, y1, tw / 2 + VIA / 2 + clr)
        for n, x, y in self.vias:
            if n != net:
                for layer in (F, B):
                    self._capsule(t[layer], x, y, x, y, VIA / 2 + w / 2 + clr)
                self._capsule(v, x, y, x, y, VIA + clr)
            else:
                self._capsule(v, x, y, x, y, DRILL + HOLE_GAP)
        for box in self.no_vias:
            self._box(v, *box)
        return t, v

    # -- one connection -------------------------------------------------------------------------------
    def _cells(self, p: Pad, w: float) -> list[tuple[int, int, int]]:
        sx, sy = max(p.w / 2 - max(w / 2, 0.1), 0.05), max(p.h / 2 - max(w / 2, 0.1), 0.05)
        a = np.zeros((self.nx, self.ny), bool)
        if p.round:
            self._capsule(a, p.x, p.y, p.x, p.y, sx)
        else:
            self._box(a, p.x - sx, p.y - sy, p.x + sx, p.y + sy)
        return [(layer, int(i), int(j)) for i, j in np.argwhere(a) for layer in p.layers]

    def _search(self, starts, goals: set, t, v, goal_via: bool = False, limit: int = 1_500_000):
        """Cheapest way from a start to a goal point (or, with goal_via, to where a via fits)."""
        if goals:
            gi = [g[1] for g in goals]
            gj = [g[2] for g in goals]
            box = min(gi), max(gi), min(gj), max(gj)
        else:
            box = None

        ny, size = self.ny, self.nx * self.ny
        shut = t[0].tobytes() + t[1].tobytes()
        no_via = v.tobytes()
        want = {g[0] * size + g[1] * ny + g[2] for g in goals}
        root = 0.41421

        def ahead(i, j):
            if box is None:
                return 0.0
            dx = box[0] - i if i < box[0] else i - box[1] if i > box[1] else 0
            dy = box[2] - j if j < box[2] else j - box[3] if j > box[3] else 0
            return (dx + root * dy if dx > dy else dy + root * dx) * STEP

        # a point is one number: layer * size + i * ny + j
        steps = [(di, dj, di * ny + dj, STEP * (1.41421 if di and dj else 1.0))
                 for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))]
        best, came, heap, done = {}, {}, [], set()
        for layer, i, j in sorted(starts):
            s = layer * size + i * ny + j
            if not shut[s]:
                best[s] = 0.0
                heap.append((ahead(i, j), 0.0, s, 0))
        heapq.heapify(heap)
        while heap:
            _, g, node, d = heapq.heappop(heap)
            if node in done:
                continue
            done.add(node)
            flat = node % size
            if node in want or (goal_via and not no_via[flat]):
                path = [node]
                while node in came:
                    node = came[node]
                    path.append(node)
                return [(n // size, n % size // ny, n % size % ny) for n in reversed(path)]
            if len(done) > limit:
                return None
            i, j = divmod(flat, ny)
            for di, dj, move, length in steps:
                if not (0 <= i + di < self.nx and 0 <= j + dj < ny):
                    continue
                nxt = node + move
                if shut[nxt] or nxt in done:
                    continue
                cost = g + length + (0.06 if d and d != move else 0.0)
                if cost < best.get(nxt, 1e9) - 1e-9:
                    best[nxt] = cost
                    came[nxt] = node
                    heapq.heappush(heap, (cost + ahead(i + di, j + dj), cost, nxt, move))
            if not no_via[flat]:
                nxt = (node + size) % (2 * size)
                cost = g + VIA_COST
                if not shut[nxt] and cost < best.get(nxt, 1e9) - 1e-9:
                    best[nxt] = cost
                    came[nxt] = node
                    heapq.heappush(heap, (cost + ahead(i, j), cost, nxt, 0))
        return None

    def _keep(self, net: str, path, w: float):
        """Write a path down as straight tracks and vias."""
        k = 0
        while k < len(path) - 1:
            (l0, i0, j0), (l1, i1, j1) = path[k], path[k + 1]
            if l0 != l1:
                at = (net, round(i0 * STEP, 4), round(j0 * STEP, 4))
                if at not in self.vias:
                    self.vias.append(at)
                k += 1
                continue
            d = (i1 - i0, j1 - j0)
            m = k + 1
            while m + 1 < len(path) and path[m + 1][0] == l0 and \
                    (path[m + 1][1] - path[m][1], path[m + 1][2] - path[m][2]) == d:
                m += 1
            self.tracks.append((net, l0, round(i0 * STEP, 4), round(j0 * STEP, 4),
                                round(path[m][1] * STEP, 4), round(path[m][2] * STEP, 4), w))
            k = m

    # -- a net ----------------------------------------------------------------------------------------
    def net(self, name: str, widths: tuple[float, ...], clearances: tuple[float, ...] = (0.2, 0.15), first: str | None = None):
        pads = [p for p in self.pads if p.net == name]
        assert len(pads) > 1, f"{name}: one pad"
        start = next((p for p in pads if p.ref == first), pads[0])
        have = [start]
        todo = [p for p in pads if p is not start]
        # pads of one part that overlap (a socket's stacked contacts) are joined already
        copper: list[tuple[int, int, int]] = []
        while todo:
            touching = [p for p in todo if any(self._touch(p, q) for q in have)]
            if touching:
                have += touching
                todo = [p for p in todo if p not in touching]
                continue
            for w, clr in [(w, c) for w in widths for c in clearances]:
                t, v = self.blocked(name, w, clr)
                starts = set(copper) | {c for p in have for c in self._cells(p, w)}
                goals = {c for p in todo for c in self._cells(p, w)}
                path = self._search(starts, goals, t, v)
                if path:
                    break
            else:
                raise RuntimeError(f"{name}: no way to {[(p.ref, p.num) for p in todo]}")
            self._keep(name, path, w)
            copper += path + [(1 - a[0], a[1], a[2]) for a, b in zip(path, path[1:]) if a[0] != b[0]]
            end = path[-1]
            hit = [p for p in todo if end in set(self._cells(p, w))]
            for p in hit:
                self.joined[(p.ref, p.num)] = w
            have += hit
            todo = [p for p in todo if p not in hit]

    @staticmethod
    def _touch(p: Pad, q: Pad) -> bool:
        return bool(set(p.layers) & set(q.layers)) and abs(p.x - q.x) < (p.w + q.w) / 2 - 0.05 \
            and abs(p.y - q.y) < (p.h + q.h) / 2 - 0.05

    def to_plane(self, name: str, widths: tuple[float, ...], clearances=(0.2, 0.15), only=None):
        """Every surface pad of `name` gets its own short track to a via into the inner planes; `only` names parts to serve before the rest."""
        holes = [p for p in self.pads if p.net == name and p.drill]
        for p in [p for p in self.pads if p.net == name and not p.drill]:
            if any(self._touch(p, q) for q in holes) or (p.ref, p.num) in self.joined or (only and p.ref not in only):
                continue
            for w, clr in [(w, c) for w in widths for c in clearances]:
                t, v = self.blocked(name, w, clr)
                goals = {c for q in holes for c in self._cells(q, w)}
                path = self._search(set(self._cells(p, w)), set(), t, v, goal_via=True)
                near = [q for q in holes if math.hypot(q.x - p.x, q.y - p.y) < 3.0]
                if near:  # the part's own plated pad may be nearer than any free place
                    other = self._search(set(self._cells(p, w)), {c for q in near for c in self._cells(q, w)}, t, v)
                    if other and (not path or len(other) <= len(path)):
                        path = other
                if path:
                    break
            else:
                raise RuntimeError(f"{name}: no via for {p.ref}.{p.num}")
            assert goals is not None
            self._keep(name, path, w)
            at = (name, round(path[-1][1] * STEP, 4), round(path[-1][2] * STEP, 4))
            if path[-1] not in {c for q in holes for c in self._cells(q, w)} and at not in self.vias:
                self.vias.append(at)
            self.joined[(p.ref, p.num)] = w

    def stitch(self, name: str, pitch: float):
        """More vias of `name` wherever one fits on a grid, so both outer pours join the inner planes."""
        _, v = self.blocked(name, 0.3, 0.2)
        n = 0
        for a in range(1, int(self.width / pitch) + 1):
            for b in range(1, int(self.height / pitch) + 1):
                i, j = round(a * pitch / STEP), round(b * pitch / STEP)
                if i < self.nx and j < self.ny and not v[i, j]:
                    self.vias.append((name, round(i * STEP, 4), round(j * STEP, 4)))
                    n += 1
        return n
