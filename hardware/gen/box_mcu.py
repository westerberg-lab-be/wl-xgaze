"""Sheet "mcu": the RP2354B, its supplies, crystal and debug plug. The circuit is Raspberry Pi's own (Hardware design with
RP2350), as wl-xmultitap's hub drew it for the smaller RP2354A. No USB: nothing but fiber leaves for the PC.

The pins: hardware/box/pinmap.toml, which tests/test_box_schematic.py holds to the drawing. **The ten triggers sit on GPIO0
to 9, side by side, so that one PIO word writes them all in the same clock cycle:** which divider's group a behavior camera belongs to is a bit
mask in the firmware, and any camera may be plugged into any of the eight sockets.

WELFARE items 2 and 4: every pin that can light a lamp or close the motors' relay has 8.2k to 0 V here (Call 35), so an MCU in
reset, without power or missing leaves them all off.
"""

from __future__ import annotations

from box_lib import C0402, C0603, R0402, REF3433T, SOT23, BoxSheet

TITLE = "mcu"
FILE = "mcu.kicad_sch"
WIDE = "wl-xgaze:C_0402_1005Metric_RPiWide"

GPIO = {
    **{i: f"TRIG_B{i + 1}" for i in range(8)}, 8: "TRIG_EL", 9: "TRIG_ER", 10: "EXP_L", 11: "EXP_R", 12: "EXP_TX_PIO",
    13: "BARCODE", 14: "LAMP_B1_TRIG", 15: "LAMP_B2_TRIG", 16: "CTRL_TX", 17: "CTRL_RX", 18: "LAMP_E_LEVEL",
    19: "LAMP_E_SUPPLY", 20: "ALIVE_E", 21: "ALIVE_B", 22: "ALIVE_M", 23: "MOTOR_RELAY", 24: "LAMP_B1_STEADY",
    25: "LAMP_B2_STEADY", 26: "LAMP_B1_SUPPLY", 27: "LAMP_B2_SUPPLY", 28: "LAMP_B1_TRIG_RB", 29: "LAMP_B2_TRIG_RB",
    30: "ALIVE_S", 31: "LED_LIMIT_FULL", 32: "LED_ID", 33: "IN_CUT", 34: "FLAGS_LOAD_N", 35: "FLAGS_CLK",
    36: "MOTOR_TX", 37: "MOTOR_RX", 38: "FLAGS_DATA", 39: "LED_LIMIT_CLEAR", 40: "LEVEL_RB", 41: "I_LAMP_B1",
    42: "I_LAMP_B2", 43: "IMON24", 44: "V24_LM_SENSE", 45: "I_LED",
    46: "LED_LIMIT_THR", 47: "DRIVER_TEMP",
}
#: These light a lamp, feed one, keep a guard open or close the relay: 8.2k to 0 V at each.
HELD_LOW = ("LAMP_B1_TRIG", "LAMP_B2_TRIG", "LAMP_E_LEVEL", "LAMP_E_SUPPLY", "ALIVE_E", "ALIVE_B", "ALIVE_M", "ALIVE_S",
            "MOTOR_RELAY", "LAMP_B1_STEADY", "LAMP_B2_STEADY", "LAMP_B1_SUPPLY", "LAMP_B2_SUPPLY", "LED_LIMIT_FULL", "LED_LIMIT_CLEAR", "IN_CUT")
GPIO_PIN = {**{i: 77 + i for i in range(4)}, **{i: i - 3 for i in range(4, 8)}, **{i: i - 2 for i in range(8, 12)},
            **{i: i - 1 for i in range(12, 16)}, **{i: i for i in range(16, 24)}, **{i: i + 1 for i in range(24, 28)},
            28: 36, 29: 37, 30: 38, 31: 39, 32: 40, **{i: i + 9 for i in range(33, 40)}, 40: 49,
            **{i: i + 11 for i in range(41, 48)}}
FIXED = {"+3V3": [5, 15, 24, 29, 41, 50, 60, 64, 68, 69, 76], "ADC_3V3": [59], "+1V1": [10, 32, 51, 65], "GND": [62, 81],
         "MCU_XIN": [30], "MCU_XOUT": [31], "SWCLK": [33], "SWDIO": [34], "RUN": [35], "MCU_VREG_AVDD": [61],
         "MCU_VREG_LX": [63], "MCU_QSPI_SS": [75]}
UNUSED = [66, 67, 70, 71, 72, 73, 74]  # USB, and the lines of the flash inside


def mcu_nets() -> dict[str, str | None]:
    nets: dict[str, str | None] = {str(p): GPIO.get(g) for g, p in GPIO_PIN.items()}
    for net, pins in FIXED.items():
        nets.update({str(p): net for p in pins})
    nets.update({str(p): None for p in UNUSED})
    return nets


def build(s: BoxSheet) -> None:
    s.bought("MCU_RaspberryPi", "RP2354B", "RP2354B", mcu_nets(),
             "Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias", "U", "SC1512-A4", "Raspberry Pi",
             ref="U301", note="RP2354B, stepping A4")
    for _ in range(10):  # each IOVDD, QSPI_IOVDD, USB_OTP_VDD
        s.c("100n", "+3V3", "GND", C0402)
    # WELFARE item 2: every reading of a lamp's current is a share of ADC_AVDD, so that gets a reference of its own (the 3.3 V may be 1 % off).
    # 47 Ohm and two diodes: were it to pass its 5 V on, 28 mA at most would come in, which the 100 Ohm at the 3.3 V take.
    s.r("47", "+5V", "ADC_REF_IN", "Resistor_SMD:R_1206_3216Metric")
    s.c("100n", "ADC_REF_IN", "GND")
    s.flag("ADC_REF_IN")
    s.own(REF3433T, {"4": "ADC_REF_IN", "1": None, "3": None, "5": None, "6": "ADC_3V3", "2": "GND"}, "REF3433TIDBVR", "Texas Instruments", ref="U302")
    s.c("1u", "ADC_3V3", "GND")
    s.c("100n", "ADC_3V3", "GND", C0402)
    s.bought("Diode", "BAT54S", "BAT54S", {"1": "GND", "3": "ADC_3V3", "2": "+3V3"}, SOT23, "D", "BAT54SLT1G", "onsemi")
    for _ in range(3):
        s.c("100n", "+1V1", "GND", C0402)
    s.c("4.7u", "+3V3", "GND", WIDE)
    s.c("4.7u", "+1V1", "GND", WIDE)
    s.bought("Device", "L", "3.3u", {"1": "+1V1", "2": "MCU_VREG_LX"}, "wl-xgaze:L_Abracon_AOTA-B201610", "L",
             "AOTA-B201610S3R3-101-T", "Abracon", note="pin 1, the polarity dot, at +1V1")
    s.r("33", "+3V3", "MCU_VREG_AVDD", R0402)
    s.c("4.7u", "MCU_VREG_AVDD", "GND", C0402)
    s.flag("MCU_VREG_AVDD")
    s.flag("+1V1")
    s.newline()
    s.bought("Device", "Crystal_GND24", "12MHz", {"1": "MCU_XIN", "3": "MCU_XTAL", "2": "GND", "4": "GND"},
             "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", "Y", "ABM8-272-T3", "Abracon")
    s.r("1k", "MCU_XOUT", "MCU_XTAL", R0402)
    s.c("15p", "MCU_XIN", "GND", C0402)
    s.c("15p", "MCU_XTAL", "GND", C0402)
    s.r("1k", "MCU_QSPI_SS", "MCU_BOOT")
    s.bought("Switch", "SW_Push", "BOOTSEL", {"1": "MCU_BOOT", "2": "GND"}, "Button_Switch_SMD:SW_Push_1P1T_NO_CK_KMR2", "SW",
             "KMR211NG LFS", "C&K")
    s.bought("Connector_Generic", "Conn_01x03", "SWD", {"1": "SWCLK", "2": "GND", "3": "SWDIO"},
             "Connector_JST:JST_SH_SM03B-SRSS-TB_1x03-1MP_P1.00mm_Horizontal", "J", "SM03B-SRSS-TB", "JST")
    s.bought("Connector_Generic", "Conn_01x02", "RESET BY SWD", {"1": "SWD_RESET", "2": "GND"},
             "Connector_JST:JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal", "J", "SM02B-SRSS-TB", "JST")
    s.r("100", "SWD_RESET", "RUN")
    s.newline()
    s.note("WELFARE ITEMS 2 AND 4: 8.2k to 0 V at every pin that can light a lamp, feed one, keep a guard open or close the relay.",
           "And at the second limit's full and clear lines.")
    for net in HELD_LOW:
        s.r("8.2k", net, "GND")
        s.tp(net)
    for net in ("LIM_I_LED", "LIM_THR"):  # from a board that may be unplugged
        s.r("100k", net, "GND")
    # WELFARE item 2: the ADC's input takes a little charge at every conversion, 100k at 500,000 a second by its sheet, and behind 10k that would read up
    # to 9 % too little. From here it comes without a dip; the program converts each of them 10,000 times a second at most (the plan, Task 25).
    for net in ("I_LED", "LED_LIMIT_THR", "LEVEL_RB"):
        s.c("10n C0G", net, "GND")
    s.tp("+1V1")
