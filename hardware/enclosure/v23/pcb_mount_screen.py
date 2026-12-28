#!/usr/bin/env python3
"""Comparative idealized bare-PCB plate FEM; no component/solder-joint certification."""
import argparse,itertools,json,math
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu

W,L=90.,160.
ALL=np.array([(3.50,3.50),(3.49,52.53),(11.,8.03),(11.,77.03),(61.50,3.53),(61.50,52.53),(145.,8.03),(145.,77.04)])
FOUR=ALL[[2,3,6,7]]
STOPS=ALL[[4,5]]
SIGNS=np.array([[-1,-1],[1,-1],[1,1],[-1,1]],float)
T=1.6
GAP=.2

def shape(xi,eta,dx,dy):
    ss=SIGNS
    N=(1+ss[:,0]*xi)*(1+ss[:,1]*eta)/4
    gx=ss[:,0]*(1+ss[:,1]*eta)/(2*dx)
    gy=ss[:,1]*(1+ss[:,0]*xi)/(2*dy)
    return N,gx,gy

def raw_shear(xi,eta,dx,dy):
    N,gx,gy=shape(xi,eta,dx,dy)
    B=np.zeros((2,12))
    B[0,0::3]=gx; B[0,1::3]=-N
    B[1,0::3]=gy; B[1,2::3]=-N
    return B

def ke(dx,dy,t,E,nu):
    # Q4 plate, rotations defined as slopes. MITC4 edge-midpoint tying
    # of transverse shear prevents thin-plate locking on regular rectangles.
    Db=E*t**3/(12*(1-nu**2))*np.array([[1,nu,0],[nu,1,0],[0,0,(1-nu)/2]])
    Ds=np.eye(2)*(5/6)*E/(2*(1+nu))*t
    sxlo=raw_shear(0,-1,dx,dy)[0]; sxhi=raw_shear(0,1,dx,dy)[0]
    sylo=raw_shear(-1,0,dx,dy)[1]; syhi=raw_shear(1,0,dx,dy)[1]
    K=np.zeros((12,12))
    g=1/math.sqrt(3)
    for xi,eta in itertools.product((-g,g),repeat=2):
        _,gx,gy=shape(xi,eta,dx,dy)
        B=np.zeros((3,12))
        B[0,1::3]=gx; B[1,2::3]=gy
        B[2,1::3]=gy; B[2,2::3]=gx
        S=np.array([(1-eta)/2*sxlo+(1+eta)/2*sxhi,
                    (1-xi)/2*sylo+(1+xi)/2*syhi])
        K+=(B.T@Db@B+S.T@Ds@S)*dx*dy/4
    return K

def mesh(L,W,h,holes,t,E,nu):
    xx=np.linspace(0,L,math.ceil(L/h)+1); yy=np.linspace(0,W,math.ceil(W/h)+1)
    dx,dy=xx[1]-xx[0],yy[1]-yy[0]
    X,Y=np.meshgrid((xx[:-1]+xx[1:])/2,(yy[:-1]+yy[1:])/2,indexing='ij')
    active=np.ones_like(X,dtype=bool)
    for x,y in holes:
        active &= (X-x)**2+(Y-y)**2>=1.3**2
    ij=np.argwhere(active)
    grid=np.arange(len(xx)*len(yy)).reshape(len(xx),len(yy))
    inds=ij[:,None,:]+((SIGNS+1)/2).astype(int)[None,:,:]
    full=grid[inds[:,:,0],inds[:,:,1]]
    used,inv=np.unique(full,return_inverse=True)
    conn=inv.reshape(-1,4)
    ix,iy=np.unravel_index(used,grid.shape)
    pts=np.column_stack((xx[ix],yy[iy]))
    dof=(3*conn[:,:,None]+np.arange(3)).reshape(-1,12)
    K=sparse.coo_matrix((np.tile(ke(dx,dy,t,E,nu).ravel(),len(conn)),
                        (np.repeat(dof,12,axis=1).ravel(),np.tile(dof,(1,12)).ravel())),
                        shape=(len(pts)*3,len(pts)*3)).tocsc()
    return pts,conn,K,dx,dy

def patch(pts,x,y,r):
    d=np.sum((pts-[x,y])**2,axis=1)
    ids=np.flatnonzero(d<=r*r)
    if len(ids)<3: raise RuntimeError(f'patch unresolved {x},{y},{r}')
    return ids
def support(pts,xy):
    # Ideal washer rings: nodal w=0 across contact area. Rotations free.
    return np.unique(np.concatenate([3*patch(pts,x,y,2.6) for x,y in xy]))
def patch_load(pts,x,y,r,mag,dof=0):
    ids=patch(pts,x,y,r)
    f=np.zeros(len(pts)*3)
    f[ids*3+dof]=mag/len(ids)
    return f
def solve_model(h,E=20000.,t=T,nu=.25):
    pts,conn,K,dx,dy=mesh(L,W,h,ALL,t,E,nu)
    nd=len(pts)*3
    # Approximate component mass via a broad patch (not actual inventory);
    # independent normal force cases approximate inadvertent press/loading.
    loads={
      'center_normal_10N':patch_load(pts,80.,45.,10.,-10),
      'edge_midspan_normal_10N':patch_load(pts,80.,4.,6.,-10),
      'typec_zone_normal_10N':patch_load(pts,111.,4.,6.,-10),
      # Generalized moment on rotation-y: 20 N lateral insertion/extraction
      # force, 5mm eccentric to laminate plane. Not a direct vertical force.
      'typec_eccentric_insert_100Nmm':patch_load(pts,111.,4.,6.,-100,2),
      'typec_eccentric_extract_100Nmm':patch_load(pts,111.,4.,6.,100,2),
    }
    watch={'center':patch(pts,80,45,10),'midspan_edge':patch(pts,80,4,6),
           'typec_zone':patch(pts,111,4,6)}
    by={}
    for name,xy in [('four',FOUR),('eight',ALL)]:
        bd=support(pts,xy)
        free=np.setdiff1d(np.arange(nd),bd)
        A=splu(K[free][:,free])
        C=np.zeros((len(STOPS),nd))
        for i,(x,y) in enumerate(STOPS):
            ids=patch(pts,x,y,2.6)
            C[i,3*ids]=1/len(ids)
        Cf=C[:,free]
        # Unit contact patch reactions for optional screwless stops.
        Tmob=A.solve(Cf.T)
        S=Cf@Tmob
        raw={}; extra={}
        def result(u,F):
            r=K@u-F
            return {'max_abs_w_mm':float(np.abs(u[0::3]).max()),
                'max_down_w_mm':float(max(0,-u[0::3].min())),
                'watch_max_abs_w_mm':{q:float(np.abs(u[3*ids]).max()) for q,ids in watch.items()},
                'watch_mean_w_mm':{q:float(np.mean(u[3*ids])) for q,ids in watch.items()},
                'stop_patch_mean_w_mm':list(C@u)}
        for lc,F in loads.items():
            u0=A.solve(F[free])
            u=np.zeros(nd); u[free]=u0
            raw[lc]=result(u,F)
            raw[lc]['relative_residual']=float(np.linalg.norm((K@u-F)[free])/np.linalg.norm(F[free]))
            if name=='four':
                # Find feasible unilateral contacts: mean patch displacement >= -gap,
                # upward-only reaction. Group contact model, not local contact stress.
                gap=GAP; feasible=[]
                for n in (0,1,2):
                    for active in itertools.combinations(range(len(STOPS)),n):
                        mask=np.array(active,dtype=int)
                        lam=np.zeros(len(STOPS)); ui=u0.copy()
                        if len(mask):
                            lam[mask]=np.linalg.solve(S[np.ix_(mask,mask)],-gap-(Cf@u0)[mask])
                            ui+=Tmob@lam
                        if np.min(lam)>=-1e-7 and np.min(Cf@ui)>=-gap-1e-7:
                            feasible.append((ui,lam,active))
                if len(feasible)!=1: raise RuntimeError(f'nonunique contact {lc}: {len(feasible)}')
                ui,lam,active=feasible[0]
                uc=np.zeros(nd);uc[free]=ui
                rr=result(uc,F)
                rr['active_stop_indices']=list(active);rr['stop_upward_reaction_N']=list(lam)
                rr['relative_residual']=float(np.linalg.norm((K@uc-F-C.T@lam)[free])/np.linalg.norm(F[free]))
                extra[lc]=rr
        by[name]=raw
        if name=='four':by['four_two_unfastened_gap_0p2']=extra
    return {'mesh_target_mm':h,'node_count':len(pts),'elements':len(conn),'E_MPa':E,'t_mm':t,'nu':nu,'cases':by}
def verify_plate():
    # Square simply supported benchmark with uniform pressure; analytical
    # thin Kirchhoff result wmax = 0.00406*q*a^4 / D.
    a=80.; t=1.6; E=20000.; nu=.25; q=.001
    pts,conn,K,dx,dy=mesh(a,a,2,[],t,E,nu)
    fixed=3*np.flatnonzero((np.isclose(pts[:,0],0))|(np.isclose(pts[:,0],a))|(np.isclose(pts[:,1],0))|(np.isclose(pts[:,1],a)))
    free=np.setdiff1d(np.arange(len(pts)*3),fixed)
    f=np.zeros(len(pts)*3)
    np.add.at(f,(3*conn).ravel(),q*dx*dy/4)
    u=np.zeros(len(f));u[free]=splu(K[free][:,free]).solve(f[free])
    expected=.00406*q*a**4/(E*t**3/(12*(1-nu**2)))
    found=abs(u[0::3]).max()
    error=100*(found/expected-1)
    if abs(error)>5: raise RuntimeError(f'plate verification failed: {error}')
    return {'square_mm':a,'pressure_N_mm2':q,'analytic_mm':expected,'computed_mm':found,'relative_error_percent':error}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--h',type=float,nargs='+',default=[2.,1.3])
    p.add_argument('--E',type=float,default=20000.)
    p.add_argument('--t',type=float,default=T)
    p.add_argument('--out',type=Path,default=Path('pcb_mount_results.json'))
    a=p.parse_args()
    result={'description':'Bare FR4 equivalent plate; comparative screening only. 100 Nmm moment represents conservative eccentric insertion/extraction, not connector certification.',
        'board_mm':[L,W,T], 'fixed4_board_coords_mm':FOUR.tolist(),
        'optional_unfastened_centres_mm':STOPS.tolist(),'washer_radius_mm':2.6,'gap_mm':GAP,
        'square_plate_solver_check':verify_plate(),'runs':[]}
    for h in a.h:
        print('solving',h,flush=True)
        row=solve_model(h,E=a.E,t=a.t);result['runs'].append(row)
        print(json.dumps(row),flush=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
