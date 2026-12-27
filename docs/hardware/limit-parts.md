# The limit board's parts

The eye lamp's second current limit (**welfare item 2**). What each part is, why it was chosen, and what was read about it. The drawing is made by `hardware/gen/gen_limit.py`.
**Nothing is ordered, and no board is made yet.** Links only: no maker's sheet or model is copied into this repository.

**How to read it.** Figures are from the linked sheet, read 2026-12-27. **Stock and price** are DigiKey's for one piece, read 2026-12-27; "not read" means exactly that (DigiKey's price service refused every query that evening).
Before an order all of them are read again. COMPUTED, SIMULATED and ESTIMATE as in `parts.md`.

## The lamp's current

| Part | Does what | Read | Stock, price |
|---|---|---|---|
| **IXTP15N50L2** (Littelfuse/IXYS, sheet DS100054B; read from a dealer's copy, the maker's page did not answer) | Holds the current: 16.6 W at most in a fault. Its tab is the driver's plus, so it stands insulated on the case's wall | made for linear use, SOA to 75 °C guaranteed; 0.48 Ω at 10 V; opens fully at 2.5 to 4.5 V plus drive; 0.42 K/W inside; lead order gate, drain, source | 1,004; $12.84 |
| **TI INA299A1IDBVR** ([SBOSAK1A](https://www.ti.com/lit/ds/symlink/ina299.pdf)), two | Read 0.075 Ω each: one for the limiter, one for the main board | gain 20; its output is promised only down to 80 mV, so both stand on 0.2 V | 4,963; $2.42 |
| **TI OPA192IDBVR** ([SBOS620E](https://www.ti.com/lit/ds/symlink/opa192.pdf)) | The control amplifier | 4.5 to 36 V, 10 MHz, output and inputs to both rails, 25 µV | 17,906; $4.60 |
| **TI REF3425TIDBVR** ([SBAS804G](https://www.ti.com/lit/pdf/SBAS804)) | 2.5 V for every threshold | 0.05 %, 6 ppm/K at most; wants 0.1 to 10 µF | 4,645; $4.58 |
| **TI INA301A1IDGKR** ([SBOS713A](https://www.ti.com/lit/ds/symlink/ina301.pdf)) | "Over the limit": its own amplifier and threshold | gain 20; 80 µA through one resistor set the threshold | 2,717; $4.15 |
| **TI TLV9062IDR** ([SBOS839N](https://www.ti.com/lit/ds/symlink/tlv9062.pdf)) | Two followers: the 0.2 V, and the threshold for the main board | 1.8 to 5.5 V, rail to rail | as in the box's list |
| **Vishay WSL2512R0750FEA**, two | 0.075 Ω, 1 %, 1 W, four-wire by layout | 0.13 W at 1.3 A | 3,157; $1.30 |
| **Panasonic EEH-ZA1V470P**, two | Damper: 47 µF, 35 V, 60 mΩ. Not a ceramic, so voltage takes nothing | 6.3 × 5.8 mm, 105 °C (dealers' pages; the maker's sheet did not answer) | 20,560; $1.66 |
| **Vishay CRCW25122R20FKEGHP** ([sheet](https://www.vishay.com/docs/20043/crcwhpe3.pdf)), two | Damper: 2.2 Ω, 2512, pulse-proof | see "Pulses" below | not read |
| **onsemi BC817-40LT1G** ([sheet](https://www.onsemi.com/pdf/datasheet/bc817-16lt1-d.pdf)) | Takes the gate down in the first microseconds of a short | 45 V, 0.5 A | not read |

## The check of the LED, the heat latch, the supplies

| Part | Does what | Read | Stock, price |
|---|---|---|---|
| **TI TLV1704AIPWR** and **TLV1702AIDGKR** ([SBOS589D](https://www.ti.com/lit/ds/symlink/tlv1704.pdf)) | Six comparators with open outputs | 2.2 to 36 V, inputs to both rails, 2.5 mV at most | not read |
| **TI SN74LVC1G74DCUR** ([SCES794G](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)), two | The LED's latch and the heat latch, one chip each | asynchronous clear wins over the clock | not read |
| **TI SN74LVC1G11DBVR** ([SCES487J](https://www.ti.com/lit/ds/symlink/sn74lvc1g11.pdf)), **SN74LVC2G17DBVR** ([SCES381O](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf)), **SN74LVC1G17DBVR** ([SCES351Y](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)) | And; Schmitt inputs for the slow edges | 3.3 V | not read |
| **AO3400A** ([sheet](https://www.aosmd.com/pdfs/datasheet/AO3400A.pdf)), seven; **AO3401A** ([sheet](https://www.aosmd.com/pdfs/datasheet/AO3401A.pdf)), three | Small switches; two AO3401A in a row in the driver's 15 V, one for the LED's latch, one for the heat latch | ±12 V at the gate, so the gates get half of the 15 V | AO3401A 438,600 |
| **onsemi BAT54LT1G** ([sheet](https://www.onsemi.com/pdf/datasheet/bat54lt1-d.pdf)), four | Empty the two delay capacitors; keep the INA301's two inputs above −0.3 V | 30 V | not read |
| **Nexperia PMEG6030EP**, four | Ahead of the regulators and of the driver's 15 V; at the LED's plug and the driver's: a shorted cable can't pull a chip under 0 V, nor empty the driver through two small transistors | 60 V, 3 A | as in the box's list |
| **Vishay CRCW25121R00FKEGHP** (number UNVERIFIED) | 1 Ω before that thyristor: it empties 5 µF through it, once | pulse-proof | not read |
| **Littelfuse MCR08BT1G** ([sheet](https://www.farnell.com/datasheets/2240158.pdf), rev. 7, p. 1 and 2) | A rail that runs away (a broken divider, a shorted regulator) fires it: it shorts this board's own supply, and all goes dark | 200 V, 0.8 A, 8 A for half a cycle; gate 0.2 mA and 0.8 V at most; holds down to 5 mA at most | not read |
| **onsemi MMSZ5242BT1G** (12 V) and **MMSZ5231BT1G** (5.1 V) ([sheet](https://www.onsemi.com/pdf/datasheet/mmsz5221bt1-d.pdf)) | Watch the 10.5 V and the 3.3 V for that thyristor | 11.4 to 12.6 V and 4.85 to 5.36 V, both at 20 mA | not read |
| **TI TMP302CDRLR** ([SBOS488E](https://www.ti.com/lit/ds/symlink/tmp302.pdf)) | Heat switch beside the transistor's lead, 90 °C, + 5 and + 10 by two resistors | 1.4 to 3.6 V, open output | 3,994; $0.49 |
| **TI TLV803EA29RDBZR** ([SLVSES2J](https://www.ti.com/lit/ds/symlink/tlv803e.pdf)) | 3.3 V missing: trips the heat latch | 2.93 V | as in the box's list |
| **TI TPS7A4901DGNR** ([SBVS121E](https://www.ti.com/lit/ds/symlink/tps7a49.pdf)), two | 10.5 V and 3.3 V | 36 V, 150 mA; needs 2.2 µF on both sides | 9,453; $3.68 |
| **TDK C3225X7R1H106K250AC**, six | 10 µF, 50 V, X7R, 1210 | see "Two in series" | 10,610; $1.02 |
| **Murata GCM188R71E105KA64D**, **GCM188R71H104KA57D**, **GRM1885C1H102JA01D**, **GRM1885C1H103JA01D** | 1 µF, 100 nF, 1 nF and 10 nF (both C0G) | the loop's capacitor loses nothing with voltage | 1 µF 200,904; $0.19; the others not read |
| **TI ESD2CAN24DBZRQ1** | Strikes on the LED's pair, to the case | as on the main board | as in the box's list |
| Yageo RC0603FR (1 %), RT0603BRD07 (0.1 %, 25 ppm/K), RC0805FR | Resistors; the seven chosen at sealing are 0805, 0.1 % | | not read |

## Plugs

| Plug | Part | Contacts | Why this one |
|---|---|---|---|
| J1 to the main board, power | Molex 43045-0412 (plug 43025-0400) | 2 × 2 | the same header as its other end |
| J2 to the main board, signals | JST B12B-XH-A (plug XHP-12) | 12 | the same header as its other end |
| J3 driver's 15 V | JST B6B-XH-A | 6, two empty | no other XH plug in the box has 6 |
| J4 driver's LED outputs | JST B7B-XH-A | 7, one empty | no other has 7; three contacts each for 1.3 A |
| J5, the LED's pair | Phoenix 1757255 (plug 1757022; both numbers UNVERIFIED) | 3 | the main board's own part for the lamp's pair |

A cable in the wrong plug does not fit, and a test counts the contacts.

## The capacitors across the 15 V, one by one

Each is rated 50 V, so either stands the 15 V alone. **I keep two in series** at each regulator's input. A single cracked one would sit behind the main board's polyfuse (MF-NSMF012, holds 0.12 A), which lets
1.8 W pass for ever and more until it trips: enough to scorch the board in one spot (COMPUTED). Two in series cost two parts.

| Place | Needs | Left | What else it does |
|---|---|---|---|
| Input of each regulator, 2 × 10 µF in series, 7.5 V on each | 2.2 µF | 10 µF each less 10 % tolerance, 5 % age and about 5 % for voltage: **4.0 µF as a pair** (COMPUTED) | switching on through the polyfuse and the cable: more resistance than the cable's coil can swing against, so no overshoot (COMPUTED) |
| The driver's 15 V, J1-1 | nothing | **no ceramic here** | when the two transistors open, the current ends over some 10 µs; the driver's own input capacitor takes the cable's energy |
| Damper, driver's plus to 0 V | 24 µF for one of two | 47 µF each, no loss with voltage | holds the surge of a shorted driver. **2.2 Ω in front of each**: a capacitor that shorts draws at most 6 A for a moment; the box's switch ends it after 0.15 s |

**Pulses in the damper's 2.2 Ω:** charging 47 µF to 15 V puts 5 mJ into it within 0.1 ms, 102 W at the first instant (COMPUTED). The sheet's curve for one pulse in 2512 stands far higher (several hundred watts at 0.1 ms, read from the drawing).

## Not chosen yet

- The insulating pad, the sleeve and the clamp or screw between the transistor and the case's wall (needs 2.5 kV-class material for comfort, under 1 K/W; the 15 V need nothing of that kind).
- The cover over the chosen resistors, and its seal.
