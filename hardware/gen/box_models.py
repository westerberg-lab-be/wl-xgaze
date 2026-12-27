"""Simple 3D bodies for the parts that KiCad's library has none for, written as STEP by this module alone.

No maker's own 3D file is in this repository. These are prisms from the makers' outline figures, for seeing the board and for a first look at
heights. They are not for fitting: heights marked "about" are read off a drawing or taken, not stated by the maker.
"""

from __future__ import annotations

import math

BLACK, METAL, GRAY, GREEN, BLUE = (0.05, 0.05, 0.06), (0.75, 0.76, 0.78), (0.35, 0.37, 0.4), (0.04, 0.3, 0.15), (0.1, 0.25, 0.6)


def box(x1, y1, z1, x2, y2, z2, color):
    """x right, y up as seen from above (KiCad's footprints have y down), z from the board's face."""
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], "z", z1, z2, color


def rod(a, z, radius, start, end, axis, color, sides=24):
    """A round bar along x or y, its middle at height z; `a` is its place on the other axis."""
    ring = [(a + radius * math.cos(2 * math.pi * i / sides), z + radius * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
    return ring, axis, start, end, color


def step(name: str, solids: list) -> str:
    """An AP214 file: each solid a prism over a polygon."""
    lines: list[str] = []

    def put(text: str) -> str:
        lines.append(f"#{len(lines) + 1}={text};")
        return f"#{len(lines)}"

    def num(v: float) -> str:
        return f"{0.0 if abs(v) < 5e-7 else v:.6f}"

    def triple(kind, v):
        return put(f"{kind}('',({num(v[0])},{num(v[1])},{num(v[2])}))")

    app = put("APPLICATION_CONTEXT('automotive design')")
    put(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
    ctx = put(f"PRODUCT_CONTEXT('',{app},'mechanical')")
    prod = put(f"PRODUCT('{name}','{name}','',({ctx}))")
    form = put(f"PRODUCT_DEFINITION_FORMATION('','',{prod})")
    dctx = put(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
    pdef = put(f"PRODUCT_DEFINITION('design','',{form},{dctx})")
    pds = put(f"PRODUCT_DEFINITION_SHAPE('','',{pdef})")
    mm = put("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    rad = put("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    sr = put("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    unc = put(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-04),{mm},'distance_accuracy_value','')")
    geo = put(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({unc})) "
              f"GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr})) REPRESENTATION_CONTEXT('',''))")
    breps, styles = [], []
    for ring, axis, lo, hi, color in solids:
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
        ring = ring if area > 0 else ring[::-1]
        # (u, v, w) with w along the axis, right-handed: z is (x, y, z), y is (z, x, y), x is (y, z, x)
        if axis == "y":
            ring = [(z, x) for x, z in ring][::-1]
        where = {"z": lambda u, v, w: (u, v, w), "y": lambda u, v, w: (v, w, u), "x": lambda u, v, w: (w, u, v)}[axis]
        k = len(ring)
        points = [[where(u, v, w) for u, v in ring] for w in (lo, hi)]
        vert = [[put(f"VERTEX_POINT('',{triple('CARTESIAN_POINT', p)})") for p in row] for row in points]
        edges: dict = {}

        def edge(a, b):
            if (b, a) in edges:
                return put(f"ORIENTED_EDGE('',*,*,{edges[(b, a)]},.F.)")
            if (a, b) not in edges:
                p, q = points[a[0]][a[1]], points[b[0]][b[1]]
                d = [q[i] - p[i] for i in range(3)]
                n = math.sqrt(sum(c * c for c in d))
                vec = put(f"VECTOR('',{triple('DIRECTION', [c / n for c in d])},1.)")
                line = put(f"LINE('',{triple('CARTESIAN_POINT', p)},{vec})")
                edges[(a, b)] = put(f"EDGE_CURVE('',{vert[a[0]][a[1]]},{vert[b[0]][b[1]]},{line},.T.)")
            return put(f"ORIENTED_EDGE('',*,*,{edges[(a, b)]},.T.)")

        faces = []
        loops = [[(0, i) for i in reversed(range(k))], [(1, i) for i in range(k)]]
        loops += [[(0, i), (0, (i + 1) % k), (1, (i + 1) % k), (1, i)] for i in range(k)]
        for loop in loops:
            p, q, r = (points[a][b] for a, b in loop[:3])
            u, w = [q[i] - p[i] for i in range(3)], [r[i] - q[i] for i in range(3)]
            nor = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            nl, ul = math.sqrt(sum(c * c for c in nor)), math.sqrt(sum(c * c for c in u))
            place = put(f"AXIS2_PLACEMENT_3D('',{triple('CARTESIAN_POINT', p)},{triple('DIRECTION', [c / nl for c in nor])},"
                        f"{triple('DIRECTION', [c / ul for c in u])})")
            ring_edges = ",".join(edge(a, b) for a, b in zip(loop, loop[1:] + loop[:1]))
            bound = put(f"FACE_OUTER_BOUND('',{put(f'EDGE_LOOP({chr(39)}{chr(39)},({ring_edges}))')},.T.)")
            faces.append(put(f"ADVANCED_FACE('',({bound}),{put(f'PLANE({chr(39)}{chr(39)},{place})')},.T.)"))
        brep = put(f"MANIFOLD_SOLID_BREP('',{put(f'CLOSED_SHELL({chr(39)}{chr(39)},({chr(44).join(faces)}))')})")
        col = put("COLOUR_RGB('',{:.3f},{:.3f},{:.3f})".format(*color))
        fill = put(f"FILL_AREA_STYLE('',({put(f'FILL_AREA_STYLE_COLOUR({chr(39)}{chr(39)},{col})')}))")
        side = put(f"SURFACE_SIDE_STYLE('',({put(f'SURFACE_STYLE_FILL_AREA({fill})')}))")
        style = put(f"PRESENTATION_STYLE_ASSIGNMENT(({put(f'SURFACE_STYLE_USAGE(.BOTH.,{side})')}))")
        styles.append(put(f"STYLED_ITEM('',({style}),{brep})"))
        breps.append(brep)
    origin = put(f"AXIS2_PLACEMENT_3D('',{triple('CARTESIAN_POINT', (0, 0, 0))},{triple('DIRECTION', (0, 0, 1))},{triple('DIRECTION', (1, 0, 0))})")
    shape = put(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',({origin},{','.join(breps)}),{geo})")
    put(f"SHAPE_DEFINITION_REPRESENTATION({pds},{shape})")
    put(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({','.join(styles)}),{geo})")
    head = (f"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('simple body, wl-xgaze'),'2;1');\nFILE_NAME('{name}','2026-12-27T00:00:00',(''),(''),'','','');\n"
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n")
    return head + "\n".join(lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"


def bodies() -> dict[str, str]:
    """Origins and axes are the footprints' own, y turned up."""
    tic_w, tic_h = 38.1, 26.7
    pins = [box(1.27 - tic_w / 2 - 0.3, tic_h / 2 - 1.27 - 2.54 * i - 0.3, 0, 1.27 - tic_w / 2 + 0.3, tic_h / 2 - 1.27 - 2.54 * i + 0.3, 2.5, METAL) for i in range(10)]
    return {name: step(name, solids) for name, solids in {
        # drawing rev. D: 12.8 wide, 12.7 high, thread M10; its axis about 6.3 over the board
        "M8AS-06PFFR-SF8001": [box(-5.5, -5.9, 0, 5.5, 2.0, 9.0, BLACK), rod(0, 6.3, 6.2, -7.9, -5.9, "y", METAL, 6), rod(0, 6.3, 5.0, -17.9, -7.9, "y", METAL)],
        # AV02-0176EN p. 10: body 12.7 square and about 10 high, its thread about 9.6 long
        "HFBR_ST": [box(-3.81, -10.16, 0, 8.89, 2.54, 10.2, GRAY), rod(-3.81, 5.1, 4.8, 8.89, 18.5, "x", METAL)],
        # TDK: 12 x 11 x 6
        "L_TDK_ACM12V": [box(-6, -5.5, 0, 6, 5.5, 6, BLACK)],
        # Pololu's drawing: 38.1 x 26.7, about 11 with its parts; on pins of about 2.5
        "Pololu_Tic_T500": [*pins, box(-tic_w / 2, -tic_h / 2, 2.5, tic_w / 2, tic_h / 2, 4.1, GREEN), box(-6, -6, 4.1, 6, 6, 6.0, BLACK), box(9, -9, 4.1, 15, 9, 11, BLUE)],
        # Wuerth size 1006: about 9.1 x 6.6 x 4.2 taken from its land
        "T_Wuerth_WE-PPTI_1006": [box(-4.6, -3.3, 0, 4.6, 3.3, 4.2, BLACK)],
        "Fuse_Littelfuse_453": [box(-3.05, -1.35, 0, 3.05, 1.35, 2.7, GRAY)],
        "QFN-80_10x10": [box(-5, -5, 0, 5, 5, 0.9, BLACK)],
        "VQFN-14_2x3": [box(-1, -1.5, 0, 1, 1.5, 0.9, BLACK)],
        "L_Abracon_AOTA-B201610": [box(-1.0, -0.8, 0, 1.0, 0.8, 1.0, GRAY)],
    }.items()}


KICAD = "${KICAD10_3DMODEL_DIR}/"
OWN = "${KIPRJMOD}/../lib/wl-xgaze.3dshapes/"
#: Footprint -> body, where the footprint names none or one that KiCad 10.0.5 doesn't have.
INSTEAD = {
    "C_0402_1005Metric_RPiWide": KICAD + "Capacitor_SMD.3dshapes/C_0402_1005Metric.step",
    "HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias": KICAD + "Package_SO.3dshapes/VSSOP-8_3x3mm_P0.65mm.step",
    "QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias": OWN + "QFN-80_10x10.step",
    "Texas_RNX0012C_VQFN-14-11-1EP_2x3mm_P0.5mm_EP0.25x1.825mm": OWN + "VQFN-14_2x3.step",
    "Fuse_Littelfuse-NANO2-451_453": OWN + "Fuse_Littelfuse_453.step",
    **{k: f"{OWN}{k}.step" for k in ("M8AS-06PFFR-SF8001", "HFBR_ST", "L_TDK_ACM12V", "Pololu_Tic_T500", "T_Wuerth_WE-PPTI_1006", "L_Abracon_AOTA-B201610")},
}
