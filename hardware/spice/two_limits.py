"""The eye lamp's own limit (its sealed board) behind this box's limit of the 15 V: do they disturb each other, and how does it end?

The case that counts: the lamp's driver has failed and passes its 15 V straight on, so the 15 V carry the LED's whole current. The lamp's limit
holds at up to 1.305 A; the box's switch (TPS1H200A, 2000 / 1.65k) limits anywhere from 1.03 to 1.39 A and latches off after its delay.

SIMULATED with models of our own: both limits as an integrator with a clamp; the box's one takes 5 to 100 us to act, the lamp's 1 to 20 (neither
maker gives a figure); the driver's coil 10 to 100 uH and capacitor 10 to 1000 uF are UNKNOWN and swept. The bench has the last word.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class End:
    held: float  # A in the LED just before the box's switch opens, or at the end
    ripple: float  # A from peak to peak in the last quarter before that
    peak: float  # A in the LED
    dark: bool  # latched off
    lit_again: bool  # the current ever rises again after the latch; before that it only fades with the driver's capacitor


def run(box_limit: float, lamp_limit: float, box_us: float, lamp_us: float, henry: float, farad: float, latch_s: float = 0.151, stop: float = 0.02,
        dt: float = 0.2e-6) -> End:
    """The delay is shortened to 3/4 of `stop`: by then the currents have settled, and the time only shifts the end."""
    opens = stop * 0.75
    v = i = 0.0
    give = 0.0  # what the box's switch passes, A
    drop = 15.0  # V across the lamp limit's transistor
    since = None
    late, peak, least, again = [], 0.0, 1e9, False
    dark = False
    for k in range(int(stop / dt)):
        t = k * dt
        # the box's switch: up to its limit, else a 0.2 Ohm path
        want = 0.0 if dark else min(box_limit, max(0.0, (15.0 - v) / 0.2))
        give += (want - give) * min(1.0, dt / (box_us * 1e-6))
        limiting = not dark and give > 0.98 * box_limit
        since = since if dark else (since if since is not None else t) if limiting else None
        if since is not None and t - since > min(latch_s, opens):
            dark = True
        v = max(0.0, v + (give - i) / farad * dt)
        # the lamp's transistor: takes up voltage while the current is over its limit, gives it back below
        drop = min(15.0, max(0.3, drop + (i - lamp_limit) * 8.0 * dt / (lamp_us * 1e-6)))
        i = max(0.0, i + (v - 3.0 - 0.9 * i - drop) / henry * dt)  # an LED of 3.0 V and 0.7 Ohm, and 0.2 Ohm of wire
        peak = max(peak, i)
        if not dark and t > opens * 0.75:
            late.append(i)
        if dark:
            again = again or (t > since + min(latch_s, opens) + 1e-3 and i > least + 1e-3)
            least = min(least, i)
    return End(sum(late) / len(late), max(late) - min(late), peak, dark, again)
