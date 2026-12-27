"""The pictures and the 3D model of the eye box's PC adapter, from the committed KiCad board.

    python3 hardware/gen/gen_adapter_model.py [folder]     (default hardware/adapter/model/)

    eye-box-adapter.stl      GitHub shows it in 3D; one color
    eye-box-adapter.glb      the same in color, with copper, mask and print
    top.png, bottom.png      both sides, with numbered parts

Needs kicad-cli, and playwright (a developer's dependency already) for the labels. The labels' places come from the
board's own part list, so a moved part takes its mark along; marks that meet each other stop the run.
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
W, H = 1568, 1120        # kicad-cli rounds a render's size down to multiples of 32
SHIFT, LEGEND, TALL = -120, 850, 1010       # the render moved up under the title; the legend's first line; the picture's height
AT = adapter_board.AT
#: A number stands on each part, and the legend under the picture says what it is: no line crosses the board's own print.
TOP = [("USB-C to the PC", "usb"), ("Clamp of the 5 V", "tvs"), ("Electronic fuse", "fuse"), ("5 V converter", "buck"),
       ("USB to serial bridge", "bridge"), ("Switch that feeds the fibers", "switch"), ("Gate: light only if the PC asks", "gate"),
       ("Resistor that sets the light", "tx_r"), ("Fiber out, to the eye box", "tx"), ("Fiber in, from the eye box", "rx"),
       ("Schmitt buffer of the receiver", "buffer")]
BOTTOM = [("Fiber out: pins", "tx"), ("Fiber in: pins", "rx"), ("USB-C socket: stakes", "usb")]
MARK = 12       # a mark's radius, px


def _html(png: bytes, title: str, labels, mirrored: bool) -> str:
    """The render, a numbered mark on each part, and the legend."""
    cx, cy = W / 2, H / 2 + SHIFT
    marks, legend, at = [], [], []
    for k, (text, role) in enumerate(labels, 1):
        x, y = AT[role][0], AT[role][1]
        x = adapter_board.LENGTH - x if mirrored else x
        px, py = cx + (x - adapter_board.LENGTH / 2) * PX_PER_MM, cy + (y - adapter_board.WIDTH / 2) * PX_PER_MM
        if any(abs(px - a) < 2 * MARK and abs(py - b) < 2 * MARK for a, b in at):
            raise RuntimeError(f"mark {text!r} meets another")
        at.append((px, py))
        marks.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{MARK}"/><text class="n" x="{px:.1f}" y="{py + 5.5:.1f}">{k}</text>')
        lx, ly = 60 + 490 * ((k - 1) % 3), LEGEND + 42 * ((k - 1) // 3)
        legend.append(f'<circle cx="{lx}" cy="{ly - 8}" r="{MARK}"/><text class="n" x="{lx}" y="{ly - 2.5}">{k}</text>'
                      f'<text x="{lx + 24}" y="{ly}">{text}</text>')
    # The render's holes let the page shine through; a dark area behind the board, 1 mm inside its edge, keeps them dark.
    behind = "".join(f'<div class="d" style="left:{cx - w * PX_PER_MM / 2:.0f}px;top:{cy - h * PX_PER_MM / 2:.0f}px;'
                     f'width:{w * PX_PER_MM:.0f}px;height:{h * PX_PER_MM:.0f}px"></div>'
                     for w, h in ((adapter_board.LENGTH - 2, 38), (75.6, adapter_board.WIDTH - 2)))
    return f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;background:#FAF8F3;font-family:"Helvetica Neue",Arial,sans-serif;width:{W}px;height:{TALL}px;position:relative;overflow:hidden}}
img{{position:absolute;left:0;top:{SHIFT}px;width:{W}px;height:{H}px}} svg{{position:absolute;left:0;top:0}}
circle{{fill:#C9187B;stroke:#FAF8F3;stroke-width:1.5}} text{{font-size:23px;fill:#16202E}}
.n{{font-size:15px;font-weight:600;fill:#FAF8F3;text-anchor:middle}} .t{{font-size:30px;font-weight:600}}.d{{position:absolute;background:#1D3527}}</style>{behind}
<img src="data:image/png;base64,{base64.b64encode(png).decode()}">
<svg width="{W}" height="{TALL}">{''.join(marks)}{''.join(legend)}<text class="t" x="48" y="58">{title}</text></svg>"""


def pictures(out: Path) -> None:
    from playwright.sync_api import sync_playwright
    zoom = 1.0
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": TALL})
        for side, title, labels in (("top", "Top, with the parts", TOP), ("bottom", "Bottom (turned over like a page)", BOTTOM)):
            raw = Path(tmp) / f"{side}.png"
            adapter_kicad.run("pcb", "render", "--side", side, "-w", str(W), "--height", str(H), "--zoom", str(zoom), "--quality", "basic",
                              "--background", "transparent", "-o", str(raw), str(BOARD))
            page.set_content(_html(raw.read_bytes(), title, labels, side == "bottom"))
            page.screenshot(path=str(out / f"{side}.png"))
        browser.close()


#: Picture pixels per mm of `kicad-cli pcb render` at this size and zoom 1: measured on a render of this board's outline.
PX_PER_MM = 13.6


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
