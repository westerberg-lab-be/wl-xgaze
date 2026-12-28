#!/usr/bin/env python3
"""The limit board's files for PCBWay, 5 boards of which 1 is assembled. WELFARE ITEM 2. Nothing is sent or ordered by this.

    python3 hardware/gen/gen_limit_fab.py [outdir]      (needs kicad-cli; default hardware/limit/fab)

    limit-gerber.zip          Gerbers and drill files
    limit-bom-pcbway.csv      what the assembler buys and fits; no substitutes, since the parts' limits are part of the protection
    limit-cpl-pcbway.csv      where each surface-mounted part stands
    limit-by-hand.csv         what the assembler does NOT fit: bought and fitted by the lab, with the reason

Always from the committed board: with a change not committed it refuses, and it refuses a board with a KiCad error or an open connection. The steps are export_fab.py's, a copied tool; each
part's number comes from the drawing itself, so there is no second list that could disagree.
"""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import export_fab as fab
from limit_net import on_the_legs

LIMIT = Path(__file__).resolve().parents[1] / "limit"
BOARD, SCH = LIMIT / "limit.kicad_pcb", LIMIT / "limit.kicad_sch"
MOUNT = "docs/hardware/limit-mounting.md"
#: left off the assembler's list although they are fitted -> why
BY_HAND = {"Q101": f"NOT FITTED BY THE ASSEMBLER. Glued to its sensor first; its legs are soldered when the clip holds it on the wall ({MOUNT})",
           "TH1": f"NOT FITTED BY THE ASSEMBLER. Glued to Q101's tab by hand, sleeves on both wires ({MOUNT})"}
BY_HAND |= {r: f"NOT FITTED BY THE ASSEMBLER, not on the board: soldered in a sleeve across Q101's gate and source legs ({MOUNT})" for r in on_the_legs(SCH)}
#: not on the board at all; per assembled board
BESIDE = (("Boyd", "MAX07NG", 1, "Clip that presses Q101 on the wall"), ("Bergquist (Henkel)", "SPK10-0.006-00-104", 1, "Insulating pad between Q101 and the wall"),
          ("MG Chemicals", "9460TC-3ML", 1, "Glue for the sensor; hardens at 80 C"))


def drawn(sch: Path = SCH) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "b.csv"
        fab.kicad_cli("sch", "export", "bom", "--output", str(out), "--fields", "Reference,Value,Footprint,${DNP},MPN,Manufacturer", "--labels", "Reference,Value,Footprint,DNP,MPN,Manufacturer", "--group-by", "", str(sch))
        return list(csv.DictReader(io.StringIO(out.read_text())))


def rows(parts: list[dict]) -> list[dict]:
    """export_fab's map, one row for each part: it looks a part up by its value, and here one value can have two numbers (0.1 % and 1 %), so the reference stands in that place."""
    out = []
    for p in parts:
        ref = p["Reference"]
        bare = not p["MPN"] and not p["DNP"]
        if bare and not ref.startswith(("TP", "H", "FID")):
            raise fab.FabError(f"{ref} is fitted and has no number")
        out.append({"Value": ref, "Footprint": "*", "Placement": "no-part" if bare else "dnp" if p["DNP"] else "hand-fit", "MPN": p["MPN"], "Manufacturer": p["Manufacturer"], "Spec": p["Value"],
                    "Substitutes": "No", "PCBWay": "off" if ref in BY_HAND else "", "Note": ""})
    return out


def sound(board: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "d.json"
        fab.kicad_cli("pcb", "drc", "--format", "json", "--severity-error", "-o", str(out), str(board))
        d = json.loads(out.read_text())
    if d["violations"] or d["unconnected_items"]:
        raise fab.FabError(f"the board isn't ready: {len(d['violations'])} errors, {len(d['unconnected_items'])} open connections")


def export(out: Path, board: Path = BOARD) -> dict:
    sound(board)
    fab.NAME = "limit"
    fab.GERBER_FILES = [f"limit-{g}" for g in fab.GERBERS.values()] + ["limit-job.gbrjob"]
    fab.DRILL_FILES = [f"limit-{d}" for d in fab.DRILLS]
    out.mkdir(parents=True, exist_ok=True)
    parts = drawn()
    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp)
        fab.gerbers(board, g)
        fab.drills(board, g)
        fab.zip_gerbers(g, out / "limit-gerber.zip")
        pos = fab.positions(board, g / "pos.csv")
    named = [p | {"Value": p["Reference"]} for p in parts]
    got = fab.pcbway(named, rows(parts), pos, fab.footprint_types(board.read_text()), out)
    if got["pcbway_no_mpn"] or sorted(got["pcbway_off"]) != sorted(BY_HAND):
        raise fab.FabError(str(got))
    by = {p["Reference"]: p for p in parts}
    hand = [[r, 1, by[r]["Manufacturer"], by[r]["MPN"], why] for r, why in BY_HAND.items()]
    hand += [[r, 1, "", "", "CHOSEN AT SEALING, 0.1 %, 0603: docs/hardware/limit-board.md. Empty, the lamp stays dark"] for r in sorted(p["Reference"] for p in parts if p["Value"].startswith("R_"))]
    hand += [["beside the board", n, maker, mpn, what] for maker, mpn, n, what in BESIDE]
    fab.write_csv(out / "limit-by-hand.csv", ["Designator", "Qty", "Manufacturer", "MPN", "Why, and what for"], hand)
    return got


def main(argv: list[str]) -> int:
    if subprocess.run(["git", "-C", str(LIMIT), "diff", "--quiet", "HEAD", "--", str(BOARD), *map(str, LIMIT.glob("*.kicad_sch"))]).returncode:
        print("the board or the drawing has changes that aren't committed")
        return 1
    try:
        print(export(Path(argv[0]) if argv else LIMIT / "fab"))
    except fab.FabError as e:
        print("NOT WRITTEN:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
