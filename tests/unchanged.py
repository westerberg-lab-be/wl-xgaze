"""What both finders said of a fixed set of simulated pictures before the outline came (2026-12-26), so that a change meant to leave the found
positions alone can be held to every bit of them. `test_agreement.py` compares.

    PYTHONPATH=. python tests/unchanged.py    write the file anew, once a change of the positions is wanted and has been judged; and say
                                              what is not as it was in the file before

The last bits of a sine or of a solved matrix depend on the machine's own libraries. So the file names the kind of machine that wrote it, its
system and its processor, and there every bit is compared, whatever the system's release and numpy's version are now: an update that changes a bit
fails the test, which then names both. If the numbers are still within `NEAR` and the rest is exact, it was the update, and the file is written
anew. On another kind of machine the marks, the counts, the flags and what is missing are the same, and each number is within `NEAR`. Each
picture's checksum is in the file, so that a picture drawn otherwise is not taken for a change of the finder. **Simulated eyes only.**
"""

from __future__ import annotations

import csv
import hashlib
import platform
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from pictures import camera, look, p1_at_peak, smeared, two_p1s

from wl_xgaze import simeyes, simmotion
from wl_xgaze.finder import Found
from wl_xgaze.simeyes import Eye, Lashes, LidGlint, State, Tear

FILE = Path(__file__).resolve().parent / "golden" / "found" / "before-outline.csv"
RATES = (500, 1000)
KIND = f"{platform.system()} {platform.machine()}"
VERSIONS = f"release {platform.release()}, numpy {np.__version__}"
#: On another kind of machine a number is this near: a place or a width in px, and any other in its own unit, or as a part of itself above 1.
NEAR = 1e-6
#: What is compared: the pupil, its size, P1, P4 and the marks. The outline is not among them.
PAIRS = ("pupil", "axes_px", "p1", "p4")
ALONE = ("angle_rad", "p1_height", "p1_sigma_px", "p1_misfit", "p4_height", "p4_sigma_px", "p4_misfit", "noise_dn", "lid_upper_mm",
         "lid_lower_mm", "p1_smear_px", "p4_smear_px", "p4_stretch_px")
WHOLE = ("rays_used", "p1_dim", "p1_two", "p1_too_dim")
#: These pupils still move at the finder's last refit (`finder.REFITS`), and at the one after it: lashes and lids leave it few edges.
RESTLESS = {500: (7, 62, 79, 191), 1000: (96, 201, 426, 577)}
NAMES = (*(f"{name}_{way}" for name in PAIRS for way in "xy"), *ALONE, *WHOLE, "fine_mark", "coarse_mark")


def pictures(rate_hz: int) -> Iterator[np.ndarray]:
    """In this order, as one eye's: every pupil from the smallest to a wide one, lids, a glint, a tear, a lens out of focus, streaks, two spots
    alike, a dim P1, no pupil at all, an eye that moves and blinks, and pupils that do not come to rest."""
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
    for seed in RESTLESS[rate_hz]:
        yield restless(cam, seed)


def restless(cam, seed: int) -> np.ndarray:
    """Half under its lids, behind lashes, its edge out of focus."""
    rng = np.random.default_rng(seed)
    upper = rng.uniform(0.3, 1.8)
    state = State(rng.uniform(-6, 6), rng.uniform(-5, 5), rng.uniform(3.0, 6.5), upper, -rng.uniform(1.0, 3.0), p4_snr=24.0)
    return simeyes.render(cam, Eye(texture_seed=seed, pupil_blur_um=rng.uniform(20, 110)), state, rng, (Lashes(seed=seed),))[0]


def checksums(rate_hz: int) -> list[str]:
    return [hashlib.sha256(picture.tobytes()).hexdigest()[:16] for picture in pictures(rate_hz)]


def row(found: Found, judged) -> list[float]:
    return [float(v) for v in (*(v for name in PAIRS for v in getattr(found, name)), *(getattr(found, name) for name in (*ALONE, *WHOLE)),
                               judged.fine_mark, judged.coarse_mark)]


def seen(engine: str, rate_hz: int) -> list[list[float]]:
    return [row(f, j) for f, j in zip(*look(pictures(rate_hz), engine, rate_hz=float(rate_hz)), strict=True)]


@dataclass(frozen=True)
class Kept:
    """The file: what wrote it, and by finder and rate the pictures' checksums and what was found."""

    kind: str
    versions: str
    pictures: dict[tuple[str, int], list[str]]
    rows: dict[tuple[str, int], list[list[float]]]


def kept() -> Kept:
    out = {}, {}
    with FILE.open(encoding="utf-8", newline="") as file:
        kind, _, versions = file.readline().removeprefix("# ").strip().partition(", ")
        for line in csv.DictReader(file):
            which = line["finder"], int(line["rate_hz"])
            out[0].setdefault(which, []).append(line["picture"])
            out[1].setdefault(which, []).append([float(line[name]) for name in NAMES])
    return Kept(kind, versions, *out)


def changed(was, now, near: float = 0.0) -> list[str]:
    """Every value that is not as it was, by picture and name. `near` is for the numbers that are measured; the rest, and what is missing, is exact."""
    was, now = np.array(was), np.array(now)
    assert was.shape == now.shape == (len(was), len(NAMES))
    room = near * np.maximum(np.abs(was), 1.0)
    for n, name in enumerate(NAMES):
        if name in WHOLE or name.endswith("_mark"):
            room[:, n] = 0.0
        elif name.endswith(("_x", "_y")):
            room[:, n] = near
    same = (np.isnan(was) & np.isnan(now)) | (np.abs(was - now) <= room)
    return [f"picture {k}: {NAMES[n]} was {float(was[k, n])!r}, is {float(now[k, n])!r}" for k, n in np.argwhere(~same)]


if __name__ == "__main__":
    before = kept() if FILE.exists() else None
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("w", encoding="utf-8", newline="") as file:
        file.write(f"# {KIND}, {VERSIONS}\n")
        write = csv.writer(file, lineterminator="\n")
        write.writerow(("finder", "rate_hz", "picture", *NAMES))
        for engine in ("cpp", "numpy"):
            for rate_hz in RATES:
                found = seen(engine, rate_hz)
                write.writerows((engine, rate_hz, picture, *map(repr, values)) for picture, values in zip(checksums(rate_hz), found, strict=True))
                if before:
                    was = before.rows[engine, rate_hz]
                    if len(was) != len(found):
                        print(engine, rate_hz, "other pictures:", len(was), "before,", len(found), "now")
                        continue
                    print(engine, rate_hz, len(changed(was, found)), "values not to the bit as before;", len(changed(was, found, NEAR)), "not near")
