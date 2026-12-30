"""Independent, sense-only USB VBUS path for the bench-powered carrier.

The protected sense node cannot supply the appliance. No source VBUS or
VCONN supply connection is fitted. This is an unqualified hardware design.
"""
from usb_data import RES, CAP
from power_data import CAP60

PROTECT="Carrier:TPD1S514-1"
PROTECT_FP="Carrier:TI_YZ0012_C01"
WINDOW="Carrier:TLV6700"
WINDOW_FP="Carrier:TI_DDC0006A"
CAP80="Capacitor_SMD:C_0805_2012Metric"

# TI SLVSCF6F page 4, YZ package top-side see-through view.
# Repeated power contacts are electrically common, not independent outputs.
PROTECT_PINS=[
    ("B3","VBUS_CON","power_in",-15.24,5.08,0),
    ("C2","VBUS_CON","passive",-15.24,2.54,0),
    ("C3","VBUS_CON","passive",-15.24,0,0),
    ("A1","EN_L","input",-15.24,-5.08,0),
    ("A2","VBUS_SYS","power_out",15.24,5.08,180),
    ("A3","VBUS_SYS","passive",15.24,2.54,180),
    ("B2","VBUS_SYS","passive",15.24,0,180),
    ("B1","VBUS_POWER","power_out",15.24,-5.08,180),
    ("A4","GND","power_in",-7.62,-12.7,90),
    ("B4","GND","passive",-2.54,-12.7,90),
    ("C1","GND","passive",2.54,-12.7,90),
    ("C4","GND","passive",7.62,-12.7,90),
]
# TI SNVSAV2B table 6, DDC package. Both outputs open drain.
WINDOW_PINS=[
    ("3","INA+","input",-15.24,2.54,0),
    ("4","INB-","input",-15.24,-2.54,0),
    ("1","OUTA","open_collector",15.24,2.54,180),
    ("6","OUTB","open_collector",15.24,-2.54,180),
    ("5","VDD","power_in",0,10.16,270),
    ("2","GND","power_in",0,-10.16,90),
]
CUSTOM={
    PROTECT:(PROTECT_PINS,PROTECT_FP,"https://www.ti.com/lit/ds/symlink/tpd1s514.pdf",11.43,8.89,-10.16),
    WINDOW:(WINDOW_PINS,WINDOW_FP,"https://www.ti.com/lit/ds/symlink/tlv6700.pdf",11.43,7.62,-7.62),
}

def native_symbol(symbol_id,embedded=False):
    pins,fp,url,width,top,bottom=CUSTOM[symbol_id]
    name=symbol_id.split(":")[1]
    out=[f'(symbol "{symbol_id if embedded else name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
         f'(property "Reference" "U" (at 0 {top+1.27} 0) (effects (font (size 1.27 1.27))))',
         f'(property "Value" "{name}" (at 0 {top+3.81} 0) (effects (font (size 1.27 1.27))))',
         f'(property "Footprint" "{fp}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         f'(property "Datasheet" "{url}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         f'(symbol "{name}_0_1" (rectangle (start {-width} {top}) (end {width} {bottom}) (stroke (width 0.254) (type default)) (fill (type background))))',
         f'(symbol "{name}_1_1"']
    for number,pname,kind,x,y,angle in pins:
        length=3.81 if angle in (0,180) else 2.54
        out.append(f'(pin {kind} line (at {x} {y} {angle}) (length {length}) (name "{pname}" (effects (font (size 1 1)))) (number "{number}" (effects (font (size 1 1)))))')
    out.append("))")
    return "\n".join(out)

SENSE="USB_VBUS_SENSE_PROTECTED"
OVP_OUT="USB_VBUS_OVP_OUT"
DET="USB2_OTG0_VBUSDET"
PARTS=[
    ("U5",PROTECT,PROTECT_FP,"TPD1S514-1YZR","C140247",(952.5,259.08),(17,46.2,0),
        {"B3":"USB_VBUS_IN","C2":"USB_VBUS_IN","C3":"USB_VBUS_IN","A1":"GND",
        "A2":OVP_OUT,"A3":OVP_OUT,"B2":OVP_OUT,"B1":"USB_VBUS_LDO_UNUSED",
        "A4":"GND","B4":"GND","C1":"GND","C4":"GND"}),
    ("U6",WINDOW,WINDOW_FP,"TLV6700DDCR","C2868382",(952.5,368.3),(65.8,27,0),
        {"3":"USB_VBUS_UV_SENSE","4":"USB_VBUS_OV_SENSE","1":DET,"6":DET,"5":"VCC_3V3_S0","2":"GND"}),
    ("C28","Device:C",CAP60,"1uF 50V X7R","C90540",(866.14,307.34),(17,48.6,0),{"1":"USB_VBUS_IN","2":"GND"}),
    ("C29","Device:C",CAP80,"2.2uF 25V X7R","C126591",(949.96,307.34),(21,46.2,0),{"1":OVP_OUT,"2":"GND"}),
    ("C30","Device:C",CAP60,"1uF 16V X7R","C161212",(1033.78,307.34),(19.0,51.3,0),{"1":"USB_VBUS_LDO_UNUSED","2":"GND"}),
    ("R26","Device:R",RES,"10k 1%","C25744",(1117.6,307.34),(65.8,23,0),{"1":SENSE,"2":"GND"}),
    ("R27","Device:R",RES,"91k 1%","C144733",(866.14,401.32),(62.5,24.5,0),{"1":SENSE,"2":"USB_VBUS_UV_SENSE"}),
    ("R28","Device:R",RES,"10k 1%","C25744",(942.34,401.32),(62.5,27,0),{"1":"USB_VBUS_UV_SENSE","2":"GND"}),
    ("R29","Device:R",RES,"133k 1%","C144797",(1018.54,401.32),(69.1,24.5,0),{"1":SENSE,"2":"USB_VBUS_OV_SENSE"}),
    ("R30","Device:R",RES,"10k 1%","C25744",(1094.74,401.32),(69.1,27,0),{"1":"USB_VBUS_OV_SENSE","2":"GND"}),
    ("R31","Device:R","Resistor_SMD:R_1206_3216Metric","120R 1% 0.5W","C723395",(1117.6,259.08),(22.0,49.2,0),{"1":OVP_OUT,"2":SENSE}),
    ("C31","Device:C",CAP,"100nF 16V","C126523",(866.14,449.58),(65.8,30,0),{"1":"VCC_3V3_S0","2":"GND"}),
    ("C32","Device:C",CAP,"1nF 50V","C1523",(942.34,449.58),(62.5,29.5,0),{"1":"USB_VBUS_UV_SENSE","2":"GND"}),
    ("C33","Device:C",CAP,"1nF 50V","C1523",(1018.54,449.58),(69.1,29.5,0),{"1":"USB_VBUS_OV_SENSE","2":"GND"}),
]
