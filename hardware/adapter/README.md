# The eye box's PC adapter

> **Designed, not built.** Nothing has been ordered or measured. The board is routed and passes its checks. An independent review found
> nothing left to change before an order (2026-12-28). The order itself waits for the lab head's yes.

A small box at the tracker PC. **USB-C goes in, one glass fiber goes to the eye box, one comes back.** It lets the PC talk to the eye box
without any wire between them. Without a running PC it sends no light, so it can neither command nor reset the box by accident.

![Top of the board, with its parts named](model/top.png)

![Bottom of the board](model/bottom.png)

**[See it in 3D](model/eye-box-adapter.stl)** (GitHub turns it; one color). [The same in color](model/eye-box-adapter.glb), for any glTF viewer or slides.

## How it connects

| Port | Goes to |
|---|---|
| USB-C, "USB-C 5V TO PC" | the tracker PC, with any USB-C cable that carries data |
| "FIBER OUT TO BOX" (threaded ST) | the eye box's fiber input, 50/125 glass |
| "FIBER IN FROM BOX" (threaded ST) | the eye box's fiber output, 50/125 glass |

Three lights over the USB socket: READY (the PC has set it up), TO BOX and FROM BOX (light in that fiber). Keep the caps on ports without a fiber: they see room light.
On Linux it needs no driver; it shows up as two serial ports, and the first, "Enhanced COM Port", is the one used.

It is 81.6 × 50 mm and slides into a bought aluminum case of 80 × 54 × 23 mm (Hammond 1455C801). The case's end plates still need their holes:
[where they go](../../docs/hardware/adapter-parts.md#7-the-case).

## Is it complete?

The schematic and the board are those of commit `937b76d` (2026-12-28).

| What | State |
|---|---|
| Unconnected wires | 0 |
| KiCad's schematic check | 0 errors, 0 warnings |
| KiCad's board check | 0 errors; 1 warning, planted to show that our rule file is read |
| Board against schematic | the same 82 parts and nets, each reference once |
| Part numbers | all 68 bought parts have the maker's number, none is blank; the other 14 are test pads, only copper |
| 3D bodies | every part has one but the 14 test pads; 3 are simple ones of our own (below) |
| Stock | every part active and in stock at DigiKey, read 2026-12-28 |
| Order files, pictures, 3D model | made from that commit; a test compares the order files |
| Capacitors | soft ends (flexible terminations) all through, the lab's standard since 2026-12-27; but for one of 22 pF, which carries only a signal |
| Simulated | the light's current, switching, unplugging, wrong and reversed supply with their surges, a dead short inside, the current at plug-in, the USB chip's start |
| Measured | nothing: no unit exists |
| Independent review | done, 2026-12-28. First look at `f63717f`: one change before an order (the USB chip's start) and minor points, all made. Second look at the changes, `f63717f` to `4fdfb20`: **the board may be ordered, nothing must change before.** Only text has changed since |

Open points:

- how long the USB chip holds a message back before the PC gets it: its data sheet does not say; the [first unit](../../docs/hardware/adapter-bring-up.md) shows it (step 9);
- the end plates: who makes the holes;
- stock is read again on the day of the order.

[Everything that could not be verified](../../docs/hardware/adapter-parts.md#what-could-not-be-verified).

## Build and test one

1. Order as written in [fab/README.md](fab/README.md): 5 boards, 1 assembled, from PCBWay.
2. **First power-up on a bench supply, not on a PC**: 24 V, then 24 V reversed, then 5 V, all with a limit of 0.1 to 0.3 A. The first two must do no harm.
3. Go through [the bring-up list](../../docs/hardware/adapter-bring-up.md) in its order: no light at any moment of plugging in, starting or sleeping; then bytes round a fiber loop.
4. Drill the plates, slide the board into the **second** slot from the bottom, screw the plates on, tighten the nuts on the fiber ports by hand.

## Change it

Everything here is made by a program; change that, never these files. Needs KiCad 10.0.5, and ngspice for the tests.

```bash
python3 hardware/gen/gen_adapter.py          # schematic and board
python3 hardware/gen/gen_adapter_fab.py      # the order's files
python3 hardware/gen/gen_adapter_model.py    # pictures and 3D model
python3 hardware/gen/adapter_sim.py          # what is analog, simulated
pytest tests/test_adapter_schematic.py tests/test_adapter_board.py tests/test_adapter_fab.py
```

Parts, reasons and arithmetic: [adapter-parts.md](../../docs/hardware/adapter-parts.md). License of the design files: [CERN-OHL-P-2.0](../../LICENSES.md).

**What the 3D model leaves out.** Its parts are KiCad's own bodies, but for three: the two fiber ports and the coil L101 are simple shapes of our own, with the data sheets' outer sizes and heights.
No maker's own 3D file is used. The test pads have no body. The case is not shown. For looking at, not for measuring.
