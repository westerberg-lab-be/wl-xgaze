"""Make the eye box's PC adapter: its library, schematic, project, rules and board (hardware/adapter/).

    python3 hardware/gen/gen_adapter.py                 # write; says which files changed
    python3 hardware/gen/gen_adapter.py --check         # change nothing; exit 1 if a file is not current
    python3 hardware/gen/gen_adapter.py --schematic     # all but the board, which takes a minute to route

Every file it writes is generated: change the generator, never the file. Two runs write the same
bytes. Needs KiCad 10.0.5 (its symbols and footprints, and kicad-cli to fill the board's copper).
gen_adapter_fab.py makes the files for the board's maker from these.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adapter_board  # noqa: E402
import adapter_lib  # noqa: E402
import adapter_schematic  # noqa: E402
import hub_common  # noqa: E402
import kicad_pcb as kp  # noqa: E402
import kicad_sch as ks  # noqa: E402

ROOT = HERE.parent.parent
OUT = HERE.parent / "adapter"
NAME = adapter_schematic.NAME
TABLE = ('({kind}_lib_table\n\t(version 7)\n\t(lib (name "' + adapter_lib.LIB + '") (type "KiCad") '
         '(uri "${{KIPRJMOD}}/lib/' + adapter_lib.LIB + '.{ext}") (options "") (descr "made by hardware/gen/adapter_lib.py"))\n)\n')


def schematic() -> tuple[dict[str, str], dict[str, adapter_schematic.Placed]]:
    """The files that need no routing, by path under hardware/adapter/, and the parts."""
    files = {f"lib/{k}": v for k, v in adapter_lib.library().items()}
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in adapter_lib.library().items():
            p = Path(tmp) / name
            p.parent.mkdir(exist_ok=True)
            p.write_text(text)
        hub_common.setup()
        ks.LOCAL_SYMDIR = Path(tmp)
        sheet, parts = adapter_schematic.build()
    files[f"{NAME}.kicad_sch"] = adapter_board.dated(sheet.render("A1"))
    files["sym-lib-table"] = TABLE.format(kind="sym", ext="kicad_sym")
    files["fp-lib-table"] = TABLE.format(kind="fp", ext="pretty")
    files[f"{NAME}.kicad_pro"] = adapter_board.project_text()
    files[f"{NAME}.kicad_dru"] = adapter_board.rules_text()
    return files, parts


def build(board: bool = True) -> dict[str, str]:
    files, parts = schematic()
    if board:
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                p = Path(tmp) / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
            kp.FPROOT = hub_common.footprint_dir()
            kp.LOCAL_FPROOT = Path(tmp) / "lib"
            files[f"{NAME}.kicad_pcb"] = adapter_board.build(parts, Path(tmp))
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if a file is not current")
    ap.add_argument("--schematic", action="store_true", help="leave the board out")
    a = ap.parse_args(argv)
    files = build(board=not a.schematic)
    stale = [n for n, t in files.items() if not (OUT / n).exists() or (OUT / n).read_text() != t]
    for n in stale:
        print(("not current: " if a.check else "wrote ") + f"hardware/adapter/{n}")
        if not a.check:
            (OUT / n).parent.mkdir(parents=True, exist_ok=True)
            (OUT / n).write_text(files[n])
    if not stale:
        print(f"{len(files)} files current")
    return 1 if a.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
