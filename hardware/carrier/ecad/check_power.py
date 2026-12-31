"""Conservative analytical screening of the independent EVT power path.

This is not SPICE, vendor characterization, or proof of measured load margin.
"""
from itertools import product
from math import sqrt

RT,RUV,ROV = 560e3,200e3,160e3
# 1% initial tolerance plus worst-case 100 ppm/K over 100 K.
# Independent extreme signs and specified input leakage; intentionally pessimistic.
ranges={"UV rise":[], "UV fall":[], "OV rise":[], "OV fall":[]}
for ft,fb,i in product((.98,1.02),(.98,1.02),(-.1e-6,.1e-6)):
    for typ,vs in [("rise",(1.183,1.223)),("fall",(1.076,1.116))]:
        for v in vs:
            for label,rb in [("UV",RUV),("OV",ROV)]:
                ranges[label+" "+typ].append(v*(1+RT*ft/(rb*fb))+i*RT*ft)
for name,vals in ranges.items():
    print(f"{name:8}: {min(vals):.3f}–{max(vals):.3f} V")
assert min(ranges["OV rise"])>5.07 and max(ranges["UV rise"])<5.03
# U3 uses a 10x lower impedance divider switched by Q1 presence gate.
# Same 2% bounds, independent input leakage, gate on-drop negligible
# at divider current but not assumed for actual board measurement.
module_uv=[]
for ft,fb,i,v in product((.98,1.02),(.98,1.02),(-.1e-6,.1e-6),(1.183,1.223)):
    module_uv.append(v*(1+56000*ft/(20000*fb))+i*56000*ft)
print(f"Module gated UV rise: {min(module_uv):.3f}–{max(module_uv):.3f} V before Q1 drop.")
# AO3401A max IDSS 5uA at 55 C; high-temperature 10uA is
# explicitly an engineering screening assumption, not a guarantee.
print(f"Module absent Q1 10uA leakage screen: UVLO <={10e-6*20400+.1e-6*20400:.3f} V; verify hot leakage.")
assert max(module_uv)<4.85
assert 10.1e-6*20400<.3
print(f"Nominal UV rise={1.2*(1+RT/RUV):.3f} V; OV rise={1.2*(1+RT/ROV):.3f} V")
print(f"Maximum reverse 5.1 V current per 560k input divider, top resistor only: {5.1/(RT*.98)*1e6:.2f} uA.")
# TI Eq.17 typ coefficient. The 1.34 A branch is a provisional limit,
# not guaranteed 1.8 A connector capacity, nor instantaneous trip.
main_i=3334/750
som_i=3334/2490
print(f"Nominal eFuse current settings: main {main_i:.3f} A; module {som_i:.3f} A.")
print("Main 750-ohm table 6.5 specified 3.96–4.84 A before resistor tolerance.")
print("Conservative module screen +/-15% and resistor 2%:",round(som_i*.85/1.02,3),round(som_i*1.15/.98,3),"A")
# Assuming both eFuses have max 45 milliohm on-resistance. Additional
# connector, cable, PCB and temperature losses still need measurement.
for total,som in ((3.0,1.0),(4.0,1.3),(4.5,1.34)):
    drop=.045*(total+som)
    print(f"Two path FET drop {total:.2f}/{som:.2f} A: {drop:.3f} V; module at 5.03 V {5.03-drop:.3f} V before other losses.")
# See TPS564252 Table 8-2: 3.3 uH, 22–88 uF output nominal.
vout=.6*(1+45.3/10)
print("SSD feedback voltage nominal",vout,"V; 0.1%+25ppm/K resistors, Vref 0.591–0.609 V corner:",round(.591*(1+45.3*.9965/(10*1.0035)),3),round(.609*(1+45.3*1.0035/(10*.9965)),3),"V")
for vin in (4.6,5.1,5.7):
    ripple=vout*(1-vout/vin)/(3.3e-6*.8*600e3)
    print(f"SSD buck at VIN {vin:.1f} V, nominal fSW, L -20%: ripple {ripple:.3f} A, peak at 4 A {4+ripple/2:.3f} A, rms {sqrt(16+ripple*ripple/12):.3f} A.")
print("No current-time/temp/loop-stability, supply transient, impedance or vehicle qualification is implied.")
