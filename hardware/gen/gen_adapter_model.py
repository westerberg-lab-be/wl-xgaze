"""The pictures and the 3D model of the eye box's PC adapter, from the committed KiCad board.

    python3 hardware/gen/gen_adapter_model.py [folder]     (default hardware/adapter/model/)

    eye-box-adapter.stl      GitHub shows it in 3D; one color
    eye-box-adapter.glb      the same in color, with copper, mask and print
    top.png, bottom.png      both sides, labeled

Needs kicad-cli, and playwright (a developer's dependency already) for the labels. The labels' places come from the
board's own part list, so a moved part takes its label along; labels that meet each other stop the run.
"""

from __future__ import annotations

import base64
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adapter_board  # noqa: E402
import adapter_kicad  # noqa: E402

FOLDER = HERE.parent / "adapter"
NAME = "eye-box-adapter"
BOARD = FOLDER / f"{NAME}.kicad_pcb"
W, H, TOP, SIDE = 1600, 1150, 150, 0
AT = adapter_board.AT
#: Top: (text, the part or parts it points to, where the label stands: x in mm along the board, over or under it).
LABELS = [("USB-C clamps", ["tvs"], 9, "over"), ("Electronic fuse", ["fuse"], 22.5, "over"), ("5 V converter", ["buck"], 37, "over"),
          ("Switch for the fibers", ["switch"], 53, "over"), ("Light's resistor", ["tx_r"], 69.5, "over"),
          ("USB-C to the PC", ["usb"], 6, "under"), ("USB to serial", ["bridge"], 22, "under"), ("Test pads", ["tp_5v"], 36, "under"),
          ("Light's gate", ["gate"], 50, "under"), ("Fiber from the box", ["rx"], 71, "under")]
BOTTOM = [("Fiber ports' pins", ["rx"], 10, "under"), ("USB-C socket's stakes", ["usb"], 71, "under")]


def _html(png: bytes, scale: float, title: str, labels, mirrored: bool) -> str:
    """The render, with a line from each label to its part. `scale`: picture px per mm; the board stands in the middle."""
    cx, cy = W / 2, H / 2 + 30
    lines, words, taken = [], [], []
    for text, roles, x, where in labels:
        px, py = AT[roles[0]][0], AT[roles[0]][1]
        px = adapter_board.LENGTH - px if mirrored else px
        tx = cx + (x - adapter_board.LENGTH / 2) * scale
        ty = cy + (-1 if where == "over" else 1) * (adapter_board.WIDTH / 2 * scale + 56)
        half = 6.2 * len(text) + 8
        box = (tx - half, ty - 20, tx + half, ty + 20)
        if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in taken) or box[0] < 4 or box[2] > W - 4:
            raise RuntimeError(f"label {text!r} meets another or the picture's edge")
        taken.append(box)
        ex, ey = cx + (px - adapter_board.LENGTH / 2) * scale, cy + (py - adapter_board.WIDTH / 2) * scale
        lines.append(f'<line x1="{tx:.1f}" y1="{ty + (20 if where == "over" else -20):.1f}" x2="{ex:.1f}" y2="{ey:.1f}"/>'
                     f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="6"/>')
        words.append(f'<text x="{tx:.1f}" y="{ty + 7:.1f}">{text}</text>')
    return f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;background:#FAF8F3;font-family:"Helvetica Neue",Arial,sans-serif;width:{W}px;height:{H}px;position:relative;overflow:hidden}}
img{{position:absolute;left:0;top:30px;width:{W}px;height:{H}px}} svg{{position:absolute;left:0;top:0}}
line{{stroke:#C9187B;stroke-width:2.5}} circle{{fill:#C9187B;stroke:#FAF8F3;stroke-width:2}}
text{{font-size:23px;fill:#16202E;text-anchor:middle}} .t{{font-size:30px;font-weight:600;text-anchor:start}}</style>
<img src="data:image/png;base64,{base64.b64encode(png).decode()}">
<svg width="{W}" height="{H}">{''.join(lines)}{''.join(words)}<text class="t" x="40" y="52">{title}</text></svg>"""


def pictures(out: Path) -> None:
    from playwright.sync_api import sync_playwright
    zoom = 1.0
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H})
        for side, title, labels in (("top", "Top, with the parts", LABELS), ("bottom", "Bottom (turned over like a page)", BOTTOM)):
            raw = Path(tmp) / f"{side}.png"
            adapter_kicad.run("pcb", "render", "--side", side, "-w", str(W), "--height", str(H), "--zoom", str(zoom), "--quality", "high",
                              "--background", "transparent", "-o", str(raw), str(BOARD))
            page.set_content(_html(raw.read_bytes(), PX_PER_MM, title, labels, side == "bottom"))
            page.screenshot(path=str(out / f"{side}.png"))
        browser.close()


#: Picture pixels per mm of `kicad-cli pcb render` at this size and zoom 1: measured on a render of this board's outline.
PX_PER_MM = 14.4


def model(out: Path) -> None:
    adapter_kicad.run("pcb", "export", "glb", "--force", "--include-tracks", "--include-pads", "--include-silkscreen", "--include-soldermask",
                      "--output", str(out / f"{NAME}.glb"), str(BOARD))
    adapter_kicad.run("pcb", "export", "stl", "--force", "--output", str(out / f"{NAME}.stl"), str(BOARD))


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER / "model"
    out.mkdir(parents=True, exist_ok=True)
    pictures(out)
    model(out)
    for p in sorted(out.iterdir()):
        print(p.name, p.stat().st_size)


if __name__ == "__main__":
    main()
