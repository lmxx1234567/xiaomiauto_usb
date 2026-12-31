"""Generate the initial editable connector/schematic/placement baseline.

The 300 physical contacts and proposed allocations come from cm4-contacts.csv.
Unresolved pins are deliberately not marked NC. Do not export for manufacture.
"""
import csv,uuid,json,sys,subprocess,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
import pcbnew
from usb_data import PARTS as USB_PARTS, stock_symbol, pin_positions, ESD_FLOW, ESD_FLOW_PINS, ESD
from nvme_data import PARTS as NVME_PARTS, BOTTOM
from power_data import PARTS as POWER_PARTS, efuse_symbol, FUSE, BARE, buck_symbol, BUCK, BUCK_PINS
from vbus_data import PARTS as VBUS_PARTS, CUSTOM as VBUS_CUSTOM, native_symbol as vbus_symbol
from controls_data import PARTS as CONTROLS_PARTS, BARE as CONTROL_BARE, BOTTOM as CONTROL_BOTTOM
from oled_data import PARTS as OLED_PARTS, CUSTOM as OLED_CUSTOM, SILK as OLED_SILK
VBUS_CUSTOM.update(OLED_CUSTOM)
VBUS_CUSTOM[ESD_FLOW]=(ESD_FLOW_PINS,ESD,"https://www.ti.com/lit/ds/symlink/tpd4e02b04-q1.pdf",11.43,7.62,-7.62)
PARTS=USB_PARTS+NVME_PARTS+POWER_PARTS+VBUS_PARTS+CONTROLS_PARTS+OLED_PARTS
BARE=BARE|CONTROL_BARE
BOTTOM=BOTTOM|CONTROL_BOTTOM|{"D2"}
stock_native_symbol=stock_symbol
def stock_symbol(n):
    if n in VBUS_CUSTOM: return vbus_symbol(n,True)
    return efuse_symbol(True) if n==FUSE else buck_symbol(True) if n==BUCK else stock_native_symbol(n)
stock_native_pin_positions=pin_positions
def pin_positions(n):
    if n in VBUS_CUSTOM:return {p:(x,y,a) for p,_,_,x,y,a in VBUS_CUSTOM[n][0]}
    if n==FUSE:
        from power_data import FUSE_PINS
        return {p:(x,y,a) for p,_,_,x,y,a in FUSE_PINS}
    if n==BUCK:return {p:(x,y,a) for p,_,_,x,y,a in BUCK_PINS}
    return stock_native_pin_positions(n)

root=Path(__file__).resolve().parent
rows=list(csv.DictReader((root/'cm4-contacts.csv').open()))
assert len(rows)==300
from nc_dispositions import check as check_nc
from route_local import route_local
from stackup import apply_stackup
check_nc(rows)
def u():
    u.i+=1
    return str(uuid.uuid5(uuid.NAMESPACE_URL,'xiaomiauto-usb/carrier/'+str(u.i)))
u.i=0
q=lambda x: json.dumps(str(x),ensure_ascii=False)
fp_name="Connector_Hirose_DF40:Hirose_DF40C-100DS-0.4V_2x50_P0.4mm"
def symbol(c,embedded=False):
    n=f'CM4_C{c}'
    full='Carrier:'+n if embedded else n
    a=[f'(symbol {q(full)} (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)',
       '(property "Reference" "J" (at 0 66.04 0) (effects (font (size 1.27 1.27))))',
       f'(property "Value" {q(n)} (at 0 -66.04 0) (effects (font (size 1.27 1.27))))',
       f'(property "Footprint" {q(fp_name)} (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
       '(property "Datasheet" "https://docs.radxa.com/en/som/cm/cm4/download" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
       f'(symbol "{n}_0_1" (rectangle (start -43.18 64.77) (end 43.18 -64.77) (stroke (width 0.254) (type default)) (fill (type background))))',
       f'(symbol "{n}_1_1"']
    for r in rows:
        if int(r['connector'])!=c: continue
        p=int(r['physical_pin'])
        x=-50.8 if p%2 else 50.8
        y=62.23-2.54*((p-1)//2)
        angle=0 if p%2 else 180
        # Verified shared module supply: one representative driver, other contact is a passive duplicate.
        kind="power_out" if c==1 and p==84 else "power_in" if c==1 and p==77 else "passive"
        a.append(f'(pin {kind} line (at {x} {y:.2f} {angle}) (length 7.62) (name {q(r["reference_net"])} (effects (font (size 1.0 1.0)))) (number "{p}" (effects (font (size 1.0 1.0)))))')
    a.append('))')
    return '\n'.join(a)
(root/'Carrier.kicad_sym').write_text('(kicad_symbol_lib (version 20251024) (generator kicad_symbol_editor)\n'+'\n'.join(symbol(c) for c in (1,2,3))+'\n'+efuse_symbol()+'\n'+buck_symbol()+'\n'+'\n'.join(vbus_symbol(n) for n in VBUS_CUSTOM)+'\n)\n')
(root/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Carrier")(type "KiCad")(uri "${KIPRJMOD}/Carrier.kicad_sym")(options "")(descr "CM4 carrier interface draft")) (lib (name "Device")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Device.kicad_sym")(options "")(descr "KiCad standard device symbols")) (lib (name "Connector")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Connector.kicad_sym")(options "")(descr "KiCad standard connectors")) (lib (name "Power_Protection")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Power_Protection.kicad_sym")(options "")(descr "KiCad standard protection symbols")) (lib (name "Interface_USB")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Interface_USB.kicad_sym")(options "")(descr "KiCad standard USB interfaces")) (lib (name "Transistor_FET")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Transistor_FET.kicad_sym")(options "")(descr "KiCad FET symbols")) (lib (name "power")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/power.kicad_sym")(options "")(descr "KiCad power annotations")) (lib (name "Switch")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Switch.kicad_sym")(options "")(descr "KiCad switch symbols")))\n')
# Reference-supported resistive straps, using the verified module power and ADC nets.
passive_parts = [
    ("R1", "0R", "C17168", "VCC_3V3_S0", "GPIO_VREF", (30, 14)),
    ("R2", "10k 1%", "C25744", "SARADC_VIN5_BOM_ID", "GND", (14, 38)),
]
res_fp="Resistor_SMD:R_0402_1005Metric"
# Embed the installed standard KiCad resistor symbol rather than a
# hand-drawn duplicate, for native library parity.
device_lib=Path('/usr/share/kicad/symbols/Device.kicad_sym').read_text()
res_start=device_lib.index('(symbol "R"\n')
res_end=device_lib.index('\n\t(symbol "',res_start+1)
res_symbol=device_lib[res_start:res_end].replace('(symbol "R"','(symbol "Device:R"',1)
page=u()
s=[f'(kicad_sch (version 20250114) (generator eeschema) (uuid {page}) (paper "A0")',
   '(title_block (title "CM4 carrier interface - engineering draft") (rev "A0") (comment 1 "NOT FOR FABRICATION: unresolved electrical review and routing"))',
   '(lib_symbols','\n'.join(symbol(c,True) for c in (1,2,3)),res_symbol,stock_symbol('power:PWR_FLAG'),'\n'.join(stock_symbol(n) for n in sorted({part[1] for part in PARTS}-{"Device:R"})),')']
centers=[(105.41,140.97),(295.91,140.97),(486.41,140.97)]
symbol_ids={}
for c,(cx,cy) in enumerate(centers,1):
    sid=u()
    symbol_ids[c]=sid
    s.append(f'(symbol (lib_id "Carrier:CM4_C{c}") (at {cx} {cy} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {sid})'
             f'(property "Reference" "J{c}" (at {cx} {cy-67.31:.2f} 0) (effects (font (size 1.5 1.5))))'
             f'(property "Value" "DF40C-100DS-0.4V(51)" (at {cx} {cy+67.31:.2f} 0) (effects (font (size 1.5 1.5))))'
             f'(property "Footprint" {q(fp_name)} (at {cx} {cy} 0) (effects (font (size 1.0 1.0)) (hide yes)))'
             f'(property "Datasheet" "https://docs.radxa.com/en/som/cm/cm4/download" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
             f'(property "LCSC" "C597931" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
             + ''.join(f'(pin "{i}" (uuid {u()}))' for i in range(1,101))
             +f'(instances (project "carrier" (path "/{page}" (reference "J{c}") (unit 1)))))')
    for r in rows:
        if int(r['connector'])!=c or r['allocation_candidate']=='review_unused': continue
        pin=int(r['physical_pin']); sign=-1 if pin%2 else 1
        x=cx+sign*50.8; y=cy-(62.23-2.54*((pin-1)//2))
        if r['allocation_candidate']=='nc_external':
            s.append(f'(no_connect (at {x:.2f} {y:.2f}) (uuid {u()}))')
            continue
        end=x+sign*6.35
        s.append(f'(wire (pts (xy {x:.2f} {y:.2f}) (xy {end:.2f} {y:.2f})) (stroke (width 0) (type default)) (uuid {u()}))')
        how='right' if sign==-1 else 'left'
        a=180 if sign==-1 else 0
        s.append(f'(label {q(r["reference_net"])} (at {end:.2f} {y:.2f} {a}) (effects (font (size 1 1)) (justify {how} bottom)) (uuid {u()}))')
part_ids={}
for idx,(ref,value,lcsc,n1,n2,_) in enumerate(passive_parts):
    cx,cy=101.6+idx*152.4,279.4
    sid=u();part_ids[ref]=sid
    s.append(f'(symbol (lib_id "Device:R") (at {cx} {cy} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {sid})'
        f'(property "Reference" "{ref}" (at {cx+4} {cy-1.27} 0) (effects (font (size 1.27 1.27))))'
        f'(property "Value" "{value}" (at {cx+4} {cy+1.27} 0) (effects (font (size 1.27 1.27))))'
        f'(property "Footprint" "{res_fp}" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
        f'(property "LCSC" "{lcsc}" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
        + ''.join(f'(pin "{i}" (uuid {u()}))' for i in (1,2))
        + f'(instances (project "carrier" (path "/{page}" (reference "{ref}") (unit 1)))))')
    for net,sign in [(n1,-1),(n2,1)]:
        y0=cy+sign*3.81;y1=cy+sign*10.16
        s.append(f'(wire (pts (xy {cx:.2f} {y0:.2f}) (xy {cx:.2f} {y1:.2f})) (stroke (width 0) (type default)) (uuid {u()}))')
        s.append(f'(label {q(net)} (at {cx:.2f} {y1:.2f} 0) (effects (font (size 1 1)) (justify left bottom)) (uuid {u()}))')
for ref,lib_id,fp,value,lcsc,(cx,cy),_,pins in PARTS:
    pos=pin_positions(lib_id)
    assert set(pos)==set(pins),(ref,set(pos)^set(pins))
    sid=u();part_ids[ref]=sid
    # Stock symbols describe the pin functions; MPN/package properties
    # identify the intended purchasable parts. All unsupported circuits
    # terminate at explicit labeled nets rather than invented connections.
    if ref.startswith(("C","R")):
        rx,ry,vx,vy=cx+5.08,cy-1.27,cx+5.08,cy+1.27
        justify="(justify left)"
    elif ref in ("Q1","Q2"):
        rx,ry,vx,vy=cx+10.16,cy-2.54,cx+10.16,cy
        justify="(justify left)"
    elif ref=="SW1":
        rx,ry,vx,vy=cx,cy-12.7,cx,cy-10.16
        justify=""
    elif ref in ("U6","U9"):
        rx,ry,vx,vy=cx+13.97,cy-13.97,cx+13.97,cy-11.43
        justify="(justify left)"
    elif ref in ("U2","U3","U4","U5","U7","U8"):
        rx,ry,vx,vy=cx,cy-12.7,cx,cy-10.16
        justify=""
    elif ref in BARE:
        rx,ry,vx,vy=cx+5.08,cy-5.08,cx+5.08,cy-2.54
        justify="(justify left)"
    elif ref in ("U1","U10"):
        rx,ry,vx,vy=cx-20.32,cy-16.51,cx-20.32,cy-13.97
        justify=""
    elif ref=="L1":
        rx,ry,vx,vy=cx,cy-6.35,cx,cy+6.35
        justify=""
    elif ref=="J6":
        rx,ry,vx,vy=cx,cy-25.4,cx,cy-22.86
        justify=""
    elif ref=="J5":
        rx,ry,vx,vy=cx+40.64,cy-50.8,cx+40.64,cy-48.26
        justify=""
    elif ref=="J4":
        rx,ry,vx,vy=cx,cy-31.75,cx,cy-29.21
        justify=""
    else:
        rx,ry,vx,vy=cx,cy-17.78,cx,cy-15.24
        justify=""
    s.append(f'(symbol (lib_id "{lib_id}") (at {cx} {cy} 0) (unit 1) (in_bom {"no" if ref in BARE else "yes"}) (on_board yes) (dnp no) (uuid {sid})'
        f'(property "Reference" "{ref}" (at {rx} {ry} 0) (effects (font (size 1.27 1.27)) {justify}))'
        f'(property "Value" "{value}" (at {vx} {vy} 0) (effects (font (size 1 1)) {justify}))'
        f'(property "Footprint" "{fp}" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
        f'(property "LCSC" "{lcsc}" (at {cx} {cy} 0) (effects (font (size 1 1)) (hide yes)))'
        + ''.join(f'(pin "{i}" (uuid {u()}))' for i in pins)
        + f'(instances (project "carrier" (path "/{page}" (reference "{ref}") (unit 1)))))')
    visited={}
    for pin,net in pins.items():
        x,y,angle=pos[pin]; x,y=cx+x,cy-y
        key=(x,y)
        if key in visited:
            assert visited[key]==net
            continue
        visited[key]=net
        if net is None:
            s.append(f'(no_connect (at {x:.2f} {y:.2f}) (uuid {u()}))')
            continue
        dx,dy={0:(-5.08,0),90:(0,5.08),180:(5.08,0),270:(0,-5.08)}[angle]
        ex,ey=x+dx,y+dy
        s.append(f'(wire (pts (xy {x:.2f} {y:.2f}) (xy {ex:.2f} {ey:.2f})) (stroke (width 0) (type default)) (uuid {u()}))')
        orient=90 if (ref in ("U1","U10") and dy<0) or (ref=="U5" and dy>0) else 180 if dx<0 else 0
        justify="right" if dx<0 else "left"
        s.append(f'(label {q(net)} (at {ex:.2f} {ey:.2f} {orient}) (effects (font (size 1 1)) (justify {justify} bottom)) (uuid {u()}))')
s.append(f'(text "NOT FOR FABRICATION: provisional reference connectivity; NC marks are intentional omitted lanes; other unallocated pins remain open pending review." (at 30 220 0) (effects (font (size 2 2)) (justify left)) (uuid {u()}))')
s.append(f'(text "USB VBUS sense only - independent supply; never connect to the appliance 5 V input" (at 850.9 228.6 0) (effects (font (size 2 2)) (justify left)) (uuid {u()}))')
s.append(f'(text "Module presence and service controls - no live module/SSD removal; UART only powered 3.3 V TTL" (at 30.48 624.84 0) (effects (font (size 2 2)) (justify left)) (uuid {u()}))')
# ERC source declarations for intentionally passive physical boundaries.
# EVT input/return are external calibrated supply; USB_VBUS_IN is from
# the USB host, sense-only; 3V3_PCIE is the U4/L2 converter output;
# GPIO_VREF is fed by the verified zero-ohm R1 strap. Do not add an
# output flag to the intentionally unpowered VCONN review net.
for i,(net,cx,cy) in enumerate([
    ("EVT_5V_RAW",50.8,579.12),("GND",177.8,579.12),
    ("USB_VBUS_IN",304.8,579.12),("3V3_PCIE",431.8,579.12),
    ("GPIO_VREF",558.8,579.12)],1):
    cy=round(cy/1.27)*1.27
    ref=f"#FLG{i:02}"
    sid=u()
    s.append(f'(symbol (lib_id "power:PWR_FLAG") (at {cx:.2f} {cy:.2f} 0) (unit 1) (in_bom no) (on_board no) (dnp no) (uuid {sid})'
             f'(property "Reference" "{ref}" (at {cx:.2f} {cy-1.905:.3f} 0) (effects (font (size 1.27 1.27)) (hide yes)))'
             f'(property "Value" "PWR_FLAG" (at {cx:.2f} {cy-3.81:.2f} 0) (effects (font (size 1.27 1.27))))'
             f'(pin "1" (uuid {u()})) (instances (project "carrier" (path "/{page}" (reference "{ref}") (unit 1)))))')
    ey=cy+5.08
    s.append(f'(wire (pts (xy {cx:.2f} {cy:.2f}) (xy {cx:.2f} {ey:.2f})) (stroke (width 0) (type default)) (uuid {u()}))')
    s.append(f'(label {q(net)} (at {cx:.2f} {ey:.2f} 0) (effects (font (size 1 1)) (justify left bottom)) (uuid {u()}))')
s.append(f'(sheet_instances (path "/" (page "1"))))')
(root/'carrier.kicad_sch').write_text('\n'.join(s)+'\n')

# Match KiCad's exported singleton net names for open or intentionally
# disconnected pins without creating electrical connections. Unresolved
# module pins are still physically unrouted and remain actual ERC errors.
with tempfile.TemporaryDirectory() as tmp:
    file=Path(tmp)/"net.xml"
    subprocess.run(["kicad-cli","sch","export","netlist","--format","kicadxml",str(root/"carrier.kicad_sch"),"-o",str(file)],check=True)
    singleton={}
    for net in ET.parse(file).getroot().find("nets").findall("net"):
        name=net.get("name")
        if name.startswith("unconnected-"):
            nodes=net.findall("node")
            assert len(nodes)==1
            node=nodes[0]
            singleton[node.get("ref"),node.get("pin")]=name

board=pcbnew.BOARD()
board.SetCopperLayerCount(4)
mm=pcbnew.FromMM
origin=(100,100)
def xy(x,y):return pcbnew.VECTOR2I(mm(origin[0]+x),mm(origin[1]+y))
for a,b in [((0,0),(110,0)),((110,0),(110,60)),((110,60),(0,60)),((0,60),(0,0))]:
    line=pcbnew.PCB_SHAPE();line.SetShape(pcbnew.SHAPE_T_SEGMENT);line.SetStart(xy(*a));line.SetEnd(xy(*b));line.SetLayer(pcbnew.Edge_Cuts);line.SetWidth(mm(.05));board.Add(line)
positions=[(30.99,7.93,180),(30.99,41.99,180),(9.47,24.88,270)]
net_objs={}
def assign(pad,net):
    net=net[:1]+net[1:].replace("/","{slash}") if net.startswith("/") else net.replace("/","{slash}")
    if net not in net_objs:
        net_objs[net]=pcbnew.NETINFO_ITEM(board,net);board.Add(net_objs[net])
    pad.SetNet(net_objs[net])
def set_property(f,name,value):
    f.SetField(name,value)
    f.GetField(name).SetVisible(False)
for c,(x,y,angle) in enumerate(positions,1):
    f=pcbnew.FootprintLoad('/usr/share/kicad/footprints/Connector_Hirose_DF40.pretty',fp_name.split(':')[1])
    f.SetFPID(pcbnew.LIB_ID('Connector_Hirose_DF40',fp_name.split(':')[1]))
    f.SetReference(f'J{c}');f.SetValue('DF40C-100DS-0.4V(51)');set_property(f,'LCSC','C597931');set_property(f,'Datasheet','https://docs.radxa.com/en/som/cm/cm4/download'); link=pcbnew.KIID_PATH();link.push_back(pcbnew.KIID(symbol_ids[c]));f.SetPath(link);f.SetPosition(xy(x,y));f.SetOrientationDegrees(angle);board.Add(f)
    pads={int(p.GetNumber()):p for p in f.Pads()};assert set(pads)==set(range(1,101))
    for r in rows:
        if int(r["connector"])!=c:continue
        net=singleton[f"J{c}",r["physical_pin"]] if r["allocation_candidate"] in ("review_unused","nc_external") else "/"+r["reference_net"]
        assign(pads[int(r["physical_pin"])],net)
for ref,value,lcsc,n1,n2,(x,y) in passive_parts:
    f=pcbnew.FootprintLoad('/usr/share/kicad/footprints/Resistor_SMD.pretty','R_0402_1005Metric')
    f.SetFPID(pcbnew.LIB_ID('Resistor_SMD','R_0402_1005Metric'));f.SetReference(ref);f.SetValue(value);set_property(f,"LCSC",lcsc)
    link=pcbnew.KIID_PATH();link.push_back(pcbnew.KIID(part_ids[ref]));f.SetPath(link);f.SetPosition(xy(x,y));board.Add(f)
    for p,net in [('1',n1),('2',n2)]:f.FindPadByNumber(p).SetNet(net_objs['/'+net])
for ref,lib_id,fp,value,lcsc,_,(x,y,angle),pins in PARTS:
    library,name=fp.split(":")
    f=pcbnew.FootprintLoad(str(root/'Carrier.pretty') if library=='Carrier' else f'/usr/share/kicad/footprints/{library}.pretty',name)
    f.SetFPID(pcbnew.LIB_ID(library,name));f.SetReference(ref);f.SetValue(value);set_property(f,"LCSC",lcsc)
    link=pcbnew.KIID_PATH();link.push_back(pcbnew.KIID(part_ids[ref]));f.SetPath(link)
    f.SetPosition(xy(x,y));board.Add(f)
    if ref in BARE:f.SetAttributes(f.GetAttributes()|pcbnew.FP_EXCLUDE_FROM_BOM|pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    if ref in BOTTOM:f.Flip(f.GetPosition(),False)
    f.SetOrientationDegrees(angle)
    if ref in CONTROL_BARE:
        f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)))
        f.Reference().SetTextThickness(mm(.1))
    if ref in ("C1","C2","C3","C4","R3","R4","R5","R6"):
        f.Reference().SetPosition(xy(x+1.7,y));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.11))
    if ref in ("C9","C10","R8","R9"):
        f.Reference().SetPosition(xy(x,y+2.35));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.10));f.Reference().SetTextAngle(pcbnew.EDA_ANGLE(90,pcbnew.DEGREES_T))
    if ref=="C10":
        f.Reference().SetPosition(xy(x-1.1,y))
    if ref=="C9":
        f.Reference().SetPosition(xy(x,48.25));f.Reference().SetTextAngle(pcbnew.EDA_ANGLE(0,pcbnew.DEGREES_T))
    if ref=="R31": f.Reference().SetPosition(xy(x+3.1,y))
    if ref=="C30":
        f.Reference().SetPosition(xy(x-2.5,y+.5))
        f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)))
        f.Reference().SetTextThickness(mm(.1))
    if ref.startswith("R") and int(ref[1:])>=13:
        f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.1))
    if ref=="D2":
        f.Reference().SetPosition(xy(10,54.8));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.1))
    if ref in ("U5","C28","C29","C30","R31","C31"):
        sx,sy={"U5":(17,44.4),"C28":(16.7,51.0),"C29":(21,44.6),
               "C30":(18.7,49.8),"R31":(22.0,50.7),"C31":(65.8,31.6)}[ref]
        f.Reference().SetPosition(xy(sx,sy));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.1))
    if ref in ("C45","C46","R48","C6"):
        sx,sy={"C45":(21.5,54.4),"C46":(20.8,59.0),"R48":(35.0,53.7),"C6":(24.0,59.0)}[ref]
        f.Reference().SetPosition(xy(sx,sy));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.11))
    if ref in ("L2","C22","C23","C24","C25","R22","R23","U4","R38"):
        sx,sy={"L2":(94,37.1),"C22":(94.1,46),"C23":(94.1,49),
               "C24":(91.8,44.1),"C25":(81,48.6),"R22":(81,45),
               "R23":(81,47),"U4":(86.2,40.2),"R38":(94.2,51)}[ref]
        f.Reference().SetPosition(xy(sx,sy));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.11))
    if ref in {"U2","U3","C14","C15","C16","C17","C18","C19","C20","C21","D4","D5",
               "R13","R14","R15","R16","R17","R18","R19","R20","R24","R25"}:
        sx,sy=(x,y-1.5)
        if ref in ("U2","U3"): sx,sy=x+2.0,y-2.7
        elif ref in ("R13","R14","R15","R17","R18","R19","R24","R25"): sx,sy=x-2.4,y
        elif ref in ("C14","C18"): sx,sy=x,y-1.6
        elif ref in ("C15","C19","C17","C21","R16","R20"): sx,sy=x+2.4,y
        elif ref in ("D4","D5","C16","C20"): sx,sy=x,y+1.8
        if ref=="C16": sx,sy=x+2.0,y+1.5
        f.Reference().SetPosition(xy(sx,sy));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.1))
    if ref=="TP1": f.Reference().SetPosition(xy(101.5,3.5))
    if ref in OLED_SILK:
        f.Reference().SetPosition(xy(*OLED_SILK[ref]));f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(.8),mm(.8)));f.Reference().SetTextThickness(mm(.11))
    mechanical={"MP1","MP2"} if ref=="J5" else {"MP"} if ref=="J6" else set()
    assert {p.GetNumber() for p in f.Pads() if p.GetNumber()}==set(pins)|mechanical,ref
    for p in f.Pads():
        if not p.GetNumber():
            assert p.GetAttribute()==pcbnew.PAD_ATTRIB_NPTH or (not p.IsOnLayer(pcbnew.F_Cu) and not p.IsOnLayer(pcbnew.B_Cu))
            continue
        if p.GetNumber() in mechanical:continue
        net=pins[p.GetNumber()]
        assign(p,singleton[ref,p.GetNumber()] if net is None else "/"+net)
# Route the three same-net ball clusters within the sense protector.
# Center balls share immediately adjacent same-net edge balls, so no
# through-ball trace, via-in-pad or finer HDI process is needed here.
f=board.FindFootprintByReference("U5")
for a,b in (("A2","A3"),("A2","B2"),("B3","C3"),("C3","C2"),("A4","B4"),("B4","C4")):
    p1,p2=f.FindPadByNumber(a),f.FindPadByNumber(b)
    assert p1.GetNetCode()==p2.GetNetCode()
    track=pcbnew.PCB_TRACK(board)
    track.SetStart(p1.GetPosition())
    track.SetEnd(p2.GetPosition())
    track.SetWidth(mm(.2))
    track.SetLayer(pcbnew.F_Cu)
    track.SetNet(p1.GetNet())
    board.Add(track)
# Module hole positions are a provisional mechanical screen from reference carrier.
for idx,(x,y) in enumerate([(9.5,8.5),(57.5,8.5),(9.5,41.5),(57.5,41.5)],1):
    f=pcbnew.FootprintLoad('/usr/share/kicad/footprints/MountingHole.pretty','MountingHole_2.7mm')
    f.SetFPID(pcbnew.LIB_ID('MountingHole','MountingHole_2.7mm'));f.SetReference(f'H{idx}');f.SetValue('M2.5 provisional hole');f.SetAttributes(f.GetAttributes()|pcbnew.FP_BOARD_ONLY|pcbnew.FP_EXCLUDE_FROM_BOM|pcbnew.FP_EXCLUDE_FROM_POS_FILES);f.SetPosition(xy(x,y));board.Add(f)
for label,x,y in [('ENGINEERING DRAFT: NOT FOR FABRICATION',55,56),('CM4 fixed thermal face',35,27),('PCB 110 x 60 / 4-layer cost candidate',55,3)]:
    t=pcbnew.PCB_TEXT(board);t.SetText(label);t.SetLayer(pcbnew.Dwgs_User);t.SetPosition(xy(x,y));t.SetTextSize(pcbnew.VECTOR2I(mm(1),mm(1)));t.SetTextThickness(mm(.15));board.Add(t)
route_local(board)
pcbnew.SaveBoard(str(root/'carrier.kicad_pcb'),board)
apply_stackup(root/'carrier.kicad_pcb')
print('Created native KiCad schematic and four-layer PCB: 300 CM4 contacts,',len(net_objs)-len(singleton),'named nets and',len(singleton),'singleton open-pin nets.')
