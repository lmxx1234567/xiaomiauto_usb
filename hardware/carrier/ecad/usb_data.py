"""Native USB3 data path capture; CC, power and USB2 filter remain open.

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
def esd_pins(nets):
    # TI DQA channels 1,2,4,5; 3/8 ground. Optional NC pads
    # are deliberately unconnected until flow-through layout is reviewed.
    return dict(zip(("1","2","4","5"),nets)) | {"3":"GND","8":"GND","6":None,"7":None,"9":None,"10":None}

# ref, symbol, footprint, MPN/value, JLC, schematic origin, board origin/angle, pin map.
PARTS=[
    ("J4","Connector:USB_C_Receptacle",USB,"105450-0101","C134092",(396.24,322.58),(4.55,52.0,-90),USB_PINS),
    *[(f"C{i+1}","Device:C",CAP,"100nF 16V","C126523",(55.88+73.66*i,327.66),(17+2*i,46,0),{"1":a,"2":b}) for i,(a,b) in enumerate(TX)],
    *[(f"R{i+3}","Device:R",RES,"0R","C17168",(55.88+73.66*i,375.92),(17+2*i,50,0),{"1":a,"2":b}) for i,(a,b) in enumerate(RX)],
    ("D1","Power_Protection:TPD4E02B04DQA",ESD,"TPD4E02B04QDQARQ1","C1973193",(508.0,289.56),(12.6,48.0,0),esd_pins(("USB_TX1_P","USB_TX1_N","USB_RX2_P","USB_RX2_N"))),
    ("D2","Power_Protection:TPD4E02B04DQA",ESD,"TPD4E02B04QDQARQ1","C1973193",(508.0,350.52),(12.6,55.0,0),esd_pins(("USB_TX2_P","USB_TX2_N","USB_RX1_P","USB_RX1_N"))),
]

def stock_symbol(symbol_id):
    lib,name=symbol_id.split(":")
    symbols=Path(f"/usr/share/kicad/symbols/{lib}.kicad_sym").read_text()
    start=symbols.index(f'(symbol "{name}"\n')
    end=symbols.index('\n\t(symbol "',start+1)
    return symbols[start:end].replace(f'(symbol "{name}"',f'(symbol "{symbol_id}"',1)

def pin_positions(symbol_id):
    source=stock_symbol(symbol_id)
    return {number:tuple(map(float,position.split())) for position,number in
            re.findall(r'\(pin [^\n]+\n\s*\(at ([^\)]+)\).*?\(number "([^"]*)"',source,re.S)}
