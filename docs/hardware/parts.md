# The eye box's parts

What each part is, why it was chosen, and what was read about it. The drawing is made by `hardware/gen/gen_box.py`; each circuit's sums stand at the top of its sheet's module.
**Nothing is ordered, and no board is made yet.** Links only: no maker's data sheet or model is copied into this repository.

**How to read it.** Every figure is from the linked page, **read 2026-12-27**, unless a line says otherwise. COMPUTED is our arithmetic, SIMULATED is ngspice; neither is a measurement. UNVERIFIED was not found on the
maker's page. Stock is DigiKey's on 2026-12-27; "not read" means that the figure was not shown. The lab prefers parts from DigiKey, with a maker's simulation model, and from its own list of standard parts; the last column says which of the three is missed (**D**, **M**, **L**).

## 1. The 24 V input (sheet `power`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **NorComp 859-LP5-103R004**, M12 L-coded socket, male, on the case ([drawing](https://content.norcomp.net/rohspdfs/Circulars/M12/859-LP5-103R001.pdf)) | The one power input. 1, 4 plus; 2, 3 minus; FE to nothing | 63 V, 16 A; hole 15.4 mm with flats 13.5 mm apart | 50 | |
| **Phoenix 1803303** (MC 1,5/5-G-3,81) and **1803293** (4 poles) | The input's wires and the hand switch's to the board | 8 A, 160 V a pole, UNVERIFIED | 9,994 and 15,603 (28 Dec) | M |
| **Littelfuse 0453007.MR** ([453 series](https://www.littelfuse.com/assetdocs/littelfuse-fuse-452-454-datasheet)) | Last resort for a short before the electronic fuse | 7 A, 125 V DC, breaks 50 A. The brick limits itself at 7 to 10 A, so it may blow late or never | 626 | M |
| **Bourns 5.0SMDJ24CA**, two in series ([DigiKey](https://www.digikey.ca/en/products/detail/bourns-inc/5-0SMDJ24CA/7671871)) | Surge clamp, both ways, behind the choke | each stands 24 V alone, so one may fail; the pair conducts from 53.4 V, 77.8 V at 129 A (figures from Littelfuse's sheet of the same type; Bourns' own not read) | 29,648 | |
| **TDK ACM12V-701-2PL-TL00** ([sheet of 2023-09-07](https://datasheet.sic-components.com/cmf_automotive_power_acm12v_en.pdf), a dealer's copy; TDK's own site refused us) | Common-mode choke against what the brick's cable brings | 8 A, 80 V, 700 Ω at 100 MHz, 6 mΩ | 13,157 | |
| **TI TPS26631RGER** ([SLVSE94G](https://www.ti.com/lit/ds/symlink/tps2663.pdf)) | Electronic fuse: on between two voltages, current limit, tries again by itself | 4.5 to 60 V; thresholds 1.176 to 1.224 V; limit 18/R(kΩ) A, ±7 %; opens 8.5 to 14 µs after a high voltage | 1,258 | M: TI gives its model on request only ([its forum](https://e2e.ti.com/)) |
| **TI CSD19537Q3** ([sheet](https://www.ti.com/lit/ds/symlink/csd19537q3.pdf)) and **onsemi BSS138** ([sheet](https://www.onsemi.com/pdf/datasheet/bss138-d.pdf)) | Outer transistor and its driver: block a reversed supply | 100 V, 12 mΩ | not read | |
| **Chemi-Con EKYA350ELL102MK20S**, 1000 µF, 35 V, two in series with 22 kΩ across each | Hold the 24 V, take the energy of a switched load: 500 µF together | either stands 24 V alone; 35 mΩ, 1.9 A of ripple, 0.01 CV of leakage ([its series' sheet](https://www.chemi-con.co.jp/products/relatedfiles/capacitor/catalog/KYALL-e.PDF), read 2026-12-27) | 260 | M |
| **Vishay WSL2512R0220FEA** ([sheet](https://www.vishay.com/docs/30100/wsl.pdf), not read) | 22 mΩ between the bulk capacitors and the wires to the hand switch: a pinched wire then can't pull the electronic fuse's output under 0 V (section 14) | 1 W; it takes 0.25 W with everything on. What it bears in a short's 20 µs is UNVERIFIED | 4,769 (28 Dec) | |
| **TI TPS1H200AQDGNRQ1**, two more | A limit of its own ahead of each converter: 0.61 A for 5 V, 1.33 A for 15 V | section 5 | 42,867 | |

**What it does.** COMPUTED from the dividers (0.1 % resistors, Yageo RT) and the chip's limits over temperature: on at 21.2 to 22.0 V, off again at 19.6 to 20.7 V; off above 26.3 to 27.4 V, back at 24.4 to 25.7 V. SIMULATED (`hardware/spice/box_input.py`, our own model of the chip):

| At the socket | Behind the input |
|---|---|
| 0 to 21 V, and the lab's 5, 12 and 19 V supplies | nothing |
| 24 V ±5 % | on, after a soft start of about 23 ms |
| slowly up to 30 V | 27.2 V at most, then off |
| 0 to −24 V, plug reversed | nothing; 0.24 mA flow through the dividers |
| **a failed brick:** 24 V jumps to 45 V, in 10 µs to 100 ms | **27.2 V at most; above 25 V for 12 ms at most if it jumps within 10 ms, 49 ms if it creeps up in 100**, then off. The 45 V stand at the chip, which bears 60 for good and 67 at the very most |
| 24 V plugged in live, leads of 1 to 6 µH, either way round | the chip sees 36 V at most, for microseconds (50 without the damper) |
| the chip opens on a dead short | 49.4 V at the chip, for microseconds, every tolerance at its worst (73.5 without the damper) |

### A camera never gets 30 V

**A demand: never more than 30 V at a behavior camera's plug.** Basler's page: 12 to 24 V, 10.8 V at least, and "a maximum of 30 VDC must not be exceeded". The test `test_a_behavior_camera_never_gets_30_v` adds up everything at its worst, so a later change of parts can't use up the margin (COMPUTED):

| | V |
|---|---|
| The cut-off, highest: chip over temperature, resistors 0.1 % and 25 ppm/K over 60 K, 150 nA into the pin | 27.6 |
| Until the chip has opened: 12.8 A for 14 µs into 500 µF less 20 %, and its 40 mΩ (UNVERIFIED) | +1.0 |
| The chip counts those 14 µs from 20 mV over its threshold | +0.5 |
| **Together** | **29.1** |

- The cut-off was lowered twice for this (442 to 432 to 427 kΩ; the second time because the larger brick needs a higher current limit). A good brick, 24.7 V at most by its sheet, stays 1.5 V under the lowest cut-off. After a cut-off the box may stay dark until the brick is unplugged once; only a failing brick causes one.
- **A camera's supply switched on:** the chip raises it by 0.6 V/µs at most, so the lead swings by about 1 V over it at most, and with a brick at its worst that is still under 30 (COMPUTED). **Another camera unplugged:** its 0.2 A goes into 500 µF; nothing is seen.
- **A camera plugged in or out live:** lead and camera capacitor would swing. Hence **12 Ω in each camera's supply**. SIMULATED (`hardware/spice/hot_plug.py`): 0.05 to 10 µF, of a kind that loses capacitance too, leads of 1 to 10 m, a contact that bounces:

| Highest at the camera | Without resistor | With 12 Ω | With 12 Ω, and the switch never opens |
|---|---|---|---|
| Brick at 25.2 V | 46 V | 22.5 V | 27.1 V up to 5 m, 30.6 V at 10 m |
| Brick failing, just under the cut-off, 27.9 V | 55 V | 24.7 V | 30.3 V at 5 m, 35 V at 10 m |

  TI says that the switch opens "typically" within 1 µs. So the 30 V hold without counting on it up to 5 m at any good brick. **Camera leads: 5 m at most.** The printed rule, "brick off before plugging a camera", stays until the first camera's capacitor is measured.
- **What the 12 Ω cost:** at 24 V a camera of 5.2 W gets 21 V and the box 0.7 W more heat; 3.6 W for five. At the lowest voltage at which the box stays on, 19.5 V, over 10 m of 0.14 mm², it gets 13.8 V; Basler wants 12 (COMPUTED). The switch's least limit then still allows 5.3 W, so only little more. Two resistors share the load, so a fault just under the limit leaves 2.1 W in each of 2 W, warm but not dangerous.
- **The eye cameras** take no supply from this box, so there is nothing to damp there.

### A part that half shorts

A cracked ceramic or a failing clamp or chip can draw a current **under** the limit, and then no fuse opens. So: across 24 V, up to the branches' own limits, every capacitor and clamp is **two in series, each good for the whole 24 V**, the ceramics with soft ends besides; and every branch has a limit of its own. Two tests hold that.
Most heat in one part, COMPUTED for a brick at 24.7 V and every limit at its highest. It lasts until the part fails for good or somebody unplugs the brick; only over its limit does a branch end by itself (lamps and motors after about 32 ms, the driver's 15 V after 150 ms; cameras and converters retry 40 ms in each second).

| Where | Limit, highest | Most heat | What can still do it alone |
|---|---|---|---|
| **(a) Before the electronic fuse** | the brick's: 6.67 A, 7 to 10 A before it gives up | 165 W, up to 247 before it hiccups; the 7 A fuse doesn't open for it | the electronic fuse and its outer transistor, the choke, socket and wires |
| **(b) Right behind it** | 6.42 A, less what the box takes | **155 W in an idle box**, 134 with 1 A taken, 17 with everything on | supply pins of the switches (TPS1H200A), the electronic fuse |
| (c) A behavior camera | 0.60 A | 15 W ahead of the 12 Ω, 10.5 behind | switch, clamp, socket, lead |
| (c) A behavior lamp | 2.2 A, then 0.98 | 54 W between switch and limiter, 24 behind | the limiter; plug, lead, lamp |
| (c) The motors, never while recording | 1.61 A | 40 W | relay's far side, controllers |
| (c) The 15 V converter; the driver's 15 V | 1.53 A of 24 V; 1.39 of 15 | 38 W; 21 | converter; driver, limit board |
| (c) 5 V and 3.3 V | 0.70 A of 24 V | 17 W | converter, MCU |

- (a) can't come down on this board, only with a limit in the brick or a smaller brick: 125 W gives about 129.
- **The price of two clamps in series:** they begin at 53 to 59 V instead of 31. So a damper stands beside them (section 14).
- **The first failure of a pair goes unnoticed.** Nothing measures the point between the two.
- **Placement:** the two ceramics of a pair at right angles to each other, so that one bend is unlikely to crack both (advice of Samsung's engineers in an article at Arrow, "MLCC failsafe strategy", **read only through a search summary**), out of the board's corners, 10 mm from screws, edges and sockets where there is room, never under 5.
- That the closed metal case would hold a flame inside is UNVERIFIED.

**Should the program be able to cut the input?** Drawn, and **its transistor not fitted**: `IN_CUT` (GPIO33) would pull the electronic fuse's shutdown pin low. Without the transistor, and with a dead or starting MCU, the box is on. The reviewer decides.

| For | Against |
|---|---|
| The only thing that could end (b) by itself | It takes the MCU's own supply too: the box starts again, sees the same, cuts again |
| | A false alarm ends a session, and takes the cameras' supply |
| | It can't end (a) at all |

Without it the program only warns of a current that nothing explains. **How small a one can be seen:** the chip's reading is right to 8 % between 0.6 and 2 A (25.66 to 30.14 µA/A; its curve is wider below 0.6 A), times 8.2 kΩ, 0.23 V per ampere. So with 2 A flowing, 0.16 A or 4 W is the error before anything else; with 4.9 A, 0.4 A or 10 W (taken as 8 % there too). The cameras' own current isn't known better than "5.2 W typical". Set once on the bench against a meter and against the same box's usual current, more could be seen; that is UNVERIFIED.

**For the reviewer, first:** (b), 155 W behind the first limit in an idle box, and the few parts that can do it alone; how copper, distance to plastics and cables, and the case are laid out around them; then the pairs' first failure, the cut's transistor, and (a). **Welfare item 2:** the memory chip's 0 V (section 12).

### A supply over 24 V

**The rule stays: any supply up to 24 V.** The input isn't made for a 48 V brick; the lab's 5, 12 and 19 V ones only leave the box dark.

**The hand switch** (sheet `power`; welfare items 2 and 4). It carries the supply of all lamps and motors itself: at most 1.0 A for the eye lamp's 15 V, 2.0 A for the behavior lamps (3.2 if their limit goes to 1.5 A), about 2 A for three motors, so **6 A at 28 V DC or more**. Two poles: one for the power, one that tells the program. The type is **not final**: NKK's S6A family, on-on, two poles, 20 A at 30 V DC (from a dealer's text, UNVERIFIED), or the same with a cover.
- A welded contact: the second pole says "off" while 24 V are still there (`V24_LM_SENSE`). The program sees both, reports a fault, and lights and moves nothing. The two poles share a lever, so a broken lever is not seen.
- A broken wire to the second pole reads "off", so everything stays dark. The same wire shorted to 0 V reads "on", but the voltage tells the truth.
- It adds a way off and replaces none. The motors' slide holds by its screw without power (**UNVERIFIED** until the slide's test).

## 2. The board's own supplies (sheet `power`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI LMR36015SFBRNXR**, two ([SNVSBV9](https://www.ti.com/lit/ds/symlink/lmr36015s.pdf)) | 24 V to 5 V; 24 V to 15 V for the eye lamp's driver | 60 V in, 1.5 A, 1 MHz at every load, spread | 10,358 | L |
| **Bourns SRP5030T-100M**, **SRP5030T-2R2M** ([sheet](https://www.bourns.com/docs/product-datasheets/srp5030t.pdf)), **SRP6060FA-220M** ([sheet](https://www.bourns.com/docs/product-datasheets/srp6060fa.pdf)) | Their coils and their input filters: shielded types | 10 µH, 2.2 µH, 22 µH | not read | M |
| **TI TLV76733DRVT** ([SLVSE84D](https://www.ti.com/lit/ds/symlink/tlv767.pdf)) | 5 V to 3.3 V, linear. It took the LP5907's place on 28 December: that one bears 6 V, this one 18, so the guards keep their supply whatever the 5 V do | 1 A, 60 µV rms (the ADC's step is 800) | 2,175 (28 Dec) | |
| **TI TL431LIBIDBZR** ([SLVSDQ6A](https://www.ti.com/lit/ds/symlink/tl431li.pdf)), two | The watch over 5 V and 15 V: its own reference, 0.5 % | 2.495 V, 17 mV over temperature, opens with up to 1 mA, 18 mA at most | 3,055 (28 Dec) | |
| **onsemi MMBT3906LT1G**, two | Lights the thyristor | 40 V, 0.2 A, UNVERIFIED (its sheet not opened) | 1,400,809 (28 Dec) | |
| **ST TN1215-600B-TR** ([DocID7475](https://www.st.com/resource/en/datasheet/tn1215.pdf)), two | The thyristor that shorts a converter's supply when its rail rises | gate 15 mA at most, holds from 40 mA, 110 A for 10 ms, 200 V/µs | 2,676 (28 Dec) | |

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
**Pins:** `hardware/box/pinmap.toml`. 48 of 48 have a name; GPIO33, the input's cut, is the one that could be given up. 36 slow flags come in through five **TI SN74HC165PWR** shift registers, which have four places left.

## 4. The fibers (sheet `fibers`)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **Broadcom HFBR-2412TZ**, two ([AV02-0176EN](https://docs.broadcom.com/doc/AV02-0176EN)) | Control and barcode in | open collector, low while lit; 4.75 to 5.25 V | not read | M |
| **Broadcom HFBR-1414TZ**, two, a third position empty | Control out; the left exposure to wl-sync | 60 mA; about 75 mA at 43 Ω, UNVERIFIED against the fiber's length | 2,990 | M |
| **AOS AO3400A** | Switches a transmitter | | not read | M: none published |
| **TI SN74LVC1G86DBVR** | The barcode's polarity, one jumper | | not read | |

## 5. The behavior cameras (sheet `cameras`)

**24 V, three voltages compared.** Basler's page for the [a2A2464-115g5mBAS](https://docs.baslerweb.com/a2a2464-115g5mbas) names 12 to 24 V DC, never more than 30, and 5.2 W typical. Made on the board, 12 V for eight cameras would need a third converter of 42 W beside the receivers, for nothing. So the cameras get the box's 24 V.
The camera is **not in series production yet**: every figure of it may change, and the page doesn't give the current when it starts.

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI TPS1H200AQDGNRQ1**, eight ([SLVSEE0E](https://www.ti.com/lit/ds/symlink/tps1h200a-q1.pdf)) | Each camera's switch, current limit and flag | 4 to 40 V; 0.8 V × 2500 / R; set to 0.50 A ±20 %; 40 ms on, 1 s off in a short | 42,867 | |
| **Bourns CRM2512-FX-22R0ELF**, two for each camera, **CRM2512-FX-R510ELF**, one for each behavior lamp, and **CRM2010-FX-R510ELF**, one in the damper ([sheet](https://www.bourns.com/docs/product-datasheets/crm-fx.pdf), not read) | 12 Ω against the swing of a camera plugged in live, 1 of them ahead of its switch (Yageo RC2010); 0.51 Ω in a lamp's output beside 0.43 and the shunt, 0.5 W at 0.98 A | 2 W, 1 W the small one, 1 % | 3,609; 3,621; 12,000 (28 Dec) | |
| **Vishay SMAJ26A-E3/61**, **SMAJ5.0A-E3/61**, **SMAJ6.0A-E3/61**, **SMAJ15A-E3/61** ([sheet](https://www.vishay.com/docs/88390/smaj50a.pdf)) | Clamps at the supply and the lines | | not read | |
| **TI SN74LVC8T245PWR**, two ([sheet](https://www.ti.com/lit/ds/symlink/sn74lvc8t245.pdf)) | 3.3 V to 5 V, four triggers and four barcodes each | 32 mA a line, 100 mA a package | not read | |
| **Bourns MF-NSMF005/60X-2** ([sheet](https://www.bourns.com/docs/product-datasheets/mfnsmf.pdf)) | Resettable fuse in every line that leaves | holds 0.05 A, trips at 0.15 A, 60 V, 2.8 to 20 Ω | 1,390 | M |
| **TI ESD2CAN24DBZRQ1** ([sheet](https://www.ti.com/lit/ds/symlink/esd2can24-q1.pdf)) | Static clamp to the case, at every plug | 24 V, 3 pF: with 150 Ω that is 0.5 ns, so no edge is changed (COMPUTED) | not read | |
| **Amphenol LTW M8AS-06PFFR-SF8001**, eight ([DigiKey](https://www.digikey.com/en/products/detail/amphenol-ltw/M8AS-06PFFR-SF8001/7618862)) | The camera's socket: female, so no pin is live | 30 V, 1.5 A; panel hole 10.1 mm with a flat at 9.1; panel 2.0 to 4.5 mm; board 1.6 mm at most | 220 | M |

- 0.5 A for 40 ms fills about 800 µF, and 5.2 W need 0.25 A. If a camera takes more when it starts, one resistor changes.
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

> **24 V never on a 4-pin M8, at the box or on any lead.** The bare LED units of the behavior lamps end in a male 4-pin M8 and have no current limit of their own. `test_no_4_pin_m8_anywhere_...` holds it for the box; for leads it is a rule.

**Can such a 4-pin plug be pushed into a camera's 6-pin socket?** By Amphenol LTW's drawings [M8AS-XXPFFR-SF8001](https://www.digikey.com/en/products/detail/amphenol-ltw/M8AS-06PFFR-SF8001/7618862) rev. D and M8AS-XXPMMR-SF8001 rev. C, sheet 2 each, **it cannot seat**: the pins miss the nearest contacts by 0.42 and 0.73 mm, and the 4-pin plug's key is deeper and narrower than the 6-pin socket's notch. But its size lets it be held against the face, and there **LED pin 1 lies closest to contact 1, the 24 V**; pin 2 to the trigger, pin 4 to barcode, pin 3 to the empty contact 5. How deep the contacts lie isn't drawn, and the LED's plug is another maker's. So **UNVERIFIED: to be tried with real parts and no power, by force too, at the socket and at the lead's camera end, which is female as well.**

> **Camera leads: 5 m at most** (section 1). This stands beside the sockets, with "brick off before plugging a camera".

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

| | Signals | Motors |
|---|---|---|
| On the box, female, board-mounted | **NorComp 181-026-213R561** ([drawing](https://content.norcomp.net/rohspdfs/Connectors/18Y/181/181-YYY-213RYY1.pdf)) | **NorComp 182-025-213R561** ([drawing](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/927/182-YYY-213RYY1.pdf)) |
| Contacts | 26 in three rows | 25 in two rows |
| Rated | 3 A, 250 V AC | 5 A; working voltage not given, tested at 1,000 V AC |
| Stock | 194, $8.62 | 3,235, $4.40 |
| Ready-made lead, male to male | Amphenol CS-DSDHD26MM0-005, 99, $37.41 | Amphenol CS-DSDMDB25MM-005, 101, $20.30 |
| May the drawing be copied? | no, only with NorComp's written permission | the same |

### Which contact is what

The one place where it is written; `tests/test_box_schematic.py` holds it to the drawing. The leads must run one to one (for the ready-made ones UNVERIFIED, below). The shell is the case.

| Contact | Signals (J701) | Motors (J901) |
|---|---|---|
| 1 | `EL_TRIG` left eye camera: trigger | `M1_A1` motor 1: coil A, end 1 |
| 2 | `GND` 0 V | `M1_A2` motor 1: coil A, end 2 |
| 3 | `LOOP_SIG_P` loop: 10 kΩ to a 0 V contact in the lead's plug | `M1_B1` motor 1: coil B, end 1 |
| 4 | `GND` 0 V | `M1_B2` motor 1: coil B, end 2 |
| 5 | `ER_TRIG` right eye camera: trigger | `M2_A1` motor 2: coil A, end 1 |
| 6 | empty | `M2_A2` motor 2: coil A, end 2 |
| 7 | empty | `BRAKE1` brake 1: 24 V |
| 8 | `LED_A` eye lamp's LED, plus | `GND` 0 V |
| 9 | `LED_A` eye lamp's LED, plus | `SW1F_P` slide 1: end switch forward |
| 10 | `EL_EXP_P` left eye camera: exposure | `SW1R_P` slide 1: end switch in reverse |
| 11 | `EL_CAMGND` left eye camera: its own 0 V | `SW2F_P` slide 2: end switch forward |
| 12 | `ER_EXP_P` right eye camera: exposure | `GND` 0 V |
| 13 | `ER_CAMGND` right eye camera: its own 0 V | `GND` 0 V |
| 14 | `SETUP_SRC` setup number: supply | `M2_B1` motor 2: coil B, end 1 |
| 15 | `LED_ID_P` LED's number: line | `M2_B2` motor 2: coil B, end 2 |
| 16 | `LED_K` eye lamp's LED, minus | `M3_A1` motor 3: coil A, end 1 |
| 17 | `LED_K` eye lamp's LED, minus | `M3_A2` motor 3: coil A, end 2 |
| 18 | empty | `M3_B1` motor 3: coil B, end 1 |
| 19 | `SETUP0_P` setup number: bit 0 | `M3_B2` motor 3: coil B, end 2 |
| 20 | `SETUP1_P` setup number: bit 1 | `BRAKE2` brake 2: 24 V |
| 21 | `SETUP2_P` setup number: bit 2 | `GND` 0 V |
| 22 | `SETUP3_P` setup number: bit 3 | `SW2R_P` slide 2: end switch in reverse |
| 23 | empty | `SW3F_P` slide 3: end switch forward |
| 24 | `LED_ID_GND` LED's number: 0 V, open while the lamp may be lit | `SW3R_P` slide 3: end switch in reverse |
| 25 | empty | `LOOP_MOTOR_P` loop: 10 kΩ to a 0 V contact in the lead's plug |
| 26 | empty | — |

**The LED's minus (16, 17) lies away from the shell and from every 0 V but its own number's**, and no contact of the signals' plug holds 15 or 24 V.

**Each plug is coded:** 10 kΩ in the plate's plug between two contacts. Two comparators for each plug, not a program, pass 1.40 to 1.90 V only (COMPUTED with 1 % parts: 10 kΩ gives 1.65), so a resistor of 7.4 to 13.6 kΩ passes and any other is refused. No plug, a broken wire or a missing resistor gives 3.3 V; a short or a foreign cable that grounds the contact 0 V.
**What happens when a lead is pulled:** signals, with the lamp lit: the loop falls with it, and the lamp must be switched on again by a person, so nothing flashes at plugging in. Motors, while recording: nothing, they have no power then.
UNVERIFIED for both leads (the maker's site did not answer): wiring one to one, wire gauge, and what the shield joins. The leads are rung out before use.

## 8. Behavior lamps: the plug

**Tensility 54-00354**, M12, 5 contacts, B-coded, female ([drawing](https://tensility.s3.us-west-2.amazonaws.com/uploads/pdffiles/54-00354.pdf)), 975 in stock. 1 = 24 V, 2 = trigger, 3 = 0 V, 4 = **empty for good** (on a bare Thorlabs unit the matching pin is the LED's minus: a wire there could light a loose LED pushed onto this 24 V lead), 5 = joined to 0 V in the box and open in the lead. That no other lab lead fits it is tried by hand on the first parts.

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
| 24 V, eight behavior cameras at 5.2 W and their 12 Ω | 47 W (five: 30) | 8 × 0.6 A for 40 ms |
| 5 V and 3.3 V: MCU, fibers, lines, isolated supplies | 2.5 W | 5 W |
| 15 V, eye lamp's driver at 65 W/m² | about 7 W (its efficiency taken as 0.8) | 17 W, the driver's 15 VA and the converter's loss |
| 24 V, two behavior lamps at a limit of 0.92 A, a placeholder | about 7 W flashing, **43 W steady** | 47 W, 0.98 A each |
| Motors, never while recording | 0 | set to 0.5 A a phase, one at a time: about 6 W with its controller |
| **Together** | **about 100 W with both lamps steady, 64 W flashing** | **114 W: 4.9 A at the brick's lowest, 23.3 V; with a motor moving 5.2 A** |

**The eye cameras** get their 15.8 W over their coax from the PC, not from this box: 0 W here.
**A 100 W brick (4.17 A) is no longer enough** with both lamps steady. It would do for two steady lamps up to 0.49 A each, or for flashes only.

**The brick this input is drawn for: Mean Well GSM160B24-R7B** ([sheet of 2026-04-03](https://www.meanwell.com/Upload/PDF/GSM160B/GSM160B-SPEC.PDF); [DigiKey](https://www.digikey.com/en/products/detail/mean-well-usa-inc/GSM160B24-R7B/7703465)). Chosen for the drawing; the lab may still settle on another brick of 24 V, medical, floating, 125 W or more.

| Asked for | By its sheet |
|---|---|
| 24 V, enough current | 24 V ±3 %, 6.67 A, 160 W |
| Medical | IEC 60601-1, 2 × MOPP between mains and output, touch current under 100 µA |
| Output floats | Class II, a mains inlet without an earth contact (IEC 320-C8), so no earth can reach the output |
| No fan | the sheet names none ("fanless" stands beside its altitude rule); cooled by air alone. Its sound: UNVERIFIED |
| Fails high | shuts down at 105 to 135 %, so 32.4 V at most, and stays off until unplugged. The box cuts off before that |
| Plug | 4-pin power DIN with lock, male; 1 and 4 plus, 2 and 3 minus. The lead to the M12 L-coded plug is worked out for several of the lab's devices together, not here |
| Stock and price | 127, $59.90 (2026-12-27) |

**What changed on the board for it:** fuse 5 to 7 A, choke 5 to 8 A, current limit 4.5 to 6.0 A (5.58 to 6.42), cut-off 0.3 V lower, the current's reading rescaled. Socket (16 A), header (two contacts of 8 A for each pole), transistor and tracks stay or are laid for 6.4 A. The limit lies under the 7.0 A at which the brick gives up, so an overload ends in the box and not in a brick that hiccups.

**What may run at once:** at the 0.92 A limit, everything, even a motor beside both steady lamps, with 7 % left. **Two lamps set over about 1.1 A each may not be steady while a motor moves, and over about 1.2 A not together at all**; the branches themselves are good for 1.5 A. Motors never move while recording anyway.
**The lamp's own current must stay under the limit's lowest, 0.86 A**, or the limit does the lamp's work and turns the difference into heat in the box.

**Heat inside, if the driver sat in the same room as everything else, not a measurement:** the lamps' and cameras' power leaves the box. What stays is about 17.5 W with five cameras and both lamps steady (converters 2, board 2.5, lamp driver 1.5 to 2.5, limit board 0.8, the cameras' resistors 3.6, the input's parts 1.7 at 4.9 A, the lamps' switches 0.6 and the 2 × 0.51 Ω in each lamp's output 1.7 together, the two diodes before the converters 0.4, the 22 mΩ 0.25, rest small), 19.5 W with eight, 3 W less when they flash. A case of 440 × 150 × 75 mm has 0.22 m²; at 8 W/m²K that is **about 10 °C above the booth**, 11 with eight cameras. No fan.
**The lamp's driver is allowed 40 °C at most** ([Thorlabs 20947-D02](https://media.thorlabs.com/globalassets/items/l/le/led/ledd1b/20947-d02.pdf), p. 15):

| Booth at 25 °C | Air in the box | Left to 40 °C |
|---|---|---|
| Recording, five cameras, both behavior lamps steady | 35 °C | 5 |
| The lamp's limit at work, 13 W more in its transistor on the wall, until a person comes | 42 °C | **2 too many** |

With a booth of 27 °C, and the limit's transistor at the 16.6 W its own board's document now names, it is worse: a wall of 3 mm aluminum bolted to the frame stays at 33 to 38 °C, **but the air inside is at 45 to 52 °C. The closed box doesn't hold 40 °C.** So the driver gets a room of its own.

**The driver's compartment** (COMPUTED): at one end of the case, about 100 × 150 × 75 mm, a solid metal wall to the main room, vents to the booth low and high, 15 cm² open each, under the same sealed cover.

| Booth at 27 °C | Air at the driver | Left to 40 °C |
|---|---|---|
| Recording, 1.2 to 2.5 W lost in the driver | 33 to 36 °C | 4 to 7 |
| The lamp's limit at work, its transistor on the main room's wall | 34 to 37 °C | 3 to 6 |

- **Vents:** perforated plate, holes of 3 mm at most, about a third open, so no tool or finger reaches the knob or the switch.
- **Shielding:** the main room stays closed; the lines pass the inner wall in one small cutout. How much noise the driver sends out of its vents is UNVERIFIED; the plate stands near.
- **The limit's board** sits on the other side of the inner wall, beside the cutout, its transistor on the case's outer wall. The main room then reaches about 45 °C in that fault, which its parts stand.
- **The sensor** (Vishay NTCALUG03A103G, a ring on two wires, plug **53047-0210**) is in the compartment, so the console's warning at 37 °C means the driver and not a warm day. It darkens nothing.
- Height: the driver's 60 × 47 × 60 mm, 73 with its knob, need about **75 mm**.
- **Should the driver change** (a Thorlabs DC40 was named; it is higher, has a fan and takes more): the compartment is a part of its own, and the 15 V limit is one resistor, up to the converter's 1.5 A. Nothing more is drawn for it.

## 11. The case's long side (COMPUTED)

Eight camera sockets at 18 mm, 144; two lamps, 44; signals, 45; motors, 60; power, 25; five fibers at 14, 70; hand switch, 28: **416 mm**, within the 44 cm the PI agreed to. The driver's compartment has no plug of its own.

**The first placement (28 December, `hardware/box/box.kicad_pcb`, not routed):** the board is 430 × 100 mm with a corner of 102 × 38 mm cut out at the back right, where the driver's own vented compartment stands. The case stays 440 × 150 × 75 mm inside (first estimate). From left to right along the front: power, hand switch, motors, two lamps, plate signals, eight cameras, five fibers.

## 12. The lamps (sheet `lamps`, WELFARE item 2)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **TI SN74LVC1G123DCUR**, six with the motors' ([sheet](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)) | A guard: on for 25 to 41 ms after each edge from the program | 1.0 to 1.1 × R × C | not read | |
| **TI SN74LVC1G11DBVR**, **SN74LVC1G32DBVR**, **SN74LVC1G17DBVR**, **SN74LVC1G74DCUR** | Gates and the one-shot's flip-flop, a part each | | not read | |
| **TI SN74AHCT1G08DBVR** ([sheet](https://www.ti.com/lit/ds/symlink/sn74ahct1g08.pdf)) | 3.3 V in, 5 V out: the eye lamp's level, the lamps' lines, the motors' serial line | high from 2.0 V | not read | |
| **TI REF5050ID** ([sheet](https://www.ti.com/lit/ds/symlink/ref50.pdf)) | A 5.000 V of its own for the eye lamp's level | ±0.05 %, 3 ppm/K, 10 mA; 5.2 to 18 V in | 395 (28 Dec); its cheaper sister REF5050AIDR has none | L |
| **TI TLV9061IDBVR** ([sheet](https://www.ti.com/lit/ds/symlink/tlv9061.pdf)) | The level's follower, from those 5.000 V, so never above them | rail to rail | not read | |
| **TI TPS26600RHFR**, two ([SLVSDG2](https://www.ti.com/lit/ds/symlink/tps2660.pdf)) | Each behavior lamp's current limit: holds, does not trip | 12 / R(kΩ) A, one resistor of size 1206 for each lamp, changed by hand: 40.2 k is 0.30 A, 13 k 0.92, 8.06 k 1.49. Its own reading of the current, 72 to 85 µA/A, is too coarse and not used | **0 now**, 2,905 expected 29 December | **D for now** |
| **TI TPS1H200AQDGNRQ1**, four more | Way B of each lamp, and of the motors | see section 5 | 42,867 | |
| **Nexperia PMEG6030EP** (order as PMEG6030EP,115), fifteen ([Nexperia](https://www.nexperia.com/product/PMEG6030EP); its sheet refused us, figures from a search summary of it) | Schottky at a lamp's plug and at its limiter: two and two, catch a shorted lead's swing under 0 V; one at the eye lamp's 15 V; one before each converter's filter; one in the ground of each switch behind the hand switch | 60 V, 3 A, 0.46 V typical and 0.53 at most at 3 A | 116,675 (28 Dec) | |
| **Bourns MF-NSMF012-2** | The 15 V for the limit board's latch | holds 0.12 A, 30 V | 98,866 | M |
| **Molex 43045-0412** (Micro-Fit 3.0, 2 × 2), **JST B12B-XH-A**, **Molex 53047-0210** (PicoBlade), **JST B2B-PH-K-S**, **JST B4P-VH** | The leads inside the case: the limit board's power, its signals, the driver's warmth, its level, the two behavior lamps. **Each a family of its own**, so that none fits another's socket (by the drawings; UNVERIFIED until tried by hand) | | 65,396; 10,825; 53,148; 233,594; 40,834 (28 Dec). Ready-made leads for all five: Molex 0451320401, JST ASXHSXH22K…, Molex 0151340202, JST ASPHSPH24K…, ASVHSVH16K… | M |
| **Vishay CRCW25128R20JNEGHP**, pulse-proof | 8.2 Ω before that fuse: when the limit board's thyristor shorts the branch, 0.8 to 1.3 A flow until the fuse opens, and our 15 V stay up (COMPUTED) | its pulse curve not read | 2,385 (28 Dec) | |
| **Phoenix 1757268** (MSTBA 2,5/4-G-5,08) | The eye lamp's pair from the limit board to the plate's plug. Its 5.08 mm keep it out of the hand switch's socket. 1 plus, 2 minus, **3 empty**, 4 shield: a strand from minus to 0 V would lead the current past the driver's own measurement | rating UNVERIFIED | 23,550; the plug 1757035: 12,265 (28 Dec) | M |
| **TDK C3216C0G1H104J160AA**; **Murata GRM1885C1H103JA01D**, **GRM1885C1H102JA01D** | Capacitors that set times: C0G, no loss with voltage | 100 nF, 5 %; 10 and 1 nF | not read | |
| **TI INA299A1IDBVR**, two ([SBOSAK1A](https://www.ti.com/lit/ds/symlink/ina299.pdf)); **Vishay WSL2512R1000DEA**, two ([sheet](https://www.vishay.com/docs/30100/wsl.pdf)) | Each behavior lamp's current, read behind its limiter | gain 20, −2 to 80 V, bears −12 to 85 V and 6 V across; 0.1 Ω, 0.5 %, 75 ppm/K, 1 W | 4,963, $2.42; 2,511, $2.67 (28 Dec) | |
| **TI REF3433TIDBVR** ([SBAS804G](https://www.ti.com/lit/ds/symlink/ref34.pdf)) | The ADC's own 3.3 V | 0.05 %, 6 ppm/K, 10 mA; bears 13 V in | 12,193, $4.32 (28 Dec) | |
| **Bourns CRM2512-FX-R430ELF**, two; **Vishay CRCW12061K00FKEAHP**, two | What is left of the lamp's 1 Ω beside the shunt; the amplifier's way to the MCU | 2 W; 0.75 W | 4,268; 90,922 (28 Dec) | |

**How it works** stands in `hardware/gen/box_lamps.py`. In short: each lamp has two ways off, each with a guard in a chip of its own; no single failed chip leaves a lamp lit when the program hangs or the box resets (a test tries each chip).

| Behavior lamp | COMPUTED |
|---|---|
| A flash ends after | 1.19 to 1.35 ms, whatever the program does |
| The next one can start after | 8.2 to 9.6 ms. So at most 17 % of the time lit |
| "Held on" | only with its own pin and its own guard |
| Current | 0.92 A, **a placeholder in one resistor**; ±5 % at 1 A by the sheet, and the resistor's 1 %: 0.87 to 0.98 |
| Slope at the start | 75 to 183 V/s, typically 116: dVdT's 4 to 5.5 µA × 23.75 to 25.5 / 1 µF (±10 %, X7R ±15 %; **X7R, 10 % or better, is a must**). Not set by the lamp or the limit |
| Time to 24 V ±5 % | 0.13 to 0.34 s, typically 0.21. **The program holds the trigger low for 0.5 s after switching on** |
| Current into the lamp's 1,330 µF meanwhile, 1,600 at most | 0.10 to 0.29 A; in the limiter 3.7 W on average and 7.4 W at the peak at worst |

**Does the lamp really light?** Its current is read on GPIO41 and 42, 2 V per ampere (next paragraph); under about 40 mA the amplifier's output stands still, so 10 mA can't be told from none. By wl-xspectator's provisional simulation one row of LEDs draws about 0.30 A at a flash's end, two 0.61, at rest about 10 mA: enough to tell a working lamp from a dark one just after each flash.

**Is its limit still there?** (WELFARE item 2.) The lamp's steady current tells: 0.72 to 0.81 A is right, 0.87 A and more means that the lamp's own limit is lost. COMPUTED, 5 to 60 °C, nothing calibrated, in percent of the reading:

| What adds to the error | at 0.70 A | at 0.87 A |
|---|---|---|
| The shunt: 0.5 %, and 75 ppm/K over 35 K | 0.76 | 0.76 |
| The amplifier's gain: 0.25 %, and 10 ppm/K | 0.29 | 0.29 |
| Its offset at 24 V: 0.27 mV of 70 and 87 | 0.39 | 0.32 |
| The ADC's reference: 0.05 %, and 6 ppm/K | 0.07 | 0.07 |
| The ADC: one step at 9 effective bits, the least its sheet gives. **Its linearity isn't published**, so the whole step counts | 0.46 | 0.37 |
| Its input's own draw through 1 kΩ: 0 to 1 % less; the program adds 0.5 | 0.50 | 0.50 |
| **All together, as independent errors** | **1.1** | **1.1** |
| **All at their worst, on the same side** | **2.5** | **2.3** |

So 2 % is kept as such errors are usually added, not with every part at its worst at once. **Even then a right lamp reads 0.83 A at most and a lost limit 0.85 at least: the line is 0.84 A.**

**Every piece must be right, since a lamp that has lost its limit may blink about three times a second.** So the current is read in pieces of 10 to 50 ms, from 100 ms after the light begins on, and no mean over a longer time is taken. The way to the ADC is quick enough: 1 kΩ and 1 nF settle to 1 % in 5 µs, the amplifier (650 kHz) in less; each piece is the mean of at least 100 readings (COMPUTED). The levels, from the lamp's design (SIMULATED there), **not yet approved by the lab head**: 0.72 to 0.84 A is right, 0.64 to 0.72 passes as dim, under 0.64 or from 0.84 on fails; a piece from 0.83 to 0.85 A repeats the check once, and fails if it stays there.

**The voltage at the lamp's output** is computed by the program, because at a low voltage a lamp that has lost its limit draws no more than a right one: the voltage of the branch (`V24_LM_SENSE`) less the lamp's current times 1.5 Ω (the two switches 0.30 to 0.65 Ω, the resistors 1.04, copper 0.04). **It is right to 0.25 V, and to 0.5 V with every error at its worst** (COMPUTED, 0.9 A, 5 to 60 °C, nothing calibrated; most of it is the switches' spread and the ADC's input). Its divider had 150 and 10 kΩ of 1 %; the ADC's input may draw through as little as 100 kΩ, so it could read 8.6 % too little. It is 10 and 1.1 kΩ of 0.1 % now, 33 V at full scale.

**The least voltage at 0.8 A** with only that lamp lit, motors, eye lamp and the other lamp off, eight cameras on, the brick 3 % low and both switches at their worst: **21.4 V at the box's plug, 21.1 V at the end of 5 m of 0.5 mm²** (COMPUTED). With a brick at 24 V and switches as they usually are: 22.3 and 22.0 V. The lead's end isn't measured.

**How well a channel repeats its own reading** months apart, 5 to 60 °C, every drift at its sheet's most: the current 0.8 %, the voltage 0.23 V. Not in it: the shunt's aging (its sheet allows 1 % in 1000 h at full power; here it takes a tenth) and the ADC's drift, both UNVERIFIED. So a calibration at assembly (Task 29) makes the check about three times finer. A reading at no current doesn't help: the amplifier's output can't go under about 80 mV.

**What the ADC's input costs the other lines.** Its sheet promises 100 kΩ, at 500,000 conversions a second, and 1 µA of leakage at most. `I_LED` and `LED_LIMIT_THR` come through 11 kΩ, `LEVEL_RB` through 6: 10 nF at each pin now give it its charge, and the program converts slowly. `DRIVER_TEMP` has 100 nF. `IMON24` stays up to 8 % low; it only informs. **That slow reading lifts the 100 kΩ rests on one sentence of the sheet ([RP2350](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf), 12.4.3): UNVERIFIED until the bench.**

**`V24_LM_SENSE` in a fault:** the highest seen behind the hand switch, 36.3 V for tens of microseconds, would be 3.6 V at the pin without its filter; it bears 3.8. The lower resistor open: two diodes take the 2 mA. The box's 3.3 V gone with 24 V there: 1.8 mA into the 100 Ω, 0.18 V.

The shunt takes 87 mV; the resistor beside it shrank from 0.51 to 0.43 Ω, so the lamp has what it had.

**What if one of the new parts fails?** The amplifier only looks at the wire behind the limiter, so nothing in it can add light. Its input shorted to its output: 21 mA through 1 kΩ and the clamp, less than the 100 Ω at the 3.3 V take. To its supply: 9 mA into the 5 V, less than the box draws from them. The shunt open: that lamp is dark; shorted: it reads nothing. The reference passes its 5 V on: 47 Ω and a clamp, 30 mA. Tests hold these figures.

### The test plug for a behavior lamp's own limit (WELFARE item 2, once a month)

**15 Ω, 50 W, 5 %, wire-wound**, on a lamp's plug, in place of the lamp. COMPUTED with the supply 3 % low and high, 1.4 to 2.6 Ω ahead of the plug, the plug 5 % off and 2 % warmer, the reading 2.4 % off:

| Plug | Limit works: it reads | Limit lost: it reads at least | Heat in the limiter |
|---|---|---|---|
| 12 Ω | 0.85 to 1.00 A | 1.47 A | 10.8 W, 12.2 at worst |
| **15 Ω** | **0.85 to 1.00 A** | **1.22 A** | **8.2 W, 9.8 at worst** |
| 18 Ω | 0.85 to 1.00 A | 1.04 A: too close | 5.7 W, 7.7 |
| 22 Ω | 0.85 to 1.00 A | 0.87 A: **can't tell** | 2.3 W, 4.8 |

**How long:** the voltage rises over 0.13 to 0.34 s after switching on, so the program watches. From 0.8 A on it reads for **0.1 s** and then switches off. Within these 0.1 s a lost limit passes 1.2 A even at the slowest rise. **Passes:** 0.85 to 1.01 A at the end and never more. **Fails:** 1.2 A or more at any moment; it switches off at once. Anything else is no result, never a pass: less than 0.8 A after 0.5 s, or a limiter that switches itself off before the 0.1 s are over; the lead and the plug are looked at, and that lamp stays dark until a test has passed. By TI's figure 55 (read off by eye) the limiter lasts about 0.4 s at 10 W and 25 °C and 0.1 s at 85 °C, so about 0.2 s in a warm box. That is thin, and **on the bench list: how long the limiter lasts with the plug, in a warm box**. 10 s of rest between two tests. If it does get too hot it stays off, which does no harm. The plug takes up to 37 W for that moment.

**The limiter's own report doesn't serve as a second sign in so short a test:** its flag is low while it limits (from 0.9 ms on), but also during the whole rise and 21 ms after it. It would after 0.4 s, which is too long for its heat. In daily use it does help: a flag that stays low 0.5 s after switching on is a fault.

**If "held on" fails on:** that lamp stays at its steady level, held by two current limits, until way B or the hand switch takes its 24 V. The program sees it: the line is read back.

**Two limits in a row, once the driver has failed and passes its 15 V straight on:** the lamp's own holds at 1.305 A at most, the box's switch at 1.03 to 1.39. SIMULATED with models of our own (`hardware/spice/two_limits.py`; the driver's coil and capacitor are unknown and swept): the current is held steadily by the lower one, and if that is the box's, it ends after 0.15 s for good. For this the switch **latches off** instead of trying again, which would have made the lamp blink 40 ms in each second. It lights again only after the program has taken its input low, which a person's confirmation comes before.

**Is it the right LED?** Two checks, neither of which counts until real LEDs have been measured. (1) The memory chip in the LED's own plug, probably 1-Wire, **UNPROVEN**: one wire (`LED_ID`, GPIO32, contact 15 of the signals' plug, its 0 V on 24), 2.2 kΩ to 3.3 V, 150 Ω, clamp and resettable fuse, so a strand of the LED's pair on it harms no pin. No number, or another than at sealing: the program keeps the lamp dark. **The chip's 0 V may be the LED's minus inside the plug (UNVERIFIED until an ohmmeter has been on the first LED); joined to ours it would lead current past the driver's own measurement, and the lamp would get more than set.** So a transistor joins it only while the driver has no supply (open from about 3 V on), which is safe in either case. The price: the number is read before each lighting and not while lit; a changed LED is then caught by two other checks, the limit board's of a pulled plug and the 10 kΩ loop. If the ohmmeter shows them apart, a 0 Ω link, not fitted now, allows reading while lit. (2) The limit's board checks the forward voltage and holds the lamp dark by itself; `LED_OK` only says so; it stays low for the first 0.26 s of each switching-on. The switch's flag (`E15_FLT_N`) also falls under 5 to 20 mA, so during that board's 10 mA test it says nothing. Off and on again takes the 15 V below 11.9 V: with 94 µF and 4.7 kΩ about 0.1 s (COMPUTED), longer with the driver's own capacitors. When that board then closes the driver's 15 V, its capacitors charge at this box's limit, up to about 10,000 µF within the 0.15 s. The LED's pair has two contacts a pole, 3 A each, so that an empty one stands beside it.

**Faults that reach a rail, the guards or both ways off at once** (WELFARE item 2). Every fault inside one way leaves the other; these are the ones that could take both. JUDGED from the drawing and the makers' sheets, SIMULATED where it says so, none tried:

| Fault | Eye lamp | Behavior lamps | What ends it | Does the program see it? |
|---|---|---|---|---|
| The 5 V rise: a divider's resistor breaks, a converter's transistor shorts | dark, steadily | dark, steadily | At 5.6 to 5.73 V a thyristor shorts the converter's supply, and the switch ahead gives up after 15 ms and stays off. Only a pulled mains plug brings it back, **pulled for two minutes**: the switch's latch lets go under about 3 V, after 45 to 75 s; the fault then shows again | No, it dies with the 5 V. The PC sees the box fall silent |
| The same: what the parts get meanwhile | | | **7.7 V** at most, for tens of microseconds (SIMULATED, the clamp at its sheet's upper corner; 7.2 typically). The 3.3 V stay, since their regulator bears 18 V, so the guards work; the 5 V chips (6 to 7 V) may be spoiled, and the board needs repair | |
| The same with the watch dead as well: two faults | as the program sets it | as the program sets it, by both guards | The clamp holds the 5 V under 7.7 V, the 3.3 V stay right | **No: a dead watch shows nothing.** Tried at assembly and once a year, with a bench supply at the test point |
| The 15 V rise, **to 19.1 V** at most for tens of microseconds (SIMULATED). The only 18 V part there is the level's reference, behind 470 Ω and 1 µF, so it sees next to none of it; the limit board gets the 19.1 V | dark, steadily | not touched | The same watch at 16.3 to 16.7 V. Only the hand switch, off and on | Yes: `B15_FLT_N`, `E15V_SEEN` |
| The 3.3 V regulator shorts through | the MCU gets 5 V and most likely stops: dark in 41 ms. If it runs on, as it sets it | the same | The guards' chips bear 6.5 V, and need edges | Its readings stay right: the ADC has a reference of its own |
| The 3.3 V are gone, or the 5 V | dark | dark: the last gate is held low without 3.3 V too | the supplies' return and a started program | no / the box is silent |
| A strand joins hand switch contacts 2 and 3 (24 V and 0 V) | dark | dark | The input's fuse limits and tries again; the box restarts each time, and lights nothing by itself. A person takes the strand out | the PC sees the box restart |
| A strand joins contacts 3 and 4 (0 V and its signal) | dark if the switch is off | the same | The supply is cut all the same; only the report is wrong | Yes: "on", but no 24 V behind the switch |
| **A strand joins contacts 1 and 2: the hand switch is bridged** | as the program sets it, by both guards | the same | **The switch cuts nothing.** The program, or the mains plug | Yes, once the switch is off: 24 V behind a switch that reads "off". It must refuse and say so |
| A wire to the hand switch is pinched to 0 V: the lamps' supply swings under 0 V | dark while it lasts | dark while it lasts. Their limiters stay whole now; before, both could have died unseen | a person | the supplies' read-backs |
| A behavior lamp's limiter gets too hot | not touched | that one dark, steadily; before, it lit again by itself after 0.5 s | Its supply taken away: hand switch, or the program, which has to wait for a person | `LAMP_Bx_FLT_N` |
| The limit board's thyristor has fired | dark, steadily | not touched | The hand switch, off until the 15 V have fallen; the whole box off does the same. The fuse closes again as it cools | Yes: its four outputs all say "no" while `PG15_N` is good |
| That thyristor's current, until the fuse opens | dark | not touched | 0.8 to 1.3 A for up to about 0.2 s; the converter gives 1.5 A, so the 15 V should stay (COMPUTED) | |
| **The limit board's 3.3 V regulator shorts through:** 15 V on its eight signals, two of them our outputs | held by its own board and by both ways off here: since 28 December every such line passes 10 kΩ (our two outputs 1 kΩ) and a clamp, 36 mA in all at 19.1 V, for a moment. **It bears it** (that board's builder, SIMULATED on 28 December, with 33 kΩ and without the 10 kΩ): contacts 9, 11 and 12 rise to 8.4 V, over 3.6 V for 125 ms; 12.7 V and 42 ms if the 15 V stand at 24 V; contact 10 for 0.02 ms. Under 1 mA a contact goes into 3.3 V (COMPUTED), where 100 Ω always take 33 mA | not touched | that board's own thyristor, then the hand switch | as in the row on that thyristor: all four outputs say "no" |
| **A strand from the LED's minus to 0 V** or the shell | the current passes by the driver's own measurement: **only the second limit holds, 70 to 71.4 W/m²**. So an empty contact stands beside the minus in both plugs; whether the driver joins the two itself is UNVERIFIED (ohmmeter) | not touched | supply off: the program, its guard, the hand switch | Yes, `I_LED`. It warns below the limit and holds at the limit (the lab head, 27 December); it doesn't cut |
| **15 or 24 V on the LED's plus**: a strand, a crushed lead, a bridge on the board | goes round the lamp's limiter: about 90 W/m² for 0.15 s from the switched 15 V, up to 123 from that supply's plug on the limit board; from a behavior lamp's 24 V **until a person acts** (the limit board's review, 28 December) | not touched | the hand switch | `I_LED` doesn't see it where it enters behind the measurement. So distance has to do it: 1 mm of KiCad's rules between the pair and every supply here, no plug that holds the pair holds 15 or 24 V, and **inside the box the pair runs in its own sleeve, apart from the behavior lamps' leads** |
| The level's stage sticks high | the same 70 to 71.4 | not touched | the same | `LEVEL_RB`, `I_LED` |
| A lamp's line joined to its 24 V, in the plug at the case | not touched | that lamp on, steadily, at its own limit | the program, its supply's guard, the hand switch | `LAMP_Bx_TRIG_RB` |
| A lamp's gate, one-shot or limiter fails alone | not touched | on while the trigger is, at its own limit, or dark; the other way off stays | the guards, the program | read-backs; `U823` shorted may not show |
| The program hangs | dark in 41 ms | dark in 41 ms | the MCU's watchdog restarts it; lit only by a new release | yes, at the restart |
| **The program hangs, but its ALIVE pins are run by PWM, PIO or DMA** | **stays lit** | **stays lit if held on** | **nothing in the box but the hand switch.** Forbidden: a rule of Task 25, with a test | no |

**The same as light at the eyes, W/m²** (the reviewer's table, 28 December; COMPUTED, nothing measured). "Dark" above means 0. Behavior: both lamps together, by wl-xspectator's draft; about 17 instead of 14 if a lamp's own limit is dead too.

| Fault | Eye lamp | Behavior lamps |
|---|---|---|
| The 5 V rise | 65 at most, 0 within milliseconds (JUDGED) | 14 at most, then 0 |
| The 15 V rise | 65 at most, 0 within milliseconds (JUDGED) | as set, 14 at most |
| 15 or 24 V on the LED's plus | **about 90 to 123**, 0.15 s from the 15 V, lasting from 24 V | as set |
| Either, and its watch dead | as set, 65 at most | as set, 14 at most |
| The 3.3 V regulator shorts | 0 in 41 ms; as set if the MCU lives | the same |
| A supply gone | 0 | 0; as set if only the 15 V are |
| Hand switch bridged | as set, 65 at most | as set, 14 at most |
| The program hangs | 65 at most for 41 ms | 14 at most for 41 ms |
| The same, ALIVE by PWM, PIO or DMA | **65 at most, without end** | **14 at most, without end** |
| A lamp's line on 24 V | as set | that lamp 7 at most, on |
| The LED's minus joined to 0 V, or the level's stage stuck high | **70.0 to 71.4** | as set |

Outside this table, since no circuit here sees it: a wrong LED. M940L3 behind the eye lens gives 115 to 250, an eye lamp on a behavior lamp's driver 45 to 128 (the reviewer, COMPUTED); only the LED checks and labels stand against it.

**To try on the bench (Task 29):** both thyristors fired, each watched for 1 s (the switch pauses from heat at 17 and 37 W, and TI doesn't say whether its latch goes on counting then), cold and warm; a scope on the first microsecond of the thyristor's current; the ohmmeter: does the driver join the LED's minus to its 0 V, and are the LED's pins 2 and 3 joined; noise on the limit board's lead; how long the plug must be out.

**Where the clamps' current goes.** The 3.3 V regulator can't take current back, and the MCU bears 3.63 V at most ([RP2350 datasheet](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf), 14.9.1, read 28 December 2026). So 100 Ω stand from 3.3 V to 0 V: 33 mA, 0.11 W, always, also with the MCU in reset. More than a strand that puts the lamp's lead on the LED's number (22 mA through 150 Ω, for as long as it lasts), one on a behavior lamp's line (2.4 mA) and the limit board's three contacts (2.7 mA) bring together, 27 mA. **It can't be 1 kΩ:** besides that strand, a lamp's amplifier with its input shorted to its output brings 21 mA (1 kΩ there, since the ADC's own input would spoil the reading behind 10), and the ADC's reference, shorted through, 30 (COMPUTED). It bears each of these alone, not two such faults at once.

**What is off is tied down.** Looked at on 28 December, after another board's floating supply: behind every switch, link and unfitted part. The lamps' branch by 10 kΩ, the 15 V by the watch's divider, each lamp by its sense divider, the motors' supply by 4.7 kΩ, each camera's by its clamp. New: a 5 V clamp at each motor controller, whose own 5 V are gone while a switch's wire (4.7 kΩ) could still feed it. The unfitted second transmitter, `IN_CUT`'s transistor and the LED's link join nothing to a plug by themselves. While the LED is lit, its memory chip's 0 V float on purpose; what comes in passes 150 Ω, a clamp and a fuse.

**The eye lamp's second limit is a board of its own.** Its two plugs here: 4 contacts (15 V switched, 0 V, 0 V, 15 V for its latch; the two 15 V stand diagonally) and 12 (CLEAR, 0 V, FULL, 0 V, I_MON at 1.5 V per ampere, 0 V, V_LIM, 0 V, NOT_OVER, NOT_HOLDING, LED_OK, NOT_HOT). A cut wire reads as the fault and lowers the light. Both analog lines have an input of the MCU; the switched 15 V are read as a flag.
**The 15 V:** the driver takes 15 VA at most, 1.0 A. For the Thorlabs M850LP1 at its full 1.2 A and 3.85 V it is about 0.45 A (COMPUTED, efficiency taken as 0.8). The converter gives 1.5 A, 1.5 times the most. The switch limits at 1.03 to 1.39 A, so the driver's own capacitors, whose size Thorlabs doesn't publish, are charged gently.
**A demand: 65 W/m² is the most, not the middle.** The level comes from a reference of its own, not from the box's 5 V, which may be 2 % off:
- It can't pass 5.005 V with accuracy, 60 K and aging added (a test holds that). Its last stage loses a little and may drift by 0.3 % (COMPUTED).
- **At sealing the driver is set with this box's own level at full scale**, not with a bench supply, and to **64.7 W/m² or less as read**, less what the driver itself is found to drift on the bench, less the light meter's own error. Thorlabs gives no figure for its drift.
- A driver or a main board that is exchanged is sealed again.

**Does the 15 V limit ever hold back a healthy driver?** Its least is 1.03 A, the driver's most 1.0 A by its 15 VA, and 0.45 A with this LED. At the start the program holds the level at 0, so only its capacitors fill. If they were very large, the switch would hold on for 0.15 s, enough for about 10,000 µF; nothing is harmed (bench).

## 13. The motors (sheet `motors`, WELFARE item 4)

| Part | What it does | Figures relied on | Stock | Misses |
|---|---|---|---|---|
| **Pololu 3135**, Tic T500 without pins soldered on, three ([page](https://www.pololu.com/product/3135)) | A motor's controller; stops at its end switches by itself | 4.5 to 35 V; serial high from 4 V; 38.1 × 26.7 mm, about 11 mm high | not read | M, L |
| **Omron G5LE-14 DC24** ([sheet](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5le.pdf)) | The relay ahead of controllers and brakes | 8 A at 30 V DC; 10 ms on, 5 ms off | not read | M |
| **NorComp 182-025-213R561** | The plug | see section 7 | 3,235 | M |

**Soldered on pins, with two screws each,** not in sockets: a socket can work loose. They get warm only while motors run.
**A relay that sticks closed** is noticed: `MOTOR_POWER_ON` reads the voltage behind the contact, whatever was asked. And it powers nothing: an electronic switch with the same guard stands behind it.

**1. Does a motor's current fit one contact and one 26 AWG wire?** The Tic can be set to 3.1 A at most.

| | Set as planned, 0.5 A | A braked motor, 1 A | The Tic's most, 3.1 A |
|---|---|---|---|
| Contact, rated 5 A | yes | yes | yes |
| Lead's warming, 0.134 Ω/m, three motors at a standstill (COMPUTED, roughly) | 1 °C | 4 °C | 20 to 35 °C |

So nothing burns even then. The program sets 1 A at most and reads the setting back. The lead's gauge is UNVERIFIED.

**2. Which wires can touch?** In the plug a motor's wire has only motor wires, the brakes' contacts and 0 V beside it; a test holds that. In the lead anything can touch, so: 24 V on a switch's wire puts 5 mA into a clamp; on the loop's wire the loop reads "wrong" and the motors go off.
**3. The coding resistor missing, shorted or wrong, or a wire broken:** motors off for either plug; the eye lamp too for the signals' plug. In hardware, and a test for each.

| Contacts | |
|---|---|
| 1 to 6, 14 to 19 | three motors, four each |
| 7, 20, and 8 | two brakes and their 0 V: empty until a slide needs one |
| 9, 10, 11, 22, 23, 24, and 21 | six end switches and their 0 V |
| 12 | 0 V as a guard |
| 25, 13 | the loop and its 0 V |

None is left over. **A printer's or serial lead plugged in by mistake** joins 25 to 0 V or leaves it open: refused, so its wires never get power.

## 14. What is left of the capacitors

Ceramics lose capacitance under voltage. TDK's curves for the parts on 24 V: [4.7 µF](https://www.farnell.com/datasheets/3921044.pdf) −53 % at 24 V, [1 µF](https://www.farnell.com/datasheets/3921001.pdf) −54 % at 24 V; and about −21 % for either at 12 V, which is what each of a pair bears; then 10 % tolerance and 5 % for warmth. **So a pair in series leaves almost as much as one part did.** **Three places were too small and are changed:**

| Chip | At | Asked for | Left before | Left now | Source |
|---|---|---|---|---|---|
| LMR36015S, input, two | 12 V each | 4.7 µF | **1.9** | 4.8 from three pairs, and the pair below | SNVSBV9, "Input Capacitor Selection" |
| the same, beside each pin | 12 V each | 0.22 µF | **under 0.09** | 0.33 | the same |
| TPS26600, IN and OUT | 12 V each | 0.1 µF | **under 0.09; none** | 0.33 each | SLVSDG2, 7.3 |
| TLV803E, two | 3.3, 5 V | 0.1 µF | **0.09; shared** | 0.8 of its own (5 V curve UNVERIFIED) | SBVS157 |
| TPS26631, IN: two of 1 µF in series | 12 V each | 0.1 µF | 0.33 | the same | SLVSE94G, recommended conditions |
| TPS26631, OUT | 12 V each | 0.1 µF | 400, 25 mm off | and a pair of 1 µF at the pin: 0.33 | the same |
| LMR36015S, 15 V output: 3 × 22 µF, 25 V | 15 V | 2.2 µF by its equation 6 for a step of 1 A and 5 %; its table names 2 × 15 µF rated at 12 V | 66 rated; 10 or more if 85 % were lost (curve UNVERIFIED) | the same | SNVSBV9 |
| LMR36015S, 5 V output: 3 × 22 µF, 10 V | 5 V | table: 2 × 15 µF rated | 66 rated | the same | the same |
| LMR36015S, VCC and BOOT | 5 V | 1 µF; 100 nF, rated 16 V or more | rated so | the same | the same |
| REF5050, in and out | 15, 5 V | 0.1 µF; 1 µF | 1 µF rated 25 V, 0.3 or more; 10 µF rated 16 V, 5 or more (curves UNVERIFIED) | new | REF50xx sheet |
| REF3433T, in and out | 5, 3.3 V | none named; 0.1 to 10 µF | 100 nF; 1 µF and 100 nF rated | new | SBAS804G, 6.5 |
| TLV767, in and out | 5, 3.3 V | 1 µF; 1 to 220 µF | in: 1 µF beside 66; out: 10 µF rated | the same | SLVSE84D, 6.3 |
| LP2985-50, in and out | 7, 5 V | 1 µF | 10 µF rated, 50 % by its own rule: 5 | the same | LP2985 sheet, note 1 |
| RP2354B | 3.3, 1.1 V | 4.7 µF, 100 nF: Raspberry Pi's own parts | as in its guide | the same | hardware guide |

TPS1H200A names none. The other small chips name "0.1 µF" as the part to fit, not as what must be left; each has its own.
**Distance from screws and edges:** Vishay's rule of thumb is 5 mm, Murata's 10. Task 26 takes 10 where there is room, and never under 5 for those on 24 V.

### What each pair does besides feeding its chip

Two in series have half the capacitance. So each pair was gone through once more for surges and spikes (27 December), with what is left at 12 V a part, −10 % and warm, and the input at 27.4 V, the highest that stays on. SIMULATED with ngspice (`hardware/spice/pairs.py`, `box_input.py`), our own models with typical shapes. **Not stated by TI: the current a TPS1H200A lets through before it opens on a dead short, "typically" in under 1 µs.** So 20, 50 and 100 A for 1 µs were tried, and twice the inductance expected; the table gives the worst. It stands 42 V.
**All figures here and below were run anew on 28 December** with track between capacitor, clamp and pin (0.8 nH a mm: 5 mm for a pair, 20 mm for a clamp, 1 to 2 nH for each part) and a chip that ends its current in 100 ns. Each was run at half its time step again and again until it moved by no more than 0.5 V: 1,126 cases, 1,080 settled at the first halving, 27 at the second, 19 at the third. Steps after that: input 10 ns or less, the rest as `box_input.settled` finds them. The table after the bullets says which moved.

| Pair | Left, together | Also holds | Before | Now |
|---|---|---|---|---|
| Input, 2 × 1 µF | 0.33 µF; 0.2 taken at 60 V | the lead's swing: plugged in live, and the chip opening on a dead short | 65.8 V against 67 with every tolerance at its worst | **damper added, four pairs of 4.7 µF behind 1 Ω: 49.4 V** (73.5 without it, so the box needs it); plugged in live 39.0 V |
| Bulk, 2 × 1000 µF | 400 to 600 µF | every branch's load dropping off, the converters' ripple | enough | the same |
| Beside it, 2 × 4.7 µF | 1.6 µF | nothing alone; the bulk does | enough | the same |
| Each camera's switch, 2 × 100 nF | 0.033 µF | the spike when the switch ends a short | **93 V against 42** at 50 A | **2 × 1 µF behind 1 Ω: 32.8 V** at 20 A and 280 nH |
| Behind the hand switch | there was none | closing the switch; a short at a lamp's, the motors' or the 15 V converter's switch, through 0.2 to 1 µH of wire | nothing held it | **two pairs of 4.7 µF, one of 1 µF at each chip and a damper of eight more behind 0.51 Ω: 34.7 V closing, 33.4 V short** (36.3 V at 2 µH) |
| Motors' switch, 2 × 100 nF | 0.033 µF | the relay closing; the switch ending a short | **53 V against 42** | **two pairs of 4.7 µF: 36.5 V and 32.8 V** |
| Lamp limiter, before and behind it, 2 × 1 µF each | 0.33 µF | the limiter opening, which its own switch's 0.2 Ω damps; it stands 62 V | enough: not above the 39 V ahead of it | the same |
| Converters, 3 × (2 × 4.7) and 2 × (2 × 1 µF) each | 5.4 µF | the ripple: about 0.1 V at 1 MHz (COMPUTED); 2.2 µH before them | enough | the same |

- **How the bulk pair shares the voltage** (COMPUTED): one leaks the most its sheet allows, 350 µA, the other nothing, resistors 5 % apart: 18.2 and 9.2 V at 27.4 V. While it charges, 20 % apart: 16.4 V. Each is made for 35 V.
- **A 48 V brick plugged in live**, at 49.4 V, clamps at their highest and 0.3 to 8 µH: 61.0 V at the chip, which stands 67 (SIMULATED); 62.6 V without the damper. It stays outside what the box is made for.
- **Why 36.3 V at 2 µH stays, over the 35.7 V of the margin below:** it needs a failing supply (27.4 V), a dead short or a closing contact, and wires four times as long as they are, all at once. It is still 5 V under what the chip stands.
- **Why the dampers are ceramic:** film of 4.7 µF and 63 V was drawn first; no dealer was found that sells the very part (27 December). Pairs of the 4.7 µF already on the board do as well or better. A plug may be reversed, so no electrolytic.
- **Margin:** 15 % under 42 V is 35.7 V. The table keeps it at the inductance expected, to 0.2 V, and that at 27.4 V, which only a failing brick gives.
- **What each chip does in a dead short, by its sheet:** TPS1H200A (SLVSEE0E, 6.3.1, p. 11): off by a fast trip, typically under 1 µs, then limits; here it latches off after 15 to 32 ms and comes back only when its input is switched. TPS26600 (SLVSDG2G, 9.3.5.2, p. 23): off within 250 ns above 1.87 times its limit, a few microseconds off, then on slowly into its limit. TPS26631 (SLVSE94G, 8.3.7.2, p. 24): off in 1 µs above 45 A, a few microseconds, then limits. LMR36015S (SNVSBV9, 9.3.3, p. 15): stops for 94 ms when its output is under a third, then tries again. So each short was run both ways, with the chip ahead feeding on at its limit and with it off, and the worse counts: off, nearly always. Peaks differ by 0.3 V at most, supplies under a short by about 1 V, and a camera's output swings up to 7 V further under 0 V.
- **How fast a chip ends its current isn't in any sheet, and it decides.** At 100 or 300 ns every switch stays under 42 V. At 20 ns, with 100 A, the figures are 73 V (5 V converter's switch), 62 (motors'), 58 (hand switch's side) and 46 (camera's), for some tens of nanoseconds. There the chip's own clamp, 45 to 65 V and good for 40 mJ, has to hold it; the energy is about 0.02 mJ (the reviewer, COMPUTED). It is the track that does this: **so a pair stands within 5 mm of the pin and a clamp within 20, and `tests/test_box_layout.py` holds it for every chip.** At 10 mm the same cases give 38.5 V at 100 ns and 110 V at 20.
- **Before** (one pair a camera and nothing ahead) 42 V was reached at about 55 A, or at 80 nH with 50 A. Now 1 Ω bounds the current to 27 A.
- **To measure on the first board** (Task 29): a dead short at each switch, with a scope at its supply pin, and at a lamp's socket with a scope at the limiter's output.

### Under 0 V: outputs, and every supply

A shorted lead swings its output **under** 0 V, and a short that empties a supply swings that too. SIMULATED (`hardware/spice/outputs.py`, `supplies.py`): 0.03 to 5 µH, 20 and 100 A let through, the short let go at any moment or never; each wire that leaves the 24 V side, the hand switch's two as well. "As drawn before" is the board without what is named under "by".

| Chip on the 24 V side | It bears | Highest seen, and when | Lowest seen, and when | By |
|---|---|---|---|---|
| TPS26631, input (IN_SYS) | −60 to 67 V; 75 for 10 ms | 49.4 V, opening on a dead short; 61.0 V, a 48 V brick plugged in | −24 V, plug reversed; else above 0 | damper |
| TPS26631, output | −0.3 to 67 V | 28.0 V | **+0.04 V**, a pinched wire to the hand switch with this chip off, +0.2 with it feeding on (−3.2 as drawn before) | 22 mΩ |
| 5 V converter's switch, TPS1H200A | supply 42 V for 400 ms | 38.5 V, its own short, 40 nH; it stands beside the bulk pair | +0.04 V | the same |
| Each camera's switch, TPS1H200A | the same | 32.8 V, its lead shorted | supply +0.04 V; output −6.0 V at the pin for tens of nanoseconds, −1.0 V in the lead; the sheet names no limit | 1 Ω and 11 Ω |
| Switches of the lamps and the 15 V converter | 42 V; **−36 only with TI's network in the ground pin** | 34.7 V, hand switch closed; 36.3 at 2 µH | −9.4 V, a pinched wire to the hand switch | network added |
| Motors' switch | the same | 36.5 V, relay closed | −24 V, a pinched wire from the hand switch | network added |
| Lamps' limiter, TPS26600, input | −60 to 62 V; 70 for 10 ms | under the 36.3 V ahead of it | −9.4 V, the same | |
| The same, output | −0.3 to 62 V | 27.6 V, also with the lead pulled at 0.8 A | **−0.297 V against its own RTN**, lamp's lead shorted (−3.8 as drawn before): **nothing left to −0.3** | 1 Ω, two Schottkys at each end |
| Both LMR36015S, input | −0.3 to 66 V | under 55 V: twice the supply, if the filter weren't damped at all (COMPUTED) | **+5.3 V** (−19 and −22 as drawn before) | Schottky before the filter |
| REF5050 and the eye lamp's switch, on 15 V | −0.3 to 18 V; 42 V | 15 V | +11.7 V, the 15 V wire shorted | |
| Eye lamp's switch, output | no limit named | 17.8 V | −3.5 V at the diode; at the chip's own pin, 20 mm on, −15 V, and −49 V for nanoseconds if the short lets go within 0.1 µs (−50 all along without the diode). Its own clamp stands there, 45 to 65 V under its supply | Schottky |
| On that output here: BSS138's gate behind 10 kΩ; a gate's input behind 100 kΩ | ±20 V; −0.5 V or 50 mA | 17.7 V, halved by its divider | −1.8 V at the gate, by the same divider; under 0.04 mA into the input (COMPUTED) | the same |
| **On its other end: the limit board's 15 V input** | its builder's to hold | **17.8 V; 19.1 V for tens of µs** if our 15 V converter fails | **−3.5 V**, for microseconds, if the wire is pinched | must bear both |
| Three Tic T500 | 4.5 to 35 V, reversed as well ([Pololu's guide](https://www.pololu.com/docs/0J71/all), 2026-12-28) | 27.4 V in use | they follow the motors' supply, −24 V | |

- **Changed on 28 December, after an independent review:** the limiter had RTN and 0 V joined. TI (SLVSDG2G, 9.3.5.5): then a reversed input destroys it, so its −60 V in this table held only on paper. Now RTN and the pad stand apart from 0 V, with all that hangs on them; only pin 17 is on 0 V. RTN then follows a reversed supply down, and the output is measured against it. That answers what stood open here on 27 December, a hard short right at the board's terminals (−0.8 V then, against 0 V): against RTN it is above −0.3 V in all 40 cases of our own model too, −0.25 V in the review's.
- **The hand switch's terminals still get a cover, and no bare metal of that supply faces the case** (Task 23, enclosure): after any short there, measure the lamps' limits again.
- **What happens in the limiter at −0.3 V:** a chip has a diode from its ground to each such pin. At −0.3 V that diode, if it is an ordinary one, passes nanoamperes cold and some tens of microamperes at 125 °C (an ASSUMPTION; TI says nothing of it). Amperes flow in the Schottkys. The figure rests on our model of the PMEG6030EP, whose sheet we could not open: 0.1 V more in the diode is 0.1 V more at the pin. To measure on the first board.
- **A clamp to 0 V on these supplies was left out:** a single part across 24 V could half short and heat with the whole input's power.
- **For the layout:** the ground pads of the four switches with TI's network aren't on 0 V. Each needs copper of its own for its heat, 0.4 W at 0.98 A and hot.

### What reaches a behavior lamp

The lamp's design asks for 21 V at its own end of the lead at 0.8 A, and never under 19. COMPUTED with the brick 3 % low and every chip at the most its sheet gives when hot, 5 m of 0.5 mm²:

| Resistor in the output | Both lamps, no cameras | Everything on | The other lamp, the motors and a camera start together | Lowest at the limiter |
|---|---|---|---|---|
| 2 Ω | 20.4 V | 19.8 V | 19.3 V | −0.25 V |
| **0.51 + 0.43 + 0.1 Ω, as drawn** | **21.2 V** | **20.6 V** | 20.1 V | −0.30 V |
| one of them bridged | 21.6 V | 21.0 V | 20.5 V | −0.32 V |

**2 Ω and 21 V exclude each other, with any lead:** it would take more than the lead's own 0.3 V. **Least cross-section of the lamp's lead: 0.5 mm² (AWG 20), 5 m at most.** 1 mm² gives 0.15 V more, so no lead alone closes the last 0.4 V. **Accepted by the lamp's design on 2026-12-28: a little less steady light, no failure.**

## 15. UNVERIFIED, all in one place

1. The behavior camera's input capacitor and starting current, and what its case joins. It is not in series production.
2. The M8 socket's hole numbers, and how far its pins stand behind the panel (7.9 mm, scaled from the drawing).
3. The hand switch's exact number and rating.
4. The LEDD1B's efficiency, and its capacitors when it is switched on.
5. The two ready-made plate leads: wiring, gauge, shield.
6. Whether the M12 socket's shell joins the cable's shield to a bare panel, and whether FE touches it (Task 29 measures both).
7. That the brick's 0 V floats (by its class it does), what it gives when it fails, and whether it can be heard.
8. How fast the resettable fuse trips; how evenly the two eye triggers leave.
9. Stock marked "not read".
10. How the LED's memory chip answers, over 1.5 m beside the LED's current.
11. Whether the driver's compartment stays as cool as computed, and what noise leaves its vents.
12. The advice on pairs at right angles, read through a search summary only.
13. How a Tic T500 behaves with a missing 5 V on its serial line, and its height with parts (from Pololu's drawing).
14. What a PMEG6030EP drops at 0.1 to 30 A; what the 22 mΩ and the 0.51 Ω bear for microseconds; TPS26600's 1.5 µs is a typical figure.
15. The ADC: its linearity, its drift, and what its input draws at 10,000 conversions a second. The shunt's and the dividers' aging.
