#!/usr/bin/env python3
"""Route the limit board on a copy, with KiCadRoutingTools (MIT, https://github.com/drandyhaas/KiCadRoutingTools), under the board's own rules. WELFARE ITEM 2.

    python3 hardware/gen/route_limit.py --krt DIR --out DIR [--keep]

Same method as the eye box's route_box.py: every net at once, no rule relaxed. The router's own report doesn't count; KiCad's check does. With --keep, and only if that check
finds nothing open and no error, the result becomes hardware/limit/limit.kicad_pcb.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import gen_limit_pcb
import kicad_pcb as kp
from limit_net import LIMIT
from place_limit import H, W


def check(pcb: Path, report: Path) -> dict:
    subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--save-board", "--severity-all", "--format", "json", "-o", str(report), str(pcb)], check=True, capture_output=True)
    return json.loads(report.read_text())


def tell(found: dict) -> int:
    real = [v for v in found["violations"] if v["type"] not in ("lib_footprint_issues", "lib_footprint_mismatch")]
    print("KiCad:", len(found["unconnected_items"]), "connections open;", dict(collections.Counter((v["severity"], v["type"]) for v in real)))
    for v in [*found["unconnected_items"], *(v for v in real if v["severity"] == "error")][:60]:
        print("  ", v["type"], " -- ".join(f"{i['description']} ({i['pos']['x']:.1f}, {i['pos']['y']:.1f})" for i in v["items"]))
    return len(found["unconnected_items"]) + sum(v["severity"] == "error" for v in real)


#: how often the router may try again for what KiCad finds open, and move what is not locked. Then the second inner layer is free to it too, in the +3V3 plane between the lamp's ways
PASSES = 4


def set_apart(text: str) -> str:
    """For the router only: each four-wire measuring track, with its amplifier's pin, is a net of its own, so nothing may join it. In a trial the router tied other parts to these tracks, the
    transistor of the fast limit among them, and their current would have been read as the lamp's. `poured` gives the nets their names back. The board as KiCad saves it: nets by name."""
    at = json.loads((LIMIT / "places.json").read_text())
    pins = 0
    for chip in ("U101", "U104"):
        i = text.index(f'(property "Reference" "{chip}"')
        start, end = text.rindex("\n\t(footprint ", 0, i), text.index("\n\t)", i)
        block = text[start:end]
        for pin in ("3", "4"):
            m = re.search(rf'\(pad "{pin}" smd.*?\(at (\S+) (\S+?)\).*?\(net "(LED_\w)"\)', block, re.S)
            name, (x, _) = f"FOUR_WIRE_{m[3]}_AT_{chip}_{pin}", kp.place_point(*at[chip], float(m[1]), float(m[2]))
            block = block[:m.start()] + m[0].replace(f'(net "{m[3]}")', f'(net "{name}")') + block[m.end():]
            mine = [s for s in re.findall(r"\n\t\(segment\n.*?\n\t\)", text, re.S)
                    if f'(net "{m[3]}")' in s and "(width 0.2)" in s and "(locked yes)" in s and any(abs(float(v) - x) < 0.01 for v in re.findall(r"\((?:start|end) (\S+)", s))]
            assert len(mine) == 2, (chip, pin, len(mine))  # down from the pin, across to the resistor's pad
            pins += 1
            text = text[:start] + block + text[end:]
            for s in mine:
                text = text.replace(s, s.replace(f'(net "{m[3]}")', f'(net "{name}")'))
            end = start + len(block)
    assert pins == 4
    return text


#: the driver's 15 V on its way to the driver, and the latched 15 V. The router ends their 0.8 mm tracks with a short 0.2 mm piece at a pad
WIDE = {"E15V_COOL": 0.8, "E15V_LATCH": 0.8}


def widened(text: str) -> str:
    """The short thin pieces in those ways as wide as the rest. KiCad's check afterwards says whether there is room."""
    def one(m: re.Match) -> str:
        net = re.search(r'\(net "([^"]+)"\)', m[0])
        return re.sub(r"\(width [\d.]+\)", f"(width {WIDE[net[1]]})", m[0]) if net and net[1] in WIDE else m[0]
    return re.sub(r"\n\t\(segment\n.*?\n\t\)", one, text, flags=re.S)


def poured(text: str) -> str:
    """0 V on both outer layers too, now that every 0 V pin has its own way to the inner plane. The router writes KiCad 10's own form: nets by name, no numbers."""
    kp.seed_uuids("wl-xgaze/limit/pour")
    text = re.sub(r'"FOUR_WIRE_(LED_[A-Z])_AT_\w+"', r'"\1"', text)
    assert "FOUR_WIRE" not in text
    text = widened(text)
    e = gen_limit_pcb.OUTER
    zones = "".join(gen_limit_pcb.zone("GND", 0, layer, gen_limit_pcb._pts(e, e, W - e, H - e), 0, False) for layer in ("F.Cu", "B.Cu"))
    zones = zones.replace('(net 0)\n\t\t(net_name "GND")', '(net "GND")')
    end = text.rindex(")")
    return text[:end] + zones + text[end:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--krt", type=Path, required=True, help="a checkout of KiCadRoutingTools, its router built")
    ap.add_argument("--out", type=Path, required=True, help="a folder outside the repository")
    ap.add_argument("--keep", action="store_true", help="put a faultless result into the repository")
    ap.add_argument("--go-on", type=Path, metavar="BOARD", help="not from the start: finish this routed board of an earlier run")
    a = ap.parse_args()
    krt = a.krt.expanduser().resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    src, raw, done = (a.out / f"{n}.kicad_pcb" for n in ("start", "routed", "limit"))
    if a.go_on:
        raw.write_text(a.go_on.read_text())
    src.write_text(gen_limit_pcb.board(poured=False))
    for end in ("kicad_pro", "kicad_dru"):
        for p in (src, raw, done):
            shutil.copy(LIMIT / f"limit.{end}", p.with_suffix(f".{end}"))
    check(src, a.out / "start.json")
    src.write_text(set_apart(src.read_text()))

    def route(board: Path, layers: tuple[str, ...], *nets: str) -> None:
        with (a.out / "router.log").open("a") as log:
            run = subprocess.run([str(krt / ".venv/bin/python"), str(krt / "py_router/route.py"), str(board), str(raw), *nets, "--escalation", "off", "--no-fix-drc-settings",
                                  "--same-net-pad-clearance", "0.1", "--no-power-tap-neckdown", "--layers", *layers], cwd=krt, stdout=log, stderr=subprocess.STDOUT)
        print("router's exit code", run.returncode, flush=True)

    if not a.go_on:
        route(src, ("F.Cu", "B.Cu"), "--nets", "*")
        if not raw.exists():
            return 1
    for left in range(PASSES, -1, -1):
        done.write_text(poured(raw.read_text()))
        found = check(done, a.out / "limit.json")
        faults = tell(found)
        still = sorted({n for v in found["unconnected_items"] for i in v["items"] for n in re.findall(r"\[([^\]]+)\]", i["description"])} - {"GND", "+3V3"})
        if not still or not left:
            break
        print("once more, for", *still, flush=True)
        before = a.out / "before.kicad_pcb"
        before.write_text(raw.read_text())
        shutil.copy(raw.with_suffix(".kicad_pro"), before.with_suffix(".kicad_pro"))
        route(before, ("F.Cu", "In2.Cu", "B.Cu"), "--nets", *still, "--rip-existing-nets", "*")
    if a.keep and not faults:
        shutil.copy(done, LIMIT / "limit.kicad_pcb")
        print("kept")
    return int(bool(faults))


if __name__ == "__main__":
    sys.exit(main())
