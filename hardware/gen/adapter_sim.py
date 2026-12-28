"""What is analog in the eye box's PC adapter, simulated with ngspice at the corners of the makers' figures.

    python3 hardware/gen/adapter_sim.py        prints every result

The values come from the schematic's own part list, so a changed resistor is a changed simulation. No maker
gives a model of the fiber parts or the transistor for ngspice: those here are fitted to the sheets' figures
(docs/hardware/adapter-parts.md). Every peak is taken at a step so small that half of it changes nothing
(`settled`), and that step is printed with it. SIMULATED, not measured; the bench list says what is measured.
"""

from __future__ import annotations

import functools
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
    """The light's current through one bit in two at 1 Mbaud, from the bridge's side of the gate, with the tracks' inductance."""
    return settled(lambda step: _light(p, supply, vf, r_tol, step), 8e-9, i_on=0.2e-3, i_peak=0.5e-3, k_top=0.05, t_on=1e-9, t_off=1e-9)


def _light(p, supply: str, vf: str, r_tol: float, step: float) -> dict[str, float]:
    to_led = way("+5V_SW", ("tx_100n", "1"), ("tx_r", "1")) + way("TX_A", ("tx_r", "2"), ("tx", "2"))
    from_led = way("TX_K", ("tx", "3"), ("fet", "3"))
    rail = SUPPLY[supply] - 0.15 * 0.1        # less the load switch's 150 mohm at 100 mA
    gate = 3.0 if supply == "min" else 3.45
    return spice(f"""light
Vs s 0 {rail}
R1 s l {value(p['tx_r']) * r_tol}
La l a {to_led * TRACK}
Lk k q {from_led * TRACK}
{led('led', 'a', 'k', vf)}{fet('q', 'g', 1.45 if supply == 'min' else 1.05)}
Vg gd 0 PULSE(0 {gate} 1u 2n 2n 0.998u 2u)
Rg gd g 30
Rd g 0 {value(p['light_down'])}
.tran {step} 8u 0 {step}
.meas tran i_peak MAX i(Vled) FROM=2u TO=8u
.meas tran k_top MAX v(q) FROM=2u TO=8u
.meas tran i_on AVG i(Vled) FROM=5.5u TO=5.9u
.meas tran i_off MAX i(Vled) FROM=6.5u TO=6.9u
.meas tran t_on TRIG v(gd) VAL=1.5 RISE=3 TARG i(Vled) VAL=0.035 RISE=3
.meas tran t_off TRIG v(gd) VAL=1.5 FALL=3 TARG i(Vled) VAL=0.035 FALL=3
.end
""")


def unplugged(p) -> dict[str, float]:
    return settled(lambda step: _unplugged(p, step), 100e-6, t_1ma=0.1e-3, t_dark=0.1e-3, t_10ma=0.1e-3)


def _unplugged(p, step: float) -> dict[str, float]:
    """The worst that can be thought up: the gate stuck on, the plug pulled. How long do the capacitors feed the light?
    Everything on both 5 V rails at its full marked value + 10 %; the switch's own discharge is left out."""
    c = 1.1 * sum(value(q) for q in p.values() if q.ref.startswith("C") and set(q.nets.values()) & {"+5V", "+5V_SW", "RX_VCC"}
                  and "GND" in q.nets.values())
    return spice(f"""unplugged
C1 s 0 {c} IC={SUPPLY['max']}
R1 s a {value(p['tx_r'])}
{led('led', 'a', 'k', 'min')}Vk k 0 0
.tran {step} 100m 0 {step} UIC
.meas tran t_1ma WHEN i(Vled)=1m FALL=1
.meas tran t_dark WHEN i(Vled)=0.1m FALL=1
.meas tran t_10ma WHEN i(Vled)=10m FALL=1
.end
""")


def receive(p, vdd: float, leak: float, vol: float, load: float) -> dict[str, float]:
    return settled(lambda step: _receive(p, vdd, leak, vol, load, step), 8e-9, v_high=0.05, v_low=0.05, t_rise=1e-9)


def _receive(p, vdd: float, leak: float, vol: float, load: float, step: float) -> dict[str, float]:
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
.tran {step} 8u 0 {step}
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
    return settled(lambda step: _inrush(p, limit, port, step), 2e-6, over=0.5e-6, least=0.05, before=0.05)


def _inrush(p, limit: float, port: float, dt: float) -> dict[str, float]:
    """The charge (coulombs) taken beyond 100 mA while the port comes up. A sum in steps of `dt`, not a circuit.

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
        least, before, on = port, 0.0, False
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


#: What a mm of track and a ceramic with its vias add, henries.
TRACK, OWN = 0.8e-9, 1.0e-9


@functools.lru_cache(maxsize=None)
def way(net: str, a: tuple[str, str], b: tuple[str, str]) -> float:
    """The length in mm of the shortest way along the committed board's tracks from one role's pad to another's."""
    import adapter_board
    import hub_common
    import kicad_pcb
    kicad_pcb.FPROOT, kicad_pcb.LOCAL_FPROOT = hub_common.footprint_dir(), gen_adapter.OUT / "lib"
    text = (gen_adapter.OUT / f"{gen_adapter.NAME}.kicad_pcb").read_text()
    p = parts()
    pads = [q for role, part in p.items() for q in adapter_board.pads_of(part.ref, *part.footprint.split(":"), *adapter_board.AT[role], part.nets)
            if q.net == net]
    graph: dict[tuple, list[tuple[tuple, float]]] = {}

    def join(m, n, mm):
        graph.setdefault(m, []).append((n, mm))
        graph.setdefault(n, []).append((m, mm))

    dots = set()
    for x0, y0, x1, y1, layer in re.findall(r"\(segment\n\t\t\(start (\S+) (\S+)\)\n\t\t\(end (\S+) (\S+)\)\n\t\t\(width \S+\)\n\t\t\(layer \"(\w)\.Cu\"\)\n"
                                            r"\t\t\(net \"" + re.escape(net) + r"\"\)", text):
        m, n = (float(x0), float(y0), layer), (float(x1), float(y1), layer)
        join(m, n, math.dist(m[:2], n[:2]))
        dots |= {m, n}
    for x, y in re.findall(r"\(via\n\t\t\(at (\S+) (\S+)\)\n(?:\t\t(?!\(net ).*\n)*\t\t\(net \"" + re.escape(net) + r"\"\)", text):
        m, n = (float(x), float(y), "F"), (float(x), float(y), "B")
        join(m, n, 1.6)
        dots |= {m, n}
    for q in pads:      # a track may end anywhere on a pad; the way through the pad counts
        for d in dots:
            if d[2] == "F" and abs(d[0] - q.x) <= q.w / 2 + 0.05 and abs(d[1] - q.y) <= q.h / 2 + 0.05:
                join(d, (q.ref, q.num), math.dist(d[:2], (q.x, q.y)))
    # a track that starts on another's middle
    for m in dots:
        for n in list(dots):
            for k, mm in list(graph[n]):
                if len(k) == 3 and k[2] == n[2] == m[2] and m not in (n, k) and mm > 0 and abs(math.dist(n[:2], m[:2]) + math.dist(m[:2], k[:2]) - mm) < 1e-4:
                    join(m, n, math.dist(m[:2], n[:2]))
    start, goal = (p[a[0]].ref, a[1]), (p[b[0]].ref, b[1])
    far, todo = {start: 0.0}, {start}
    while todo:
        m = min(todo, key=far.get)
        todo.remove(m)
        for n, mm in graph.get(m, []):
            if far[m] + mm < far.get(n, 1e9) - 1e-9:
                far[n] = far[m] + mm
                todo.add(n)
    if goal not in far:
        raise RuntimeError(f"{net}: no way from {a} to {b}")
    return far[goal]


def settled(run, step: float, **within: float) -> dict[str, float]:
    """`run(step)` again and again with half the largest step, until no figure named in `within` moves by more than it says.
    The step stands in the answer, and by how much the figures moved from the first step to the last."""
    first = last = run(step)
    for _ in range(14):
        step /= 2
        now = run(step)
        still = all(abs(now[k] - last[k]) <= d for k, d in within.items())
        last = now
        if still:
            return {**now, "step": step, "moved": max(abs(now[k] - first[k]) for k in within)}
    raise RuntimeError(f"does not settle at a step of {step} s: {last}")


#: The clamp conducts from 28.9 to 31.9 V and has 42.1 V at 9.5 A: here the late end, a junction each way round.
CLAMP = {"SMAJ26CA": 31.2}
#: Volts from, volts to, amperes the fuse draws before and after 100 us: what is done to the plug.
SURGES = {"24 V plugged in live": (0.0, 24.0, 0.0, 0.0), "-24 V plugged in live": (0.0, -24.0, 0.0, 0.0),
          "5 V plugged in live": (0.0, 5.25, 0.0, 0.0), "24 V, shorted to ground at the supply": (24.0, 0.0, 0.0, 0.0),
          "5 V, shorted to ground at the supply": (5.25, 0.0, 0.0, 0.0), "5 V, the fuse cuts off 0.6 A": (5.25, 5.25, 0.6, 0.0)}


def surge(p, what: str, cable: float, left_in: float, step: float) -> dict[str, float]:
    """What the fuse's input and its sensing pin see. `cable` is the cable's inductance, `left_in` the share the input capacitors have."""
    v0, v1, i0, i1 = SURGES[what]
    plug_clamp = min(way("VBUS", ("usb", n), ("tvs", "1")) for n in ("A4", "A9", "B4", "B9"))
    clamp_1u, u_100n, fuse_in = way("VBUS", ("tvs", "1"), ("in_1u", "1")), way("VBUS", ("in_1u", "1"), ("in_100n", "1")), way("VBUS", ("in_100n", "1"), ("fuse", "1"))
    top, mid, low = (value(p[k]) for k in ("ovp_top", "ovp_mid", "ovp_low"))
    r = spice(f"""surge
Vs s 0 PULSE({v0} {v1} 1u 10n 10n 1 2)
Lc s a {cable}
Rc a j 0.05
L1 j d {plug_clamp * TRACK}
D1 x d tvs
D2 x 0 tvs
.model tvs D(IS=1e-14 N=1 BV={CLAMP[p['tvs'].value]} IBV=1m RS=0.53 CJO=300p)
L2 d e {clamp_1u * TRACK}
C1 e e1 {value(p['in_1u']) * left_in}
L3 e1 e2 {OWN}
R3 e2 0 0.01
L4 e f {u_100n * TRACK}
C2 f f1 {value(p['in_100n']) * left_in}
L5 f1 f2 {OWN}
R5 f2 0 0.02
L6 f u {fuse_in * TRACK}
C3 u 0 50p
Iu u 0 PULSE({i0} {i1} 1u 1u 1u 1 2)
Rt u m {top}
Rm m o {mid}
Rl o 0 {low}
Dz 0 m zen
.model zen D(IS=1e-14 N=1.1 BV=7.9 IBV=5m CJO=150p)
.tran {step / 2} 60u 0 {step}
.meas tran v_top MAX v(u)
.meas tran v_low MIN v(u)
.meas tran o_top MAX v(o)
.meas tran o_low MIN v(o)
.end
""")
    return r


def surges(p) -> dict[str, dict[str, float]]:
    """Every surge at its worst over cables of 0.3 to 3 uH and capacitors with 60 to 110 % left. The step starts at 40 ns, a fifth of the
    quickest swing between the capacitors, lest two coarse steps agree on a peak that both miss."""
    out = {}
    for what in SURGES:
        volts = 0.5 if "24" in what else 0.05
        runs = [settled(lambda s: surge(p, what, cable, share, s), 40e-9, v_top=volts, v_low=volts, o_top=0.05, o_low=0.05)
                for cable in (0.3e-6, 1e-6, 3e-6) for share in (0.6, 1.1)]
        out[what] = {"v_top": max(r["v_top"] for r in runs), "v_low": min(r["v_low"] for r in runs), "o_top": max(r["o_top"] for r in runs),
                     "o_low": min(r["o_low"] for r in runs), "step": min(r["step"] for r in runs), "moved": max(r["moved"] for r in runs)}
    return out


def _short(p, where: str, ohms: float, catch: bool, step: float) -> dict[str, float]:
    """A dead short to ground inside the board. `fuse`: on VSAFE at the converter; U101 lets go within 0.25 us (0.5 us here) of 0.5 A,
    and holds its current limit after. `switch`: on +5V_SW at the light's resistor; U104 does not let go: it goes on feeding,
    for 2 us (4 us here) with nothing to hold it but its own 89 mohm, then with 0.9 A at the most."""
    diode = (f"Ld o od {way('VSAFE', ('fuse', '15'), ('catch_fuse', '1')) * TRACK + OWN}\nDs 0 od {p['catch_fuse'].value}\n"
             f".model B340A D(IS=2e-6 N=1.05 RS=0.04 CJO=500p)\n") if where == "fuse" and catch else ""     # 0.50 V at 3 A, 200 pF at 4 V
    if where == "fuse":
        a = way("VBUS", ("in_100n", "1"), ("fuse", "1")) * TRACK
        b = way("VSAFE", ("fuse", "15"), ("buck_in", "1")) * TRACK
        feed = f"Vs s 0 5.25\nLs s h 1u IC=0.1\nRs h i1 0.05\nC1 i1 i2 {left(p['in_1u'], False)} IC=5.2\nL1 i2 i3 {OWN}\nR1 i3 0 0.01\nLa i1 i {a}\nCi i 0 100p IC=5.2\n"
        ron, limit, late, c_out = 0.10, 0.294, 0.5e-6, 2 * left(p["buck_in"], False)
        rest = f"Lb o c {b} IC=0.1\nC2 c c1 {c_out} IC=5.2\nL2 c1 c2 {OWN / 2}\nR2 c2 0 0.004\nLx c x {OWN}\n"
    else:
        a = way("+5V", ("out_a", "1"), ("sw_in", "1")) * TRACK
        b = way("+5V", ("sw_in", "1"), ("switch", "1")) * TRACK
        c = way("+5V_SW", ("switch", "6"), ("tx_4u7", "1")) * TRACK
        d = way("+5V_SW", ("tx_4u7", "1"), ("tx_r", "1")) * TRACK
        feed = (f"C1 s s1 {2 * left(p['out_a'], False)} IC=5.05\nL1 s1 s2 {OWN / 2}\nR1 s2 0 0.004\nIc 0 s 1\nLa s i1 {a} IC=0\n"
                f"C3 i1 i2 {left(p['sw_in'], False)} IC=5.05\nL3 i2 i3 {OWN}\nR3 i3 0 0.01\nLb i1 i {b} IC=0\nCi i 0 100p IC=5.05\n")
        ron, limit, late = 0.089, 0.9, 4e-6
        rest = f"Lc o c {c} IC=0\nC2 c c1 {left(p['tx_4u7'], False)} IC=5.05\nL2 c1 c2 {OWN}\nR2 c2 0 0.006\nLx c x {d}\n"
    after = 5.2 if where == "fuse" else 5.05
    return spice(f"""short
{feed}Bsw i o I = v(i,o) > 0 ? min(v(i,o)/{ron}, v(l)) : v(i,o)/{ron}
Vl l 0 PWL(0 1000 {1e-6 + late} 1000 {1.001e-6 + late} 60 {1.1e-6 + late} {0.0 if where == 'fuse' else limit} 9u {limit if where == 'switch' else 0.0} 12u {limit})
Co o 0 200p IC={after}
{diode}{rest}Sx x 0 k 0 dead
.model dead SW(VT=0.5 VH=0 RON={ohms} ROFF=1G)
Vk k 0 PULSE(0 1 1u 10n 10n 1 2)
Rk k 0 1k
.tran {step} 40u 0 {step} UIC
.meas tran i_top MAX v(i)
.meas tran i_low MIN v(i)
.meas tran o_top MAX v(o)
.meas tran o_low MIN v(o)
.meas tran c_low MIN v(c)
.meas tran amps MAX i(Lb) FROM=1u
.end
""")


def shorts(p, catch: bool = True) -> dict[str, dict[str, float]]:
    """Both dead shorts at their worst over 3 to 30 mohm."""
    out = {}
    for where in ("fuse", "switch"):
        runs = [settled(functools.partial(_short, p, where, ohms, catch), 4e-9, i_top=0.5, o_low=0.05, c_low=0.05) for ohms in (0.003, 0.01, 0.03)]
        out[where] = {k: (min if k.endswith("low") or k == "step" else max)(r[k] for r in runs) for k in runs[0]}
    return out


#: TLV803EA29R (SLVSES2J 7.5, 7.6): it lets go once 3.3 V has stood above VIT+ for tD; it pulls again under VIT-.
HOLD, VIT = (0.130, 0.270), {"fall": (0.98 * 2.93, 1.02 * 2.93), "rise": (0.98 * 2.93 * 1.009, 1.02 * 2.93 * 1.015)}


def start(p, port: float, i_dvdt: float = 4.7e-6, gap: float | None = None, limit: float = 0.255, c_rst: float = 0.0,
          dt: float = 2e-6) -> dict[str, float]:
    """The bridge's supply and its reset pin while the plug goes in, and again after it was out for `gap` seconds. A sum in steps
    of 2 us, not a circuit; at 1 us no time moves by more than 0.1 ms and no voltage by more than 0.05 V (2026-12-28).

    3.3 V follows the 5 V rail less 0.1 V up to 3.45 V. While the plug is out the bridge goes on taking 20 mA, or 0.1 mA under 2.9 V.
    `held` is the supervisor's hold at its shortest; with `c_rst` there is no supervisor but a capacitor at the pin instead.
    Times are seconds from the (second) plugging in; `at_3v0` is the pin's voltage when 3.3 V passes 3.0 V; `early` is how long
    the pin stood above its 0.6 V while 3.3 V was between 1.0 V and the supervisor's least threshold."""
    c_in = sum(value(p[k]) for k in ("buck_in", "buck_in_b", "buck_in_100n"))
    c_out = sum(value(p[k]) for k in ("out_a", "out_b", "out_100n", "regin", "sw_in"))
    rc_en, r_rst = value(p["en_wait"]) * value(p["en_hold"]), value(p["rst"])
    ramp = 24.6 * i_dvdt / value(p["dvdt"])
    v_in, v_out, en, rst, good, out = 0.0, 0.0, 0.0, 0.0, 0.0, {}

    def step(t: float, plugged: bool) -> float:
        nonlocal v_in, v_out, en, rst, good
        i_fuse = min(limit, max(0.0, (min(port, ramp * t) - v_in) / 0.25)) if plugged else 0.0
        i_pre = max(0.0, (v_in - 0.75 - v_out) / value(p["pre_r"]))
        en += (v_in - en) * dt / rc_en
        load = 0.020 if v_out > 3.0 else 0.0001
        i_conv = 0.0
        if en >= 0.8 and v_in > 1.8:
            i_conv = (0.4 if v_out < 1.2 else 1.8) if v_out < 5.0 else min(1.8, load * v_out / 0.8 / v_in)
        v_in = max(0.0, v_in + (i_fuse - i_conv - i_pre) * dt / c_in)
        v_out = max(0.0, (v_out + (i_pre - load) * dt / c_out) ** 2 + 2 * 0.8 * v_in * i_conv * dt / c_out) ** 0.5
        vdd = min(3.45, max(0.0, v_out - 0.1))
        if c_rst:
            rst += (vdd - rst) * dt / (r_rst * c_rst)
        else:
            good = good + dt if vdd > VIT["rise"][1] or (good and vdd > VIT["fall"][1]) else 0.0
            rst = vdd if good > HOLD[0] else min(vdd, 0.3)
        return vdd

    if gap is not None:
        for k in range(int(0.4 / dt)):
            step(k * dt, True)
        for k in range(int(gap / dt)):
            out["fell_to"] = step(k * dt, False)
    early, before = 0.0, out.get("fell_to", 0.0)
    for k in range(int(0.4 / dt)):
        t, vdd = k * dt, step(k * dt, True)
        if before < 0.1 <= vdd:
            out["from"] = t
        if before < 3.0 <= vdd:
            out.update(at_3v0=rst, reached=t, ramp=t - out.get("from", 0.0))
        if rst > 0.6 and 1.0 < vdd < VIT["fall"][0]:
            early += dt
        if rst > 0.75 * vdd and vdd > 3.0 and "released" not in out:
            out["released"] = t
        before = vdd
    return {**out, "early": early}


def main() -> None:
    p = parts()
    for s, vf, tol in (("min", "max", 1.01), ("typ", "typ", 1.0), ("max", "min", 0.99)):
        r = light(p, s, vf, tol)
        print(f"light, {s:3} supply: {1e3 * r['i_on']:.1f} mA on, {1e6 * r['i_off']:.2f} uA off, "
              f"{1e9 * r['t_on']:.0f} ns to light, {1e9 * r['t_off']:.0f} ns to dark; peak {1e3 * r['i_peak']:.1f} mA, "
              f"{r['k_top']:.1f} V at the transistor (step {1e9 * r['step']:.1f} ns)")
    r = unplugged(p)
    print(f"plug pulled with the gate stuck on: under 10 mA after {1e3 * r['t_10ma']:.1f} ms, under 1 mA after {1e3 * r['t_1ma']:.1f} ms, "
          f"under 0.1 mA (dark to any receiver) after {1e3 * r['t_dark']:.1f} ms (step {1e6 * r['step']:.0f} us)")
    for vdd, leak, vol, load in ((3.3, 250e-6, 0.5, 40e-12), (3.45, 5e-6, 0.4, 20e-12)):
        r = receive(p, vdd, leak, vol, load)
        print(f"receive at {vdd} V: high {r['v_high']:.2f} V, low {r['v_low']:.2f} V, {1e9 * r['t_rise']:.0f} ns up to the buffer's 1.87 V (step {1e9 * r['step']:.1f} ns)")
    for what, r in surges(p).items():
        print(f"{what}: fuse's input {r['v_low']:.1f} to {r['v_top']:.1f} V, its OVP pin {r['o_low']:.2f} to {r['o_top']:.2f} V "
              f"(step {1e9 * r['step']:.0f} ns at the least; moved by {r['moved']:.2f} V from the first)")
    for where, r in shorts(p).items():
        print(f"dead short behind the {where}: its output {r['o_low']:.2f} V at the lowest, its input {r['i_low']:.2f} to {r['i_top']:.1f} V, "
              f"{r['amps']:.0f} A for an instant (step {1e9 * r['step']:.2f} ns at the least)")
    print("over-voltage cut-off between {:.2f} and {:.2f} V".format(*trips(p)))
    for v in (5.5, 24.0, 25.2, -24.0):
        r = guard(p, v)
        print(f"port at {v:5.1f} V: {r['v_ovp']:.2f} V on the fuse's OVP pin, {1e3 * abs(r['i_zener']):.3f} mA in the Zener diode")
    for port in (4.4, 5.0, 5.25):
        for i in (4.0e-6, 5.5e-6):
            r = start(p, port, i)
            print(f"plugged in (SIMULATED in steps), port {port} V, ramp current {1e6 * i} uA: the bridge's supply rises in {1e3 * r['ramp']:.1f} ms; "
                  f"reset ends {1e3 * r['released']:.0f} ms after the plug")
        r = start(p, port, c_rst=1e-6)
        print(f"    1 uF at the reset pin instead: {r['at_3v0']:.2f} V there when the supply passes 3.0 V (low is 0.6 V at most)")
        for gap in (0.005, 0.02, 0.05, 0.2):
            r, q = start(p, port, gap=gap), start(p, port, gap=gap, c_rst=1e-6)
            print(f"    out for {1e3 * gap:.0f} ms: supply falls to {r['fell_to']:.2f} V; supervisor lets go at "
                  f"{1e3 * r['released']:.0f} ms; with 1 uF instead the pin is at {q.get('at_3v0', float('nan')):.2f} V")
    for i in (0.217, 0.255, 0.294):
        for port in (4.4, 5.25):
            r = inrush(p, i, port)
            print(f"inrush (COMPUTED), limit {1e3 * i:.0f} mA, port {port} V: {1e6 * r['over']:.0f} uC beyond 100 mA; 5 V rail at "
                  f"{r['before']:.1f} V when the converter starts, its input never under {r['least']:.1f} V, up after {1e3 * r['time']:.0f} ms (step {1e6 * r['step']:.2f} us)")


if __name__ == "__main__":
    main()
