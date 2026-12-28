"""The drawn schematic's netlist, read back through KiCad: what the board's generator and its tests both start from."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

BOX = Path(__file__).resolve().parent.parent / "box"
SHEETS = ("power", "reset", "mcu", "fibers", "cameras", "eyes", "plate", "lamps", "motors")
_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse(text: str) -> list:
    stack: list[list] = [[]]
    for m in _TOKEN.finditer(text):
        if m[1]:
            stack.append([])
        elif m[2]:
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m[3] if m[3] is not None else m[4])
    assert len(stack) == 1 and len(stack[0]) == 1, "unbalanced s-expression"
    return stack[0][0]


def kids(node: list, key: str) -> list:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def val(node: list, key: str) -> str:
    found = kids(node, key)
    return found[0][1] if found and len(found[0]) > 1 else ""


class Net:
    """parts[ref], net[(ref, pin)], nodes[net]."""

    def __init__(self, tree: list) -> None:
        self.parts, self.net, self.nodes, self.kind = {}, {}, {}, {}
        for c in kids(kids(tree, "components")[0], "comp"):
            fields = {val(f, "name"): f[2] for g in kids(c, "fields") for f in kids(g, "field") if len(f) > 2 and isinstance(f[2], str)}
            path = kids(c, "sheetpath")[0]
            self.parts[val(c, "ref")] = {
                "value": val(c, "value"), "fp": val(c, "footprint"), "mpn": fields.get("MPN", ""), "sheet": val(path, "names").strip("/"),
                "dnp": any(val(p, "name") == "dnp" for p in kids(c, "property")), "fields": {k: v for k, v in fields.items() if k not in ("Footprint", "Datasheet", "Description")}, "path": val(path, "tstamps") + val(c, "tstamps")}
        for x in kids(kids(tree, "nets")[0], "net"):
            self.nodes[val(x, "name")] = [(val(k, "ref"), val(k, "pin")) for k in kids(x, "node")]
            self.net.update({k: val(x, "name") for k in self.nodes[val(x, "name")]})
            self.kind.update({(val(k, "ref"), val(k, "pin")): val(k, "pintype").split("+")[0] for k in kids(x, "node")})
        self._ends: dict[str, set[str]] = {}
        for (r, _), name in self.net.items():
            self._ends.setdefault(r, set()).add(name)

    @classmethod
    def read(cls, sheet: Path | str = BOX / "box.kicad_sch") -> Net:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "box.net"
            subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sheet)],
                           check=True, capture_output=True)
            return cls(parse(out.read_text()))

    def ends(self, r: str) -> set[str]:
        return self._ends.get(r, set())

    def on(self, net: str) -> list[str]:
        return sorted({r for r, _ in self.nodes[net]})


GROUND = re.compile(r"GND|E[LR]_CAMGND")
#: power pins that need no capacitor: a switch's output, a converter's switching node, the point between the two input transistors, a chip's lifted ground
BARE = re.compile(r".*_(SW|LX|LIFT)|24V_(FET|S\d+)|CAM\d_SW24V|LAMP_B\d_SW24V|MOTOR_M24V")


def supplies(n: Net) -> dict[tuple[str, str], list[str]]:
    """(chip, net) -> pins: every net a chip is fed by or feeds as a regulator, as its symbol says, for every chip of the board."""
    out: dict[tuple[str, str], list[str]] = {}
    for (r, p), kind in n.kind.items():
        net = n.net[(r, p)]
        bare = BARE.fullmatch(net) and not (kind == "power_in" and net.endswith("SW24V"))  # a lamp's switch feeds its limiter, whose input does need one
        if r[0] == "U" and n.parts[r]["fp"] and kind in ("power_in", "power_out") and not GROUND.fullmatch(net) and not bare:
            out[(r, net)] = sorted(q for (c, q), x in n.net.items() if c == r and x == net)
    return out


def to_ground(n: Net, net: str) -> list[tuple[str, ...]]:
    """The capacitors from a net to 0 V: one, or two in series, the one at the net first."""
    out = []
    for c in n.on(net):
        if c[0] != "C":
            continue
        far = next(iter(n.ends(c) - {net}), "")
        if GROUND.fullmatch(far):
            out.append((c,))
        elif far.startswith("24VM_"):
            out += [(c, m) for m in n.on(far) if m[0] == "C" and m != c and any(GROUND.fullmatch(x) for x in n.ends(m))]
    return out


def owners(n: Net) -> dict[str, tuple[str, str]]:
    """capacitor -> (the chip it serves, on which net). On a net of several chips it is the one drawn just before it; else a chip of the same sheet that has none yet."""
    feeds = supplies(n)
    drawn = order()
    out: dict[str, tuple[str, str]] = {}
    has: dict[tuple[str, str], int] = {k: 0 for k in feeds}
    for net in sorted({net for _, net in feeds}):
        chips = [r for r, x in feeds if x == net]
        waiting = sorted(to_ground(n, net), key=lambda c: drawn.index(c[0]))
        late = []
        for c in waiting:
            before = next((r for r in reversed(drawn[:drawn.index(c[0])]) if r[0] == "U"), None)
            coil = next((q for q in n.on(net) if q[0] == "L" and before and (n.ends(q) - {net}) & {x for x in n.ends(before) if x.endswith("V_SW")}), None)
            if coil:  # a converter's output capacitors belong to its coil
                out[c[0]] = (coil, net)
            elif before in chips and n.parts[before]["sheet"] == n.parts[c[0]]["sheet"]:
                out[c[0]] = (before, net)
                has[(before, net)] += 1
            else:
                late.append(c)
        for c in late:
            near = [r for r in chips if n.parts[r]["sheet"] == n.parts[c[0]]["sheet"]]
            if near:
                r = min(near, key=lambda r: (has[(r, net)], abs(drawn.index(r) - drawn.index(c[0]))))
                out[c[0]] = (r, net)
                has[(r, net)] += 1
    return out


def ties(n: Net) -> dict[str, list[tuple[str, str, float]]]:
    """What has to stand near what: part -> [(its net, the part whose pad on that net it stands at, mm from pad to pad)]. The converters' own parts are a fixed
    block (place_box.py). From TI's layout advice and, for 5 mm at a pair and 20 at a clamp, from hardware/spice (parts.md, section 14)."""
    out: dict[str, list[tuple[str, str, float]]] = {}

    def tie(r: str, net: str, to: str, mm: float) -> None:
        if r != to and n.parts[r]["fp"] and n.parts[to]["fp"] and (net, to) not in [(a, b) for a, b, _ in out.get(r, [])]:
            out.setdefault(r, []).append((net, to, mm))

    def around(chip: str, pin: str, mm: float, kinds: str = "RC") -> None:
        for r in n.on(n.net[(chip, pin)]):
            if r[0] in kinds:
                tie(r, n.net[(chip, pin)], chip, mm)

    plugs = [r for r in n.parts if r[0] == "J" and not r.startswith("JP") and n.parts[r]["fp"]]
    for c, (chip, net) in owners(n).items():
        tie(c, net, chip, 25.0 if n.parts[c]["value"].startswith("1000u") else 5.0 if n.parts[c]["mpn"].startswith("CGA4") or chip == "U301" else 8.0 if chip[0] == "L" or n.parts[chip]["fp"].endswith("HFBR_ST") else 9.0 if n.parts[c]["mpn"].startswith("CGA5") else 6.0)
    for c in n.on("ADC_3V3"):  # drawn after the reference, but the small one is the MCU's
        if n.parts[c]["fp"].endswith("C_0402_1005Metric"):
            out[c] = [("ADC_3V3", "U301", 5.0)]
    for r, d in n.parts.items():
        if d["mpn"] == "TPS1H200AQDGNRQ1":
            own = sorted(c for c, (chip, _) in owners(n).items() if chip == r and out.get(c))
            if own and all(n.parts[c]["mpn"].startswith("CGA5") for c in own):  # it has only the damper's: one pair of them right at its pin
                out[own[0]] = [(a, b, 5.0) for a, b, _ in out[own[0]]]
            around(r, "4", 8, "R")
            around(r, "5", 8, "RC")
            if not GROUND.fullmatch(n.net[(r, "6")]):
                for q in n.on(n.net[(r, "6")]):
                    if q[0] == "D" or (q[0] == "R" and "GND" in n.ends(q)):
                        tie(q, n.net[(r, "6")], r, 12)
        elif d["mpn"] == "TPS26600RHFR":
            for pin, mm in (("19", 5), ("20", 8), ("13", 8)):
                around(r, pin, mm)
            around(r, "23", 10, "D")
        elif d["mpn"].startswith("INA299"):  # beside its shunt: what lies between them is part of the reading
            around(r, "4", 8, "R")
            around(r, "1", 8, "R")
        elif d["mpn"] == "TPS26631RGER":
            for pin, mm in (("10", 5), ("9", 8), ("6", 8), ("7", 8)):
                around(r, pin, mm)
            around(r, "1", 8, "Q")
            for q in n.on("24V_IN"):
                if q.startswith("D1") or n.parts[q]["value"] == "1":
                    tie(q, "24V_IN", r, 20)
        elif d["mpn"] == "TL431LIBIDBZR":
            ov = next(x for x in n.ends(r) if x.endswith("V_OV"))
            for q in n.on(ov):
                tie(q, ov, r, 6)
            rail, coil = ("+" + ov[:-3], next(q for q in n.on("+" + ov[:-3]) if q[0] == "L"))
            for q in n.on(rail):
                if n.parts[q]["mpn"].startswith("SMAJ"):
                    tie(q, rail, coil, 20)
        elif d["mpn"] == "SC1512-A4":
            tie("Y301", "MCU_XIN", r, 8)
            for net in ("I_LAMP_B1", "I_LAMP_B2", "I_LED", "LED_LIMIT_THR", "LEVEL_RB"):  # what the ADC draws at a sample comes from here
                for q in n.on(net):
                    if q[0] == "C":
                        tie(q, net, r, 8)
            tie("L301", "MCU_VREG_LX", r, 4)
            for net in ("MCU_XIN", "MCU_XTAL"):
                for q in n.on(net):
                    if q[0] == "C":
                        tie(q, net, "Y301", 4)
        elif r[0] == "D" and d["mpn"].startswith(("SMAJ", "PMEG", "ESD2", "BAT54S")):
            for net in sorted(x for x in n.ends(r) - {"CHASSIS", "+3V3"} if not GROUND.fullmatch(x)):
                at = [q for q in n.on(net) if q in plugs]
                if at and not d["mpn"].startswith("BAT54S"):
                    tie(r, net, at[0], 20)
                elif d["mpn"].startswith("SMAJ") and net.endswith("_C"):  # between a line's fuse and its resistor
                    for q in n.on(net):
                        if q[0] == "F":
                            tie(r, net, q, 15)
                elif d["mpn"].startswith("BAT54S") and "U301" in n.on(net):
                    tie(r, net, "U301", 25)
        elif d["mpn"].startswith("PMEG") and any(x.startswith("24V_D") for x in n.ends(r)):
            net = next(x for x in n.ends(r) if x.startswith("24V_D"))
            tie(r, net, next(q for q in n.on(net) if q[0] == "L"), 8)
    for r in n.parts:  # a converter's filter before its input, and the thyristor on what feeds that
        if r[0] == "L" and (net := next((x for x in n.ends(r) if x.startswith("24V_B")), None)):
            tie(r, net, next(u for u in n.on(net) if u[0] == "U"), 15)
        if n.parts[r]["mpn"].startswith("TN1215"):
            net = next(x for x in n.ends(r) if x.startswith("24V_S"))
            tie(r, net, next(q for q in n.on(net) if q[0] == "D"), 25)  # it carries what the switch ahead lets through, 1.5 A
    return out


def order() -> list[str]:
    """Every part with a footprint, in the order it was drawn: a capacitor follows the chip it belongs to."""
    out: list[str] = []
    for s in SHEETS:
        for sym in kids(parse((BOX / f"{s}.kicad_sch").read_text()), "symbol"):
            props = {p[1]: p[2] for p in kids(sym, "property")}
            if props.get("Footprint") and not props["Reference"].startswith("#") and props["Reference"] not in out:
                out.append(props["Reference"])
    return out
