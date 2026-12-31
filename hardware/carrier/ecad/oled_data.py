"""Shell-mounted WEO012864CWAP3N00F00 ZIF variant; not the 0.7 mm hotbar panel."""
from usb_data import RES,CAP
from vbus_data import CAP80

FPC="Carrier:OLED_FPC30"
FPC_FP="Carrier:Hirose_FH12_30S"
LDO="Carrier:OLED_LDO_DBV"
LDO_FP="Package_TO_SOT_SMD:SOT-23-5"
XLAT="Carrier:TCA9406"
XLAT_FP="Carrier:TI_DCU0008A"

# Exact Winstar WEO012864C-ZIF drawing and pin table, not a generic SSD1306.
# The FH12 candidate requires 3.5 mm minimum exposed contact length; panel
# drawing only 3.3 +/- 0.3 mm. Do not release until vendor confirms fit
# or an exact mating alternative is selected.
names=["NC_GND_REVIEW","C1N","C1P","C2P","C2N","VDD2","NC","VSS","VDD1","IM0","IM1","IM2","CSB","RESB","SA0","WRB","RDB","D0_SCL","D1_SDA","D2","D3","D4","D5","D6","D7","IREF","VCOMH","VPP","NC","NC_GND_REVIEW"]
FPC_PINS=[(str(i),name,"passive",-20.32 if i<=15 else 20.32,
           17.78-2.54*((i-1)%15),0 if i<=15 else 180) for i,name in enumerate(names,1)]
LDO_PINS=[("1","IN","power_in",-12.7,2.54,0),("3","EN","input",-12.7,-2.54,0),
          ("5","OUT","power_out",12.7,2.54,180),("4","NC","no_connect",12.7,-2.54,180),
          ("2","GND","power_in",0,-10.16,90)]
XLAT_PINS=[("1","SDA_B","bidirectional",-15.24,2.54,0),("8","SCL_B","bidirectional",-15.24,-2.54,0),
           ("7","VCCB","power_in",-15.24,7.62,0),("6","OE","input",-15.24,-7.62,0),
           ("4","SDA_A","bidirectional",15.24,2.54,180),("5","SCL_A","bidirectional",15.24,-2.54,180),
           ("3","VCCA","power_in",15.24,7.62,180),("2","GND","power_in",0,-12.7,90)]
CUSTOM={
 FPC:(FPC_PINS,FPC_FP,"https://www.winstar.com.tw/uploads/editor/files/WEO012864C-ZIF.pdf",16.51,20.32,-20.32),
 LDO:(LDO_PINS,LDO_FP,"https://www.ti.com/lit/ds/symlink/tps709.pdf",8.89,6.35,-7.62),
 XLAT:(XLAT_PINS,XLAT_FP,"https://www.ti.com/lit/ds/symlink/tca9406.pdf",11.43,10.16,-10.16),
}
V1="OLED_VDD1_3V0"; V2="OLED_VDD2_3V8"
LOGIC="CAN1_RX_M3"; PUMP="CAN1_TX_M3"; RESET="SPI2_CLK_M1"
PINS={str(i):None for i in range(1,31)}
PINS.update({str(i):n for i,n in {
    2:"OLED_C1N",3:"OLED_C1P",4:"OLED_C2P",5:"OLED_C2N",6:V2,8:"GND",9:V1,
    10:"GND",11:V1,12:"GND",13:"GND",14:"OLED_RESET_L",15:"GND",
    16:"GND",17:"GND",18:"OLED_SCL",19:"OLED_SDA",26:"OLED_IREF",27:"OLED_VCOMH",28:"OLED_VPP"
}.items()})
# Pins 1/30 are NC(GND) on drawing but NC in written table; manufacturer
# confirmation before release. D2-D7 may be open in SH1106 I2C mode.
PARTS=[
 ("J6",FPC,FPC_FP,"FH12-30S-0.5SH(55)","C506793",(849.63,665.48),(93,31,0),PINS),
 # Logic rail and pump rail independently switched from protected bench power.
 ("U7",LDO,LDO_FP,"TLV75530PDBVR","C507268",(1003.3,609.6),(80,23,0),
  {"1":"SYS_5V_PROTECTED","2":"GND","3":LOGIC,"4":None,"5":V1}),
 ("U8",LDO,LDO_FP,"TPS70938DBVR","C2877738",(1107.44,609.6),(90,23,0),
  {"1":"SYS_5V_PROTECTED","2":"GND","3":PUMP,"4":None,"5":V2}),
 # OE shares pump-enable; software first enables VDD1, waits for rails,
 # then enables VDD2 and bus. TCA9406 tolerates 5.5 V on OE.
 ("U9",XLAT,XLAT_FP,"TCA9406DCUR","C840107",(1038.86,687.07),(78,29,0),
  {"1":"I2C8_SDA_M1","2":"GND","3":V1,"4":"OLED_SDA","5":"OLED_SCL",
   "6":PUMP,"7":"GPIO_VREF","8":"I2C8_SCL_M1"}),
 ("Q2","Transistor_FET:AO3400A","Package_TO_SOT_SMD:SOT-23","AO3400A","C20917",
  (1122.68,687.07),(106,28,0),{"1":RESET,"2":"GND","3":"OLED_RESET_L"}),
]
# Defined MCU GPIO lows, always-off hardware before pinmux. Reset is active high
# from SoM through NMOS (OLED sees an active-low, 3.0 V open-drain reset).
for i,(value,code,n1,n2,x,y) in enumerate([
 ("330k 1%","C25778","OLED_IREF","GND",82,36),
 ("4.7k 1%","C25900",LOGIC,"GND",77,20),
 ("4.7k 1%","C25900",PUMP,"GND",87,20),
 ("4.7k 1%","C25900",RESET,"GND",105,24),
 ("10k 1%","C25744",V1,"OLED_RESET_L",105,32),
 ("10k 1%","C25744",V1,"OLED_SCL",75,33),
 ("10k 1%","C25744",V1,"OLED_SDA",78,33),
 ("10k 1%","C25744",V2,"GND",92,20),
]):
    PARTS.append((f"R{39+i}","Device:R",RES,value,code,(769.62+(i%6)*68.58, 741.68+ (i//6)*48.26),(x,y,0),{"1":n1,"2":n2}))
for i,(fp,value,code,n1,n2,x,y) in enumerate([
 (CAP,"220nF 16V X7R","C126524","OLED_C1N","OLED_C1P",85,27),
 (CAP,"220nF 16V X7R","C126524","OLED_C2P","OLED_C2N",88,27),
 (CAP80,"4.7uF 25V X7R","C162427",V1,"GND",82,23),
 (CAP80,"4.7uF 25V X7R","C162427",V2,"GND",93,23),
 (CAP80,"4.7uF 25V X7R","C162427","OLED_VCOMH","GND",101,26),
 (CAP80,"4.7uF 25V X7R","C162427","OLED_VPP","GND",101,23),
 (CAP80,"4.7uF 25V X7R","C162427","SYS_5V_PROTECTED","GND",77,23),
 (CAP80,"4.7uF 25V X7R","C162427","SYS_5V_PROTECTED","GND",87,23),
 (CAP,"100nF 16V","C126523",V1,"GND",75,28),
 (CAP,"100nF 16V","C126523","GPIO_VREF","GND",78,26),
]):
    PARTS.append((f"C{35+i}","Device:C",fp,value,code,(55.88+(i%10)*68.58,789.94),(x,y,0),{"1":n1,"2":n2}))

# Preliminary placement envelopes; actual route and shell/flex still require review.
PLACEMENT={'J6': (94.0, 28.5, 0), 'U7': (80.5, 23.0, 0), 'U8': (90.0, 23.0, 0), 'U9': (78.0, 29.0, 0), 'Q2': (106.0, 23.0, 0), 'C35': (85.0, 24.5, 0), 'C36': (86.5, 23.0, 0), 'C37': (82.0, 19.5, 0), 'C38': (94.5, 23.0, 0), 'C39': (101.0, 24.0, 0), 'C40': (101.0, 21.5, 0), 'C41': (76.0, 23.5, 0), 'C42': (87.0, 19.5, 0), 'C43': (74.0, 28.0, 0), 'C44': (78.0, 26.0, 0), 'R39': (98.0, 23.5, 0), 'R40': (77.0, 17.0, 0), 'R41': (86.5, 21.5, 0), 'R42': (106.0, 26.0, 0), 'R43': (106.0, 32.0, 0), 'R44': (75.0, 33.0, 0), 'R45': (78.0, 33.0, 0), 'R46': (92.0, 20.0, 0)}
PARTS=[(*part[:6],PLACEMENT[part[0]],part[7]) for part in PARTS]

SILK={'C35': (84.0, 23.0), 'C36': (84.0, 21.5), 'C37': (82.0, 17.5), 'C38': (94.5, 21.0), 'C39': (101.0, 25.35), 'C40': (101.0, 19.5), 'C41': (75.5, 25.5), 'C42': (87.0, 17.5), 'C43': (74.0, 29.5), 'C44': (80.5, 26.0), 'J6': (94.0, 34.25), 'Q1': (75.0, 17.25), 'Q2': (106.0, 20.25), 'R39': (98.0, 22.0), 'R40': (77.0, 15.5), 'R41': (90.25, 18.5), 'R42': (106.0, 27.5), 'R43': (106.0, 30.5), 'R44': (75.0, 31.5), 'R45': (78.0, 31.5), 'R46': (93.0, 18.5), 'U7': (79.25, 20.25), 'U8': (90.0, 20.25), 'U9': (80.25, 31.25)}
