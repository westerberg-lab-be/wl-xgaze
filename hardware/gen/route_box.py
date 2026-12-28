#!/usr/bin/env python3
"""Route the eye box's main board on a copy, with KiCadRoutingTools (MIT, https://github.com/drandyhaas/KiCadRoutingTools), under the board's own rules.

    python3 hardware/gen/route_box.py --krt DIR --out DIR [--layers 4|6]

So far this is the wiring trial of the lab's board protocol (wl-pcbr docs/board-protocol.md, check B): every net at once, no rule relaxed, the copper thrown
away. It tells what doesn't fit while parts can still move. The committed board is not touched. The router's own report doesn't count; KiCad's check does.
"""

from __future__ import annotations

import argparse
import collections
import json
import shutil
import subprocess
import sys
from pathlib import Path

import gen_box_pcb
import kicad_pcb as kp
from box_net import BOX
from place_box import CUT, H, ISLANDS, W

EDGE = 0.6
WHOLE = [(EDGE, EDGE), (CUT[0] - EDGE, EDGE), (CUT[0] - EDGE, CUT[3] + EDGE), (W - EDGE, CUT[3] + EDGE), (W - EDGE, H - EDGE), (EDGE, H - EDGE)]


def rect(x1: float, y1: float, x2: float, y2: float) -> list[tuple[float, float]]:
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def areas(layers: int) -> list[tuple[str, str, list, int]]:
    """(net, layer, outline, priority): 0 V under everything, the supplies on the other inner layer, each camera's 0 V alone on its island."""
    ground, power = (["In1.Cu"], "In2.Cu") if layers == 4 else (["In1.Cu", "In4.Cu"], "In3.Cu")
    out = [("GND", g, WHOLE, 0) for g in ground] + [("+3V3", power, WHOLE, 0)]
    out += [("+24V", power, [(25, 40), (60, 40), (60, 50.5), (347, 50.5), (347, 58), (60, 58), (60, 90), (25, 90)], 2), ("+24V_LM", power, rect(26, 28, 176, 50), 1)]
    for e, b in ISLANDS.items():
        out += [(f"{e}_CAMGND", g, rect(*b), 9) for g in (*ground, power)]
    return out


def zone(net: str, code: int, layer: str, pts: list, priority: int) -> str:
    body = " ".join(f"(xy {kp._fmt(x)} {kp._fmt(y)})" for x, y in pts)
    return (f'\t(zone\n\t\t(net {code})\n\t\t(net_name "{net}")\n\t\t(layer "{layer}")\n\t\t(uuid "{kp.uid()}")\n\t\t(name "{net} {layer}")\n\t\t(hatch edge 0.5)\n'
            f"\t\t(priority {priority})\n\t\t(connect_pads\n\t\t\t(clearance 0.2)\n\t\t)\n\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n"
            f"\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.4)\n\t\t\t(island_removal_mode 0)\n\t\t)\n"
            f"\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)\n")


def prepared(layers: int) -> str:
    text = gen_box_pcb.board()
    codes = {}
    for line in text.splitlines():
        if line.startswith("\t(net ") and line.endswith('")'):
            n, name = line[6:-2].split(' "', 1)
            codes[name] = int(n)
    if layers == 6:
        old = '\t\t(4 "In1.Cu" power)\n\t\t(6 "In2.Cu" power)\n'
        assert text.count(old) == 1
        text = text.replace(old, '\t\t(4 "In1.Cu" power)\n\t\t(6 "In2.Cu" signal)\n\t\t(8 "In3.Cu" power)\n\t\t(10 "In4.Cu" power)\n')
    end = text.rindex("\t(embedded_fonts no)")
    return text[:end] + "".join(zone(net, codes[net], layer, pts, rank) for net, layer, pts, rank in areas(layers)) + text[end:]


def check(pcb: Path, report: Path, fill: bool = True) -> dict:
    subprocess.run(["kicad-cli", "pcb", "drc", *(["--refill-zones", "--save-board"] if fill else []), "--severity-all", "--format", "json", "-o", str(report), str(pcb)],
                   check=True, capture_output=True)
    return json.loads(report.read_text())


def tell(found: dict) -> None:
    kinds = collections.Counter((v["severity"], v["type"]) for v in found["violations"] if v["type"] not in ("lib_footprint_issues", "lib_footprint_mismatch"))
    print("KiCad:", len(found["unconnected_items"]), "connections open;", dict(kinds))
    for v in found["unconnected_items"]:
        print("  open:", " -- ".join(f"{i['description']} ({i['pos']['x']:.1f}, {i['pos']['y']:.1f})" for i in v["items"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--krt", type=Path, required=True, help="a checkout of KiCadRoutingTools, its router built")
    ap.add_argument("--krt-python", help="a Python with numpy, scipy and shapely; the checkout's own if left out")
    ap.add_argument("--out", type=Path, required=True, help="a folder outside the repository")
    ap.add_argument("--layers", type=int, choices=(4, 6), default=4)
    ap.add_argument("--prepare", action="store_true", help="only write and check the board with its filled areas")
    a = ap.parse_args()
    krt = a.krt.expanduser().resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    src, done = a.out / f"box{a.layers}.kicad_pcb", a.out / f"box{a.layers}-routed.kicad_pcb"
    src.write_text(prepared(a.layers))
    for end in ("kicad_pro", "kicad_dru"):
        shutil.copy(BOX / f"box.{end}", src.with_suffix(f".{end}"))
        shutil.copy(BOX / f"box.{end}", done.with_suffix(f".{end}"))
    tell(check(src, a.out / f"before{a.layers}.json"))
    if a.prepare:
        return 0
    signal = ["F.Cu", "B.Cu"] if a.layers == 4 else ["F.Cu", "In2.Cu", "B.Cu"]
    with (a.out / f"router{a.layers}.log").open("w") as log:
        run = subprocess.run([a.krt_python or str(krt / ".venv/bin/python"), str(krt / "py_router/route.py"), str(src), str(done), "--nets", "*", "--escalation", "off",
                              "--no-fix-drc-settings", "--same-net-pad-clearance", "0.1", "--no-power-tap-neckdown", "--layers", *signal], cwd=krt, stdout=log, stderr=subprocess.STDOUT)
    print("router's exit code", run.returncode)
    if not done.exists():
        return 1
    tell(check(done, a.out / f"after{a.layers}.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
