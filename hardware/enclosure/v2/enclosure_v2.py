#!/usr/bin/env python3
"""CM4 IO V1.10 bench-only tray V2. Dimensions mm, no physical qualification."""
import argparse
import json
import math
from pathlib import Path
import cadquery as cq

L,W,H=176.0,106.0,34.0
R=6.0
FLOOR=2.0
LID_T=1.8
RIB_W=2.2
RIB_H=2.6
PCB_Z=7.8
WASHER_T=0.6
BOSS_TOP=PCB_Z-WASHER_T
BOSS_D=8.2
TOWER_D=8.4
OFFSET=(8.0,9.0)
HOLES=[(3.50,3.50),(3.49,52.53),(11.00,8.03),(11.00,77.03),(61.50,3.53),(61.50,52.53),(145.00,8.03),(145.00,77.04)]
BOARD_HOLES=[(x+OFFSET[0],y+OFFSET[1]) for x,y in HOLES]
LID_HOLES=[(5.,5.),(171.,5.),(5.,101.),(171.,101.)]
RIB_X=(24.,48.,72.,96.,120.,144.)
RIB_Y=(31.,55.,79.)
# CNC Kitchen dimensional family, M2.5x4 and M3x5.7. Finished hole 4.0,
# FDM coupon provides 4.0 to 4.4 CAD hole; choose calibrated diameter.
INSERT_DIA=4.2
BOARD_INSERT_L=4.
LID_INSERT_L=5.7
BOARD_INSERT_OUTER=4.6
LID_INSERT_OUTER=4.6
RIB_CLEARANCE=1.15

def solid(wp):
    return wp.val()

def rounded_rect(l,w,t,r,x=0,y=0,z=0):
    return (cq.Workplane("XY").box(l,w,t,centered=(False,False,False))
        .edges("|Z").fillet(r).translate((x,y,z)).val())

def cyl(x,y,z,r,h):
    return cq.Workplane("XY").center(x,y).circle(r).extrude(h).translate((0,0,z)).val()

def capsule(x,y,z,l,w,h,angle=0):
    return cq.Workplane("XY").center(x,y).slot2D(l,w,angle=angle).extrude(h).translate((0,0,z)).val()

def fuse(shapes):
    return shapes[0].fuse(*shapes[1:]).clean()

def segment_distance(px,py,x,y,l,w):
    # Horizontal capsule straight central line length l-w.
    dx=max(0.,abs(px-x)-(l-w)/2)
    return math.hypot(dx,py-y)

def vent_specs(lid=False):
    """Capsule pattern with integral keepouts, solid cross-ribs and rounded corners."""
    specs=[]
    if lid:
        # Three louvers per rib cell, finer pitch near the grille borders.
        # No sharp rectangular notches; all throats have radiused ends.
        for ix,x in enumerate((12.,36.,60.,84.,108.,132.,156.)):
            for iy,cy in enumerate((9.,18.,25.,36.5,43.,49.5,60.5,67.,73.5,84.5,91.,98.)):
                l=12. if ix==0 else (16. if (ix+iy)%2 else 18.)
                w=4.5
                if min(x-l/2,L-x-l/2,cy-w/2,W-cy-w/2)<5.: continue
                if any(abs(x-rx)<l/2+RIB_W/2+RIB_CLEARANCE for rx in RIB_X): continue
                if any(abs(cy-ry)<w/2+RIB_W/2+RIB_CLEARANCE for ry in RIB_Y): continue
                if any(segment_distance(a,b,x,cy,l,w)<w/2+TOWER_D/2+1.7 for a,b in LID_HOLES): continue
                specs.append((x,cy,l,w))
        return specs
    # Each cell has two smooth elongated vents. Alternating length gives an
    # intentional repeated rhythm while protecting load-transfer material.
    cell_x=(12.,36.,60.,84.,108.,132.,156.,168.)
    cell_y=(12.,43.,67.,90.)
    for ix,x in enumerate(cell_x):
        for iy,y in enumerate(cell_y):
            for j,dy in enumerate((-5.,5.)):
                cy=y+dy
                l=16. if (ix+iy+j)%2 else 18.
                if x==168.: l=9.
                w=4.8
                # Room for continuous perimeter rail and all crossing ribs.
                if min(x-l/2,L-x-l/2,cy-w/2,W-cy-w/2)<5.0:
                    continue
                if any(abs(x-rx)<l/2+RIB_W/2+RIB_CLEARANCE for rx in RIB_X):
                    continue
                if any(abs(cy-ry)<w/2+RIB_W/2+RIB_CLEARANCE for ry in RIB_Y):
                    continue
                centers=[(a,b,TOWER_D/2+1.5) for a,b in LID_HOLES]
                if not lid:
                    centers += [(a,b,BOSS_D/2+1.4) for a,b in BOARD_HOLES]
                if any(segment_distance(a,b,x,cy,l,w)<w/2+rr for a,b,rr in centers):
                    continue
                specs.append((x,cy,l,w))
    return specs

def ventilated_plate(t, specs):
    plate=rounded_rect(L,W,t,R)
    holes=[capsule(x,y,-1,l,w,t+2) for x,y,l,w in specs]
    plate=plate.cut(*holes).clean()
    # Chamfer all upper/lower planar-perimeter edges, including vents.
    # This makes every touched edge smooth without fragile tiny ligaments.
    wp=cq.Workplane(obj=plate)
    wp=wp.faces(">Z").edges().chamfer(.28)
    wp=wp.faces("<Z").edges().chamfer(.28)
    return wp.val()

def soften_top(part,r):
    return cq.Workplane(obj=part).faces(">Z").edges().fillet(r).val()

def grid(t,h,specs):
    pieces=[]
    # Ribs are continuous strips with capsule ends, clear of all vent throats.
    for x in RIB_X:
        pieces.append(soften_top(capsule(x,W/2,t-.13,W-6,RIB_W,h+.13,90),.4))
    for y in RIB_Y:
        pieces.append(soften_top(capsule(L/2,y,t-.13,L-6,RIB_W,h+.13),.4))
    # Preserve the first/last row attachments with a rounded perimeter beam.
    # Continuous rail top at t+h: low enough for under-board components and
    # cable overhang; no tall connector-obstructing wall.
    rail=rounded_rect(L,W,h+.13,R,z=t-.13)
    interior=rounded_rect(L-2*2.3,W-2*2.3,h+2.,R-2.3,2.3,2.3,t-1.)
    rail=rail.cut(interior)
    pieces.append(soften_top(rail,.45))
    return pieces

def tie(a,b,t,height=2.6,width=3.):
    x,y=a; u,v=b
    d=math.hypot(u-x,v-y)
    return soften_top(capsule((x+u)/2,(y+v)/2,t-.15,d+width,width,height+.15,math.degrees(math.atan2(v-y,u-x))),.45)

def heat_insert_bore(x,y,top,length,dia):
    """Blind insertion pocket, small entry chamfer and free thread runout.
    The cutter removes no modeled screw threads. Floor remains sealed."""
    dep=length+1.1
    straight=cyl(x,y,top-dep,dia/2,dep+.5)
    entry=(cq.Workplane("XY").workplane(offset=top-.3).center(x,y)
          .circle(dia/2).workplane(offset=.3).circle(dia/2+.3).loft(combine=True).val())
    return straight.fuse(entry).clean()

def tray(t=FLOOR, insert_d=INSERT_DIA,lid_insert_d=INSERT_DIA):
    if not 1.5 <= t <= 2.4: raise ValueError("floor candidate outside scoped range")
    if not all(4.<=d<=4.4 for d in (insert_d,lid_insert_d)): raise ValueError("use coupon range only for defined insert")
    specs=vent_specs()
    parts=[ventilated_plate(t,specs),*grid(t,RIB_H,specs)]
    # All mounting bosses are one integral solid. Lower broad foot fillet
    # via a tapered skirt: boss diameter nominal 8.2, skirt dia 10.2 below.
    for x,y in BOARD_HOLES:
        b=cyl(x,y,t-.14,BOSS_D/2,BOSS_TOP-t+.14)
        b=soften_top(b,.3)
        skirt=(cq.Workplane("XY").workplane(offset=t-.14).center(x,y)
               .circle(BOSS_D/2+1.).workplane(offset=1.3).circle(BOSS_D/2).loft(combine=True).val())
        parts.extend((b,skirt))
        # Short load path to closest rib or edge; keep clear of capsule vents.
        candidates=[(rx,y) for rx in (2.3,*RIB_X,L-2.3)]+[(x,ry) for ry in (2.3,*RIB_Y,W-2.3)]
        target=min(candidates,key=lambda p:math.hypot(p[0]-x,p[1]-y))
        parts.append(tie((x,y),target,t,height=RIB_H,width=3.2))
    for x,y in LID_HOLES:
        parts.append(cyl(x,y,t-.13,TOWER_D/2,H-LID_T-t+.13))
        # Short triangular-looking tapered base with rounded corner foot; avoid
        # adding separate unsupported hardware around the PCB or ports.
        parts.append(tie((x,y),(x,2.3 if y<W/2 else W-2.3),t,height=8.0,width=3.8))
        parts.append(tie((x,y),(2.3 if x<L/2 else L-2.3,y),t,height=8.0,width=3.8))
    result=fuse(parts)
    # All ties are anchored to grid. Test clear vent throats against actual CAD.
    cuts=[heat_insert_bore(x,y,BOSS_TOP,BOARD_INSERT_L,insert_d) for x,y in BOARD_HOLES]
    cuts += [heat_insert_bore(x,y,H-LID_T,LID_INSERT_L,lid_insert_d) for x,y in LID_HOLES]
    result=result.cut(*cuts).clean()
    return result

def lid():
    specs=vent_specs(lid=True)
    # Print visible outside face on build plate; all ribs are inside.
    # Shortened perimeter accents preserve flat tower bearing surfaces
    # at the four corners. Slot/outer edges on the skin are chamfered.
    t=LID_T
    h=1.6
    ribs=[capsule(x,W/2,t-.13,W-8,RIB_W,h+.13,90) for x in RIB_X]
    ribs += [capsule(L/2,y,t-.13,L-8,RIB_W,h+.13) for y in RIB_Y]
    ribs += [capsule(L/2,y,t-.13,L-30,RIB_W,h+.13) for y in (3.8,W-3.8)]
    ribs += [capsule(x,W/2,t-.13,W-30,RIB_W,h+.13,90) for x in (3.8,L-3.8)]
    part=fuse([ventilated_plate(t,specs),*ribs])
    holes=[cyl(x,y,-1,1.7,t+5) for x,y in LID_HOLES]
    return part.cut(*holes).clean()

def lid_installed():
    return lid().rotate((0,0,0),(1,0,0),180).translate((0,W,H))

def coupon():
    # Five pilot sizes per row, board and lid insert depths respectively.
    # The left edge notch identifies 4.0/4.1/4.2/4.3/4.4 left to right; depth and
    # wall thickness match the production part. No support required.
    xspace=16.
    plate=rounded_rect(90.,32.,FLOOR,4.)
    parts=[plate]
    cuts=[]
    for j,(od,top,length) in enumerate(((BOSS_D,BOSS_TOP,BOARD_INSERT_L),(TOWER_D,9.2,LID_INSERT_L))):
        y=8.+16*j
        for i,dia in enumerate((4.,4.1,4.2,4.3,4.4)):
            x=12.+16*i
            parts.append(cyl(x,y,FLOOR-.13,od/2,top-FLOOR+.13))
            cuts.append(heat_insert_bore(x,y,top,length,dia))
    # Small edge markers at both columns, one notch for M2.5 row.
    cuts.append(cyl(0.,6.,-1,1.5,FLOOR+3))
    return fuse(parts).cut(*cuts).clean()

def describe(shape):
    bb=shape.BoundingBox()
    if not shape.isValid() or len(shape.Solids())!=1:
        raise ValueError("invalid CAD or not one connected solid")
    return {"bbox_mm":[round(bb.xlen,3),round(bb.ylen,3),round(bb.zlen,3)],"volume_mm3":round(shape.Volume(),1),"approx_filament_g_at_1.24g_cm3":round(shape.Volume()*.00124,1)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path,nargs="?",default=Path("exports_v2"))
    p.add_argument("--floor",type=float,default=FLOOR)
    p.add_argument("--board-insert-hole",type=float,default=INSERT_DIA)
    p.add_argument("--lid-insert-hole",type=float,default=INSERT_DIA)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    models={"cm4_io_v2_tray":tray(a.floor,a.board_insert_hole,a.lid_insert_hole),"cm4_io_v2_lid":lid(),"cm4_io_v2_insert_coupon":coupon()}
    metrics={}
    for name,shape in models.items():
        metrics[name]=describe(shape)
        cq.exporters.export(shape,str(a.out/(name+".stl")),tolerance=.04,angularTolerance=.1)
        cq.exporters.export(shape,str(a.out/(name+".step")))
    (a.out/"metrics.json").write_text(json.dumps(metrics,indent=2)+"\n")
    layout={"floor_mm":a.floor,"board_insert_hole":a.board_insert_hole,"lid_insert_hole":a.lid_insert_hole,"lid_skin_mm":LID_T,"rib_x":RIB_X,"rib_y":RIB_Y,"rib_width":RIB_W,"rib_height":RIB_H,"outer_radius":R,"board_seat_z":PCB_Z,"board_boss_d":BOSS_D,"board_holes":BOARD_HOLES,"lid_holes":LID_HOLES,"floor_vents":vent_specs(),"lid_vents":vent_specs(True)}
    (a.out/"layout.json").write_text(json.dumps(layout,indent=2)+"\n")
    print(json.dumps(metrics,indent=2))
if __name__=="__main__":main()
