"""What the limit board does (WELFARE ITEM 2), case by case, in ngspice: `limit.py` has the circuit and says what its models are.

    python3 hardware/spice/limit_runs.py drift     # how far the sealed limit moves (COMPUTED, no ngspice)
    python3 hardware/spice/limit_runs.py hold      # the limit held: levels, temperatures, driver's coil, damper, transistor
    python3 hardware/spice/limit_runs.py cases     # start, steps, plug, wrong LED, heat, self-test, the box's switch
    python3 hardware/spice/limit_runs.py window    # what passes the check of the LED; the proof resistor
    python3 hardware/spice/limit_runs.py pins      # highest and lowest voltage at every chip's pin when a lead is shorted and let go
    python3 hardware/spice/limit_runs.py faults F  # every single fault of every part, one by one; adds to F (json lines) and goes on where it stopped
    python3 hardware/spice/limit_runs.py table F   # docs/hardware/limit-faults.md from F

Light: this LED is taken to need 1.00 A for 65 W/m2, and the limit is sealed at 1.088 A (70.7). A wrong LED (M940L3) is taken at the worst figure of the first sums, 200 W/m2 per ampere.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limit as lim  # noqa: E402
from limit import LIGHT, USUAL, Around, Fault, Led, Seal, Tol, between, deck, mean, run  # noqa: E402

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
    "CLEAR while the lamp is on, after heat": (Around(hot="PWL(0 0 0.5 0 0.501 1 0.55 1 0.551 0)", clear="PWL(0 0 6m 0 6.1m 3.3 9m 3.3 9.1m 0 0.6 0 0.601 3.3 0.7 3.3 0.701 0)"), {}),
    "J1-1 off for 0.1 s at 0.5 s": (Around(j1="PWL(0 0 12m 0 12.1m 1 0.5 1 0.5001 0 0.6 0 0.6001 1)"), {"stop": 1.6}),
    "J1-1 off for 1 s at 0.5 s": (Around(j1="PWL(0 0 12m 0 12.1m 1 0.5 1 0.5001 0 1.5 0 1.5001 1)"), {"stop": 2.0}),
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
            "holds": w["v(hold_n)"][-1] < 1, "over": w["v(over_n)"][-1] < 1, "j1": w["v(e15v_sw)"][-1], "i_led": mean(w, "v(i_led)", stop - 0.05, stop), "w": w}


# ---------------------------------------------------------------- the window
def window(parts: dict) -> list[dict]:
    """For five LEDs, each with its own two resistors: what a resistor or an LED reads (twice HALF), and whether it lights."""
    out = []
    for own in (2.45, 2.50, 2.55, 2.60, 2.65):
        # as a person seals it: own value read on this board with both currents flowing
        w = run(deck(parts, Around(led=Led(v10=own), j1="PWL(0 0 12m 0 12.1m 1)"), Seal(low=9.0), 0.16), *USUAL)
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


def pin_cases() -> dict[str, Around]:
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
        "the same at +17.7 V": replace(full, bench="Vneg neg 0 17.7\nVpin pin_on 0 PWL(0 0 0.4 0 0.4000001 1 0.40001 1 0.4000101 0)\nSp1 j1_m neg pin_on 0 pins\n"
                                                   "Sp2 latch_m neg pin_on 0 pins\n.model pins sw(vt=0.5 vh=0.1 ron=50m roff=1e8)\n"),
        "LED's plug pulled at the highest level": replace(full, plug="PWL(0 1 0.4 1 0.40000001 0)"),
        "J1 pulled at the highest level": replace(full, j1="PWL(0 0 12m 0 12.1m 1 0.4 1 0.4000001 0)"),
    }


def pins(parts: dict) -> list[dict]:
    """Per chip pin the lowest and highest voltage over all cases, from 5 ms before to the end, against its limits."""
    watch = {(r, p): lim.nn(d.pins[p]) for r, d in parts.items() for p in PINS.get(d.sym, {}) if p in d.pins}
    fets = [r for r, d in parts.items() if d.mpn in FETS]
    nets = sorted({n for n in watch.values() if n != "0"} | {lim.nn(n) for r in fets for n in parts[r].pins.values()} - {"0"})
    worst: dict = {}

    def go(item: tuple) -> tuple:
        name, around = item
        return name, run(deck(parts, around, Seal(1.305), 0.5, max_step=5e-5), LIGHT, *(f"v({n})" for n in nets), timeout=60)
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
        if d.sym == "TestPoint" or d.sym == "ESD2CAN24" or (d.dnp and not d.value.startswith("R_")):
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
                "early_ok": max(between(w, "v(led_good)", 0.03, 0.1)) > 1.6, "early_light": max(between(w, LIGHT, 0.02, 0.1)),
                "seen": {k: round(mean(w, f"v({n})", a, b), 3) for k, n, a, b in (("ok", "led_good", 0.40, 0.445), ("cool", "hot_ok", 0.40, 0.445), ("thr", "led_limit_thr", 0.40, 0.445), ("i", "i_led", 0.40, 0.445),
                                                                              ("hold", "hold_n", 0.40, 0.445), ("over", "over_n", 0.40, 0.445), ("i_test", "i_led", 0.52, 0.545), ("thr_test", "led_limit_thr", 0.52, 0.545),
                                                                              ("hold_test", "hold_n", 0.52, 0.545))}}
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


def main(argv: list[str]) -> int:
    what = argv[0] if argv else ""
    if what == "drift":
        for amps in LEVELS:
            for kelvin in (20, 35):
                d = drift(amps, kelvin)
                print(f"{amps} A, {kelvin} K from sealing: worst {sum(d.values()):.2f} %, by squares {sum(v * v for v in d.values()) ** 0.5:.2f} %", {k: round(v, 3) for k, v in d.items()})
        return 0
    parts = lim.drawing()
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
    elif what == "faults":
        faults(parts, Path(argv[1]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
