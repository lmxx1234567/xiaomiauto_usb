"""CM4 module-presence enable, inaccessible service pads, and local UI.

All service pads remain behind the non-metallic service cover. They are
not user-facing controls, a hotplug connector or a source of power.
"""
from usb_data import RES,CAP
SW_FP="Carrier:Alps_SKRP"
LED_FP="Carrier:LiteOn_C193"
TP_FP="TestPoint:TestPoint_Pad_D1.5mm"

PARTS=[
    # Module schematic V1.20 sheet 23: C3.92 pulled to ground by fitted R19 0R.
    # Sense only, not a power or hot-plug contact. Q1 gates the U3 UVLO divider;
    # U3 off if module absent, with its independent OVLO unchanged.
    ("Q1","Transistor_FET:AO3401A","Package_TO_SOT_SMD:SOT-23","AO3401A","C15127",(939.8,544.83),(76,20,0),
     {"1":"SOM_PRESENT_GATE","2":"SYS_5V_PROTECTED","3":"SOM_UV_SENSE_SUPPLY"}),
    ("R32","Device:R",RES,"100k 1%","C25741",(1033.78,544.83),(72,19,0),{"1":"SYS_5V_PROTECTED","2":"SOM_PRESENT_GATE"}),
    ("R33","Device:R",RES,"1k 1%","C11702",(1117.6,544.83),(72,22,180),{"1":"SOM_PRESENT_GATE","2":"CM4_PWR_TEST"}),
    # GPIO1_C1 (VCCIO3 from GPIO_VREF) is software wake/status request,
    # not a PMIC power cut or boot strap. All contacts protected inside shell.
    ("SW1","Switch:SW_Push",SW_FP,"SKRPANE010","C470426",(172.72,650.24),(104,54,0),{"1":"UI_BUTTON_SWITCH","2":"GND"}),
    ("R34","Device:R",RES,"10k 1%","C25744",(55.88,650.24),(99,51,0),{"1":"GPIO_VREF","2":"GPIO1_C1"}),
    ("R35","Device:R",RES,"1k 1%","C11702",(109.22,650.24),(99,54,0),{"1":"GPIO1_C1","2":"UI_BUTTON_SWITCH"}),
    ("C34","Device:C",CAP,"100nF 16V","C126523",(238.76,650.24),(99,57,0),{"1":"GPIO1_C1","2":"GND"}),
    ("D6","Device:D_TVS","Diode_SMD:D_SOD-323","PESD5V0S1BA,115","C19224",(307.34,650.24),(104,49,0),{"1":"UI_BUTTON_SWITCH","2":"GND"}),
]
# Active-high sources follow the Radxa IO board LED polarity for power/activity.
# A third VCCIO3 GPIO, not SPI mode, controls the synchronization indicator.
for i,(net,value,code,x) in enumerate([
    ("NPWR_LED","LTST-C193KGKT-5A","C125102",80),
    ("PI_NLED_ACTIVITY","LTST-C193KRKT-5A","C157741",86),
    ("SPI2_MOSI_M1","LTST-C193KGKT-5A","C125102",92),
]):
    name=("POWER","RECORD","SYNC")[i]
    PARTS.extend([
        (f"R{36+i}","Device:R",RES,"1k 1%","C11702",(398.78+i*111.76,650.24),(x,51,0),{"1":net,"2":f"LED_{name}_A"}),
        (f"D{7+i}","Device:LED",LED_FP,value,code,(449.58+i*111.76,650.24),(x,54,0),{"1":"GND","2":f"LED_{name}_A"}),
    ])
# 3.3 V TTL UART ONLY, powered module, no supply pad. R12/R13 on module
# already isolate TX/RX by 100R; service fixture must not drive an unpowered SoM.
# MASKROM and RECOVERY connect directly to the board's original active-low
# strap/button nodes. RESET is observation-only pending PMIC verification.
for i,(label,net) in enumerate([
    ("SERVICE_GND","GND"),
    ("UART0_TX_3V3","UART0_TX_M0_DEBUG"),
    ("UART0_RX_3V3","UART0_RX_M0_DEBUG"),
    ("MASKROM","MASKROM"),
    ("RECOVERY_1V8","SARADC_VIN1_KEY/RECOVERY"),
    ("PWRON_SERVICE","PWRON_L"),
    ("RESET_MON_1V8","RESET_L"),
]):
    PARTS.append((f"TP{3+i}","Connector:TestPoint",TP_FP,label,"N/A",(55.88+i*109.22,741.68),((44,35,39,20,27,16,31)[i],1.5,0),{"1":net}))
BARE={f"TP{i}" for i in range(3,10)}
BOTTOM=BARE.copy()
