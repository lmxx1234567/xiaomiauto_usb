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
expect("Q1","1",[("Q1","1"),("R32","2"),("R33","1")])
expect("Q1","3",[("Q1","3"),("R17","1")])
expect("J3","92",[("J3","92"),("R33","2")])
expect("U4","5",[("U4","5"),("R21","1"),("J3","76")])
expect("U4","2",[("U4","2"),("L2","1")])
expect("U4","6",[("U4","6"),("R22","2"),("R23","1"),("C25","2")])
expect("L2","2",[(ref,"1" if ref!="L2" else "2")
                 for ref in ("L2","C26","C27","R22","C25","C11","C12","C13")]
       +[("J5",n) for n in ("2","4","12","14","16","18","70","72","74")])
expect("R35","1",[("R35","1"),("R34","2"),("C34","1")])
expect("R35","2",[("R35","2"),("D6","1"),("SW1","1"),("SW1","1")])
for r,d in (("R36","D7"),("R37","D8"),("R38","D9")):
    expect(r,"2",[(r,"2"),(d,"2")])
gnd=connected("U4","3")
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
    assert z.GetFilledArea()/p.FromMM(1)**2>6300
vias=[t for t in b.GetTracks() if isinstance(t,p.PCB_VIA)]
assert vias and all(v.GetDrillValue()==p.FromMM(.3) and v.GetWidth(p.F_Cu)==p.FromMM(.6) for v in vias)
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
print("Actual local copper:",len(list(b.GetTracks()))-len(vias),"segments,",len(vias),"standard vias, two contiguous inner GND plane fills; input/eFuse/SoM/SSD/display-supply/UI endpoints independently verified.")

# First native high-speed launch segments; endpoints, width, length and
# the actual filled L2 reference beneath each trace are checked independently.
# The far sides of the series components are not yet wired.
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
