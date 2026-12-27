"""The capacitor pairs across the 24 V behind the input: how far the voltage swings at a switch chip when it ends a dead short, and when a contact
closes on them.

The chip (TPS1H200A) stands 42 V at its supply pin for up to 400 ms (TI SLVSEE0E, 5.1). It opens "typically" in less than 1 us, and its sheet doesn't
give the current it lets through until then, so that is a parameter here: it conducts like 0.15 Ohm up to `most` amperes, for 1 us. SIMULATED in
ngspice, with typical shapes: one inductance from the bulk capacitors to the chip, one pair of ceramics at what is left of them, and where there is
one a damper, more such pairs behind a resistor. The bulk pair is a stiff source behind 60 mOhm (its impedance is UNVERIFIED).
"""

from __future__ import annotations

import box_input

VOLTS = 27.4  # the highest the input lets pass


def _highest(henry: float, pair: float, damper: tuple[float, float] | None, rest: float, short: str, ohms: float, ahead: float = 0.0) -> float:
    extra = f"Rd at d {damper[0]}\nCd d 0 {damper[1]} ic={rest}\n" if damper else ""
    text = f"""* a pair of ceramics at a switch chip
Vs src 0 {VOLTS}
Rs src a {ohms}
Ls a b {henry} ic=0
Rb b at {ahead or 1e-4}
Cp at c {pair} ic={rest}
Rc c 0 10m
{extra}{short}.options reltol=1e-3 method=gear
.tran 5e-9 5e-5 0 5e-9 uic
.end
"""
    return max(r[1] for r in box_input.run(text, "v(at)"))


def after_a_short(henry: float, pair: float, most: float, damper: tuple[float, float] | None = None, ohms: float = 0.06, lasts: float = 1e-6, ahead: float = 0.0) -> float:
    """The highest voltage at the chip's supply pin when it has ended a dead short right behind it; `ahead` is a resistor before the pin."""
    gate = f"Vg g 0 PWL(0 0 1e-7 0 1.2e-7 1 {1e-7 + lasts} 1 {1.2e-7 + lasts} 0)\n"
    return _highest(henry, pair, damper, VOLTS, gate + f"Bs at 0 i=v(g)*{most}*tanh(v(at)/{0.15 * most})\n", ohms, ahead)


def at_the_motors(henry: float, pair: float, most: float = 0.0) -> float:
    """The motors' switch, fed through the relay from the branch behind the hand switch: the relay closing, or a dead short of `most` amperes ended."""
    rest = VOLTS if most else 0.0
    short = f"Vg g 0 PWL(0 0 1e-7 0 1.2e-7 1 1.1e-6 1 1.12e-6 0)\nBs m 0 i=v(g)*{most}*tanh(v(m)/{0.15 * most})\n" if most else ""
    text = f"""* relay and motor switch
Vs src 0 {VOLTS}
Rs src a 60m
Ls a lm 0.5u ic=0
Cl lm cl 3.17u ic={VOLTS}
Rcl cl 0 10m
Rd lm d 0.51
Cd d 0 9.5u ic={VOLTS}
Lb lm m0 {henry} ic=0
Rb m0 m 20m
Cp m c {pair} ic={rest}
Rc c 0 10m
{short}.options reltol=1e-3 method=gear
.tran 5e-9 5e-5 0 5e-9 uic
.end
"""
    return max(r[1] for r in box_input.run(text, "v(m)"))


def closing(henry: float, pair: float, damper: tuple[float, float] | None = None, ohms: float = 0.06) -> float:
    """The highest voltage when a contact closes on the empty pair."""
    return _highest(henry, pair, damper, 0.0, "", ohms)
