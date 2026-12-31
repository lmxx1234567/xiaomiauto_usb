"""Verify initial schematic-to-PCB contact assignment, not manufacturing validity."""
import csv, pathlib, os, subprocess, tempfile, xml.etree.ElementTree as ET
import pcbnew
from usb_data import PARTS as USB_PARTS
from nvme_data import PARTS as NVME_PARTS, BOTTOM
from power_data import PARTS as POWER_PARTS, BARE
from vbus_data import PARTS as VBUS_PARTS
from controls_data import PARTS as CONTROLS_PARTS, BARE as CONTROL_BARE, BOTTOM as CONTROL_BOTTOM
from oled_data import PARTS as OLED_PARTS
PARTS=USB_PARTS+NVME_PARTS+POWER_PARTS+VBUS_PARTS+CONTROLS_PARTS+OLED_PARTS
BARE=BARE|CONTROL_BARE
BOTTOM=BOTTOM|CONTROL_BOTTOM|{"D2"}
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
    from nc_dispositions import check as check_nc
    nc=check_nc(rows)
    assigned=0
    for r in rows:
        ref='J'+r['connector'];pin=r['physical_pin']
        pad=board.FindFootprintByReference(ref).FindPadByNumber(pin)
        assert pad is not None
        if r['allocation_candidate'] in ('review_unused','nc_external'):
            assert pad.GetNetname().replace("{slash}","/")==nets[ref,pin] and nets[ref,pin].startswith('unconnected-')
            if r['allocation_candidate']=='nc_external':
                assert not any(t.GetNetCode()==pad.GetNetCode() for t in board.GetTracks()),(ref,pin)
                assert [node for node,name in nets.items() if name==nets[ref,pin]]==[(ref,pin)],(ref,pin)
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
        mechanical={"MP1","MP2"} if ref=="J5" else {"MP"} if ref=="J6" else set()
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
                assert actual==p.GetNetname().replace("{slash}","/")=="/"+net,(ref,num,actual)
    print(f"USB, NVMe and power block parity: {len(PARTS)} components, {sum(len(p[-1]) for p in PARTS)} logical pins.")
    print(f"Interface contact parity: 300 physical pads, {assigned} candidate net assignments; {nc} intentionally unconnected, {300-assigned-nc} unresolved. NOT a fabrication check.")
    # Independent datasheet/reference check for USB2, including polarity
    # and winding continuity through the physical contact number pairs.
    # Do not infer the paths from the generator's PARTS table.
    for ref,pin,net in [
        ("J2","3","USB2_OTG0_DM"),("J2","5","USB2_OTG0_DP"),
        ("L1","1","USB2_DP_PROTECTED"),("L1","4","USB2_OTG0_DP"),
        ("L1","2","USB2_DM_PROTECTED"),("L1","3","USB2_OTG0_DM"),
        ("U10","1","USB2_PORT_DP"),("U10","2","USB2_PORT_DM"),
        ("U10","4","USB_CC1"),("U10","5","USB_CC2"),
        ("U10","12","USB_CC1_PROTECTED"),("U10","11","USB_CC2_PROTECTED"),
        ("U10","15","USB2_DP_PROTECTED"),("U10","14","USB2_DM_PROTECTED"),
        ("U1","10","USB_CC1_PROTECTED"),("U1","11","USB_CC1_PROTECTED"),
        ("U1","1","USB_CC2_PROTECTED"),("U1","14","USB_CC2_PROTECTED"),
        ("U10","3","USB_PROTECT_VBIAS"),("C45","1","USB_PROTECT_VBIAS"),
        ("U10","9","USB_PROTECT_FAULT_L"),("R48","2","SPI2_MISO_M1"),
        ("J1","46","SPI2_MISO_M1"),
        *(("U10",n,"GND") for n in ("6","7","8","13","16","17","18","19","20","21")),
    ]:
        assert nets[ref,pin]=="/"+net,(ref,pin)
    # Every exposed low-speed net terminates solely at the series protector.
    endpoints={
        "USB_CC1":{("J4","A5"),("U10","4")},
        "USB_CC2":{("J4","B5"),("U10","5")},
        "USB2_PORT_DP":{("J4","A6"),("J4","B6"),("U10","1")},
        "USB2_PORT_DM":{("J4","A7"),("J4","B7"),("U10","2")},
        "USB_CC1_PROTECTED":{("U10","12"),("U1","10"),("U1","11"),("C5","1")},
        "USB_CC2_PROTECTED":{("U10","11"),("U1","1"),("U1","14"),("C6","1")},
        "USB2_DP_PROTECTED":{("U10","15"),("L1","1")},
        "USB2_DM_PROTECTED":{("U10","14"),("L1","2")},
        "USB_PROTECT_VBIAS":{("U10","3"),("C45","1")},
        "USB_PROTECT_FAULT_L":{("U10","9"),("R47","2"),("R48","1")},
        "SPI2_MISO_M1":{("J1","46"),("R48","2")},
    }
    for net,expected in endpoints.items():
        assert {node for node,actual in nets.items() if actual=="/"+net}==expected,net
    protector=board.FindFootprintByReference("U10")
    assert protector.GetOrientationDegrees()==0
    mm=pcbnew.FromMM
    for i in range(1,21):
        group,offset=divmod(i-1,5)
        x,y=[(-1.4,-.8+offset*.4),(-.8+offset*.4,1.4),(1.4,.8-offset*.4),(.8-offset*.4,-1.4)][group]
        pad=protector.FindPadByNumber(str(i))
        assert pad.GetPosition()-protector.GetPosition()==pcbnew.VECTOR2I(mm(x),mm(y)),i
        sx,sy=(.6,.2) if group%2==0 else (.2,.6)
        assert pad.GetSize()==pcbnew.VECTOR2I(mm(sx),mm(sy)),i
    assert protector.FindPadByNumber("21").GetSize()==pcbnew.VECTOR2I(mm(1.7),mm(1.7))
    paste=[p for p in protector.Pads() if not p.GetNumber()]
    assert len(paste)==4 and {tuple(p.GetPosition()-protector.GetPosition()) for p in paste}=={(mm(x),mm(y)) for x in (-.47,.47) for y in (-.47,.47)}
    assert all(p.GetSize()==pcbnew.VECTOR2I(mm(.75),mm(.75)) and not p.IsOnLayer(pcbnew.F_Cu) for p in paste)
    coil=board.FindFootprintByReference("L1")
    assert coil.GetOrientationDegrees()==0
    for pin,(x,y) in {"1":(-.925,-.4),"2":(-.925,.4),"3":(.925,.4),"4":(.925,-.4)}.items():
        pad=coil.FindPadByNumber(pin)
        assert pad.GetPosition()-coil.GetPosition()==pcbnew.VECTOR2I(pcbnew.FromMM(x),pcbnew.FromMM(y))
        assert pad.GetSize()==pcbnew.VECTOR2I(pcbnew.FromMM(.75),pcbnew.FromMM(.4))
    print("USB2 independent: winding paths, module contacts, series OVP channels and manufacturer land geometry matched.")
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
    # Independent source and rail isolation checks. USB VBUS has no
    # power connection in this independent-supply EVT variant.
    for ref,pin,net in [
        ("TP1","1","EVT_5V_RAW"),("TP2","1","GND"),
        ("U2","5","EVT_5V_RAW"),("U2","6","SYS_5V_PROTECTED"),
        ("U3","5","SYS_5V_PROTECTED"),("U3","6","+5V_INPUT"),
        ("U2","1","IN_UV"),("U2","2","IN_OV"),("U2","9","IN_ILM"),("U2","7","IN_DVDT"),
        ("U3","1","SOM_UV"),("U3","2","SOM_OV"),("U3","9","SOM_ILM"),("U3","7","SOM_DVDT"),
        ("R13","1","EVT_5V_RAW"),("R13","2","IN_UV"),("R14","1","IN_UV"),("R14","2","GND"),
        ("R24","1","EVT_5V_RAW"),("R24","2","IN_OV"),("R15","1","IN_OV"),("R15","2","GND"),
        ("R17","1","SOM_UV_SENSE_SUPPLY"),("R17","2","SOM_UV"),("R18","1","SOM_UV"),("R18","2","GND"),
        ("R25","1","SYS_5V_PROTECTED"),("R25","2","SOM_OV"),("R19","1","SOM_OV"),("R19","2","GND"),
        ("D4","1","SYS_5V_PROTECTED"),("D4","2","GND"),
        ("D5","1","+5V_INPUT"),("D5","2","GND"),
        ("U4","1","SYS_5V_PROTECTED"),("U4","2","SSD_BUCK_SW"),("U4","3","GND"),
        ("U4","5","PCIE0_PWREN_H"),("U4","6","SSD_BUCK_FB"),
        ("L2","1","SSD_BUCK_SW"),("L2","2","3V3_PCIE"),
        ("R22","1","3V3_PCIE"),("R22","2","SSD_BUCK_FB"),
        ("R23","1","SSD_BUCK_FB"),("R23","2","GND"),
        ("C25","1","3V3_PCIE"),("C25","2","SSD_BUCK_FB"),
        ("R21","1","PCIE0_PWREN_H"),("R21","2","GND"),
    ]:
        assert nets[ref,pin]=="/"+net,(ref,pin)
    for pin in (77,79,81,83,85,87):
        assert nets["J1",str(pin)]=="/+5V_INPUT"
    assert {k for k,n in nets.items() if n=="/USB_VBUS_IN"}=={("J4",p) for p in ("A4","A9","B4","B9")}|{("U5",p) for p in ("B3","C2","C3")}|{("C28","1")}
    # Exact TI YZ0012 pinout and sense-only boundary. VBUS cannot directly
    # reach any appliance rail, VCONN pin, or CM4 contact.
    expected={
        "/USB_VBUS_OVP_OUT":{("U5","A2"),("U5","A3"),("U5","B2"),("C29","1"),("R31","1")},
        "/USB_VBUS_LDO_UNUSED":{("U5","B1"),("C30","1")},
        "/USB_VBUS_SENSE_PROTECTED":{("R31","2"),("U1","2"),("R26","1"),("R27","1"),("R29","1")},
        "/USB_VBUS_UV_SENSE":{("R27","2"),("R28","1"),("C32","1"),("U6","3")},
        "/USB_VBUS_OV_SENSE":{("R29","2"),("R30","1"),("C33","1"),("U6","4")},
        "/USB2_OTG0_VBUSDET":{("U6","1"),("U6","6"),("J3","98")},
        "/VCONN_NO_SOURCE_REVIEW":{("U1","12"),("U1","13")},
    }
    for name,endpoints in expected.items():
        assert {k for k,n in nets.items() if n==name}==endpoints,name
    for pin in ("A1","A4","B4","C1","C4"):
        assert nets["U5",pin]=="/GND"
    assert nets["U6","5"]=="/VCC_3V3_S0" and nets["U6","2"]=="/GND"
    for ref in ("C28","C29","C30","C31","C32","C33","R26","R28","R30"):
        assert nets[ref,"2"]=="/GND"
    mm=pcbnew.FromMM
    f=board.FindFootprintByReference("U5")
    for y,row in zip((-.4,0,.4),"ABC"):
        for i,x in enumerate((-.6,-.2,.2,.6),1):
            pad=f.FindPadByNumber(f"{row}{i}")
            assert pad.GetPosition()-f.GetPosition()==pcbnew.VECTOR2I(mm(x),mm(y))
            assert pad.GetSize()==pcbnew.VECTOR2I(mm(.225),mm(.225))
    paste=[p for p in f.Pads() if not p.GetNumber()]
    assert len(paste)==12 and all(p.GetSize()==pcbnew.VECTOR2I(mm(.25),mm(.25)) for p in paste)
    assert all(p.IsOnLayer(pcbnew.F_Paste) and not p.IsOnLayer(pcbnew.F_Cu) for p in paste)
    paths={frozenset((tuple(t.GetStart()),tuple(t.GetEnd()))) for t in board.GetTracks()
           if not isinstance(t,pcbnew.PCB_VIA) and t.GetLayer()==pcbnew.F_Cu and t.GetWidth()==mm(.2)}
    for a,b in (("A2","A3"),("A2","B2"),("B3","C3"),("C3","C2"),("A4","B4"),("B4","C4")):
        p1,p2=f.FindPadByNumber(a),f.FindPadByNumber(b)
        assert frozenset((tuple(p1.GetPosition()),tuple(p2.GetPosition()))) in paths
    f=board.FindFootprintByReference("U6")
    for i in range(1,7):
        x=-1.35 if i<=3 else 1.35
        y=(i-2)*.95 if i<=3 else (5-i)*.95
        p=f.FindPadByNumber(str(i))
        assert p.GetPosition()-f.GetPosition()==pcbnew.VECTOR2I(mm(x),mm(y))
        assert p.GetSize()==pcbnew.VECTOR2I(mm(1.1),mm(.6))
    print("USB VBUS sense-only: exact isolation, open-drain window, manufacturer land and stencil checked.")
    for ref in ("U2","U3"):
        f=board.FindFootprintByReference(ref)
        for pin,x in [("5",-.25),("6",.25)]:
            p=f.FindPadByNumber(pin)
            assert p.GetSize()==pcbnew.VECTOR2I(pcbnew.FromMM(.3),pcbnew.FromMM(2.4))
            assert p.GetPosition()-f.GetPosition()==pcbnew.VECTOR2I(pcbnew.FromMM(x),0)
        assert sum(not p.GetNumber() for p in f.Pads())==16
        assert sum(p.GetNumber() in {"1","4","7","10"} for p in f.Pads())==8
    for ref in BARE:
        f=board.FindFootprintByReference(ref)
        assert f.GetAttributes()&pcbnew.FP_EXCLUDE_FROM_BOM
        assert f.GetAttributes()&pcbnew.FP_EXCLUDE_FROM_POS_FILES
    # Independently verify module presence circuitry and exact contacts of
    # internal service pads and GPIO-controlled UI, including passive-only
    # service and absence of any permanent boot-strap grounding.
    exact={
        "/CM4_PWR_TEST":{("J3","92"),("R33","2")},
        "/SOM_PRESENT_GATE":{("Q1","1"),("R32","2"),("R33","1")},
        "/SOM_UV_SENSE_SUPPLY":{("Q1","3"),("R17","1")},
        "/GPIO1_C1":{("J1","30"),("R34","2"),("R35","1"),("C34","1")},
        "/UI_BUTTON_SWITCH":{("R35","2"),("SW1","1"),("D6","1")},
        "/NPWR_LED":{("J1","95"),("R36","1")},
        "/PI_NLED_ACTIVITY":{("J1","21"),("R37","1")},
        "/SPI2_MOSI_M1":{("J1","28"),("R38","1")},
        "/UART0_TX_M0_DEBUG":{("J1","55"),("TP4","1")},
        "/UART0_RX_M0_DEBUG":{("J1","51"),("TP5","1")},
        "/MASKROM":{("J1","93"),("TP6","1")},
        "/SARADC_VIN1_KEY/RECOVERY":{("J1","89"),("TP7","1")},
        "/PWRON_L":{("J1","99"),("TP8","1")},
        "/RESET_L":{("J1","92"),("TP9","1")},
    }
    for name,endpoints in exact.items():
        assert {k for k,n in nets.items() if n==name}==endpoints,name
    assert nets["Q1","2"]==nets["R32","1"]=="/SYS_5V_PROTECTED"
    assert nets["R34","1"]=="/GPIO_VREF"
    assert all(nets[k]=="/GND" for k in (("SW1","2"),("D6","2"),("C34","2"),("TP3","1")))
    f=board.FindFootprintByReference("SW1")
    for i,y in (("1",-1.075),("2",1.075)):
        pads=[p for p in f.Pads() if p.GetNumber()==i]
        assert len(pads)==2
        assert {tuple(p.GetPosition()-f.GetPosition()) for p in pads}=={(mm(-2.075),mm(y)),(mm(2.075),mm(y))}
        assert all(p.GetSize()==pcbnew.VECTOR2I(mm(1.05),mm(.65)) for p in pads)
    for i,label in enumerate(("POWER","RECORD","SYNC")):
        ref=f"D{7+i}"
        f=board.FindFootprintByReference(ref)
        assert nets[ref,"1"]=="/GND" and nets[ref,"2"]==nets[f"R{36+i}","2"]==f"/LED_{label}_A"
        for n,x in (("1",-.75),("2",.75)):
            p=f.FindPadByNumber(n)
            assert p.GetPosition()-f.GetPosition()==pcbnew.VECTOR2I(mm(x),0)
            assert p.GetSize()==pcbnew.VECTOR2I(mm(.8),mm(.8))
    for ref in CONTROL_BARE:
        f=board.FindFootprintByReference(ref)
        p=f.FindPadByNumber("1")
        assert p.IsOnLayer(pcbnew.B_Cu) and not p.IsOnLayer(pcbnew.F_Cu)
        assert not p.IsOnLayer(pcbnew.B_Paste)
    print("Internal service and UI: exact physical contacts, passive boot/recovery, presence, switch pairs and LED land/polarity verified.")
    print("Independent power path: source isolation, two protected branches, module pins, SSD enable/regulator and RPW geometry checked.")
    from check_oled import check as check_oled
    check_oled(board,nets)
