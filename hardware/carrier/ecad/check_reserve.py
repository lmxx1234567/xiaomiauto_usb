"""Constant-power reserve and input authorization sensitivity, not qualification.

Cell envelope/ESR values are manufacturer data; charge setpoints, limits,
efficiencies and ageing scenarios are explicit engineering assumptions.
No candidate is an approved BOM or a measured vehicle load.
"""
import math

# voltage at load-side input of boost converter, not open-circuit voltage.
def ride_through(cap, esr, charge, watts, *, eta=.85, uv=1.8, amps=5.):
    """Integrate series-R, constant-power discharge until input limit/UVLO."""
    pin=watts/eta
    vt=max(uv,pin/amps,math.sqrt(esr*pin))
    # Stable high-voltage solution I = 2P/(V+sqrt(V²-4RP)).
    # Include the maximum power threshold as well as the terminal cutoff.
    stop=vt+esr*pin/vt
    if charge<=stop:
        return 0.,stop
    # t = C * integral(dV/I). Closed-form primitive; no timestep dependence.
    def primitive(v):
        a=4*esr*pin
        if not a:
            return v*v
        root=math.sqrt(max(0.,v*v-a))
        return .5*(v*v+v*root-a*math.log(v+root))
    return cap*(primitive(charge)-primitive(stop))/(2*pin),stop

# Nominal maximum cylindrical body dimensions, not bent leads/retention.
# Eaton TV data sheet 10554; HV data sheet and product-aid max 2.1 V at 85C.
# One cell avoids a balancer. Each 2-cell stack must use independent cell
# voltage monitoring and protection. No cell may be exposed on removal.
cells=[
    ("HV0830-2R7605-R x2",2,6.,.040,2.0,8.5,31.0),
    ("TV0820-3R0335-R x2",2,3.3,.075,2.3,8.5,21.0),
    ("TV1625-3R0256-R x1",1,25.,.018,2.3,16.5,28.9),
    ("TV1625-3R0256-R x2",2,25.,.018,2.3,16.5,28.9),
]
for name,n,cap,esr,v,d,l in cells:
    # One row of cells in the 40x18 corner bay, allow 1 mm total minimum
    # screening clearance on both axes. Real reserve module is larger.
    fits=(l+1<=40 and n*d+1<=18) or (n*l+1<=40 and d+1<=18)
    print(name, "body-only fits with 1 mm:",fits)
    for label,cscale,rscale in [("fresh",1.,1.),("EOL sensitivity",.9*.7,2.)]:
        print(" ",label, "C stack",round(cap/n*cscale,3),"F","R",round(n*esr*rscale,3),"ohm")
        results=[]
        for w in (3.,5.,8.,10.,15.):
            t,stop=ride_through(cap/n*cscale,n*esr*rscale,n*v,w,
                                uv=1.8 if n==1 else 3.2)
            results.append(round(t,2))
        print("  seconds at 3/5/8/10/15 W",results)
        assert all(a>=b for a,b in zip(results,results[1:]))
# Resistive-free analytic and monotonic checks.
assert abs(ride_through(10,0,4,5,eta=1,uv=2,amps=10)[0]-12)<1e-9
assert ride_through(3,.2,2,10,eta=.85,uv=1.8,amps=5)[0]==0
# USB source budget: illustrative 4.45 V terminal and 90% regulator
# efficiency, 50 mA reserved always-on control. Source capability must be
# authorized by the actual source before enabling compute/charging.
for amps in (.15,.9,1.5,3.):
    output=4.45*max(0,amps-.05)*.90
    print("source",amps,"A: illustrative regulated budget",round(output,3),"W")
# Charging from a genuinely available 1W or 2W of upstream spare power:
# lower energy bound (85% charge efficiency), zero taper/leakage allowance.
for spare in (1.,2.):
    energy=.5*25*2.3**2
    print("25F single cell empty->2.3V, spare",spare,"W theoretical >= seconds",round(energy/(.85*spare),1))
