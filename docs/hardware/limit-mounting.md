# Mounting the limit board: the lamp's transistor, its sensor and the wall

**Welfare item 2. Proposed, not tried on parts.** The case isn't drawn yet, so this page fixes only what it must offer here: the wall, one threaded hole and the four screws of the board.

![Side view: wall, pad, transistor, sensor and clip](pictures/limit-fit.svg)

**Why it matters.** The transistor takes up to 16.6 W in a fault (one fault, 15 V supply; about 22 W if the supply also stands at 24 V, ESTIMATE). Loose from the wall it passes 150 °C inside after 7 to 17 s (ESTIMATE, a three-part heat model). Nothing shows a loose
clip before that; the glued sensor is what makes it dark in time, and that is **not yet proven on a bench**.

## Two parts the assembler doesn't fit

| Part | Why by hand |
|---|---|
| **Q101**, the transistor | It is glued to its sensor and hardened first, and its legs are soldered only when the clip already holds it on the wall. So nothing pulls it off the wall later |
| **TH1**, the heat sensor | Glued to Q101's tab |

Without either of them the lamp stays dark (sensor missing: simulated; transistor missing: no path for the current).

## What to use

| Thing | Which | From the maker's sheet, and what follows |
|---|---|---|
| **Clip** | Boyd MAX07NG | [Catalog](https://info.boydcorp.com/hubfs/Thermal/Air-Cooling/Boyd-MaxClip-Extrusion-Profiles-Catalog.pdf), p. 26: for TO-220, 12 mm wide, 50 N, presses 16.5 and 22 mm from its screw. A spring keeps its pressure when the pad settles |
| **Pad, proposed** | Bergquist SPK10-0.006-00-104, 25.4 × 19.05 mm, no hole | [Sheet](https://datasheets.tdx.henkel.com/BERGQUIST-SIL-PAD-TSP-K1300-en_GL.pdf): polyimide inside, 0.15 mm, 6,000 V AC at least, to 180 °C, 0.2 °C·in²/W. On the tab's 10 × 15 mm that is **0.86 K/W** (COMPUTED; the sheet doesn't give the pressure). DigiKey, 2026-12-28: 27,258; $0.70 |
| **Screw** | M3 with a spring washer, 0.5 Nm | ESTIMATE for M3 in aluminum; the clip's maker names none |
| **Glue** | MG Chemicals 9460TC-3ML | Hard up to 106 °C; hardens 2 h at 80 °C ([limit-parts.md](limit-parts.md)) |
| **Sleeves** | On both wires of the sensor, over their whole length | Any that bears 125 °C; not chosen |

The gray SP400 pads of the same maker are out: 1.13 °C·in²/W, about 5 K/W here.

## What the case must offer

- A flat, bare metal wall along the board's rear edge, at least 26 mm wide (left to right) and 34 mm high over the board, around the transistor.
- One M3 thread in it, **27 mm over the board's upper face**, straight above the transistor's middle (36.5 mm from the board's left edge, seen from above with the plugs in front).
- Nothing of the case nearer than 4 mm to the tab except through the pad.
- The wall takes 16.6 W and should stay under 60 °C while it does.

## Steps

1. Glue the sensor to the bare metal of the tab, over its hole, wires to the side; sleeves on both. No film between. Harden it.
2. Measure: more than 1 MΩ from the tab to each wire; 20 to 120 Ω across the sensor when cold.
3. Screw the bare board to the case. Put Q101's legs through their holes and lay the pad between tab and wall; it must stand out on every side.
4. Set the clip on the plastic body and tighten its screw. Look: at least 2 mm from the clip to the tab, and the clip doesn't touch the sensor.
5. Measure: more than 1 MΩ from the tab to the case.
6. **Now** solder Q101's three legs, then the sensor's two wires.
7. **Is Q101 really soldered?** No supply, all plugs off. Look at each joint from both sides, then measure from **the leg itself, above the board**, to its test point ([map](../../model/eye-lamp-limit-test-points.png)); under 1 Ω each:

   | Leg, from the left, plugs in front | Test point | If this joint is open |
   |---|---|---|
   | 1, gate | GATE | **The gate floats: the lamp may be dark, or lit with no limit.** The resistor that holds it at 0 V sits on the board's side of the joint. Only the self-test before each lighting would tell |
   | 2, middle, drain (also the tab) | BRIDGE A | dark; and the heat switch on the board no longer feels the transistor |
   | 3, source | BRIDGE B | dark |

   Then more than 1 MΩ from GATE to BRIDGE A and to the case.
8. First light into a meter or a dark box, **no animal in the booth**: the self-test must read as [limit-board.md](limit-board.md) says for this seal. That proves gate, limiter and measurement together. Without that reading the lamp isn't used.
9. Bench, before any animal: warm the tab to over 105 °C. The lamp goes dark, and stays dark when it is cold again. With one sensor wire lifted: dark. With the clip loose and the driver at full: dark before the transistor is harmed. **Then replace the Vishay sensor**, whose sheet allows 105 °C at most, and do steps 2 and 7 again.

**Every year:** look at the clip, pad and sensor, and repeat the warm test. Clip and sensor must be within reach for that, or the seal is broken, renewed and noted.
