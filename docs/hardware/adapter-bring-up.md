# The PC adapter's first unit: what to measure, in this order

Needs: a bench supply with a current limit, a meter, an oscilloscope with two probes, a USB-C cable to a USB-C breakout or a cut cable (bare VBUS and GND), a Linux PC,
a fiber power meter for 820 nm if there is one, two ST fibers of 50/125. The pads named here are printed along the board's edge. **Stop at the first line that fails.**
Write each figure down with the unit's number, the date and the instrument, in `docs/measurements/`.

The fiber's light is invisible (820 nm). Do not look into a lit port or fiber end.

| # | Do | Good |
|---|---|---|
| 1 | Look at the board against [the picture](../../hardware/adapter/model/top.png): the bands of D104, D105 and D109 (D103 works either way round), the dots of U101 to U105 and U108; U109 is a TLV803EA29**R** (without the R its pins 1 and 2 are swapped), the lights of D106 to D108 facing out | as drawn |
| 2 | No power. Resistance, black lead on GND, to VBUS, VSAFE, 5V, 3V3, 5V SW | none under 1 kΩ after the capacitors have filled |
| 3 | **Wrong voltage:** 24 V, limit 0.1 A, on the port's VBUS | VSAFE under 1 V; under 5 mA; nothing warm after 1 minute |
| 4 | **Reversed voltage:** −24 V, limit 0.1 A | the same |
| 5 | **Right voltage:** 5.0 V, limit 0.3 A, no PC | 5V between 4.93 and 5.16 V; 3V3 between 3.3 and 3.6 V; AWAKE under 0.24 V; 5V SW under 0.1 V; **no light** |
| 5b | **The start, plugged in live** at 4.4, 5.0 and 5.25 V with the scope on 3V3, RST, AWAKE and LIGHT, one shot on 3V3: 20 times each, then quick re-plugs (out for a blink, for half a second). Once at each voltage with VSAFE in place of AWAKE | RST under 0.6 V until 3V3 is above 3.0 V, and for 130 to 270 ms more, **each time**; AWAKE and LIGHT low; 3V3 does not fall back; VSAFE may dip to 1.8 V at 4.4 V, and 5V does not |
| 6 | Turn the supply slowly from 0 to 7 V and back | VSAFE is cut off between 5.7 and 6.3 V and comes back; **no light at any point** (watch LIGHT and TXK) |
| 7 | Plug into the PC with the scope on LIGHT (one shot, 1 V, 10 ms a square) and a current probe or a 0.1 Ω resistor in VBUS. Then: restart the PC; let it sleep and wake; unload and load `cp210x`; open and close both ports; set and clear DTR and RTS | The bridge appears every time (`dmesg`), also after 20 quick re-plugs. LIGHT stays low through all of it. **Any pulse longer than one message is a stop.** Charge beyond 100 mA at plug-in: under 50 µC |
| 8 | `udevadm info /dev/ttyUSB0`: the serial number. Read, do not write, the bridge's settings | 8 characters, unlike the other units'; GPIO mode; SUSPEND active low. Print the unit's label |
| 9 | A fiber from OUT to IN. Send 10⁸ random bytes at 1,000,000 baud, then batches of 46 bytes each 10 ms, and time each from the last light edge at RXOC to the program | no byte wrong; the delay's median and worst written down. **This settles how long the bridge holds a batch** |
| 10 | Send 0x55 without a pause; scope on TXK and RXOC | bits of 1.00 µs; low and high at RXD differ by less than 0.1 µs |
| 11 | Hold a break for 500 ms. Voltage across R117 (43 Ω) | 2.6 to 3.9 V (60 to 90 mA); it ends when told; TO BOX lights |
| 12 | Power out of the fiber during a break, 1 m, 50/125 | −19.8 to −10.8 dBm |
| 13 | Pull the plug during a break | dark within 30 ms |
| 14 | With the eye box: the same fibers both ways, then the box's own bring-up | answers come; the box is not reset by plugging, unplugging or restarting the PC |
| 15 | In the case: the board in the second slot, both plates on, plugs in | nothing pushes on the USB plug or the ports; the three lights show |
