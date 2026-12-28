"""The schematic of the eye box's PC adapter: every part once, with its net on every pin.

Reasons and arithmetic: docs/hardware/adapter-parts.md. `build()` returns the sheet and the parts by
role; adapter_board.py places and joins the same list, so the two files cannot name different parts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import hub_common
from adapter_lib import LIB, QFN24

NAME = "eye-box-adapter"
R0603, C0603, C0805 = ("Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric",
                       "Capacitor_SMD:C_0805_2012Metric")
C1210 = "Capacitor_SMD:C_1210_3225Metric"
YAGEO, MURATA, TI, DIODES = "YAGEO", "Murata Electronics", "Texas Instruments", "Diodes Incorporated"
KINGBRIGHT, BROADCOM, AVX = "Kingbright", "Broadcom", "KYOCERA AVX"


@dataclass
class Placed:
    ref: str
    value: str
    footprint: str
    nets: dict[str, str | None]
    uuid: str
    mpn: str
    maker: str
    role: str = field(default="")


def build() -> tuple[hub_common.Sheet, dict[str, Placed]]:
    hub_common.restart("wl-xgaze/eye-box-adapter")
    s = hub_common.Sheet(NAME, 1)
    parts: dict[str, Placed] = {}

    def add(role, lib, sym, value, nets, footprint, prefix, mpn, maker):
        assert role not in parts, role
        props = {"MPN": mpn, "Manufacturer": maker} if mpn else None
        ref = s.part(lib, sym, value, nets, footprint, prefix, props)
        parts[role] = Placed(ref, value, footprint, nets, s.sch.instance_uuid[ref], mpn, maker, role)

    def r(role, value, a, b, mpn, maker=YAGEO, fp=R0603):
        add(role, "Device", "R", value, {"1": a, "2": b}, fp, "R", mpn, maker)

    def c(role, value, a, mpn, b="GND", fp=C0603, maker="KEMET"):
        add(role, "Device", "C", value, {"1": a, "2": b}, fp, "C", mpn, maker)

    # The lab's standard ceramics since 2026-12-27: soft ends, which open rather than short if the board bends.
    # How much of each is left at its voltage: docs/hardware/adapter-parts.md, "Capacitors".
    C100N, C4U7 = "C0603X104K5RACTU", "C0805X475K3RACTU"

    def c1u(role, a):
        c(role, "1u 25V", a, "GCJ188R71E105KA01D", maker=MURATA)

    def c10u(role, a):
        c(role, "10u 50V", a, "12105C106K4Z2A", fp=C1210, maker=AVX)

    s.sch.text("wl-xgaze: the eye box's PC adapter. USB-C to one fiber out (light = 0) and one fiber in. "
               "Made by hardware/gen/gen_adapter.py; do not edit.", 25.4, 22.86)
    s.sch.text("Parts, sources and arithmetic: docs/hardware/adapter-parts.md. Dark is idle: no light "
               "unless USB has set the bridge up AND the bridge sends a zero.", 25.4, 27.94)

    # -- the USB port ---------------------------------------------------------------------------------
    s.note("1  USB-C port: clamps on every contact; 5.1 kohm on each CC pin asks the PC for 5 V.")
    add("usb", "Connector", "USB_C_Receptacle_USB2.0_16P", "USB4105-GF-A",
        {**{p: "GND" for p in ("A1", "A12", "B1", "B12", "SH")}, **{p: "VBUS" for p in ("A4", "A9", "B4", "B9")},
         "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM",
         "A8": None, "B8": None},
        "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", "J", "USB4105-GF-A", "GCT")
    r("cc1", "5.1k", "CC1", "GND", "RC0603FR-075K1L")
    r("cc2", "5.1k", "CC2", "GND", "RC0603FR-075K1L")
    for role, a, b in (("esd_cc", "CC1", "CC2"), ("esd_data", "USB_DP", "USB_DM")):
        add(role, "Power_Protection", "TPD2E2U06DRL", "TPD2E2U06DRLR", {"1": None, "2": None, "3": b, "4": "GND", "5": a},
            "Package_TO_SOT_SMD:SOT-553", "D", "TPD2E2U06DRLR", TI)
    add("tvs", "Diode", "SMAJ26CA", "SMAJ26CA", {"1": "VBUS", "2": "GND"}, "Diode_SMD:D_SMA", "D",
        "SMAJ26CA-13-F", DIODES)

    # -- the electronic fuse --------------------------------------------------------------------------
    s.note("2  Electronic fuse: up to 24 V either way round does no harm; cuts off above 6 V; limits the current. "
           "RTN is its own ground and must not touch GND.")
    c("in_1u", "1u 50V", "VBUS", "08055C105K4Z2A", fp=C0805, maker=AVX)
    c("in_100n", "100n", "VBUS", C100N)

    add("fuse", "Power_Management", "TPS26600PWP", "TPS26600PWP",
        {"1": "VBUS", "2": "VBUS", "3": "VBUS", "4": None, "5": "OVP", "6": "RTN", "7": None, "8": "RTN", "9": "GND",
         "10": None, "11": "FUSE_ILIM", "12": "FUSE_DVDT", "13": None, "14": None, "15": "VSAFE", "16": "VSAFE",
         "17": "RTN"},
        "Package_SO:HTSSOP-16-1EP_4.4x5mm_P0.65mm_EP3.4x5mm_Mask3x3mm_ThermalVias", "U", "TPS26600PWPT", TI)
    r("ovp_top", "49.9k", "VBUS", "OVP_MID", "RC0603FR-0749K9L")
    r("ovp_mid", "49.9k", "OVP_MID", "OVP", "RC0603FR-0749K9L")
    r("ovp_low", "24.9k", "OVP", "RTN", "RC0603FR-0724K9L")
    add("ovp_clamp", "Device", "D_Zener", "7.5V", {"1": "OVP_MID", "2": "RTN"}, "Diode_SMD:D_SOD-123", "D",
        "BZT52C7V5Q-7-F", DIODES)
    r("ilim", "47k", "FUSE_ILIM", "RTN", "RC0603FR-0747KL")
    c("dvdt", "100n", "FUSE_DVDT", C100N, b="RTN")

    # -- 5 V ------------------------------------------------------------------------------------------
    s.note("3  5 V made steady (4.93 to 5.16 V) from a USB port's 4.4 to 5.5 V: the receiver needs 4.75 V.")
    s.note("    At the start a diode and 10 ohm fill the 5 V capacitors gently, and 100 kohm with 1 uF hold the converter off "
           "until that is done: else it would take more at once than USB allows.")
    c10u("buck_in", "VSAFE")
    c10u("buck_in_b", "VSAFE")
    c("buck_in_100n", "100n", "VSAFE", C100N)
    add("buck", "Regulator_Switching", "TPS63000", "TPS63000DRC",
        {"1": "+5V", "2": "BUCK_L2", "3": "GND", "4": "BUCK_L1", "5": "VSAFE", "6": "BUCK_EN", "7": "AWAKE", "8": "BUCK_VINA",
         "9": "GND", "10": "BUCK_FB", "11": "GND"},
        "Package_SON:Texas_DRC0010J_ThermalVias", "U", "TPS63000DRCR", TI)
    add("buck_l", "Device", "L", "2.2u", {"1": "BUCK_L1", "2": "BUCK_L2"}, f"{LIB}:L_Bourns_SRP3212A", "L",
        "SRP3212A-2R2M", "Bourns")
    r("en_wait", "100k", "VSAFE", "BUCK_EN", "AC0603FR-07100KL")
    c1u("en_hold", "BUCK_EN")
    add("pre_d", "Device", "D", "1N4148W", {"1": "PRE", "2": "VSAFE"}, "Diode_SMD:D_SOD-123", "D", "1N4148W-E3-18", "Vishay General Semiconductor")
    r("pre_r", "10 0.25W", "PRE", "+5V", "RC1206FR-0710RL", fp="Resistor_SMD:R_1206_3216Metric")
    r("vina", "100", "VSAFE", "BUCK_VINA", "AC0603FR-07100RL")
    c("vina_100n", "100n", "BUCK_VINA", C100N)
    r("fb_top", "90.9k 0.1%", "+5V", "BUCK_FB", "ERA-3AEB9092V", "Panasonic Electronic Components")
    r("fb_low", "10k 0.1%", "BUCK_FB", "GND", "RG1608P-103-B-T5", "Susumu")
    c("fb_ff", "22p", "+5V", "C0603C220J5GACTU", b="BUCK_FB", maker="KEMET")
    c10u("out_a", "+5V")
    c10u("out_b", "+5V")
    c("out_100n", "100n", "+5V", C100N)

    # -- the bridge -----------------------------------------------------------------------------------
    s.note("4  USB to serial bridge. The Enhanced port carries the link; the other is not used. AWAKE is low until USB "
           "has set the bridge up, and in suspend.")
    add("bridge", LIB, "CP2105", "CP2105-F01-GM",
        {"1": None, "2": "GND", "3": "USB_DP", "4": "USB_DM", "5": "+3V3", "6": "+3V3", "7": "+5V", "8": "+5V",
         "9": "BRIDGE_RST", "10": None, "11": None, "12": "RXD", "13": "TXD", "14": None, "15": None, "16": "BRIDGE_VPP",
         "17": "AWAKE", "18": None, "19": None, "20": "SCI_RXD", "21": None, "22": None, "23": None, "24": None,
         "25": "GND"}, QFN24, "U", "CP2105-F01-GM", "Silicon Labs")
    c1u("regin", "+5V")
    c1u("vdd_1u", "+3V3")
    c("vdd_100n", "100n", "+3V3", C100N)
    c1u("vio_1u", "+3V3")
    c("vpp", "4.7u 25V", "BRIDGE_VPP", C4U7, fp=C0805)
    r("rst", "10k", "+3V3", "BRIDGE_RST", "RC0603FR-0710KL")
    r("sci_rxd", "10k", "+3V3", "SCI_RXD", "RC0603FR-0710KL")
    r("txd_up", "10k", "+3V3", "TXD", "RC0603FR-0710KL")
    r("awake_down", "4.7k", "AWAKE", "GND", "RC0603FR-074K7L")

    # -- power to the light ---------------------------------------------------------------------------
    s.note("5  The transmitter and the receiver have power only while AWAKE is high.")
    c1u("sw_in", "+5V")
    add("switch", LIB, "TPS22919DCK", "TPS22919DCK",
        {"1": "+5V", "2": "GND", "3": "AWAKE", "4": None, "5": "+5V_SW", "6": "+5V_SW"},
        "Package_TO_SOT_SMD:SOT-363_SC-70-6", "U", "TPS22919DCKT", TI)

    # -- fiber out ------------------------------------------------------------------------------------
    s.note("6  Fiber out: light only while TXD is low AND AWAKE is high (the gate's C low passes B). "
           "The pull-down holds the light off while the gate has no power.")
    c("tx_4u7", "4.7u 25V", "+5V_SW", C4U7, fp=C0805)
    c("tx_100n", "100n", "+5V_SW", C100N)
    add("gate", "74xGxx", "74LVC1G97", "SN74LVC1G97",
        {"1": "AWAKE", "2": "GND", "3": "GND", "4": "LIGHT", "5": "+3V3", "6": "TXD"},
        "Package_TO_SOT_SMD:SOT-23-6", "U", "SN74LVC1G97DBVR", TI)
    c("gate_100n", "100n", "+3V3", C100N)
    r("light_down", "4.7k", "LIGHT", "GND", "RC0603FR-074K7L")
    add("fet", LIB, "AO3400A", "AO3400A", {"1": "LIGHT", "2": "GND", "3": "TX_K"}, "Package_TO_SOT_SMD:SOT-23", "Q",
        "AO3400A", "Alpha & Omega Semiconductor")
    r("tx_r", "43 0.75W", "+5V_SW", "TX_A", "AC2010FK-0743RL", fp="Resistor_SMD:R_2010_5025Metric")
    add("tx", LIB, "HFBR-1414TZ", "HFBR-1414TZ",
        {"1": None, "2": "TX_A", "3": "TX_K", "4": None, "5": None, "6": "TX_A", "7": "TX_A", "8": None},
        f"{LIB}:HFBR_ST", "U", "HFBR-1414TZ", BROADCOM)

    # -- fiber in -------------------------------------------------------------------------------------
    s.note("7  Fiber in: the receiver pulls low when lit; 1.5 kohm to 3.3 V, then a Schmitt buffer.")
    add("rx_l", "Device", "L", "1u", {"1": "+5V_SW", "2": "RX_VCC"}, "Inductor_SMD:L_0805_2012Metric", "L",
        "LQM21PN1R0MC0D", MURATA)
    c("rx_4u7", "4.7u 25V", "RX_VCC", C4U7, fp=C0805)
    c("rx_100n", "100n", "RX_VCC", C100N)
    add("rx", LIB, "HFBR-2412TZ", "HFBR-2412TZ",
        {"1": None, "2": "RX_VCC", "3": "GND", "4": None, "5": None, "6": "RX_OC", "7": "GND", "8": None},
        f"{LIB}:HFBR_ST", "U", "HFBR-2412TZ", BROADCOM)
    r("rx_up", "1.5k", "+3V3", "RX_OC", "RC0603FR-071K5L")
    add("buffer", "74xGxx", "74LVC1G17", "SN74LVC1G17",
        {"1": None, "2": "RX_OC", "3": "GND", "4": "RXD", "5": "+3V3"}, "Package_TO_SOT_SMD:SOT-23-5", "U",
        "SN74LVC1G17DBVT", TI)
    c("buffer_100n", "100n", "+3V3", C100N)

    # -- lights ---------------------------------------------------------------------------------------
    s.note("8  Lights: READY (USB has set it up), TO BOX (light goes out), FROM BOX (light comes in).")
    LEDFP = "LED_SMD:LED_Kingbright_APA1606_1.6x0.6mm_Horizontal"
    # each resistor stands at the signal, not at the light, so that no fast edge runs the board's length
    for role, up, mid, low, ohms, mpn in (("ready", "+5V_SW", "LED_READY", "GND", "1k", "APA1606ZGCK"),
                                          ("to_box", "+5V_SW", "LED_TO", "TX_K", "1k", "APA1606SYCK"),
                                          ("from_box", "+3V3", "LED_FROM", "RXD", "470", "APA1606SYCK")):
        add(f"{role}_led", "Device", "LED", role.replace("_", " ").upper(), {"1": mid, "2": up}, LEDFP, "D", mpn, KINGBRIGHT)
        r(f"{role}_r", ohms, mid, low, "RC0603FR-071KL" if ohms == "1k" else "RC0603FR-07470RL")

    # -- the bridge's start -----------------------------------------------------------------------------
    # last of the sheet, so that no other part's number moved when the review of 2026-12-28 asked for it
    s.note("9  The bridge's start: its supply rises in 2 to 4 ms, and its sheet asks for 1 ms at most. So U109 holds it in reset "
           "until 3.3 V has stood above 2.9 V for 130 ms or more, also after a quick unplug and plug.")
    add("sup", LIB, "TLV803E_R", "TLV803EA29R", {"1": "BRIDGE_RST", "2": "GND", "3": "+3V3"}, "Package_TO_SOT_SMD:SOT-23", "U",
        "TLV803EA29RDBZR", TI)
    c1u("sup_1u", "+3V3")

    s.note("    A dead short inside the board: the fuse lets go in 0.25 us, and its output would swing far below ground. "
           "A Schottky catches most of that (TI SLVSDG2G, 11.1).")
    add("catch_fuse", "Device", "D_Schottky", "B340A", {"1": "VSAFE", "2": "GND"}, "Diode_SMD:D_SMA", "D", "B340A-13-F", DIODES)

    # -- test pads ------------------------------------------------------------------------------------
    s.note("10  Test pads for the bring-up list (docs/hardware/adapter-bring-up.md).")
    for role, net in (("tp_vbus", "VBUS"), ("tp_vsafe", "VSAFE"), ("tp_5v", "+5V"), ("tp_3v3", "+3V3"),
                      ("tp_sw", "+5V_SW"), ("tp_awake", "AWAKE"), ("tp_txd", "TXD"), ("tp_light", "LIGHT"),
                      ("tp_txk", "TX_K"), ("tp_rxoc", "RX_OC"), ("tp_rxd", "RXD"), ("tp_gnd1", "GND"), ("tp_gnd2", "GND"),
                      ("tp_rst", "BRIDGE_RST")):
        add(role, "Connector", "TestPoint", net, {"1": net}, "TestPoint:TestPoint_Pad_D1.5mm", "TP", "", "")

    s.newline()
    for net in ("VBUS", "GND", "BUCK_VINA", "RX_VCC"):
        s.flag(net)
    return s, parts
