"""2-D electrostatic odd-mode screening, not supplier impedance approval.

Mesh-aligned linear triangular finite elements (two triangles per cell).
Rectangular 35 um copper, step-profile conformal mask approximation, lossless
isotropic dielectric, ideal reference plane. Solve air and dielectric fields.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from math import ceil, sqrt
EPS0=8.8541878128e-12
C0=299792458.
def axis(breaks,step,far):
    a=[0.]
    for target in breaks[1:]:
        if target-a[-1]<1e-10:continue
        a.extend(np.linspace(a[-1],target,ceil((target-a[-1])/step)+1)[1:])
    dx=step
    while a[-1]<far:
        dx*=1.2
        a.append(min(far,a[-1]+dx))
    return np.array(a)
def diff(h,w,g,step=.005,far=3.0,dk=4.1):
    t=.035; coat=.01524; gapcoat=.03048
    left=g/2;right=left+w
    x=axis(sorted(set((0.,max(0,left-coat),left,right,right+coat,right+.3))),step,far)
    y=axis(sorted(set((0.,h,h+gapcoat,h+t,h+t+coat,h+t+.3))),step,far)
    nx,ny=len(x),len(y); ii,jj=np.meshgrid(np.arange(nx-1),np.arange(ny-1),indexing='ij')
    ll=(ii*ny+jj).ravel(); rr=ll+ny; ul=ll+1; ur=rr+1
    xm=(x[ii]+x[ii+1])/2;ym=(y[jj]+y[jj+1])/2
    mask=(ym>=h)&((ym<h+gapcoat)|((xm>=left-coat)&(xm<=right+coat)&(ym<h+t+coat)))
    eps=np.where(ym<h,dk,np.where(mask,3.8,1.)).ravel()
    # Orthogonal triangle finite elements: x-directed edges dy/(2dx),
    # y-directed edges dx/(2dy). Diagonal coupling is exactly zero.
    dx=(x[ii+1]-x[ii]).ravel();dy=(y[jj+1]-y[jj]).ravel()
    left_right=dy/(2*dx);up_down=dx/(2*dy)
    edges=[(ll,rr,left_right),(ul,ur,left_right),(ll,ul,up_down),(rr,ur,up_down)]
    XX,YY=np.meshgrid(x,y,indexing='ij')
    pos=((XX>=left-1e-12)&(XX<=right+1e-12)&(YY>=h-1e-12)&(YY<=h+t+1e-12)).ravel()
    fixed=pos|((XX==0)|(XX==x[-1])|(YY==0)|(YY==y[-1])).ravel()
    free=~fixed;V=np.zeros(nx*ny);V[pos]=1
    def cap(e):
        rows=[]; cols=[];data=[]
        for a,b,weight in edges:
            q=weight*e
            rows.extend((a,b,a,b));cols.extend((a,b,b,a));data.extend((q,q,-q,-q))
        K=coo_matrix((np.concatenate(data),(np.concatenate(rows),np.concatenate(cols))),shape=(nx*ny,nx*ny)).tocsr()
        v=V.copy();v[free]=spsolve(K[free][:,free],-(K[free][:,fixed]@v[fixed]))
        # Flux and energy equivalent at fixed conductor voltage 1.
        flux=(K@v)[pos].sum()
        assert abs(flux-v@(K@v))<1e-8
        return EPS0*flux
    ca=cap(np.ones_like(eps));cd=cap(eps)
    return 2/(C0*sqrt(ca*cd)), nx*ny
if __name__ == "__main__":
    # Published reference: JLC04161H-3313A differs from the proposed
    # 3313 stack. Its 120-ohm example provides an independent scale check.
    # https://jlcpcb.com/blog/can-bus-pcb-layout-guidelines
    reference = [diff(.2064, .13208, .2032, step=d)[0]
                 for d in (.010, .005, .0025)]
    assert abs(reference[-1] - 120) < 1
    assert abs(reference[-1] - reference[-2]) < .3
    print("JLC 120-ohm reference:", [round(z,3) for z in reference])
    for name, target, w, g in (
        ("USB",90,.125,.127), ("PCIe",85,.145,.127),
        ("REFCLK",100,.115,.180)
    ):
        values=[diff(.0994,w,g, step=d)[0] for d in (.005,.0025,.00125)]
        wide_domain=diff(.0994,w,g,step=.0025,far=5.)[0]
        assert abs(values[1]-wide_domain)<.05
        assert abs(values[2]-values[1])<.25
        assert abs(values[2]-target)<.5
        # Width sensitivity at fixed pair pitch: not a manufacturing tolerance spec.
        etch=[diff(.0994,w*f,g+w*(1-f),step=.005)[0] for f in (1.2,.8)]
        dielectric=[diff(.0994*f,w,g,step=.005)[0] for f in (.9,1.1)]
        print(name, "nominal", [round(z,3) for z in values],
              "larger-domain",round(wide_domain,3),
              "etch sensitivity", [round(z,2) for z in etch],
              "prepreg-height sensitivity", [round(z,2) for z in dielectric],
              flush=True)
