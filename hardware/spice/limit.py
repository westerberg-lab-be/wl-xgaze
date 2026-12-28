"""The limit board in ngspice (WELFARE ITEM 2): the drawing itself, part by part, from KiCad's netlist, between the box's 15 V switch, the lamp's driver and an LED.

Nothing is typed in twice: a part added to the drawing without a model here stops the run, and a changed resistor changes the simulation. A fault is one
change to one part: `Fault("open", "R105")`, `Fault("short", "Q103", ("2", "3"))`, `Fault("stuck", "U203", ("2",), 3.3)`.

**What the models are. SIMULATED is not measured, and the bench has the last word.**
- **Our own, no maker's model used here:** every chip, from its data sheet's figures (gain, bandwidth, slew rate, swing, thresholds, output resistance; offsets are given by the caller); the
  transistors AO3400A, AO3401A and IXTP15N50L2 as a square law with the sheets' threshold, resistance and capacitances (for the IXTP15N50L2 no model was found on the
  maker's pages); BC817, BAT54 as plain textbook devices.
- **The LED:** a diode through the bench page's expected points for the M850LP1 (2.55 V at 10 mA, 2.72 at 100 mA, 3.35 at 1.5 A), moved by -3 mV/K. ASSUMED until real ones are measured.
- **The driver and the box's switch are stand-ins:** Thorlabs publishes neither circuit nor values, so coil, capacitors and voltage are swept.
- TI's own models of the OPA192 and INA299 were not run. An independent reviewer's model of the loop, written from the sheets without ours, gave the same peaks (2 to 4 A for some 20 to 70 us).
- ngspice does not tell capitals apart, so no node of the bench may have the name of a net; a test holds that. Until 2026-12-28 the source for heat was `hot`, also a net: HOT_N was wrong in every run
  before, and nothing else, since that net drives only that answer's transistor.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "gen"))
from limit_net import on_the_legs  # noqa: E402

LIMIT = Path(__file__).resolve().parent.parent / "limit" / "limit.kicad_sch"

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse(text: str) -> list:
    stack: list[list] = [[]]
    for m in _TOKEN.finditer(text):
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m.group(3) if m.group(3) is not None else m.group(4))
    return stack[0][0]


def _kids(node: list, key: str) -> list:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def _val(node: list, key: str) -> str:
    found = _kids(node, key)
    return found[0][1] if found and len(found[0]) > 1 else ""


@dataclass
class Part:
    value: str
    sym: str
    mpn: str
    dnp: bool
    pins: dict[str, str] = field(default_factory=dict)  # pin -> net
    legs: bool = False  # not on the board: soldered to the transistor's own legs


def drawing(sch: Path = LIMIT) -> dict[str, Part]:
    """ref -> part, as KiCad exports it."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "n.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sch)], check=True, capture_output=True)
        tree = parse(out.read_text())
    parts = {}
    for c in _kids(_kids(tree, "components")[0], "comp"):
        fields = {_val(f, "name"): f[2] for g in _kids(c, "fields") for f in _kids(g, "field") if len(f) > 2 and isinstance(f[2], str)}
        parts[_val(c, "ref")] = Part(_val(c, "value"), _val(_kids(c, "libsource")[0], "part"), fields.get("MPN", ""),
                                     any(_val(p, "name") == "dnp" for p in _kids(c, "property")))
    for n in _kids(_kids(tree, "nets")[0], "net"):
        for x in _kids(n, "node"):
            parts[_val(x, "ref")].pins[_val(x, "pin")] = _val(n, "name")
    parts.update({r: Part(p["value"], "R", p["mpn"], False, p["pins"], legs=True) for r, p in on_the_legs(sch).items()})
    return parts


def number(value: str) -> float:
    m = re.match(r"([\d.]+)\s*([pnumkM]?)", value)
    return float(m[1]) * {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}[m[2]]


# --- the resistors a person chooses at sealing (docs/hardware/limit-board.md)
def r_limit(amps: float) -> float:
    return 23.008e3 / (1.5 * amps) - 11e3


def r_over(amps: float) -> float:
    want = 1.05 * 1.5 * amps / 80e-6
    return 1 / (1 / want - 1 / 26.1e3)


def r_low(volts: float) -> float:
    assert volts < 4.95, "no resistor to 0 V gives that from 2.5 V"
    return 10e3 * (volts / 2) / (2.5 - volts / 2)


def r_high(volts: float) -> float:
    return 10e3 * (2.5 - volts / 2) / (volts / 2)


@dataclass(frozen=True)
class Seal:
    amps: float = 1.088
    low: float = 2.425
    high: float = 2.700

    def ohms(self) -> dict[str, float]:
        return {"R_LIMIT_A": r_limit(self.amps) / 2, "R_LIMIT_B": r_limit(self.amps) / 2, "R_OVER": r_over(self.amps), "R_LOW_A": r_low(self.low) / 2,
                "R_LOW_B": r_low(self.low) / 2, "R_HIGH_A": r_high(self.high) / 2, "R_HIGH_B": r_high(self.high) / 2}


@dataclass(frozen=True)
class Fault:
    kind: str  # open, short, stuck, dead
    ref: str
    pins: tuple[str, ...] = ()
    volts: float = 0.0

    def __str__(self) -> str:
        return f"{self.ref} {self.kind} {'-'.join(self.pins)}{f' at {self.volts:g} V' if self.kind == 'stuck' else ''}".replace("  ", " ").strip()


@dataclass(frozen=True)
class Led:
    """V at 10 mA and 25 C; Ohm; K. The right one is 2.55, the wrong one (M940L3) 2.25."""

    v10: float = 2.55
    ohm: float = 0.33
    temp: float = 25.0

    def lines(self, a: str, k: str) -> str:
        nvt = 0.0621
        isat = 0.01 / 2.718281828 ** ((self.v10 - 0.01 * self.ohm - 0.003 * (self.temp - 25)) / nvt)
        return f"Rled {a} led_i {self.ohm}\nVled led_i led_j 0\nBled led_j {k} I = {isat:.6e}*(exp(min((v(led_j)-v({k}))/{nvt},60))-1)\nCled led_j {k} 1n\n"


@dataclass(frozen=True)
class Tol:
    """How far the parts are off, for the limit's accuracy."""

    shunt: float = 1.0
    gain: float = 1.0
    ina_offset: float = 0.0  # V at the input
    op_offset: float = 0.0
    ref: float = 1.0
    top: float = 1.0  # 1.00k and chosen
    bottom: float = 1.0  # the two 20.0k
    vofs: float = 1.0


# ngspice's own node names: no + and no space
def nn(net: str) -> str:
    return "0" if net == "GND" else re.sub(r"[^a-z0-9_]", "", net.lower().replace("+", "p").replace("/", "_").replace("(", "_").replace(")", "_").replace("-", "_"))


MODELS = """
.model pmeg d(is=5e-6 n=1.05 rs=30m cjo=300p eg=0.69 xti=2)
.model bat54 d(is=2e-7 n=1.05 rs=1 cjo=10p eg=0.69 xti=2)
.model bc817 npn(is=3e-14 bf=350 cjc=6p cje=40p tf=0.6n rb=20 rc=0.3 re=0.15 vaf=80)
.model d4148 d(is=4e-9 n=1.9 rs=0.6 cjo=2p tt=4n)
.model odio d(is=1e-14 n=0.2 rs=1 eg=0.1 xti=0)
* a square law, a resistance, three capacitances and the body diode; type 1 or -1
.subckt fet d g s vto=1 kp=60 rd=7m rs=7m cgs=600p cgd=80p cds=60p type=1
Rd d di {rd}
Rs si s {rs}
Bov ov 0 V = 0.05*ln(1+exp(min(({type}*v(g,si)-{vto})/0.05,200)))
Bd di si I = {type}*0.5*{kp}*v(ov)*v(ov)*tanh(2*{type}*v(di,si)/(v(ov)+0.05))
Rov ov 0 1meg
Cgs g si {cgs}
Cgd g di {cgd}
Cds di si {cds}
Bdb si di I = {type}*1e-10*(exp(min({type}*v(si,di)/0.0285,35))-1)
.ends
"""


def _logic(name: str, out: str, vcc: str, high: str, delay: str = "200n") -> str:
    """A push-pull output of 25 Ohm that follows `high` (0 to 1) after a delay, and falls away with its supply."""
    return (f"B{name} {name}_t 0 V = {high}\nR{name}t {name}_t {name}_d 1k\nC{name}t {name}_d 0 {float(delay[:-1]) / 0.69:.3g}p\n"
            f"B{name}o {name}_o 0 V = v({vcc})*0.5*(1+tanh(12*(v({name}_d)-0.5)))\nR{name}o {name}_o {out} 25\n")


def _pos(x: str, e: float = 1e-3) -> str:
    """max(x, 0) without the corner that stops ngspice."""
    return f"(0.5*(({x})+sqrt(({x})*({x})+{e * e:g})))"


def _low(a: str, b: str, e: float = 1e-2) -> str:
    """min(a, b), smooth."""
    return f"(0.5*(({a})+({b})-sqrt((({a})-({b}))*(({a})-({b}))+{e * e:g})))"


def _step(a: str, b: str = "1.4", k: float = 12) -> str:
    return f"0.5*(1+tanh({k}*(v({a})-({b}))))"


def _open_out(name: str, plus: str, minus: str, out: str, vcc: str, offset: float = 0.0) -> str:
    """An open output: 120 Ohm to 0 V while plus is under minus, open without a supply; 1 us."""
    return (f"B{name} {name}_t 0 V = 0.5*(1+tanh(4000*(v({minus})-v({plus})-({offset}))))*0.5*(1+tanh(10*(v({vcc})-2)))\nR{name}t {name}_t {name}_d 1k\nC{name}t {name}_d 0 1n\n"
            f"B{name}o {out} 0 I = v({out})/120*0.5*(1+tanh(12*(v({name}_d)-0.5)))\n")


def _amp(name: str, plus: str, minus: str, out: str, vcc: str, offset: float, gbw: float, slew: float, rout: float, imax: float) -> str:
    """An operational amplifier: a gain-bandwidth, a slew rate, its rails, an output resistance and an output current limit."""
    cc = 1e-9
    gm, isl = 6.283 * gbw * cc, slew * cc
    return (f"B{name}g 0 {name}_x I = {isl:.4e}*tanh({gm / isl:.4e}*(v({plus})-v({minus})+({offset})))\nC{name} {name}_x 0 {cc}\nR{name} {name}_x 0 1e9\n"
            f"B{name}h {name}_x 0 I = {_pos(f'v({name}_x)-v({vcc})', 1e-2)}-{_pos(f'-v({name}_x)', 1e-2)}\n"
            f"B{name}o 0 {out} I = {imax}*tanh((v({name}_x)-v({out}))/{rout * imax:.4e})\n")


def _sense(name: str, plus: str, minus: str, ref: str, out: str, vcc: str, gain: float, offset: float, floor: float = 0.0, bandwidth: float = 650e3, slew: float = 2.5e6) -> str:
    """A current-sense amplifier of gain 20."""
    cc = 1e-9
    r = 1 / (6.283 * bandwidth * cc)
    return (f"B{name}i 0 {name}_x I = {slew * cc:.4e}*tanh((20*{gain}*(v({plus})-v({minus})+({offset}))+v({ref})-v({name}_x))/{r * slew * cc:.4e})\nC{name} {name}_x 0 {cc}\nR{name} {name}_x 0 1e12\n"
            f"B{name}o {name}_o 0 V = {_low(f"{floor}+" + _pos(f"v({name}_x)-{floor}"), _pos(f"v({vcc})"))}\nR{name}o {name}_o {out} 5\n")


def part_lines(ref: str, p: Part, seal: Seal, tol: Tol, led_hot: bool, extra: dict) -> str:
    n = {k: nn(v) for k, v in p.pins.items()}
    x = ref.lower()
    if p.sym == "TestPoint" or p.sym.startswith("Conn_") or p.sym in ("ESD2CAN24", "MountingHole_Pad"):
        return ""
    if p.sym == "R":
        if p.dnp and p.value not in seal.ohms():
            return ""
        ohm = seal.ohms()[p.value] if p.dnp else number(p.value)
        if p.value == "75m":
            ohm *= tol.shunt if "LED_S" in p.pins.values() else 1
        if p.value in ("R_LIMIT_A", "R_LIMIT_B") or set(p.pins.values()) == {"REF25", "THR_TOP"}:
            ohm *= tol.top
        if set(p.pins.values()) == {"THR", "VOFS"}:
            ohm *= tol.bottom
        return f"R{x} {n['1']} {n['2']} {ohm}\n"
    if p.sym in ("C", "C_Polarized"):
        esr = 0.06 if p.sym == "C_Polarized" else 0.005
        farad = number(p.value) * (extra.get("damper", 1.0) if p.sym == "C_Polarized" else 1.0)
        return f"C{x} {n['1']} {x}_e {farad}\nR{x}e {x}_e {n['2']} {esr}\n"
    if p.mpn == "AO3400A":
        return f"X{x} {n['3']} {n['1']} {n['2']} fet vto=1.05 kp=60\n"
    if p.mpn == "BSS138LT1G":
        return f"X{x} {n['3']} {n['1']} {n['2']} fet vto=1.2 kp=0.3\n"
    if p.mpn == "AO3401A":
        return f"X{x} {n['3']} {n['1']} {n['2']} fet vto=0.9 kp=30 rd=14m rs=14m type=-1\n"
    if p.mpn == "IXTP15N50L2":
        # 0.48 Ohm at 10 V, 6.3 S at 7.5 A, 4.1 nF; Crss held at 500 pF (68 pF at 25 V, more near 0 V)
        return f"X{x} {n['2']} {n['1']} {n['3']} fet vto={extra.get('vth', 3.6)} kp=2.65 rd=0.30 rs=0.02 cgs=4n cgd=500p cds=600p\n"
    if p.mpn == "BC817-40LT1G":
        return f"Q{x} {n['3']} {n['1']} {n['2']} bc817\n"
    if p.sym == "D_Schottky":
        return f"D{x} {n['2']} {n['1']} pmeg\n"
    if p.sym == "1N4148W":
        return f"D{x} {n['2']} {n['1']} d4148\n"
    if p.sym == "BAT54":
        return f"D{x} {n['1']} {n['3']} bat54\n"
    if p.sym == "D_Zener":  # 0.7 V forward; a soft knee, as low-voltage ones have: 1 mA some 0.5 V under the nominal figure
        volts = {"MMSZ5231BT1G": 5.1, "MMSZ5242BT1G": 12.0}[p.mpn]
        return f"B{x} {n['1']} {n['2']} I = 1m*exp(min((v({n['1']})-v({n['2']})-{volts - 0.5})/0.16,5))-1e-9*exp(min((v({n['2']})-v({n['1']}))/0.04,18))\n"
    if p.sym == "MCR08B":  # fires at 0.7 V on its gate and only by it, some 30 us late (its sheet: 1.25), holds until its current falls under 3 mA
        return (f"R{x}g {n['3']} {x}_g 20\nD{x}g {x}_g {n['1']} odio\nV{x} {n['2']} {x}_a 0\n"
                f"B{x}s 0 {x}_s I = 1m*({_step(n['3'], '0.7', 60)}+0.5*(1+tanh((i(V{x})-3m)/0.5m))*tanh(5*{_pos(f'v({x}_s)-0.02', 1e-3)})-2*v({x}_s))\nC{x}s {x}_s 0 100n\nR{x}s {x}_s 0 1e9\n"
                f"B{x} {x}_a {n['1']} I = 0.5*(1+tanh(20*(v({x}_s)-0.3)))*{_pos(f"v({x}_a)-v({n['1']})-0.9", 1e-2)}/0.4\n")
    if p.sym == "INA299":
        limiter = "LED_S" in p.pins.values()
        return _sense(x, n["3"], n["4"], n["5"], n["1"], n["6"], tol.gain if limiter else 1.0, tol.ina_offset if limiter else 0.0, extra.get("floor", 0.0))
    if p.sym == "INA301":
        return (f"B{x}s {x}_lim 0 V = min(v({n['3']}), v({n['1']}))\nB{x}q {n['1']} {n['3']} I = 80u*{_step(n['1'], '2')}*tanh(5*max(v({n['1']})-v({n['3']}),0))\n"
                + _sense(x, n["8"], n["7"], "0", f"{x}_out", n["1"], 1.0, 0.0) + _open_out(x + "c", f"{x}_lim", f"{x}_out", n["6"], n["1"]))
    if p.sym == "OPA192":
        return _amp(x, n["3"], n["4"], n["1"], n["5"], tol.op_offset, 10e6, 20e6, 50, 65e-3)
    if p.sym == "TLV9062":
        return "".join(_amp(f"{x}{i}", n[a], n[b], n[c], n["8"], 0.0, 10e6, 6.5e6, 20, 40e-3) for i, a, b, c in ((1, "3", "2", "1"), (2, "5", "6", "7")))
    if p.sym == "TLV1704":
        return "".join(_open_out(f"{x}{i}", n[a], n[b], n[c], n["3"]) for i, a, b, c in ((1, "7", "6", "1"), (2, "5", "4", "2"), (3, "9", "8", "14"), (4, "11", "10", "13")))
    if p.sym == "TLV1702":
        return "".join(_open_out(f"{x}{i}", n[a], n[b], n[c], n["8"]) for i, a, b, c in ((1, "3", "2", "1"), (2, "5", "6", "7")))
    if p.sym == "REF3425T":
        return (f"B{x} {x}_t 0 V = min({2.5 * tol.ref}, max(v({n['4']})-0.1,0))\nR{x}t {x}_t {x}_d 1k\nC{x}t {x}_d 0 10n\n"
                f"B{x}o 0 {n['6']} I = 12m*tanh((v({x}_d)-v({n['6']}))/2.4m)\n")
    if p.sym == "TPS7A4901":  # fast start; its real soft start is some ms and only delays the light
        return (f"B{x} {x}_t 0 V = min(1.185-v({n['2']}), 0.05)*{_step(n['5'], '2')}\nB{x}o 0 {n['1']} I = 0.15*(1+tanh(400*v({x}_t)))*0.5*(1+tanh(8*(v({n['8']})-v({n['1']})-0.3)))\n"
                f"B{x}i {n['8']} 0 I = 0.15*(1+tanh(400*v({x}_t)))*0.5*(1+tanh(8*(v({n['8']})-v({n['1']})-0.3)))\n")
    if p.sym == "TMP302":
        return f"B{x} {n['3']} 0 I = v({n['3']})/60*0.5*(1+tanh(12*(v(x_heat_board)-0.5)))*{_step(n['5'], '1.4', 8)}\n"
    if p.sym == "Thermistor_PTC":  # on the transistor's tab; a run may heat it: v(x_heat_tab) 0 cold, 1 at 105 C
        return f"B{x} {n['1']} {n['2']} I = v({n['1']},{n['2']})/(100+4000*v(x_heat_tab))\n"
    if p.sym == "TLV803E_R":  # its 200 ms are shortened to 2 ms here: only the start waits for them
        return (f"B{x} 0 {x}_t I = 1u*(1.01*{_step(n['3'], '2.93', 50)} - 100*(1-{_step(n['3'], '2.93', 50)})*v({x}_t))\nC{x} {x}_t 0 1n\nD{x} {x}_t {x}_5 odio\nV{x} {x}_5 0 3\nR{x} {x}_t 0 1e12\n"
                f"B{x}o {n['1']} 0 I = v({n['1']})/60*0.5*(1-tanh(12*(v({x}_t)-2)))*{_step(n['3'], '0.8', 8)}\n")
    if p.sym in ("74LVC1G17",):
        return _schmitt(x, n["2"], n["4"], n["5"], extra)
    if p.sym == "SN74LVC2G17":
        return _schmitt(x + "a", n["1"], n["6"], n["5"], extra) + _schmitt(x + "b", n["3"], n["4"], n["5"], extra)
    if p.sym == "74LVC1G11":
        return _logic(x, n["4"], n["5"], f"{_step(n['1'])}*{_step(n['3'])}*{_step(n['6'])}")
    if p.sym == "SN74LVC1G74":  # master and slave; clear empties both, and a missing supply forgets
        up = _step(n["8"], "1.5")
        keep = f"({_step(n['6'])}*{up})"
        snap = f"0.5*(1+tanh(12*(v({x}_{{}})-0.5)))"
        return (f"B{x}m 0 {x}_m I = 1m*({keep}*(1-{_step(n['1'])})*({_step(n['2'])}-v({x}_m))-(1-{keep})*v({x}_m))\nC{x}m {x}_m 0 300p\nR{x}m {x}_m 0 1e10\n"
                f"B{x}s 0 {x}_s I = 1m*({keep}*({_step(n['1'])}*({snap.format('m')}-v({x}_s))+(1-{_step(n['1'])})*({snap.format('s')}-v({x}_s)))-(1-{keep})*v({x}_s))\n"
                f"C{x}s {x}_s 0 300p\nR{x}s {x}_s 0 1e10\n"
                + _logic(x + "q", n["5"], n["8"], f"v({x}_s)")
                + (_logic(x + "n", n["3"], n["8"], f"1-v({x}_s)") if "3" in n else ""))
    raise ValueError(f"{ref}: no model for {p.sym} {p.mpn}")


def _schmitt(x: str, a: str, y: str, vcc: str, extra: dict) -> str:
    up, down = extra.get("schmitt", (1.65, 1.05))
    mid, half = (up + down) / 2, (up - down) / 2
    return (f"B{x}h 0 {x}_h I = 1m*(tanh(20*(v({a})-{mid}+{half}*v({x}_h)))-v({x}_h))\nC{x}h {x}_h 0 1n\nR{x}h {x}_h 0 1e9\n"
            + _logic(x, y, vcc, f"0.5*(1+v({x}_h))"))


def faulted(parts: dict[str, Part], faults: tuple[Fault, ...]) -> tuple[dict[str, Part], str]:
    """The drawing with its faults in: a lifted pin is its joint to the board, so what is soldered to the same leg goes with it. It gets a node of its own, a short a milliohm, a stuck output a source of 5 Ohm."""
    parts = {r: Part(p.value, p.sym, p.mpn, p.dnp, dict(p.pins), p.legs) for r, p in parts.items()}
    more = ""
    for i, f in enumerate(faults):
        p = parts[f.ref]
        if f.kind == "open":
            for k in f.pins or ("1",):
                net = p.pins[k]
                p.pins[k] = f"cut{i}_{k}"
                for q in parts.values():
                    if q.legs and f.ref == "Q101":
                        q.pins.update({a: f"cut{i}_{k}" for a, n in q.pins.items() if n == net})
                more += f"Rcut{i}{k} cut{i}_{k} {'0' if net == 'GND' else nn(net)} 1e9\n"
        elif f.kind == "short":
            a, b = (nn(p.pins[k]) for k in (f.pins or ("1", "2")))
            if a != b:
                more += f"Rsh{i} {a} {b} 5m\n"
        elif f.kind == "stuck":
            net = nn(p.pins[f.pins[0]])
            p.pins[f.pins[0]] = f"was{i}"
            more += f"Rwas{i} was{i} 0 1meg\nVst{i} st{i} 0 {f.volts}\nRst{i} st{i} {net} 5\n"
        else:
            raise ValueError(f.kind)
    return parts, more


#: what stands behind a clamp: (part, pin) whose track from the net's own node is `mm` long; and the capacitors on the supplies
BEHIND = (("U301", "8"), ("U301", "5"), ("U302", "8"), ("U302", "5"), ("U105", "7"), ("U105", "8"), ("U104", "4"), ("Q204", "3"), ("Q302", "2"))
SOAK = ("C301", "C305", "C304", "C308")
TRACK, OWN = 0.8e-9, 1e-9  # H per mm of track; H of a ceramic by itself


def laid(parts: dict[str, Part], mm: float) -> tuple[dict[str, Part], str]:
    """The drawing with tracks: from the clamp to the capacitor `mm`, from there to the chip's pin `mm` again. Each coil has 20 Ohm beside it for its losses."""
    parts = {r: Part(p.value, p.sym, p.mpn, p.dnp, dict(p.pins), p.legs) for r, p in parts.items()}
    more = ""

    def coil(name: str, a: str, b: str, henry: float) -> None:
        nonlocal more
        more += f"Llay{name} {nn(a)} {nn(b)} {henry:.3g}\nRlay{name} {nn(a)} {nn(b)} 20\n"
    parts["D301"].pins["1"] = "E15V_IN_CLAMP"  # the regulators' clamp, then the capacitors, then the chips
    coil("d301", "E15V_IN_CLAMP", "E15V_IN", TRACK * mm)
    for r, k in BEHIND:
        net = parts[r].pins[k]
        parts[r].pins[k] = f"{net}_{r}_{k}"
        coil(f"{r}{k}".lower(), net, parts[r].pins[k], TRACK * mm)
    for r in SOAK:
        net = parts[r].pins["1"]
        parts[r].pins["1"] = f"{net}_{r}"
        coil(r.lower(), net, parts[r].pins["1"], OWN + TRACK * 1.0)
    return parts, more


def finely(events: tuple[float, ...], h: float) -> str:
    """Holds the simulator's step to `h` for 3 us after each event and to 10 h for 60 us: a source nobody uses, with a corner at each of these times."""
    times = sorted({round(e + k * h, 12) for e in events for k in range(int(3e-6 / h) + 1)} | {round(e + 3e-6 + k * 10 * h, 12) for e in events for k in range(int(60e-6 / (10 * h)) + 1)})
    lines = [" ".join(f"{t:.10g} {i % 2}" for i, t in list(enumerate(times))[k:k + 40]) for k in range(0, len(times), 40)]
    return "Vfine fine 0 PWL(0 0\n+ " + "\n+ ".join(lines) + ")\nRfine fine 0 1meg\n"


@dataclass(frozen=True)
class Around:
    """Everything beside the board. `driver`: healthy ("amps" at its level), "short" (its 15 V straight through `henry` from `short_at` on), "both", or "none"."""

    led: Led | None = Led()
    driver: str = "healthy"
    amps: float = 1.0  # the driver's level
    henry: float = 33e-6
    farad: float = 1e-6  # the driver's output
    cin: float = 100e-6  # the driver's input
    grounded: bool = False  # the driver joins LED minus to 0 V by itself
    volts: float = 15.0
    cut: str = "0"  # 1 while the main board's switch lets nothing through at all
    fuse: tuple[float, float] = (9.7, 25.0)  # Ohm cold, with the main board's 8.2 in front; 1/s of heating at 1 A: 25 is the sheet's typical curve, 8 its longest time
    sag: str = "0"  # V added to `volts` over time, on both contacts
    box_limit: float = 1.21
    box_latch: float = 0.151
    full: str = "PWL(0 3.3)"
    clear: str = "PWL(0 0 6m 0 6.1m 3.3 9m 3.3 9.1m 0)"  # once, before J1-1 comes on
    j1: str = "PWL(0 0 12m 0 12.1m 1)"  # the box's switch
    level: str = "PWL(0 1)"  # times amps
    hot: str = "0"
    tab_hot: str = "0"
    plug: str = "PWL(0 1)"  # the LED's plug: 1 in, 0 out
    short_at: str = "PWL(0 1)"
    bench: str = ""  # further lines
    ohms: float = 0.0  # a resistor in place of the LED
    cable: float = 0.0  # H in each lead to the main board, to the driver and to the LED; 0 leaves them out (they only slow the run)


def deck(parts: dict[str, Part], around: Around, seal: Seal, stop: float, tol: Tol = Tol(), faults: tuple[Fault, ...] = (), step: float = 1e-4, max_step: float = 0.0,
         start: float = 0.0, **extra) -> str:
    parts, more = faulted(parts, faults)
    a = around
    text = "* limit board\n" + MODELS + "".join(part_lines(r, p, seal, tol, False, extra) for r, p in parts.items()) + more

    def lead(name: str, near: str, far: str) -> str:
        """A lead: 10 mOhm, or its coil with 100 Ohm beside it (its own damping)."""
        return f"R{name} {near} {far} 10m\n" if not a.cable else f"L{name} {near} {name}_x {a.cable}\nR{name} {name}_x {far} 20m\nR{name}p {near} {far} 100\n"

    # J1: the box's switch holds its limit, and stays off once it has done so for 0.15 s; 4.7k at its output
    text += f"""Vlatch latch_u 0 PWL(0 0 2m {a.volts})
Vsag sag 0 {a.sag}
Blatch latch_s 0 V = max(v(latch_u)+v(sag),0)
* the main board's self-resetting fuse in J1-3, Bourns MF-NSMF012: 1.35 to 8.5 Ohm cold and 8.2 in front of it; typically 45 ms at 1 A and 10 ms at 2 A, at most 200 ms at 1 A; its own heat keeps it open
Vfuse latch_s fuse_a 0
Bfuse fuse_a latch_m I = (v(fuse_a)-v(latch_m))/({a.fuse[0]}+300*0.5*(1+tanh(10*(v(fuse_h)-1))))
Bfuseh 0 fuse_h I = 1u*({a.fuse[1]}/{a.fuse[0]}*i(Vfuse)*(v(fuse_a)-v(latch_m))-5*v(fuse_h))
Cfuseh fuse_h 0 1u
Rfuseh fuse_h 0 1e9
{lead('l1', 'latch_m', 'e15v_latch')}{lead('l2', 'j1_m', 'e15v_sw')}{lead('l3', 'drv_15v', 'drv_in')}{lead('l4', 'led_drv', 'drv_out')}{lead('l5', 'led_a', 'far_a')}Vj1 j1_on 0 {a.j1}
Vcut j1_cut 0 {a.cut}
Bj1 0 j1_m I = (1-v(j1_cut))*v(j1_on)*(1-{_step('j1_lat', '0.5', 20)})*{_low(f'({a.volts}+v(sag)-v(j1_m))/0.2', str(a.box_limit), 0.03)}
Rj1 j1_m 0 4.7k
Cj1 j1_m 0 100n
Bj1w j1_busy 0 V = {_step('j1_on', '0.5', 20)}*(1-(1-{_step('j1_lat', '0.5', 20)})*0.5*(1+tanh(40*(v(j1_m)-{a.volts}-v(sag)+0.22*{a.box_limit}))))
Rj1w j1_busy j1_b 1k
Cj1w j1_b 0 10n
Bj1t 0 j1_tim I = 1u*(v(j1_b)-200*(1-v(j1_b))*v(j1_tim))
Cj1t j1_tim 0 {1e-6 * a.box_latch}
Dj1t j1_tim j1_cl odio
Vj1c j1_cl 0 1.2
Rj1t j1_tim 0 1e9
Bj1l j1_lat 0 V = 0.5*(1+tanh(50*(v(j1_tim)-1)))
Vfull full_s 0 {a.full}
Rfull full_s led_limit_full 1k
Vclear clear_s 0 {a.clear}
Rclear clear_s led_limit_clear 1k
Rf1 full_s 0 8.2k
Rf2 clear_s 0 8.2k
Rm1 i_led 0 100k
Rm2 led_limit_thr 0 100k
Rm3 led_limit_hold_n 0 33k
Rm4 led_limit_hot_n 0 33k
Rm5 led_limit_over_n 0 33k
Rm6 led_ok 0 33k
Vhot x_heat_board 0 {a.hot}
Vtabh x_heat_tab 0 {a.tab_hot}
"""
    text += f"Cin drv_in 0 {a.cin}\nRin drv_in 0 1.5k\nCout drv_out 0 {a.farad}\nRk led_k drv_m {'10m' if a.grounded else '0.1'}\nRm drv_m 0 {'1u' if a.grounded else '10m'}\n"
    if a.driver in ("healthy", "both"):  # steers the current through its own 0.1 Ohm in LED minus; so whatever leads current past that resistor makes it give more
        text += (f"Vlev lev 0 {a.level}\nBdrv 0 drv_x I = 1m*tanh(20*(v(lev)*{a.amps}*{_step('drv_in', '8', 3)} - ({'i(Vled)' if a.grounded else 'v(led_k,drv_m)/0.1'})))\nCdrv drv_x 0 300n\nRdrv drv_x 0 1e8\n"
                 "Ddrv0 0 drv_x odio\nDdrv1 drv_x drv_top odio\nVdrvt drv_top 0 1.5\n"
                 f"Bdrvr drv_room 0 V = 0.5*(1+tanh(4*({_low('v(drv_in)-1', '13')}-v(drv_out))))\nBdrvo 0 drv_out I = {_pos('v(drv_x)')}*v(drv_room)\n"
                 f"Bdrvi drv_in 0 I = {_pos('v(drv_x)')}*v(drv_room)*{_pos('v(drv_out)', 0.5)}/{_pos('v(drv_in)', 2)}/0.85\n")
    if a.driver in ("short", "both"):
        text += f"Vsh shon 0 {a.short_at}\nLsh drv_in shx {a.henry}\nSsh shx drv_out shon 0 shs\n.model shs sw(vt=0.5 vh=0.1 ron=0.05 roff=1e8)\n"
    if a.ohms:
        text += f"Vled far_a led_j 0\nRled led_j led_k {a.ohms}\n"
    elif a.led:
        text += f"Vplug plug 0 {a.plug}\nSplug far_a led_p plug 0 pls\n.model pls sw(vt=0.5 vh=0.1 ron=5m roff=1e9)\n" + a.led.lines("led_p", "led_k")
    else:
        text += "Vled far_a led_open 0\nRopen led_open led_k 1e9\n"
    text += a.bench
    opts = f".options abstol=1e-9 vntol=1e-5 itl4=60 rshunt=1e11 {NUMERICS} temp={extra.get('temp', 27)}\n"
    return text + opts + f".tran {step} {stop} {start} {max_step or min(2e-4, stop / 200)} uic\n.end\n"


NUMERICS = "method=gear"
# ngspice's step sometimes collapses at a switching moment. Then the same circuit runs again with other numerics; 10 to 100 pF at every node are added, never a changed part.
LADDER = ("reltol=1e-3 cshunt=1e-11", "reltol=1e-3 cshunt=3e-11", "reltol=1e-3 cshunt=1e-10", "reltol=1e-3 trtol=1 cshunt=1e-11", "reltol=1e-4 trtol=1 cshunt=1e-11", "reltol=1e-3 cshunt=1e-11 method=trap",
          "reltol=3e-4 trtol=1 cshunt=1e-10 method=trap", "reltol=3e-3 cshunt=1e-10", "reltol=1e-3")


def run(text: str, *signals: str, keep: Path | None = None, timeout: int = 60) -> dict[str, list[float]]:
    """ngspice in batch mode: name -> values, "t" the time."""
    said = ""
    for numerics in LADDER:
        with tempfile.TemporaryDirectory() as tmp:
            cir, out = Path(tmp) / "b.cir", Path(tmp) / "o.txt"
            body = text.replace(NUMERICS, numerics).replace(".end\n", ".save " + " ".join(signals) + "\n.control\nset wr_singlescale\nset filetype=ascii\nrun\n"
                                                                    f"wrdata {out} " + " ".join(signals) + "\nquit\n.endc\n.end\n")
            cir.write_text(body)
            if keep:
                keep.write_text(body)
            try:
                done = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                said = f"slower than {timeout} s with {numerics}"
                continue
            said = done.stdout + done.stderr
            if not re.search(r"Timestep too small|aborted", said):
                if not out.exists() or "Error" in said:
                    raise RuntimeError(said[-3000:])
                rows = [[float(v) for v in line.split()] for line in out.read_text().splitlines() if line.strip()]
                return {"t": [r[0] for r in rows], **{s: [r[i + 1] for r in rows] for i, s in enumerate(signals)}}
    raise RuntimeError("no numerics converge: " + said[-1500:])


LIGHT = "i(Vled)"
USUAL = (LIGHT, "v(e15v_sw)", "v(drv_15v)", "v(led_drv)", "v(led_a)", "v(gate)", "v(half)", "v(led_good)", "v(hot_ok)", "v(on)", "v(ask)", "v(led_limit_hold_n_x)", "v(over_n)", "v(i_led)",
         "v(led_limit_thr)", "v(window)", "v(p10v5)", "v(p3v3)", "v(e15v_in)")


def between(w: dict[str, list[float]], signal: str, t0: float, t1: float) -> list[float]:
    return [v for t, v in zip(w["t"], w[signal]) if t0 <= t <= t1]


def mean(w: dict[str, list[float]], signal: str, t0: float, t1: float) -> float:
    pts = [(t, v) for t, v in zip(w["t"], w[signal]) if t0 <= t <= t1]
    return sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(pts, pts[1:])) / (pts[-1][0] - pts[0][0])
