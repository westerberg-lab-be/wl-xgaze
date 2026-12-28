#!/usr/bin/env python3
"""Make what lets a person see the limit board: model/eye-lamp-limit.glb (in color), .stl (GitHub shows it), .step (for the case's drawing) two pictures with names and a map of the test points. WELFARE ITEM 2.

    python3 hardware/gen/gen_limit_model.py [outdir]      (needs kicad-cli, numpy and Pillow; about a minute)

Always from the committed hardware/limit/limit.kicad_pcb: with a change not committed it refuses. Same method as gen_box_model.py, whose mesh reader it uses.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from gen_box_model import GRAY, INK, PAPER, TEAL, coarser, font, meshes
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "hardware/limit/limit.kicad_pcb"
W, H = 130.0, 46.0
NAME = "eye-lamp-limit"
#: name -> the point on the board, mm
BACK = {"Lamp's transistor": (33.5, 3), "Heat switch": (37.8, 6.2), "Wires of the sensor on its tab": (27.6, 7), "Measuring resistors": (54.5, 11), "10.5 V and 3.3 V": (77, 19), "Chosen at sealing": (100, 25), "To the case": (125.5, 4.5)}
FRONT = {"Driver: LED": (15, 42), "Driver: 15 V": (38, 42), "Power": (55.5, 39), "Signals": (80, 42), "To the LED": (120, 28)}


def stamp() -> str:
    """Tells which board file a model was made from; tests/test_limit_layout.py compares it."""
    return hashlib.sha256(BOARD.read_bytes()).hexdigest()[:16]


def kicad(*args: str) -> None:
    done = subprocess.run(["kicad-cli", "pcb", *args, str(BOARD)], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(done.stdout + done.stderr)


def write_stl(path: Path, bodies: list[np.ndarray]) -> int:
    tri = np.concatenate(bodies)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    rows = np.zeros(len(tri), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rows["n"], rows["v"] = normal, tri
    path.write_bytes(f"wl-xgaze limit board, not for printing, board {stamp()}".encode().ljust(80) + struct.pack("<I", len(tri)) + rows.tobytes())
    return len(tri)


def picture(render: Path, out: Path, title: str, above: dict, below: dict, mirrored: bool) -> None:
    """The render on paper, names outside it, each on a thin line to its place."""
    img = Image.open(render).convert("RGBA")
    img = img.crop(img.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
    wide, side = 2200, 160
    img = img.resize((wide, round(img.height * wide / img.width)), Image.LANCZOS)
    k, top, foot = wide / W, 270 if above else 150, 170
    high = round(H * k)
    up_by = (img.height - high) // 2 if img.height > high else 0  # plugs that stand over the edge
    page = Image.new("RGB", (wide + 2 * side, img.height + top + foot), PAPER)
    page.paste(img, (side, top), img)
    d, f = ImageDraw.Draw(page), font(34)
    d.text((side, 34), title, font=font(48), fill=INK)
    d.text((page.width - side, 50), "Not built. Board 130 × 46 mm", font=f, fill=GRAY, anchor="ra")
    for names, up in ((above, True), (below, False)):
        spots = sorted((side + ((W - x) if mirrored else x) * k, top + up_by + y * k, n) for n, (x, y) in names.items())
        half = [d.textlength(n, font=f) / 2 for *_, n in spots]
        at = [min(max(x, 30 + h), page.width - 30 - h) for (x, _, _), h in zip(spots, half, strict=True)]
        for _ in range(400):  # names that touch push each other aside
            for i in range(len(at) - 1):
                over = at[i] + half[i] + 40 - (at[i + 1] - half[i + 1])
                if over > 0:
                    at[i], at[i + 1] = at[i] - over / 2, at[i + 1] + over / 2
            at = [min(max(x, 30 + h), page.width - 30 - h) for x, h in zip(at, half, strict=True)]
        assert all(at[i] + half[i] < at[i + 1] - half[i + 1] for i in range(len(at) - 1)), "names overlap"
        line = top - 80 if up else top + img.height + 60
        for (x, y, n), cx in zip(spots, at, strict=True):
            d.text((cx, line), n, font=f, fill=INK, anchor="md" if up else "ma")
            way = [(cx, line + 14 if up else line - 12), (x, top - 20 if up else top + img.height + 14), (x, y)]
            d.line(way, fill=PAPER, width=8, joint="curve")
            d.line(way, fill=TEAL, width=3, joint="curve")
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=TEAL, outline=PAPER, width=2)
    page.quantize(256, dither=Image.Dither.FLOYDSTEINBERG).save(out, optimize=True)


def points(render: Path, out: Path) -> None:
    """The bench's map: each test point's number at its place, and what it is in a list below. The board itself has no room for the names."""
    at = json.loads((BOARD.parent / "places.json").read_text())
    names = dict(re.findall(r'\(property "Reference" "(TP\d+)"(?:(?!\(property "Reference").)*?\(property "Value" "([^"]*)"', BOARD.read_text(), re.S))
    refs = sorted(names)
    assert refs and set(refs) == {r for r in at if r.startswith("TP")}
    img = Image.open(render).convert("RGBA")
    img = img.crop(img.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
    wide, side, top, cols = 2200, 80, 130, 6
    img = img.resize((wide, round(img.height * wide / img.width)), Image.LANCZOS)
    k, rows = wide / W, -(-len(refs) // cols)
    up_by = max(0, (img.height - round(H * k)) // 2)
    page = Image.new("RGB", (wide + 2 * side, top + img.height + 60 + rows * 52 + 30), PAPER)
    page.paste(img, (side, top), img)
    d, f = ImageDraw.Draw(page), font(34)
    d.text((side, 34), "Eye lamp's limit board: test points, from above", font=font(48), fill=INK)
    for i, ref in enumerate(refs):
        x, y = side + at[ref][0] * k, top + up_by + at[ref][1] * k
        d.ellipse((x - 21, y - 21, x + 21, y + 21), fill=PAPER, outline=TEAL, width=4)
        d.text((x, y), str(i + 1), font=font(26), fill=INK, anchor="mm")
        cx, cy = side + (i // rows) * (wide / cols), top + img.height + 60 + (i % rows) * 52
        d.text((cx + 40, cy), str(i + 1), font=f, fill=TEAL, anchor="ra")
        d.text((cx + 58, cy), names[ref], font=f, fill=INK)
    page.quantize(256, dither=Image.Dither.FLOYDSTEINBERG).save(out, optimize=True)


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "model"
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", str(BOARD)]).returncode:
        raise SystemExit("limit.kicad_pcb has changes that aren't committed")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        glb = out / f"{NAME}.glb"
        kicad("export", "glb", "--subst-models", "-f", "--include-tracks", "--include-pads", "-o", str(glb))
        kicad("export", "step", "--subst-models", "-f", "-o", str(out / f"{NAME}.step"))
        n = write_stl(out / f"{NAME}.stl", [coarser(t) for t in meshes(glb.read_bytes())])
        for side, title, above, below in (("top", "Eye lamp's limit board, from above", BACK, FRONT), ("bottom", "Eye lamp's limit board, from below", {}, FRONT)):
            raw = Path(tmp) / f"{side}.png"
            kicad("render", "--side", side, "--background", "transparent", "--quality", "basic", "-w", "3400", "-h", "1500", "--zoom", "1.0", "-o", str(raw))
            picture(raw, out / f"{NAME}-{side}.png", title, above, below, side == "bottom")
            if side == "top":
                points(raw, out / f"{NAME}-test-points.png")
    print(f"{n} triangles;", ", ".join(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in sorted(out.glob(NAME + '*'))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
