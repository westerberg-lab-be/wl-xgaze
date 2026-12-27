# The eye box's parts

What each part is, why it was chosen, and what was read about it. The drawing is made by `hardware/gen/gen_box.py`; each circuit's sums stand at the top of its sheet's module.
**Nothing is ordered, and no board is made yet.** Links only: no maker's data sheet or model is copied into this repository.

**How to read it.** Every figure is from the linked page, **read 2026-12-27**, unless a line says otherwise. COMPUTED is our arithmetic, SIMULATED is ngspice; neither is a measurement. UNVERIFIED was not found on the
maker's page. Stock is DigiKey's on 2026-12-27; "not read" means that the figure was not shown. The lab prefers parts from DigiKey, with a maker's simulation model, and from its own list of standard parts; the last column says which of the three is missed (**D**, **M**, **L**).

## 1. The 24 V input (sheet `power`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **NorComp 859-LP5-103R004**, M12 L-coded socket, male, on the case ([drawing](https://content.norcomp.net/rohspdfs/Circulars/M12/859-LP5-103R001.pdf)) | The one power input. 1, 4 plus; 2, 3 minus; FE to nothing | 63 V, 16 A; hole 15.4 mm with flats 13.5 mm apart | 50 | |
| **Phoenix 1803303** (MC 1,5/5-G-3,81) and **1803293** (4 poles) | The input's wires and the hand switch's to the board | 8 A, 160 V a pole, UNVERIFIED | not read | M |
| **Littelfuse 0453005.MR** ([453 series](https://www.littelfuse.com/assetdocs/littelfuse-fuse-452-454-datasheet)) | Last resort for a short before the electronic fuse | 5 A, 125 V. A brick of 100 W limits itself first, so it may never blow | not read | M |
| **Vishay SMCJ28CA-E3/57T** ([sheet](https://www.vishay.com/docs/88394/smcj.pdf)) | Surge clamp, both ways, at the socket | stands 28 V; conducts from 31.1 to 34.4 V; 45.4 V at 33 A | 2,449 | |
| **Würth 744273501** ([rev. 005.000](https://www.we-online.com/components/products/datasheet/744273501.pdf)) | Common-mode choke against what the brick's cable brings | 5 A, 80 V, 500 Ω at 100 MHz, 5.5 mΩ; its leakage of 570 nH filters too | 6,268 | |
| **TI TPS26631RGER** ([SLVSE94G](https://www.ti.com/lit/ds/symlink/tps2663.pdf)) | Electronic fuse: on between two voltages, current limit, tries again by itself | 4.5 to 60 V; thresholds 1.176 to 1.224 V; limit 18/R(kΩ) A, ±7 %; opens 8.5 to 14 µs after a high voltage | 1,258 | M: TI gives its model on request only ([its forum](https://e2e.ti.com/)) |
| **TI CSD19537Q3** ([sheet](https://www.ti.com/lit/ds/symlink/csd19537q3.pdf)) and **onsemi BSS138** ([sheet](https://www.onsemi.com/pdf/datasheet/bss138-d.pdf)) | Outer transistor and its driver: block a reversed supply | 100 V, 12 mΩ | not read | |
| **Panasonic EEU-FR1H471**, 470 µF, 50 V | Holds the 24 V, takes the energy of a switched load | ripple current and life UNVERIFIED | not read | M |

**What it does.** COMPUTED from the dividers (0.1 % resistors, Yageo RT) and the chip's limits over temperature: on at 21.2 to 22.0 V, off again at 19.6 to 20.7 V; off above 27.2 to 28.3 V, back at 25.2 to 26.6 V. SIMULATED (`hardware/spice/box_input.py`, our own model of the chip):

| At the socket | Behind the input |
|---|---|
| 0 to 21 V, and the lab's 5, 12 and 19 V supplies | nothing |
| 24 V ±5 % | on, after a soft start of about 23 ms |
| slowly up to 30 V | 28.0 V at most, then off |
| 0 to −24 V, plug reversed | nothing; 0.24 mA flow through the dividers |
| **a failed brick:** 24 V jumps to 45 V, in 10 µs to 100 ms | **28.0 V at most, above 25 V for 15 ms at most**, then off. Before the fuse the clamp holds 44 to 48 V; the chip stands 60 |

So what reaches a camera's or lamp's 24 V contact is **28.3 V at most, for as long as the fault lasts** (COMPUTED: the highest threshold), and no more for a moment, since 470 µF take the surge that comes in within the 14 µs. A brick made for medical use guards its own output too; how, is read when it is chosen.
A supply that is above the threshold only by a little, 27 V say, is passed on. **UNVERIFIED: what the behavior camera stands above 24 V.** Basler's page names 24 V and no highest value.

**A ceramic that turns into a soft short** (the lab's rule of 2026-12-27). Behind the electronic fuse it can draw the limit less what the box takes: 1.5 to 4 A, so **36 to 100 W before the fuse opens** (COMPUTED). No fuse prevents that. So:
all ceramics across 24 V have soft ends (section 9); before the fuse there are only two, in series; across a camera's output there is none, since 0.6 to 0.8 A could leave 14 W in it; none stands within 5 mm of a screw, an edge or a socket (Task 26's test); and the current in the 24 V is measured
(27.9 µA/A into 12.1 kΩ: 0.34 V per ampere), so the program can warn of a current that nothing explains.

**The hand switch** (sheet `power`; welfare items 2 and 4). It carries the supply of all lamps and motors itself: at most 1.0 A for the eye lamp's 15 V, 0.8 A for the behavior lamps, about 2 A for three motors, so **5 A at 28 V DC or more**. Two poles: one for the power, one that tells the program. The type is **not final**: NKK's S6A family, on-on, two poles, 20 A at 30 V DC (from a dealer's text, UNVERIFIED), or the same with a cover.
- A welded contact: the second pole says "off" while 24 V are still there (`V24_LM_SENSE`). The program sees both, reports a fault, and lights and moves nothing. The two poles share a lever, so a broken lever is not seen.
- A broken wire to the second pole reads "off", so everything stays dark. The same wire shorted to 0 V reads "on", but the voltage tells the truth.
- It adds a way off and replaces none. The motors' slide holds by its screw without power (**UNVERIFIED** until the slide's test).

## 2. The board's own supplies (sheet `power`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI LMR36015SFBRNXR**, two ([SNVSBV9](https://www.ti.com/lit/ds/symlink/lmr36015s.pdf)) | 24 V to 5 V; 24 V to 15 V for the eye lamp's driver | 60 V in, 1.5 A, 1 MHz at every load, spread | 10,358 | L |
| **Bourns SRP5030T-100M**, **SRP5030T-2R2M** ([sheet](https://www.bourns.com/docs/product-datasheets/srp5030t.pdf)), **SRP6060FA-220M** ([sheet](https://www.bourns.com/docs/product-datasheets/srp6060fa.pdf)) | Their coils and their input filters: shielded types | 10 µH, 2.2 µH, 22 µH | not read | M |
| **TI LP5907MFX-3.3/NOPB** ([sheet](https://www.ti.com/lit/ds/symlink/lp5907.pdf)) | 5 V to 3.3 V, linear | 250 mA, 6.5 µV rms, 82 dB at 1 kHz | 205,790 | |

**Noise: what was chosen and why.** The box stands beside the animal and probes that listen from 0.1 Hz to 10 kHz.
- **1 MHz, and at every load.** Ordinary converters fall into bursts at light load, and those lie in the probes' range. The "F" types don't. The "S" types also spread the frequency, so no single tone stands out. Each has its own 2.2 µH filter toward the 24 V.
- **Linear where it counts and costs little:** 3.3 V (0.25 W lost), and the 5 V of each eye camera's isolated side. 15 V stays switched: linear from 24 V would lose 9 W a full ampere in a closed box.
- **The isolated converters** for the exposures run at 363 to 517 kHz, spread by the chip.
- The behavior cameras' own converters and the network cables are not under our control. **Nothing here is measured.** The test with a spare probe at the rig stays (Task 32).

## 3. The MCU and the reset (sheets `mcu`, `reset`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **Raspberry Pi RP2354B**, SC1512-A4 ([data sheet](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf)) | Everything the box decides | 48 GPIO, confirmed; GPIO40 to 47 are the ADC's; 2 MB flash inside | 12 cut from tape; reel SC1512(13)-A4 2,340 | M |
| **Abracon ABM8-272-T3**, **AOTA-B201610S3R3-101-T** | Raspberry Pi's own crystal and coil | as in its hardware guide | not read | M |
| **TI TLV803EA29RDBZR**, **TLV803EA43DBZR** ([SBVS157](https://www.ti.com/lit/ds/symlink/tlv803e.pdf)) | Watch 3.3 V (2.93 V) and 5 V (4.38 V, UNVERIFIED for the 43) | open drain, 200 ms. **The two have different pins:** R is 1 RESET, 2 GND | 1,744; 6,480 | |
| **TI TLV7041DBVR** ([sheet](https://www.ti.com/lit/ds/symlink/tlv7041.pdf)) | The held break's comparator; the loop's window | open drain | 4,019 | |
| **TI SN74LVC1G14DBVR**, **SN74LVC2G17DBVR**, **SN74LVC1G08DBVR**, **SN74LVC2G14DBVR** | Gates of the reset, each way off its own | | not read | |
| **Diodes 1N4148W-7-F**, **onsemi BAT54SLT1G** | Quick discharge; the supervisors' pull on RUN; clamps | | not read | |
| **JST SM03B-SRSS-TB**, **SM02B-SRSS-TB**; **C&K KMR211NG LFS** | Debug plug, reset by the debugger, start button | | not read | M |

**The held break** (COMPUTED): a line lit without a pause resets after 107 ms, 79 to 122 ms over capacitor (−24/+10 %), resistors and threshold; the PC holds it for 500. A stream of zero bytes settles at 0.8 V, half of the threshold of 1.65.
**Pins:** `hardware/box/pinmap.toml`. 46 of 48 are used, and 24 slow flags come in through three **TI SN74HC165PWR** shift registers.

## 4. The fibers (sheet `fibers`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **Broadcom HFBR-2412TZ**, two ([AV02-0176EN](https://docs.broadcom.com/doc/AV02-0176EN)) | Control and barcode in | open collector, low while lit; 4.75 to 5.25 V | not read | M |
| **Broadcom HFBR-1414TZ**, two, a third position empty | Control out; the left exposure to wl-sync | 60 mA; about 75 mA at 43 Ω, UNVERIFIED against the fiber's length | 2,990 | M |
| **AOS AO3400A** | Switches a transmitter | | not read | M: none published |
| **TI SN74LVC1G86DBVR** | The barcode's polarity, one jumper | | not read | |

## 5. The behavior cameras (sheet `cameras`)

**24 V, three voltages compared.** Basler's page for the [a2A2464-115g5mBAS](https://docs.baslerweb.com/a2a2464-115g5mbas) names 24 V DC and 5.2 W at most. Made on the board, 12 V for eight cameras would need a third converter of 42 W beside the receivers, for nothing. So the cameras get the box's 24 V.
The camera is **not in series production yet**: every figure of it may change, and the page gives neither a highest voltage nor the current when it starts.

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI TPS1H200AQDGNRQ1**, eight ([SLVSEE0E](https://www.ti.com/lit/ds/symlink/tps1h200a-q1.pdf)) | Each camera's switch, current limit and flag | 4 to 40 V; 0.8 V × 2500 / R; set to 0.70 A ±15 %; 40 ms on, 1 s off in a short | 42,867 | |
| **Vishay SMAJ26A-E3/61**, **SMAJ5.0A-E3/61**, **SMAJ6.0A-E3/61** ([sheet](https://www.vishay.com/docs/88390/smaj50a.pdf)) | Clamps at the supply and the lines | | not read | |
| **TI SN74LVC8T245PWR**, two ([sheet](https://www.ti.com/lit/ds/symlink/sn74lvc8t245.pdf)) | 3.3 V to 5 V, four triggers and four barcodes each | 32 mA a line, 100 mA a package | not read | |
| **Bourns MF-NSMF005/60X-2** ([sheet](https://www.bourns.com/docs/product-datasheets/mfnsmf.pdf)) | Resettable fuse in every line that leaves | holds 0.05 A, trips at 0.15 A, 60 V, 2.8 to 20 Ω | 1,390 | M |
| **TI ESD2CAN24DBZRQ1** ([sheet](https://www.ti.com/lit/ds/symlink/esd2can24-q1.pdf)) | Static clamp to the case, at every plug | 24 V, 3 pF: with 150 Ω that is 0.5 ns, so no edge is changed (COMPUTED) | not read | |
| **Amphenol LTW M8AS-06PFFR-SF8001**, eight ([DigiKey](https://www.digikey.com/en/products/detail/amphenol-ltw/M8AS-06PFFR-SF8001/7618862)) | The camera's socket: female, so no pin is live | 30 V, 1.5 A; panel hole 10.1 mm with a flat at 9.1; panel 2.0 to 4.5 mm; board 1.6 mm at most | 220 | M |

- 0.70 A for 40 ms fills about 1,100 µF, and 5.2 W need 0.22 A. If a camera takes more when it starts, one resistor changes.
- **The flag also falls when under 5 to 20 mA are drawn**, so an empty socket reads as a fault. The firmware asks only for the sockets named as in use.
- **A supply stays on while the MCU restarts**; nothing but its own fuse takes it away.
- **The hole numbers of the M8 socket are derived**, since the drawing doesn't number them (`hardware/gen/box_lib.py`). The first one is rung out before it is soldered.

**Could the box tell a wrong camera?** No, not cheaply: the switch sees only "nothing there" and "short", and a wrong camera looks like a right one until the 24 V have reached it.

### The camera leads

No ready-made lead with the right plugs at both ends was found; each is made from Basler's open-ended one or from **Amphenol LTW M8AS-06BMMM-SL7D01** (20 in stock).

| Contact | 1 | 2 | 3 | 4 | 5 | 6 | Shell |
|---|---|---|---|---|---|---|---|
| Carries | 24 V | trigger, Line 1 | trigger's return | barcode, Line 2 | nothing | 0 V | **shield joined at the box, open at the camera** |

**Label both ends: "EYE BOX, 24 V, behavior camera only".** Kiosks and their cameras stand elsewhere.

> **Only the behavior camera's own model on this lead. The kiosk's camera (a2A2464-77umBAS) has the same plug and may be destroyed: 24 V on pin 1.**

**A behavior camera's lead in an eye camera:** the barcode's output then meets the eye camera's Line 2, an open collector to the camera's ground. It can take 44 mA at most from us (COMPUTED: 5.25 V through 120 Ω), under the 50 mA that Basler allows. Nothing is harmed, but the MCU sees no exposures of that eye, and the eye is refused as usual.
**A line shorted** to 0 V gives 35 to 44 mA, which the driver stands. **Shorted to 24 V:** the clamp holds about 7 V behind the fuse, which trips within milliseconds (UNVERIFIED how fast at 0.8 to 1 A).

### Is anything else joined to their ground?

The cameras take their 0 V from this box, and the network cable's shield may join their case to the switch. Basler's pages don't say. **Until measured, take it as joined.** Isolating the eight triggers and barcodes alone changes nothing, because the supply's 0 V still joins them. It would take
eight isolated converters of 6 to 10 W, about 25 × 25 mm each, some 6 W of heat and eight more noise sources, plus four isolators. **Cheaper, if a hum shows:** a network cable without a shield, or a plastic-shelled plug at one end.

## 6. The eye cameras (sheet `eyes`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI SN74LVC2T45DCUR** ([sheet](https://www.ti.com/lit/ds/symlink/sn74lvc2t45.pdf)) | Both triggers from one part | 32 mA; 15 mA at 2.2 V through 150 Ω. How far apart the two leave: UNVERIFIED, Task 29 measures it | not read | |
| **TI ISO7720DWR**, two ([SLLSEP3](https://www.ti.com/lit/ds/symlink/iso7720.pdf)) | Exposure in; the second channel tells that the isolated supply is lost | output high without input supply | 1,674 | |
| **TI SN6505BDBVR**, two ([sheet](https://www.ti.com/lit/ds/symlink/sn6505b.pdf)) | Drives the isolated supply | 363 to 517 kHz, spread | **0**; 3,000 expected 28 December | **D for now** |
| **Würth 760390014**, two ([rev. 009.002](https://www.we-online.com/components/products/datasheet/760390014.pdf)) | Its transformer | 1:1.3, 2500 V AC test, 12.5 pF | 38,756 | |
| **onsemi MBR0520LT1G**; **TI LP2985-50DBVR** ([sheet](https://www.ti.com/lit/ds/symlink/lp2985.pdf)) | Rectifier and quiet 5 V | 16 V in at most | not read | |

Basler's [boA1936-400cm](https://docs.baslerweb.com/boa1936-400cm): Line 1 is isolated and wants more than 2.2 V and 5 mA; Line 2 is an open collector, 24 V and 50 mA at most. The 1.2 kΩ pull-up takes 4.1 mA. **Exposing is low at the camera**, so a cut wire, a camera without power and a lost isolated supply all read "not exposing", and the last one is told apart.
**The drawing is for this camera; nothing is ordered with it.**

## 7. The camera plate (sheet `plate`)

| | Signals | Motors (Task 23) |
|---|---|---|
| On the box, female, board-mounted | **NorComp 181-026-213R561** ([drawing](https://content.norcomp.net/rohspdfs/Connectors/18Y/181/181-YYY-213RYY1.pdf)) | **NorComp 182-025-213R561** ([drawing](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/927/182-YYY-213RYY1.pdf)) |
| Contacts | 26 in three rows | 25 in two rows |
| Rated | 3 A, 250 V AC | 5 A; working voltage not given, tested at 1,000 V AC |
| Stock | 194, $8.62 | 3,235, $4.40 |
| Ready-made lead, male to male | Amphenol CS-DSDHD26MM0-005, 99, $37.41 | Amphenol CS-DSDMDB25MM-005, 101, $20.30 |
| May the drawing be copied? | no, only with NorComp's written permission | the same |

**Which contact is what:** `hardware/gen/box_plate.py`. **Each plug is coded:** 10 kΩ in the plate's plug between two contacts. Two comparators, not a program, pass 1.40 to 1.90 V only (COMPUTED with 1 % parts: 10 kΩ gives 1.65). No plug, a broken wire or a missing resistor gives 3.3 V; a short or a foreign cable that grounds the contact 0 V.
**What happens when a lead is pulled:** signals, with the lamp lit: the loop falls with it, and the lamp must be switched on again by a person, so nothing flashes at plugging in (Task 23). Motors, while recording: nothing, they have no power then.
UNVERIFIED for both leads (the maker's site did not answer): wiring one to one, wire gauge, and what the shield joins. The leads are rung out before use.

## 8. Behavior lamps: the plug

**Tensility 54-00354**, M12, 5 contacts, B-coded, female ([drawing](https://tensility.s3.us-west-2.amazonaws.com/uploads/pdffiles/54-00354.pdf)), 975 in stock. 1 = 24 V, 2 = trigger, 3 = 0 V, 4 = empty, 5 = joined to 0 V in the box and open in the lead. That no other lab lead fits it is tried by hand on the first parts.

> **Only the lab's own lamps here.** A Basler light plugged in instead has no second current limit, and then the PI's release of these lamps no longer holds.

## 9. Small parts

| Part | Where |
|---|---|
| **Soft ends, the only ceramics across 24 V:** TDK CGA5L3X7R1H475K160AE (4.7 µF, 1206, about 34,391 in stock), CGA4J3X7R1H105K125AE (1 µF, 0805), CGA3E2X7R1H104K080AE (100 nF, 0603); 50 V, X7R | input and converters |
| Murata GCM188R71H104KA57D, GRM155R71C104KA88D (100 nF); GCM188R71H473KA55D (47 nF); GCM188R71E474KA64D (470 nF); GCM188R71E105KA64D (1 µF); GRM21BZ71C106KE15L (10 µF); GCM32ER71A226KE12L, GRM32ER71E226KE15L (22 µF, 10 and 25 V); ZRB15XR61A475ME01D (4.7 µF); GCM1885C1H220JA16D, GRM1555C1H150JA01D (22, 15 pF) | everywhere else |
| Yageo RC0603FR, RC0402FR, RC2010FK, 1 %; RT0603BRD, 0.1 %, where a threshold hangs on them | |

## 10. Power and heat (COMPUTED; no part of it measured)

| Rail | Recording | At most |
|---|---|---|
| 24 V, eight behavior cameras at 5.2 W | 41.6 W (five: 26.0) | 8 × 0.8 A for 40 ms |
| 5 V and 3.3 V: MCU, fibers, lines, isolated supplies | 2.5 W | 5 W |
| 15 V, eye lamp's driver | 4.6 W | 22 W, the converter's 1.5 A |
| 24 V, two behavior lamps | about 13 W | 18.2 W at 0.38 A each |
| Motors, never while recording | 0 | set to 0.5 A a phase, one at a time: about 6 W with its controller |
| **Together** | **about 62 W** | **67 W while recording; about 70 W while setting up** |

**A 100 W brick (4.17 A) is enough**, with 30 W to spare. The box's own limit, 4.2 to 4.8 A, lies above it, so an overloaded brick gives way first and everything restarts, cameras too.
**Heat inside:** about 8 to 10 W (converters 1.5, board 2.5, lamp driver up to 4.6, the rest small). A case of 440 × 150 × 60 mm has 0.2 m²; at 8 W/m²K that is **about 6 °C above the booth**. No fan.
**UNVERIFIED:** what the LEDD1B takes from its 15 V. Its own brick is rated 2.66 A and our converter gives 1.5; its true draw is measured first.

## 11. The case's long side (COMPUTED)

Eight camera sockets at 18 mm, 144; two lamps, 44; signals, 45; motors, 60; power, 25; five fibers at 14, 70; hand switch, 28: **416 mm**, within the 44 cm the PI agreed to.

## 12. Task 23: what is known already

| Part | For |
|---|---|
| TI TPS26600 ([SLVSDG2](https://www.ti.com/lit/ds/symlink/tps2660.pdf)); PWPR 0 in stock until March, RHFR 2,905 expected 29 December | each behavior lamp's current limit: 0.38 A as a placeholder, holds and does not trip |
| a switch of another type ahead of it | second way off |
| Pololu Tic T500, three ([page](https://www.pololu.com/product/3134)) | motor controllers. Its serial input is sure to read a high from 4 V only |

## 13. UNVERIFIED, all in one place

1. The behavior camera above 24 V, its starting current, and what its case joins. It is not in series production.
2. The M8 socket's hole numbers, and how far its pins stand behind the panel (7.9 mm, scaled from the drawing).
3. The hand switch's exact number and rating.
4. The LEDD1B's draw from 15 V, also when it is switched on.
5. The two ready-made plate leads: wiring, gauge, shield.
6. Whether the M12 socket's shell joins the cable's shield to a bare panel, and whether FE touches it (Task 29 measures both).
7. That the brick's 0 V floats, and how high its output goes when it fails.
8. How fast the resettable fuse trips; how evenly the two eye triggers leave.
9. Stock marked "not read", and four numbers taken from memory until DigiKey is asked again: CGA4J3X7R1H105K125AE, CGA3E2X7R1H104K080AE, EEU-FR1H471, GRM32ER71E226KE15L.
