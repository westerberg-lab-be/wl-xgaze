"""The eye box's 24 V input in ngspice: what reaches the board at every voltage a lab supply can give, either way round, and
what a failed brick lets through.

The values that decide (dividers, current limit, start capacitor, output capacitor) come from KiCad's netlist of the drawing, so a
changed resistor changes the simulation.

**What the models are.** TI gives the TPS2663's model out only on request (its forum, read 2026-12-27), so the chip here is a behavioral
one of our own, from its data sheet's figures (TI SLVSE94G, pp. 7 to 9): both comparators with their least, typical and greatest
thresholds, 31 mOhm, the current limit, the ramp and the longest delay before it opens. The outer transistor is a one-way path of 15 mOhm, as the chip drives it.
The choke is read from TDK's two curves at 1 MHz. The surge clamps are Littelfuse's figures for the 5.0SMDJ24CA, two points. So a result here is SIMULATED with typical shapes and worst thresholds;
heat, the chip's own faults and the clamp's temperature are not in it. The bench has the last word (Task 29).
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Corner:
    """The chip's thresholds in volts at its pins: on, off again, too high, back; and the delay before it opens."""

    on: float
    off: float
    high: float
    back: float
    delay: float = 14e-6


@dataclass(frozen=True)
class Tracks:
    """Copper between a chip's pin, its pair of capacitors and its clamp. 0.8 nH a mm over a plane, 1 nH for each part and its vias, 1 nH for the chip's own pin
    (rules of thumb, not measured). `edge`: how fast a chip's current ends; TI gives no figure for it. `pin`: what the chip's pin itself holds, 200 pF, assumed."""

    pair_mm: float = 5.0
    clamp_mm: float = 20.0
    edge: float = 1e-7

    @property
    def to_pin(self) -> float:
        return (0.8 * self.pair_mm + 1) * 1e-9

    pair = 2e-9  # two in series

    @property
    def clamp(self) -> float:
        return (0.8 * self.clamp_mm + 2) * 1e-9


IDEAL = Tracks(-1.249, -2.499, 2e-8)  # next to no copper: what these scripts took until 28 December
RULE = Tracks()  # the longest the layout may be (test_box_layout.py)


LOW = Corner(1.176, 1.09, 1.176, 1.09)
TYPICAL = Corner(1.2, 1.122, 1.2, 1.122, 11e-6)
HIGH = Corner(1.224, 1.15, 1.224, 1.15)
CORNERS = {"low": LOW, "typical": TYPICAL, "high": HIGH}


@dataclass(frozen=True)
class Values:
    """Read from the netlist: resistors in ohms, capacitors in farads."""

    uvlo: tuple[float, float]
    ovp: tuple[float, float]
    ilim: float
    dvdt: float
    cout: float


def bench(v: Values, c: Corner, source: str, step: float, stop: float, load: float = 5.0, lead: float = 0.0) -> str:
    """The netlist. `source` is the supply's PWL text; `load` in ohms, 5 being 115 W at 24 V, everything at once."""
    limit = 2 * 18e3 / v.ilim  # A: 18 / kOhm, and twice that for up to 31 ms, which is the worse case here
    rate = 1 / (20.8e3 * v.dvdt)  # V a second for each volt in: t = 20.8e3 x V x C
    return f"""* eye box, 24 V input, behavioral
Vs src 0 PWL({source})
Rs src lead 50m
Ls lead raw {lead or 1e-9}
Vr raw_ret 0 0
Rfuse raw f 20m
* two clamps in series, both ways: 53.4 V and up, 77.8 V at 129 A
Dt1 sys m1 tvs
Dt2 0 m1 tvs
Rt m1 0 1e9
.model tvs d(is=1e-14 n=1 bv=53.4 ibv=1m rs=0.09)
Lc1 f sysr 8.8u
Rc1 sysr sys 6m
Lc2 raw_ret ret 8.8u
Rc2 ret 0 6m
Klc Lc1 Lc2 0.946
Rl1 f sys 50k
Cin sys cin 0.33u
Rcin cin 0 20m
Rd sys d 1
Cd d 0 6u
* dividers
Ru1 sys uv {v.uvlo[0]}
Ru2 uv 0 {v.uvlo[1]}
Ro1 sys ov {v.ovp[0]}
Ro2 ov 0 {v.ovp[1]}
* comparators with their two thresholds: 1 = in range
Vp vdd 0 1
Suv vdd uvok uv 0 cu
Ruv uvok 0 1k
.model cu sw(vt={(c.on + c.off) / 2} vh={(c.on - c.off) / 2} ron=1 roff=1e9)
Sov vdd ovbad ov 0 co
Rov ovbad 0 1k
.model co sw(vt={(c.high + c.back) / 2} vh={(c.high - c.back) / 2} ron=1 roff=1e9)
Ben en0 0 V = 0.5*(1+tanh(40*(V(uvok)-0.5))) * 0.5*(1-tanh(40*(V(ovbad)-0.5)))
* the delay before it opens: a ramp that reaches 1 after `delay`
Bdl 0 dl I = {1e-9 / c.delay}*tanh(10*(1.5*(1-V(en0)) - V(dl)))
Cdl dl 0 1n
Rdl dl 0 1e9
.ic v(dl)=1.5 v(ramp)=0 v(out)=0 v(src)=0
Ben1 en 0 V = 0.5*(1+tanh(40*(1-V(dl))))
* the ramp of the output: up to the supply while on, emptied while off
Brm 0 ramp I = V(en)*1n*{24 * rate}*tanh(5*(V(fet)-V(ramp))) - (1-V(en))*1u*V(ramp)
Crm ramp 0 1n
Rrm ramp 0 1e12
* outer transistor, with its gate driven while the supply is above the output: a near-ideal one-way path
Dq sys fet q
.model q d(is=1e-9 n=0.3 rs=15m)
Rfet fet 0 1meg
Cfet fet 0 1n
Bx x 0 V = (0.5*(V(fet)+V(ramp)) - 0.5*sqrt((V(fet)-V(ramp))^2 + 1e-4) - V(out))/0.031
Bfet fet out I = V(en)*{limit}*tanh(0.5*(V(x) + sqrt(V(x)^2 + 1e-4))/{limit})
Cout out co {v.cout}
Resr co 0 40m
Bload out 0 I = V(out)/10k + 0.5*(1+tanh(4*(V(out)-18)))*V(out)/{load}
.options reltol=1e-3 abstol=1e-9 method=gear
.tran {step} {stop} 0 {step * 4}
.end
"""


def after_a_short(lead: float, volts: float = 27.4, clamp: float = 59.5, ceramic: float = 0.2e-6, damper: float = 3.8e-6, ohm: float = 1.0, plugged: bool = False, tracks: Tracks = RULE) -> str:
    """The input's node when the chip has just opened on a dead short: the lead's current has nowhere to go but the damper and the clamps.

    Everything at its worst: the supply just under the cut-off, the clamps' highest breakdown (2 x 29.5 V) at 45 C, the ceramic pair at 60 V, the
    damper's four pairs at 50, the choke's leakage of 0.95 uH in the lead's way. The chip opens at three times its highest limit and 1 us later (typical, by its
    sheet). With `plugged` the same circuit from rest: a plug pushed in live.
    """
    total = lead + 0.95e-6
    amps, rest = (0.0, 0) if plugged else (3 * 6.42 + volts / total * 1e-6, 5)
    return f"""* interrupted short, or plugged in live
Vs src 0 {volts}
Rs src a 60m
Ls a node {total} ic={amps}
Lp node sys {tracks.to_pin} ic={amps}
Bpin sys 0 I = {amps}*max(0, 1 - time/{tracks.edge})
Cpin sys cp 200p ic={rest}
Rpin cp 0 1
Lcin node cin0 {tracks.pair} ic=0
Cin cin0 cin {ceramic} ic={rest}
Rcin cin 0 20m
Rd node d0 {ohm}
Ld d0 d {tracks.clamp} ic=0
Cd d 0 {damper} ic={rest}
Lt node t {tracks.clamp} ic=0
Dt1 t m1 tvs
Dt2 0 m1 tvs
Rt m1 0 1e9
.model tvs d(is=1e-14 n=1 bv={clamp - 0.7} ibv=1m rs=0.073)
.options reltol=1e-3 method=gear
.tran 1e-9 6e-5 0 1e-9 uic
.end
"""


FINER = 1  # every run's time steps are divided by this; settled() turns it up


def _finer(tran: re.Match) -> str:
    step, stop, start, most, *rest = tran[1].split()
    return f".tran {float(step) / FINER} {stop} {start} {float(most) / FINER} {' '.join(rest)}\n"


def settled(figure, within: float = 0.5, most: int = 64) -> tuple[tuple[float, ...], int]:
    """A figure counts only when halving the time step no longer moves it. `figure` runs the simulation and returns peaks in volts; back come the peaks at the
    finer step and what the model's own step was divided by."""
    global FINER
    try:
        last, FINER = None, 1
        while FINER <= most:
            now = figure()
            now = tuple(now) if isinstance(now, (tuple, list)) else (now,)
            if last and all(abs(a - b) <= within for a, b in zip(now, last)):
                return now, FINER
            last, FINER = now, FINER * 2
        raise RuntimeError(f"doesn't settle: {last}")
    finally:
        FINER = 1


def run(text: str, *signals: str) -> list[list[float]]:
    """ngspice in batch mode: a row a time step, time first."""
    text = re.sub(r"\.tran (.*)\n", _finer, text)
    with tempfile.TemporaryDirectory() as tmp:
        cir, out = Path(tmp) / "b.cir", Path(tmp) / "o.txt"
        body = text.replace(".end\n", f".control\nset wr_singlescale\nset filetype=ascii\nrun\nwrdata {out} "
                            + " ".join(signals) + "\nquit\n.endc\n.end\n")
        cir.write_text(body)
        done = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, timeout=300)
        if not out.exists() or re.search(r"Timestep too small|aborted", done.stdout + done.stderr):
            raise RuntimeError((done.stdout + done.stderr)[-2000:])
        return [[float(x) for x in line.split()] for line in out.read_text().splitlines() if line.strip()]
