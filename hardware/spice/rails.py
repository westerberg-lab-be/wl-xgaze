"""WELFARE items 2 and 4. A converter's upper transistor shorts, or its divider breaks: how far its rail rises before the watch has shorted the
converter's supply and the switch ahead has given up.

SIMULATED in ngspice. Typical shapes, not the makers' models: the switch ahead is a current limit, the thyristor a switch that latches 3 us after its
gate is asked (TI gives the TL431LI's step only as a curve; ST about 2 us to turn on: both ASSUMED together), the clamp a corner and a resistance
from its sheet's two points. A converter whose divider broke is taken as one with its transistor shorted, which is harsher: TI's converter limits its
current and pauses. The rail's own capacitors count with what is left of them at their voltage.
"""

from __future__ import annotations

import box_input

HIGHEST = 27.4  # what the input lets pass


def rise(limit: float, inside: float, coil: float, held: float, rail: float, top: float, bottom: float, clamp: tuple[float, float] | None,
         watch: bool = True, load: float = 0.05, volts: float = HIGHEST, step: float = 5e-8) -> dict[str, float]:
    """`limit` A of the switch ahead; `inside` F at the converter's input; `coil` H, `held` F, `rail` V; `clamp` its corner and ohms;
    Peaks of the rail, its voltage and the supply's after 2 ms, and the lowest at the converter's input."""
    trip = 2.495 * 1.005 * (1 + 0.0068) * (top + bottom) / bottom  # reference 0.5 %, its drift 17 mV
    tvs = f"Bz out 0 i=v(out) > {clamp[0]} ? (v(out)-{clamp[0]})/{clamp[1]} : 0\n" if clamp else ""
    text = f"""* a rail that rises
Vs src 0 {volts}
Bl src s5 i={limit}*tanh((v(src)-v(s5))/{0.3 * limit})
D1 s5 d5 sch
Li d5 b5 2.2u ic=0
Ci b5 0 {inside} ic={volts - 0.4}
Vg g 0 PWL(0 0 1e-4 0 1.001e-4 1)
S1 b5 sw g 0 on
Lo sw o1 {coil} ic=0
Ro o1 out 50m
Co out oc {held} ic={rail}
Rc oc 0 5m
Rl out 0 {rail / load}
{tvs}Rt out ref {top}
Rb ref 0 {bottom}
Cf ref 0 1n ic={rail * bottom / (top + bottom)}
Bw w 0 v={1 if watch else 0}*(v(ref) > {trip * bottom / (top + bottom)} ? 1 : 0)
Rw w lw 1k
Dw lw lit ideal
Cl lit 0 3n ic=0
Rh lit 0 1e9
S2 s5 0 lit 0 scr
.model sch d(is=1e-6 rs=0.03)
.model ideal d(is=1e-9 n=0.05)
.model on sw(vt=0.5 vh=0.1 ron=0.1 roff=1e8)
.model scr sw(vt=0.5 vh=0.1 ron=0.8 roff=1e8)
.options reltol=1e-3 method=gear
.tran {step} 2.1e-3 0 {step} uic
.end
"""
    rows = box_input.run(text, "v(out)", "v(s5)", "v(b5)")
    return {"rail": max(r[1] for r in rows), "after": rows[-1][1], "switch": rows[-1][2], "lowest": min(r[3] for r in rows)}


if __name__ == "__main__":
    for step in (1e-7, 5e-8, 2.5e-8):
        for name, kw in {"+5V": dict(limit=0.70, inside=5.4e-6, coil=10e-6, held=45e-6, rail=5.12, top=12.7e3, bottom=1e4, clamp=(6.4, 0.064)),
                         "+15V": dict(limit=1.53, inside=5.4e-6, coil=22e-6, held=30e-6, rail=15.2, top=56.2e3, bottom=1e4, clamp=(16.7, 0.47))}.items():
            for watch in (True, False):
                got = rise(**kw, watch=watch, step=step)
                print(f"{step:.1e} {name:5} watch {watch!s:5}", {k: round(v, 2) for k, v in got.items()})
