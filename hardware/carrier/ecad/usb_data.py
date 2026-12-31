"""Native USB3/USB2 data and sink CC capture; protected power remains open.

Each tuple maps the reference CM4 lane to its connector-side net. The
receptacle, coupling capacitors and array pads have verified pin designators.
Positions are provisional, not routing or mechanical sign-off.
"""
import re
from pathlib import Path

TX = [
    ("SSTX1P_DP_TX_D1P","USB_TX1_P"),
    ("SSTX1N_DP_TX_D1N","USB_TX1_N"),
    ("SSTX2P_DP_TX_D3P","USB_TX2_P"),
    ("SSTX2N_DP_TX_D3N","USB_TX2_N"),
]
RX = [
    ("SSRX1P_DP_TX_D0P","USB_RX1_P"),
    ("SSRX1N_DP_TX_D0N","USB_RX1_N"),
    ("SSRX2P_DP_TX_D2P","USB_RX2_P"),
    ("SSRX2N_DP_TX_D2N","USB_RX2_N"),
]
RES="Resistor_SMD:R_0402_1005Metric"
CAP="Capacitor_SMD:C_0402_1005Metric"
ESD="Package_SON:USON-10_2.5x1.0mm_P0.5mm"
ESD_FLOW="Carrier:TPD4E02B04Q1_FLOW"
# TI TPD4E02B04-Q1 section 5: pins 6,7,9,10 have NO internal connection;
# they can serve as optional PCB straight-through lands. Represent them
# as passive layout-only terminals rather than implying an internal path.
ESD_FLOW_PINS=[
    (str(n),label,"passive",-15.24 if n<=5 else 15.24,
     5.08-2.54*((n-1) if n<=5 else (10-n)),0 if n<=5 else 180)
    for n,label in enumerate(("IO1","IO2","GND","IO3","IO4",
        "NC_FLOW_4","NC_FLOW_3","GND","NC_FLOW_2","NC_FLOW_1"),1)
]

USB="Connector_USB:USB_C_Receptacle_Molex_105450-0101"
USB_PINS={
    **dict.fromkeys(("A1","A12","B1","B12"),"GND"),
    **dict.fromkeys(("A4","A9","B4","B9"),"USB_VBUS_IN"),
    "A2":"USB_TX1_P","A3":"USB_TX1_N","B2":"USB_TX2_P","B3":"USB_TX2_N",
    "A10":"USB_RX2_N","A11":"USB_RX2_P","B10":"USB_RX1_N","B11":"USB_RX1_P",
    "A5":"USB_CC1","B5":"USB_CC2",
    "A6":"USB2_PORT_DP","B6":"USB2_PORT_DP","A7":"USB2_PORT_DM","B7":"USB2_PORT_DM",
    "A8":None,"B8":None, # sink-only USB data; no DP/SBU mode
    "SH":"GND", # reference carrier shield bond; enclosure contact still under review
}
def esd_flow(nets):
    return dict(zip(("1","2","4","5"),nets)) | dict(zip(("10","9","7","6"),nets)) | {"3":"GND","8":"GND"}
# ref, symbol, footprint, MPN/value, JLC, schematic origin, board origin/angle, pin map.
PARTS=[
    ("J4","Connector:USB_C_Receptacle",USB,"105450-0101","C134092",(396.24,322.58),(4.55,52.0,-90),USB_PINS),
    *[(f"C{i+1}","Device:C",CAP,"100nF 16V","C126523",(55.88+73.66*i,327.66),(16.7,(17.48,17.48,22.28,22.28)[i]+(-.55 if i%2==0 else .55),0),{"1":a,"2":b}) for i,(a,b) in enumerate(TX)],
    *[(f"R{i+3}","Device:R",RES,"0R","C17168",(55.88+73.66*i,375.92),(16.7,(15.08,15.08,19.88,19.88)[i]+(-.55 if i%2==0 else .55),0),{"1":a,"2":b}) for i,(a,b) in enumerate(RX)],
    ("D1",ESD_FLOW,ESD,"TPD4E02B04QDQARQ1","C1973193",(508.0,289.56),(12.6,49.0,0),esd_flow((None,None,"USB_TX1_P","USB_TX1_N"))),
    ("D10",ESD_FLOW,ESD,"TPD4E02B04QDQARQ1","C1973193",(508.0,411.48),(12.6,55.0,0),esd_flow(("USB_RX2_N","USB_RX2_P",None,None))),
    ("D2",ESD_FLOW,ESD,"TPD4E02B04QDQARQ1","C1973193",(508.0,350.52),(10,52.5,0),esd_flow(("USB_TX2_P","USB_TX2_N","USB_RX1_N","USB_RX1_P"))),
]

# CC controller: onsemi Rev.5 default sink/0x22 variant. Native SCL/SDA
# pull-ups already exist on the module (V1.20 sheet 6 R190/R191).
CC_FP="Package_DFN_QFN:WQFN-14-1EP_2.5x2.5mm_P0.5mm_EP1.45x1.45mm"
CC_PINS={
    "1":"USB_CC2_PROTECTED","14":"USB_CC2_PROTECTED","10":"USB_CC1_PROTECTED","11":"USB_CC1_PROTECTED",
    "2":"USB_VBUS_SENSE_PROTECTED", # sense-only protection captured separately in vbus_data.py
    "3":"VCC_3V3_S0","4":"VCC_3V3_S0",
    "5":"USBCC_INT_L","6":"I2C6_SCL_M3","7":"I2C6_SDA_M3",
    "8":"GND","9":"GND","15":"GND",
    "12":"VCONN_NO_SOURCE_REVIEW","13":"VCONN_NO_SOURCE_REVIEW",
}
PARTS += [
    ("U1","Interface_USB:FUSB302BMPX",CC_FP,"FUSB302BMPX","C132291",
        (408.94,252.73),(28,52,0),CC_PINS),
    ("C5","Device:C",CAP,"220pF 50V C0G","C71693",(55.88,245.11),(23.5,55.4,0),{"1":"USB_CC1_PROTECTED","2":"GND"}),
    ("C6","Device:C",CAP,"220pF 50V C0G","C71693",(129.54,245.11),(24,57.5,0),{"1":"USB_CC2_PROTECTED","2":"GND"}),
    ("C7","Device:C",CAP,"100nF 16V","C126523",(203.2,245.11),(25.75,54.6,180),{"1":"VCC_3V3_S0","2":"GND"}),
    ("C8","Device:C",CAP,"1uF 10V X7R","C528974",(276.86,245.11),(32,53,0),{"1":"VCC_3V3_S0","2":"GND"}),
    ("R7","Device:R",RES,"10k 1%","C25744",(330.2,245.11),(32,57,0),{"1":"VCC_3V3_S0","2":"USBCC_INT_L"}),
]
# USB2 common-mode filter after the low-speed short-to-VBUS isolator.
# TDK ACM2012 automotive catalogue p. 3 confirms coils 1-4 and 2-3.
# The custom footprint follows the exact official land dimensions, not
# a similarly named drop-in. JLC assembly availability still unverified.
PARTS += [
    ("L1","Device:L_Coupled_1423","Carrier:TDK_ACM2012_2P","ACM2012-900-2P-T001","C307642",
        (302.26,292.10),(27.5,46.5,0),
        {"1":"USB2_DP_PROTECTED","4":"USB2_OTG0_DP","2":"USB2_DM_PROTECTED","3":"USB2_OTG0_DM"}),
    # TI SLVSEL8 section 8.3.1 explicitly supports DP/DM through SBU FETs.
    # D1/D2 TVS pins are unused and grounded; SBU connector pads stay NC.
    # Bench-only cold start: RPD_G1/RPD_G2 grounded; production single
    # cable supply needs a separately verified dead-battery handoff.
    ("U10","Power_Protection:TPD6S300A","Carrier:TI_RUK0020B","TPD6S300ARUKR","C2876380",
        (203.20,290.83),(17.8,55,0),{
            "1":"USB2_PORT_DP","2":"USB2_PORT_DM","3":"USB_PROTECT_VBIAS",
            "4":"USB_CC1","5":"USB_CC2","6":"GND","7":"GND","8":"GND",
            "9":"USB_PROTECT_FAULT_L","10":"VCC_3V3_S0","11":"USB_CC2_PROTECTED","12":"USB_CC1_PROTECTED",
            "13":"GND","14":"USB2_DM_PROTECTED","15":"USB2_DP_PROTECTED",
            "16":"GND","17":"GND","18":"GND","19":"GND","20":"GND","21":"GND"}),
    ("C45","Device:C",CAP,"100nF 50V X7R","C131394",(601.98,434.34),(21.5,53.25,0),{"1":"USB_PROTECT_VBIAS","2":"GND"}),
    ("C46","Device:C",CAP,"1uF 10V X7R","C528974",(670.56,434.34),(20.8,57.5,0),{"1":"VCC_3V3_S0","2":"GND"}),
    ("R47","Device:R",RES,"10k 1%","C25744",(739.14,434.34),(28,57.7,0),{"1":"VCC_3V3_S0","2":"USB_PROTECT_FAULT_L"}),
    ("R48","Device:R",RES,"4.7k 1%","C25900",(807.72,434.34),(35,55,0),{"1":"USB_PROTECT_FAULT_L","2":"SPI2_MISO_M1"}),
]

def stock_symbol(symbol_id):
    lib,name=symbol_id.split(":")
    symbols=Path(f"/usr/share/kicad/symbols/{lib}.kicad_sym").read_text()
    start=symbols.index(f'(symbol "{name}"\n')
    end=symbols.index('\n\t(symbol "',start+1)
    source=symbols[start:end]
    # Flatten KiCad's inherited symbol using the alias's own metadata
    # and the base's drawing and pins (native library parity).
    match=re.search(r'\(extends "([^"]+)"\)',source)
    if match:
        parent=match.group(1)
        base=stock_symbol(f"{lib}:{parent}")
        first_prop=base.index('\n\t\t(property ')
        graphics=base.index('\n\t\t(symbol ')
        alias_props=source[source.index('\n\t\t(property '):source.index('\n\t\t(embedded_fonts ')]
        source=(base[:first_prop].replace(f'"{lib}:{parent}"',f'"{name}"')
                +alias_props+base[graphics:].replace(f'"{parent}_',f'"{name}_'))
    return source.replace(f'(symbol "{name}"',f'(symbol "{symbol_id}"',1)

def pin_positions(symbol_id):
    source=stock_symbol(symbol_id)
    return {number:tuple(map(float,position.split())) for position,number in
            re.findall(r'\(pin [^\n]+\n\s*\(at ([^\)]+)\).*?\(number "([^"]*)"',source,re.S)}
