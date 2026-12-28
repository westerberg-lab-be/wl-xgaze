# The eye lamp's second current limit: the limit board

> **Welfare item 2. Drawn, not built, not measured. Nothing is ordered.** Nothing of it goes to `main`, and no animal sees its light, before the lab head has seen it as drawn and later as built.

**Unfinished page: a figure written as `@NAME@` waits for the last simulations on the final circuit, and the pictures for the routed board.**

A small board of its own, 130 × 46 mm, between the bought LED driver (Thorlabs LEDD1B) and the eye lamp's LED (M850LP1). The main board and the driver decide how bright the lamp is. **This board only holds it back, with no program in it.**

![The limit board from above, with names](../../model/eye-lamp-limit-top.png)

## What it does

| | |
|---|---|
| **Holds the lamp's current** | If the driver or anything ahead of it asks for too much, the current stays at a limit that is set with resistors and sealed. The lamp stays lit, at 70.0 to 71.4 W/m² by calculation; the highest level asked for is 65 |
| **Checks the LED before each lighting** | For about 0.3 s, 11 mA flow through the LED. Is its voltage that of the LED that was measured and sealed? If not, or if no LED is there, the driver gets no supply |
| **Goes dark and stays dark** | when the lamp's transistor gets too hot (two sensors), when a supply on the board fails, when the LED's plug is pulled. Light then needs the supply off and on, or a CLEAR, and a person's confirmation at the console |
| **Tells the main board** | measured current, the limit's own threshold, and four answers: LED right, holding, too hot, more than expected |

If the board itself loses its supply, or almost any part of it breaks open, the lamp is dark.

## What gets through when something breaks

Light at the brightest place an eye can be, taking **65 W/m² per ampere** (ASSUMED until the bench has measured this LED behind its lens). SIMULATED with our own models of the parts unless marked. Commit of the drawing and models: `@COMMIT@`.

| What breaks | Light then | For how long | Who notices |
|---|---|---|---|
| Nothing | up to 65 | | |
| **Driver fails to full** | first a peak of @SPIKE@ A for about @SPIKEUS@ µs, then **70.6** | until a person ends it | "holding" |
| **The LED's minus wire touches 0 V** (goes round the driver's own control) | peak @KPEAK@ A, over 71.4 for @KMS@ ms, then **70.6** | lasting | "holding" |
| The LED's plus wire touches 0 V | dark | | current missing |
| **The lamp's transistor shorts, driver sound** | peak @QPEAK@ A for @QMS@ ms, then the level asked for | the limiter is gone from now on | **only the self-test before the next lighting** |
| A regulator on the board shorts through | dark within @RAILMS@ ms, no peak over 71.4 | stays dark | current missing |
| Too hot | dark; up to 82 for about 0.2 ms while it switches (reviewer's figure) | stays dark | "too hot" |
| **15 V touches the LED's plus wire** (goes round the limiter) | about 90 | 0.15 s, until the box's own switch opens; from J1's contact 4 up to 123 for 21 ms, then about 49 (reviewer's figures) | current missing, supply fault |
| 24 V of a behavior lamp touches the LED's plus wire | too bright | **lasting**; only the hand switch or that lamp's switch ends it | current missing |

The last two pass by any limiter that sits ahead of the wire. Against them: 1 mm between those nets on this board (a rule that KiCad checks), and in the case a sleeve on the lamp's pair, away from the 15 V and 24 V wires.

**Two faults at once, the first one unnoticed.** One sound driver or one sound limiter is enough; if both are gone, the third line is the main board's switch.

| First, unnoticed | Then | Light |
|---|---|---|
| Transistor shorted | driver fails to full | **a first peak of @TWOPEAK@ A (about @TWOW@ W/m²), settled within @SETTLEUS@ µs, then @TWOLOW@ to @TWOHIGH@ W/m² for 0.15 s,** until the box's switch opens; @DOSE@ J/m² above the level |
| Transistor shorted | driver holds a wrong, higher current of 1.2 A | **78 without end, and only a warning** ("more than expected"). Under 1.2 A the switch never opens |
| Transistor loose from the wall | driver fails to full | held at the limit until the glued sensor trips (88 to 102 °C); how soon is an ESTIMATE |

So the self-test before every lighting is part of the protection, and not a convenience.

Every single part broken, one by one: [limit-faults.md](limit-faults.md).

## How a fault shows

| Seen | Meaning |
|---|---|
| LED_OK low | No LED, another LED, its plug was pulled, or a self-test found it wrong |
| HOLD_N low | The limiter is holding: something ahead asks for more. Low also without supply |
| HOT_N low | Too hot was latched. A CLEAR from the main board ends it, and the supply off and on as well |
| OVER_N low | More current than this seal expects |
| I_LED | About 0.2 V + 1.5 V per ampere. No current reads 0.2 V, not 0, so the program takes the zero off |
| V_LIM | The threshold: 1.83 V (1.81 at the main board's input) at a seal of 1.088 A. A wrong resistor or reference shows here |

**Q101's gate leg comes loose (an open joint): dark.** A 100 kΩ resistor soldered to the transistor's own gate and source legs (R129) takes the gate to the source (SIMULATED, with a sound driver and a shorted one). It changes nothing in normal use: the held current is the same, and the self-test's readings move by 0.1 mV.

- **Joint and resistor both open:** the gate floats, so the light lies anywhere between dark and what the driver gives, with no limit. The worst of it is the row "Q101 short 2-3" in the fault table. The self-test finds that only if the gate happens to float at a wrong place. A missing resistor alone shows nowhere, so mounting measures it.
- **The resistor touches the middle leg:** the limiter no longer controls the test's current. Held reads 181 mV instead of 55 at most, so the self-test refuses the lamp (SIMULATED at 1.088 A).

A plug pulled off J2 or a cut wire reads as the fault, never as "all well". **One exception:** if the 3.3 V of this board shorts to a neighbor in the plug, an answer may say "well" that isn't; so the program believes I_LED, not the answers.

## The self-test, before every lighting

The program judges **differences**, so the controller's leakage and the board's own offset drop out. LED_OK must be high first, so that only the LED's 1 mA flows. A failed test means dark, and a person.

1. FULL low, level 0. Read I_LED: the **zero**. Outside 155 to 224 mV: refuse the lamp.
2. **Ask the driver for 10 W/m² for 6 ms.** A sound limiter holds the LED near 0.02 A, about 1.5 W/m². Read the last 3 ms, less the zero: **held**.
3. Level 0, and **wait 250 ms with FULL still low.** The driver, held back, has charged its side to about 13 V. FULL let go too early sends that through the LED, for a moment up to the limit.
4. FULL high. Ask for the same 10 W/m² for 6 ms again, less the zero: **through**. This proves that the measurement itself is alive; a dead one would else read as a well-held limit.
5. Level 0, FULL still high. After 20 ms read once more, less the zero: **off**, at most 15 mV. This finds a driver that gives light at level 0.

| Sealed at | Held: at most | Through: at least | Light at level 0 that step 5 may miss: up to |
|---|---|---|---|
| 0.511 A | 35 mV | 67 mV | 4.9 W/m² |
| 0.653 A | 40 mV | 91 mV | 4.2 W/m² |
| 0.87 A | 47 mV | 126 mV | 3.5 W/m² |
| **1.088 A** | **55 mV** | **162 mV** | 3.1 W/m² |
| 1.305 A | 63 mV | 198 mV | 2.9 W/m² |

**The program uses both lines as they stand, not one between them.** Held above its line refuses the lamp; through below its line refuses it; so a value between the two refuses it in either step. The row belongs to the seal and is written into its record; for another seal `limit_runs.py selftest` gives the figures.

COMPUTED over 5 to 60 °C: every part at its sheet's worst, all errors the same way, the driver 10 % under what it was told, the controller's input at its sheet's worst (100 kΩ, 1 µA, 9 effective bits; step and nonlinearity count in full on each reading, 12.9 mV on a difference). The sequence is SIMULATED: sound, transistor shorted, measurement dead, driver stuck.

- **Lowest seal that can be tested:** 0.31 A (5 mV between the lines). Asked for 5 W/m² instead it would be 0.82 A, and at 1.088 A the lines would stand at 55 and 73 mV.
- **A driver stuck with light at level 0** isn't found by the zero: the limiter holds it at 0.02 A, only about 32 mV more, and that lies within the zero's own range. Step 2 can't see it either, since nothing changes. If it no longer obeys at all, step 4 finds it when it gives too little and step 5 when it gives enough. If it obeys but adds light, step 5 finds it above the last column. **Letting FULL go in step 4 then flashes:** about 1 ms at the limit, 0.09 J/m² (SIMULATED, stuck at 5 W/m²); after that the stuck level itself stays until step 5 ends it. The limit holds throughout.
- What the lab head should know: a sound lamp gives about 1.5 W/m² for 6 ms and then **10 W/m² for 6 ms**, also when a lower level was chosen. A dead limiter gives 10 W/m² twice.

## Setting and sealing (no animal in the booth)

![Map of the test points](../../model/eye-lamp-limit-test-points.png)

**The meter decides, not a data sheet.** The bench page for the first reading comes first.

1. **Compare the label and number of the LED** with the bench page's record for this very LED. Sealing with a wrong LED teaches the check the wrong one.
2. LED cold, no driver supply: read twice TP HALF. It must fit the bench page's value at 10 mA to about 20 mV; if not, stop. Lower limit = that less 125 mV; upper = that plus 150 mV. Fit the four resistors R209 to R212.
3. **The driver alone:** wire between the test points BRIDGE A and BRIDGE B, driver's screw fully down, then up slowly until the meter shows 65 less its own error, LED cold, in the first second. Lacquer the screw. **Take the wire off.**
4. **The limiter alone:** bench supply limited to 1.5 A in place of the driver. Choose R111 and R112 so that the light holds at 70.7 or less, LED cold. Choose R126 for that current.
5. **Together:** at 65 the limiter must not hold. The self-test passes with the row for this seal. Read the light at the nearest and the farthest place of the eyes.
6. Write down LED's number, current, V_LIM, the self-test's zero, held and through, its row of the table, and the date. **Close and seal the cover of the whole board,** not one screw of it.

| Resistor | Formula | At 1.088 A, LED of 2.55 V |
|---|---|---|
| R111 + R112 (limit) | 23.008 kΩ ÷ (1.5 × A) − 11 kΩ | 3.10 kΩ |
| R126 (more than expected) | beside 26.1 kΩ, so that together they give 1.05 × 1.5 × A ÷ 80 µA | 119 kΩ |
| R209 + R210 (lower limit) | 10 kΩ × (V ÷ 2) ÷ (2.5 − V ÷ 2) | 9.42 kΩ |
| R211 + R212 (upper limit) | 10 kΩ × (2.5 − V ÷ 2) ÷ (V ÷ 2) | 8.52 kΩ |

An empty place among them leaves the lamp dark.

## Every year, and after any change of LED, lens, driver or board

| Check | Why |
|---|---|
| Steps 3 to 5 with the meter | A limiter up to about 15 % off passes the self-test |
| **205 Ω, 1 W in place of the LED: LED_OK stays low.** Then no plug: low. Then the LED: high | A dead comparator is hidden otherwise |
| **Warm the transistor's tab until it goes dark (88 to 102 °C)** and stays dark when cold | A dead sensor reads "cold" for good |
| Look at clip, pad and sensor; 0.5 Nm on the clip's screw | Nothing else shows a loose transistor |
| **The thyristor that darkens the board when a regulator fails.** Only J1 plugged, contact 4 at 15 V from a bench supply limited to 0.5 A. Touch 1 kΩ from TP +3V3 to the end of R306 that isn't 0 V: the supply must collapse under 2 V and stay there until it is switched off. Then, without supply, a meter's diode test across D303 and across D304: 0.5 to 0.9 V one way | It is needed only when a regulator has failed, so nothing else shows that it is dead. Never raise the rails themselves to test it: that harms the chips |

## Connections

| J1, power (Molex 43045-0412) | | J2, signals (JST XH, 12) | |
|---|---|---|---|
| 1 | 15 V, switched | 1 | CLEAR (from the main board) |
| 2, 3 | 0 V | 3 | FULL (from the main board) |
| 4 | 15 V, latched | 5 | I_LED |
| | | 7 | V_LIM |
| **J3, driver's 15 V (XH, 6)** | 1, 2 plus; 5, 6 minus | 9 | OVER_N |
| **J4, driver's LED side (XH, 7)** | 1 to 3 plus; 5 to 7 minus | 10 | HOLD_N |
| **J5, the lamp (Phoenix, 4)** | 1 plus; 2 minus; 4 shield to the case | 11, 12 | LED_OK, HOT_N |
| | | 2, 4, 6, 8 | 0 V |

A test compares J1 and J2 with the main board's drawing, contact by contact.

## Size, screws, heat

- 130 × 46 mm. Four M3 screws, 4.5 mm from each corner's edges; the one by the lamp's plug joins the shield to the case, the other three touch nothing.
- **The rear edge stands at a bare metal wall of the case,** which takes up to 16.6 W from the insulated transistor. One M3 thread in that wall, 27 mm over the board. Highest part: the clip's end, about 31 mm over the board. All of it: [limit-mounting.md](limit-mounting.md).
- 16.6 W = 15 V supply, driver shorted through, sealed at 1.305 A; 12 to 14 W at 1.088 A.

## What is known, and how

| Known by | What |
|---|---|
| **Read** from the makers' sheets | every part's limits ([limit-parts.md](limit-parts.md)) |
| **Calculated** | limit's drift: at most 0.64 % over ±35 °C from sealing; self-test's limits; thresholds of both sensors |
| **Simulated**, our own models | everything in the tables above; the LED driver is our guess, since Thorlabs publishes no circuit |
| **Checked by an independent review's own model**, written apart from ours | the limiter as a control loop, its peaks, the sensor's circuit |
| **Not proven at all** | any real part; the light per ampere; the LED's voltage, and so whether the check can tell it from an M940L3; what a peak of microseconds means for an eye; how fast the glued sensor is; the clip's fit; whether the driver ties the LED's minus to 0 V |

## Ordering, when the lab head says so

Nothing is ordered. The files are in [`hardware/limit/fab/`](../../hardware/limit/fab), made from the committed board by `hardware/gen/gen_limit_fab.py`, which refuses a board with an error or an open connection.

| At PCBWay | Choose |
|---|---|
| Boards | 5, of which 1 assembled; 130 × 46 mm, **4 layers**, 1.6 mm, FR-4 |
| Copper | 1 oz outside, 0.5 oz inside or more; the lamp's ways were judged for that (ESTIMATE) |
| Smallest track, gap, hole | 0.15 mm, 0.15 mm, 0.2 mm |
| Files | `limit-gerber.zip`, `limit-bom-pcbway.csv`, `limit-cpl-pcbway.csv` |
| Substitutes | **none**: the parts' own limits are part of the protection |
| Left out by the assembler | `limit-by-hand.csv`: Q101, its sensor TH1, the resistor R129 on its legs, and the seven resistors chosen at sealing. The lab buys these |

Ask to be shown any part they can't get, before they build.

## Complete, and not

@COMPLETE@
