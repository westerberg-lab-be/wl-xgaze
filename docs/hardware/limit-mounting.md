# Mounting the limit board: the lamp's transistor, its sensor and the wall

**Welfare item 2. Proposed, not tried on parts.** The case isn't drawn yet, so this page fixes only what it must offer here: the wall, one threaded hole and the four screws of the board.

![Side view: wall, pad, transistor, sensor and clip](pictures/limit-fit.svg)

**Why it matters.** The transistor takes up to 16.6 W in a fault (one fault, 15 V supply; about 22 W if the supply also stands at 24 V, ESTIMATE). Loose from the wall it passes 150 °C inside after 7 to 17 s (ESTIMATE, a three-part heat model). Nothing shows a loose
clip before that; the glued sensor is what makes it dark in time, and that is **not yet proven on a bench**.

## Three parts the assembler doesn't fit

| Part | Why by hand |
|---|---|
| **Q101**, the transistor | It is glued to its sensor and hardened first, and its legs are soldered only when the clip already holds it on the wall. So nothing pulls it off the wall later |
| **TH1**, the heat sensor | Glued to Q101's tab |
| **R129**, 100 kΩ, MBA02040C1003FCT00 | Soldered to Q101's own gate and source legs, above the board. If the gate's joint to the board opens, it takes the gate to the source, so the transistor shuts. On the board it would sit on the wrong side of that joint |

Without the sensor the lamp stays dark (simulated), and without the transistor too (no path for the current). **Without the resistor it works as if all were well:** only step 2 finds that, so it goes into the record.

## What to use

| Thing | Which | From the maker's sheet, and what follows |
|---|---|---|
| **Clip** | Boyd MAX07NG | [Catalog](https://info.boydcorp.com/hubfs/Thermal/Air-Cooling/Boyd-MaxClip-Extrusion-Profiles-Catalog.pdf), p. 26: for TO-220, 12 mm wide, 50 N, presses 16.5 and 22 mm from its screw. A spring keeps its pressure when the pad settles |
| **Pad, proposed** | Bergquist SPK10-0.006-00-104, 25.4 × 19.05 mm, no hole | [Sheet](https://datasheets.tdx.henkel.com/BERGQUIST-SIL-PAD-TSP-K1300-en_GL.pdf): polyimide inside, 0.15 mm, 6,000 V AC at least, to 180 °C, 0.2 °C·in²/W. On the tab's 10 × 15 mm that is **0.86 K/W** (COMPUTED; the sheet doesn't give the pressure). DigiKey, 2026-12-28: 27,258; $0.70 |
| **Screw** | M3 with a spring washer, 0.5 Nm | ESTIMATE for M3 in aluminum; the clip's maker names none |
| **Glue** | MG Chemicals 9460TC-3ML | Hard up to 106 °C; hardens 2 h at 80 °C ([limit-parts.md](limit-parts.md)) |
| **Sleeves** | On both wires of the sensor, over their whole length, and over the resistor on the legs | Any that bears 125 °C; not chosen |

The gray SP400 pads of the same maker are out: 1.13 °C·in²/W, about 5 K/W here.

## What the case must offer

- A flat, bare metal wall along the board's rear edge, at least 26 mm wide (left to right) and 34 mm high over the board, around the transistor.
- One M3 thread in it, **27 mm over the board's upper face**, straight above the transistor's middle (36.5 mm from the board's left edge, seen from above with the plugs in front).
- Nothing of the case nearer than 4 mm to the tab except through the pad.
- The wall takes 16.6 W and should stay under 60 °C while it does.

## Steps

1. **The resistor on the legs, on the loose transistor.** Bend the leads of the 100 kΩ resistor to 5 mm. Put it across the front of the legs (the side of the plastic body), about 2 mm under the body, and solder one lead to leg 1 (gate), the other to leg 3 (source). A shrink sleeve covers body and leads right up to the two joints, so nothing touches leg 2 between them. Cut the leads short, ends pointing down, away from the clip.
2. Measure on the legs: about 100 kΩ from leg 1 to leg 3 and **more than 1 MΩ from leg 2 to leg 1**. Between legs 2 and 3 the transistor's own diode conducts one way; the other way more than 1 MΩ, with legs 1 and 3 held together.
3. Glue the sensor to the bare metal of the tab, over its hole, wires to the side; sleeves on both. No film between. Harden it.
4. Measure: more than 1 MΩ from the tab to each wire; 20 to 120 Ω across the sensor when cold.
5. Screw the bare board to the case. Put Q101's legs through their holes and lay the pad between tab and wall; it must stand out on every side.
6. Set the clip on the plastic body and tighten its screw. Look: at least 2 mm from the clip to the tab, the clip's foot clear of the resistor on the legs (about 1 mm as drawn), and the clip doesn't touch the sensor.
7. Measure: more than 1 MΩ from the tab to the case.
8. **Now** solder Q101's three legs, then the sensor's two wires.
9. **Is Q101 really soldered?** No supply, all plugs off. Look at each joint from both sides, then measure from **the leg itself, above the board**, to its test point ([map](../../model/eye-lamp-limit-test-points.png)); under 1 Ω each:

   | Leg, from the left, plugs in front | Test point | If this joint is open |
   |---|---|---|
   | 1, gate | GATE | dark, by the resistor on the legs (SIMULATED). **If that is missing or loose too, the gate floats: the lamp may be lit with no limit** |
   | 2, middle, drain (also the tab) | BRIDGE A | dark; and the heat switch on the board no longer feels the transistor |
   | 3, source | BRIDGE B | dark |

   Then more than 1 MΩ from GATE to BRIDGE A and to the case.
10. First light into a meter or a dark box, **no animal in the booth**: the self-test must read as [limit-board.md](limit-board.md) says for this seal. That proves gate, limiter and measurement together. Without that reading the lamp isn't used.
11. Bench, before any animal: warm the tab to over 105 °C. The lamp goes dark, and stays dark when it is cold again. With one sensor wire lifted: dark. With the clip loose and the driver at full: dark before the transistor is harmed. **Then replace the Vishay sensor**, whose sheet allows 105 °C at most, and do steps 3, 4 and 9 again.

**Every year:** look at the clip, pad and sensor, and repeat the warm test. Clip and sensor must be within reach for that, or the seal is broken, renewed and noted.
