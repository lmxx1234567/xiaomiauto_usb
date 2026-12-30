"""DC screening of the routed 3.3 V rail, using the saved PCB geometry.

Linear resistor approximation, including copper resistivity at 85 C and
assumed 20 um plated via barrel. Excludes pad spreading, AC transient,
ground return, connector contact resistance and regulator tolerance.
Not a validated current rating or field/thermal simulation.
"""
from pathlib import Path
from collections import defaultdict
import math
import numpy as np
import pcbnew as p

b=p.LoadBoard(str(Path(__file__).with_name("carrier.kicad_pcb")))
rho=0.01724*(1+0.00393*(85-20)) # ohm mm^2 / m
edges=[]
points=defaultdict(set)
net="/3V3_PCIE"
def node(layer,v):
    return (layer,v.x,v.y)
def pad(ref,num):
    a=b.FindFootprintByReference(ref).FindPadByNumber(num)
    assert a.GetNetname()==net
    return node(p.B_Cu if a.IsOnLayer(p.B_Cu) else p.F_Cu,a.GetPosition())
source=pad("L2","2")
sinks=[pad("J5",n) for n in ("2","4","12","14","16","18","70","72","74")]
cap=pad("C26","1")
tracks=[]
for t in b.GetTracks():
    if t.GetNetname()!=net:continue
    if isinstance(t,p.PCB_VIA):
        a,d=node(p.F_Cu,t.GetPosition()),node(p.B_Cu,t.GetPosition())
        for q in (a,d):points[q[0]].add(q)
        barrel_area=math.pi*p.ToMM(t.GetDrillValue())*.020
        edges.append((a,d,rho*1.5642/1000/barrel_area))
    else:
        a,d=node(t.GetLayer(),t.GetStart()),node(t.GetLayer(),t.GetEnd())
        points[a[0]].update((a,d))
        tracks.append((a,d,p.ToMM(t.GetWidth())))
# Split centreline segments at exact T junctions and pad centres; no assumed
# current through an unrelated trace or ideal parallel layer.
for a,d,w in tracks:
    dx,dy=d[1]-a[1],d[2]-a[2]
    v2=dx*dx+dy*dy
    def inside(q):
        x,y=q[1]-a[1],q[2]-a[2]
        return x*dy==y*dx and 0<=x*dx+y*dy<=v2
    chain=sorted((q for q in points[a[0]] if inside(q)),
                 key=lambda q:(q[1]-a[1])*dx+(q[2]-a[2])*dy)
    for x,y in zip(chain,chain[1:]):
        length=math.hypot(y[1]-x[1],y[2]-x[2])/1e6
        edges.append((x,y,rho*length/1000/(w*.035)))
nodes=sorted({q for a,d,_ in edges for q in (a,d)}-{source})
index={q:i for i,q in enumerate(nodes)}
assert all(s in index for s in sinks) and cap in index
G=np.zeros((len(nodes),len(nodes)))
for a,d,R in edges:
    for x,y in ((a,d),(d,a)):
        if x==source:continue
        G[index[x],index[x]]+=1/R
        if y!=source:G[index[x],index[y]]-=1/R
for current in (1.,2.,3.,4.):
    I=np.zeros(len(nodes))
    for s in sinks:I[index[s]]+=current/len(sinks)
    v=np.linalg.solve(G,I) # voltage drop relative to inductor output
    pin_drop=[v[index[s]] for s in sinks]
    print(f"{current:.0f} A equally shared: output cap {v[index[cap]]*1000:.2f} mV, "
          f"socket pins {min(pin_drop)*1000:.2f}–{max(pin_drop)*1000:.2f} mV")
    if current==4:
        worst=0
        for s in sinks:
            load=np.zeros(len(nodes));load[index[s]]=current
            drop=np.linalg.solve(G,load)[index[s]]
            worst=max(worst,drop)
        print(f"4 A all through one pin (non-operational upper screen): {worst*1000:.2f} mV")
        assert max(pin_drop)<.15, "Copper-only voltage drop excessive"
