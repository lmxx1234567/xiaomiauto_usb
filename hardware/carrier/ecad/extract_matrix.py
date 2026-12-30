"""Extract factual reference connectivity from the two imported vendor CAD exports.

Reference files stay outside the product repository. This is an input audit,
not a complete module pin-direction or no-connect decision.
"""
import csv, hashlib, sys
from pathlib import Path
import pcbnew

reference=sys.argv[1:3]
out=Path(sys.argv[3])
def load(path):
    board=pcbnew.LoadBoard(path)
    matrix={}
    for ref,offset,connector in [('U33',0,1),('U33',100,2),('J3',0,3)]:
        fp=board.FindFootprintByReference(ref)
        pads={int(p.GetNumber()):p for p in fp.Pads()}
        for physical_pin in range(1,101):
            p=pads[offset+physical_pin]
            matrix[connector,physical_pin]=(ref,offset+physical_pin,p.GetNetname())
    return matrix,board.GetCopperLayerCount()
a,layers=load(reference[0])
b,other_layers=load(reference[1])
assert a==b and len(a)==300 and layers==other_layers==4
use={
    1:{77:'input_5v',79:'input_5v',81:'input_5v',83:'input_5v',85:'input_5v',87:'input_5v',78:'gpio_reference',84:'module_3v3',86:'module_3v3',88:'module_1v8',90:'module_1v8',35:'cc_i2c',36:'cc_i2c',46:'usb_fault_gpio',56:'oled_i2c',58:'oled_i2c',51:'uart_debug',55:'uart_debug',92:'reset',93:'maskrom',99:'power_button',100:'reset_review',89:'recovery_review',20:'eeprom_protect_review',24:'ui_gpio_review',28:'ui_gpio_review',30:'ui_gpio_review',31:'ui_gpio_review',34:'ui_gpio_review',91:'radio_disable_review',95:'power_led_review'},
    2:{1:'usb_id_review',2:'pcie_clkreq',3:'usb2_dm',5:'usb2_dp',9:'pcie_perst',10:'pcie_refclk',12:'pcie_refclk',16:'pcie_rx',18:'pcie_rx',22:'pcie_tx',24:'pcie_tx'},
    3:{10:'usb3_rx1',12:'usb3_rx1',16:'usb3_tx1',18:'usb3_tx1',22:'usb3_rx2',24:'usb3_rx2',28:'usb3_tx2',30:'usb3_tx2',11:'usb_source_enable_review',35:'cc_interrupt',37:'pcie_wake',53:'bom_id_strap_review',69:'module_1v2_review',73:'module_1v8_s3_review',76:'pcie_power_enable',84:'fan_pwm',92:'power_test_strap_review',98:'vbus_detect_review'}
}
rows=[]
for (connector,pin),(ref,source_pin,net) in sorted(a.items()):
    allocation='ground' if net=='GND' else use.get(connector,{}).get(pin,'review_unused')
    rows.append((connector,pin,ref,source_pin,net,allocation,'pending_module_v1.20_check'))
with out.open('w',newline='') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['connector','physical_pin','reference_designator','reference_pad','reference_net','allocation_candidate','review_status'])
    writer.writerows(rows)
from collections import Counter
print('Reference entries:', len(rows),'imports agree; layer count',layers)
print('Allocation',dict(Counter(r[5] for r in rows)))
print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
