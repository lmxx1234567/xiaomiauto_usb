"""DC screening of the routed 3.3 V and 5 V rails, using the saved PCB geometry.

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
def node(layer,v):
    return (layer,v.x,v.y)

def pad(net,ref,num):
    a=b.FindFootprintByReference(ref).FindPadByNumber(num)
    assert a.GetNetname()==net,(net,ref,num,a.GetNetname())
    return node(p.B_Cu if a.IsOnLayer(p.B_Cu) else p.F_Cu,a.GetPosition())

def model(net,source,sinks):
    """Return a function mapping sink currents to pad-center voltage drops."""
    edges=[]
    points=defaultdict(set)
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
    # Split centreline segments at exact T junctions and pad centres.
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
    assert all(s in index for s in sinks)
    G=np.zeros((len(nodes),len(nodes)))
    for a,d,R in edges:
        for x,y in ((a,d),(d,a)):
            if x==source:continue
            G[index[x],index[x]]+=1/R
            if y!=source:G[index[x],index[y]]-=1/R
    def solve(currents):
        I=np.zeros(len(nodes))
        for s,current in zip(sinks,currents):I[index[s]]+=current
        v=np.linalg.solve(G,I)
        residual=np.max(np.abs(G@v-I))
        assert residual<1e-8,(net,residual)
        return [v[index[s]] for s in sinks]
    return solve

net="/3V3_PCIE"
source=pad(net,"L2","2")
sinks=[pad(net,"J5",n) for n in ("2","4","12","14","16","18","70","72","74")]
cap=pad(net,"C26","1")
solve=model(net,source,[cap,*sinks])
for current in (1.,2.,3.,4.):
    output,*pin_drop=solve([0]+[current/len(sinks)]*len(sinks))
    print(f"{current:.0f} A equally shared: output cap {output*1000:.2f} mV, "
          f"socket pins {min(pin_drop)*1000:.2f}–{max(pin_drop)*1000:.2f} mV")
    if current==4:
        worst=0
        for i in range(len(sinks)):
            load=[0.]*(len(sinks)+1);load[i+1]=current
            worst=max(worst,solve(load)[i+1])
        print(f"4 A all through one pin (non-operational upper screen): {worst*1000:.2f} mV")
        assert max(pin_drop)<.15, "Copper-only voltage drop excessive"

raw="/EVT_5V_RAW"; protected="/SYS_5V_PROTECTED"; module="/+5V_INPUT"
raw_drop=model(raw,pad(raw,"TP1","1"),[pad(raw,"U2","5")])
protected_drop=model(protected,pad(protected,"U2","6"),
                     [pad(protected,"U3","5"),pad(protected,"U4","1"),
                      pad(protected,"U7","1"),pad(protected,"U8","1")])
modpins=[pad(module,"J1",str(n)) for n in (77,79,81,83,85,87)]
module_drop=model(module,pad(module,"U3","6"),modpins)
# These are deliberately separated hypothetical DC load points, not actual
# SSD/module measurements. Limit settings are nominal, not source ratings.
# 50 mA on each display LDO is a conservative screen; they are normally off.
for total,mod in ((1.5,.7),(3.,1.),(4.,1.3)):
    aux=.05
    buck=total-mod-2*aux
    raw_v=raw_drop([total])[0]
    som_v,buck_v,*oled_v=protected_drop([mod,buck,aux,aux])
    pins=module_drop([mod/len(modpins)]*len(modpins))
    # 45 mOhm max R_on screen for each independent eFuse, additive.
    pin_total=raw_v+som_v+max(pins)+.045*(total+mod)
    print(f"5 V {total:.1f} A total / {mod:.1f} A SoM: RAW {raw_v*1000:.2f} mV, "
          f"protected-to-SoM {som_v*1000:.2f} mV, protected-to-buck {buck_v*1000:.2f} mV, "
          f"SoM rail {min(pins)*1000:.2f}–{max(pins)*1000:.2f} mV; "
          f"5.03 V minus positive copper and two eFuses = {5.03-pin_total:.3f} V at worst SoM pin.")
print("Excluded ground return, real barrel and pad spreading, connector/cable, component and thermal "
      "tolerances, load transients and current sharing; compare actual module minimum and measure.")

# Small-signal module-generated rail, worst single source pin screen.
# The two real module supply contacts are wired in parallel. Use deliberately
# separated hypothetical point loads until the module regulator envelope and
# attached circuit currents are independently established.
name="/VCC_3V3_S0"
sinks=[pad(name,r,pin) for r,pin in (("U10","10"),("U1","3"),("U6","5"),("R1","1"))]
f=model(name,pad(name,"J1","84"),sinks)
for load in (.005,.02,.05):
    drops=f([load]*len(sinks))
    print("Module 3.3V copper-only, hypothetical %.0f mA at each of protector/controller/window/strap (single source pin):"% (load*1000),
          [round(v*1000,3) for v in drops],"mV")
name="/GPIO_VREF"
sinks=[pad(name,r,pin) for r,pin in (("J1","78"),("U9","7"),("R34","1"))]
f=model(name,pad(name,"R1","2"),sinks)
for load in (.001,.01,.025):
    drops=f([load,load,.00033])
    print("GPIO reference copper-only, hypothetical %.0f mA each module/translator + 0.33 mA pull-up:"%(load*1000),
          [round(v*1000,3) for v in drops],"mV")
print("Small-signal screens omit conductor return/contact, R1 resistance, actual regulator rating, hot current, GPIO switching and startup loads.")
