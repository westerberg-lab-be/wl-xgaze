"""What the limit board does (WELFARE ITEM 2), case by case, in ngspice: `limit.py` has the circuit and says what its models are.

    python3 hardware/spice/limit_runs.py drift     # how far the sealed limit moves (COMPUTED, no ngspice)
    python3 hardware/spice/limit_runs.py selftest  # between which limits I_LED must lie in the self-test (COMPUTED)
    python3 hardware/spice/limit_runs.py hold      # the limit held: levels, temperatures, driver's coil, damper, transistor
    python3 hardware/spice/limit_runs.py cases     # start, steps, plug, wrong LED, heat, self-test, the box's switch
    python3 hardware/spice/limit_runs.py window    # what passes the check of the LED; the proof resistor
    python3 hardware/spice/limit_runs.py rails     # a regulator fails while the lamp is lit: the light until the thyristor has it dark
    python3 hardware/spice/limit_runs.py bypass    # current that passes by the driver's measurement, or by the lamp's transistor
    python3 hardware/spice/limit_runs.py answers   # what a failing regulator puts on the plug to the main board
    python3 hardware/spice/limit_runs.py surge     # the LED's largest current for microseconds, the simulator's step halved until it no longer matters
    python3 hardware/spice/limit_runs.py pins      # highest and lowest voltage at every chip's pin when a lead is shorted and let go
    python3 hardware/spice/limit_runs.py faults F  # every single fault of every part, one by one; adds to F (json lines) and goes on where it stopped
    python3 hardware/spice/limit_runs.py table F   # docs/hardware/limit-faults.md from F

Light: this LED is taken to need 1.00 A for 65 W/m2, and the limit is sealed at 1.088 A (70.7). A wrong LED (M940L3) is taken at the worst figure of the first sums, 200 W/m2 per ampere.
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limit as lim  # noqa: E402
from limit import LIGHT, USUAL, Around, Fault, Led, Seal, Tol, between, deck, finely, laid, mean, run  # noqa: E402

LEVELS = (0.511, 0.653, 0.870, 1.088, 1.305)
LIGHT_PER_AMP, WRONG_PER_AMP = 65.0, 200.0
WRONG = Led(v10=2.25)
SHORT = Around(driver="both", short_at="PWL(0 0 0.4 0 0.400001 1)")
DOC = Path(__file__).resolve().parents[2] / "docs" / "hardware" / "limit-faults.md"


# ---------------------------------------------------------------- drift
def drift(amps: float, kelvin: float) -> dict[str, float]:
    """The sealed limit's movement in %, part by part, worst case, from the sheets' largest figures. Sealing takes every first error out."""
    volts = 0.075 * amps
    chosen = lim.r_limit(amps)
    top = 11e3 + chosen - 10e3
    return {"0.075 Ohm, 75 ppm/K": 75e-4 * kelvin, "INA299 gain, 10 ppm/K": 10e-4 * kelvin, "INA299 offset, 0.5 uV/K": 100 * 0.5e-6 * kelvin / volts,
            "REF3425, 6 ppm/K": 6e-4 * kelvin, "threshold's resistors, 25 ppm/K apart both ways": 50e-4 * kelvin * top / (top + 10e3),
            "OPA192 offset, 0.5 uV/K": 100 * 0.5e-6 * kelvin / (20 * volts), "TLV9062 offset, 2 uV/K": 100 * 2e-6 * kelvin / 2.3,
            "INA299's error with the LED's voltage (80 dB, 0.6 V)": 100 * 0.6 * 10 ** (-80 / 20) / volts}


OFF = 0.015  # V, the last step: level 0 and FULL high may read this much over the zero; a sound board stays within the two readings' 12.9 mV and what is left of the light after 20 ms (0.4 mV SIMULATED)
TEST_LIGHT = 10.0  # W/m2 the driver is asked for in the self-test (a proposal; 5 is computed too)
SEALED_LIGHT = 70.7  # W/m2 at the sealed current


@dataclass(frozen=True)
class Reader:
    """The main board's end of I_LED, at its worst: 1 k here, 100 k to 0 V and 10 k there, then the controller's input. Its sheet promises 100 k at least, 1 uA of leakage at most and 9 effective bits.
    Step and nonlinearity count in full on each reading, so twice on a difference: the main board's builder's rule, since the maker publishes no linearity."""

    input_ohm: float = 100e3
    leak: float = 1e-6
    step: float = 3.3 / 512
    settled: float = 0.99  # of the difference; the main board's builder promises it

    @property
    def share(self) -> tuple[float, float]:
        """The least and the most of this board's voltage that arrives."""
        behind = 10e3 + self.input_ohm
        node = 1 / (1 / 100e3 + 1 / behind)
        return node / (1e3 + node) * self.input_ohm / behind, 100 / 101

    @property
    def apart(self) -> float:
        """On a difference of two readings."""
        return 2 * self.step

    @property
    def shift(self) -> float:
        """The leakage's, on each reading alike: gone from the difference."""
        return self.leak * 11e3


def selftest(amps: float = 1.088, kelvin: float = 35.0, asked: float = TEST_LIGHT, reader: Reader = Reader()) -> dict[str, float]:
    """The self-test judged by a DIFFERENCE, V as the main board's program reads it: I_LED in the test less I_LED just before, both with FULL low and the LED's 1 mA flowing. COMPUTED, every part at
    its sheet's worst and all errors the same way; `kelvin` from the 25 C at which offsets are given (5 to 60 C: 35).
    `low` to `high`: a sound board. `dead`: the least with a transistor shorted through, or any dead limiter, the driver giving 10 % less than told;
    a sound board reads at least this too when the same light is asked for again with FULL high. `no current`: the most when the test's light never
    flows. `zero low`, `zero high`: what the first reading may be on a sound board. `amps`: the current held in the test, `board`: the difference at this board's own output, without errors."""
    top = 1e3 + lim.r_limit(amps)
    ref, foot = 2.5, 2.5 * 8.66 / 108.66
    want = (ref - foot) * 20 / 1020 * 10e3 / (10e3 + top - 1e3) / 20 / 0.075  # A: THR_TOP pulled down through 20 Ohm, then the threshold's own divider
    still = 1.02e-3  # A, through 12.4 k; it is in both readings, and in what the limiter holds
    per_amp = 20 * 0.075
    ina = 150e-6 + 0.5e-6 * kelvin + 0.6 * 10 ** (-80 / 20)  # V at an INA299's input: offset, its drift, the LED's voltage
    off_amps = 0.04 * want + (ina + (25e-6 + 0.5e-6 * kelvin) / 20) / 0.075  # 1 % resistors, the shunt; the limiter's amplifiers
    # The measuring chip's own offset cancels, but for what the LED's higher voltage does to it: under 2.5 V its sheet promises 65 dB only. 0.25 V more in the test, 0.45 with a dead limiter
    moved = 20 * 10 ** (-65 / 20)
    small, big = reader.share
    past = small * reader.settled
    through = 0.9 * amps * asked / SEALED_LIGHT
    once = 20 * ina + 2e-3 + 2e-6 * kelvin + 0.003 * foot + 0.1 * per_amp * still  # one reading's: here offsets count in full; TLV9062 1.6 mV and 2 uV/K, its divider
    return {"amps": want, "board": per_amp * (want - still),
            "low": past * (per_amp * 0.98 * (want - off_amps - still) - moved * 0.25) - reader.apart, "high": big * (per_amp * 1.02 * (want + off_amps - still) + moved * 0.25) + reader.apart,
            "dead": past * (per_amp * 0.98 * through - moved * 0.45) - reader.apart, "no current": big * moved * 0.25 + reader.apart,
            # light that level 0 leaves on and the last step does not see: the zero held it at the test's limit, and the last reading may be as much off as may be
            "unseen": want + off_amps + (reader.apart + OFF) / (past * per_amp * 0.98),
            "zero low": small * (foot + per_amp * still - once) - reader.shift - reader.step, "zero high": big * (foot + per_amp * still + once) + reader.shift + reader.step}


def tested(parts: dict, amps: float = 1.088, asked: float = TEST_LIGHT, faults: tuple = (), wait: float = 0.25, stuck: float = 0.0, deaf: bool = False) -> dict[str, float]:
    """The self-test in ngspice, as the page gives it: FULL low; zero read; the test's light for 6 ms (`held`); level 0 for `wait`; FULL high; the same light for 6 ms again (`through`); level 0, read 20 ms later (`off`).
    Differences to the zero, V at this board's output; light's peaks in A.
    The wait lets the damper empty: the driver, held back, has charged it to 13 V. FULL let go too early sends that through the LED (0.92 A for a moment after 20 ms, SIMULATED; the limiter still holds)."""
    on = 0.9 * amps * asked / SEALED_LIGHT if faults else amps * asked / SEALED_LIGHT
    a, b, c = 0.48, 0.486 + wait, 0.486 + wait + 0.005
    s = stuck * amps / SEALED_LIGHT  # W/m2 that the driver gives at level 0; `deaf`: always that, whatever it is told
    on = s if deaf else on + s
    level = f"PWL(0 {s} {a} {s} {a + 1e-4} {on} {a + 6e-3} {on} {a + 6.1e-3} {s} {c} {s} {c + 1e-4} {on} {c + 6e-3} {on} {c + 6.1e-3} {s})"
    w = run(deck(parts, Around(level=level, full=f"PWL(0 3.3 0.45 3.3 0.4501 0 {b} 0 {b + 1e-4} 3.3)"), Seal(amps), c + 0.03, faults=faults), *USUAL)
    zero = mean(w, "v(i_led)", 0.465, 0.479)
    peak = lambda x, y: max(between(w, LIGHT, x, y))  # noqa: E731
    return {"zero": zero, "held": mean(w, "v(i_led)", a + 3e-3, a + 6e-3) - zero, "through": mean(w, "v(i_led)", c + 3e-3, c + 6e-3) - zero, "off": mean(w, "v(i_led)", c + 0.026, c + 0.029) - zero, "before FULL": mean(w, "v(i_led)", b - 2e-3, b) - zero,
            "asked": on, "peak in the test": peak(a, b), "peak at FULL's end": peak(b, c), "peak after": peak(c, c + 0.02)}


# ---------------------------------------------------------------- peaks count only once the simulator's step no longer matters
STEPS = (40e-9, 20e-9, 10e-9, 5e-9, 2.5e-9, 1.25e-9)


def settled(circuit, events: tuple[float, ...], signals: tuple[str, ...], extremes, allowed) -> tuple[dict, float | None, dict]:
    """Halves the largest step after each event until no figure moves by more than allowed(name, value). (figures, the step they hold for or None, the last run)."""
    before: dict = {}
    for h in STEPS:
        w = run(circuit(finely(events, h)), *signals, timeout=90)
        now = extremes(w)
        if before and all(abs(now[k] - before[k]) <= allowed(k, now[k]) for k in now):
            return now, h, w
        before = now
    return now, None, w


# ---------------------------------------------------------------- the limit held
def hold(parts: dict) -> list[dict]:
    """A driver at 92 % of the limit shorts right through, behind a box switch strong enough not to act: the limiter alone."""
    jobs = []
    for amps in LEVELS:
        base = replace(SHORT, box_limit=3.0, amps=0.92 * amps)
        for temp in (5, 27, 60):
            jobs.append((f"{amps} A, {temp} C", replace(base, led=Led(temp=temp)), Seal(amps), {"temp": temp}))
        for henry in (4.7e-6, 100e-6):
            for farad in (0.1e-6, 10e-6):
                jobs.append((f"{amps} A, coil {henry * 1e6:g} uH, {farad * 1e6:g} uF", replace(base, henry=henry, farad=farad), Seal(amps), {}))
        for vth in (2.5, 4.5):
            jobs.append((f"{amps} A, transistor opens at {vth} V", base, Seal(amps), {"vth": vth}))
        jobs.append((f"{amps} A, damper at 24 uF each", base, Seal(amps), {"damper": 0.51}))
        jobs.append((f"{amps} A, one damper gone", base, Seal(amps), {"faults": (Fault("open", "C101", ("1",)),)}))
        jobs.append((f"{amps} A, leads of 1 uH", replace(base, cable=1e-6), Seal(amps), {}))

    def go(job: tuple) -> dict:
        name, around, seal, extra = job
        w = run(deck(parts, around, seal, 0.55, **extra), *USUAL)
        late = between(w, LIGHT, 0.53, 0.55)
        over = [t for t, v in zip(w["t"], w[LIGHT]) if t > 0.4 and v > 1.02 * seal.amps]
        return {"case": name, "want": seal.amps, "held": mean(w, LIGHT, 0.53, 0.55), "ripple": max(late) - min(late), "peak": max(between(w, LIGHT, 0.4, 0.55)),
                "over_us": (over[-1] - 0.4) * 1e6 if over else 0.0}
    return every(go, jobs)


# ---------------------------------------------------------------- cases
JOIN = "Vrk rk 0 PWL(0 0 0.5 0 0.500001 1)\n.model gone sw(vt=0.5 vh=0.1 ron=20m roff=1e9)\n"  # a switch closed by _close at 0.5 s
CASES = {
    "start at the highest level": (Around(), {}),
    "the driver asks for 1.6 A": (Around(amps=1.6), {}),
    "level 0.02 A, then a step to 1.0": (Around(level="PWL(0 0.02 0.5 0.02 0.50001 1)"), {}),
    "driver shorted through at 0.4 s, box's switch at 1.03 A": (replace(SHORT, box_limit=1.03), {}),
    "the same, box's switch at 1.39 A": (replace(SHORT, box_limit=1.39), {}),
    "driver shorted before switching on": (Around(driver="both", short_at="PWL(0 1)", box_limit=1.39), {}),
    "self-test: FULL low from 0.5 s": (Around(full="PWL(0 3.3 0.5 3.3 0.501 0)"), {}),
    "wrong LED": (Around(led=WRONG), {}),
    "wrong LED, warm (60 C)": (Around(led=replace(WRONG, temp=60)), {}),
    "no LED": (Around(led=None), {}),
    "right LED still warm (55 C)": (Around(led=Led(temp=55)), {}),
    "plug pulled at 0.5 s, back at 0.6 s": (Around(plug="PWL(0 1 0.5 1 0.50001 0 0.6 0 0.60001 1)"), {}),
    "the same at level 0": (Around(level="PWL(0 0)", plug="PWL(0 1 0.5 1 0.50001 0 0.6 0 0.60001 1)"), {}),
    "level 0, plug away for 0.6 s": (Around(level="PWL(0 0)", plug="PWL(0 1 0.5 1 0.50001 0 1.1 0 1.10001 1)"), {"stop": 1.3}),
    "LED plugged in after switching on": (Around(plug="PWL(0 0 0.6 0 0.60001 1)"), {}),
    "too hot for 0.1 s at 0.5 s": (Around(hot="PWL(0 0 0.5 0 0.501 1 0.6 1 0.601 0)"), {}),
    "no CLEAR after power came on": (Around(clear="0"), {}),
    "the transistor's tab too hot at 0.5 s, cool again at 0.6 s": (Around(tab_hot="PWL(0 0 0.5 0 0.501 1 0.6 1 0.601 0)"), {}),
    "the sensor's signal wire touches the tab at 0.5 s": (Around(bench=JOIN + "St led_drv tab_hot rk 0 gone\n"), {}),
    "the sensor's 0 V wire touches the tab at 0.5 s": (Around(bench=JOIN + "St led_drv 0 rk 0 gone\n"), {}),
    "signal wire on the tab from the start, driver shorted": (Around(driver="both", short_at="PWL(0 1)", bench="Rt led_drv tab_hot 0.05\n"), {}),
    "signal wire on the tab at 0.5 s, driver shorted since 0.4 s": (replace(SHORT, bench=JOIN + "St led_drv tab_hot rk 0 gone\n"), {}),
    "0 V wire on the tab from the start, driver shorted": (Around(driver="both", short_at="PWL(0 1)", bench="Rt led_drv 0 0.05\n"), {}),
    "the tab's sensor never fitted": (Around(tab_hot="1000"), {}),
    "CLEAR while the lamp is on, after heat": (Around(hot="PWL(0 0 0.5 0 0.501 1 0.55 1 0.551 0)", clear="PWL(0 0 6m 0 6.1m 3.3 9m 3.3 9.1m 0 0.6 0 0.601 3.3 0.7 3.3 0.701 0)"), {}),
    "J1-1 off for 0.1 s at 0.5 s": (Around(j1="PWL(0 0 12m 0 12.1m 1 0.5 1 0.5001 0 0.6 0 0.6001 1)"), {"stop": 1.6}),
    "J1-1 off for 1 s at 0.5 s": (Around(j1="PWL(0 0 12m 0 12.1m 1 0.5 1 0.5001 0 1.5 0 1.5001 1)"), {"stop": 2.0}),
    "15 V rises to 24 V at 0.5 s, driver healthy": (Around(volts=24.0, sag="PWL(0 -9 0.5 -9 0.51 0)"), {}),
    "15 V rises to 24 V, driver shorts at 0.7 s": (Around(volts=24.0, sag="PWL(0 -9 0.5 -9 0.51 0)", driver="both", short_at="PWL(0 0 0.7 0 0.700001 1)", box_limit=3.0), {}),
    "15 V at 24 V from the start, wrong LED": (Around(volts=24.0, led=WRONG), {}),
    "10.5 V gone for 50 ms at 0.5 s": (Around(bench="Vgone gone 0 PWL(0 0 0.5 0 0.5001 1 0.55 1 0.5501 0)\nSgone p10v5 0 gone 0 rail\n.model rail sw(vt=0.5 vh=0.1 ron=0.5 roff=1e8)\n"), {}),
    "15 V at 14.25": (Around(volts=14.25), {}),
    "15 V at 15.75": (Around(volts=15.75), {}),
}


def case(parts: dict, name: str) -> dict:
    around, extra = CASES[name]
    extra = dict(extra)
    stop = extra.pop("stop", 0.9)
    w = run(deck(parts, around, Seal(), stop, **extra), *USUAL)
    good = [t for t, v in zip(w["t"], w["v(led_good)"]) if v > 1.6]
    return {"case": name, "peak": max(w[LIGHT]), "end": mean(w, LIGHT, stop - 0.05, stop), "first_ok": min(good, default=None), "ok": w["v(led_good)"][-1] > 1.6, "cool": w["v(hot_ok)"][-1] > 1.6,
            "holds": w["v(led_limit_hold_n_x)"][-1] < 1, "over": w["v(over_n)"][-1] < 1, "j1": w["v(e15v_sw)"][-1], "i_led": mean(w, "v(i_led)", stop - 0.05, stop), "w": w}


# ---------------------------------------------------------------- the window
def window(parts: dict) -> list[dict]:
    """For five LEDs, each with its own two resistors: what a resistor or an LED reads (twice HALF), and whether it lights."""
    out = []
    for own in (2.45, 2.50, 2.55, 2.60, 2.65):
        # as a person seals it: own value read on this board with both currents flowing; the lower limit far up, so that it stays dark (over 5 V its resistor would be negative)
        w = run(deck(parts, Around(led=Led(v10=own), j1="PWL(0 0 12m 0 12.1m 1)"), Seal(low=4.9), 0.16), *USUAL)
        read = 2 * w["v(half)"][-1]
        seal = Seal(low=read - 0.125, high=read + 0.150)
        for name, around in ([(f"{o} Ohm", Around(ohms=o)) for o in (187, 191, 205, 221)] + [("the LED itself", Around(led=Led(v10=own))), ("the LED, 30 K warmer", Around(led=Led(v10=own, temp=55))),
                             ("the LED, 20 K colder", Around(led=Led(v10=own, temp=5))), ("a wrong LED, 2.25 V", Around(led=WRONG)), ("a wrong LED, 2.325 V", Around(led=Led(v10=2.325)))]):
            for volts in (14.25, 15.0, 15.75):
                v = run(deck(parts, replace(around, volts=volts, level="0"), seal, 0.3), *USUAL)
                early = [h for t, h in zip(v["t"], v["v(half)"]) if t < 0.15]
                out.append({"own": own, "read": read, "low": seal.low, "what": name, "volts": volts, "reads": 2 * early[-1], "lights": v["v(led_good)"][-1] > 1.6})
    return out


# ---------------------------------------------------------------- the chips' pins
# absolute limits by the sheets named in docs/hardware/limit-parts.md: pin -> (lowest, highest); "vcc" is that chip's supply net
PINS = {
    "INA299": {"3": (-12, 85), "4": (-12, 85), "5": (-0.3, "vcc+0.3"), "1": (-0.3, "vcc+0.3"), "6": (-0.3, 13.2)},
    "INA301": {"8": (-0.3, 40), "7": (-0.3, 40), "3": (-0.3, "vcc+0.3"), "6": (-0.3, 6), "1": (-0.3, 6)},
    "OPA192": {"3": (-0.5, "vcc+0.5"), "4": (-0.5, "vcc+0.5"), "1": (-0.5, "vcc+0.5"), "5": (-0.3, 40)},
    "REF3425T": {"4": (-0.3, 13), "6": (-0.3, 5.5)},
    "TPS7A4901": {"8": (-0.3, 36), "5": (-0.3, 36), "1": (-0.3, 33), "2": (-0.3, 2)},
    "TLV1704": {p: (-0.5, "vcc+0.5") for p in ("4", "5", "6", "7", "8", "9", "10", "11")} | {"3": (-0.3, 40)},
    "TLV1702": {p: (-0.5, "vcc+0.5") for p in ("2", "3", "5", "6")} | {"8": (-0.3, 40)},
    "MCR08B": {"3": (-5, 0.35)},  # not its limit: half of what fires it at 25 C, so that it does not fire by itself when hot
    "TLV9062": {"3": (-0.5, "vcc+0.5"), "5": (-0.5, "vcc+0.5"), "8": (-0.3, 6)},
    "TMP302": {"5": (-0.3, 4), "3": (-0.5, 4)},
    "SN74LVC2G17": {"1": (-0.5, 6.5), "3": (-0.5, 6.5), "5": (-0.5, 6.5)},
    "SN74LVC1G74": {"2": (-0.5, 6.5), "1": (-0.5, 6.5), "6": (-0.5, 6.5), "8": (-0.5, 6.5)},
}
VCC = {"INA299": "6", "INA301": "1", "OPA192": "5", "TLV1704": "3", "TLV1702": "8", "TLV9062": "8"}
FETS = {"AO3400A": (30, 12), "AO3401A": (30, 12), "IXTP15N50L2": (500, 20)}  # drain-source, gate-source


def _short(node: str, to: str = "0", ohm: str = "20m") -> str:
    """Dead short at 0.4 s, let go at 0.45 s, both within 100 ns."""
    return f"Vpin pin_on 0 PWL(0 0 0.4 0 0.4000001 1 0.45 1 0.4500001 0)\nSpin {node} {to} pin_on 0 pins\n.model pins sw(vt=0.5 vh=0.1 ron={ohm} roff=1e8)\n"


CUT = "PWL(0 0 0.4 0 0.4000005 1 0.401 1 0.4010005 0 0.45 0 0.4500001 1 0.451 1 0.4510005 0)"  # nothing for 1 ms, at the short and at its end


def pin_cases() -> dict[str, Around]:
    """Each short twice: the main board's switch goes on feeding its limit, and it lets go entirely for a millisecond."""
    fed = _pin_cases()
    return fed | {f"{k}, the switch off for 1 ms": replace(a, cut=CUT) for k, a in fed.items() if "shorted" in k}


def _pin_cases() -> dict[str, Around]:
    # the main board's own capacitor stands at its end of each lead, and its switch may let 100 A through for a microsecond (10 uF behind the short's lead)
    full = Around(cable=3e-6, box_limit=1.39)
    return {
        "LED's lead shorted at its far end, pair together": replace(full, bench=_short("far_a", "led_k")),
        "LED plus shorted to 0 V": replace(full, bench=_short("far_a")),
        "LED plus shorted, driver shorted through": replace(full, driver="both", bench=_short("far_a")),
        "driver's 15 V shorted": replace(full, bench=_short("drv_in")),
        "driver's plus shorted to 0 V": replace(full, bench=_short("drv_out")),
        "main cable: J1-1 shorted": replace(full, bench=_short("j1_m")),
        "main cable: J1-3 shorted": replace(full, bench=_short("latch_m")),
        "main cable: J1-3 shorted, let go into 100 A": replace(full, bench=_short("latch_m") + "Csurge latch_m sur 10u\nRsurge sur 0 5m\n"),
        "the main cable's 15 V, both contacts, at -3.5 V for 10 us": replace(full, bench="Vneg neg 0 -3.5\nVpin pin_on 0 PWL(0 0 0.4 0 0.4000001 1 0.40001 1 0.4000101 0)\nSp1 j1_m neg pin_on 0 pins\n"
                                                                             "Sp2 latch_m neg pin_on 0 pins\n.model pins sw(vt=0.5 vh=0.1 ron=50m roff=1e8)\n"),
        "the same at +19.1 V for 50 us": replace(full, bench="Vneg neg 0 19.1\nVpin pin_on 0 PWL(0 0 0.4 0 0.4000001 1 0.40005 1 0.4000501 0)\nSp1 j1_m neg pin_on 0 pins\n"
                                                   "Sp2 latch_m neg pin_on 0 pins\n.model pins sw(vt=0.5 vh=0.1 ron=50m roff=1e8)\n"),
        "LED's plug pulled at the highest level": replace(full, plug="PWL(0 1 0.4 1 0.40000001 0)"),
        "J1 pulled at the highest level": replace(full, j1="PWL(0 0 12m 0 12.1m 1 0.4 1 0.4000001 0)"),
    }


def surge(parts: dict) -> list[dict]:
    """The LED's largest current, and how long it is over 1.02 of the limit, when the driver shorts through or a plug meets a charged board: only what the step no longer moves."""
    pulled = "PWL(0 1 0.4 1 0.4000001 0 0.45 0 0.4500001 1)"
    jobs = [(f"driver shorts, {amps} A, {1e6 * henry:g} uH, leads {1e6 * cable:g} uH", replace(SHORT, box_limit=3.0, amps=0.92 * amps, henry=henry, cable=cable), amps, (0.4,))
            for amps in (0.511, 1.088, 1.305) for henry, cable in ((33e-6, 0.0), (4.7e-6, 1e-6))]
    jobs += [("plug away 50 ms and back, highest level, leads 1 uH", Around(plug=pulled, cable=1e-6), 1.088, (0.4, 0.45)), ("the same at 1.305 A", Around(plug=pulled, cable=1e-6, amps=1.2), 1.305, (0.4, 0.45))]

    def go(job: tuple) -> dict:
        name, around, amps, events = job
        kept, more = laid(parts, NEAR)

        def extremes(w: dict) -> dict:
            last = events[-1]
            at = [(t, v) for t, v in zip(w["t"], w[LIGHT]) if t >= last]
            over = [(b[0] - a[0], (a[1] + b[1]) / 2) for a, b in zip(at, at[1:]) if a[1] > 1.02 * amps]
            return {"peak": max(v for _, v in at), "over_us": 1e6 * sum(dt for dt, _ in over), "charge_mC": 1e3 * sum(dt * v for dt, v in over)}
        got, h, _ = settled(lambda fine: deck(kept, replace(around, bench=around.bench + more + fine), Seal(amps), events[-1] + 0.02, max_step=5e-5), events, (LIGHT,), extremes,
                            lambda k, v: max(0.01 * abs(v), {"peak": 0.005, "over_us": 0.5, "charge_mC": 0.001}[k]))
        return {"case": name, "step_ns": h and round(h * 1e9, 3), **got}
    return every(go, jobs)


def _close(a: str, b: str, name: str) -> str:
    """A switch that joins two nodes at 0.5 s."""
    return f"S{name} {a} {b} rk 0 gone\n"


RAIL_FAULTS = {"10.5 V: divider's lower resistor shorted": _close("v10_fb", "0", "rf"), "10.5 V: regulator's transistor shorted": _close("e15v_in", "p10v5", "rf"),
               "3.3 V: divider's lower resistor shorted": _close("v33_fb", "0", "rf"), "3.3 V: regulator's transistor shorted": _close("e15v_in", "p3v3", "rf")}


def rails(parts: dict) -> list[dict]:
    """A regulator fails at 0.5 s while the lamp stands at 65 W/m2: the light afterwards, the thyristor's and the fuse's current. With "lost" the output of the limiter's amplifier stands at the 15 V as well: the worst that a
    spoiled chip could do."""
    jobs = [(n, x, volts, fuse, lost) for n, x in RAIL_FAULTS.items() for volts, fuse, lost in ((15.0, (9.55, 8.0), False), (15.0, (16.7, 8.0), False), (24.0, (9.55, 8.0), False), (15.0, (16.7, 8.0), True), (24.0, (9.55, 8.0), True))]

    def go(job: tuple) -> dict:
        name, lines, volts, fuse, lost = job
        bench = "Vrk rk 0 PWL(0 0 0.5 0 0.500001 1)\n.model gone sw(vt=0.5 vh=0.1 ron=0.3 roff=1e9)\n" + lines + (_close("e15v_fwd", "ea_out", "lost") if lost else "")
        before, held = None, None
        for k in range(5):  # every step halved until nothing moves: the short ones after the fault, and the longest of all
            w = run(deck(parts, Around(volts=volts, fuse=fuse, bench=bench + finely((0.5,), STEPS[0] / 2 ** k)), Seal(), 0.8, max_step=1e-4 / 2 ** k), *USUAL, "i(Vfuse)", "i(Vscr1)", timeout=90)
            late = [(t, v) for t, v in zip(w["t"], w[LIGHT]) if t >= 0.5]
            pieces = [(b[0] - a[0], (a[1] + b[1]) / 2) for a, b in zip(late, late[1:])]
            now = {"dark_after_ms": 1e3 * (max((t for t, v in late if v > DARK), default=0.5) - 0.5), "peak_A": max(v for _, v in late), "over_71.4_ms": 1e3 * sum(dt for dt, v in pieces if v * LIGHT_PER_AMP > 71.4),
                   "dose_over_level_mJ_m2": 1e3 * LIGHT_PER_AMP * sum(dt * (v - 1.0) for dt, v in pieces if v > 1.0), "scr_A": max(w["i(Vscr1)"]), "rail10": max(w["v(p10v5)"]), "rail33": max(w["v(p3v3)"])}
            if before and all(abs(now[x] - before[x]) <= max(0.01 * abs(now[x]), {"dark_after_ms": 0.05, "over_71.4_ms": 0.002, "dose_over_level_mJ_m2": 0.1, "scr_A": 0.1}.get(x, 0.05)) for x in now):
                held = k
                break
            before = now
        return {"case": name, "volts": volts, "fuse": fuse[0], "lost": lost, **{k: round(v, 3) for k, v in now.items()}, "end_W_m2": round(mean(w, LIGHT, 0.75, 0.8) * LIGHT_PER_AMP, 3),
                "fuse_A": round(max(w["i(Vfuse)"]), 2), "scr_I2t": round(sum((b - a) * v * v for a, b, v in zip(w["t"], w["t"][1:], w["i(Vscr1)"])), 4),
                "step_ns": None if held is None else 40 / 2 ** held}
    return every(go, jobs)




def bypass(parts: dict) -> list[dict]:
    """What lets the current pass by one of the two that measure it, at 0.5 s: the transistor shorted (then only the driver's own limit holds), LED minus on 0 V (then only this board's). The light above 71.4 W/m2, and its dose."""
    q = next(f for f in single_faults(parts) if str(f) == "Q101 short 2-3")
    later = "PWL(0 0 0.5 0 0.500001 1)"
    jobs = [("transistor shorts, driver healthy", Around(bench=JOIN + _close("led_drv", "led_s", "q")), ())]
    jobs += [(f"transistor shorted before, now the driver shorts too; the box's switch at {x} A", Around(driver="both", short_at=later, box_limit=x), (q,)) for x in (1.21, 1.39)]
    jobs += [(f"driver shorted since the start, now the transistor dies of it, shorted; the box's switch at {x} A", replace(SHORT, short_at="PWL(0 1)", box_limit=x, bench=JOIN + _close("led_drv", "led_s", "q")), ()) for x in (1.21, 1.39)]
    jobs += [("transistor shorted before, now the driver regulates to a wrong 1.2 A", Around(level="PWL(0 1 0.5 1 0.500001 1.2)"), (q,))]
    jobs += [(f"{net} touches the LED's plus, level {x} A", Around(level=f"PWL(0 {x})", bench=JOIN + _close(net, "led_a", "w")), ()) for net in ("e15v_sw", "e15v_latch") for x in (1.0, 0.02)]
    jobs += [(f"LED minus meets 0 V, level {x} A, {v:g} V", Around(volts=v, level=f"PWL(0 {x})", bench=JOIN + _close("led_k", "0", "k")), ()) for x, v in ((1.0, 15.0), (0.5, 15.0), (1.0, 24.0))]
    jobs += [("LED minus on 0 V from the start", Around(bench="Rk0 led_k 0 20m\n"), ()), ("LED minus on 0 V from the start, a wrong LED", Around(led=WRONG, bench="Rk0 led_k 0 20m\n"), ())]

    def go(job: tuple) -> dict:
        name, around, broken = job
        before, held = None, None
        for k in range(5):
            w = run(deck(parts, replace(around, bench=around.bench + finely((0.5,), STEPS[0] / 2 ** k)), Seal(), 0.85, max_step=1e-4 / 2 ** k, faults=broken), *USUAL, timeout=90)
            late = [(t, v) for t, v in zip(w["t"], w[LIGHT]) if t >= 0.5]
            pieces = [(b[0] - a[0], (a[1] + b[1]) / 2) for a, b in zip(late, late[1:])]
            now = {"peak_A": max(v for _, v in late), "over_71.4_ms": 1e3 * sum(dt for dt, v in pieces if v * LIGHT_PER_AMP > 71.4), "over_1.5_A_ms": 1e3 * sum(dt for dt, v in pieces if v > 1.5),
                   "dose_over_level_mJ_m2": 1e3 * LIGHT_PER_AMP * sum(dt * (v - 1.0) for dt, v in pieces if v > 1.0), "end_A": mean(w, LIGHT, 0.80, 0.85)}
            if before and all(abs(now[x] - before[x]) <= max(0.01 * abs(now[x]), {"peak_A": 0.01, "over_71.4_ms": 0.002, "over_1.5_A_ms": 0.002, "dose_over_level_mJ_m2": 0.1, "end_A": 0.002}[x]) for x in now):
                held = k
                break
            before = now
        return {"case": name, **{k: round(v, 4) for k, v in now.items()}, "end_W_m2": round(now["end_A"] * (WRONG_PER_AMP if around.led is WRONG else LIGHT_PER_AMP), 2),
                "hold_n": round(mean(w, "v(led_limit_hold_n_x)", 0.80, 0.85), 2), "i_led_V": round(mean(w, "v(i_led)", 0.80, 0.85), 3),
                "step_ns": None if held is None else 40 / 2 ** held}
    return every(go, jobs)


def answers(parts: dict) -> list[dict]:
    """The highest voltage on each contact of J2, and how long it is over 3.6 V, when a regulator of this board fails; the main board's resistors to 0 V are there, its clamps are not."""
    lines = ("i_led", "led_limit_thr", "led_limit_over_n", "led_limit_hold_n", "led_ok", "led_limit_hot_n", "led_limit_clear", "led_limit_full")
    jobs = [(n, x, v) for n, x in RAIL_FAULTS.items() for v in (15.0, 24.0)]

    def go(job: tuple) -> dict:
        name, more, volts = job
        before, held = None, None
        for k in range(5):
            w = run(deck(parts, Around(volts=volts, fuse=(9.55, 8.0), bench=JOIN.replace("20m", "0.3") + more + finely((0.5,), STEPS[0] / 2 ** k)), Seal(), 0.8, max_step=1e-4 / 2 ** k),
                    *USUAL, *(f"v({x})" for x in lines), timeout=90)
            now = {}
            for x in lines:
                late = [(t, v) for t, v in zip(w["t"], w[f"v({x})"]) if t >= 0.5]
                now[x] = (max(v for _, v in late), 1e3 * sum(b[0] - a[0] for a, b in zip(late, late[1:]) if a[1] > 3.6), late[-1][1])
            if before and all(abs(now[x][0] - before[x][0]) <= max(0.05, 0.01 * now[x][0]) and abs(now[x][1] - before[x][1]) <= max(0.005, 0.02 * now[x][1]) for x in lines):
                held = k
                break
            before = now
        return {"case": name, "volts": volts, "step_ns": None if held is None else 40 / 2 ** held, **{x: tuple(round(v, 3) for v in now[x]) for x in lines}}
    return every(go, jobs)


NEAR = 5.0  # mm of track between clamp and capacitor, and again between capacitor and pin: the layout's longest


def pins(parts: dict, near: float = NEAR) -> list[dict]:
    """Per chip pin the lowest and highest voltage over all cases, from 5 ms before to the end, against its limits, with the tracks in; the step halved until nothing moves."""
    parts, tracks = laid(parts, near)
    watch = {(r, p): lim.nn(d.pins[p]) for r, d in parts.items() for p in PINS.get(d.sym, {}) if p in d.pins}
    fets = [r for r, d in parts.items() if d.mpn in FETS]
    watch |= {("SCR1", "3"): "crow_g"}
    nets = sorted({n for n in watch.values() if n != "0"} | {lim.nn(n) for r in fets for n in parts[r].pins.values()} - {"0"} | {lim.nn(d.pins[VCC[d.sym]]) for r, d in parts.items() if d.sym in VCC})
    tight = {n for (r, p), n in watch.items() if isinstance(PINS[parts[r].sym][p][1], (int, float)) and PINS[parts[r].sym][p][1] <= 7}
    worst: dict = {}

    def go(item: tuple) -> tuple:
        name, around = item

        def extremes(w: dict) -> dict:
            span = [i for i, t in enumerate(w["t"]) if t > 0.395]
            return {(n, f.__name__): f(w[f"v({n})"][i] for i in span) for n in nets for f in (min, max)}
        _, h, w = settled(lambda fine: deck(parts, replace(around, bench=around.bench + tracks + fine), Seal(1.305), 0.5, max_step=5e-5), (0.4, 0.40001, 0.45), (LIGHT, *(f"v({n})" for n in nets)),
                          extremes, lambda k, v: 0.05 if k[0] in tight else 0.5)
        return f"{name} (step {h * 1e9:g} ns)" if h else f"{name} (NOT SETTLED)", w
    for name, w in every(go, list(pin_cases().items())):
        span = [i for i, t in enumerate(w["t"]) if t > 0.395]
        for (r, p), net in watch.items():
            if net == "0":
                continue
            d = parts[r]
            low, high = PINS[d.sym][p]
            v = w[f"v({net})"]
            if isinstance(high, str):
                vcc = w[f"v({lim.nn(d.pins[VCC[d.sym]])})"]
                room = min(vcc[i] + float(high[3:]) - v[i] for i in span)
            else:
                room = high - max(v[i] for i in span)
            for key, val, better in (("low", min(v[i] for i in span), min), ("high", max(v[i] for i in span), max), ("room", room, min)):
                old = worst.setdefault((r, p), {}).get(key)
                if old is None or better(val, old[0]) == val != old[0]:
                    worst[(r, p)][key] = (val, name)
        for r in fets:
            g, d_, s = ((lim.nn(parts[r].pins[k])) for k in (("1", "2", "3") if parts[r].sym == "Q_NMOS_GDS" else ("1", "3", "2")))
            at = {n: (w[f"v({n})"] if n != "0" else [0.0] * len(w["t"])) for n in (g, d_, s)}
            for key, a, b in (("vds", d_, s), ("vgs", g, s)):
                val = max(abs(at[a][i] - at[b][i]) for i in span)
                if val > worst.setdefault((r, key), {}).get("high", (0, ""))[0]:
                    worst[(r, key)]["high"] = (val, name)
    rows = []
    for (r, p), k in sorted(worst.items()):
        d = parts[r]
        if p in ("vds", "vgs"):
            rows.append({"ref": r, "part": d.mpn, "pin": p, "limit": (None, FETS[d.mpn][p == "vgs"]), "low": None, "high": k["high"], "room": (FETS[d.mpn][p == "vgs"] - k["high"][0], "")})
        else:
            rows.append({"ref": r, "part": d.mpn, "pin": p, "net": d.pins[p], "limit": PINS[d.sym][p], "low": k["low"], "high": k["high"], "room": k["room"]})
    return rows


# ---------------------------------------------------------------- every single fault
SIDES = {5: ("123", "45"), 6: ("123", "456"), 8: ("1234", "5678")}
OUTPUTS = {"INA299": ("1",), "INA301": ("6",), "OPA192": ("1",), "REF3425T": ("6",), "TPS7A4901": ("1",), "TLV1704": ("1", "2", "13", "14"), "TLV1702": ("1", "7"), "TLV9062": ("1", "7"),
           "TMP302": ("3",), "TLV803E_R": ("1",), "74LVC1G11": ("4",), "74LVC1G17": ("4",), "SN74LVC2G17": ("4", "6"), "SN74LVC1G74": ("5", "3")}
HIGH = {"INA299": 10.5, "OPA192": 10.5, "REF3425T": 5.0, "TPS7A4901": 15.0}  # else 3.3


def single_faults(parts: dict) -> list[Fault]:
    """Every pin open, every two-ended part shorted, every pair of neighboring pins joined, every output stuck at both ends."""
    out: list[Fault] = []
    for r, d in sorted(parts.items()):
        if d.sym in ("TestPoint", "ESD2CAN24", "MountingHole_Pad") or (d.dnp and not d.value.startswith("R_")):
            continue
        if d.sym.startswith("Conn_"):
            nets: dict[str, list[str]] = {}
            for p, n in d.pins.items():
                nets.setdefault(n, []).append(p)
            pins_ = sorted(d.pins, key=int)
            out += [Fault("short", r, (a, b)) for a, b in zip(pins_, pins_[1:]) if d.pins[a] != d.pins[b] and "CHASSIS" not in (d.pins[a], d.pins[b])
                    and not d.pins[a].startswith("unconnected") and not d.pins[b].startswith("unconnected")]
            continue
        live = [p for p in d.pins if not d.pins[p].startswith("unconnected")]
        if len(d.pins) == 2:
            out += [Fault("open", r, ("1",)), Fault("short", r, ("1", "2"))]
            continue
        out += [Fault("open", r, (p,)) for p in sorted(live, key=int) if not (d.sym == "TPS7A4901" and p == "9")]
        if len(d.pins) == 3 or d.sym == "BAT54":
            pairs = [(a, b) for a, b in (("1", "2"), ("2", "3"), ("1", "3")) if a in live and b in live]
        elif d.sym == "TLV1704":
            pairs = [(str(a), str(a + 1)) for a in range(1, 14) if a != 7]
        else:
            count = 8 if max(int(p) for p in d.pins) > 6 else max(int(p) for p in d.pins)
            pairs = [(a, b) for side in SIDES[count] for a, b in zip(side, side[1:])]
        out += [Fault("short", r, (a, b)) for a, b in pairs if a in live and b in live and d.pins[a] != d.pins[b]]
        for p in OUTPUTS.get(d.sym, ()):
            if p in live:
                out += [Fault("stuck", r, (p,), v) for v in (0.0, HIGH.get(d.sym, 3.3))]
    return out


def one_fault(parts: dict, fault: Fault | None) -> dict:
    """Two runs. Right LED: level 1.0 A from the start; self-test 0.45 to 0.55 s; the driver shorts through at 0.65 s. Wrong LED: does it light, and how much once the driver shorts too?"""
    faults = (fault,) if fault else ()
    got: dict = {"fault": str(fault) if fault else "none", "ref": fault.ref if fault else ""}
    right = Around(driver="both", short_at="PWL(0 0 0.65 0 0.650001 1)", full="PWL(0 3.3 0.45 3.3 0.451 0 0.55 0 0.551 3.3)", box_limit=1.39)
    try:
        w = run(deck(parts, right, Seal(), 0.85, faults=faults), *USUAL)
        got |= {"right": mean(w, LIGHT, 0.40, 0.445), "test": mean(w, LIGHT, 0.52, 0.545), "after": mean(w, LIGHT, 0.80, 0.85), "peak": max(between(w, LIGHT, 0.0, 0.85)),
                "rail10": max(w["v(p10v5)"]), "rail33": max(w["v(p3v3)"]), "early_ok": max(between(w, "v(led_good)", 0.03, 0.1)) > 1.6, "early_light": max(between(w, LIGHT, 0.02, 0.1)),
                "seen": {k: round(mean(w, f"v({n})", a, b), 3) for k, n, a, b in (("ok", "led_good", 0.40, 0.445), ("cool", "hot_ok", 0.40, 0.445), ("thr", "led_limit_thr", 0.40, 0.445), ("i", "i_led", 0.40, 0.445),
                                                                              ("hold", "led_limit_hold_n_x", 0.40, 0.445), ("over", "over_n", 0.40, 0.445), ("i_test", "i_led", 0.52, 0.545), ("thr_test", "led_limit_thr", 0.52, 0.545),
                                                                              ("hold_test", "led_limit_hold_n_x", 0.52, 0.545))}}
    except RuntimeError as e:
        got["right_error"] = str(e)[-120:]
    try:
        w = run(deck(parts, replace(right, led=WRONG, full="PWL(0 3.3)"), Seal(), 0.85, faults=faults), *USUAL)
        got |= {"wrong": mean(w, LIGHT, 0.55, 0.64), "wrong_after": mean(w, LIGHT, 0.80, 0.85)}
    except RuntimeError as e:
        got["wrong_error"] = str(e)[-120:]
    return got


def every(go, jobs: list) -> list:
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(go, jobs))


def faults(parts: dict, path: Path) -> None:
    done = {json.loads(line)["fault"] for line in path.read_text().splitlines()} if path.exists() else set()
    todo = [f for f in [None, *single_faults(parts)] if (str(f) if f else "none") not in done]
    print(len(done), "done,", len(todo), "to go", flush=True)
    with ThreadPoolExecutor(2) as pool, path.open("a") as out:
        for got in pool.map(lambda f: one_fault(parts, f), todo):
            out.write(json.dumps(got) + "\n")
            out.flush()


DARK, HELD = 0.030, 1.10  # A: at most the test current and a margin; the sealed 1.088 A with 1 % over


def differs(got: dict, sound: dict) -> list[str]:
    """What a person or the main board could notice in normal use or in the self-test, against the sound board."""
    out = []
    if abs(got["right"] - sound["right"]) > 0.03:
        out.append("light")
    for k, v in sound["seen"].items():
        if abs(got["seen"][k] - v) > (0.8 if k in ("ok", "cool", "hold", "over", "hold_test") else 0.045):
            out.append({"ok": "LED_OK", "cool": "HOT_OK", "thr": "V_LIM", "i": "I_MON", "hold": "HOLD", "over": "OVER"}.get(k.removesuffix("_test"), k) + (" in the self-test" if k.endswith("_test") else ""))
    if abs(got["test"] - sound["test"]) > 0.03:
        out.append("light in the self-test")
    return out


def judge(got: dict, sound: dict) -> tuple[int, str, str]:
    """(rank, verdict, how it shows). Rank 0: over the limit by itself. 1: a wrong LED lights. 2: over the limit once the driver fails too. 3: held or dark. 9: not simulated."""
    if "right_error" in got or "wrong_error" in got:
        return 9, "NOT SIMULATED: no numerics converged", ""
    shows = ", ".join(differs(got, sound)) or "nothing: hidden"
    if got["rail10"] > 13.0 or got["rail33"] > 5.5:
        shows += f"; rail at {got['rail10']:.1f} / {got['rail33']:.1f} V for a moment: chips may be spoiled, and the short across the supply keeps the board dark"
    if got["right"] > HELD:
        return 0, "over the limit", shows
    if got["wrong"] > DARK:
        return 1, "a wrong LED lights", shows
    if got["after"] > HELD:
        return 2, "over the limit once the driver shorts too", shows
    return 3, "dark" if got["right"] < DARK else "held" if got["after"] > DARK else "dark once the driver shorts", shows


def table(path: Path) -> str:
    rows = {g["fault"]: g for g in map(json.loads, path.read_text().splitlines())}
    sound = rows.pop("none")
    judged = [(judge(g, sound), g) for g in rows.values()]
    count = {k: sum(j[0] == k for j, _ in judged) for k in (0, 1, 2, 3, 9)}
    hidden = sum(j[2].startswith("nothing") for j, _ in judged)
    out = ["# The limit board: every single fault, one by one", "",
           "Welfare item 2. SIMULATED with `hardware/spice/limit_runs.py faults` on the drawing's own netlist and this project's own models of the parts; nothing here is measured. Made by `limit_runs.py table`, not by hand.", "",
           "Each fault stands in two runs: the right LED at 1.00 A (65 W/m2), with a self-test, and then the driver shorted right through; and a wrong LED (200 W/m2 per ampere), the driver shorting too. "
           "Light is averaged over 45 ms or more: peaks of microseconds are not in this table.", "",
           "| Outcome | Faults |", "|---|---|",
           f"| Over the limit by itself, with a sound driver | {count[0]} |", f"| A wrong LED lights | {count[1]} |", f"| Over the limit once the driver fails too | {count[2]} |",
           f"| Held at the limit, or dark | {count[3]} |", f"| Not simulated | {count[9]} |", f"| Hidden: neither use nor self-test shows it | {hidden} |", "",
           "| Fault | Outcome | Right LED, W/m2 | Driver shorted too, W/m2 | Wrong LED, W/m2 | Driver shorted too, W/m2 | Shows in |", "|---|---|---|---|---|---|---|"]
    num = lambda g, k, f: f"{g[k] * f:.1f}" if k in g else "-"  # noqa: E731
    for (_, verdict, shows), g in sorted(judged, key=lambda x: (x[0][0] if x[0][0] != 9 else -1, x[1]["ref"], x[1]["fault"])):
        out.append(f"| {g['fault']} | {verdict} | {num(g, 'right', LIGHT_PER_AMP)} | {num(g, 'after', LIGHT_PER_AMP)} | {num(g, 'wrong', WRONG_PER_AMP)} | {num(g, 'wrong_after', WRONG_PER_AMP)} | {shows} |")
    return "\n".join(out) + "\n"


def source() -> str:
    """The commit that last changed the drawing or the models, for the tables; "+" if a file of them is not committed."""
    here = Path(__file__).resolve().parent
    of = [str(here), *map(str, (here.parent / "limit").glob("*.kicad_sch"))]
    def git(*a: str) -> str:
        return subprocess.run(["git", *a, "--", *of], cwd=here, capture_output=True, text=True).stdout.strip()
    return git("log", "-1", "--format=%h") + ("+" if git("status", "--porcelain") else "")


def main(argv: list[str]) -> int:
    what = argv[0] if argv else ""
    if what == "drift":
        for amps in LEVELS:
            for kelvin in (20, 35):
                d = drift(amps, kelvin)
                print(f"{amps} A, {kelvin} K from sealing: worst {sum(d.values()):.2f} %, by squares {sum(v * v for v in d.values()) ** 0.5:.2f} %", {k: round(v, 3) for k, v in d.items()})
        return 0
    if what == "selftest":
        for asked in (5.0, 10.0, 20.0):
            def least(ok, asked=asked) -> float:
                return next((k / 1000 for k in range(200, 1391) if all(ok(selftest(x / 1000, asked=asked)) for x in range(k, 1391, 10))), float("nan"))
            print(f"asked for {asked:g} W/m2: a dead limiter reads 5 mV above every sound one from a seal of", least(lambda s: s["dead"] > s["high"] + 5e-3),
                  "A on; a sound one 5 mV above no current from", least(lambda s: s["low"] > s["no current"] + 5e-3), "A on")
            for amps in (0.511, 0.653, 0.75, 0.87, 1.0, 1.088, 1.2, 1.305, 1.39):
                print(f"  sealed at {amps} A, mV:", {k: round(1e3 * v, 1) for k, v in selftest(amps, asked=asked).items()})
        return 0
    parts = lim.drawing()
    print("drawing and models of commit", source(), flush=True)
    if what == "hold":
        for r in hold(parts):
            print(f"{r['case']:40s} held {r['held']:.4f} ({100 * (r['held'] / r['want'] - 1):+.2f} %) ripple {1e3 * r['ripple']:.1f} mA, peak {r['peak']:.2f} A, over for {r['over_us']:.0f} us", flush=True)
    elif what == "cases":
        for r in every(lambda n: case(parts, n), list(CASES)):
            print(f"{r['case']:58s} peak {r['peak']:.3f} end {r['end']:.4f} ok {r['ok']:d} first {r['first_ok']} cool {r['cool']:d} holds {r['holds']:d} over {r['over']:d} j1 {r['j1']:.1f} i_led {r['i_led']:.3f}")
    elif what == "window":
        for r in window(parts):
            print(r)
    elif what == "pins":
        for r in pins(parts):
            print(r)
    elif what in ("rails", "bypass", "answers"):
        for r in {"rails": rails, "bypass": bypass, "answers": answers}[what](parts):
            print(r, flush=True)
    elif what == "surge":
        for r in surge(parts):
            print(r, flush=True)
    elif what == "faults":
        faults(parts, Path(argv[1]))
    elif what == "table":
        DOC.write_text(table(Path(argv[1])))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
