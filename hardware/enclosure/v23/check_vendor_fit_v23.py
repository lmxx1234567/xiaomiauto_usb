#!/usr/bin/env python3
"""V2.3 CAD assembly check. Vendor STEP exact revision; hardware envelopes nominal.
Usage: python check_vendor_fit_v23.py '/path/Radxa CM4 IO V1.10.stp' exports
"""
import sys
import math
from pathlib import Path
import cadquery as cq
from enclosure_v23 import (
    L,W,H,LID_T,BOARD_HOLES,LID_HOLES,PCB_Z,OFFSET,WASHER_T,BOSS_TOP,
    BASE_WASHER_D,BASE_WASHER_T,POST_L,POST_Z,POST_AF,PAD_TOP,
    LID_WASHER_D,LID_WASHER_T,FOOT_CENTRES,FOOT_H,FOOT_D,cyl,
    SUPPORT_CENTRES,SUPPORT_D,SUPPORT_TOP,SUPPORT_GAP
)

def overlap(a,b):
    return all(getattr(a,d+"min")<getattr(b,d+"max")-1e-4 and getattr(b,d+"min")<getattr(a,d+"max")-1e-4 for d in "xyz")

def annulus(x,y,z,od,id_,t):
    return cyl(x,y,z,od/2,t).cut(cyl(x,y,z-.1,id_/2,t+.2))

def check_intersections(obj,objects):
    bb=obj.BoundingBox();hits=[]
    for i,s in enumerate(objects):
        if overlap(s.BoundingBox(),bb):
            v=s.intersect(obj).Volume()
            if v>.01:hits.append((i,round(v,4)))
    return hits

def corner_hardware(x,y):
    # Conservative circular post envelope (across corners of SW5.5 hex);
    # hollow/threaded interiors omitted in collision envelopes. Actual post
    # is open-ended female-female, the overlapping screw shanks are intended.
    post=cyl(x,y,POST_Z,POST_AF/math.sqrt(3),POST_L)
    # Optional nonstructural insulation sleeve envelope; 1 mm short of ends.
    sleeve=cyl(x,y,POST_Z+.5,3.75,POST_L-1.)
    lower=annulus(x,y,-BASE_WASHER_T,BASE_WASHER_D,3.2,BASE_WASHER_T)
    upper=annulus(x,y,PAD_TOP,BASE_WASHER_D,3.2,BASE_WASHER_T)
    underlid=annulus(x,y,POST_Z+POST_L,LID_WASHER_D,3.2,LID_WASHER_T)
    abovelid=annulus(x,y,H,LID_WASHER_D,3.2,LID_WASHER_T)
    # Candidate standard M3 pan head, conservative head OD 6, head height 2.4.
    # Bottom shank goes from below floor up into post by 5 mm.
    bs=cyl(x,y,-BASE_WASHER_T,1.5,10.)
    bh=cyl(x,y,-BASE_WASHER_T-2.4,3.,2.4)
    ts=cyl(x,y,H+LID_WASHER_T-10.,1.5,10.)
    th=cyl(x,y,H+LID_WASHER_T,3.,2.4)
    return [post,sleeve,lower,upper,underlid,abovelid,bs,bh,ts,th]

def bearing_area(part,x,y,z,od):
    # Sample just inside the bearing plane; remove intended Ø3.4 bore.
    t=.02
    probe=annulus(x,y,z,od,3.4,t)
    return part.intersect(probe).Volume()/t

out=Path(sys.argv[2] if len(sys.argv)>2 else "exports_v23")
traypart=cq.importers.importStep(str(out/"cm4_io_v23_tray.step")).val()
lidpart=cq.importers.importStep(str(out/"cm4_io_v23_lid.step")).val().rotate((0,0,0),(1,0,0),180).translate((0,W,H))
board=cq.importers.importStep(sys.argv[1]).val()
carrier=[s.translate(cq.Vector(OFFSET[0]+3.5,OFFSET[1]+3.5,PCB_Z)) for s in board.Solids()]
fail=[]
for name,obj in (("V2.3 tray",traypart),("V2.3 installed lid",lidpart)):
    hits=check_intersections(obj,carrier)
    print(name,"vs",len(carrier),"bare carrier solids:",hits if hits else "clear")
    fail+=hits
# Verify the four retained M2.5 hardware stacks individually. Check all
# underside components under each passive stop through the nominal air gap.
# Intended contact is only on the PCB bare mounting-hole land, not any parts.
pcb_index=max(range(len(carrier)),key=lambda i:carrier[i].Volume())
pcb=carrier[pcb_index]
print("PCB reference solid index",pcb_index,"bbox",[(d,getattr(pcb.BoundingBox(),d+"min"),getattr(pcb.BoundingBox(),d+"max")) for d in "xyz"])
# Largest solid is full-size carrier board geometry and may include raised features.
# Identify by footprint and bottom datum, not the full solid z extent.
assert pcb.BoundingBox().xlen>159 and pcb.BoundingBox().ylen>89 and abs(pcb.BoundingBox().zmin-PCB_Z)<.05
components=[s for i,s in enumerate(carrier) if i!=pcb_index]
for x,y in SUPPORT_CENTRES:
    # Check possible contact envelope from stop top up to PCB bottom + .05;
    # any component here is unacceptable, even with board bent downward.
    probe=cyl(x,y,SUPPORT_TOP-.02,SUPPORT_D/2,PCB_Z-SUPPORT_TOP+.07)
    hits=check_intersections(probe,components)
    area=pcb.intersect(cyl(x,y,PCB_Z+.01,SUPPORT_D/2,.02)).Volume()/.02
    print(f"Passive support ({x},{y}) component keepout: {hits or 'clear'}, PCB supporting area {area:.3f} mm^2; nominal gap {SUPPORT_GAP:.3f}")
    if hits or area<10.: fail.append(("passive support",x,y,hits,area))

board_hardware=[]
for x,y in BOARD_HOLES:
    board_hardware += [
        annulus(x,y,BOSS_TOP,5.,2.7,WASHER_T),
        annulus(x,y,PCB_Z+1.6,5.,2.7,.5),
        cyl(x,y,PCB_Z+2.1-6.,1.25,6.),
        cyl(x,y,PCB_Z+2.1,2.35,2.),
        cyl(x,y,BOSS_TOP-4.,2.3,4.)
    ]
# Existing M2.5 nominal hardware has intended insert/printed boss overlap.
# Only intersections with actual board components matter here; verify the
# shaft fits through the PCB and insulation lands on bare annulus.
for n,(x,y) in enumerate(BOARD_HOLES,1):
    stack=board_hardware[(n-1)*5:n*5]
    hits=check_intersections(cq.Compound.makeCompound(stack),carrier)
    print(f"Mount {n} nominal M2.5 washer/screw/insert vs board:",hits or "clear")
    fail+=hits
for n,(x,y) in enumerate(LID_HOLES,1):
    hw=corner_hardware(x,y)
    compound=cq.Compound.makeCompound(hw)
    hits=check_intersections(compound,carrier)
    print("Corner",n,"post, washers, fasteners, optional Ø7.5 sleeve vs bare board:",hits if hits else "clear")
    fail+=hits
    hit_board_hardware=check_intersections(compound,board_hardware)
    print("Corner",n,"vs four board hardware stacks:",hit_board_hardware if hit_board_hardware else "clear")
    fail+=hit_board_hardware
    hit_print=check_intersections(compound,[traypart,lidpart])
    print("Corner",n,"hardware vs tray/lid:",hit_print if hit_print else "clear")
    fail+=hit_print
    expected=math.pi*((BASE_WASHER_D/2)**2-1.7**2)
    bottom=bearing_area(traypart,x,y,.005,BASE_WASHER_D)
    top=bearing_area(traypart,x,y,PAD_TOP-.025,BASE_WASHER_D)
    print(f"Corner {n} pad bearing {bottom:.3f}/{top:.3f} / nominal {expected:.3f} mm^2 (lower/upper/full annulus outside bore)")
    if min(bottom,top)<expected*.995: fail.append(("bearing area",n))
    lid_expected=math.pi*((LID_WASHER_D/2)**2-1.7**2)
    lower_lid=bearing_area(lidpart,x,y,H-PAD_TOP+.005,LID_WASHER_D)
    upper_lid=bearing_area(lidpart,x,y,H-.025,LID_WASHER_D)
    print(f"Corner {n} lid bearing {lower_lid:.3f}/{upper_lid:.3f} / nominal {lid_expected:.3f} mm^2")
    if min(lower_lid,upper_lid)<lid_expected*.995: fail.append(("lid bearing",n))
    dist=min(math.hypot(x-a,y-b) for a,b in FOOT_CENTRES)
    radial_clearance=dist-BASE_WASHER_D/2-FOOT_D/2
    vertical_clearance=FOOT_H-BASE_WASHER_T-2.4
    print(f"Corner {n} foot/washer edge clearance {radial_clearance:.3f} mm; head/table clearance {vertical_clearance:.3f} mm nominal")
    if min(radial_clearance,vertical_clearance)<=0: fail.append(("feet",n))
print("Nominal thread overlap base/lid mm:",10-2*BASE_WASHER_T-PAD_TOP,10-2*LID_WASHER_T-PAD_TOP)
print("Unexpected interference/bearing failures:",fail)
assert not fail
