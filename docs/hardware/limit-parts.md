# The limit board's parts

The eye lamp's second current limit (**welfare item 2**). What each part is, why it was chosen, and what was read about it. The drawing is made by `hardware/gen/gen_limit.py`.
**Nothing is ordered, and no board is made yet.** Links only: no maker's sheet or model is copied into this repository.

**How to read it.** Figures are from the linked sheet, read 2026-12-27. **Stock and price** are DigiKey's for one piece, read 2026-12-27 and 28. "No number" means DigiKey's answer gave a price and no stock figure; read it again.
Before an order all of them are read again. COMPUTED, SIMULATED and ESTIMATE as in `parts.md`.

## The lamp's current

| Part | Does what | Read | Stock, price |
|---|---|---|---|
| **IXTP15N50L2** (Littelfuse/IXYS, sheet DS100054B; read from a dealer's copy, the maker's page did not answer) | Holds the current: 16.6 W at most in a fault. Its tab is the driver's plus, so it stands insulated on the case's wall | made for linear use, SOA to 75 °C guaranteed; 0.48 Ω at 10 V; opens fully at 2.5 to 4.5 V plus drive; 0.42 K/W inside; lead order gate, drain, source | 1,004; $12.84 |
| **Vishay Beyschlag MBA02040C1003FCT00**, 100 kΩ ([sheet](https://www.vishay.com/docs/28766/mbxsma.pdf)) | Soldered by hand across the transistor's gate and source legs: shuts it if the gate's joint to the board opens | 3.6 × 1.6 mm at most, wires 0.5 mm; lacquer bears 75 V all the time | 5,631; $0.23 (2026-12-28) |
| **TI INA299A1IDBVR** ([SBOSAK1A](https://www.ti.com/lit/ds/symlink/ina299.pdf)), two | Read 0.075 Ω each: one for the limiter, one for the main board | gain 20; its output is promised only down to 80 mV, so both stand on 0.2 V | 4,963; $2.42 |
| **TI OPA192IDBVR** ([SBOS620E](https://www.ti.com/lit/ds/symlink/opa192.pdf)) | The control amplifier | 4.5 to 36 V, 10 MHz, output and inputs to both rails, 25 µV | 17,906; $4.60 |
| **TI REF3425TIDBVR** ([SBAS804G](https://www.ti.com/lit/pdf/SBAS804)) | 2.5 V for every threshold | 0.05 %, 6 ppm/K at most; wants 0.1 to 10 µF | 4,645; $4.32 |
| **TI INA301A1IDGKR** ([SBOS713A](https://www.ti.com/lit/ds/symlink/ina301.pdf)) | "Over the limit": its own amplifier and threshold | gain 20; 80 µA through one resistor set the threshold | 2,717; $4.15 |
| **TI TLV9062IDR** ([SBOS839N](https://www.ti.com/lit/ds/symlink/tlv9062.pdf)) | Two followers: the 0.2 V, and the threshold for the main board | 1.8 to 5.5 V, rail to rail | no number; $1.40 |
| **Vishay WSL2512R0750FEA**, two | 0.075 Ω, 1 %, 1 W, four-wire by layout | 0.13 W at 1.3 A | 3,157; $1.30 |
| **Panasonic EEH-ZA1V470P**, two | Damper: 47 µF, 35 V, 60 mΩ. Not a ceramic, so voltage takes nothing | 6.3 × 5.8 mm, 105 °C (dealers' pages; the maker's sheet did not answer) | 20,560; $1.66 |
| **Vishay CRCW25122R20FKEGHP** ([sheet](https://www.vishay.com/docs/20043/crcwhpe3.pdf)), two | Damper: 2.2 Ω, 2512, pulse-proof | see "Pulses" below | 4,419; $1.05 |
| **onsemi BC817-40LT1G** ([sheet](https://www.onsemi.com/pdf/datasheet/bc817-16lt1-d.pdf)) | Takes the gate down in the first microseconds of a short | 45 V, 0.5 A | 686,379; $0.19 |

## The check of the LED, the heat latch, the supplies

| Part | Does what | Read | Stock, price |
|---|---|---|---|
| **TI TLV1704AIPWR** and **TLV1702AIDGKR** ([SBOS589D](https://www.ti.com/lit/ds/symlink/tlv1704.pdf)) | Six comparators with open outputs | 2.2 to 36 V, inputs to both rails, 2.5 mV at most | 20,630; $3.38, and no number; $2.36 |
| **TI SN74LVC1G74DCUR** ([SCES794G](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)), two | The LED's latch and the heat latch, one chip each | asynchronous clear wins over the clock | no number; $0.63 |
| **TI SN74LVC1G11DBVR** ([SCES487J](https://www.ti.com/lit/ds/symlink/sn74lvc1g11.pdf)), **SN74LVC2G17DBVR** ([SCES381O](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf)), **SN74LVC1G17DBVR** ([SCES351Y](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)) | And; Schmitt inputs for the slow edges | 3.3 V | 117,262; $0.36, and 217,374; $0.28; the last not read (another maker's part came back) |
| **AO3400A** ([sheet](https://www.aosmd.com/pdfs/datasheet/AO3400A.pdf)), eight; **AO3401A** ([sheet](https://www.aosmd.com/pdfs/datasheet/AO3401A.pdf)), three | Small switches; two AO3401A in a row in the driver's 15 V, one for the LED's latch, one for the heat latch | ±12 V at the gate, so the gates get half of the 15 V | 767; $0.52, and 438,600; $0.52. Other makers sell an "AO3400A" too: order Alpha & Omega's |
| **onsemi BAT54LT1G** ([sheet](https://www.onsemi.com/pdf/datasheet/bat54lt1-d.pdf)), four | Empty the two delay capacitors; keep the INA301's two inputs above −0.3 V | 30 V | **126**; $0.14. Enough for one board, thin for more; NSVBAT54LT1G, the same maker's automotive number: 89,219; $0.31 |
| **Nexperia PMEG6030EP**, four | Ahead of the regulators and of the driver's 15 V; at the LED's plug and the driver's: a shorted cable can't pull a chip under 0 V, nor empty the driver through two small transistors | 60 V, 3 A | 116,675; $0.76 |
| **Vishay CRCW25123R30FKEGHP** ([sheet](https://www.vishay.com/docs/20043/crcwhpe3.pdf)) | 3.3 Ω before that thyristor: keeps the first pulse at 2.0 to 2.8 A, and 4.7 A with 24 V instead of 15 (SIMULATED) | pulse-proof, 1.5 W | 1,167; $0.95 |
| **Diodes Inc. 1N4148W-7-F** ([sheet](https://www.diodes.com/assets/Datasheets/ds30086.pdf)) | From the lamp transistor's gate to that thyristor: whatever fires it shuts the lamp too, through no chip | 100 V, 4 ns, 0.715 V at 1 mA | no number; $0.18 |
| **Littelfuse MCR08BT1G** ([sheet](https://www.farnell.com/datasheets/2240158.pdf), rev. 7, p. 1 and 2) | A rail that runs away (a broken divider, a shorted regulator) fires it: it shorts this board's own supply, and all goes dark | 200 V, 0.8 A, 8 A for half a cycle; gate 0.2 mA and 0.8 V at most; holds down to 5 mA at most | 1,779; $1.38 |
| **onsemi MMSZ5242BT1G** (12 V) and **MMSZ5231BT1G** (5.1 V) ([sheet](https://www.onsemi.com/pdf/datasheet/mmsz5221bt1-d.pdf)) | Watch the 10.5 V and the 3.3 V for that thyristor | 11.4 to 12.6 V and 4.85 to 5.36 V, both at 20 mA | 166,526; $0.17, and 120,610; $0.21 |
| **TI TMP302CDRLR** ([SBOS488E](https://www.ti.com/lit/ds/symlink/tmp302.pdf)) | Heat switch beside the transistor's lead, 90 °C, + 5 and + 10 by two resistors | 1.4 to 3.6 V, open output | 3,994; $0.49 |
| **Vishay PTCSL03T091DT1E** ([sheet](https://www.vishay.com/docs/29160/ptcsl03.pdf)) | Second heat sensor, 90 °C, glued to the lamp transistor's own tab **by hand, not by the assembler** | at most 550 Ω at 85 °C, at least 1.33 kΩ at 95 °C and 4 kΩ at 105 °C; 6 s in still air. Its coating is no rated insulation: sleeves on both leads, and the glue insulates. It bears 105 °C at most, so it is replaced after one real trip | 2,048; $1.14 |
| **TDK B59100M1090A070** ([sheet](https://www.tdk-electronics.tdk.com/inf/55/db/PTC/PTC_Motor_protection_M1100.pdf)) | The better one for that place, if it can be had | same curve, same holes; body and wires insulated for 2.5 kV; 3 s | **0 at DigiKey** (its product page, 2026-12-28; 400 expected 2027-08-09); $4.57. Farnell's page did not answer; Octopart shows 276 there, its German page 28 weeks |
| **onsemi BSS138LT1G** ([sheet](https://www.onsemi.com/pdf/datasheet/bss138lt1-d.pdf)) | Turns that sensor's "hot" into a trip of the heat latch | on between 0.85 and 1.5 V; ±20 V at its gate, so it bears the 15 V of a failed driver. **Only onsemi's:** other makers' BSS138 may start at 0.5 V and trip falsely | 697,614; $0.35 |
| **TI TLV803EA29RDBZR** ([SLVSES2J](https://www.ti.com/lit/ds/symlink/tlv803e.pdf)) | 3.3 V missing: trips the heat latch | 2.93 V | 1,744; $0.63 |
| **TI TPS7A4901DGNR** ([SBVS121E](https://www.ti.com/lit/ds/symlink/tps7a49.pdf)), two | 10.5 V and 3.3 V | 36 V, 150 mA; needs 2.2 µF on both sides | 9,453; $3.68 |
| **TDK C3225X7R1H106K250AC**, six | 10 µF, 50 V, X7R, 1210 | see "Two in series" | 10,610; $1.02 |
| **Murata GCM188R71E105KA64D**, **GCM188R71H104KA57D**, **GRM1885C1H102JA01D**, **GRM1885C1H103JA01D** | 1 µF, 100 nF, 1 nF and 10 nF (both C0G) | the loop's capacitor loses nothing with voltage | 200,904; $0.19 / 3,124,452; $0.20 / 2,673,374; $0.10 / no number; $0.13 |
| **TI ESD2CAN24DBZRQ1** | Strikes on the LED's pair, to the case | as on the main board | no number; $1.04 |
| Yageo RC0603FR (1 %), RT0603BRD07 (0.1 %, 25 ppm/K), RC0805FR | Resistors; the seven chosen at sealing are 0805, 0.1 % | | not read |

## Plugs

| Plug | Part | Contacts | Why this one |
|---|---|---|---|
| J1 to the main board, power | Molex 43045-0412 (plug 43025-0400) | 2 × 2 | the same header as its other end |
| J2 to the main board, signals | JST B12B-XH-A (plug XHP-12) | 12 | the same header as its other end |
| J3 driver's 15 V | JST B6B-XH-A | 6, two empty | no other XH plug in the box has 6 |
| J4 driver's LED outputs | JST B7B-XH-A | 7, one empty | no other has 7; three contacts each for 1.3 A |
| J5, the LED's pair | Phoenix 1757268 (plug 1757035) | 4, the third empty | the main board's own part. LED minus on 0 V leads the current past the driver's measurement, so an empty contact parts it from the shield |

A cable in the wrong plug does not fit, and a test counts the contacts.

Stock and price of the plugs, 2026-12-28: 43045-0412 65,396; $1.10 · 43025-0400 164,636; $0.42 · B12B-XH-A 10,825; $0.46 · XHP-12 9,966; $0.21 · B6B-XH-A 19,761; $0.23 · B7B-XH-A 76,843; $0.28 · XHP-6 80,763; $0.10 · XHP-7 57,229; $0.11 · 1757268 23,550; $1.22 · 1757035 12,265; $3.59. Crimps: Molex 43030-0007 914,427; $0.20 · JST SXH-001T-P0.6N 150,000; $0.03.

## The capacitors across the 15 V, one by one

Each is rated 50 V, so either stands the 15 V alone. **I keep two in series** at each regulator's input. A single cracked one would sit behind the main board's polyfuse (MF-NSMF012, holds 0.12 A), which lets
1.8 W pass for ever and more until it trips: enough to scorch the board in one spot (COMPUTED). Two in series cost two parts.

| Place | Needs | Left | What else it does |
|---|---|---|---|
| Input of each regulator, 2 × 10 µF in series, 7.5 V on each | 2.2 µF | 10 µF each less 10 % tolerance, 5 % age and about 5 % for voltage: **4.0 µF as a pair** (COMPUTED) | switching on through the polyfuse and the cable: more resistance than the cable's coil can swing against, so no overshoot (COMPUTED) |
| The driver's 15 V, J1-1 | nothing | **no ceramic here** | when the two transistors open, the current ends over some 10 µs; the driver's own input capacitor takes the cable's energy |
| Damper, driver's plus to 0 V | 24 µF for one of two | 47 µF each, no loss with voltage | holds the surge of a shorted driver. **2.2 Ω in front of each**: a capacitor that shorts draws at most 6 A for a moment; the box's switch ends it after 0.15 s |

**Pulses in the damper's 2.2 Ω:** charging 47 µF to 15 V puts 5 mJ into it within 0.1 ms, 102 W at the first instant (COMPUTED). The sheet's curve for one pulse in 2512 stands far higher (several hundred watts at 0.1 ms, read from the drawing).

## Holding the transistor to the wall, and its sensor

**Why it matters.** The tab must touch the case's wall. If it doesn't, nothing shows until the driver fails to full: then the transistor takes 12 to 17 W and passes 150 °C inside after 10 to 17 s (ESTIMATE, a three-part heat model).

| Thing | Proposal | Read |
|---|---|---|
| **Clip** | Boyd MAX07NG, a spring with its own M3 screw, not a screw through the tab. A spring keeps its pressure when the pad settles; a screw doesn't | [catalog](https://info.boydcorp.com/hubfs/Thermal/Air-Cooling/Boyd-MaxClip-Extrusion-Profiles-Catalog.pdf), page 26: for TO-220, 12 mm wide, 50 N, presses on the plastic 16.5 and 22 mm from its screw. 35,959; $0.31 |
| **Insulating pad** | A plain one **without a hole**, larger than the tab on every side: the sensor sits over the tab's hole. Clip and pad together 1 K/W or less, so that the tab stays at 77 °C at 16.6 W on a wall of 60 °C and the sensor does not trip where the limiter is meant to hold (COMPUTED). The tab is the driver's plus and must not touch the case | proposed: Bergquist SPK10-0.006-00-104, 0.86 K/W on this tab (COMPUTED from its sheet); [limit-mounting.md](limit-mounting.md). Boyd 4880SG is out: a kit for a screw through the tab |
| **Screw of the clip** | M3 with a spring washer, 0.5 Nm | ESTIMATE for M3 in aluminum; the maker names none. If a screw through the tab is used after all: 1.13 Nm at most (the transistor's sheet, p. 1), an insulating sleeve and a cone spring washer, and the sensor then no longer fits on the tab |
| **Sensor and glue** | Glued to the tab's bare metal, over its empty hole, with MG Chemicals 9460TC-3ML, no film between. About 3.2 mm are free between tab and clip (ESTIMATE); the TDK is 3.0 mm at most, the Vishay 2.4, and the glue comes on top: **try the fit first**. 2 mm at least between the clip and the tab's free end | [glue's sheet](https://www.mgchemicals.com/downloads/tds/tds-9460TC.pdf): epoxy, stays hard up to 106 °C (glass transition), 7.4 × 10¹⁶ Ω·cm, 0.8 W/(m·K), −65 to 150 °C. It does not harden at room temperature: 2 h at 80 °C, transistor and sensor together, before they go on the board. 1,101; $19.62. (8329TCM of the same maker softens from 46 °C on) |

**If a wire of the sensor touches the tab.** Neither the sensor's coating nor the glue is a rated insulation, and the tab is the driver's plus. So the circuit takes care of it: the signal wire on the tab reads "hot", the 0 V wire shorts the driver's
output; both are dark, with a sound driver and with a failed one (simulated by `limit_runs.py cases`). A film of polyimide between would insulate, but it makes the sensor some 4 s slower, and then it comes too late (ESTIMATE).

**Check after gluing (the steps are in [limit-mounting.md](limit-mounting.md)):** more than 1 MΩ from the tab to either wire (less only means that the lamp won't light); 20 to 120 Ω across the sensor when cold; the tab warmed to over 105 °C on the bench turns the lamp dark and it stays dark when cold again; one wire
lifted: dark. Then the bench test with the clip loose.

**The yearly look needs the clip and the sensor within reach.** Either the cover leaves them free, or the seal is broken, renewed and noted.

## Not chosen yet

- **The cover of the whole board, and its seal.** Seven resistors are chosen at sealing, but R110, R113, R114, the test point THR and the holes BRIDGE A and B also set the limit or defeat it.
