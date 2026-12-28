"""The board of the eye box's PC adapter: KiCad's own rule check, and what KiCad does not know about the case and the capacitors.

The rule check is itself checked: a board with a planted fault must be refused, or a check that finds nothing says nothing.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
import adapter_board as ab  # noqa: E402
import adapter_kicad  # noqa: E402
import gen_adapter  # noqa: E402
import hub_common  # noqa: E402
import kicad_pcb as kp  # noqa: E402

FOLDER = ROOT / "hardware" / "adapter"
PCB = FOLDER / "eye-box-adapter.kicad_pcb"
pytestmark = pytest.mark.kicad


@pytest.fixture(scope="module")
def text():
    return PCB.read_text()


@pytest.fixture(scope="module")
def parts():
    hub_common.setup()
    kp.FPROOT, kp.LOCAL_FPROOT = hub_common.footprint_dir(), FOLDER / "lib"
    return gen_adapter.schematic()[1]


@pytest.fixture(scope="module")
def pads(parts):
    return {role: ab.pads_of(p.ref, *p.footprint.split(":"), *ab.AT[role], p.nets) for role, p in parts.items()}


def check(tmp_path: Path, text: str | None = None) -> dict:
    """KiCad's check of the committed board, or of `text` in its place, beside the committed schematic and rules."""
    work = tmp_path / "adapter"
    shutil.copytree(FOLDER, work, ignore=shutil.ignore_patterns("fab", "model"))
    if text is not None:
        (work / PCB.name).write_text(text)
    return adapter_kicad.drc(work / PCB.name)


def test_kicads_rule_check(tmp_path):
    """No error, nothing unconnected, the same parts and nets as the schematic. The one warning is planted: it shows our rule file was read."""
    found = check(tmp_path)
    assert found["unconnected_items"] == [] and found["schematic_parity"] == []
    assert [(v["severity"], v["type"]) for v in found["violations"]] == [("warning", "assertion_failure")], found["violations"]
    assert ab.CANARY in found["violations"][0]["text"]


def test_the_rule_check_finds_planted_faults(tmp_path, text):
    segments = re.findall(r"\t\(segment\n(?:\t\t.*\n)+\t\)\n", text)
    one = next(s for s in segments if '(net "LIGHT")' in s)
    cut = check(tmp_path / "cut", text.replace(one, "", 1))
    assert cut["unconnected_items"]
    m = re.search(r"\(start ([-\d.]+) ([-\d.]+)\)\n\t\t\(end ([-\d.]+) ([-\d.]+)\)", one)
    crossing = one.replace(m[0], f"(start {m[1]} {m[2]})\n\t\t(end 78 25)")
    crossed = check(tmp_path / "crossed", text.replace(one, crossing, 1))
    assert {v["type"] for v in crossed["violations"] if v["severity"] == "error"} & {"clearance", "shorting_items", "tracks_crossing"}
    moved = check(tmp_path / "other", text.replace('"C0603X104K5RACTU"', '"CC0603KRX7R9BB104"', 1))
    assert moved["schematic_parity"]


def test_every_part_once_on_the_board(text, parts):
    refs = re.findall(r'\(property "Reference" "([^"]+)"', text)
    assert sorted(refs) == sorted([p.ref for p in parts.values()] + list(ab.FIDUCIALS))


def test_parts_and_copper_clear_the_case(pads, text):
    """The board's long edges slide in the case's slots, and the case's screw channels hang over them: Hammond 1455C801."""
    for role, some in pads.items():
        for p in some:
            assert 3.5 <= p.y - p.h / 2 and p.y + p.h / 2 <= ab.WIDTH - 3.5, role
    for x0, y0, x1, y1 in re.findall(r"\(segment\n\t\t\(start ([-\d.]+) ([-\d.]+)\)\n\t\t\(end ([-\d.]+) ([-\d.]+)\)", text):
        for y in (float(y0), float(y1)):
            assert ab.RAIL + 0.1 <= y <= ab.WIDTH - ab.RAIL - 0.1


def _from_edge(x: float, y: float) -> float:
    best = 1e9
    for (ax, ay), (bx, by) in zip(ab.OUTLINE, ab.OUTLINE[1:] + ab.OUTLINE[:1]):
        t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
        best = min(best, ((x - ax - t * (bx - ax)) ** 2 + (y - ay - t * (by - ay)) ** 2) ** 0.5)
    return best


def test_ceramics_stand_5_mm_from_every_edge(pads, parts):
    for role, some in pads.items():
        if parts[role].ref.startswith("C"):
            near = min(_from_edge(p.x + sx * p.w / 2, p.y + sy * p.h / 2) for p in some for sx in (-1, 1) for sy in (-1, 1))
            assert near >= 5.0, (role, round(near, 2))


def test_ceramics_stand_5_mm_from_the_fiber_ports(pads, parts):
    """A fiber's plug pulls at the port, and the port at the board about it."""
    from adapter_lib import BACK, FACE, HALF
    for port in ("tx", "rx"):
        x, y, _ = ab.AT[port]
        for role, some in pads.items():
            if parts[role].ref.startswith("C"):
                for p in some:
                    dx = max(x + BACK - p.x - p.w / 2, p.x - p.w / 2 - x - FACE, 0)
                    dy = max(y - HALF - p.y - p.h / 2, p.y - p.h / 2 - y - HALF, 0)
                    assert (dx * dx + dy * dy) ** 0.5 >= 5.0, (role, port)


def test_the_receivers_capacitor_is_near_enough(pads):
    """AV02-0176EN: from pin 2 to the common pin and back through the capacitor no more than 20 mm of lead."""
    at = {(role, p.num): (p.x, p.y) for role in ("rx", "rx_100n") for p in pads[role]}
    lead = sum(((at["rx", a][0] - at["rx_100n", b][0]) ** 2 + (at["rx", a][1] - at["rx_100n", b][1]) ** 2) ** 0.5 for a, b in (("2", "1"), ("3", "2")))
    assert lead <= 20.0, lead


def test_the_ground_layers_are_whole(text):
    """In1 and In2 carry nothing but ground, so every signal has its return beneath it; the fuse's own ground is apart."""
    for block in re.findall(r"\t\(segment\n(?:\t\t.*\n)+\t\)", text):
        assert '"F.Cu"' in block or '"B.Cu"' in block
    zones = re.findall(r'\(zone\n\t\t\(net "([^"]+)"\)\n\t\t\(layer "([^"]+)"\)', text)
    assert {n for n, layer in zones if layer.startswith("In")} == {"GND"}
    assert {(n, layer) for n, layer in zones if n == "RTN"} == {("RTN", "F.Cu"), ("RTN", "B.Cu")}


def test_the_print_says_what_goes_where(text):
    front = {m for m in re.findall(r'\(gr_text "([^"]+)"(?:(?!\(gr_text)[\s\S])*?\(layer "F\.SilkS"\)', text)}
    assert {"wl-xgaze", "eye box USB adapter", "rev A", ab.DATE, "RST", "USB-C 5V", "TO PC", "FIBER OUT TO BOX", "FIBER IN FROM BOX", "READY", "TO BOX", "FROM BOX"} <= front


def test_the_files_carry_title_date_and_revision(text):
    for t in (text, PCB.with_suffix(".kicad_sch").read_text()):
        assert f'(date "{ab.DATE}")' in t and '(rev "A")' in t


@pytest.mark.long
def test_the_board_is_what_the_generator_writes(text):
    """Routes the board again: one to three minutes."""
    assert gen_adapter.build()["eye-box-adapter.kicad_pcb"] == text
