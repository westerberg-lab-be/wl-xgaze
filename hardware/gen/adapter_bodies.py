"""Simple 3D bodies of our own for the parts KiCad has none for: the ST fiber parts and the inductor.

Blocks and many-sided rods, written as plain STEP text, so no maker's own 3D file is in this
repository. For looking at and for checking that things fit, not for measuring: the sizes that count
(body, thread, height of the port, overall length) are the data sheets', the rest is a likeness.
"""

from __future__ import annotations

import math

Solid = tuple[list[tuple[float, float, float]], list[list[int]], tuple[float, float, float]]


def block(x0, y0, z0, x1, y1, z1, color) -> Solid:
    p = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return p, [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]], color


def rod(axis: str, at: tuple[float, float], lo: float, hi: float, r: float, color, n: int = 24) -> Solid:
    """A rod along x (at = y, z) or z (at = x, y)."""
    ring = [(at[0] + r * math.cos(2 * math.pi * k / n), at[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    p = [((v, a, b) if axis == "x" else (a, b, v)) for v in (lo, hi) for a, b in ring]
    sides = [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
    return p, [list(range(n))[::-1], list(range(n, 2 * n)), *sides], color


def step_text(name: str, solids: list[Solid]) -> str:
    rows: list[str] = []

    def add(text: str) -> str:
        rows.append(text)
        return f"#{len(rows)}"

    def refs(items) -> str:
        return "(" + ",".join(items) + ")"

    app = add("APPLICATION_CONTEXT('automotive design')")
    add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
    pc = add(f"PRODUCT_CONTEXT('',{app},'mechanical')")
    product = add(f"PRODUCT('{name}','{name}','',({pc}))")
    form = add(f"PRODUCT_DEFINITION_FORMATION('','',{product})")
    dc = add(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
    pd = add(f"PRODUCT_DEFINITION('design','',{form},{dc})")
    shape = add(f"PRODUCT_DEFINITION_SHAPE('','',{pd})")
    mm = add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    rad = add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    sr = add("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    tol = add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-04),{mm},'distance_accuracy_value','')")
    ctx = add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({tol})) "
              f"GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr})) REPRESENTATION_CONTEXT('',''))")

    def point(p) -> str:
        return add("CARTESIAN_POINT('',(" + ",".join(f"{v:.5f}" for v in p) + "))")

    def direction(d) -> str:
        n = math.sqrt(sum(v * v for v in d))
        return add("DIRECTION('',(" + ",".join(f"{v / n:.9f}" for v in d) + "))")

    breps, styled = [], []
    for points, faces, color in solids:
        at = [point(p) for p in points]
        corner = [add(f"VERTEX_POINT('',{a})") for a in at]
        edges: dict[tuple[int, int], str] = {}
        done = []
        for f in faces:
            loop = []
            for a, b in zip(f, f[1:] + f[:1]):
                key = (min(a, b), max(a, b))
                if key not in edges:
                    d = [points[key[1]][k] - points[key[0]][k] for k in range(3)]
                    line = add(f"LINE('',{at[key[0]]},{add(f'VECTOR({chr(39)}{chr(39)},{direction(d)},1.)')})")
                    edges[key] = add(f"EDGE_CURVE('',{corner[key[0]]},{corner[key[1]]},{line},.T.)")
                loop.append(add(f"ORIENTED_EDGE('',*,*,{edges[key]},{'.T.' if a < b else '.F.'})"))
            u = [points[f[1]][k] - points[f[0]][k] for k in range(3)]
            w = [points[f[2]][k] - points[f[0]][k] for k in range(3)]
            normal = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            frame = add(f"AXIS2_PLACEMENT_3D('',{at[f[0]]},{direction(normal)},{direction(u)})")
            plane = add(f"PLANE('',{frame})")
            bound = add(f"FACE_OUTER_BOUND('',{add(f'EDGE_LOOP({chr(39)}{chr(39)},{refs(loop)})')},.T.)")
            done.append(add(f"ADVANCED_FACE('',({bound}),{plane},.T.)"))
        brep = add(f"MANIFOLD_SOLID_BREP('',{add(f'CLOSED_SHELL({chr(39)}{chr(39)},{refs(done)})')})")
        breps.append(brep)
        rgb = add("COLOUR_RGB(''," + ",".join(f"{v:.4f}" for v in color) + ")")
        fill = add(f"FILL_AREA_STYLE('',({add(f'FILL_AREA_STYLE_COLOUR({chr(39)}{chr(39)},{rgb})')}))")
        side = add(f"SURFACE_SIDE_STYLE('',({add(f'SURFACE_STYLE_FILL_AREA({fill})')}))")
        style = add(f"PRESENTATION_STYLE_ASSIGNMENT(({add(f'SURFACE_STYLE_USAGE(.BOTH.,{side})')}))")
        styled.append(add(f"STYLED_ITEM('',({style}),{brep})"))
    rep = add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('{name}',{refs(breps)},{ctx})")
    add(f"SHAPE_DEFINITION_REPRESENTATION({shape},{rep})")
    add(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',{refs(styled)},{ctx})")
    body = "\n".join(f"#{k}={r};" for k, r in enumerate(rows, 1))
    return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('a simple likeness, drawn by hardware/gen/adapter_bodies.py'),'2;1');\n"
            f"FILE_NAME('{name}.step','2026-12-27T00:00:00',(''),(''),'','','');\n"
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n" + body + "\nENDSEC;\nEND-ISO-10303-21;\n")


GRAY, METAL, DARK = (0.23, 0.25, 0.29), (0.75, 0.75, 0.72), (0.10, 0.10, 0.11)


def hfbr(back: float, face: float, half: float, pads: dict) -> str:
    """AV02-0176EN p. 10: body 12.7 x 12.7 x 10.2 mm, port's axis 5.1 mm up, thread 3/8-32 and 5.1 mm long,
    27.2 mm over all, pins 3.6 mm long. The nose's thickness (7 mm) and the pins' are drawn by eye."""
    return step_text("HFBR_ST", [
        block(back, -half, 0, face, half, 10.2, GRAY), rod("x", (0, 5.1), face, face + 5.1, 4.76, GRAY),
        rod("x", (0, 5.1), face + 5.1, back + 27.2, 3.5, GRAY),
        *[rod("z", (x, -y), -3.6, 0, 0.25, METAL, 8) for x, y in pads.values()]])


def inductor() -> str:
    """Bourns SRP3212A, REV. 10/26: 3.2 x 2.5 x 1.2 mm; its two ends shown as metal."""
    return step_text("L_Bourns_SRP3212A", [block(-1.15, -1.25, 0, 1.15, 1.25, 1.2, DARK),
                                           block(-1.6, -1.25, 0, -1.15, 1.25, 1.2, METAL),
                                           block(1.15, -1.25, 0, 1.6, 1.25, 1.2, METAL)])
