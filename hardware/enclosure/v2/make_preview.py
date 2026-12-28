"""Compose Chinese overview from actual geometry renders (Pillow)."""
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont, ImageOps
out=Path(sys.argv[1])
im=Image.new("RGB",(2200,1360),"#edf1f4")
d=ImageDraw.Draw(im)
regular="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
bold="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def text(x,y,s,size,b=False,color="#23323f"):
    d.text((x,y),s,font=ImageFont.truetype(bold if b else regular,size,index=2),fill=color)
def add(file,x,y,w,h):
    p=Image.open(out/file).convert("RGB")
    p=ImageOps.contain(p,(w,h),Image.Resampling.LANCZOS)
    im.paste(p,(x+(w-p.width)//2,y+(h-p.height)//2))
text(60,38,"CM4 IO   /   工程台架 V2",63,True)
text(62,126,"176 × 106 × 34 mm   ·   Radxa IO V1.10 候选版本   ·   CAD 实体渲染",28)
# Image tiles
d.rounded_rectangle((55,200,1463,1088),radius=24,fill="#bcbcbc")
add("tray_preview.png",55,200,1408,888)
d.rounded_rectangle((1490,200,2145,633),radius=24,fill="#bcbcbc")
add("lid_preview.png",1490,200,655,433)
d.rounded_rectangle((1490,655,2145,1088),radius=24,fill="#bcbcbc")
add("coupon_preview.png",1490,690,655,398)
# captions in light cards below
text(64,1108,"底托 60.1 g",37,True)
text(64,1160,"8 × M2.5 主板嵌件柱 · 4 × M3 盖板嵌件柱",26)
text(64,1200,"2.0 mm 底皮 + 圆角纵横筋 · 38 个胶囊形通风口",26)
text(1488,1112,"盖板 34.9 g / 嵌件试片 10.2 g",27,True)
text(1488,1160,"1.8 mm 盖板 · 82 个胶囊槽",24)
text(1488,1195,"试片直径 4.0–4.4 mm，0.1 mm 步进",24)
text(64,1280,"金色为嵌件装配示意（非打印几何）；重量为按 PETG 1.24 g/cm³ 的实体体积估算。仅用于室内台架，未实物试装。",23,color="#536777")
im.save(out/"CM4-IO-V2-Preview.png",optimize=True)
