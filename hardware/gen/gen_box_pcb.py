"""Writes hardware/box/box.kicad_pcb: the outline, the holes and every part of the drawing at its place. NOT ROUTED: no track, no copper area.

The nets come from KiCad's own netlist of the drawing, the places from hardware/box/places.json (place_box.py). Run gen_box.py first.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

import kicad_pcb as kp
from box_models import INSTEAD
from box_net import BOX, Net
from place_box import H, HOLES, OUTLINE, W, labels


def with_body(text: str, mod: str) -> str:
    """The footprint with a 3D body, where KiCad's library has none for it."""
    if mod not in INSTEAD:
        return text
    text = re.sub(r'\n\s*\(model "[^"]*"(?:\s*\((?:offset|scale|rotate|hide|opacity)[^()]*(?:\([^()]*\))?\s*\))*\s*\)', "", text)
    return text.rstrip()[:-1].rstrip() + (f'\n\t\t(model "{INSTEAD[mod]}"\n\t\t\t(offset (xyz 0 0 0))\n\t\t\t(scale (xyz 1 1 1))\n'
                                         "\t\t\t(rotate (xyz 0 0 0))\n\t\t)\n\t)")


def board() -> str:
    n = Net.read()
    at = json.loads((BOX / "places.json").read_text())
    here = {r for r, d in n.parts.items() if d["fp"]}
    assert set(at) == here, f"places.json is not of this drawing: {sorted(set(at) ^ here)[:10]}. Run place_box.py"
    kp.seed_uuids("wl-xgaze/box")
    b = kp.Board("box", W, H, "box.kicad_sch", copper_layers=4, silk_stroke_min=0.15)
    b.edge_poly(list(OUTLINE))
    pins: dict[str, dict[str, str]] = {}
    for (r, p), net in n.net.items():
        pins.setdefault(r, {})[p] = net
    for r in sorted(here):
        d, (x, y, rot) = n.parts[r], at[r]
        lib, mod = d["fp"].split(":")
        have = kp.footprint_pads(lib, mod)
        c = kp.footprint_courtyard_bbox(lib, mod) or (0, 0, 0, 0)
        mid = kp.place_point(x, y, rot, (c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
        b.place(lib, mod, r, d["value"], x, y, rot, {p: v for p, v in pins.get(r, {}).items() if p in have}, ref_at=mid, ref_angle=0, dnp=d["dnp"],
                sch_path=d["path"], sheetname=f"/{d['sheet']}/", sheetfile=f"{d['sheet']}.kicad_sch")
        # a printed reference beside each of 700 parts would lie on its neighbors: they stand on the drawing layer, inside their part
        size = min(0.8, max(0.3, (max(c[2] - c[0], c[3] - c[1])) / (len(r) + 1)))
        b.footprints_text[-1] = b.footprints_text[-1].replace('(layer "F.SilkS")', '(layer "F.Fab")', 1).replace(
            "(font (size 0.8 0.8) (thickness 0.15))", f"(font (size {size:.2f} {size:.2f}) (thickness {size * 0.15:.3f}))", 1)
        more = "".join(f'\t\t(property "{k}" "{kp._escape(v)}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.Fab")\n\t\t\t(hide yes)\n\t\t\t(uuid "{kp.uid()}")\n'
                       "\t\t\t(effects (font (size 1 1) (thickness 0.15)))\n\t\t)\n" for k, v in d["fields"].items())
        b.footprints_text[-1] = with_body(b.footprints_text[-1].replace("\t\t(path ", more + "\t\t(path ", 1), mod)
    for i, (x, y) in enumerate(HOLES):
        b.place("MountingHole", "MountingHole_3.2mm_M3", f"MH{i + 1}", "M3", x, y, board_only=True)
        b.footprints_text[-1] = b.footprints_text[-1].replace('(layer "F.SilkS")', '(layer "F.Fab")', 1)
    for text, x, y, _ in labels(b.courtyards, n):
        b.silk_text(text, x, y, 1.0)
    b.silk_text("wl-xgaze eye box", 305, 11, 1.6)
    b.silk_text("NOT ROUTED: placement only", 305, 14, 1.2)
    for i, line in enumerate(("24 V only", "Brick off before a camera", "is plugged in or out", "Camera leads 5 m at most")):
        b.silk_text(line, 305, 17 + 2.3 * i, 1.2)
    return b.render()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if the board is not current")
    args = ap.parse_args(argv)
    out, text = BOX / "box.kicad_pcb", board()
    old = out.read_text() if out.exists() else ""
    if args.check:
        return int(old != text)
    out.write_text(text)
    print(f"wrote {out.name}: {text.count('(footprint ')} footprints")
    return 0


if __name__ == "__main__":
    sys.exit(main())
