#!/usr/bin/env python3
"""Render only the exported meshes; brass rings are illustrative hardware, not print geometry.
Run: blender -b -t 3 --python render_preview.py -- exports
"""
import sys, math
from pathlib import Path
import bpy
from mathutils import Vector
OUT=Path(sys.argv[sys.argv.index("--")+1]).resolve()
S=0.01 # Blender units per mm
def init():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    for m in bpy.data.materials: bpy.data.materials.remove(m)
    sc=bpy.context.scene
    sc.render.engine='BLENDER_WORKBENCH'
    sh=sc.display.shading
    sh.light='STUDIO'
    sh.color_type='MATERIAL'
    sh.show_shadows=True
    sh.show_cavity=True
    sh.cavity_type='BOTH'
    sh.curvature_ridge_factor=1.6; sh.curvature_valley_factor=1.3
    sh.cavity_ridge_factor=1.25; sh.cavity_valley_factor=1.2
    sh.show_specular_highlight=True
    sh.show_object_outline=False
    sh.background_type='WORLD'
    sc.world.color=(.78,.78,.78)
    sc.render.image_settings.file_format='PNG'
    sc.render.film_transparent=False
    sc.render.resolution_percentage=100
    sc.display.render_aa='16'
    return sc
def mat(name,color):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);return m
def mesh(name,material):
    bpy.ops.wm.stl_import(filepath=str(OUT/(name+'.stl')))
    o=bpy.context.object;o.name=name;o.scale=(S,S,S);o.data.materials.append(material);return o
def ring(name,x,y,z,outer,inner,h,material):
    n=64;vs=[];faces=[]
    for i in range(n):
        a=2*math.pi*i/n
        for r,dz in ((outer,0),(outer,h),(inner,0),(inner,h)):
            vs.append(((x+r*math.cos(a))*S,(y+r*math.sin(a))*S,(z+dz)*S))
    for i in range(n):
        a=4*i;b=4*((i+1)%n)
        faces += [(a,b,b+1,a+1),(a+1,b+1,b+3,a+3),(a+3,b+3,b+2,a+2),(a+2,b+2,b,a)]
    me=bpy.data.meshes.new(name);me.from_pydata(vs,[],faces);me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);ob.data.materials.append(material)
def shot(sc,name,target,camera,width,height,scale):
    bpy.ops.object.camera_add(location=tuple(x*S for x in camera))
    cam=bpy.context.object;cam.rotation_euler=(Vector(tuple(x*S for x in target))-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO';cam.data.ortho_scale=scale*S;cam.data.lens=50
    sc.camera=cam;sc.render.resolution_x=width;sc.render.resolution_y=height
    sc.render.filepath=str(OUT/(name+'.png'));bpy.ops.render.render(write_still=True)
sc=init()
graphite=mat('Graphite PETG',(.15,.19,.23))
brass=mat('M2.5 heat set brass',(.92,.60,.19))
nickel=mat('Nickel plated brass',(.62,.66,.72))
insulator=mat('Hard insulating washer',(.74,.72,.61))
mesh('cm4_io_v21_tray',graphite)
for x,y in ((11.5,12.5),(11.49,61.53),(19,17.03),(19,86.03),(69.5,12.53),(69.5,61.53),(153,17.03),(153,86.04)):
    ring('M2.5 brass illustration',x,y,3.2,2.2,1.25,4.,brass)
def hex_ring(name,x,y,z,af,h,material):
    n=60;vs=[];faces=[]
    for i in range(n):
        a=2*math.pi*i/n
        theta=(a+math.pi/6)%(math.pi/3)-math.pi/6
        ro=af/2/math.cos(theta)
        for r,dz in ((ro,0),(ro,h),(1.5,0),(1.5,h)):
            vs.append(((x+r*math.cos(a))*S,(y+r*math.sin(a))*S,(z+dz)*S))
    for i in range(n):
        a=4*i;b=4*((i+1)%n)
        faces += [(a,b,b+1,a+1),(a+1,b+1,b+3,a+3),(a+3,b+3,b+2,a+2),(a+2,b+2,b,a)]
    me=bpy.data.meshes.new(name);me.from_pydata(vs,[],faces);me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);ob.data.materials.append(material)
for x,y in ((5.5,5.5),(170.5,5.5),(5.5,100.5),(170.5,100.5)):
    ring('Rigid insulating washer',x,y,3.4,4.5,1.6,.8,insulator)
    hex_ring('M3 F-F metal spacer illustration',x,y,4.2,5.5,30.,nickel)
    ring('Optional upper bearing washer',x,y,34.2,3.5,1.6,.5,insulator)
shot(sc,'tray_preview',(88,53,10),(235,-230,240),1600,1040,228)
sc=init(); lidmat=mat('Slate grey PETG',(.24,.30,.35)); o=mesh('cm4_io_v21_lid',lidmat)
o.rotation_euler.x=math.pi;o.location=(0,106*S,3.4*S)
shot(sc,'lid_preview',(88,53,1.7),(160,-160,240),1200,850,220)
sc=init(); couponmat=mat('Graphite PETG',(.15,.19,.23)); mesh('cm4_io_v21_insert_coupon',couponmat)
shot(sc,'coupon_preview',(45,9,4.5),(85,-95,120),1100,660,101)
