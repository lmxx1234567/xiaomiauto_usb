"""Audit actual copper connectivity, not just a schematic net assignment."""
from pathlib import Path
from collections import Counter
import math
import pcbnew as p

root=Path(__file__).resolve().parent
b=p.LoadBoard(str(root/"carrier.kicad_pcb"))
c=b.GetConnectivity()
def connected(ref,num):
    f=b.FindFootprintByReference(ref)
    a=f.FindPadByNumber(num)
    assert a is not None
    return Counter((i.GetParentFootprint().GetReference(),i.GetNumber())
                   for i in c.GetConnectedItems(a) if isinstance(i,p.PAD))
def expect(ref,num,other):
    actual=connected(ref,num)
    assert actual == Counter(other), (ref,num,actual,Counter(other))

expect("TP1","1",[(ref,n) for ref,n in
       (("TP1","1"),("C14","1"),("R13","1"),("U2","5"),("R24","1"))])
expect("U2","6",[(ref,n) for ref,n in
       (("U2","6"),("U3","5"),("C16","1"),("C17","1"),("D4","1"),
        ("C18","1"),("R25","1"),("U4","1"),("C22","1"),("C23","1"),
        ("C24","1"),("Q1","2"),("R32","1"),("U7","1"),("U8","1"),
        ("C41","1"),("C42","1"))])
expect("U3","6",[(ref,n) for ref,n in
       (("U3","6"),("C20","1"),("C21","1"),("D5","1"))]+
       [("J1",str(n)) for n in (77,79,81,83,85,87)])
for u,rs,rc,cs in (("U2",13,24,14),("U3",17,25,18)):
    expect(u,"1",[(u,"1"),(u,"1"),(f"R{rs}","2"),(f"R{rs+1}","1")])
    expect(u,"2",[(u,"2"),(f"R{rs+2}","1"),(f"R{rc}","2")])
    expect(u,"7",[(u,"7"),(u,"7"),(f"C{cs+1}","1")])
    expect(u,"9",[(u,"9"),(f"R{rs+3}","1")])
# Both plug orientations physically reach the same protected receiver
# input, through two matched-count fine via transitions from the B row.
expect("U10","1",[("U10","1"),("J4","A6"),("J4","B6")])
expect("U10","2",[("U10","2"),("J4","A7"),("J4","B7")])
expect("J4","A4",[("J4","A4"),("J4","B9"),("J4","A9"),("J4","B4"),
                  ("U5","B3"),("U5","C2"),("U5","C3"),("C28","1")])
expect("U10","4",[("U10","4"),("J4","A5")])
expect("U10","5",[("U10","5"),("J4","B5")])
expect("Q1","1",[("Q1","1"),("R32","2"),("R33","1")])
expect("Q1","3",[("Q1","3"),("R17","1")])
expect("J3","92",[("J3","92"),("R33","2")])
expect("U4","5",[("U4","5"),("R21","1"),("J3","76")])
expect("U4","2",[("U4","2"),("L2","1")])
expect("U4","6",[("U4","6"),("R22","2"),("R23","1"),("C25","2")])
expect("L2","2",[(ref,"1" if ref!="L2" else "2")
                 for ref in ("L2","C26","C27","R22","C25","C11","C12","C13")]
       +[("J5",n) for n in ("2","4","12","14","16","18","70","72","74")])
for resistor,pin in (("R10","50"),("R11","52"),("R12","54")):
    expect(resistor,"2",[(resistor,"2"),("J5",pin)])
for ref,num,pin in (("C35","1","2"),("C35","2","3"),("C36","1","4"),("C36","2","5"),
                    ("C39","1","27"),("C40","1","28")):
    expect(ref,num,[(ref,num),("J6",pin)])
    net=b.FindFootprintByReference(ref).FindPadByNumber(num).GetNetCode()
    path=[t for t in b.GetTracks() if t.GetNetCode()==net]
    assert path and all(not isinstance(t,p.PCB_VIA) and t.GetLayer()==p.F_Cu for t in path)
    length=sum(p.ToMM(t.GetLength()) for t in path)
    assert length<6,(ref,num,length)
expect("R39","1",[("R39","1"),("J6","26")])
iref=b.FindFootprintByReference("R39").FindPadByNumber("1").GetNetCode()
iref_tracks=[t for t in b.GetTracks() if t.GetNetCode()==iref]
assert all(not isinstance(t,p.PCB_VIA) and t.GetLayer()==p.F_Cu for t in iref_tracks)
assert sum(p.ToMM(t.GetLength()) for t in iref_tracks)<5
expect("U7","5",[("U7","5"),("C37","1"),("U9","3"),("C43","1"),("R44","1"),("R45","1"),("R43","1"),("J6","9"),("J6","11")])
expect("U7","3",[("U7","3"),("R40","1"),("J1","24")])
expect("U9","6",[("U9","6"),("R41","1")])
expect("Q2","1",[("Q2","1"),("R42","1"),("J1","31")])
expect("Q2","3",[("Q2","3"),("R43","2"),("J6","14")])
expect("U9","4",[("U9","4"),("R45","2"),("J6","19")])
expect("U9","5",[("U9","5"),("R44","2"),("J6","18")])
expect("U9","1",[("U9","1"),("J1","58")])
expect("U9","8",[("U9","8"),("J1","56")])
expect("U8","5",[("U8","5"),("C38","1"),("R46","1"),("J6","6")])
expect("R35","1",[("R35","1"),("R34","2"),("C34","1"),("J1","30")])
expect("R35","2",[("R35","2"),("D6","1"),("SW1","1"),("SW1","1")])
for r,d in (("R36","D7"),("R37","D8"),("R38","D9")):
    expect(r,"2",[(r,"2"),(d,"2")])
gnd=connected("U4","3")
assert not (Counter(("J6",n) for n in ("8","10","12","13","15","16","17"))-gnd)
assert not (Counter([('C37', '2'), ('C38', '2'), ('C39', '2'), ('C40', '2'), ('U7', '2'), ('U8', '2'), ('U9', '2'), ('Q2', '2'), ('C43', '2'), ('R39', '2'), ('R40', '2'), ('R41', '2'), ('R42', '2'), ('R46', '2')])-gnd)
assert not (Counter([("J5",n) for n in ("1","3","9","15","21","27","33","39","45","51","57","71","73","75")]
                    +[("C"+str(n),"2") for n in (11,12,13,22,23,24,26,27,34)]
                    +[("R21","2"),("R23","2"),("D6","2"),("D7","1"),("D8","1"),("D9","1"),("SW1","2"),("SW1","2")])-gnd)
assert not (Counter([("TP2","1"),("U2","4"),("U2","4"),("U2","8"),
                     ("U3","4"),("U3","4"),("U3","8"),("D4","2"),("D5","2"),
                     ("R14","2"),("R15","2"),("R16","2"),("R18","2"),("R19","2"),("R20","2")]
                    +[(f"C{n}","2") for n in (14,15,16,17,18,19,20,21,41,42)]
                    +[("J1",str(n)) for n in (1,2,7,8,13,14,22,23,32,33,42,43,52,53,59,60,65,66,71,74,98)])-gnd)
# Each positive power net above has an exact expected endpoint set: the
# USB connector's VBUS contacts cannot appear in any of these copper nets.
zones={z.GetFirstLayer():z for z in b.Zones()}
assert set(zones)=={p.In1_Cu,p.In2_Cu}
for layer,z in zones.items():
    assert z.GetNetname()=="/GND" and z.IsFilled()
    assert z.GetFilledPolysList(layer).OutlineCount()==1
    # Area is a geometric coverage indicator, not a channel acceptance
    # metric. Preserve the 0.5 mm edge inset (109 x 59 mm nominal zone),
    # a continuous plane, and the stricter sampled reference checks below.
    # Added plated transitions reduce the filled area by their antipads.
    area=z.GetFilledArea()/p.FromMM(1)**2
    assert area/(109*59)>.975,(layer,area)
    print("Inner GND plane",layer,"area mm2",round(area,3),
          "coverage of inset zone",round(area/(109*59)*100,3),"%")
vias=[t for t in b.GetTracks() if isinstance(t,p.PCB_VIA)]
assert vias
small=[v for v in vias if v.GetDrillValue()!=p.FromMM(.3) or v.GetWidth(p.F_Cu)!=p.FromMM(.6)]
assert {(v.GetNetname(),v.GetPosition().x,v.GetPosition().y) for v in small}=={
    ("/USB_RX1_P",p.FromMM(107.025),p.FromMM(149.7)),
    ("/USB_RX1_N",p.FromMM(107.025),p.FromMM(150.3)),
    ("/USB_TX2_N",p.FromMM(107.025),p.FromMM(153.7)),
    ("/USB_TX2_P",p.FromMM(107.025),p.FromMM(154.3)),
    ("/USB2_PORT_DP",p.FromMM(107.11),p.FromMM(152.22)),
    ("/USB2_PORT_DP",p.FromMM(107.765),p.FromMM(152.0)),
    ("/USB2_PORT_DM",p.FromMM(107.04),p.FromMM(151.65)),
    ("/USB2_PORT_DM",p.FromMM(108.4),p.FromMM(152.0)),
    ("/USB_CC2",p.FromMM(106.975),p.FromMM(152.8)),
    ("/USB_CC2",p.FromMM(108.45),p.FromMM(152.6)),
    ("/USB_VBUS_IN",p.FromMM(113.295),p.FromMM(153.45)),
    ("/USB_VBUS_IN",p.FromMM(109.2),p.FromMM(150.45)),
}
assert all(v.GetDrillValue()==p.FromMM(.2) and v.GetWidth(p.F_Cu)==p.FromMM(.45) for v in small)
# Ensure the local fine-drill escape is outside EVERY connector solder
# landing, not an unfilled via-in-pad. Rectangular pad boxes are conservative.
for v in small:
    q=v.GetPosition()
    for a in (a for f in b.GetFootprints() for a in f.Pads() if a.GetNumber()):
        box=a.GetBoundingBox()
        dx=max(box.GetX()-q.x,0,q.x-box.GetRight())
        dy=max(box.GetY()-q.y,0,q.y-box.GetBottom())
        assert math.hypot(dx,dy)>v.GetDrillValue()/2+p.FromMM(.04),(v.GetNetname(),a.GetNumber())

assert all(v.GetViaType()==p.VIATYPE_THROUGH and v.GetPrimaryDrillStartLayer()==p.F_Cu and v.GetPrimaryDrillEndLayer()==p.B_Cu for v in vias)
# Native 3V3 feedback tap must stay clear of the bottom power trunk;
# KiCad does not report a same-net bypass as a short.
def distance(q,a,z):
    dx,dy=z.x-a.x,z.y-a.y
    t=max(0,min(1,((q.x-a.x)*dx+(q.y-a.y)*dy)/(dx*dx+dy*dy)))
    return math.hypot(q.x-a.x-t*dx,q.y-a.y-t*dy)
sense=p.VECTOR2I(p.FromMM(198.525),p.FromMM(141.65))
assert any(v.GetPosition()==sense and v.GetNetname()=="/3V3_PCIE" for v in vias)
for t in b.GetTracks():
    if isinstance(t,p.PCB_VIA) or t.GetLayer()!=p.B_Cu or t.GetNetname()!="/3V3_PCIE" or t.GetWidth()<p.FromMM(.8):continue
    assert distance(sense,t.GetStart(),t.GetEnd())>p.FromMM(.5)+t.GetWidth()/2
print("Actual local copper:",len(list(b.GetTracks()))-len(vias),"segments,",len(vias),"through vias (twelve fine mechanical escapes), two contiguous inner GND plane fills; input/eFuse/SoM/SSD/display-supply/UI endpoints independently verified.")

# First native high-speed launch segments; endpoints, width, length and
# the actual filled L2 reference beneath each trace are checked independently.
# Downstream USB3 channels are checked separately below.
plane = zones[p.In1_Cu].GetFilledPolysList(p.In1_Cu)
def launch_pair(conn, pins, refs, width, gap):
    lengths=[]
    core=[]
    for pin, ref in zip(pins,refs):
        expect(conn,pin,[(conn,pin),(ref,"1")])
        a=b.FindFootprintByReference(conn).FindPadByNumber(pin)
        tracks=[t for t in b.GetTracks() if t.GetNetCode()==a.GetNetCode()]
        assert tracks and all(not isinstance(t,p.PCB_VIA) and
                              t.GetLayer()==p.F_Cu and
                              t.GetWidth()==p.FromMM(width) for t in tracks)
        lengths.append(sum(p.ToMM(t.GetLength()) for t in tracks))
        for t in tracks:
            u,v=t.GetStart(),t.GetEnd()
            d=math.hypot(v.x-u.x,v.y-u.y)
            nx,ny=-(v.y-u.y)/d,(v.x-u.x)/d
            for i in range(math.ceil(d/p.FromMM(.025))+1):
                alpha=i/math.ceil(d/p.FromMM(.025))
                for side in (-1,0,1):
                    margin=p.FromMM(width/2+.10)*side
                    q=p.VECTOR2I(round(u.x+alpha*(v.x-u.x)+margin*nx),
                                 round(u.y+alpha*(v.y-u.y)+margin*ny))
                    assert plane.Contains(q), (conn,pin,ref,q)
        # Long straight core section at nominal pair gap; land approaches
        # need separate 3-D launch/eye assessment, not a uniform-line claim.
        core.append(max((t for t in tracks
                         if (t.GetStart().x==t.GetEnd().x if conn=="J2"
                             else t.GetStart().y==t.GetEnd().y)),
                        key=lambda t:t.GetLength()))
    assert abs(lengths[0]-lengths[1])<.1524
    coord=(lambda t: t.GetStart().x) if conn=="J2" else (lambda t:t.GetStart().y)
    assert abs(p.ToMM(abs(coord(core[0])-coord(core[1])))-width-gap)<1e-6
    assert abs(core[0].GetLength()-core[1].GetLength())<p.FromMM(.001)
    print(conn,pins,"to",refs,"width/gap",width,gap,
          "lengths",[round(x,6) for x in lengths],
          "nominal coupled straight",round(p.ToMM(core[0].GetLength()),6),
          "zero signal vias; L2 sampled continuous")

for pins,refs in [(("22","24"),("C9","C10")),(("16","18"),("R8","R9"))]:
    launch_pair("J2",pins,refs,.145,.127)
for pins,refs in [(("10","12"),("R3","R4")),(("16","18"),("C1","C2")),
                  (("22","24"),("R5","R6")),(("28","30"),("C3","C4"))]:
    launch_pair("J3",pins,refs,.125,.127)
assert not (Counter([("J2",str(i)) for i in (7,8,13,14,19,20,25,26)]
                   +[("J3",str(i)) for i in (8,14,20,26,32)])-gnd)


# Full, native USB3 paths: exact actual endpoint sets, including both
# externally shorted flow-through pads with no implied internal NC bond.
# Reference plane sampling excludes only the local vicinity of non-ground
# plated holes; separately report that fraction as transition geometry.
def full_usb_pair(refs,conn,tvs,land_a,land_b):
    channels=[]
    for ref,pin,io,nc in zip(refs,conn,land_a,land_b):
        expect(ref,"2",[(ref,"2"),("J4",pin),(tvs,io),(tvs,nc)])
        a=b.FindFootprintByReference(ref).FindPadByNumber("2")
        net=a.GetNetCode()
        t=[z for z in b.GetTracks() if z.GetNetCode()==net]
        signal_vias=[z for z in t if isinstance(z,p.PCB_VIA)]
        assert len(signal_vias)==2
        wires=[z for z in t if not isinstance(z,p.PCB_VIA)]
        assert all(z.GetWidth()==p.FromMM(.125) for z in wires)
        # Each IO/NC pad pair must be bridged by actual copper, not only
        # a label on the schematic.
        f=b.FindFootprintByReference(tvs)
        u,w=f.FindPadByNumber(io).GetPosition(),f.FindPadByNumber(nc).GetPosition()
        assert any({(z.GetStart().x,z.GetStart().y),(z.GetEnd().x,z.GetEnd().y)}
                   =={(u.x,u.y),(w.x,w.y)} for z in wires)
        total=sum(p.ToMM(z.GetLength()) for z in wires)
        checked=excluded=bad=0
        nonground=[z.GetPosition() for z in vias if z.GetNetname()!="/GND"]
        for z in wires:
            u,w=z.GetStart(),z.GetEnd()
            d=math.hypot(w.x-u.x,w.y-u.y)
            nx,ny=-(w.y-u.y)/d,(w.x-u.x)/d
            layer=p.In1_Cu if z.GetLayer()==p.F_Cu else p.In2_Cu
            fill=zones[layer].GetFilledPolysList(layer)
            n=math.ceil(d/p.FromMM(.025))
            for i in range(n+1):
                xx,yy=u.x+(w.x-u.x)*i/n,u.y+(w.y-u.y)*i/n
                if any((xx-v.x)**2+(yy-v.y)**2<p.FromMM(.85)**2 for v in nonground):
                    excluded+=1;continue
                checked+=1
                for s in (-1,0,1):
                    h=p.FromMM(.125/2+.10)*s
                    q=p.VECTOR2I(round(xx+h*nx),round(yy+h*ny))
                    if not fill.Contains(q):
                        bad+=1
                        break
        assert checked>0 and not bad,(ref,checked,excluded,bad)
        channels.append(total)
        print(ref,pin,"connector-side length",round(total,6),"mm; two signal vias;",
              "plane samples",checked,"clear,",excluded,"near transition")
    assert abs(channels[0]-channels[1])<.1524
    # B.Cu nominal vertical straight-core pitch and width; the detours
    # and land transitions are not a uniform cross-section claim.
    traces=[]
    for ref in refs:
        a=b.FindFootprintByReference(ref).FindPadByNumber("2")
        traces.append([z for z in b.GetTracks() if z.GetNetCode()==a.GetNetCode()
                       and not isinstance(z,p.PCB_VIA) and z.GetLayer()==p.B_Cu])
    lengths=[]
    for a in traces[0]:
        if a.GetStart().x!=a.GetEnd().x:continue
        for z in traces[1]:
            if z.GetStart().x!=z.GetEnd().x:continue
            gap=p.ToMM(abs(a.GetStart().x-z.GetStart().x))-.125
            if abs(gap-.127)>.000002:continue
            ali,ahi=sorted((a.GetStart().y,a.GetEnd().y))
            zli,zhi=sorted((z.GetStart().y,z.GetEnd().y))
            lengths.append(max(0,p.ToMM(min(ahi,zhi)-max(ali,zli))))
    assert sum(lengths)>15,(refs,lengths)
    print(refs,"nominal vertical coupled core",round(sum(lengths),3),"mm;",
          "pair skew",round(abs(channels[0]-channels[1]),6),"mm")

for refs,conn,tvs,io,nc in (
    (("C1","C2"),("A2","A3"),"D1",("4","5"),("7","6")),
    (("R5","R6"),("A11","A10"),"D10",("2","1"),("9","10")),
    (("R3","R4"),("B11","B10"),"D2",("5","4"),("6","7")),
    (("C3","C4"),("B2","B3"),"D2",("1","2"),("10","9")),
):
    full_usb_pair(refs,conn,tvs,io,nc)
assert not (Counter([("D1","3"),("D1","8"),("D2","3"),("D2","8"),("D10","3"),("D10","8"),
                   ("J4","A1"),("J4","A12"),("J4","B1"),("J4","B12")])-gnd)

# Long-run unrelated-signal separation, evaluated on actual copper edges
# rather than just nominal pair pitch. The connector/breakout/turning
# areas have a separate local discontinuity and eye-test gate. Freeze
# neither the current route nor this mask until all controls are routed.
import numpy as np
def mm(q):return np.array([p.ToMM(q.x)-100,p.ToMM(q.y)-100])
pairs=[("USB_TX1_P","USB_TX1_N"),("USB_RX2_P","USB_RX2_N"),
       ("USB_TX2_P","USB_TX2_N"),("USB_RX1_P","USB_RX1_N")]
for pair in pairs:
    wires=[z for z in b.GetTracks() if not isinstance(z,p.PCB_VIA) and z.GetLayer()==p.B_Cu]
    own=[z for z in wires if z.GetNetname()[1:] in pair]
    others=[z for z in wires if z.GetNetname()[1:] not in pair and z.GetNetname()!="/GND"]
    A=np.array([mm(z.GetStart()) for z in others])
    B=np.array([mm(z.GetEnd()) for z in others])
    W=np.array([p.ToMM(z.GetWidth())/2+.125/2 for z in others])
    delta=B-A;lengths=(delta**2).sum(axis=1)
    minimum=float("inf");points=0
    for z in own:
        a,d=mm(z.GetStart()),mm(z.GetEnd())
        pts=np.linspace(a,d,max(2,math.ceil(np.linalg.norm(d-a)/.025)+1))
        # This is the central parallel-corridor portion of the B.Cu board,
        # including both one-conductor skew corrections.
        for q in pts[(pts[:,1]>24.7)&(pts[:,1]<46.5)]:
            ts=(np.sum((q-A)*delta,axis=1)/lengths).clip(0,1)
            ds=np.linalg.norm(q-A-ts[:,None]*delta,axis=1)-W
            minimum=min(minimum,float(ds.min()));points+=1
    assert points>100 and minimum>=.5,(pair,minimum,points)
    print(pair,"central corridor other-signal edge separation min",round(minimum,3),"mm;",points,"samples")

# Each populated PCIe Gen2 lane and reference clock reaches the actual M-key
# socket. The AC coupling and series links retain their separate pad nets.
# Match copper centerlines across F/B, confirm standard matched transitions,
# no via in solder lands, and sample both filled reference planes.
def full_pcie_pair(refs,pins,width,gap,launch):
    channels=[]
    wire_sets=[]
    for (ref,num),pin in zip(refs,pins):
        expect(ref,num,[(ref,num),("J5",pin)])
        a=b.FindFootprintByReference(ref).FindPadByNumber(num)
        t=[z for z in b.GetTracks() if z.GetNetCode()==a.GetNetCode()]
        signal_vias=[z for z in t if isinstance(z,p.PCB_VIA)]
        assert len(signal_vias)==1
        v=signal_vias[0]
        assert v.GetDrillValue()==p.FromMM(.3) and v.GetWidth(p.F_Cu)==p.FromMM(.6)
        q=v.GetPosition()
        for f in (b.FindFootprintByReference("J5"),b.FindFootprintByReference("J6")):
            for a2 in f.Pads():
                box=a2.GetBoundingBox()
                dx=max(box.GetX()-q.x,0,q.x-box.GetRight())
                dy=max(box.GetY()-q.y,0,q.y-box.GetBottom())
                assert math.hypot(dx,dy)>p.FromMM(.15+.10),(ref,pin,f.GetReference(),a2.GetNumber())
        dreturn=min(math.hypot(q.x-g.GetPosition().x,q.y-g.GetPosition().y)
                    for g in vias if g.GetNetname()=="/GND")
        assert dreturn<=p.FromMM(1.8)
        wires=[z for z in t if not isinstance(z,p.PCB_VIA)]
        assert {z.GetLayer() for z in wires}=={p.F_Cu,p.B_Cu}
        assert all(z.GetWidth()==p.FromMM(width) for z in wires)
        wire_sets.append(wires)
        total=sum(p.ToMM(z.GetLength()) for z in wires)
        checked=excluded=bad=0
        nonground=[z.GetPosition() for z in vias if z.GetNetname()!="/GND"]
        for z in wires:
            u,w=z.GetStart(),z.GetEnd()
            d=math.hypot(w.x-u.x,w.y-u.y)
            nx,ny=-(w.y-u.y)/d,(w.x-u.x)/d
            layer=p.In1_Cu if z.GetLayer()==p.F_Cu else p.In2_Cu
            fill=zones[layer].GetFilledPolysList(layer)
            n=math.ceil(d/p.FromMM(.025))
            for i in range(n+1):
                xx,yy=u.x+(w.x-u.x)*i/n,u.y+(w.y-u.y)*i/n
                if any((xx-v.x)**2+(yy-v.y)**2<p.FromMM(.85)**2 for v in nonground):
                    excluded+=1;continue
                checked+=1
                for side in (-1,0,1):
                    margin=p.FromMM(width/2+.10)*side
                    if not fill.Contains(p.VECTOR2I(round(xx+margin*nx),round(yy+margin*ny))):
                        bad+=1;break
        assert checked>0 and not bad,(ref,pin,checked,excluded,bad)
        channels.append(total)
        print(ref,num,"to J5",pin,"length",round(total,6),"mm incl launch",round(total+launch,6),
              "mm; one standard via, nearest GND via",round(p.ToMM(dreturn),3),
              "mm; plane samples",checked,"clear",excluded,"transition zone")
    assert abs(channels[0]-channels[1])<(.3048 if width==.115 else .1524)
    parallel=[]
    for a in wire_sets[0]:
        if a.GetLayer()!=p.F_Cu or a.GetStart().y!=a.GetEnd().y:continue
        for z in wire_sets[1]:
            if z.GetLayer()!=p.F_Cu or z.GetStart().y!=z.GetEnd().y:continue
            if abs(p.ToMM(abs(a.GetStart().y-z.GetStart().y))-width-gap)>.000002:continue
            lo,hi=sorted((a.GetStart().x,a.GetEnd().x))
            l2,h2=sorted((z.GetStart().x,z.GetEnd().x))
            parallel.append(max(0,p.ToMM(min(hi,h2)-max(lo,l2))))
    assert sum(parallel)>20,(refs,parallel)
    # Spacing screen for the common eastbound straight trunk excluding
    # the launch/transition discontinuities, including the tuning jog.
    wires=[z for z in b.GetTracks() if not isinstance(z,p.PCB_VIA) and z.GetLayer()==p.F_Cu]
    own=[z for z in wire_sets[0]+wire_sets[1] if z.GetLayer()==p.F_Cu]
    netnames={z.GetNetname() for z in own}
    others=[z for z in wires if z.GetNetname() not in netnames and z.GetNetname()!="/GND"]
    A=np.array([mm(z.GetStart()) for z in others]);B=np.array([mm(z.GetEnd()) for z in others])
    W=np.array([p.ToMM(z.GetWidth())/2+width/2 for z in others])
    delta=B-A;lengths=(delta**2).sum(axis=1)
    sep=float("inf");points=0
    for z in own:
        a,d=mm(z.GetStart()),mm(z.GetEnd())
        pts=np.linspace(a,d,max(2,math.ceil(np.linalg.norm(d-a)/.025)+1))
        for q in pts[(pts[:,0]>67)&(pts[:,0]<86.5)]:
            ts=(np.sum((q-A)*delta,axis=1)/lengths).clip(0,1)
            sep=min(sep,float((np.linalg.norm(q-A-ts[:,None]*delta,axis=1)-W).min()));points+=1
    assert points>100 and sep>=4*width,(refs,sep,points)
    print(refs,"nominal horizontal coupled core",round(sum(parallel),3),"mm, skew",
          round(abs(channels[0]-channels[1]),6),"mm, central other-signal separation",
          round(sep,3),"mm;",points,"samples")

full_pcie_pair((("J2","10"),("J2","12")),("55","53"),.115,.180,0)
full_pcie_pair((("C9","2"),("C10","2")),("49","47"),.145,.127,3.187994)
full_pcie_pair((("R8","2"),("R9","2")),("43","41"),.145,.127,5.865101)
expect("J3","76",[("U4","5"),("R21","1"),("J3","76")])

# Controller-side USB2 wiring is real; the dense Type-C duplicate-contact
# escapes are intentionally not claimed by these checks.
for refs,pins,count in (
    ((("U10","15"),("U10","14")),(("L1","1"),("L1","2")),0),
    ((("L1","4"),("L1","3")),(("J2","5"),("J2","3")),2),
):
    lengths=[]
    for (ref,num),(r2,p2) in zip(refs,pins):
        expect(ref,num,[(ref,num),(r2,p2)])
        a=b.FindFootprintByReference(ref).FindPadByNumber(num)
        t=[z for z in b.GetTracks() if z.GetNetCode()==a.GetNetCode()]
        vv=[z for z in t if isinstance(z,p.PCB_VIA)]
        assert len(vv)==count and all(z.GetDrillValue()==p.FromMM(.3) for z in vv)
        wires=[z for z in t if not isinstance(z,p.PCB_VIA)]
        assert all(z.GetWidth()==p.FromMM(.125) for z in wires)
        lengths.append(sum(p.ToMM(z.GetLength()) for z in wires))
        # Report actual reference-plane coverage outside the same defined
        # 0.85 mm transition regions as the high-speed lane audit.
        checked=excluded=bad=0
        nonground=[z.GetPosition() for z in vias if z.GetNetname()!="/GND"]
        for z in wires:
            u,w=z.GetStart(),z.GetEnd();d=math.hypot(w.x-u.x,w.y-u.y)
            nx,ny=-(w.y-u.y)/d,(w.x-u.x)/d
            layer=p.In1_Cu if z.GetLayer()==p.F_Cu else p.In2_Cu
            fill=zones[layer].GetFilledPolysList(layer)
            n=math.ceil(d/p.FromMM(.025))
            for i in range(n+1):
                xx,yy=u.x+(w.x-u.x)*i/n,u.y+(w.y-u.y)*i/n
                if any((xx-v.x)**2+(yy-v.y)**2<p.FromMM(.85)**2 for v in nonground):
                    excluded+=1;continue
                checked+=1
                for side in (-1,0,1):
                    margin=p.FromMM(.125/2+.10)*side
                    if not fill.Contains(p.VECTOR2I(round(xx+margin*nx),round(yy+margin*ny))):
                        bad+=1;break
        assert checked>0 and not bad,(ref,num,checked,excluded,bad)
        print(ref,num,"→",r2,p2,"length",round(lengths[-1],6),
              "mm,",count,"vias; reference samples",checked,"clear",excluded,"near transition")
    assert abs(lengths[0]-lengths[1])<.508

expect("U10","12",[("U10","12"),("U1","10"),("U1","11"),("C5","1")])
expect("U10","11",[("U10","11"),("U1","1"),("U1","14"),("C6","1")])
expect("U10","3",[("U10","3"),("C45","1")])
expect("U1","12",[("U1","12"),("U1","13")])
expect("U1","3",[("J1","84"),("J1","86"),("R1","1"),
                 ("U1","3"),("U1","4"),("C7","1"),("C8","1"),
                 ("C46","1"),("U10","10"),("R7","1"),("R47","1"),
                 ("U6","5"),("C31","1")])
expect("U5","C2",[("U5","C2"),("U5","C3"),("U5","B3"),("C28","1"),("J4","A4"),("J4","A9"),("J4","B4"),("J4","B9")])
expect("U5","A3",[("U5","A3"),("U5","A2"),("U5","B2"),("C29","1"),("R31","1")])
expect("U5","B1",[("U5","B1"),("C30","1")])
expect("R31","2",[("R31","2"),("U1","2"),("R26","1"),("R27","1"),("R29","1")])
assert not (Counter([("U10",str(n)) for n in (6,7,8,13,16,17,18,19,20,21)]
                    +[("U1",str(n)) for n in (8,9,15)]
                    +[("U5",n) for n in ("A1","A4","B4","C1","C4")]
                    +[(f"C{n}","2") for n in (5,6,7,8,28,29,30,45,46)])-gnd)
# Calculate actual USB2 A/B orientation path lengths and via counts from
# physical routed segments. The aggregate DRC skew on a branched net alone
# does not establish the orientation-specific differential skew.
import heapq
from collections import defaultdict
orientation={}
for port, contacts in (("1",("A6","B6")),("2",("A7","B7"))):
    dest=b.FindFootprintByReference("U10").FindPadByNumber(port)
    net=dest.GetNetCode()
    edges=defaultdict(list)
    def key(layer,q):return (layer,q.x,q.y)
    def edge(a,z,mm,nvias):
        edges[a].append((z,mm,nvias));edges[z].append((a,mm,nvias))
    for t in b.GetTracks():
        if t.GetNetCode()!=net:continue
        if isinstance(t,p.PCB_VIA):
            edge(key(p.F_Cu,t.GetPosition()),key(p.B_Cu,t.GetPosition()),0,1)
        else:
            assert t.GetWidth()==p.FromMM(.125)
            edge(key(t.GetLayer(),t.GetStart()),key(t.GetLayer(),t.GetEnd()),p.ToMM(t.GetLength()),0)
    for contact in contacts:
        source=b.FindFootprintByReference("J4").FindPadByNumber(contact)
        target=key(p.F_Cu,dest.GetPosition())
        todo=[(0,0,key(p.F_Cu,source.GetPosition()))];seen=set()
        while todo:
            d,v,node=heapq.heappop(todo)
            if node in seen:continue
            seen.add(node)
            if node==target:
                orientation[contact]=(d,v);break
            for z,w,n in edges[node]:heapq.heappush(todo,(d+w,v+n,z))
        else:raise AssertionError(("raw USB2 disconnected",contact))
for pin_a,pin_b,n in (("A6","A7",0),("B6","B7",2)):
    assert orientation[pin_a][1]==orientation[pin_b][1]==n
    assert abs(orientation[pin_a][0]-orientation[pin_b][0])<=.508,(pin_a,pin_b,orientation)
print("Raw USB2 actual orientation paths (planar mm, transitions):",orientation)
# Sample the actual adjacent filled reference on both external layers.
# Non-ground plated transition neighborhoods remain separate SI gates.
for port in ("1","2"):
    net=b.FindFootprintByReference("U10").FindPadByNumber(port).GetNetCode()
    good=excluded=0
    nonground=[v.GetPosition() for v in vias if v.GetNetname()!="/GND"]
    for t in b.GetTracks():
        if isinstance(t,p.PCB_VIA) or t.GetNetCode()!=net:continue
        a,z=t.GetStart(),t.GetEnd();d=math.hypot(z.x-a.x,z.y-a.y)
        if not d:continue
        nx,ny=-(z.y-a.y)/d,(z.x-a.x)/d
        fill=zones[p.In1_Cu if t.GetLayer()==p.F_Cu else p.In2_Cu].GetFilledPolysList(p.In1_Cu if t.GetLayer()==p.F_Cu else p.In2_Cu)
        samples=math.ceil(d/p.FromMM(.025))
        for i in range(samples+1):
            x,y=a.x+(z.x-a.x)*i/samples,a.y+(z.y-a.y)*i/samples
            if any((x-q.x)**2+(y-q.y)**2<p.FromMM(.85)**2 for q in nonground):
                excluded+=1;continue
            good+=1
            for side in (-1,0,1):
                m=p.FromMM(.125/2+.10)*side
                assert fill.Contains(p.VECTOR2I(round(x+m*nx),round(y+m*ny))),("raw USB2 reference",port,x,y)
    assert good>0
    print("Raw USB2",port,"adjacent-plane samples",good,"clear",excluded,"near transition")

print("Protected USB2, complete connector raw data/CC and sense-only VBUS paths verified; physical qualification remains open.")
expect("U6","1",[("U6","1"),("U6","6"),("J3","98")])
expect("U6","3",[("U6","3"),("R27","2"),("R28","1"),("C32","1")])
expect("U6","4",[("U6","4"),("R29","2"),("R30","1"),("C33","1")])
assert connected("U6","5")==connected("U1","3")
assert not (Counter([("U6","2"),("R26","2"),("R28","2"),("R30","2"),
                    ("C31","2"),("C32","2"),("C33","2")])-gnd)
for pin,ref in (("9","R10"),("2","R11")):
    expect("J2",pin,[("J2",pin),(ref,"1")])
expect("J3","37",[("J3","37"),("R12","1")])
print("Actual remote VBUS detector and module-side PCIe controls verified; no positive power net join.")
expect("R1","2",[("R1","2"),("J1","78"),("C44","1"),("U9","7"),("R34","1")])
expect("U1","5",[("U1","5"),("R7","2"),("J3","35")])
assert not (Counter([("C44","2")])-gnd)
print("Exact module 3.3 V rail and GPIO reference strap remain distinct from each other and from SSD/USB power.")

# Native module interface and external low-speed routes.  No schematic-only
# claim: every named endpoint participates in its expected copper component.
for start, endpoints in (
    (("U1","6"), (("U1","6"),("J1","35"))),
    (("U1","7"), (("U1","7"),("J1","36"))),
    (("U10","9"), (("U10","9"),("R47","2"),("R48","1"))),
    (("R48","2"), (("R48","2"),("J1","46"))),
    (("R2","1"), (("R2","1"),("J3","53"))),
    (("R37","1"), (("R37","1"),("J1","21"))),
    (("R38","1"), (("R38","1"),("J1","28"))),
):
    expect(*start,endpoints)
module_ground=Counter((ref, a.GetNumber()) for ref in ("J1","J2","J3")
                      for a in b.FindFootprintByReference(ref).Pads()
                      if a.GetNetname()=="/GND")
assert not (module_ground-gnd), module_ground-gnd
assert ("TP3","1") in gnd and ("R2","2") in gnd
print("All module ground contacts and service ground, BOM strap, CC I2C/IRQ/fault, OLED logic/reset and two status LED controls physically wired.")

for pin,ref in (("55","TP4"),("51","TP5"),("93","TP6"),("99","TP8")):
    expect("J1",pin,[("J1",pin),(ref,"1")])
    net=b.FindFootprintByReference("J1").FindPadByNumber(pin).GetNetCode()
    signal=[t for t in b.GetTracks() if t.GetNetCode()==net]
    assert sum(isinstance(t,p.PCB_VIA) for t in signal)==1
    length=sum(p.ToMM(t.GetLength()) for t in signal if not isinstance(t,p.PCB_VIA))
    print(ref,"internal service trace",round(length,3),"mm; one ordinary via")
for ref,x in (("TP3",44),("TP4",35),("TP5",39),("TP6",20),("TP7",27),("TP8",16),("TP9",31)):
    f=b.FindFootprintByReference(ref)
    assert f.GetLayer()==p.B_Cu and f.GetPosition()==p.VECTOR2I(p.FromMM(100+x),p.FromMM(101.5))
