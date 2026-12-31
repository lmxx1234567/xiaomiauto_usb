"""PCIe0 ×1 storage path from the verified reference; power source pending."""
from usb_data import CAP, RES, pin_positions

M2 = "Connector:Bus_M.2_Socket_M"
M2_FP = "Carrier:LOTES_APCI0079-P"
GROUND = (1,3,9,15,21,27,33,39,45,51,57,71,73,75)
POWER = (2,4,12,14,16,18,70,72,74)
SIGNAL = {
    41:"PCIE0_RX_N_SOCKET",43:"PCIE0_RX_P_SOCKET",47:"PCIE0_TX_N_SOCKET",49:"PCIE0_TX_P_SOCKET",
    50:"SSD_PERST_L",52:"SSD_CLKREQ_L",54:"SSD_WAKE_L",
    53:"PCIE0_SOC_REFCLKN",55:"PCIE0_SOC_REFCLKP",
}
# Exact physical contacts; missing 59–66 are M-key, not circuit pins.
# Unused lanes and ancillary pins remain open as on the reference.
M2_PINS = dict.fromkeys(pin_positions(M2)) | {str(i):"GND" for i in GROUND} | {str(i):"3V3_PCIE" for i in POWER} | {str(i):n for i,n in SIGNAL.items()}
assert len(M2_PINS)==67
PARTS = [
    ("J5",M2,M2_FP,"APCI0079-P002A","C841651",(690.88,120.65),(93,26,90),M2_PINS),
    ("C9","Device:C",CAP,"100nF 16V","C126523",(631.19,220.98),(37.14,47,-90),{"1":"PCIE0_SOC_TXP","2":"PCIE0_TX_P_SOCKET"}),
    ("C10","Device:C",CAP,"100nF 16V","C126523",(711.2,220.98),(36.04,47,-90),{"1":"PCIE0_SOC_TXN","2":"PCIE0_TX_N_SOCKET"}),
    *[(f"R{i+8}","Device:R",RES,"0R","C17168",(631.19+71.12*(i%3),271.78+50.8*(i//3)),((38.84,49.5,-90) if i==0 else (37.74,49.5,-90) if i==1 else (43+3*(i%3),46+4*(i//3),0)),{"1":a,"2":b})
      for i,(a,b) in enumerate([
        ("PCIE0_SOC_RXP","PCIE0_RX_P_SOCKET"),("PCIE0_SOC_RXN","PCIE0_RX_N_SOCKET"),
        ("PCIE0_PERSTN","SSD_PERST_L"),("PCIE0_CLKREQN_M0","SSD_CLKREQ_L"),("PCIE0_WAKEN_M0","SSD_WAKE_L")])],
    ("C11","Device:C","Capacitor_SMD:C_1206_3216Metric","22uF 10V X7R","C126598",(631.19,373.38),(101.5,18,0),{"1":"3V3_PCIE","2":"GND"}),
    ("C12","Device:C","Capacitor_SMD:C_1206_3216Metric","22uF 10V X7R","C126598",(711.2,373.38),(101.5,24,0),{"1":"3V3_PCIE","2":"GND"}),
    ("C13","Device:C",CAP,"100nF 16V","C126523",(791.21,373.38),(101.5,30,0),{"1":"3V3_PCIE","2":"GND"}),
]
BOTTOM = {"J5","C11","C12","C13"}
