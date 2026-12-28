"""Reads value, tolerance, size and voltage out of the part number of a resistor, capacitor or coil, and compares them with the drawing.

A right value beside a wrong number passes every test of the circuit and arrives wrong. A number none of the patterns below knows is a fault too:
add its maker's code here, from the maker's page. Works on any board of this repository:

    faults(Net.parts)                                 the drawing, as box_net.Net reads it: {ref: {"value", "fp", "mpn", "fields", ...}}
    ordered(Net.parts, rows)                          and an order list beside it: rows of (references, part number)
    python3 hardware/gen/part_numbers.py x.kicad_sch  both from the shell, needs kicad-cli; exit 1 with a fault

The codes: YAGEO RC, AC and RT, Panasonic ERA, Susumu RG, KEMET C, KYOCERA AVX with FLEXITERM, Murata LQM21PN, Bourns CRM and SRP, Vishay WSL, CRCW and NTCALUG, Murata GRM/GCM/ZRB, TDK C and CGA, Chemi-Con EKYA, Panasonic EEH-ZA, Abracon AOTA,
as the makers' ordering keys explain them: KEMET C1013, KYOCERA AVX TDS-SMDMLCC-0016, Susumu's RG, Bourns' SRP3212A and Vishay's 30100, read
2026-12-28. The other keys were not read (UNVERIFIED); the eye box adapter's numbers were compared with DigiKey's record of each on that day.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable

_TOL = {"B": 0.1, "D": 0.5, "F": 1.0, "G": 2.0, "J": 5.0, "K": 10.0, "M": 20.0}
_VOLTS = {"0J": 6.3, "1A": 10, "1C": 16, "1E": 25, "YA": 35, "1V": 35, "1H": 50, "2A": 100}
_MURATA = {"15": "0402", "18": "0603", "21": "0805", "31": "1206", "32": "1210"}
_CGA = {"2": "0402", "3": "0603", "4": "0805", "5": "1206", "6": "1210"}
_TDK = {"1005": "0402", "1608": "0603", "2012": "0805", "3216": "1206", "3225": "1210"}
_KEMET = {"9": 6.3, "8": 10, "4": 16, "3": 25, "5": 50, "1": 100}
_AVX = {"6": 6.3, "Z": 10, "Y": 16, "3": 25, "5": 50, "1": 100}
_SCALE = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "M": 1e6}
_SIZE = r"(0402|0603|0805|1206|1210|2010|2512)"


def _letter(code: str) -> float:
    """4K02 = 4020, 0R51 = R510 = 0.51, 100K = 100000: the letter stands where the point does."""
    whole, mark, rest = re.fullmatch(r"(\d*)([RKML])(\d*)", code).groups()
    return float(f"{whole or 0}.{rest or 0}") * {"R": 1.0, "K": 1e3, "M": 1e6, "L": 1e-3}[mark]


def _three(code: str, unit: float) -> float:
    return int(code[:2]) * 10 ** int(code[2]) * unit


def _digits(code: str) -> float:
    """103 = 10 k, 9092 = 90.9 k: the last digit counts the zeros."""
    return int(code[:-1]) * 10.0 ** int(code[-1])


def _murata(m):
    return dict(maker="Murata Electronics", size=_MURATA[m[2]], kind={"5C": "C0G", "R7": "X7R", "Z7": "X7R", "R6": "X5R"}[m[3]], volts=_VOLTS[m[4]], value=_three(m[5], 1e-12), tol=_TOL[m[6]])


PATTERNS = (
    ("R", rf"[RA]C{_SIZE}([BDFJ])[RK]-(?:07|7W)(\d*[RKM]\d*)L", lambda m: dict(maker="YAGEO", size=m[1], tol=_TOL[m[2]], value=_letter(m[3]))),
    ("R", rf"RT{_SIZE}([BDF])R[A-E]07(\d*[RKM]\d*)L", lambda m: dict(maker="YAGEO", size=m[1], tol=_TOL[m[2]], value=_letter(m[3]))),
    ("R", r"ERA-(2A|3A|6A|8A)[EHRP]B(\d{3,4})[VXP]", lambda m: dict(maker="Panasonic Electronic Components", size={"2A": "0402", "3A": "0603", "6A": "0805", "8A": "1206"}[m[1]], tol=0.1, value=_digits(m[2]))),
    ("R", r"RG(1005|1608|2012|3216)[NPQV]-(\d{3,4})-([BD])-T\d+", lambda m: dict(maker="Susumu", size=_TDK[m[1]], tol=_TOL[m[3]], value=_digits(m[2]))),
    ("C", rf"C{_SIZE}[CX](\d{{3}})([JKM])([984351])([RG])ACTU", lambda m: dict(maker="KEMET", size=m[1], value=_three(m[2], 1e-12), tol=_TOL[m[3]], volts=_KEMET[m[4]], kind={"R": "X7R", "G": "C0G"}[m[5]])),
    ("C", rf"{_SIZE}([6ZY351])C(\d{{3}})([JKM])[A4]Z[24]A", lambda m: dict(maker="KYOCERA AVX", size=m[1], volts=_AVX[m[2]], kind="X7R", value=_three(m[3], 1e-12), tol=_TOL[m[4]])),
    ("L", r"LQM21PN(\dR\d)([MN])\w+", lambda m: dict(maker="Murata Electronics", size="", tol={"M": 20.0, "N": 30.0}[m[2]], value=_letter(m[1]) * 1e-6)),
    ("R", rf"CRM{_SIZE}-([FJ])X-(\d*[RKM]\d*)ELF", lambda m: dict(maker="Bourns Inc.", size=m[1], tol=_TOL[m[2]], value=_letter(m[3]))),
    ("R", rf"WSL{_SIZE}(\d*[RL]\d*)([DFJ])EA", lambda m: dict(maker="Vishay Dale", size=m[1], tol=_TOL[m[3]], value=_letter(m[2]))),
    ("R", rf"CRCW{_SIZE}(\d*[RKM]\d*)([DFJ])[KN]E[AG](?:HP)?", lambda m: dict(maker="Vishay Dale", size=m[1], tol=_TOL[m[3]], value=_letter(m[2]))),
    ("R", r"NTCALUG03A(\d{3})([FGJ])C?", lambda m: dict(maker="Vishay BC Components", size="", tol=_TOL[m[2]], value=_three(m[1], 1.0))),
    ("C", r"(GRM|GCM|GCJ|ZRB)(\d\d)\w(5C|R7|Z7|R6)(\d[A-Z]|YA)(\d{3})([JKM])\w+", _murata),
    ("C", r"C(\d{4})(C0G|X7R)(\d[A-Z])(\d{3})([JKM])\d{3}\w\w", lambda m: dict(maker="TDK Corporation", size=_TDK[m[1]], kind=m[2], volts=_VOLTS[m[3]], value=_three(m[4], 1e-12), tol=_TOL[m[5]])),
    ("C", r"CGA(\d)\w\d(C0G|X7R)(\d[A-Z])(\d{3})([JKM])\d{3}\w\w", lambda m: dict(maker="TDK Corporation", size=_CGA[m[1]], kind=m[2], volts=_VOLTS[m[3]], value=_three(m[4], 1e-12), tol=_TOL[m[5]])),
    ("C", r"EKYA(\d{2})(\d)E\w\w(\d{3})(M)K20S", lambda m: dict(maker="Chemi-Con", size="", volts=float(f"{m[1]}.{m[2]}"), value=_three(m[3], 1e-6), tol=_TOL[m[4]])),
    ("C", r"EEH-ZA(\d[A-Z])(\d{3})X?[PRV]", lambda m: dict(maker="Panasonic Electronic Components", size="", volts=_VOLTS[m[1]], value=_three(m[2], 1e-6), tol=20.0)),
    ("L", r"SRP(\d{4})(?:T|FA|A)-(\d*R\d+|\d{3})M", lambda m: dict(maker="Bourns Inc.", size=f"SRP{m[1]}", tol=20.0, value=(_letter(m[2]) if "R" in m[2] else _three(m[2], 1.0)) * 1e-6)),
    ("L", r"AOTA-(B\d{6})S(\d*R\d+)-\d+-T", lambda m: dict(maker="Abracon", size=f"AOTA-{m[1]}", value=_letter(m[2]) * 1e-6)),
)


def decode(mpn: str) -> dict | None:
    for letter, pattern, read in PATTERNS:
        m = re.fullmatch(pattern, mpn)
        if m:
            return {"letter": letter, **read(m)}
    return None


def drawn(value: str) -> tuple[float, float | None, float | None, str | None]:
    """"100n C0G 5%" as (1e-07, 5.0, None, "C0G"): value, tolerance, volts at least, dielectric."""
    head, *rest = value.split()
    number, scale = re.fullmatch(r"([\d.]+)([pnumkM]?)", head).groups()
    find = lambda pattern: next((m[1] for w in rest if (m := re.fullmatch(pattern, w))), None)  # noqa: E731
    tol, volts = find(r"([\d.]+)%"), find(r"([\d.]+)V")
    return float(number) * _SCALE[scale], tol and float(tol), volts and float(volts), find(r"(C0G|X7R|X5R)")


def faults(parts: dict[str, dict]) -> list[str]:
    found = []
    for ref, p in sorted(parts.items()):
        letter = re.match(r"[A-Z]+", ref)[0]
        if letter not in ("R", "RT", "C", "L") or p["dnp"]:
            continue
        if letter == "L" and p["value"] == p["mpn"]:  # a choke, called by its number
            continue
        name = f"{ref} {p['value']} {p['mpn']}"
        is_ = decode(p["mpn"])
        if is_ is None:
            found.append(f"{name}: no pattern reads this number")
            continue
        value, tol, volts, kind = drawn(p["value"])
        tol = float(p["fields"]["Tolerance"].rstrip("%")) if "Tolerance" in p["fields"] else tol
        if is_["letter"] != letter[0]:
            found.append(f"{name}: the number is another kind of part")
        elif abs(is_["value"] - value) > 1e-3 * value:
            found.append(f"{name}: the number says {is_['value']:.4g}")
        if letter[0] == "R" and tol is None:
            if (is_.get("tol") or 100) > 1:  # up to 1 % the number alone is enough: notes()
                found.append(f"{name}: {is_.get('tol')} %, and the drawing doesn't say so")
        if tol is not None and is_.get("tol") != tol:
            found.append(f"{name}: the number says {is_.get('tol')} %, the drawing {tol} %")
        if is_["size"] and is_["size"] not in p["fp"]:
            found.append(f"{name}: the number is size {is_['size']}, the footprint {p['fp']}")
        if volts is not None and is_.get("volts", 0) < volts:
            found.append(f"{name}: the number bears {is_.get('volts')} V")
        if kind is not None and is_.get("kind") != kind:
            found.append(f"{name}: the number is {is_.get('kind')}")
        if (p["fields"].get("Manufacturer") or "?").split()[0].lower() != is_["maker"].split()[0].lower():  # "Bourns" and "Bourns Inc." are one
            found.append(f"{name}: made by {is_['maker']}, not {p['fields'].get('Manufacturer')}")
    return found


def notes(parts: dict[str, dict]) -> list[str]:
    """Resistors whose tolerance stands in the number only, 1 % or better."""
    return [f"{r} {p['value']} {p['mpn']}: the drawing names no tolerance" for r, p in sorted(parts.items())
            if r[0] == "R" and not p["dnp"] and "Tolerance" not in p["fields"] and drawn(p["value"])[1] is None and ((decode(p["mpn"]) or {}).get("tol") or 100) <= 1]


def ordered(parts: dict[str, dict], rows: Iterable[tuple[Iterable[str], str]]) -> list[str]:
    """An order list has each fitted part once, with the drawing's number."""
    found, seen = [], {}
    for refs, mpn in rows:
        for ref in refs:
            if ref in seen:
                found.append(f"{ref}: twice in the list")
            seen[ref] = mpn
            if ref not in parts:
                found.append(f"{ref}: in the list, not in the drawing")
            elif parts[ref]["mpn"] != mpn:
                found.append(f"{ref}: the list says {mpn}, the drawing {parts[ref]['mpn']}")
    return found + [f"{r}: not in the list" for r, p in sorted(parts.items()) if p["mpn"] and not p["dnp"] and r not in seen]


if __name__ == "__main__":
    from box_net import Net
    said = []
    for f in sys.argv[1:]:
        board = Net.read(f).parts
        for x in notes(board):
            print(f"note: {f}: {x}")
        said += [f"{f}: {x}" for x in faults(board)]
    print("\n".join(said) or "every number fits its value")
    sys.exit(bool(said))
