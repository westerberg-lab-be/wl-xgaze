"""kicad-cli with a configuration of its own, so that its checks see KiCad's stock libraries on any
machine (without their tables it reports every stock part as missing, and compares none of them).

Every call gets a new, empty home folder: nothing of the user's settings goes in, nothing is left.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import hub_common

_MAC = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def cli() -> str | None:
    return shutil.which("kicad-cli") or (_MAC if Path(_MAC).exists() else None)


def _table(kind: str, folder: Path, pattern: str) -> str:
    rows = "\n".join(f'  (lib (name "{p.stem}")(type "KiCad")(uri "{p}")(options "")(descr ""))'
                     for p in sorted(folder.glob(pattern)))
    return f"({kind}_lib_table\n  (version 7)\n{rows}\n)\n"


def run(*args: str, ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
    program = cli()
    if program is None:
        raise FileNotFoundError("kicad-cli")
    with tempfile.TemporaryDirectory() as home:
        for version in ("10.0", "."):
            d = Path(home) / version
            d.mkdir(exist_ok=True)
            (d / "sym-lib-table").write_text(_table("sym", hub_common.symbol_dir(), "*.kicad_sym"))
            (d / "fp-lib-table").write_text(_table("fp", hub_common.footprint_dir(), "*.pretty"))
        env = {**os.environ, "KICAD_CONFIG_HOME": home}
        done = subprocess.run([program, *args], capture_output=True, text=True, env=env)
    if done.returncode not in ok:
        raise RuntimeError(f"kicad-cli {' '.join(args)}: exit {done.returncode}\n{done.stdout}{done.stderr}")
    return done


def erc(sch: Path) -> list[dict]:
    """Every violation of the schematic's rule check: severity, type, the items' descriptions."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "erc.json"
        run("sch", "erc", "--severity-all", "--format", "json", "-o", str(out), str(sch))
        found = [v for s in json.loads(out.read_text())["sheets"] for v in s["violations"]]
    return [{"severity": v["severity"], "type": v["type"], "items": [i["description"] for i in v["items"]]} for v in found]


def netlist(sch: Path) -> dict[tuple[str, str], str]:
    """The net on every (reference, pin), as KiCad reads the schematic, its names for unused pins included."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "net.xml"
        run("sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch))
        nets = ET.fromstring(out.read_text()).find("nets")
    return {(n.get("ref"), n.get("pin")): net.get("name") for net in nets for n in net.findall("node")}


def components(sch: Path) -> dict[str, dict[str, str]]:
    """Every part KiCad reads in the schematic, by reference: value, footprint, MPN, Manufacturer."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "net.xml"
        run("sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch))
        comps = ET.fromstring(out.read_text()).find("components")
    return {c.get("ref"): {"value": c.findtext("value"), "footprint": c.findtext("footprint") or "",
                           **{f.get("name"): f.text or "" for f in c.iter("field")}} for c in comps}


def drc(pcb: Path) -> dict:
    """The board's rule check, its unconnected items, and its parity with the schematic beside it."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "drc.json"
        run("pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json", "-o", str(out), str(pcb))
        report = json.loads(out.read_text())
    return {k: [{"severity": v["severity"], "type": v["type"], "text": v["description"],
                 "items": [f'{i["description"]} at {i.get("pos")}' for i in v["items"]]} for v in report.get(k, [])]
            for k in ("violations", "unconnected_items", "schematic_parity")}
