"""What both finders said of a fixed set of simulated pictures before the outline came (2026-12-26), so that a change meant to leave the found
positions alone can be held to every bit of them. `test_agreement.py` compares.

    PYTHONPATH=. python tests/unchanged.py    write the file anew, once a change of the positions is wanted and has been judged

The last bits of a sine or of a solved matrix depend on the machine's own libraries. So the file names the kind of machine that wrote it, and
only there is every bit compared; elsewhere the numbers only have to be near. **Simulated eyes only.**
"""

from __future__ import annotations

import csv
import platform
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
from pictures import camera, look, p1_at_peak, smeared, two_p1s

from wl_xgaze import simeyes, simmotion
from wl_xgaze.finder import Found
from wl_xgaze.simeyes import Eye, LidGlint, State, Tear

FILE = Path(__file__).resolve().parent / "golden" / "found" / "before-outline.csv"
RATES = (500, 1000)
KIND = f"{platform.system()} {platform.release()} {platform.machine()}, numpy {np.__version__}"
#: What is compared: the pupil, its size, P1, P4 and the marks. The outline is not among them.
PAIRS = ("pupil", "axes_px", "p1", "p4")
ALONE = ("angle_rad", "p1_height", "p1_sigma_px", "p1_misfit", "p4_height", "p4_sigma_px", "p4_misfit", "noise_dn", "lid_upper_mm",
         "lid_lower_mm", "p1_smear_px", "p4_smear_px", "p4_stretch_px")
WHOLE = ("rays_used", "p1_dim", "p1_two", "p1_too_dim")
NAMES = (*(f"{name}_{way}" for name in PAIRS for way in "xy"), *ALONE, *WHOLE, "fine_mark", "coarse_mark")


def pictures(rate_hz: int) -> Iterator[np.ndarray]:
    """In this order, as one eye's: every pupil from the smallest to a wide one, lids, a glint, a tear, a lens out of focus, streaks, two spots
    alike, a dim P1, no pupil at all, and an eye that moves and blinks."""
    cam, rng = camera(300, 280), np.random.default_rng(rate_hz)
    level, eye = State(0.0, 0.0, 5.0, 3.6, -4.0), Eye(texture_seed=rate_hz)
    for size in (1.6, 2.0, 3.0, 7.0):
        yield simeyes.render(cam, eye, replace(level, pupil_mm=size, az_deg=size), rng)[0]
    for upper, lower in ((1.2, -4.0), (0.6, -1.5), (3.6, -1.0), (-0.3, -4.0)):
        yield simeyes.render(cam, eye, replace(level, lid_upper_mm=upper, lid_lower_mm=lower), rng)[0]
    yield simeyes.render(cam, eye, level, rng, (LidGlint(0.5, 0.8, 50.0), Tear(-0.6, 0.6)))[0]
    blurred = replace(eye, p1_sigma_um=2 * eye.p1_sigma_um, p4_sigma_um=2 * eye.p4_sigma_um)
    light = simeyes.light(cam, blurred, level)
    for _ in range(3):  # and the pupil's edge with them
        light = (light + sum(np.roll(light, by, way) for by in (-2, 2) for way in (0, 1))) / 5
    yield simeyes.expose(cam, light, rng)
    yield simeyes.expose(cam, smeared(cam, eye, level, (0.8, 0.3)), rng)
    yield simeyes.expose(cam, two_p1s(cam, eye, replace(level, p4_snr=0.0), 0.7), rng)
    yield simeyes.expose(cam, p1_at_peak(cam, eye, level, 180.0), rng)
    yield np.clip(rng.normal(30, 3, (280, 300)).round(), 0, 255).astype(np.uint8)
    yield rng.integers(0, 256, (280, 300), dtype=np.uint8)
    trace = simmotion.trace(20.0, 1000, rng)
    first = next(k for k, state in enumerate(trace) if state.lid_upper_mm < simmotion.LID_UPPER_MM)
    for state in trace[first : first + 60 : 5000 // rate_hz]:
        yield simeyes.render(cam, eye, replace(state, pupil_mm=2.4, p4_snr=24.0), rng)[0]


def row(found: Found, judged) -> list[float]:
    return [float(v) for v in (*(v for name in PAIRS for v in getattr(found, name)), *(getattr(found, name) for name in (*ALONE, *WHOLE)),
                               judged.fine_mark, judged.coarse_mark)]


def seen(engine: str, rate_hz: int) -> list[list[float]]:
    return [row(f, j) for f, j in zip(*look(pictures(rate_hz), engine, rate_hz=float(rate_hz)), strict=True)]


def kept() -> tuple[str, dict[tuple[str, int], list[list[float]]]]:
    """The kind of machine that wrote the file, and its rows by finder and rate."""
    out: dict[tuple[str, int], list[list[float]]] = {}
    with FILE.open(encoding="utf-8", newline="") as file:
        kind = file.readline().removeprefix("# ").strip()
        for line in csv.DictReader(file):
            out.setdefault((line["finder"], int(line["rate_hz"])), []).append([float(line[name]) for name in NAMES])
    return kind, out


if __name__ == "__main__":
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("w", encoding="utf-8", newline="") as file:
        file.write(f"# {KIND}\n")
        write = csv.writer(file, lineterminator="\n")
        write.writerow(("finder", "rate_hz", *NAMES))
        for engine in ("cpp", "numpy"):
            for rate_hz in RATES:
                write.writerows((engine, rate_hz, *map(repr, values)) for values in seen(engine, rate_hz))
