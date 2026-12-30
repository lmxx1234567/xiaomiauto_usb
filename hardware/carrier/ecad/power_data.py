"""Independent current-limited bench 5 V path. No USB VBUS power connection."""
from usb_data import RES, CAP
CAP60="Capacitor_SMD:C_0603_1608Metric"
CAP1206="Capacitor_SMD:C_1206_3216Metric"
FUSE="Carrier:TPS259474L"
FUSE_FP="Carrier:TI_RPW0010A"
WIRE="Connector_Wire:SolderWirePad_1x01_SMD_2x4mm"
SCHOTTKY="Diode_SMD:Nexperia_CFP3_SOD-123W"
BARE={"TP1","TP2"}
# TI SLVSFC9C Fig.5-1/Table5-1; latch-off circuit breaker variant.
FUSE_PINS = [
    ("5","IN","power_in",-15.24,5.08,0),
    ("1","EN/UVLO","input",-15.24,0,0),
    ("2","OVLO","input",-15.24,-2.54,0),
    ("9","ILM","passive",-15.24,-5.08,0),
    ("10","ITIMER","passive",-15.24,-7.62,0),
    ("6","OUT","power_out",15.24,5.08,180),
    ("3","PG","open_collector",15.24,0,180),
    ("4","PGTH","input",15.24,-2.54,180),
    ("7","DVDT","passive",15.24,-5.08,180),
    ("8","GND","power_in",0,-12.7,90),
]
def efuse_symbol(embedded=False):
    n="TPS259474L"
    full="Carrier:"+n if embedded else n
    out=[f'(symbol "{full}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
         '(property "Reference" "U" (at 0 10.16 0) (effects (font (size 1.27 1.27))))',
         f'(property "Value" "{n}" (at 0 12.7 0) (effects (font (size 1.27 1.27))))',
         f'(property "Footprint" "{FUSE_FP}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         '(property "Datasheet" "https://www.ti.com/lit/ds/symlink/tps25947.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         f'(symbol "{n}_0_1" (rectangle (start -11.43 8.89) (end 11.43 -10.16) (stroke (width 0.254) (type default)) (fill (type background))))',
         f'(symbol "{n}_1_1"']
    for p,name,kind,x,y,a in FUSE_PINS:
        length=2.54 if p=="8" else 3.81
        out.append(f'(pin {kind} line\n (at {x} {y} {a}) (length {length}) (name "{name}" (effects (font (size 1 1)))) (number "{p}" (effects (font (size 1 1)))))')
    out.append('))')
    return '\n'.join(out)

def pins(prefix,src,out):
    return {"5":src,"6":out,"1":prefix+"_UV","2":prefix+"_OV","9":prefix+"_ILM",
            "7":prefix+"_DVDT","8":"GND","10":None,"3":None,"4":"GND"}
# Standalone calibrated, current-limited 5.05 ±0.02 V source for EVT only.
# The first eFuse protects the shared 5 V rail; the second limits the module
# connector branch separately. 3V3_PCIE will be driven by its own regulator.
PARTS=[
    ("TP1","Connector:TestPoint",WIRE,"EVT_5V_INPUT","N/A",(54.61,450.85),(98.5,3,0),{"1":"EVT_5V_RAW"}),
    ("TP2","Connector:TestPoint",WIRE,"EVT_GROUND","N/A",(54.61,480.06),(104,12,0),{"1":"GND"}),
    ("U2",FUSE,FUSE_FP,"TPS259474LRPWR","C2864845",(127,458.47),(91,8,0),pins("IN","EVT_5V_RAW","SYS_5V_PROTECTED")),
    ("U3",FUSE,FUSE_FP,"TPS259474LRPWR","C2864845",(441.96,458.47),(73,8,0),pins("SOM","SYS_5V_PROTECTED","+5V_INPUT")),
]
# Independent dividers: 560k/200k main UV, 56k/20k module UV,
# 560k/160k OV, nominal 4.56/5.4 V. Q1 gates the module UV divider;
# resistor tolerances, leakage and actual power-source range must be checked.
for index,(prefix,src,base,board_x) in enumerate([("IN","EVT_5V_RAW",190.5,91),("SOM","SYS_5V_PROTECTED",505.46,73)]):
    for j,(val,code,n1,n2) in enumerate([
        ("560k 1%" if index==0 else "56k 1%","C413121" if index==0 else "C114756",src if index==0 else "SOM_UV_SENSE_SUPPLY",prefix+"_UV"),
        ("200k 1%" if index==0 else "20k 1%","C25764" if index==0 else "C93942",prefix+"_UV","GND"),
        ("160k 1%","C481956",prefix+"_OV","GND"),
        ("750R 1%" if index==0 else "2.49k 1%","C854422" if index==0 else "C25884",prefix+"_ILM","GND"),
    ]):
        PARTS.append((f"R{13+index*4+j}","Device:R",RES,val,code,
            (base+j*55.88,447.04),[(board_x-4,4,0),(board_x-4,6,180),(board_x-4,8,180),(board_x+3,6.5,0)][j],{"1":n1,"2":n2}))
    PARTS.append((f"R{24+index}","Device:R",RES,"560k 1%","C413121",
        (base+3*55.88,480.06),(board_x-4,10,0),{"1":src,"2":prefix+"_OV"}))
# CIN local, inrush set capacitor and COUT from TI recommendations.
for index,(prefix,src,out,base,board_x) in enumerate([
    ("IN","EVT_5V_RAW","SYS_5V_PROTECTED",127,91),
    ("SOM","SYS_5V_PROTECTED","+5V_INPUT",441.96,73),
]):
    for j,(fp,val,code,n1,px,py) in enumerate([
        (CAP60,"1uF 50V X7R","C90540",src,board_x-1.025,5.5),
        (CAP,"4.7nF 50V X7R","C1538",prefix+"_DVDT",board_x+3,9.5),
        (CAP1206,"22uF 10V X7R","C126598",out,board_x+1.725,13.5),
        (CAP,"100nF 16V","C126523",out,board_x+3,11.5),
    ]):
        PARTS.append((f"C{14+index*4+j}","Device:C",fp,val,code,
            (base+j*60.96,515.62),(px,py,180 if j==0 else 0),{"1":n1,"2":"GND"}))
    PARTS.append((f"D{4+index}","Device:D_Schottky",SCHOTTKY,"PMEG4030ER-QX","C5709679",
        (base+243.84,515.62),(board_x-3.3,13.5,180),{"1":out,"2":"GND"}))

# TI TPS564252: 3–17 V, 4 A nominal, 600 kHz, low-cost D-CAP3.
BUCK="Carrier:TPS564252"
BUCK_FP="Package_TO_SOT_SMD:Texas_R-PDSO-N6_DRL-6"
BUCK_PINS=[
    ("1","VIN","power_in",-12.7,2.54,0),
    ("5","EN","input",-12.7,0,0),
    ("4","PG","open_collector",-12.7,-2.54,0),
    ("2","SW","output",12.7,2.54,180),
    ("6","FB","input",12.7,-2.54,180),
    ("3","GND","power_in",0,-7.62,90),
]
def buck_symbol(embedded=False):
    n="TPS564252"
    full="Carrier:"+n if embedded else n
    out=[f'(symbol "{full}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
         '(property "Reference" "U" (at 0 6.35 0) (effects (font (size 1.27 1.27))))',
         f'(property "Value" "{n}" (at 0 8.89 0) (effects (font (size 1.27 1.27))))',
         f'(property "Footprint" "{BUCK_FP}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         '(property "Datasheet" "https://www.ti.com/lit/ds/symlink/tps564252.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
         f'(symbol "{n}_0_1" (rectangle (start -8.89 5.08) (end 8.89 -5.08) (stroke (width 0.254) (type default)) (fill (type background))))',
         f'(symbol "{n}_1_1"']
    for p,name,kind,x,y,a in BUCK_PINS:
        length=2.54 if p=="3" else 3.81
        out.append(f'(pin {kind} line\n (at {x} {y} {a}) (length {length}) (name "{name}" (effects (font (size 1 1)))) (number "{p}" (effects (font (size 1 1)))))')
    out.append('))')
    return '\n'.join(out)
PARTS += [
    ("U4",BUCK,BUCK_FP,"TPS564252DRLR","C19191267",(751.84,450.85),(88,42,180),
        {"1":"SYS_5V_PROTECTED","2":"SSD_BUCK_SW","3":"GND","4":None,"5":"PCIE0_PWREN_H","6":"SSD_BUCK_FB"}),
    ("L2","Device:L","Inductor_SMD:L_Bourns_SRP5030T","SRP5030TA-3R3M","C2042118",(792.48,421.64),(94,40.8,0),
        {"1":"SSD_BUCK_SW","2":"3V3_PCIE"}),
    ("R21","Device:R",RES,"100k 1%","C25741",(728.98,494.03),(88,38.5,0),{"1":"PCIE0_PWREN_H","2":"GND"}),
    ("R22","Device:R",RES,"45.3k 0.1%","C851017",(774.7,494.03),(83,45,0),{"1":"3V3_PCIE","2":"SSD_BUCK_FB"}),
    ("R23","Device:R",RES,"10k 0.1%","C190095",(806.45,494.03),(83,47,180),{"1":"SSD_BUCK_FB","2":"GND"}),
    ("C22","Device:C",CAP1206,"22uF 10V X7R","C126598",(55.88,558.8),(90.1,46,0),{"1":"SYS_5V_PROTECTED","2":"GND"}),
    ("C23","Device:C",CAP1206,"22uF 10V X7R","C126598",(125.73,558.8),(90.1,49,0),{"1":"SYS_5V_PROTECTED","2":"GND"}),
    ("C24","Device:C",CAP,"100nF 16V","C126523",(195.58,558.8),(89.2,44.1,0),{"1":"SYS_5V_PROTECTED","2":"GND"}),
    ("C25","Device:C",CAP,"30pF 50V C0G","C882565",(265.43,558.8),(83,49,0),{"1":"3V3_PCIE","2":"SSD_BUCK_FB"}),
    ("C26","Device:C",CAP1206,"22uF 10V X7R","C126598",(335.28,558.8),(100,40,0),{"1":"3V3_PCIE","2":"GND"}),
    ("C27","Device:C",CAP1206,"22uF 10V X7R","C126598",(405.13,558.8),(100,44,0),{"1":"3V3_PCIE","2":"GND"}),
]
