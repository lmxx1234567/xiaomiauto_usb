#!/usr/bin/env python3
"""Single corner support and clamped-joint screening, mm,N,MPa; not qualification."""
import argparse,json,math
from pathlib import Path

def annulus(outer,inner):
    return math.pi*(outer**2-inner**2)/4, math.pi*(outer**4-inner**4)/64
def beam(force,L,outer,inner,E):
    A,I=annulus(outer,inner)
    moment=force*L
    return {'outer_mm':outer,'inner_mm':inner,'length_mm':L,'E_MPa':E,
            'force_N':force,'root_moment_Nmm':moment,'section_area_mm2':A,'I_mm4':I,
            'nominal_root_bending_MPa':moment*outer/2/I,
            'ideal_tip_displacement_mm':force*L**3/(3*E*I)}
def joint(force,L,washer_outer,washer_inner,pad_t,bolt_d=3.):
    area,I=annulus(washer_outer,washer_inner)
    M=force*L
    arm=washer_outer/2
    bending=M*arm/I
    # Illustrative fully engaged linear pressure distribution, no tension.
    full_contact_min_preload=bending*area
    return {'force_N':force,'moment_Nmm':M,'washer_od_mm':washer_outer,'washer_id_mm':washer_inner,
            'bearing_area_mm2':area,'full_contact_bending_pressure_amplitude_MPa':bending,
            'ideal_full_contact_preload_threshold_N':full_contact_min_preload,
            'couple_force_N_for_arm_3_to_4p5_mm':[M/4.5,M/3],
            'average_bolt_hole_shear_bearing_MPa_if_slip':force/(bolt_d*pad_t),
            # K=T/(F_pre*d); NOT specified torque, just illustrative sensitivity.
            'illustrative_torque_Nm':.1,'illustrative_K':.2,
            'illustrative_preload_N':100/(.2*bolt_d),
            'mean_pressure_at_illustrative_preload_MPa':100/(.2*bolt_d)/area,
            'joint_rocking_examples':[
                {'rotational_stiffness_Nmm_per_rad':k,
                 'additional_tip_mm':force*L**2/k}
                for k in [3000,10000,30000]]}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--metal-length',type=float,default=30.)
    p.add_argument('--metal-af',type=float,default=5.5)
    p.add_argument('--washer-top-od',type=float,default=9.)
    p.add_argument('--washer-bottom-od',type=float,default=9.)
    p.add_argument('--washer-id',type=float,default=3.2)
    p.add_argument('--pad',type=float,default=3.4)
    p.add_argument('--out',type=Path,default=Path('corner_post_results.json'))
    a=p.parse_args()
    prints=[]
    metal=[]
    j=[]
    for F in (5.,10.):
        for L in (22.2,30.2):
            for d in (6.5,8.4):
                for E in (500.,1000.,1500.):
                    prints.append(beam(F,L,d,0,E))
        for E in (90000.,100000.,193000.):
            metal.append(beam(F,a.metal_length,a.metal_af,3.,E))
        for side,od in [('top',a.washer_top_od),('bottom',a.washer_bottom_od)]:
            j.append({'side':side,**joint(F,a.metal_length,od,a.washer_id,a.pad)})
    result={'printed_beam_cases':prints,'metal_beam_cases':metal,'joint_cases':j,
            'method':'Euler-Bernoulli nominal stress and tip displacement; full-contact washer pressure idealization; unknown actual preload/rotational stiffness.',
            'scope':'single corner independent lateral tip load, no credit for lid bracing or root ties beyond modeled effective span; not calibrated FDM or hardware qualification'}
    a.out.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__': main()
