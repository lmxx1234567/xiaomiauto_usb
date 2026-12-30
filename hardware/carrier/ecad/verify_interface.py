"""Verify initial schematic-to-PCB contact assignment, not manufacturing validity."""
import csv, pathlib, os, subprocess, tempfile, xml.etree.ElementTree as ET
import pcbnew
from usb_data import PARTS as USB_PARTS
from nvme_data import PARTS as NVME_PARTS, BOTTOM
PARTS=USB_PARTS+NVME_PARTS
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
            assert pad.GetNetname().replace("{slash}","/")==nets[ref,pin] and nets[ref,pin].startswith('unconnected-')
        else:
            assert pad.GetNetname().replace("{slash}","/")==nets[ref,pin]=='/'+r['reference_net']
            assigned+=1
    for ref,expected in {"R1":("VCC_3V3_S0","GPIO_VREF"),"R2":("SARADC_VIN5_BOM_ID","GND")}.items():
        for pin,net in enumerate(expected,1):
            pad=board.FindFootprintByReference(ref).FindPadByNumber(str(pin))
            assert pad.GetNetname()==nets[ref,str(pin)]=="/"+net
    print("Strap endpoint parity: 2 components, 4 pads.")
    for ref,_,_,_,_,_,_,pins in PARTS:
        f=board.FindFootprintByReference(ref)
        mechanical={"MP1","MP2"} if ref=="J5" else set()
        assert {p.GetNumber() for p in f.Pads() if p.GetNumber()}==set(pins)|mechanical
        for p in f.Pads():
            num=p.GetNumber()
            if not num:
                assert p.GetAttribute()==pcbnew.PAD_ATTRIB_NPTH or (not p.IsOnLayer(pcbnew.F_Cu) and not p.IsOnLayer(pcbnew.B_Cu))
                continue
            if num in mechanical:
                assert not p.GetNetname()
                continue
            net=pins[num]
            actual=nets[ref,num]
            if net is None:
                assert actual.startswith("unconnected-") and p.GetNetname().replace("{slash}","/")==actual,(ref,num,actual)
            else:
                assert actual==p.GetNetname()=="/"+net,(ref,num,actual)
    print(f"USB and NVMe block parity: {len(PARTS)} components, {sum(len(p[-1]) for p in PARTS)} logical pins.")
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
    # PCIe lane 0 and reference socket pin map reviewed against original
    # Radxa carrier sheet 19 and imported PADS J30 endpoints.
    for ref,pin,net in [
        ("J2","2","PCIE0_CLKREQN_M0"),("J2","9","PCIE0_PERSTN"),
        ("J2","10","PCIE0_SOC_REFCLKP"),("J2","12","PCIE0_SOC_REFCLKN"),
        ("J2","16","PCIE0_SOC_RXP"),("J2","18","PCIE0_SOC_RXN"),
        ("J2","22","PCIE0_SOC_TXP"),("J2","24","PCIE0_SOC_TXN"),
        ("J3","37","PCIE0_WAKEN_M0"),("J3","76","PCIE0_PWREN_H"),
        ("J5","41","PCIE0_RX_N_SOCKET"),("J5","43","PCIE0_RX_P_SOCKET"),
        ("J5","47","PCIE0_TX_N_SOCKET"),("J5","49","PCIE0_TX_P_SOCKET"),
        ("J5","50","SSD_PERST_L"),("J5","52","SSD_CLKREQ_L"),
        ("J5","54","SSD_WAKE_L"),("J5","53","PCIE0_SOC_REFCLKN"),
        ("J5","55","PCIE0_SOC_REFCLKP"),
        ("C9","1","PCIE0_SOC_TXP"),("C9","2","PCIE0_TX_P_SOCKET"),
        ("C10","1","PCIE0_SOC_TXN"),("C10","2","PCIE0_TX_N_SOCKET"),
        ("R8","1","PCIE0_SOC_RXP"),("R8","2","PCIE0_RX_P_SOCKET"),
        ("R9","1","PCIE0_SOC_RXN"),("R9","2","PCIE0_RX_N_SOCKET"),
        ("R10","1","PCIE0_PERSTN"),("R10","2","SSD_PERST_L"),
        ("R11","1","PCIE0_CLKREQN_M0"),("R11","2","SSD_CLKREQ_L"),
        ("R12","1","PCIE0_WAKEN_M0"),("R12","2","SSD_WAKE_L"),
    ]:
        assert nets[ref,pin]=="/"+net,(ref,pin)
    socket=board.FindFootprintByReference("J5")
    assert socket.GetLayer()==pcbnew.B_Cu
    assert socket.GetOrientationDegrees()==90
    physical={str(i) for i in range(1,76) if not 59<=i<=66}
    assert {p.GetNumber() for p in socket.Pads()}==physical|{"","MP1","MP2"}
    for pin in (2,4,12,14,16,18,70,72,74):
        assert nets["J5",str(pin)]=="/3V3_PCIE"
    for pin in (1,3,9,15,21,27,33,39,45,51,57,71,73,75):
        assert nets["J5",str(pin)]=="/GND"
    # Manufacturer land drawing with bottom-side placement facing left.
    for pin,x,y in [(1,-9.25,-3.775),(57,4.75,-3.775),(67,7.25,-3.775),(75,9.25,-3.775),
                    (2,-9,3.775),(58,5,3.775),(68,7.5,3.775),(74,9,3.775)]:
        pad=socket.FindPadByNumber(str(pin))
        assert pad.GetPosition()-socket.GetPosition()==pcbnew.VECTOR2I(pcbnew.FromMM(-y),pcbnew.FromMM(-x))
        assert pad.GetSize()==pcbnew.VECTOR2I(pcbnew.FromMM(.3),pcbnew.FromMM(1.55))
        assert pad.IsOnLayer(pcbnew.B_Cu)
    holes=sorted((p.GetDrillSize().x,p.GetPosition().x-socket.GetPosition().x,p.GetPosition().y-socket.GetPosition().y)
                 for p in socket.Pads() if not p.GetNumber())
    assert holes==[(pcbnew.FromMM(1.10),pcbnew.FromMM(-1.5),pcbnew.FromMM(10)),
                   (pcbnew.FromMM(1.60),pcbnew.FromMM(-1.5),pcbnew.FromMM(-10))]
    assert all(board.FindFootprintByReference(r).GetLayer()==pcbnew.B_Cu for r in BOTTOM)
    print("NVMe independent: PCIe0 lane/controls, 9 power, 14 grounds, 67 contacts, exact land endpoints and NPTH geometry matched.")
