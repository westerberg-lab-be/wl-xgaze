"""The files for the adapter's order: current, whole, and read back without the program that wrote them."""

from __future__ import annotations

import csv
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
import adapter_kicad  # noqa: E402
import gen_adapter_fab as fab  # noqa: E402

NAME, FAB = fab.NAME, fab.FAB
pytestmark = pytest.mark.kicad


def rows(name: str) -> list[dict]:
    return list(csv.DictReader((FAB / f"{NAME}-{name}.csv").open()))


def test_the_committed_files_are_current():
    assert fab.stale() == []


def test_the_parts_list_is_the_schematic_and_has_no_blank():
    lines = rows("bom-pcbway")
    assert all(v.strip() for r in lines for v in r.values())
    comps = {r: c for r, c in adapter_kicad.components(fab.SCHEMATIC).items() if not r.startswith("TP")}
    listed = {ref: (r["MPN"], r["Manufacturer"]) for r in lines for ref in r["Designator"].split(",")}
    assert listed == {r: (c["MPN"], c["Manufacturer"]) for r, c in comps.items()}
    assert sum(int(r["Qty"]) for r in lines) == len(comps)
    assert {r["Substitutes"] for r in lines if "SOFT" in r["Description"]} == {"No"}


def test_every_surface_part_has_its_place():
    want = {ref for r in rows("bom-pcbway") if r["Type"] == "SMD" for ref in r["Designator"].split(",")}
    placed = rows("cpl-pcbway")
    assert Counter(r["Designator"] for r in placed) == Counter(want)
    assert {r["Layer"] for r in placed} == {"Top"}


def test_the_gerbers_read_back():
    """Every layer has its file with something drawn in it; the holes are the board's; the outline has its size."""
    board = fab.BOARD.read_text()
    with zipfile.ZipFile(FAB / f"{NAME}-gerber.zip") as z:
        files = {n.split("/")[-1]: z.read(n).decode() for n in z.namelist()}
    assert files == {p.name: p.read_text() for p in (FAB / "gerber").iterdir()}
    for end in ("F_Cu.gtl", "In1_Cu.g1", "In2_Cu.g2", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs", "F_Silkscreen.gto", "B_Silkscreen.gbo", "F_Paste.gtp"):
        g = files[f"{NAME}-{end}"]
        assert "%MOMM*%" in g and len(re.findall(r"D0[123]\*", g)) > 10, end
    outline = files[f"{NAME}-Edge_Cuts.gm1"]
    xs, ys = ([int(v) / 1e6 for v in re.findall(c + r"(-?\d+)", outline)] for c in "XY")
    assert (round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)) == (81.6, 50.0)
    drilled = len(re.findall(r"^X[-\d.]+Y[-\d.]+", files[f"{NAME}-PTH.drl"], re.M))
    plated = len(re.findall(r"\t\(via\n", board)) + len(re.findall(r'\(pad "[^"]*" thru_hole', board))
    assert drilled == plated


def test_nothing_private_is_in_the_files():
    for p in [*FAB.rglob("*"), *fab.FOLDER.glob("*.kicad_*")]:
        if p.is_file() and p.suffix != ".zip":
            assert not re.search(r"/Users/|/home/|\\\\Users|@[\w-]+\.\w", p.read_text(errors="replace")), p.name
