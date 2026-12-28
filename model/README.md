# The eye box's main board, first model

> **Being placed anew (2026-12-28): the 24 V capacitors stand too far from their chips here.** Don't take this placement for the one to route.

**First placement: every part has its place, no wire is routed yet.** Nothing has been built or ordered, and the board is still to be reviewed.

![The board from above, with names at its groups and plugs](eye-box-board-top.png)

![The board from below](eye-box-board-bottom.png)

| File | Use |
|---|---|
| [`eye-box-board.stl`](eye-box-board.stl) | Click it: GitHub shows it in 3D. One color, millimeters, small parts made coarser |
| [`eye-box-board.glb`](eye-box-board.glb) | The same in color, for any glTF viewer, Blender or slides |

For looking at, **not for printing or measuring**. All four files are made from the committed [`box.kicad_pcb`](../hardware/box/box.kicad_pcb) by
[`gen_box_model.py`](../hardware/gen/gen_box_model.py); a test fails when the board has changed since.

## Where the bodies come from

| Part | Body |
|---|---|
| Most parts | KiCad 10.0.5's own library (CC-BY-SA 4.0; its [exception](https://www.kicad.org/libraries/license/) leaves files made from a design free) |
| M8 camera sockets, fiber parts, 24 V choke, motor controllers (Tic T500), the isolated supplies' transformers, fuse, the MCU, both converters and the MCU's coil | Drawn here as plain blocks and cylinders with the main sizes from the makers' drawings. No maker's own 3D file is used |
| The MCU's 0402 capacitors; the switches in HVSSOP-8 | KiCad's nearest body, the same outline |

## What is missing

- The case, the lamp driver and its compartment, the eye lamp's limit board, the hand switch, the lamps' M12 sockets and every cable.
- Test pads, solder bridges and screw holes have no body. Parts not fitted are left out: the fifth fiber's place is empty.
- Copper tracks: there are none yet.
