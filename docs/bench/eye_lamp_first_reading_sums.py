"""The sums behind eye-lamp-first-reading.md. Plain Python 3, no packages. Calculated, not measured."""
from math import pi, sqrt

# --- Thorlabs' sheet of the M850LP1 (MTN005518-S01), at 1500 mA
P_TYP, OMEGA = 1.600, 4.41            # W; sr = effective solid angle read from the sheet's angle plot (ours)
E_SHEET, D = 19.4, 0.200              # W/m2 (= 19.4 uW/mm2), m
CHIP = 1.0e-3                         # m, emitter 1 x 1 mm
AT_1200 = 0.87                        # light at 1200 mA against 1500 mA: ESTIMATE, 0.83 to 0.87; the sheet has no such curve. Upper end used
COLD = 1.05                           # a cold LED is brighter (assumed); used for both units, for the first seconds
R850 = 10 ** ((700 - 850) / 500)      # ICNIRP's weight for the retina at 850 nm
i_typ = P_TYP / OMEGA * AT_1200 * COLD
i_max = E_SHEET * D**2 * AT_1200 * COLD
print(f"Intensity at 1200 mA, cold: typical {i_typ:.3f}, brightest cold {i_max:.3f} W/sr; retina weight {R850:.2f}")

# --- ICNIRP 2013
def cornea_s(e):                      # eqns 20, 21: longest stay, s
    return float("inf") if e <= 100 else (18000 / e) ** (4 / 3)
def retina_limit(a):                  # eqn 9 with its erratum, 100 s and longer, weak visual stimulus
    return 6300 / min(max(a, 0.011), 0.1)
def retina_s(l, a):                   # eqn 8 between 0.25 and 100 s, solved for the time
    a = min(max(a, 0.011), 0.1)
    return float("inf") if l <= retina_limit(a) else (2.0e4 / a / l) ** 4
def show(t): return "any" if t == float("inf") else f"{t:.2g} s" if t < 100 else f"{t:.0f} s"

print("\n(a) bare LED, 1200 mA")
for name, i in (("typical", i_typ), ("brightest", i_max)):
    print(f" {name}: cornea limit of 100 W/m2 at {1000*sqrt(i/100):.0f} mm")
    for d in (0.02, 0.03, 0.05, 0.08, 0.10, 0.20, 0.50):
        e, a = i / d**2, CHIP / d
        l = R850 * min(i / CHIP**2, e / (pi / 4 * 0.011**2))   # true radiance, or the mean over 11 mrad if that is less
        print(f"  {1000*d:4.0f} mm: {e:6.1f} W/m2, cornea {show(cornea_s(e)):>6}; retina {100*l/retina_limit(a):4.0f}% of its lasting limit, {show(retina_s(l, a))}")

print("\n(b) behind the ACL7560U-B: f 60 mm, diameter 75 mm, 10% lost (assumed), rim 12% brighter (calculated)")
F, A_LENS, T, RIM = 0.060, pi / 4 * 0.075**2, 0.9, 1.12
for name, i in (("typical", i_typ), ("brightest", i_max)):
    e = T * i / F**2 * RIM; l = R850 * T * i / CHIP**2; a = CHIP / F
    print(f"  {name}: {e:.0f} W/m2 at the brightest place, cornea {show(cornea_s(e))}; retina {100*l/retina_limit(a):.0f}% ; under 100 W/m2 beyond {sqrt(T*i/CHIP**2*A_LENS/100):.1f} m")
print(" LED 9 mm too far from the lens: an image of the chip, highest possible value (ideal lens)")
s = F + 0.009; z = 1 / (1 / F - 1 / s)
for name, i in (("typical", i_typ), ("brightest", i_max)):
    e = T * i / CHIP**2 * A_LENS / z**2; l = R850 * T * i / CHIP**2; a = 0.075 / z
    print(f"  {name}: spot {1000*CHIP*z/s:.1f} mm at {z:.2f} m, {e:.0f} W/m2, cornea {show(cornea_s(e))}; source looks {a:.2f} rad wide, retina {100*l/retina_limit(a):.0f}%, {show(retina_s(l, a))}")
    print(f"   behind eyewear of density 3: {e/1000:.1f} W/m2, retina {0.1*l/retina_limit(a):.1f}%")

print("\n(c) at 100 mA, brightest: 100 W/m2 at %.0f mm" % (1000 * sqrt(i_max / 12 / 100)))
print("\n(d) meter: opening 9.5 mm, reading in mW -> W/m2")
area = pi / 4 * 0.0095**2
print(f"  1 mW = {1e-3/area:.1f} W/m2")
for r in (5.0, 5.5, 6.3, 7.2, 17.0): print(f"  {r:4.1f} W/m2 = {r*area*1000:.2f} mW")
for name, i0 in (("weakest", 1.4 / OMEGA), ("typical", P_TYP / OMEGA), ("from the irradiance figure", E_SHEET * D**2)):
    lo, hi = (i0 * k * 0.93 / D**2 for k in (0.83, 0.87))                # 7% less when warm (estimate)
    print(f"  expected after 30 min, {name}: {lo:.1f} to {hi:.1f} W/m2; cold at most {i0*0.87*COLD/D**2*area*1000:.2f} mW")
print("\n(e) voltages to set with 100 ohm in the line:", ", ".join(f"{1000*i:.0f} mA {v + 100*i:.1f} V" for i, v in ((.01, 2.55), (.03, 2.62), (.07, 2.69), (.1, 2.72))), "; 100 ohm at 100 mA: 1 W")
print("    eyes at 50 cm: %.1f%% of the cornea limit" % (i_max / 0.5**2))
