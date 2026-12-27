# The PC adapter of the eye box: parts and arithmetic

The adapter stands at the tracker PC. USB-C goes in; one glass fiber goes out to the eye box and one comes in. What it must carry is in
[the eye box's contract](../contracts/eye-box.md): 1,000,000 baud, 8N1, **dark is idle**. The circuit is made by
`hardware/gen/adapter_schematic.py`; the short overview is [hardware/adapter/README.md](../../hardware/adapter/README.md), and what a person
measures on the first unit is in [adapter-bring-up.md](adapter-bring-up.md).

Every figure was read on the maker's own page or sheet on 2026-12-27 unless a line says otherwise. **COMPUTED** is arithmetic from those figures,
**SIMULATED** is ngspice 47 with models fitted to them, and nothing here is measured yet. **UNVERIFIED** means just that; [all of them](#what-could-not-be-verified) are listed at the end.

## 1. What was chosen

| Part | Number | Why, and the figures relied on |
|---|---|---|
| USB socket | GCT [USB4105-GF-A](https://gct.co/files/drawings/usb4105.pdf) | USB-C, 16 contacts, 5 A on VBUS; its drawing gives the pads, and the holes 0.19 mm beside them |
| Clamps, data and CC | TI [TPD2E2U06DRLR](https://www.ti.com/lit/ds/symlink/tpd2e2u06.pdf), two | ±25 kV contact, 1.5 pF, 5.5 V working, 9.7 V at 1 A |
| Clamp, VBUS | Diodes [SMAJ26CA-13-F](https://www.diodes.com/assets/Datasheets/ds19005.pdf) | both ways round; conducts from 28.9 V, so a 24 V supply does not heat it; 42.1 V at 9.5 A, under the fuse's 62 V |
| Electronic fuse | TI [TPS26600PWPR](https://www.ti.com/lit/ds/symlink/tps2660.pdf) | −60 to 62 V; cuts off on too much voltage, current, heat, or a reversed supply |
| 5 V converter | TI [TPS63000DRCR](https://www.ti.com/lit/ds/symlink/tps63000.pdf), Bourns [SRP3212A-2R2M](https://www.bourns.com/docs/product-datasheets/srp3212a.pdf) | makes 5 V from a USB port's 4.4 to 5.5 V; the receiver needs 4.75 to 5.25 V |
| USB to serial | Silicon Labs [CP2105-F01-GM](https://www.silabs.com/documents/public/data-sheets/CP2105.pdf), its Enhanced port | section 2 |
| Supply switch of the fibers | TI [TPS22919DCKR](https://www.ti.com/lit/ds/symlink/tps22919.pdf) | off below 0.35 V, on above 1 V; 150 mΩ at most; empties its output when off |
| Light's gate | TI [SN74LVC1G97DBVR](https://www.ti.com/lit/ds/symlink/sn74lvc1g97.pdf), Alpha & Omega [AO3400A](https://www.aosmd.com/res/datasheets/AO3400A.pdf) | section 3; the transistor is the lab's standard |
| Fiber out, fiber in | Broadcom [HFBR-1414TZ and HFBR-2412TZ](https://docs.broadcom.com/doc/AV02-0176EN) | the lab's standard ST parts, the same in the eye box |
| Receiver's buffer | TI [SN74LVC1G17DBVR](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) | a Schmitt input after the 1.5 kΩ pull-up |
| Indicators | Kingbright [APA1606CGCK](https://www.kingbrightusa.com/images/catalog/SPEC/APA1606CGCK.pdf) (green), [APA1606SYCK](https://www.kingbrightusa.com/images/catalog/SPEC/APA1606SYCK.pdf) (yellow) | shine sideways through the end plate |
| Case | Hammond [1455C801](https://www.hammfg.com/files/parts/pdf/1455C801.pdf) | bought: extruded aluminum, 80 × 54 × 23 mm; the board slides into its slots |

**Simulation models:** TI offers PSpice models of its chips, which ngspice does not read as they are; they were not used. Broadcom and Alpha & Omega
offer none that was found. `hardware/gen/adapter_sim.py` therefore uses its own, fitted to the sheets' figures.

**The USB side is not isolated, and need not be.** Only glass joins the PC to the box: no wire, no shield. The PC's ground ends at the adapter.
Buy fiber without metal in its jacket.

## 2. The bridge

| Asked | CP2105, Enhanced port |
|---|---|
| Driver in Linux's own kernel | [`cp210x`](https://github.com/torvalds/linux/blob/master/drivers/usb/serial/cp210x.c) lists 10C4:EA70. Two `ttyUSB` ports appear; the link is interface 0, "Enhanced COM Port" |
| 1,000,000 baud | 48 MHz / (2 × 24): exact. The clock is within 0.25 % |
| A break held for 500 ms | the sheet: "can be set to transmit indefinitely until a stop command"; the driver sends it on this port and refuses it on the other |
| A fixed number for each unit | a unique 8-character serial number from the factory, readable over USB |
| Tells when it is not in use | SUSPEND is low in USB suspend, and after a reset until the PC has set the bridge up |
| Room | 320 bytes each way; a batch of the box is about 46 bytes at 500 samples a second |
| **How long it holds a batch back** | **UNVERIFIED.** The sheet names no latency timer and does not say when it hands on a part-filled packet. To be measured, [bring-up 9](adapter-bring-up.md) |

**The alternative is FTDI's FT232RN.** Its driver has a latency timer that can be set to 1 ms, but its sheet could not be read (FTDI's site refuses
automated reading), so nothing in this design rests on it. wl-xarcade already uses the CP2105 with the same light gate.

**Never program the bridge's one-time memory to "Modem mode" or to an active-high SUSPEND.** The dark-is-idle rule hangs on that pin. As
delivered it is right: GPIO mode, push-pull, active low (the sheet's tables 13 and 14).

## 3. Dark is idle

Light needs **both**: SUSPEND high ("AWAKE": the PC has set the bridge up and is awake) **and** TXD low. AWAKE also feeds the transmitter: without it
the switch takes the 5 V away.

| State | AWAKE | Light | Why |
|---|---|---|---|
| no USB, PC off | low | none | no power |
| plugged in, PC starting, no driver yet | low | none | SUSPEND is low until the PC has set the bridge up |
| bridge in reset, pins floating | under 0.24 V | none | 50 µA at most into 4.7 kΩ; the lowest threshold is 0.35 V |
| PC asleep | low | none | SUSPEND is low, whatever TXD does (the sheet does not say) |
| port closed, opened, DTR or RTS changed | high | none | TXD rests high; DTR and RTS of both ports are joined to nothing |
| a zero is sent, or a break held | high | lit | as meant |
| plug pulled | falls | under 1 mA after 9 ms, dark after 29 ms at the worst | SIMULATED with the gate stuck on and nothing but the capacitors; the box needs 50 ms to reset |

**One single fault can still light the line for longer: the gate or the transistor stuck on while AWAKE is high.** The box takes that for a held break: it
goes dark and resets. No fault here can light one of its lamps.

**The first byte after opening:** the contract has a program send one `0x00` first, which ends any half message.

## 4. The light, over temperature, in 50/125 fiber

HFBR-1414TZ into 1 m of 50/125 (NA 0.2), least and most: −19.8 and −12.8 dBm at 60 mA from −40 to 85 °C; −18.9 and −10.8 dBm at 100 mA. HFBR-2412TZ reads light
as low from −24.0 to −10.0 dBm over temperature, and dark under −40 dBm.

| Corner | Current | |
|---|---|---|
| least: 4.93 V, 2.09 V across the transmitter, +1 % | 64.6 mA | SIMULATED |
| typical | 76.0 mA | SIMULATED |
| most: 5.16 V, 1.48 V, −1 % | 84.0 mA | SIMULATED; the part allows 100 mA |

- **Margin at the weak end: 4.2 dB** (−19.8 to −24.0), COMPUTED with the 60 mA figure. Two plug pairs at 0.75 dB (a usual allowance, not a maker's figure) leave 2.7 dB; 100 m of fiber at 3 dB/km takes 0.3 dB more.
- **Margin at the strong end: 0.8 dB** (−10.8 to −10.0), COMPUTED with the 100 mA figure, which this circuit does not reach.
- Both directions have the same margin **if the box drives its own HFBR-1414TZ with 60 to 100 mA**; the box's schematic must hold that.
- The resistor is 43 Ω, 0.75 W; it takes 0.31 W at the most, and only in a held break.
- Turning on and off differ by at most 16 ns of a 1000 ns bit in the drive (SIMULATED); the receiver adds 16 ns typical (65 and 49 ns).

**Receiver:** 1.5 kΩ to 3.3 V. High is 2.9 V with the greatest leakage (250 µA), low is 0.51 V; the buffer needs 1.87 and 0.84 V. It is 50 ns up at the slowest (SIMULATED).

**An open port reads room light.** Keep the caps on, and put them back when a fiber is taken out.

## 5. Power

**A wrong supply does no harm, up to 24 V + 5 % either way round.** The fuse cuts off between 5.76 and 6.24 V (COMPUTED; 5.97 V typical). At 25.2 V its sensing
pin sees 2.6 V of the 4 V allowed; at −24 V, −0.23 V of −0.3 V (SIMULATED). The Zener diode does this, and needs no more than 0.5 mA.

**The current limit is 255 mA** typical, 217 to 294 mA (15 %, the sheet's widest). The adapter takes about 45 mA at rest, 135 mA at 5.0 V while lit, and 172 mA at the worst (COMPUTED).
The bridge tells the PC 100 mA; every USB-C port gives 500 mA, and the figure can be raised once in the bridge's memory.
Asleep it takes about 1.1 mA, of 2.5 allowed (COMPUTED).

**Plugging in.** USB allows 50 µC beyond 100 mA. The converter alone would take up to 130: it starts while its input is at 2 V and then
takes what it can get. So a diode with 10 Ω fills the 5 V capacitors as the fuse ramps up (about 4 ms), and 100 kΩ with 1 µF hold the converter off until then.
The result is **at most 45 µC**, over limits of 217 to 294 mA and ports of 4.4 to 5.25 V (COMPUTED, capacitors at +10 % and without loss). A plug put back within about 0.3 s starts
without that wait.

**5 V:** 90.9 kΩ and 10 kΩ at 0.1 % give 5.045 V, 4.93 to 5.16 V over reference, resistors, line and load; 4.90 V at the least reaches the receiver.

## 6. Capacitors

**The lab's standard ceramics with soft ends (2026-12-27) are used throughout**: if the board bends, such a part opens rather than shorts.
Two lie straight across VBUS before the fuse (1 µF and 100 nF). A short there could heat with whatever the port gives, up to 24 V by mistake; everything behind the fuse gets 0.3 A at most.
The one ordinary ceramic is the converter's 22 pF. **The assembler must not swap them for ordinary ones.**

No screw goes through this board. Every ceramic stands at least 5 mm from the board's edge, Vishay's rule of thumb; Murata's 10 mm is not reached everywhere on a board 50 mm wide,
and the soft ends are there for that.

What is left at voltage, with −10 % tolerance and −15 % temperature on top:

| Where | Asked by the chip's sheet | Fitted | Left at the worst |
|---|---|---|---|
| Converter, input | at least 4.7 µF | 2 × 10 µF, 50 V, 1210 | 14.5 µF |
| Converter, output | 15 µF nominal | 2 × 10 µF, 50 V, 1210 | 14.5 µF (19 µF typical) |
| Bridge, 3.45 V | 1 to 5 µF, and 0.1 µF | 2 × 1 µF, 100 nF | 1.2 µF |
| Bridge, regulator input | 1 µF | 1 µF, on the converter's 5 V | 15 µF |
| Bridge, programming pin | 4.7 µF nominal | 4.7 µF, 25 V | used only to program its memory |
| Fibers' switch, input | 1 µF "is sufficient" | 1 µF, on the converter's 5 V | 15 µF |
| Fuse, input | at least 0.1 µF | 1 µF and 100 nF | 0.8 µF |
| Receiver, at its pins | 0.01 to 0.1 µF | 100 nF | 0.076 µF |

**This check changed the board.** A 10 µF, 16 V part in 0805 keeps 50 % at 5 V ([Samsung's measured curve](https://product.samsungsem.com/mlcc/CL21B106KOQNNN.do)), so the
single one planned for the converter's input had 3.8 µF left of the 4.7 µF asked for.

The share left: 95 % at 5 V for the 10 µF from KYOCERA AVX's sheet, as read by wl-xarcade the same day; Samsung's [part of the same class](https://product.samsungsem.com/mlcc/CL32B106KBJZW6.do) gives 95.8 %.
For Murata's 1 µF and KEMET's 4.7 µF and 100 nF the makers' sheets give no curve; Samsung's curves for the same value, size and voltage are used instead (81, 70 and 99 %): **UNVERIFIED for these parts.**

## 7. The case

[Hammond 1455C801](https://www.hammfg.com/files/parts/pdf/1455C801.pdf), aluminum, two plastic bezels, two flat aluminum end plates. The board is 50 mm wide and lies in the
**second slot from the bottom**, because the fiber parts' pins reach 2 mm below it and the lowest slot leaves only 2.0 mm. Plate to plate it is 82.8 ± 0.5 mm inside; the board is 81.6 mm long.

The end plates come without holes. Measured from the middle of a plate, seen with the case the right way up:

| Plate | Hole | Place |
|---|---|---|
| Fiber end | two of 9.8 mm, for the ports' threads | 11 mm left and right, 2.2 mm up |
| USB end | 13 × 7 mm, rounded | middle, 1.3 mm down |
| USB end | three of 2 mm, for the lights | 12 mm to READY's side; 11 and 16 mm to the other; 2.5 mm down |

The heights come from drawings with ± 0.13 mm in the slot: **check them on the first case before drilling the second.** The ports are held by their nuts
(C&K 472706201, the lab's; 0.8 N·m at most), so the plug's pull goes into the plate and not into the solder.

## 8. Bought parts and stock

The part numbers of every line are in the schematic. Stock is read again on the day of the order.

## What could not be verified

- **How long the bridge holds a batch back**: not in its sheet. Bring-up 9 measures it.
- **What TXD does in USB suspend**: not in its sheet. The gate makes it irrelevant.
- FTDI's and Silicon Labs' sites refuse automated reading. **The CP2105's sheet (Rev. 1.2) was read in a copy that wl-xarcade had fetched on 2026-12-26**; FTDI's sheets were not read at all.
- The capacitance left in three of the capacitors (section 6).
- Yageo's sheet for the 2010 resistor and Panasonic's for the two 0.1 % resistors: the figures are the ones in their part numbers and at DigiKey.
- The indicators' brightness through a 2 mm hole.
- That ngspice's fitted models match the parts: bring-up 5 and 6 measure the same quantities.
