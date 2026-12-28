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


def poured(text: str) -> str:
    """0 V on both outer layers too, now that every 0 V pin has its own way to the inner plane. The router writes KiCad 10's own form: nets by name, no numbers."""
    kp.seed_uuids("wl-xgaze/limit/pour")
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
    a = ap.parse_args()
    krt = a.krt.expanduser().resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    src, raw, done = (a.out / f"{n}.kicad_pcb" for n in ("start", "routed", "limit"))
    src.write_text(gen_limit_pcb.board(poured=False))
    for end in ("kicad_pro", "kicad_dru"):
        for p in (src, raw, done):
            shutil.copy(LIMIT / f"limit.{end}", p.with_suffix(f".{end}"))
    check(src, a.out / "start.json")
    with (a.out / "router.log").open("w") as log:
        run = subprocess.run([str(krt / ".venv/bin/python"), str(krt / "py_router/route.py"), str(src), str(raw), "--nets", "*", "--escalation", "off", "--no-fix-drc-settings",
                              "--same-net-pad-clearance", "0.1", "--no-power-tap-neckdown", "--layers", "F.Cu", "B.Cu"], cwd=krt, stdout=log, stderr=subprocess.STDOUT)
    print("router's exit code", run.returncode)
    if not raw.exists():
        return 1
    print("router done", flush=True)
    done.write_text(poured(raw.read_text()))
    faults = tell(check(done, a.out / "limit.json"))
    if a.keep and not faults:
        shutil.copy(done, LIMIT / "limit.kicad_pcb")
        print("kept")
    return int(bool(faults))


if __name__ == "__main__":
    sys.exit(main())
