"""A part number says value, tolerance and size too: hardware/gen/part_numbers.py reads them, and here each board's are held to its drawing."""

from __future__ import annotations

import copy
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hardware/gen"))
from box_net import Net  # noqa: E402
from part_numbers import decode, faults, notes, ordered  # noqa: E402

BOARDS = sorted(p for p in ROOT.glob("hardware/*/*.kicad_sch") if p.stem == p.parent.name)
pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs kicad-cli")


@pytest.fixture(scope="module", params=BOARDS, ids=lambda p: p.stem)
def parts(request) -> dict:
    return Net.read(request.param).parts


def test_there_is_a_board() -> None:
    assert "box" in {p.stem for p in BOARDS}


def test_every_number_fits_its_value_size_tolerance_and_maker(parts) -> None:
    assert faults(parts) == []


@pytest.mark.parametrize(("mpn", "value", "tol", "size"), [
    ("RC0603FR-074K02L", 4020, 1, "0603"), ("RC0603FR-070RL", 0, 1, "0603"), ("RT0603BRD0712K7L", 12700, 0.1, "0603"), ("CRM2512-FX-R510ELF", 0.51, 1, "2512"),
    ("CRM2512-FX-22R0ELF", 22, 1, "2512"), ("WSL2512R0220FEA", 0.022, 1, "2512"), ("WSL2512R1000DEA", 0.1, 0.5, "2512"), ("WSL25124L000FEA", 0.004, 1, "2512"),
    ("CRCW25128R20JNEGHP", 8.2, 5, "2512"), ("CRCW12061K00FKEAHP", 1000, 1, "1206"), ("GRM1555C1H150JA01D", 15e-12, 5, "0402"), ("GRM21BZ71C106KE15L", 10e-6, 10, "0805"),
    ("ZRB15XR61A475ME01D", 4.7e-6, 20, "0402"), ("C3216C0G1H104J160AA", 100e-9, 5, "1206"), ("CGA5L3X7R1H475K160AE", 4.7e-6, 10, "1206"),
    ("EKYA350ELL102MK20S", 1000e-6, 20, ""), ("SRP5030T-2R2M", 2.2e-6, 20, "SRP5030"), ("SRP6060FA-220M", 22e-6, 20, "SRP6060"), ("SRP3212A-2R2M", 2.2e-6, 20, "SRP3212"),
    ("AC2010FK-0743RL", 43, 1, "2010"), ("ERA-3AEB9092V", 90900, 0.1, "0603"), ("RG1608P-103-B-T5", 10e3, 0.1, "0603"), ("C0603X104K5RACTU", 100e-9, 10, "0603"),
    ("C0603C220J5GACTU", 22e-12, 5, "0603"), ("C0805X475K3RACTU", 4.7e-6, 10, "0805"), ("12105C106K4Z2A", 10e-6, 10, "1210"), ("08055C105K4Z2A", 1e-6, 10, "0805"),
    ("GCJ188R71E105KA01D", 1e-6, 10, "0603"), ("LQM21PN1R0MC0D", 1e-6, 20, "")])
def test_a_number_is_read_as_its_maker_writes_it(mpn, value, tol, size) -> None:
    got = decode(mpn)
    assert got["value"] == pytest.approx(value) and got["tol"] == tol and got["size"] == size


def test_a_missing_tolerance_is_a_note_at_1_percent_and_a_fault_above() -> None:
    part = {"value": "8.2", "fp": "R_2512", "dnp": False, "fields": {"Manufacturer": "Vishay Dale"}}
    coarse, fine = ({"R1": {**part, "mpn": m}} for m in ("CRCW25128R20JNEGHP", "CRCW25128R20FKEGHP"))
    assert len(faults(coarse)) == 1 and notes(coarse) == [] and faults(fine) == [] and len(notes(fine)) == 1


def test_a_number_nobody_knows_is_a_fault() -> None:
    assert decode("XYZ0603-10K") is None and decode("RC0603FR-0710K") is None


def test_each_kind_of_wrong_number_is_found(parts) -> None:
    r = next(r for r, p in sorted(parts.items()) if p["mpn"].startswith("RC0603FR-07") and p["value"].endswith("k"))
    c = next(r for r, p in sorted(parts.items()) if p["mpn"].startswith(("GCM188", "GRM188")))
    for ref, mpn, word in ((r, "RC0603FR-07123KL", "says 1.23e+05"), (r, parts[r]["mpn"].replace("0603F", "0603J"), "says 5.0 %"), (r, parts[r]["mpn"].replace("0603", "0402"), "size 0402"),
                           (r, "WHAT-IS-THIS", "no pattern"), (r, parts[c]["mpn"], "another kind"), (c, "GCM188R71E123KA64D", "says 1.2e-08")):
        wrong = copy.deepcopy(parts)
        wrong[ref]["mpn"] = mpn
        said = faults(wrong)
        assert said and all(s.startswith(ref + " ") for s in said) and any(word in s for s in said), (ref, mpn, said)


def test_an_order_list_is_held_to_the_drawing(parts) -> None:
    rows = [([r], p["mpn"]) for r, p in parts.items() if p["mpn"] and not p["dnp"]]
    assert ordered(parts, rows) == []
    first = rows[0][0][0]
    assert ordered(parts, rows[1:]) == [f"{first}: not in the list"]
    assert any("the list says X" in s for s in ordered(parts, [([first], "X"), *rows[1:]])) and any("twice" in s for s in ordered(parts, [*rows, rows[0]]))
