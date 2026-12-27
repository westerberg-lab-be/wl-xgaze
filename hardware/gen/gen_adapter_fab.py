"""The files PCBWay needs to make and assemble the eye box's PC adapter, from the committed board and schematic.

    python3 hardware/gen/gen_adapter_fab.py            # write hardware/adapter/fab/
    python3 hardware/gen/gen_adapter_fab.py --check    # write nothing; exit 1 if a file is not current

    gerber/                          four copper layers, pastes, silkscreens, masks, outline, job file; drills and their maps
    eye-box-adapter-gerber.zip       the same, the one file the quote form takes
    eye-box-adapter-bom-pcbway.csv   every bought part by its maker's number: no blank field
    eye-box-adapter-cpl-pcbway.csv   the places of the surface-mount parts
    eye-box-adapter-pos.csv          KiCad's own position file, for checking

The plotting is export_fab.py's (wl-sync's, copied unchanged), pointed at this board from outside as wl-xmultitap's
fab_layers.py does; the layout of the lists is wl-xmultitap's. Numbers and makers come from the schematic, descriptions
and "Substitutes" from adapter_parts_bought.csv. A part without a number, a number without a row, or a row with
another maker stops the run. The copper is plotted as the board file holds it.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adapter_kicad  # noqa: E402
import export_fab  # noqa: E402

NAME = "eye-box-adapter"
FOLDER = HERE.parent / "adapter"
BOARD, SCHEMATIC, FAB = FOLDER / f"{NAME}.kicad_pcb", FOLDER / f"{NAME}.kicad_sch", FOLDER / "fab"
BOUGHT = HERE / "adapter_parts_bought.csv"
BOM_HEADER = ["Line#", "Qty", "Designator", "MPN", "Manufacturer", "Description", "Package", "Type", "Substitutes"]
CPL_HEADER = ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
COPPER = {"F.Cu": "F_Cu.gtl", "In1.Cu": "In1_Cu.g1", "In2.Cu": "In2_Cu.g2", "B.Cu": "B_Cu.gbl"}
OTHER = ["F.Paste", "B.Paste", "F.Silkscreen", "B.Silkscreen", "F.Mask", "B.Mask", "Edge.Cuts"]


def configure() -> None:
    head = BOARD.read_text()
    head = head[head.index("(layers"):head.index("(setup")]
    if set(re.findall(r'"([\w.]+\.Cu)"', head)) != set(COPPER):
        raise export_fab.FabError("the board's copper layers are not the four plotted here")
    gerbers = {**COPPER, **{k: export_fab.GERBERS[k] for k in OTHER}}
    export_fab.NAME, export_fab.BOARD = NAME, BOARD
    export_fab.LAYERS, export_fab.GERBERS = [*COPPER, *OTHER], gerbers
    export_fab.GERBER_FILES = [f"{NAME}-{g}" for g in gerbers.values()] + [f"{NAME}-job.gbrjob"]
    export_fab.DRILL_FILES = [f"{NAME}-{d}" for d in export_fab.DRILLS]


def bom() -> list[list]:
    rows = list(csv.DictReader(BOUGHT.open()))
    bought = {r["MPN"]: r for r in rows}
    if len(bought) != len(rows) or any(not v for r in rows for v in r.values()) or {r["Substitutes"] for r in rows} - {"Yes", "No"}:
        raise export_fab.FabError("adapter_parts_bought.csv: a number twice, a blank field, or Substitutes not Yes or No")
    types = export_fab.footprint_types(BOARD.read_text())
    lines: dict[str, dict] = {}
    for ref, c in sorted(adapter_kicad.components(SCHEMATIC).items(), key=lambda i: export_fab._key(i[0])):
        if ref.startswith("TP"):
            continue        # a bare pad
        mpn = c.get("MPN")
        if not mpn or mpn not in bought or bought[mpn]["Manufacturer"] != c.get("Manufacturer"):
            raise export_fab.FabError(f"{ref}: {mpn!r} of {c.get('Manufacturer')!r} has no row in adapter_parts_bought.csv")
        line = lines.setdefault(mpn, {"refs": [], "package": c["footprint"].split(":")[-1], "type": types[ref]})
        if (line["package"], line["type"]) != (c["footprint"].split(":")[-1], types[ref]):
            raise export_fab.FabError(f"{mpn}: one number on two footprints")
        line["refs"].append(ref)
    if set(bought) - set(lines):
        raise export_fab.FabError(f"adapter_parts_bought.csv: not on the board: {sorted(set(bought) - set(lines))}")
    return [[k, len(v["refs"]), ",".join(v["refs"]), mpn, bought[mpn]["Manufacturer"], bought[mpn]["Description"], v["package"], v["type"],
             bought[mpn]["Substitutes"]] for k, (mpn, v) in enumerate(lines.items(), 1)]


def export(out: Path) -> list[str]:
    """Every file into `out`; returns their names."""
    configure()
    gdir = out / "gerber"
    gdir.mkdir(parents=True, exist_ok=True)
    export_fab.gerbers(BOARD, gdir)
    export_fab.drills(BOARD, gdir)
    export_fab.zip_gerbers(gdir, out / f"{NAME}-gerber.zip")
    at = {p["Ref"]: p for p in export_fab.positions(BOARD, out / f"{NAME}-pos.csv")}
    lines = bom()
    placed = sorted((r for line in lines if line[7] == "SMD" for r in line[2].split(",")), key=export_fab._key)
    export_fab.write_csv(out / f"{NAME}-bom-pcbway.csv", BOM_HEADER, lines)
    export_fab.write_csv(out / f"{NAME}-cpl-pcbway.csv", CPL_HEADER, [
        [r, f"{float(at[r]['PosX']):.4f}mm", f"{float(at[r]['PosY']):.4f}mm", {"top": "Top", "bottom": "Bottom"}[at[r]["Side"]],
         f"{float(at[r]['Rot']):g}"] for r in placed])
    return sorted([f"gerber/{n}" for n in export_fab.GERBER_FILES + export_fab.DRILL_FILES]
                  + [f"{NAME}-{n}" for n in ("gerber.zip", "bom-pcbway.csv", "cpl-pcbway.csv", "pos.csv")])


def stale() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        names = export(Path(tmp))
        bad = [n for n in names if not (FAB / n).exists() or (FAB / n).read_bytes() != (Path(tmp) / n).read_bytes()]
    return bad + [f"{p.name} (not written any more)" for p in (FAB / "gerber").glob("*") if f"gerber/{p.name}" not in names]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if a file is not current")
    if ap.parse_args(argv).check:
        bad = stale()
        print("current" if not bad else "not current: " + ", ".join(bad))
        return bool(bad)
    for old in (FAB / "gerber").glob("*"):
        old.unlink()
    print(f"{len(export(FAB))} files in hardware/adapter/fab/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
