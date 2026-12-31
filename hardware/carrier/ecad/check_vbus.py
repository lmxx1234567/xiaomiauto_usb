"""Analytical screen for sense-only VBUS; not a hardware or USB compliance test."""
from itertools import product
from math import log

# TLV6700 SNVSAV2B: thresholds over -40..125 C and 1.8..18 V.
# 1% thick-film resistors plus independent 100 ppm/C over 100 C;
# conservative independent ±2% resistance and ±25 nA input bias.
def corners(rtop,rbot,vmin,vmax):
    values=[
        v*(1+rt/rb)+ib*rt
        for rt,rb,v,ib in product((.98*rtop,1.02*rtop),(.98*rbot,1.02*rbot),
                                (vmin,vmax),(-25e-9,+25e-9))
    ]
    return min(values),max(values)

uv_rise=corners(91e3,10e3,.396,.404)
uv_fall=corners(91e3,10e3,.387,.400)
ov_rise=corners(133e3,10e3,.396,.404)
ov_fall=corners(133e3,10e3,.387,.400)
for name,x in (("UV rising",uv_rise),("UV falling",uv_fall),("OV rising",ov_rise),("OV falling",ov_fall)):
    print(f"{name:10s} protected-sense threshold {x[0]:.3f}..{x[1]:.3f} V")
# Screen the actual circuit rather than assuming the FUSB input current.
# 4.45 V is an engineering bench lower-bound target, not a universal USB
# guarantee. Use up to 10 mV reserved loss through protection switch/trace.
lower=4.45-.010
total_max=(lower-max(uv_rise[1],4.0))/(120*1.02)
passives=max(uv_rise[1],4.0)*(1/(.98*10e3)+1/(.98*101e3)+1/(.98*143e3))
print(f"At 4.45 V input, remaining FUSB sense-load budget {1000*(total_max-passives):.3f} mA; MUST measure.")
assert total_max>passives and ov_fall[0]>5.25
# Series resistor fault only: downstream sense short, U5 protected output
# remains below static OVP maximum. Not a transient/fault qualification.
i=5.99/(120*.98)
w=5.99*i
rating85=.5*(155-85)/(155-70)
print(f"Static downstream short screen {i*1000:.2f} mA / {w:.3f} W against {rating85:.3f} W at 85 C (vendor derating).")
assert w<rating85
# Conservative passive discharge screen: 2.2uF + 10% and +15% temperature
# increases, 10k bleed + series resistance, no active load/leakage.
t=(2.2e-6*1.10*1.15)*(10200+122.4)*log(5.99/.8)
print(f"OVP node passive RC to 0.8 V: {t*1e3:.1f} ms (component-screen estimate; actual DET and FUSB timing required).")
assert t<.1
# Existing module pull-up is 4.7k +/-5%; internal 40k pulldown is nominal.
# Approximate low sink (0.25 V VOL) at upper 3.3 V rail sensitivity.
sink=(3.3*1.05-.25)/(4700*.95)
print(f"DET sink current upper screen {1000*sink:.3f} mA; module logic thresholds and power-off leakage not established.")
assert sink<.003
