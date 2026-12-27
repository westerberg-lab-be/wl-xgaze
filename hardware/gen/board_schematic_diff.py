# Copied from wl-xtilt (hardware/gen/board_schematic_diff.py) at commit e244954062a4c93150059fca182ce4041ecc596a,
# read on 2026-12-27, under that package's license, Apache-2.0, the same as this repository's code (the eye box plan's Call 27).
# Everything below this header is that file, byte for byte:
#
#   git -C <wl-xtilt> show e244954062a4c93150059fca182ce4041ecc596a:hardware/gen/board_schematic_diff.py | diff - <(tail -n +9 board_schematic_diff.py)
#
# Do not edit below the header: a fix belongs in the origin first, then here, with forked_from.commit moved in wl.yaml.
#
"""Compare what the board says a designator is against what the schematic says.

Deliberately dumb: it takes two {ref: (value, footprint)} maps and reports
differences. Reading those maps out of the real files is the caller's job, so this
logic can be unit-tested without a board on disk.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Disagreement:
    ref: str
    field: str          # "value" | "footprint" | "missing-from-board" | "missing-from-schematic"
    board: str | None
    schematic: str | None


def compare(board: dict, schematic: dict) -> list[Disagreement]:
    out: list[Disagreement] = []
    for ref in sorted(set(board) | set(schematic)):
        if ref not in board:
            out.append(Disagreement(ref, "missing-from-board", None, schematic[ref][0]))
            continue
        if ref not in schematic:
            out.append(Disagreement(ref, "missing-from-schematic", board[ref][0], None))
            continue
        bv, bf = board[ref]
        sv, sf = schematic[ref]
        if bv != sv:
            out.append(Disagreement(ref, "value", bv, sv))
        if bf != sf:
            out.append(Disagreement(ref, "footprint", bf, sf))
    return out
