"""A behavior camera plugged into a live socket: how far the lead and the camera's input capacitor swing over the supply.

Basler: "a maximum of 30 VDC must not be exceeded". It doesn't publish the capacitor, so 0.05 to 10 uF are tried, one that keeps its value and one
that loses it with voltage as TDK's 1 uF, 50 V, X7R does (a swing goes higher with that). The lead: 1 uH/m, 0.14 Ohm/m there and back (24 AWG; a
thinner one damps more). The switch lets through what the resistor allows and opens `trip` seconds after its limit was passed: TI says "typically less
than 1 us", so trip=None, a switch that never opens, is tried as well. SIMULATED, our own few lines and not ngspice: one loop, two equations.
"""

from __future__ import annotations

import math
import random

CAPACITORS = (0.05e-6, 0.1e-6, 0.2e-6, 0.3e-6, 0.5e-6, 1e-6, 3e-6, 10e-6)
#: V and what is left at it, TDK CGA4J3X7R1H105K125AE, 2020-01-13
CURVE = ((0, 1.0), (5, 0.96), (10, 0.84), (16, 0.66), (25, 0.44), (35, 0.30), (50, 0.20), (200, 0.20))


def left(v: float) -> float:
    """Against what it has at 24 V."""
    for (a, x), (b, y) in zip(CURVE, CURVE[1:]):
        if abs(v) <= b:
            return (x + (y - x) * (abs(v) - a) / (b - a)) / 0.46
    return 0.2 / 0.46


def peak(volts: float, ohms: float, meters: float, farads: float, trip: float | None, curved: bool, limit: float = 0.6, bounces: int = 0, seed: int = 1) -> float:
    """The highest voltage at the camera. With `bounces` the contact opens so many times, at any moment, while the camera draws 0.2 A."""
    henry, r = 1e-6 * meters, ohms + 0.05 + 0.14 * meters
    wave = math.sqrt(henry * farads)
    dt = min(5e-9, wave / 100)
    dice = random.Random(seed)
    i = v = top = 0.0
    for contact in range(bounces + 1):
        closed = dice.uniform(0.2, 6) * wave if contact < bounces else 12 * wave
        t = over = 0.0
        while t < closed:
            t += dt
            over += dt if over or i > limit else 0.0
            source = -0.8 if trip is not None and over > trip else volts
            i += (source - r * i - v) / henry * dt
            if source < 0 and i <= 0:
                break  # the switch is open and the lead is empty; it then starts again, slowly
            v += i / (farads * (left(v) if curved else 1)) * dt
            top = max(top, v)
        i, v = 0.0, max(0.0, v - 0.2 / farads * dice.uniform(0, 2e-6))
    return top


def highest(volts: float, ohms: float, meters: float, trip: float | None, **more) -> float:
    return max(peak(volts, ohms, meters, c, trip, curved, **more) for c in CAPACITORS for curved in (False, True))
