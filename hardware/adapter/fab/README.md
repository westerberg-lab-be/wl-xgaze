# The eye box's PC adapter: the files for PCBWay

Written by `python3 hardware/gen/gen_adapter_fab.py` from the committed board and schematic; `--check` says whether they are current, and
`tests/test_adapter_fab.py` holds them to it. **Nothing here has been uploaded, quoted or ordered: that is the lab's to do**, after the lab head's yes.

| File | What it is |
|---|---|
| `eye-box-adapter-gerber.zip` | the Gerbers (4 copper layers) and drill files, the one file the quote form takes; `gerber/` is the same, unpacked |
| `eye-box-adapter-bom-pcbway.csv` | the parts to buy, by their makers' numbers, with a Substitutes column |
| `eye-box-adapter-cpl-pcbway.csv` | the places of the surface-mount parts, mm |
| `eye-box-adapter-pos.csv` | KiCad's own position file, for checking |

## The order: PCBWay, 5 boards, 1 assembled

| Setting | Value |
|---|---|
| Quantity | **5 boards** |
| Assembly | **Turnkey, top side, 1 assembled** |
| Layers, size | 4, 81.6 × 50 mm, single boards |
| Material, thickness | FR-4, 1.6 mm (the case's slot is made for it) |
| Copper | 1 oz outer; inner as PCBWay's standard for 4 layers |
| Least track and space | 0.15 / 0.15 mm (6 mil) |
| Least hole | 0.2 mm (the heat vias under U101, U102 and U103, their footprints' own); routed vias 0.3 mm |
| Surface | immersion gold (ENIG) |
| Vias | tented |
| Special options | none |

**Notes for the order:**

- **The capacitors marked SOFT have flexible terminations. Never fit an ordinary type**; ask the lab if one cannot be had.
- **U105 is an SN74LVC1G97, never a 1G98**, which would do the opposite.
- U103 (CP2105) arrives unprogrammed and stays so. No function test.
- The socket J101 stands at the left edge and the lights D106, D107 and D108 shine over it. The fiber ports U106 and U107 reach about 15 mm over the right edge. **Rails on the long edges only.**
- U106 and U107 are soldered from below, standing flat on the board; no wash into their ports: leave the caps on.
- **Before anything is soldered, PCBWay sends its placement picture and the lab approves it.** Look at pin 1 of U101 to U105, U108 and U109, at Q101, and at the bands or marks of D104 to D109.
- **U109 is a TLV803EA29R**: without the R its pins 1 and 2 are swapped, and the bridge would never start.
- Pack the ports' caps with the board.

`Yes` under Substitutes stands only where the description says all that matters: 1 % resistors and the one 22 pF capacitor.

**Bought by the lab, not by PCBWay:** the case (Hammond 1455C801) and two nuts for the ports (C&K 472706201).
