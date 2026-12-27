# The eye lamp's LED: first reading on the bench

One Thorlabs LED, type M850LP1, alone. **No lens, no driver, no animal.** Do the three parts in this order:

1. **Part 1, LED cold:** can the box tell this LED from another? About 30 minutes.
2. **Part 2:** how much light does it give? About 45 minutes.
3. **Part 3, LED still warm:** the voltages of part 1 once more. 5 minutes, right after part 2.

## Safety first

- **The light can't be seen, so nobody blinks or looks away.** Put a sign or lamp that says "ON" on the supply. The faint red glow says nothing about the strength.
- **Never look into the LED, on or off, and never through a lens, magnifier or microscope.** While it is on, all eyes stay at least **50 cm** away.
- **Nobody in the beam's direction.** It spreads widely. Aim it at a dull black surface, away from people. Nothing shiny near it: no tools, rings or foil.
- **Is it on? Look at the picture on a phone, held to the side.** Some phones block this light, so test yours first: point a TV remote at it and press a button.
- **Two things get hot.** The LED's heat sink: up to 25 °C above the room, so nearly 50 °C. The 100 Ω resistor: too hot to touch. Leave air around both, and wait 15 minutes before touching them.
- **Change wires only with the supply's output off.**
- **By calculation no eyewear is needed as long as eyes stay 50 cm away and nobody looks into the LED.** Thorlabs requires protective glasses for anyone who must look at it directly. This page never needs that. If your safety office asks for eyewear, wear it.

**How long until a limit for people's eyes is reached** (calculated, not measured; LED cold, 1200 mA). Thorlabs' sheet gives two figures for the light that do not agree, hence two columns.

| Eye at | If the lower figure is right | If the higher figure is right |
|---|---|---|
| 50 cm | no limit reached (1% of it) | no limit reached (3% of it) |
| 10 cm | no limit reached | no limit reached |
| 5 cm | 11 minutes | 1 minute |
| 2 cm | 30 seconds | 1 second |
| *Later, behind the lens, brightest place* | *no limit reached (up to 93 W/m²)* | *6 minutes (up to 198 W/m²)* |
| *Later, lens about 9 mm too far from the LED: a small, very bright spot* | *about 3 seconds* | *0.2 seconds or less, faster than a blink* |

**Thorlabs gives no maximum. These times are not an allowance to use up.**

**The lens is not part of this page.** With it, stepping back does not help: a bright LED stays above the limit for more than 5 m. Proposal for that later work: the beam boxed in, and closed eyewear with optical density 3 or more from 780 to 900 nm. **The owner checks this with the university's safety office.**

## You need

- Bench supply up to 14 V with an adjustable current limit; two multimeters; a thermometer for the heat sink; a ruler.
- Thorlabs **CON8ML-4**: a socket for the LED's plug, with four open wires.
- A resistor of **100 Ω, at least 2 W**.
- **Light meter Thorlabs PM16-120. It has no display:** it needs a Windows computer. Install NI-VISA (free, from National Instruments) and Thorlabs' power meter software *before* plugging the meter in.
- **Raspberry Pi Pico H** (SC0917, about $5), a resistor of **4.7 kΩ**, a computer, and a micro-USB cable that carries data, not only power.

**The four pins of the LED's plug:** 1 = plus (brown), 2 = minus (white), 3 = memory chip's ground (black), 4 = memory chip's data (blue). Find out with an ohmmeter which wire of the socket belongs to which pin. Go by the pin's number, not by the color.

## Part 1. LED cold: can the box tell it from another?

The LED has been unlit in the room for at least an hour. Read the label on the LED and copy it into the table at the end.

**1a. Are pins 2 and 3 joined inside?** Nothing else connected. Ohmmeter between pins 2 and 3, then with its leads swapped. Write down both values.

**1b. The memory chip's number. Only read, never write.** The supply is not connected.

1. Prepare the Pico once: hold its BOOTSEL button while plugging it into the computer. It shows up as a drive. Copy MicroPython's UF2 file for the Pico (from micropython.org) onto it. Then open it with a terminal program, for example Thonny.
2. Unplug the Pico. Wire it, counting the board's own pin numbers:

| LED's plug | Pico, board pin |
|---|---|
| pin 3 | **18** (GND) |
| pin 4 | **16** (GP12) |
| – | 4.7 kΩ between **16** and **36** (3V3 OUT). **Never 39 or 40:** they carry about 5 V |

3. Plug the Pico in, and enter ten times:

       import machine, onewire
       print([bytes(r).hex() for r in onewire.OneWire(machine.Pin(12)).scan()])

4. Good: the same 16 characters every time, and different ones for every other LED. If it prints `[]`, there was no answer. Write "no answer", try nothing else on the chip (it may speak another language), and go on with step 5.
5. **Take the Pico off the LED before going on.**

**1c. The voltage at small currents.**

1. Output off, voltage at 0, **current limit 0.12 A**. LED not plugged in. Tape off the socket's wires of pins 3 and 4; they stay taped in parts 2 and 3.
2. Wire it in this order: supply plus → **100 Ω** → first multimeter, set to measure current → pin 1. Pin 2 → supply minus. Second multimeter, set to volts, across pins 1 and 2.
3. **Check plus and minus:** output on, 3.6 V. The second multimeter must show about *plus* 3.6 V, with its red lead on pin 1. Output off.
4. Plug in the LED, go back to 50 cm, output on, and raise the voltage slowly from 3.6 to 4.5 V. **Still no current at 4.5 V? Output off,** and look for the fault.
5. Set each voltage of this table in advance. Output on, read both multimeters within 5 seconds, output off. Write down the current it really was. **Never above 14 V.**

| For about | Set the supply to |
|---|---|
| 10 mA | 3.6 V |
| 30 mA | 5.6 V |
| 70 mA | 9.7 V |
| 100 mA | 12.7 V |

## Part 2. The light at 1200 mA

1. **Output off. Voltage to 0. Take out the 100 Ω and the multimeter that measured current. Pull out the LED's plug.**
2. With the plug out, clamp the LED and the meter's sensor so that they face each other squarely. **200 mm from the LED's light-emitting chip to the sensor's 9.5 mm opening,** not to the sensor's front rim. 1 mm of error changes the result by 1%. Leave the ring-shaped target on the sensor.
3. Supply plus to pin 1, minus to pin 2, still without the LED. Set **4.5 V and a current limit of 0.05 A**. Check plus and minus as in 1c. Output off.
4. Set the meter to 850 nm. Everyone goes back to 50 cm; only one hand plugs in the LED. "ON" sign on.
5. Output on, at 0.05 A. Look with the phone, from the side: does the LED light up? Hold the black cover beside the beam: **does it look black on the phone too?** Some black cloth is bright in this light; then take another one.
6. Output off. Put the cover over the path, darken the room, set the meter to zero. Output on.
7. Raise the current limit slowly to **1.200 A**. Never above 1.5 A. **1.2 A not reached at 4.5 V: stop,** output off. Do not raise the voltage. **Start the clock when 1.200 A is reached.**
8. **Over 1.50 mW at any time: output off.** Between 1.20 and 1.50 mW in the first 10 minutes: carry on, a bright LED may do that while cold. **Still over 1.20 mW at 10 minutes or later: output off.** In both cases write the value down and report it.
9. Write down the values after 1, 10, 20 and 30 minutes. **The last one counts.**
10. Output off. The meter must go back to zero. Go on to part 3 **at once**.

| Minutes | Current, A | Voltage, V | Heat sink, °C | Room, °C | Meter, mW |
|---|---|---|---|---|---|
| 1 | | | | | |
| 10 | | | | | |
| 20 | | | | | |
| 30 | | | | | |

**What the last value means.** W/m² = mW × 14.1.

| Meter, mW | W/m² | Meaning |
|---|---|---|
| **over 1.20 at 10 minutes or later** | over 17 | **stop,** as in step 8: the LED, the distance or the meter's setting is wrong, or this LED is a very bright one |
| 0.51 to 1.20 | 7.2 to 17 | the driver LEDD1B is enough |
| 0.45 to 0.51 | 6.3 to 7.2 | LEDD1B, with the lens slightly refocused |
| 0.39 to 0.45 | 5.5 to 6.3 | the driver DC40, and refocused |
| 0.35 to 0.39 | 5.0 to 5.5 | this LED does not safely reach 65 W/m² at the eye |
| **under 0.35** | under 5 | **stop:** wrong LED, distance or setting |

Within 5% of 7.2, 6.3 or 5.5, take the weaker case. I expect 6 to 7.5 W/m², or 15 to 16 if the sheet's higher figure is right.

## Part 3. LED warm

1. **Output off. Voltage to 0. Current limit to 0.12 A. Pull out the LED's plug by its cable;** do not touch the heat sink.
   Put the 100 Ω and the multimeter back in the line, as in 1c. Check plus and minus at 3.6 V (1c, step 3). Output off, plug in the LED, back to 50 cm.
2. Measure 1c, step 5 again. Write down the heat sink's temperature at every reading.

## The table for all LEDs

Do parts 1 and 3 with **every** M850LP1 and M940L3 of the lab as it arrives. To warm an M940L3: the setup of part 2 with the **current limit at 0.500 A** instead of 1.200, for 30 minutes; **never above 1000 mA**.

| Type, label, serial number | Pins 2–3, Ω, both ways | Chip's number | Cold or warm | Heat sink, °C | V at 10 mA | V at 30 mA | V at 70 mA | V at 100 mA |
|---|---|---|---|---|---|---|---|---|
| | | | cold | | | | | |
| | | | warm | | | | | |
| *expected, M850LP1, 25 °C* | | | | | *2.55 (estimate)* | *2.62* | *2.69* | *2.72* |
| *expected, M940L3, 25 °C* | | | | | *2.25* | *2.33* | *2.40* | *2.43* |

If the current was not exactly 10, 30, 70 or 100 mA, write the real one beside the voltage.

## Where the figures come from (read 2026-12-27)

- **LED:** [Thorlabs' sheet](https://media.thorlabs.com/globalassets/items/m/m8/m85/m850lp1/mtn005518-s01.pdf?v=0116011203). It puts the bare LED in risk group "RG0, exempt". That does not hold for the LED with a lens; nobody has classed that.
- **Limits:** [ICNIRP 2013](https://www.icnirp.org/cms/upload/publications/ICNIRPVisible_Infrared2013.pdf). Cornea and lens of the eye: equations 20 and 21. Retina, for light that is barely seen: equations 8 and 9, with the erratum. **IEC 62471 itself was not read,** since it must be bought; [ams OSRAM's note AN090](https://look.ams-osram.com/m/563d74f4395107c7/original/Eye-safety-of-IREDs-used-in-lamp-applications.pdf) quotes nearly the same limits from it.
- **Meter:** [Thorlabs' sheet](https://media.thorlabs.com/globalassets/items/p/pm/pm1/pm16-120/mtn004949-s01.pdf): opening 9.5 mm, ±3% from 451 to 1000 nm.
- **Estimates:** the light at 1200 mA is 83 to 87% of that at 1500 mA (the times use 87%); a cold LED is 5% brighter; the lens loses 10%.
- **Sums:** `eye_lamp_first_reading_sums.py`.
