#!/usr/bin/env python3
"""Make what lets a person see the board: model/eye-box-board.glb (in color), .stl (GitHub shows it) and two pictures with names on them.

    python3 hardware/gen/gen_box_model.py [outdir]      (needs kicad-cli, numpy and Pillow; about a minute)

Always from the committed hardware/box/box.kicad_pcb: with a change not committed it refuses. KiCad exports the bodies; for the STL they are made coarser
here, since GitHub shows no file over 10 MB.
"""

from __future__ import annotations

import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "hardware/box/box.kicad_pcb"
W, H = 430.0, 100.0
STATE = "First placement, not routed yet"
PAPER, INK, GRAY, TEAL = "#FAF8F3", "#16202E", "#55606F", "#0A6E6B"
#: name -> the point on the board, mm
BACK = {"Fuse and electronic fuse": (30, 50), "Supplies": (48, 24), "Three motor controllers": (100, 18), "To the eye lamp's limit board": (180, 7), "Lamps' guards and limits": (176, 25),
        "MCU": (243, 24), "Reset": (268, 22), "Left out: the lamp driver's own compartment": (379, 19)}
FRONT = {"24 V": (11, 84), "Hand switch": (39, 91), "Motors": (83, 94), "Lamps 1, 2": (120, 84), "Eye lamp": (143, 93), "Camera plate: signals": (180, 93),
         "Eight behavior cameras": (274, 94), "Four fibers, and room for a fifth": (374, 94)}
UNDER = {"24 V": (11, 80), "Hand switch": (39, 88), "Motors": (83, 91), "Camera plate: signals": (180, 90), "Eight behavior cameras": (274, 94), "Four fibers, and room for a fifth": (374, 94)}


def stamp() -> str:
    """Tells which board file a model was made from; tests/test_box_layout.py compares it."""
    return hashlib.sha256(BOARD.read_bytes()).hexdigest()[:16]


def kicad(*args: str) -> None:
    done = subprocess.run(["kicad-cli", "pcb", *args, str(BOARD)], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(done.stdout + done.stderr)


def meshes(glb: bytes):
    """Every body's triangles in mm, KiCad's axes turned so that z is up."""
    n = struct.unpack("<I", glb[12:16])[0]
    j, blob = json.loads(glb[20:20 + n]), glb[28 + n:]

    def read(i: int) -> np.ndarray:
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        kind = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
        wide = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", 0)
        size = np.dtype(kind).itemsize * wide
        if step and step != size:
            return np.array([np.frombuffer(blob, kind, wide, at + k * step) for k in range(a["count"])])
        return np.frombuffer(blob, kind, a["count"] * wide, at).reshape(-1, wide)

    def walk(i: int, m: np.ndarray):
        node = j["nodes"][i]
        own = np.eye(4)
        if "matrix" in node:
            own = np.array(node["matrix"]).reshape(4, 4).T
        else:
            x, y, z, w = node.get("rotation", (0, 0, 0, 1))
            turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            own[:3, :3] = turn * np.array(node.get("scale", (1, 1, 1)))
            own[:3, 3] = node.get("translation", (0, 0, 0))
        m = m @ own
        if "mesh" in node:
            parts = []
            for p in j["meshes"][node["mesh"]]["primitives"]:
                v = read(p["attributes"]["POSITION"]).astype(float)
                v = (v @ m[:3, :3].T + m[:3, 3]) * 1000
                parts.append(np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)[read(p["indices"]).reshape(-1, 3)])
            yield np.concatenate(parts)
        for c in node.get("children", ()):
            yield from walk(c, m)

    for i in j["scenes"][j.get("scene", 0)]["nodes"]:
        yield from walk(i, np.eye(4))


def coarser(tri: np.ndarray) -> np.ndarray:
    """Corners moved to a grid that fits the body's size; triangles that vanish or repeat are dropped."""
    size = np.ptp(tri.reshape(-1, 3), axis=0)
    if len(tri) < 200:
        return tri
    grid = np.clip(size.max() / 24, 0.12, 0.6)
    low = tri.reshape(-1, 3).min(0)
    cell = np.round((tri - low) / grid).astype(np.int64)
    whole = (cell[:, 0] != cell[:, 1]).any(1) & (cell[:, 1] != cell[:, 2]).any(1) & (cell[:, 0] != cell[:, 2]).any(1)
    cell = cell[whole]
    key = np.sort((cell * np.array([1, 4096, 4096 * 4096])).sum(2), 1)
    _, first = np.unique(key, axis=0, return_index=True)
    return cell[first] * grid + low


def write_stl(path: Path, bodies: list[np.ndarray]) -> int:
    tri = np.concatenate(bodies)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    rows = np.zeros(len(tri), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rows["n"], rows["v"] = normal, tri
    path.write_bytes(f"wl-xgaze eye box, not for printing, board {stamp()}".encode().ljust(80) + struct.pack("<I", len(tri)) + rows.tobytes())
    return len(tri)


def font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("Helvetica.ttc", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise SystemExit("no font found")


def picture(render: Path, out: Path, title: str, above: dict, below: dict, mirrored: bool) -> None:
    """The render on paper, names outside it, each on a thin line to its place."""
    img = Image.open(render).convert("RGBA")
    box = img.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    img = img.crop(box)
    img = img.resize((2400, round(img.height * 2400 / img.width)), Image.LANCZOS)
    k, side, foot = 2400 / W, 60, 170
    top = 250 if above else 130
    page = Image.new("RGB", (2400 + 2 * side, img.height + top + foot), PAPER)
    page.paste(img, (side, top), img)
    d, f = ImageDraw.Draw(page), font(30)
    d.text((side, 34), title, font=font(44), fill=INK)
    d.text((page.width - side, 48), STATE + ". Board 430 × 100 mm", font=f, fill=GRAY, anchor="ra")
    for names, up in ((above, True), (below, False)):
        spots = sorted(((side + ((W - x) if mirrored else x) * k, top + y * k, n) for n, (x, y) in names.items()))
        half = [d.textlength(n, font=f) / 2 for *_, n in spots]
        at = [min(max(x, side + h), page.width - side - h) for (x, _, _), h in zip(spots, half)]
        for _ in range(400):  # names that touch push each other aside
            for i in range(len(at) - 1):
                over = at[i] + half[i] + 34 - (at[i + 1] - half[i + 1])
                if over > 0:
                    at[i], at[i + 1] = at[i] - over / 2, at[i + 1] + over / 2
            at = [min(max(x, side + h), page.width - side - h) for x, h in zip(at, half)]
        assert all(at[i] + half[i] < at[i + 1] - half[i + 1] for i in range(len(at) - 1)), "names overlap"
        line = top - 80 if up else top + img.height + 60
        for (x, y, n), cx in zip(spots, at):
            d.text((cx, line), n, font=f, fill=INK, anchor="md" if up else "ma")
            knee = line + 14 if up else line - 12
            d.line([(cx, knee), (x, top - 20 if up else top + img.height + 14), (x, y)], fill=PAPER, width=7, joint="curve")
            d.line([(cx, knee), (x, top - 20 if up else top + img.height + 14), (x, y)], fill=TEAL, width=3, joint="curve")
            d.ellipse((x - 8, y - 8, x + 8, y + 8), fill=TEAL, outline=PAPER, width=2)
    page.quantize(256, dither=Image.Dither.FLOYDSTEINBERG).save(out, optimize=True)


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "model"
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", str(BOARD)]).returncode:
        raise SystemExit("box.kicad_pcb has changes that aren't committed")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        glb = out / "eye-box-board.glb"
        kicad("export", "glb", "--subst-models", "-f", "-o", str(glb))
        n = write_stl(out / "eye-box-board.stl", [coarser(t) for t in meshes(glb.read_bytes())])
        for side in ("top", "bottom"):
            raw = Path(tmp) / f"{side}.png"
            kicad("render", "--side", side, "--background", "transparent", "--quality", "basic", "-w", "3400", "-h", "1100", "--zoom", "3.0", "-o", str(raw))
            if side == "top":
                picture(raw, out / "eye-box-board-top.png", "Eye box, main board, from above", BACK, FRONT, False)
            else:
                picture(raw, out / "eye-box-board-bottom.png", "Eye box, main board, from below", {}, UNDER, True)
    print(f"{n} triangles;", ", ".join(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in sorted(out.iterdir())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
