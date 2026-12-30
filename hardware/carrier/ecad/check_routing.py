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

expect("U4","1",[("U4","1"),("C22","1"),("C23","1"),("C24","1")])
expect("U4","2",[("U4","2"),("L2","1")])
expect("U4","5",[("U4","5"),("R21","1")])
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
print("Actual local copper:",len(list(b.GetTracks()))-len(vias),"segments,",len(vias),"standard vias, two contiguous inner GND plane fills; SSD and UI copper endpoints independently verified.")
