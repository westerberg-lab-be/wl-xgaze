"""Every short a wire of this box can meet, on one circuit of the whole 24 V side: how low and how high each chip's supply goes.

The electronic fuse feeds the bulk pair; from there the 5 V converter's switch and filter, the cameras' 1 Ohm, and through 2 x 0.3 m of wire the hand
switch. `cured`: 22 mOhm before those wires, and a Schottky between each converter's switch and its filter. Behind that: the lamps' switch and limiter, the 15 V converter's switch and filter, the motors' relay (closed). SIMULATED in ngspice with what is
left of the capacitors. A switch chip is 0.15 Ohm up to `amps`, opens 1 us after its own output was shorted, and has a body diode from its output to its supply.
A short is 5 mOhm behind the inductance of the wire up to it. The converters draw their most.

What feeds the short, by TI's sheets: TPS26631 (SLVSE94G, 8.3.7.2) opens "for only a few microseconds" and then limits; TPS26600 (SLVSDG2G, 9.3.5.2) the same;
TPS1H200A (SLVSEE0E, 6.3.1) turns off within 1 us "before the current limit closed loop is set up", then limits, here for 15 to 32 ms until it latches; the LMR36015S
stops for 94 ms once its output is under 0.4 V of feedback (SNVSBV9, 9.3.3). So every short is run twice: `feeds`, all sources go on at their limit, and all off.

RTN of the lamps' limiter: joined to 0 V by the chip while its input is positive, let go when it is reversed (TI, 9.3.5.5), and led along by the chip's own diodes to
IN and OUT. That is our reading of TI's text, not TI's model. `out24` is given against RTN, as TI's table has it.
"""

from __future__ import annotations

import box_input
import outputs

#: where a wire can be pinched to 0 V -> node, and whose switch opens
SHORTS = {"wire to the hand switch": "wire", "wire from the hand switch": "lm", "lamp's lead": "plug", "camera's lead": "cam", "15 V wire": "e15"}
#: node -> the chips whose supply pin it is
NODES = {"bus": "TPS26631 OUT; the 5 V converter's switch", "lm": "switches of lamps, 15 V converter", "mot": "motors' switch", "camvs": "a camera's switch",
         "sw24": "lamp's TPS26600 IN", "out24": "lamp's TPS26600 OUT, against its RTN", "b5": "5 V converter IN", "b15": "15 V converter IN", "v15": "+15 V: reference, eye lamp's switch"}


def circuit(short: str, henry: float, amps: float, volts: float = 27.4, cured: bool = True, blocks: float | None = None, stop: float = 1.5e-4, feeds: bool = True, tracks: box_input.Tracks = box_input.RULE) -> str:
    def switch(name: str, a: str, b: str, opens: bool, most: float, ohm: float = 0.15, wait: float = 1e-6) -> str:
        gate = f"PWL(0 1 {1e-6 + wait} 1 {1e-6 + wait + tracks.edge} 0)" if opens else "1"
        return f"Vg{name} g{name} 0 {gate}\nB{name} {a} {b} i=v(g{name})*{most}*tanh((v({a})-v({b}))/{ohm * most})\nD{name} {b} {a} body\n"

    def pair(n: str, farads: float, ohm: str = "10m", at: float = volts) -> str:
        return f"L{n}c {n} {n}c0 {tracks.pair + tracks.to_pin} ic=0\nC{n}c {n}c0 {n}c1 {farads} ic={at}\nR{n}c {n}c1 0 {ohm}"

    source = "1" if feeds else "PWL(0 1 2e-6 1 2.1e-6 0)"
    node = SHORTS[short]
    way = lambda n: f"D{n}d {n} {n}d lowc\nC{n}d {n}d 0 1n ic={volts}\n.ic v({n}d)={volts}" if cured else f"R{n}d {n} {n}d 1m"  # noqa: E731
    v = volts
    full = " ".join(f"v({n})={v}" for n in ("bus", "s5", "b5", "camvs", "camo", "cam", "lm0", "lm", "s15", "b15", "mot0", "mot", "sw24", "out24", "plug"))
    small = "\n".join(f"Cs{i} {n} 0 1n ic={x}" for i, (n, x) in enumerate((("s5", v), ("camo", v), ("cam", v), ("lm0", v), ("s15", v), ("mot0", v), ("plug", v), ("e15", 15), ("sh1", 0))))
    limiter = switch("lim", "sw24", "out24", node == "plug" or blocks is not None, 20, 0.15, 2.5e-7 if node == "plug" else (blocks or 0) - 1e-6)
    limiter = limiter.replace("Dlim out24 sw24 body", "* it blocks backward")
    return f"""* the whole 24 V side
Vsrc src 0 {source}
Bin 0 bus i=v(src)*6.42*tanh(({v}-v(bus))/0.3)
Cbulk bus cb1 400u ic={v}
Rbulk cb1 cb2 70m
Lbulk cb2 0 20n
{pair("bus", 1.59e-6)}
{switch("s5", "bus", "s5", False, 0.7)}{way("s5")}
Ls5 s5d b5 2.2u ic=0.3
{pair("b5", 5.4e-6)}
Bl5 b5 0 i=0.3*tanh(v(b5)/2)
Rcam bus camvs 1
{pair("camvs", 0.33e-6)}
{switch("cam", "camvs", "camo", node == "cam", amps)}Rco camo cam 11
Dcz 0 cam tvsr
Dcf 0 cam tvsf
Rwire bus wire {"22m" if cured else "0.1m"}
Cwire wire 0 1n ic={v}
.ic v(wire)={v}
Lw wire lm0 0.5u ic=0
Rw lm0 lm 30m
{pair("lm", 4.4e-6)}
Rd lm d 0.51
Cd d 0 12.7u ic={v}
{switch("s15", "lm", "s15", False, 1.5)}{way("s15")}
Ls15 s15d b15 2.2u ic=0.5
{pair("b15", 5.4e-6)}
Bl15 b15 0 i=0.8*tanh(v(b15)/2)
Lk lm mot0 100n ic=0
Rk mot0 mot 20m
{pair("mot", 3.17e-6)}
{switch("lamp", "lm", "sw24", node == "plug", 2.2)}{pair("sw24", 0.33e-6)}
{limiter}{pair("out24", 0.33e-6)}
Ro out24 plug 1.02
Lds1 plug pds1 {tracks.to_pin} ic=0
Lds2 out24 pds2 {tracks.to_pin} ic=0
Cq1 pds1 0 10p ic={v}
Cq2 pds2 0 10p ic={v}
Ds1 0 pds1 low m=2
Ds2 0 pds2 low m=2
Brt rtn 0 i=v(rtn)*(0.5*(1+tanh(20*v(sw24))) + 1e-6)
Crt rtn 0 100p ic=0
Dri rtn sw24 bodyr
Dro rtn out24 bodyr
Dp 0 plug tvsf
Rpl plug 0 100k
C15 v15 c15 20u ic=15
Rc15 c15 0 5m
B15 0 v15 i=v(src)*1.5*tanh((15-v(v15))/0.3)
{switch("e15", "v15", "e15", node == "e15", amps)}Dq15 0 e15 low
Re15 e15 0 100
Lsh {node} sh1 {henry} ic=0
Rsh sh1 sh2 5m
Vs s 0 PWL(0 0 1e-6 0 1.01e-6 1)
Ssh sh2 0 s 0 sw
{small}
.ic {full} v(v15)=15 v(e15)=15 v(pds1)={v} v(pds2)={v} {" ".join(f"v({n}c0)={v}" for n in ("bus", "b5", "camvs", "lm", "b15", "mot", "sw24", "out24"))}
.model sw sw(vt=0.5 vh=0.1 ron=1m roff=10meg)
.model bodyr d(is=1e-13 n=1.1 rs=0.5 cjo=50p)
.model body d(is=1e-10 n=1.1 rs=0.03 cjo=50p)
.model lowc d(is=6e-6 n=1.03 rs=0.045 cjo=300p)
{outputs.MODELS}.options reltol=2e-3 method=gear itl4=60 cshunt=1e-12
.tran 2e-9 {stop} 0 2e-9 uic
.end
"""


def extremes(short: str, henry: float, amps: float, **more) -> dict[str, tuple[float, float]]:
    """For each supply node its lowest and highest voltage from just before the short on. TPS26600 stops current that flows back 1.5 us (typical) after it
    begins; twice that is taken here."""
    if short.startswith("wire") and "blocks" not in more:
        back = next(r[0] for r in box_input.run(circuit(short, henry, amps, **more), "v(sw24)", "v(out24)") if r[0] > 9e-7 and r[1] < r[2] - 0.11)
        more["blocks"] = back + 3e-6
    rows = [r for r in box_input.run(circuit(short, henry, amps, **more), *("v(out24,rtn)" if n == "out24" else f"v({n})" for n in NODES)) if r[0] > 9e-7]
    return {n: (min(r[i + 1] for r in rows), max(r[i + 1] for r in rows)) for i, n in enumerate(NODES)}
