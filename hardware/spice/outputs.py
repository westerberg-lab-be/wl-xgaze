"""An output with a lead: a short in the lead, let go at any moment; the lead pulled or plugged in. What the limiter's OUT pin sees, up and down.

For the behavior lamps' outputs: TPS26600 (OUT to 0 V: -0.3 to 62 V, TI SLVSDG2, 7.1). It limits at 0.98 A at most and opens 250 ns after 1.87 times
that; both extremes are tried, a chip that opens for good and one that goes on limiting. The lamp's input as its own design has it (27 December):
fuse 0.04 Ohm, two 5.0SMDJ36CAS to 0 V, a Schottky, 2 Ohm, 220 uF with 0.2 Ohm; then a limit of 0.8 A into 1000 uF. SIMULATED in ngspice; the diodes are our
own few-figure models: SMAJ26A at its highest breakdown (31.9 V, 42.1 V at 9.5 A) and 0.6 V more for warmth; forward about 1 V at 10 A (its sheet: 3.5 V
at most at 25 A); our Schottky, PMEG6030EP, 0.49 V at 3 A (0.46 typical, 0.53 at most);
the lamp's one 0.7; the lamp's clamps at 44.2 V.
"""

from __future__ import annotations

import box_input

VOLTS = 27.4
MODELS = """.model tvsr d(is=1e-15 n=1 bv=32.5 ibv=1m rs=1.07)
.model tvsf d(is=1e-12 n=1.25 rs=0.05)
.model sky d(is=2e-6 n=1.1 rs=0.09)
.model low d(is=6e-6 n=1.03 rs=0.045)
.model big d(is=1e-15 n=1 bv=43.5 ibv=1m rs=0.12)
"""


def circuit(henry: float, near: float = 0.33e-6, ohm: float = 0.0, schottky: int = 0, short: float | None = None, let_go: float | None = None, opens: bool = True,
            plugged: float | None = None, pulled: float | None = None, charged: float = VOLTS, stop: float = 6e-5, loss: float = 0.02) -> str:
    """`ohm` stands between the OUT pin with its capacitors and the plug with its clamp. `schottky`: how many
    stand at each of the two."""
    never = 1.0
    t_short, t_free = (1e-6, 1e-6 + let_go if let_go else never) if short is not None else (never, never)
    joined = "Vj j 0 " + (f"PWL(0 0 {plugged} 0 {plugged + 1e-8} 1)" if plugged else f"PWL(0 1 {pulled} 1 {pulled + 1e-8} 0)" if pulled else "1")
    limiter = f"PWL(0 1 {t_short + 2.5e-7} 1 {t_short + 2.7e-7} 0)" if opens and short is not None else "1"
    amps = 0.8 if pulled else 0.0
    return f"""* lamp output and lead
Vlim en 0 {limiter}
Bl 0 out i=v(en)*0.98*tanh(({VOLTS}-v(out))/0.15)
Cn out cn {near} ic={VOLTS}
Rcn cn 0 10m
Ro out plug {ohm or 1e-3}
Dz 0 plug tvsr
Df 0 plug tvsf
{f"Ds1 0 plug low m={schottky}" + chr(10) + f"Ds2 0 out low m={schottky}" if schottky else ""}
Rl plug l1 {loss + 1e-3}
Ll l1 l2 {henry} ic={amps}
.model sw sw(vt=0.5 vh=0.1 ron=5m roff=10meg)
Sj l2 far j 0 sw
{joined}
Cj l2 0 50p ic={VOLTS}
Cfar far 0 100p ic={VOLTS if not plugged else 0}
Vs s 0 PWL(0 0 {t_short} 0 {t_short + 1e-8} 1 {t_free} 1 {t_free + 1e-8} 0)
Ss far 0 s 0 sw
Rf far f 0.04
Da f mm big
Dbx 0 mm big
Rmm mm 0 1e8
Dl f g sky
Rg g h 2
Cb h hb 220u ic={0 if plugged else charged - (2.4 if pulled else 0)}
Rb hb 0 0.2
Bload h 0 i=0.8*tanh(v(h)/1)
{MODELS}.options reltol=1e-3 method=gear
.tran 5e-9 {stop} 0 1e-8 uic
.end
"""


def swing(**case) -> tuple[float, float]:
    """The highest and the lowest voltage at OUT."""
    rows = box_input.run(circuit(**case), "v(out)", "v(far)")
    return max(r[1] for r in rows if r[0] > 5e-8), min(r[1] for r in rows if r[0] > 5e-8)


def behind_a_switch(volts: float, henry: float, amps: float, ohm: float = 0.0, clamp: bool = False, schottky: bool = False, let_go: float | None = None) -> tuple[float, float, float]:
    """A TPS1H200A's output (cameras; the eye lamp's 15 V) with a dead short at the end of its lead: the highest and the lowest voltage at its OUT pin,
    and the lowest at the plug.

    The chip conducts like 0.15 Ohm up to `amps` for 1 us and opens for good. Its own clamp holds VS to OUT at 65 V, the highest its sheet allows; its body
    diode leads from OUT to VS. `ohm`: between the pin and the plug, where a SMAJ26A (`clamp`) or a Schottky stands.
    """
    gone = 1.2e-6 + let_go if let_go else 1.0
    text = f"""* switch chip, lead, short
Vs vs 0 {volts}
Vg g 0 PWL(0 1 1.1e-6 1 1.12e-6 0)
Bsw vs out i=v(g)*{amps}*tanh((v(vs)-v(out))/{0.15 * amps})
Dclamp out vs own
Cout out 0 100p ic={volts}
Ro out plug {ohm or 1e-3}
{"Dz 0 plug tvsr" + chr(10) + "Df 0 plug tvsf" if clamp else ""}
{"Ds 0 plug low" if schottky else ""}
Cp plug 0 50p ic={volts}
Rl plug l1 0.02
Ll l1 far {henry} ic=0
Cfar far 0 1n ic={volts}
Vsh s 0 PWL(0 0 1e-7 0 1.1e-7 1 {gone} 1 {gone + 1e-8} 0)
Ss far 0 s 0 sw
Rfar far 0 1k
.model sw sw(vt=0.5 vh=0.1 ron=5m roff=10meg)
.model own d(is=1e-13 n=1 bv=64.3 ibv=1m rs=0.02)
{MODELS}.options reltol=1e-3 method=gear
.tran 5e-9 6e-5 0 5e-9 uic
.end
"""
    rows = [r for r in box_input.run(text, "v(out)", "v(plug)") if r[0] > 5e-8]
    return max(r[1] for r in rows), min(r[1] for r in rows), min(r[2] for r in rows)


def behind_a_switch(volts: float, henry: float, amps: float, ohm: float = 0.0, clamp: bool = False, schottky: bool = False, let_go: float | None = None) -> tuple[float, float]:
    """A TPS1H200A's output (cameras; the eye lamp's 15 V) with a dead short at the end of its lead: the highest and the lowest voltage at its OUT pin.

    The chip conducts like 0.15 Ohm up to `amps` for 1 us and opens for good. Its own clamp holds VS to OUT at 65 V, the highest its sheet allows; its body
    diode leads from OUT to VS. `ohm`: between the pin and the plug, where a SMAJ26A (`clamp`) or a Schottky stands.
    """
    gone = 1.2e-6 + let_go if let_go else 1.0
    text = f"""* switch chip, lead, short
Vs vs 0 {volts}
Vg g 0 PWL(0 1 1.1e-6 1 1.12e-6 0)
Bsw vs out i=v(g)*{amps}*tanh((v(vs)-v(out))/{0.15 * amps})
Dclamp out vs own
Cout out 0 100p ic={volts}
Ro out plug {ohm or 1e-3}
{"Dz 0 plug tvsr" + chr(10) + "Df 0 plug tvsf" if clamp else ""}
{"Ds 0 plug low" if schottky else ""}
Cp plug 0 50p ic={volts}
Rl plug l1 0.02
Ll l1 far {henry} ic=0
Cfar far 0 1n ic={volts}
Vsh s 0 PWL(0 0 1e-7 0 1.1e-7 1 {gone} 1 {gone + 1e-8} 0)
Ss far 0 s 0 sw
Rfar far 0 1k
.model sw sw(vt=0.5 vh=0.1 ron=5m roff=10meg)
.model own d(is=1e-13 n=1 bv=64.3 ibv=1m rs=0.02)
{MODELS}.options reltol=1e-3 method=gear
.tran 5e-9 6e-5 0 5e-9 uic
.end
"""
    rows = [r for r in box_input.run(text, "v(out)") if r[0] > 5e-8]
    return max(r[1] for r in rows), min(r[1] for r in rows)
