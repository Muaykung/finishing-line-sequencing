"""Rebuild the current shared-parking workflow image; optional Pillow tool."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
HERE=Path(__file__).resolve().parent
image=Image.new('RGB',(1600,1280),'#f5f7fb');draw=ImageDraw.Draw(image)
regular='C:/Windows/Fonts/segoeui.ttf';bold='C:/Windows/Fonts/segoeuib.ttf'
def text(x,y,value,size=27,color='#172b48',heavy=False,anchor='mm'):
 draw.text((x,y),value,font=ImageFont.truetype(bold if heavy else regular,size),fill=color,anchor=anchor)
def box(x,y,title,lines,color='#ffffff'):
 draw.rounded_rectangle((x,y,x+450,y+210),radius=20,fill=color,outline='#cad7e6',width=2)
 text(x+225,y+44,title,29,heavy=True)
 for i,line in enumerate(lines):text(x+225,y+93+i*38,line,25,color='#4b607a')
def arrow(points):
 draw.line(points,fill='#6382aa',width=6,joint='curve');x,y=points[-1];a,b=points[-2]
 triangle=[(x,y),(x-20,y-12),(x-20,y+12)] if x>a else [(x,y),(x+20,y-12),(x+20,y+12)] if x<a else [(x,y),(x-12,y-20),(x+12,y-20)]
 draw.polygon(triangle,fill='#6382aa')
text(70,60,'TROLLEY STUDIO',25,color='#285cdb',heavy=True,anchor='lm')
text(70,120,'From saved scans to confirmed parking',43,heavy=True,anchor='lm')
text(70,174,'One shared area: A1-A25 beside B1-B25. Station 1 and 2 are scan points.',28,color='#4b607a',anchor='lm')
box(70,245,'1 Station 1: save scan',['Saved order + material + quantity','New completed Moulding row'])
box(575,245,'2 Reserve a free place',['Review the cart and quantity','Show the destination, e.g. A3'])
box(1080,245,'3 Park and confirm',['Worker parks the correct cart','SQL Occupied; queue Excel M'],'#edf2ff')
arrow([(520,350),(575,350)]);arrow([(1025,350),(1080,350)])
arrow([(1305,455),(1305,510),(295,510),(295,565)])
box(70,565,'4 Station 2: save scan',['PAINT IAM outgoing record','Find an exact occupied load'])
box(575,565,'5 Verify the departure',['Choose source if order repeats','Check whole load left; place empty'])
box(1080,565,'6 Confirm release',['Keep the assignment history','SQL state becomes Available'],'#eaf6ef')
arrow([(520,670),(575,670)]);arrow([(1025,670),(1080,670)])
draw.rounded_rectangle((70,845,1530,1010),radius=18,fill='#fff4df',outline='#e4c37d',width=2)
text(105,882,'Unclear record? Review first.',29,heavy=True,anchor='lm')
text(105,930,'Flagged source rows, partial loads, changed rows and stale sources stay blocked.',27,anchor='lm')
text(105,973,'Review notes document findings; they do not approve a parking movement.',26,color='#6e582e',anchor='lm')
text(70,1080,'Data boundary',29,heavy=True,anchor='lm')
text(70,1130,'Track work/load + assigned position. Interchangeable carts need no permanent ID.',26,anchor='lm')
text(70,1175,'Column M: guarded write after confirmation; shared-file write permission is required.',25,color='#4b607a',anchor='lm')
text(70,1220,'Before use: physical starting inventory, agreed supervisor rules and a supervised work cycle.',25,color='#4b607a',anchor='lm')
target=HERE/'images/trolley-project-flow.png';target.parent.mkdir(exist_ok=True);image.save(target)
print(target)
