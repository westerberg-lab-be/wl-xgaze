"""What is analog in the eye box's PC adapter, simulated with ngspice at the corners of the makers' figures.

    python3 hardware/gen/adapter_sim.py        prints every result

The values come from the schematic's own part list, so a changed resistor is a changed simulation. No maker
gives a model of the fiber parts or the transistor for ngspice: those here are fitted to the sheets' figures
(docs/hardware/adapter-parts.md). SIMULATED, not measured; the bench list says what is measured.
"""

from __future__ import annotations

import math
import re
import subprocess
import tempfile
from pathlib import Path

import adapter_schematic
import gen_adapter

UNIT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "": 1.0, "k": 1e3}
#: Part of a ceramic's capacitance left at 5 V, and with the least of tolerance (-10 %) and temperature (-15 %) as well.
#: Read by part number: AVX's sheet for the 10 uF, Samsung's curves of the same class for the others (UNVERIFIED for these).
LEFT_AT_5V = {"12105C106K4Z2A": 0.95, "C0805X475K3RACTU": 0.70, "GCJ188R71E105KA01D": 0.81, "08055C105K4Z2A": 0.95,
              "C0603X104K5RACTU": 0.99}
WORST = 0.90 * 0.85
#: HFBR-1414TZ, AV02-0176EN: forward voltage at 60 mA, least, typical, most; 1.84 V typical at 100 mA; 55 pF.
VF60 = {"min": 1.48, "typ": 1.70, "max": 2.09}
SUPPLY = {"min": 4.93, "typ": 5.045, "max": 5.16}


def parts() -> dict[str, adapter_schematic.Placed]:
    return gen_adapter.schematic()[1]


def value(part) -> float:
    m = re.match(r"([\d.]+)([pnuk]?)", part.value)
    return float(m[1]) * UNIT[m[2]]


def left(part, worst: bool = True) -> float:
    """What a ceramic has left at 5 V."""
    return value(part) * LEFT_AT_5V[part.mpn] * (WORST if worst else 1.0)


def spice(deck: str) -> dict[str, float]:
    """Run a deck, return its measurements. A failed measurement or a complaint is an error, never a blank."""
    with tempfile.TemporaryDirectory() as tmp:
        cir = Path(tmp) / "bench.cir"
        cir.write_text(deck)
        p = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, timeout=300)
    text = p.stdout + p.stderr
    out = {m[1]: float(m[2]) for m in re.finditer(r"^(\w+)\s+=\s+([-+\d.eE]+)", p.stdout, re.M)}
    wanted = [m.lower() for m in re.findall(r"^\.meas \w+ (\w+)", deck, re.M)]
    missing = [w for w in wanted if w not in out]
    if p.returncode or missing or re.search(r"failed|fatal|singular", text, re.I):
        raise RuntimeError(f"ngspice: exit {p.returncode}, no result for {missing}\n{text[-1500:]}")
    return out


def led(name: str, a: str, k: str, corner: str) -> str:
    """The transmitter: a diode through the sheet's typical points, moved as a whole to the corner."""
    n, vt = 2.0, 0.02585
    rs = (1.84 - 1.70 - n * vt * math.log(100 / 60)) / 0.040
    i_s = 0.060 / math.exp((1.70 - 0.060 * rs) / (n * vt))
    shift = VF60[corner] - VF60["typ"]
    return (f"V{name} {a} {name}x {shift}\nD{name} {name}x {k} {name}m\n"
            f".model {name}m D(IS={i_s:.4e} N={n} RS={rs:.3f} CJO=55p)\n")


#: AO3400A: threshold 0.65 to 1.45 V, 48 mohm at most at 2.5 V on the gate, Ciss 630, Crss 50 pF.
def fet(d: str, g: str, vth: float) -> str:
    kp = 1 / (0.048 * (2.5 - 1.45))
    return (f"M1 {d} {g} 0 0 nfet W=1 L=1\n.model nfet NMOS(LEVEL=1 VTO={vth} KP={kp:.2f})\n"
            f"Cgs {g} 0 580p\nCgd {g} {d} 50p\nCds {d} 0 25p\n")


def light(p, supply: str, vf: str, r_tol: float) -> dict[str, float]:
    """The light's current through one bit in two at 1 Mbaud, from the bridge's side of the gate."""
    rail = SUPPLY[supply] - 0.15 * 0.1        # less the load switch's 150 mohm at 100 mA
    gate = 3.0 if supply == "min" else 3.45
    return spice(f"""light
Vs s 0 {rail}
R1 s a {value(p['tx_r']) * r_tol}
{led('led', 'a', 'k', vf)}{fet('k', 'g', 1.45 if supply == 'min' else 1.05)}
Vg gd 0 PULSE(0 {gate} 1u 2n 2n 0.998u 2u)
Rg gd g 30
Rd g 0 {value(p['light_down'])}
.tran 1n 8u 0 1n
.meas tran i_on AVG i(Vled) FROM=5.5u TO=5.9u
.meas tran i_off MAX i(Vled) FROM=6.5u TO=6.9u
.meas tran t_on TRIG v(gd) VAL=1.5 RISE=3 TARG i(Vled) VAL=0.035 RISE=3
.meas tran t_off TRIG v(gd) VAL=1.5 FALL=3 TARG i(Vled) VAL=0.035 FALL=3
.end
""")


def unplugged(p) -> dict[str, float]:
    """The worst that can be thought up: the gate stuck on, the plug pulled. How long do the capacitors feed the light?
    Everything on both 5 V rails at its full marked value + 10 %; the switch's own discharge is left out."""
    c = 1.1 * sum(value(q) for q in p.values() if q.ref.startswith("C") and set(q.nets.values()) & {"+5V", "+5V_SW", "RX_VCC"}
                  and "GND" in q.nets.values())
    return spice(f"""unplugged
C1 s 0 {c} IC={SUPPLY['max']}
R1 s a {value(p['tx_r'])}
{led('led', 'a', 'k', 'min')}Vk k 0 0
.tran 10u 100m UIC
.meas tran t_1ma WHEN i(Vled)=1m FALL=1
.meas tran t_dark WHEN i(Vled)=0.1m FALL=1
.meas tran t_10ma WHEN i(Vled)=10m FALL=1
.end
""")


def receive(p, vdd: float, leak: float, vol: float, load: float) -> dict[str, float]:
    """The receiver's open collector, its pull-up and the buffer's input, one bit in two at 1 Mbaud."""
    return spice(f"""receive
Vd d 0 {vdd}
R1 d q {value(p['rx_up'])}
C1 q 0 {load}
Il q 0 {leak}
Vl low 0 {vol}
S1 q low c 0 sw
.model sw SW(VT=0.5 VH=0 RON=5 ROFF=1G)
Vc c 0 PULSE(0 1 1u 1n 1n 0.999u 2u)
.tran 1n 8u 0 1n
.meas tran v_high AVG v(q) FROM=6.8u TO=6.95u
.meas tran v_low AVG v(q) FROM=5.6u TO=5.9u
.meas tran t_rise TRIG v(c) VAL=0.5 FALL=2 TARG v(q) VAL=1.87 RISE=2
.end
""")


def guard(p, volts: float) -> dict[str, float]:
    """The over-voltage divider with a wrong supply on the port, against the fuse's own reference."""
    top, mid, low = (value(p[k]) for k in ("ovp_top", "ovp_mid", "ovp_low"))
    return spice(f"""guard
Vb b 0 {volts}
R1 b m {top}
R2 m o {mid}
R3 o 0 {low}
D1 0 mz z
Vz m mz 0
.model z D(IS=1e-14 N=1.1 BV=7.9 IBV=5m)
.op
.tran 1u 10u
.meas tran v_ovp AVG v(o)
.meas tran i_zener AVG i(Vz)
.end
""")


def trips(p) -> tuple[float, float]:
    """The least and the most port voltage at which the fuse cuts off: threshold 1.17 to 1.225 V, 1 % resistors, 100 nA."""
    top, low = value(p["ovp_top"]) + value(p["ovp_mid"]), value(p["ovp_low"])
    v = [ref * (1 + top * a / (low * b)) + leak * top for ref in (1.17, 1.225) for a in (0.99, 1.01) for b in (0.99, 1.01)
         for leak in (-1e-7, 1e-7)]
    return min(v), max(v)


def inrush(p, limit: float, port: float = 5.25) -> dict[str, float]:
    """The charge (coulombs) taken beyond 100 mA while the port comes up. A sum in steps of 0.5 us, not a circuit.

    The fuse ramps its output and holds its limit; the diode and resistor fill the 5 V capacitors; the converter starts
    when EN passes `en_at`, whichever of its sheet's 0.4 to 1.2 V is worse. From then it is an energy balance at 80 %
    that takes up to 1.8 A from its input (0.4 A while its output is under 1.2 V), and stops under 1.8 V. The bridge
    takes 20 mA from 3 V on. The capacitors are at +10 % and lose nothing at voltage."""
    c_in = 1.1 * sum(value(p[k]) for k in ("buck_in", "buck_in_b", "buck_in_100n"))
    c_out = 1.1 * sum(value(p[k]) for k in ("out_a", "out_b", "out_100n", "regin", "sw_in"))
    rc = value(p["en_wait"]) * left(p["en_hold"])
    ramp = 24.6 * 4.7e-6 / (1.1 * value(p["dvdt"]))
    worst: dict[str, float] = {"over": 0.0}
    for en_at in (0.4, 1.2):
        v_in = v_out = en = over = t = 0.0
        least, before, dt, on = port, 0.0, 0.5e-6, False
        while v_out < 5.0:
            t += dt
            if t > 0.2:
                raise RuntimeError("the converter never comes up")
            i_fuse = min(limit, max(0.0, (min(port, ramp * t) - v_in) / 0.25))
            i_pre = max(0.0, (v_in - 0.75 - v_out) / value(p["pre_r"]))
            en += (v_in - en) * dt / rc
            if not on and en >= en_at and v_in > 1.8:
                on, before = True, v_out
            i_conv = 0.0 if not on or v_in < 1.8 else (0.4 if v_out < 1.2 else 1.8)
            v_in += (i_fuse - i_conv - i_pre) * dt / c_in
            v_out = max(0.0, (v_out + (i_pre - (0.02 if v_out > 3 else 0)) * dt / c_out) ** 2 + 2 * 0.8 * v_in * i_conv * dt / c_out) ** 0.5
            over += max(0.0, i_fuse - 0.1) * dt
            least = min(least, v_in) if on else least
        while v_in < port - limit * 0.25 - 0.02 and t < 0.2:      # the input capacitors fill again
            t += dt
            i_fuse = min(limit, (port - v_in) / 0.25)
            v_in += (i_fuse - 0.025) * dt / c_in
            over += max(0.0, i_fuse - 0.1) * dt
        if over > worst["over"]:
            worst = {"over": over, "time": t, "before": before, "least": least}
    return worst


def main() -> None:
    p = parts()
    for s, vf, tol in (("min", "max", 1.01), ("typ", "typ", 1.0), ("max", "min", 0.99)):
        r = light(p, s, vf, tol)
        print(f"light, {s:3} supply: {1e3 * r['i_on']:.1f} mA on, {1e6 * r['i_off']:.2f} uA off, "
              f"{1e9 * r['t_on']:.0f} ns to light, {1e9 * r['t_off']:.0f} ns to dark")
    r = unplugged(p)
    print(f"plug pulled with the gate stuck on: under 10 mA after {1e3 * r['t_10ma']:.1f} ms, under 1 mA after {1e3 * r['t_1ma']:.1f} ms, "
          f"under 0.1 mA (dark to any receiver) after {1e3 * r['t_dark']:.1f} ms")
    for vdd, leak, vol, load in ((3.3, 250e-6, 0.5, 40e-12), (3.45, 5e-6, 0.4, 20e-12)):
        r = receive(p, vdd, leak, vol, load)
        print(f"receive at {vdd} V: high {r['v_high']:.2f} V, low {r['v_low']:.2f} V, {1e9 * r['t_rise']:.0f} ns up to the buffer's 1.87 V")
    print("over-voltage cut-off between {:.2f} and {:.2f} V".format(*trips(p)))
    for v in (5.5, 24.0, 25.2, -24.0):
        r = guard(p, v)
        print(f"port at {v:5.1f} V: {r['v_ovp']:.2f} V on the fuse's OVP pin, {1e3 * abs(r['i_zener']):.3f} mA in the Zener diode")
    for i in (0.217, 0.255, 0.294):
        for port in (4.4, 5.25):
            r = inrush(p, i, port)
            print(f"inrush (COMPUTED), limit {1e3 * i:.0f} mA, port {port} V: {1e6 * r['over']:.0f} uC beyond 100 mA; 5 V rail at "
                  f"{r['before']:.1f} V when the converter starts, its input never under {r['least']:.1f} V, up after {1e3 * r['time']:.0f} ms")


if __name__ == "__main__":
    main()
