"""The limit board's netlist, read back from KiCad: what its placement, its board file and their tests all start from. WELFARE ITEM 2."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree

LIMIT = Path(__file__).resolve().parent.parent / "limit"
SHEETS = ("lamp", "check", "guard")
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


def on_the_legs(sch: Path = LIMIT / "limit.kicad_sch") -> dict[str, dict]:
    """ref -> value, mpn, pins of what is drawn but stands on no pad ("on board: no"). KiCad 10.0.5 leaves these parts out of the netlist that the rest here reads; its XML one has them."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "x.xml"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch)], check=True, capture_output=True)
        root = ElementTree.parse(out).getroot()
    found = {c.get("ref"): {"value": c.findtext("value"), "mpn": next((f.text for f in c.iter("field") if f.get("name") == "MPN"), ""), "pins": {}}
             for c in root.iter("comp") if any(p.get("name") == "exclude_from_board" for p in c.iter("property"))}
    for net in root.find("nets"):
        for n in net:
            if n.get("ref") in found:
                found[n.get("ref")]["pins"][n.get("pin")] = net.get("name")
    return found


class Net:
    """parts[ref], net[(ref, pin)], nodes[net]."""

    def __init__(self, tree: list) -> None:
        self.parts, self.net, self.nodes = {}, {}, {}
        for c in kids(kids(tree, "components")[0], "comp"):
            fields = {val(f, "name"): f[2] for g in kids(c, "fields") for f in kids(g, "field") if len(f) > 2 and isinstance(f[2], str)}
            path = kids(c, "sheetpath")[0]
            self.parts[val(c, "ref")] = {
                "value": val(c, "value"), "fp": val(c, "footprint"), "mpn": fields.get("MPN", ""), "sym": val(kids(c, "libsource")[0], "part"), "sheet": val(path, "names").strip("/"),
                "dnp": any(val(p, "name") == "dnp" for p in kids(c, "property")), "fields": {k: v for k, v in fields.items() if k not in ("Footprint", "Datasheet", "Description")},
                "path": val(path, "tstamps") + val(c, "tstamps")}
        for x in kids(kids(tree, "nets")[0], "net"):
            self.nodes[val(x, "name")] = [(val(k, "ref"), val(k, "pin")) for k in kids(x, "node")]
            self.net.update({k: val(x, "name") for k in self.nodes[val(x, "name")]})
        self._ends: dict[str, set[str]] = {}
        for (r, _), name in self.net.items():
            self._ends.setdefault(r, set()).add(name)

    @classmethod
    def read(cls) -> Net:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "limit.net"
            subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(LIMIT / "limit.kicad_sch")], check=True, capture_output=True)
            return cls(parse(out.read_text()))

    def ends(self, r: str) -> set[str]:
        return self._ends.get(r, set())

    def on(self, net: str) -> list[str]:
        return sorted({r for r, _ in self.nodes[net]})


def order() -> list[str]:
    """Every part with a footprint, in the order it was drawn: a capacitor follows the chip it belongs to."""
    out: list[str] = []
    for s in SHEETS:
        for sym in kids(parse((LIMIT / f"{s}.kicad_sch").read_text()), "symbol"):
            props = {p[1]: p[2] for p in kids(sym, "property")}
            if props.get("Footprint") and not props["Reference"].startswith("#") and props["Reference"] not in out:
                out.append(props["Reference"])
    return out
