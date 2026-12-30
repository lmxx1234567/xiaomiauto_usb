"""Verify initial schematic-to-PCB contact assignment, not manufacturing validity."""
import csv, pathlib, os, subprocess, tempfile, xml.etree.ElementTree as ET
import pcbnew
from usb_data import PARTS
root=pathlib.Path(__file__).resolve().parent
rows=list(csv.DictReader((root/'cm4-contacts.csv').open()))
assert len(rows)==300 and len({(r['connector'],r['physical_pin']) for r in rows})==300
with tempfile.TemporaryDirectory() as tmp:
    file=pathlib.Path(tmp)/'net.xml'
    subprocess.run(['kicad-cli','sch','export','netlist','--format','kicadxml',str(root/'carrier.kicad_sch'),'-o',str(file)],check=True)
    nets={}
    for net in ET.parse(file).getroot().find('nets').findall('net'):
        for n in net.findall('node'):
            nets[n.get('ref'),n.get('pin')]=net.get('name')
    board=pcbnew.LoadBoard(str(root/'carrier.kicad_pcb'))
    assert board.GetCopperLayerCount()==4
    assigned=0
    for r in rows:
        ref='J'+r['connector'];pin=r['physical_pin']
        pad=board.FindFootprintByReference(ref).FindPadByNumber(pin)
        assert pad is not None
        if r['allocation_candidate']=='review_unused':
            assert not pad.GetNetname() and nets[ref,pin].startswith('unconnected-')
        else:
            assert pad.GetNetname()==nets[ref,pin]=='/'+r['reference_net']
            assigned+=1
    for ref,expected in {"R1":("VCC_3V3_S0","GPIO_VREF"),"R2":("SARADC_VIN5_BOM_ID","GND")}.items():
        for pin,net in enumerate(expected,1):
            pad=board.FindFootprintByReference(ref).FindPadByNumber(str(pin))
            assert pad.GetNetname()==nets[ref,str(pin)]=="/"+net
    print("Strap endpoint parity: 2 components, 4 pads.")
    for ref,_,_,_,_,_,_,pins in PARTS:
        f=board.FindFootprintByReference(ref)
        assert {p.GetNumber() for p in f.Pads() if p.GetNumber()}==set(pins)
        for p in f.Pads():
            num=p.GetNumber()
            if not num:
                assert not p.IsOnLayer(pcbnew.F_Cu) and not p.IsOnLayer(pcbnew.B_Cu)
                continue
            net=pins[num]
            actual=nets[ref,num]
            if net is None:
                assert actual.startswith("unconnected-") and not p.GetNetname(),(ref,num,actual)
            else:
                assert actual==p.GetNetname()=="/"+net,(ref,num,actual)
    print(f"USB data block parity: {len(PARTS)} components, {sum(len(p[-1]) for p in PARTS)} logical pins.")
    print(f"Interface contact parity: 300 physical pads, {assigned} candidate net assignments; {300-assigned} unresolved. NOT a fabrication check.")
    # Independent datasheet/reference check for USB2, including polarity
    # and winding continuity through the physical contact number pairs.
    # Do not infer the paths from the generator's PARTS table.
    for ref,pin,net in [
        ("J2","3","USB2_OTG0_DM"),("J2","5","USB2_OTG0_DP"),
        ("L1","1","USB2_PORT_DP"),("L1","4","USB2_OTG0_DP"),
        ("L1","2","USB2_PORT_DM"),("L1","3","USB2_OTG0_DM"),
        ("D3","1","USB2_PORT_DP"),("D3","2","USB2_PORT_DM"),
        ("D3","4","USB_CC1"),("D3","5","USB_CC2"),
        ("D3","3","GND"),("D3","8","GND"),
    ]:
        assert nets[ref,pin]=="/"+net,(ref,pin)
    coil=board.FindFootprintByReference("L1")
    assert coil.GetOrientationDegrees()==0
    for pin,(x,y) in {"1":(-.925,-.4),"2":(-.925,.4),"3":(.925,.4),"4":(.925,-.4)}.items():
        pad=coil.FindPadByNumber(pin)
        assert pad.GetPosition()-coil.GetPosition()==pcbnew.VECTOR2I(pcbnew.FromMM(x),pcbnew.FromMM(y))
        assert pad.GetSize()==pcbnew.VECTOR2I(pcbnew.FromMM(.75),pcbnew.FromMM(.4))
    print("USB2 independent: winding paths, module contacts, ESD channels and manufacturer land geometry matched.")
