"""Sheet "cameras": eight outputs for the behavior cameras: trigger, barcode and 24 V, each output with its own electronic fuse
and flag. Any camera may use any socket.

The socket is the camera's own type (M8, 6 contacts), wired as Basler's a2A2464-115g5mBAS has it: 1 = 24 V, 2 = Line 1 (trigger),
3 = its return, 4 = Line 2 (barcode), 5 = nothing, 6 = 0 V.

**The supply:** TPS1H200A, limit 0.8 V x 2500 / 4.02k = 0.50 A (+-20 %), one second between tries, and a flag. Its input is
tied to the 5 V: a restart of the MCU takes no camera's power away. The flag also goes low when under 5 to 20 mA are drawn,
so an empty socket reads as a fault: the firmware asks only for the sockets that are in use. No ceramic stands across the
output: a soft short there would draw up to the limit and heat.

**12 Ohm in each supply** (1 ahead of the chip, two of 22 behind it, 2 W each), so that a camera may be plugged in live: lead and camera capacitor would swing up to 46 V without
them, and Basler allows 30 (hardware/spice/hot_plug.py). The price: 3.0 V and 0.7 W for a camera of 5.2 W.

**The lines** stand a short to 0 V and to 24 V in the cable, and an eye camera plugged in by mistake: 5 V driver, 150 Ohm for the
trigger and 120 for the barcode, a clamp at 5 V behind it, then a resettable fuse of 50 mA toward the plug. Into an eye camera's Line
2, an open collector of 50 mA at most that may be conducting: 5.25 V / 120 = 44 mA at most. At 24 V the clamp holds 7.4 V until the fuse has tripped.

One SN74LVC8T245 carries four triggers and four barcodes: eight inputs of 15 mA would pass its 100 mA.
"""

from __future__ import annotations

from box_lib import C0805, CAMERAS, M8, R2010, BoxSheet

TITLE = "cameras"
FILE = "cameras.kicad_sch"
SIDE_A = [str(n) for n in range(3, 11)]
SIDE_B = [str(n) for n in range(21, 13, -1)]


def supply(s: BoxSheet, i: int) -> None:
    s.r("1", "+24V", f"CAM{i}_F24V", R2010)  # a dead short at the chip then draws 27 A at most, whatever the chip would let through
    s.flag(f"CAM{i}_F24V")
    s.switch(f"CAM{i}_F24V", "+5V", f"CAM{i}_SW24V", f"CAM{i}_FLT_N", "4.02k")
    for _ in range(2):
        s.r("22", f"CAM{i}_SW24V", f"CAM{i}_24V", "Resistor_SMD:R_2512_6332Metric")
    s.c24("1u 50V soft", f"CAM{i}_F24V", "GND", C0805)  # 0.33 uF is left of the pair; it takes the spike when the chip ends a short
    s.tvs("D_Zener", f"CAM{i}_24V", "GND", "SMAJ26A-E3/61")


def line(s: BoxSheet, driven: str, at_plug: str, series: str) -> None:
    """Driver, resistor, 5 V clamp, resettable fuse, plug."""
    s.r(series, driven, f"{at_plug}_C")
    s.tvs("D_Zener", f"{at_plug}_C", "GND", "SMAJ5.0A-E3/61")
    s.fuse(f"{at_plug}_C", at_plug)


def build(s: BoxSheet) -> None:
    for first in (1, 5):
        four = range(first, first + 4)
        nets = {"1": "+3V3", "2": "+3V3", "11": "GND", "12": "GND", "13": "GND", "22": "GND", "23": "+5V", "24": "+5V"}
        ins = [f"TRIG_B{i}" for i in four] + ["BARCODE"] * 4
        outs = [f"TRIG_B{i}_5V" for i in four] + [f"BARC_B{i}_5V" for i in four]
        nets.update(zip(SIDE_A, ins))
        nets.update(zip(SIDE_B, outs))
        s.bought("Logic_LevelTranslator", "SN74LVC8T245", "SN74LVC8T245", nets, "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm", "U",
                 "SN74LVC8T245PWR", "Texas Instruments")
        s.c("100n", "+3V3", "GND")
        s.c("100n", "+5V", "GND")
        s.c("1u", "+5V", "GND")
    for i in CAMERAS:
        s.r("10k", f"TRIG_B{i}", "GND")
    for i in CAMERAS:
        s.newline()
        s.own(M8, {"1": f"CAM{i}_24V", "2": f"CAM{i}_TRIG", "3": "GND", "4": f"CAM{i}_BARC", "5": None, "6": "GND", "SH": "CHASSIS"},
              "M8AS-06PFFR-SF8001", "Amphenol LTW", value=f"CAMERA {i}", ref=f"J5{i:02d}")
        supply(s, i)
        line(s, f"TRIG_B{i}_5V", f"CAM{i}_TRIG", "150")
        line(s, f"BARC_B{i}_5V", f"CAM{i}_BARC", "120")
        s.esd(f"CAM{i}_TRIG", f"CAM{i}_BARC", "CHASSIS")
