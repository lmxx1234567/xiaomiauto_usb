"""Create Chinese actual-geometry preview plus labeled corner mounting schematic."""
from pathlib import Path
import sys,json
from PIL import Image, ImageDraw, ImageFont, ImageOps
out=Path(sys.argv[1])
m=json.loads((out/"metrics.json").read_text())
tray=m["cm4_io_v23_tray"]["approx_filament_g_at_1.24g_cm3"];lid=m["cm4_io_v23_lid"]["approx_filament_g_at_1.24g_cm3"]
regular="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
bold="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
im=Image.new("RGB",(2200,1360),"#edf1f4")
d=ImageDraw.Draw(im)
def text(x,y,s,size,b=False,color="#23323f"):
    d.text((x,y),s,font=ImageFont.truetype(bold if b else regular,size,index=2),fill=color)
def add(file,x,y,w,h):
    p=Image.open(out/file).convert("RGB")
    p=ImageOps.contain(p,(w,h),Image.Resampling.LANCZOS)
    im.paste(p,(x+(w-p.width)//2,y+(h-p.height)//2))
text(60,35,"CM4 IO / 工程台架 V2.3",63,True)
text(62,125,"176 × 106 × 38.4 mm   ·   四外围主板固定     ·     两个无螺钉限位座",28)
d.rounded_rectangle((55,200,1463,1088),radius=24,fill="#bcbcbc")
add("tray_preview.png",55,200,1408,888)
d.rounded_rectangle((1490,200,2145,633),radius=24,fill="#bcbcbc")
add("lid_preview.png",1490,200,655,433)
d.rounded_rectangle((1490,655,2145,1088),radius=24,fill="#fbfcfd")
text(1512,670,"角柱固定剖面（示意）",24,True)
# z=0 base underside; 7 px/mm, relative dimensions preserved vertically.
cx=1585;y0=1030;s=7.
def rect_z(x0,x1,z0,z1,col):
    d.rectangle((cx+x0*s,y0-z1*s,cx+x1*s,y0-z0*s),fill=col,outline="#52606b",width=1)
metal="#b6c3cf"; steel="#657889"; plastic="#2f3e48"; ins="#e0d6b4"
# base, washers and head; show lower M3 screw crossing pad into post.
rect_z(-10,16,0,2,plastic);rect_z(-5,5,2,3.4,plastic)
rect_z(-4.5,4.5,-.8,0,metal);rect_z(-3,3,-3.2,-.8,steel)
rect_z(-4.5,4.5,3.4,4.2,ins)
rect_z(-2.75,2.75,4.2,34.2,metal)
rect_z(-1.5,1.5,-.8,9.2,steel);rect_z(-1.5,1.5,29.2,39.2,steel)
rect_z(-4.5,4.5,34.2,35,ins)
rect_z(-5,5,35,36.6,plastic);rect_z(-10,9,36.6,38.4,plastic)
rect_z(-4.5,4.5,38.4,39.2,metal);rect_z(-3,3,39.2,41.6,steel)
# Foot and table plane; separate foot axis.
rect_z(10,20,-5,0,"#3c6871")
d.line((1515,y0+35,1720,y0+35),fill="#5a6a79",width=2)
# Leaders with concise captions.
for z,ty,label in [(40,720,"M3 × 10 上下同规格"),(36.7,756,"3.4 mm 承力座 + Ø9 垫圈"),(20,824,"30 mm M3 双内牙金属柱"),(3.8,953,"Ø9 硬绝缘大垫片"),(1.7,985,"3.4 mm 加厚承力座"),(-1.7,1017,"M3 × 10 自下穿入"),(-5,1052,"5 mm 脚垫高于螺钉头")]:
    y=y0-z*s
    d.line((cx+34,y,1705,y,1745,ty+13),fill="#8795a0",width=2)
    text(1750,ty,label,21)
text(63,1108,f"底托 {tray:.1f} g · 四根独立金属柱",36,True)
text(64,1160,"上下统一 M3×10 螺钉、Ø9 垫圈与 3.4 mm 硬点",26)
text(64,1200,"主板 4 × M2.5 铜嵌件 + 2 个无螺钉绝缘限位座",26)
text(1490,1112,f"盖板 {lid:.1f} g · 68 个等尺寸风孔",29,True)
text(1490,1160,"统一 20 × 4.5 mm，镜像对称",24)
text(1490,1195,"盖板局部加厚，不增厚整个面板",24)
text(64,1280,"按 PETG 1.24 g/cm³ 计算打印实体质量；金属件示意不属于打印模型。仅室内台架，实际装配、散热和耐久未验证。",23,color="#536777")
im.save(out/"CM4-IO-V2-Preview.png",optimize=True)
