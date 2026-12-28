#!/usr/bin/env python3
"""3D linear-elastic screening model for a rounded enclosure base, mm/N/MPa.

Structured, cell-centre-clipped Hex8 conforming mesh; integrate every cell
with 2x2x2 Gauss integration. This is a comparative floor/rib model, not CAD
fillet, hardware fastener, thermal, nonlinear contact or vehicle certification.
"""
import argparse
import json
import hashlib
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu

L,W=176.,106.
BOARD_HOLES=np.array([(3.50,3.50),(3.49,52.53),(11.,8.03),(11.,77.03),
    (61.50,3.53),(61.50,52.53),(145.,8.03),(145.,77.04)])+[8.,9.]
RIB_X=[24.,48.,72.,96.,120.,144.]
RIB_Y=[31.,55.,79.]
RIB_W=2.2
RIB_H=2.6
FEET=np.array([[14,14],[L-14,14],[14,W-14],[L-14,W-14]])
LID_FEET=np.array([[5.5,5.5],[170.5,5.5],[5.5,100.5],[170.5,100.5]])
LID_RIB_X=[32.,60.,88.,116.,144.]
LID_RIB_Y=[29.,53.,77.]
# A reduced representative V2 vent pattern: 6-mm ligaments at least,
# all cuts avoid the grid, bosses and perimeter. CAD may later refine it.
V2_SLOTS=[(xc,yc,18.,5.) for j,yc in enumerate([15.,35.,65.,91.])
    for xc in ([16.,43.,72.,103.,133.,160.] if j%2==0 else [16.,43.,72.,103.,133.,160.])]
V1_SLOTS=[(x+5.,y+3.,10.,6.) for x in range(25,145,16) for y in (26,67)]
SIGNS=np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],
                [-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]],float)
def axes(d,step,cuts):
    cuts=sorted({0.,d,*[x for x in cuts if 0<x<d]})
    return np.concatenate([np.linspace(a,b,int(np.ceil((b-a)/step))+1)[:-1]
        for a,b in zip(cuts,cuts[1:])]+[np.array([d])])
def fields(x,y,variant,t):
    if variant=='v1':
        base=np.ones_like(x,dtype=bool)
        rib=np.zeros_like(base)
        vent=np.zeros_like(base)
        for a,b,w,h in V1_SLOTS:
            vent |= (abs(x-a)<w/2)&(abs(y-b)<h/2)
        # Existing perimeter wall rises above floor to 3/7/12 mm.
        frame=np.maximum.reduce([np.where(y<2.4,3.,0.),np.where(y>W-2.4,12.,0.),
            np.where(x<2.4,7.,0.),np.where(x>L-2.4,3.,0.)])
    else:
        # Round corner plan, continuous low frame.
        rx=np.maximum(abs(x-L/2)-(L/2-6.),0.)
        ry=np.maximum(abs(y-W/2)-(W/2-6.),0.)
        base=rx*rx+ry*ry<36.
        outer=(x<2.3)|(x>L-2.3)|(y<2.3)|(y>W-2.3)
        # This estimate represents a shallow rounded rim rather than the exact cut-outs.
        frame=np.where(outer,t+RIB_H,0.)
        rib=np.logical_or.reduce([abs(x-a)<RIB_W/2 for a in RIB_X]+
              [abs(y-b)<RIB_W/2 for b in RIB_Y]) if variant=='ribbed' else np.zeros_like(base)
        vent=np.zeros_like(base)
        for a,b,w,h in V2_SLOTS:
            u=np.maximum(abs(x-a)-(w-h)/2,0.)
            vent |= u*u+(y-b)**2<(h/2)**2
        boss=np.logical_or.reduce([(x-a)**2+(y-b)**2<5.4**2 for a,b in BOARD_HOLES])
        vent &= ~rib & ~outer & ~boss
    return base,vent,rib,frame
def mesh(t,variant,h, cad_stl=None,part='tray'):
    if cad_stl is not None:
        return stl_mesh(t,variant,h,cad_stl,part)
    cutsx=[2.4,L-2.4]; cutsy=[2.4,W-2.4]
    if variant=='v1':
        for a,b,w,q in V1_SLOTS:
            cutsx.extend([a-w/2,a+w/2]); cutsy.extend([b-q/2,b+q/2])
        zmax=[3.,7.,12.]
    else:
        if variant=='ribbed':
            for a in RIB_X: cutsx.extend([a-RIB_W/2,a+RIB_W/2])
            for b in RIB_Y: cutsy.extend([b-RIB_W/2,b+RIB_W/2])
        zmax=[t+RIB_H]
    xx=axes(L,h,cutsx); yy=axes(W,h,cutsy)
    zz=np.array(sorted(set([0.,t/2,t,*[z for z in zmax if z>t], *(([t+RIB_H/2] if variant=='ribbed' else []))])))
    # Divide tall wall/rib layers at most 2mm for bending.
    zz=axes(float(zz[-1]),min(h,2.),zz[1:-1])
    X,Y=np.meshgrid((xx[:-1]+xx[1:])/2,(yy[:-1]+yy[1:])/2,indexing='ij')
    base,vent,rib,frame=fields(X,Y,variant,t)
    top=np.maximum(frame,t+RIB_H*rib)
    active=np.array([base & ~vent & (top>=((a+b)/2+1e-8)) for a,b in zip(zz,zz[1:])]).transpose(1,2,0)
    ijk=np.argwhere(active)
    nx,ny,nz=len(xx),len(yy),len(zz)
    grid=np.arange(nx*ny*nz).reshape(nx,ny,nz)
    offsets=((SIGNS+1)/2).astype(int)
    full=grid[(ijk[:,None,:]+offsets[None,:,:])[:,:,0],
              (ijk[:,None,:]+offsets[None,:,:])[:,:,1],
              (ijk[:,None,:]+offsets[None,:,:])[:,:,2]]
    used,inv=np.unique(full,return_inverse=True)
    conn=inv.reshape(-1,8)
    ix,iy,iz=np.unravel_index(used,(nx,ny,nz))
    pts=np.column_stack((xx[ix],yy[iy],zz[iz]))
    size=np.column_stack((np.diff(xx)[ijk[:,0]],np.diff(yy)[ijk[:,1]],np.diff(zz)[ijk[:,2]]))
    return pts,conn,np.round(size,9)
def read_stl(path):
    with Path(path).open('rb') as f:
        f.seek(80)
        n=int.from_bytes(f.read(4),'little')
        a=np.fromfile(f,dtype=[('normal','<f4',(3,)),('v','<f4',(3,3)),('attr','<u2')],count=n)
    if not n or len(a)!=n or Path(path).stat().st_size!=84+50*n:
        raise ValueError('Expected binary STL')
    return a['v'].astype(float)
def scan_plane(tri,z,xx,yy):
    # Cross-section through each triangular facet: two edge crossings.
    # Ray-parity along X per scan row yields a cell-center volume mask.
    t=tri[(tri[:,:,2].min(1)<z)&(tri[:,:,2].max(1)>z)]
    a=t[:,[0,1,2],:]; b=t[:,[1,2,0],:]
    crossing=((a[:,:,2]<=z)&(b[:,:,2]>z))|((a[:,:,2]>z)&(b[:,:,2]<=z))
    n=crossing.sum(1)
    if not np.all(n==2):
        raise RuntimeError('Invalid facet-plane intersection')
    sa=a[crossing]; sb=b[crossing]
    xy=sa[:,:2]+((z-sa[:,2])/(sb[:,2]-sa[:,2]))[:,None]*(sb[:,:2]-sa[:,:2])
    seg=xy.reshape(-1,2,2); lo=seg[:,0,:]; hi=seg[:,1,:]
    out=np.zeros((len(xx),len(yy)),bool)
    for j,y in enumerate(yy):
        hit=((lo[:,1]<=y)&(hi[:,1]>y))|((lo[:,1]>y)&(hi[:,1]<=y))
        a,b=lo[hit],hi[hit]
        crossing_x=a[:,0]+(y-a[:,1])/(b[:,1]-a[:,1])*(b[:,0]-a[:,0])
        out[:,j]=(np.sum(crossing_x[:,None]>xx[None,:],axis=0)%2)==1
    return out
def stl_mesh(t,variant,h,path,part='tray'):
    tri=read_stl(path)
    low=tri.min(axis=(0,1)); high=tri.max(axis=(0,1))
    # Near-zero floating tolerances from tessellation ignored.
    if not np.allclose(low,[0,0,0],atol=.05):
        raise ValueError(f'Expected origin-oriented tray, got {low}')
    # Align principal rib/wall bounds; other curved features sampled from STL.
    if variant=='v1':
        cutsx=[2.4,L-2.4]; cutsy=[2.4,W-2.4]
        for a,b,w,q in V1_SLOTS:
            cutsx.extend([a-w/2,a+w/2]); cutsy.extend([b-q/2,b+q/2])
        zcuts=[t/2,t,3,6,7,12]
    else:
        cutsx=[2.3,L-2.3,*[v+d for v in (RIB_X if part=='tray' else LID_RIB_X) for d in (-RIB_W/2,RIB_W/2)]]
        cutsy=[2.3,W-2.3,*[v+d for v in (RIB_Y if part=='tray' else LID_RIB_Y) for d in (-RIB_W/2,RIB_W/2)]]
        zcuts=[t/2,t,3.4,t+1.3,t+2.6,7.2,8.8,10.]
    xx=axes(L,h,cutsx); yy=axes(W,h,cutsy); zz=axes(float(high[2]),min(2.,h),zcuts)
    cx=(xx[:-1]+xx[1:])/2; cy=(yy[:-1]+yy[1:])/2
    active=np.array([scan_plane(tri,z+1e-7,cx+1e-7,cy+1e-7)
        for z in (zz[:-1]+zz[1:])/2]).transpose(1,2,0)
    ijk=np.argwhere(active)
    grid=np.arange(len(xx)*len(yy)*len(zz)).reshape(len(xx),len(yy),len(zz))
    offsets=((SIGNS+1)/2).astype(int)
    inds=ijk[:,None,:]+offsets[None,:,:]
    full=grid[inds[:,:,0],inds[:,:,1],inds[:,:,2]]
    used,inv=np.unique(full,return_inverse=True)
    conn=inv.reshape(-1,8)
    ix,iy,iz=np.unravel_index(used,grid.shape)
    pts=np.column_stack((xx[ix],yy[iy],zz[iz]))
    size=np.column_stack((np.diff(xx)[ijk[:,0]],np.diff(yy)[ijk[:,1]],np.diff(zz)[ijk[:,2]]))
    return pts,conn,np.round(size,9)
def Bmat(s,eta):
    xi,et,ze=eta
    d=np.empty((8,3))
    d[:,0]=SIGNS[:,0]*(1+SIGNS[:,1]*et)*(1+SIGNS[:,2]*ze)/4/s[0]
    d[:,1]=SIGNS[:,1]*(1+SIGNS[:,0]*xi)*(1+SIGNS[:,2]*ze)/4/s[1]
    d[:,2]=SIGNS[:,2]*(1+SIGNS[:,0]*xi)*(1+SIGNS[:,1]*et)/4/s[2]
    B=np.zeros((6,24))
    B[0,0::3]=d[:,0]; B[1,1::3]=d[:,1]; B[2,2::3]=d[:,2]
    B[3,0::3]=d[:,1]; B[3,1::3]=d[:,0]
    B[4,1::3]=d[:,2]; B[4,2::3]=d[:,1]
    B[5,2::3]=d[:,0]; B[5,0::3]=d[:,2]
    return B
def elastic(E,nu):
    lam=E*nu/((1+nu)*(1-2*nu)); G=E/(2*(1+nu))
    D=np.zeros((6,6)); D[:3,:3]=lam
    np.fill_diagonal(D[:3,:3],lam+2*G)
    np.fill_diagonal(D[3:,3:],G)
    return D
def local(s,D):
    g=1/np.sqrt(3)
    B=np.array([Bmat(s,g*sign) for sign in SIGNS])
    K=np.einsum('gij,ik,gkl->jl',B,D,B)*np.prod(s)/8
    return K,B
def solve(t,variant,h,E=1500.,nu=.34,cad_stl=None,part='tray'):
    pts,conn,size=mesh(t,variant,h,cad_stl,part)
    nd=len(pts)*3; D=elastic(E,nu)
    dof=(conn[:,:,None]*3+np.arange(3)).reshape(-1,24)
    shapes,groups=np.unique(size,axis=0,return_inverse=True)
    K=sparse.csr_matrix((nd,nd)); bb={}
    for j,s in enumerate(shapes):
        ix=np.flatnonzero(groups==j)
        dl=dof[ix]; ke,B=local(s,D); bb[j]=B
        K+=sparse.coo_matrix((np.tile(ke.ravel(),len(ix)),
             (np.repeat(dl,24,axis=1).ravel(),np.tile(dl,(1,24)).ravel())),shape=(nd,nd)).tocsr()
    # Four rigid-foot pads support vertical translation. Minimal additional in-plane
    # point constraints remove rigid translation/yaw without clamping panel bending.
    if part=='lid':
        if not cad_stl: raise ValueError('Lid evaluation requires STL')
        # Lid is exported print-side down. V2.2 washers contact the local
        # planar reinforced pad at z=3.4; nominal 9mm OD.
        support_z=3.4
        feet=LID_FEET
        radius=4.5
    else:
        support_z=0.
        feet=FEET
        radius=5.0
    supported=np.isclose(pts[:,2],support_z)
    opposite=np.sum((pts[:,:2]-feet[1])**2,axis=1)
    origin=np.sum((pts[:,:2]-feet[0])**2,axis=1)
    aset=np.argmin(np.where(supported,origin,np.inf)); bset=np.argmin(np.where(supported,opposite,np.inf))
    fixed=np.concatenate([3*np.flatnonzero(supported & np.logical_or.reduce(
        [np.sum((pts[:,:2]-foot)**2,axis=1)<=radius**2 for foot in feet]))+2,
        [3*aset,3*aset+1,3*bset+1]])
    free=np.setdiff1d(np.arange(nd),fixed)
    A=splu(K[free][:,free].tocsc())
    # Tray load at uppermost node per planar column; lid load on exterior plane.
    xy,rev=np.unique(pts[:,:2],axis=0,return_inverse=True)
    zhigh=np.full(len(xy),-np.inf); np.maximum.at(zhigh,rev,pts[:,2])
    top=np.isclose(pts[:,2],zhigh[rev]) if part=='tray' else np.isclose(pts[:,2],0)
    def load_patch(x,y,r,mag):
        distance=np.sum((pts[:,:2]-[x,y])**2,axis=1)
        ids=np.flatnonzero(top & (distance<=r*r))
        if len(ids)<3: raise RuntimeError('Empty load patch')
        f=np.zeros(nd); f[3*ids+2]=-mag/len(ids)
        return f
    def board_patch(x,y,mag):
        # For actual STL, distribute load over the modeled boss top region.
        # The washer/insert annulus is below the geometric resolution; use
        # a broadened 4.2-mm radius region to compare global deflection only.
        if not cad_stl:
            return load_patch(x,y,4.2,mag)
        seat=6. if variant=='v1' else 7.2
        r2=np.sum((pts[:,:2]-[x,y])**2,axis=1)
        ids=np.flatnonzero(top & (r2<4.2**2) & (abs(pts[:,2]-seat)<h+1e-8))
        if len(ids)<3: raise RuntimeError(f'Boss load patch unresolved: {(x,y)}')
        f=np.zeros(nd); f[3*ids+2]=-mag/len(ids)
        return f
    if part=='tray':
        f1=sum(board_patch(a,b,10/len(BOARD_HOLES)) for a,b in BOARD_HOLES)
        cases={'board_10N':f1,'hand_15N':load_patch(L/2,W/2,10,15),
               'edge_10N':load_patch(L-9,W/2,6,10)}
    else:
        cases={'lid_center_5N':-load_patch(L/2,W/2,10,5),
               'lid_edge_5N':-load_patch(L-9,W/2,6,5)}
    result={}
    for case,F in cases.items():
        u=np.zeros(nd); u[free]=A.solve(F[free])
        ut=u[dof]
        vm=[]
        for j,s in enumerate(shapes):
            ids=np.flatnonzero(groups==j); B=bb[j]
            stress=np.einsum('ij,gjk,ek->egi',D,B,ut[ids])
            a,b,c,d,e,f=np.moveaxis(stress,-1,0)
            eq=np.sqrt(.5*((a-b)**2+(b-c)**2+(c-a)**2)+3*(d*d+e*e+f*f))
            vm.append(eq.ravel())
        vm=np.concatenate(vm)
        reaction=K@u-F
        rz=float(np.sum(reaction[2::3]))
        result[case]={'max_deflection_mm':float(abs(u[2::3]).max()),
            'peak_vm_MPa':float(vm.max()), 'p99_vm_MPa':float(np.percentile(vm,99)),
            'vertical_reaction_N':rz, 'equilibrium_error_N':abs(rz+F[2::3].sum()),
            'relative_residual':float(np.linalg.norm(reaction[free])/np.linalg.norm(F[free])),
            'strain_energy_Nmm':float(F@u/2)}
    volume=float(np.prod(size,axis=1).sum())
    return {'variant':variant,'part':part,'cad_stl':str(cad_stl) if cad_stl else None,
        'cad_stl_sha256':hashlib.sha256(Path(cad_stl).read_bytes()).hexdigest() if cad_stl else None,'floor_mm':t,'mesh_target_mm':h,'node_count':len(pts),
        'element_count':len(conn),'modeled_volume_mm3':volume,
        'modeled_mass_g':volume*.00124,'E_MPa':E,'Poisson':nu,'cases':result}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--target',type=float,default=2.5)
    ap.add_argument('--out',type=Path,default=Path('screen.json'))
    ap.add_argument('--single',choices=['v1','plain','ribbed'])
    ap.add_argument('--thickness',type=float,default=1.8)
    ap.add_argument('--cad-stl',type=Path)
    ap.add_argument('--part',choices=['tray','lid'],default='tray')
    ap.add_argument('--E',type=float,default=1500.,help='Young modulus MPa')
    ap.add_argument('--support',choices=['v2','v21'],default='v21',help='Use earlier printed tower or current metal standoff support geometry')
    ap.add_argument('--layout',type=Path,help='V2 CAD layout JSON for representative geometry')
    a=ap.parse_args()
    global FEET,LID_FEET,LID_RIB_X,LID_RIB_Y,BOARD_HOLES
    if a.support=='v2':
        FEET=np.array([[10,10],[L-10,10],[10,W-10],[L-10,W-10]])
        LID_FEET=np.array([[5.,5.],[171.,5.],[5.,101.],[171.,101.]])
    if a.layout:
        global V2_SLOTS,RIB_X,RIB_Y,RIB_W,RIB_H
        layout=json.loads(a.layout.read_text())
        V2_SLOTS=layout['floor_vents']; RIB_X=layout['rib_x']; RIB_Y=layout['rib_y']; RIB_W=layout['rib_width']; RIB_H=layout['rib_height']
        LID_RIB_X=layout.get('lid_rib_x',LID_RIB_X); LID_RIB_Y=layout.get('lid_rib_y',LID_RIB_Y)
        BOARD_HOLES=np.array(layout.get('board_holes',BOARD_HOLES),float)
    models=[(2.4,'v1'),(1.8,'plain'),(1.6,'ribbed'),(1.8,'ribbed'),(2.,'ribbed')]
    if a.single: models=[(a.thickness,a.single)]
    out=[]
    for t,v in models:
        row=solve(t,v,a.target,E=a.E,cad_stl=a.cad_stl,part=a.part); print(json.dumps(row),flush=True); out.append(row)
    a.out.write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__': main()
