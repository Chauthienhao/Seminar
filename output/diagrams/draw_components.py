"""Render UML component views for the museum project as PNG + editable SVG.

The drawing is a logical component view of the checked-in implementation.
Solid ball/socket assemblies are provided/required interfaces, square marks
are ports, and dashed open arrows are use dependencies.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math
import html

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output' / 'diagrams'
OUT.mkdir(parents=True, exist_ok=True)
FONT_DIR = Path('C:/Windows/Fonts')
INK = '#203047'
LINE = '#45617a'
MUTED = '#52677c'
WHITE = '#ffffff'
BLUE = '#dcecf8'
BLUE_EDGE = '#3777a5'
GREEN = '#e3f2e8'
GREEN_EDGE = '#3b805d'
GOLD = '#fff1cf'
GOLD_EDGE = '#a57a24'
PURPLE = '#eee6f7'
PURPLE_EDGE = '#7b5b99'


class Canvas:
    def __init__(self, w, h, name):
        self.w, self.h, self.name, self.scale = w, h, name, 3
        self.im = Image.new('RGB', (w*3, h*3), WHITE)
        self.d = ImageDraw.Draw(self.im)
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">', f'<rect width="{w}" height="{h}" fill="white"/>']
        self.fonts = {}

    def font(self, size, bold=False):
        k = (size, bold)
        if k not in self.fonts:
            self.fonts[k] = ImageFont.truetype(str(FONT_DIR / ('arialbd.ttf' if bold else 'arial.ttf')), round(size*3))
        return self.fonts[k]

    def text(self, x, y, s, size=26, bold=False, color=INK, align='left'):
        # Top positions use each font's true glyph bounding box.
        f = self.font(size, bold)
        width = f.getlength(s)/3
        if align == 'center': x -= width/2
        if align == 'right': x -= width
        assert x >= -0.01 and x + width <= self.w + 0.01, (self.name, s, x, width)
        self.d.text((round(x*3), round(y*3)), s, font=f, fill=color, anchor='lt')
        self.svg.append(f'<text x="{x}" y="{y}" dominant-baseline="text-before-edge" font-family="Arial, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{html.escape(s)}</text>')
        return width

    def rect(self, x, y, w, h, fill=WHITE, stroke=LINE, width=2.5):
        self.d.rectangle(tuple(round(z*3) for z in (x,y,x+w,y+h)), fill=fill, outline=stroke, width=round(width*3))
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>')

    def poly(self, pts, color=LINE, width=2.5, dashed=False):
        if dashed:
            for (ax,ay),(bx,by) in zip(pts,pts[1:]):
                dx,dy=bx-ax,by-ay
                length=math.hypot(dx,dy)
                for n in range(0, math.ceil(length), 15):
                    e=min(n+8,length)
                    self.d.line([(round((ax+dx*n/length)*3),round((ay+dy*n/length)*3)),(round((ax+dx*e/length)*3),round((ay+dy*e/length)*3))], fill=color,width=round(width*3))
        else:
            self.d.line([(round(x*3),round(y*3)) for x,y in pts], fill=color,width=round(width*3),joint='curve')
        self.svg.append('<polyline points="'+' '.join(f'{x},{y}' for x,y in pts)+f'" fill="none" stroke="{color}" stroke-width="{width}"'+(' stroke-dasharray="8 7"' if dashed else '')+'/>')

    def circle(self, x,y,r=9,fill=WHITE,color=LINE):
        self.d.ellipse(tuple(round(z*3) for z in (x-r,y-r,x+r,y+r)),fill=fill,outline=color,width=round(2.6*3))
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{color}" stroke-width="2.6"/>')

    def socket(self,x,y,opens='right',r=15):
        # Draw the half circle opposite the direction of the provider.
        angles={'right':(90,270),'left':(-90,90),'down':(180,360),'up':(0,180)}[opens]
        points=[]
        for i in range(41):
            a=math.radians(angles[0]+(angles[1]-angles[0])*i/40)
            points.append((x+r*math.cos(a),y+r*math.sin(a)))
        self.poly(points,width=2.8)

    def arrow(self,pts):
        self.poly(pts,dashed=True)
        a,b=pts[-2:]
        dx,dy=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dy); ux,uy=dx/length,dy/length
        self.poly([(b[0]-ux*15-uy*8,b[1]-uy*15+ux*8),b,(b[0]-ux*15+uy*8,b[1]-uy*15-ux*8)])

    def icon(self,x,y,color=LINE,fill=WHITE):
        self.rect(x,y,25,29,fill,color,1.8)
        self.rect(x-6,y+5,12,7,fill,color,1.8)
        self.rect(x-6,y+18,12,7,fill,color,1.8)

    def component(self,x,y,w,h,name,detail=(),fill=WHITE,edge=LINE,outer=False,name_size=29):
        self.rect(x,y,w,h,fill,edge,2.6)
        self.icon(x+w-38,y+13,edge,fill)
        if w < 400:
            self.text(x+15,y+15,'«component»',20,color=edge)
        else:
            self.text(x+w/2,y+15,'«component»',22,color=edge,align='center')
        self.text(x+w/2,y+45,name,name_size,bold=True,align='center')
        if detail:
            for i,s in enumerate(detail):
                self.text(x+w/2,y+87+i*31,s,24,color=MUTED,align='center')

    def port(self,x,y,color=LINE,fill=WHITE):
        self.rect(x-6,y-6,12,12,fill,color,2)

    def assembly_h(self, req, prov, x, y, label, sub='', label_y=None, color=LINE):
        # Required at left, provided at right; use explicit polylines for routes.
        self.poly(req+[(x-15,y)],color)
        self.socket(x,y,'right')
        self.poly(prov+[(x+9,y)],color)
        self.circle(x,y,9)
        ly=y-50 if label_y is None else label_y
        self.text(x,ly,label,24,bold=True,align='center')
        if sub: self.text(x,ly+29,sub,22,color=MUTED,align='center')

    def assembly_v(self, req, prov, x,y,label,sub='',label_x=None,label_y=None,align='left'):
        self.poly(req+[(x,y-15)])
        self.socket(x,y,'down')
        self.poly(prov+[(x,y+9)])
        self.circle(x,y,9)
        lx=x+38 if label_x is None else label_x
        ly=y-27 if label_y is None else label_y
        self.text(lx,ly,label,24,bold=True,align=align)
        if sub: self.text(lx,ly+29,sub,22,color=MUTED,align=align)

    def legend(self,y):
        self.rect(40,y,self.w-80,81,'#f3f6fa','#cbd6e2',1.5)
        self.poly([(62,y+29),(85,y+29)])
        self.circle(94,y+29,9)
        self.text(115,y+15,'Cung cấp',24)
        self.poly([(310,y+29),(335,y+29)])
        self.socket(350,y+29,'right')
        self.text(375,y+15,'Yêu cầu',24)
        self.port(585,y+29)
        self.text(607,y+15,'Cổng',24)
        self.arrow([(780,y+29),(856,y+29)])
        self.text(880,y+15,'Phụ thuộc / sử dụng',24)
        self.text(62,y+51,'Nét liền: kết nối giao diện hoặc ủy quyền qua cổng; khung lớn chứa thành phần con.',22,color=MUTED)

    def save(self):
        self.svg.append('</svg>')
        png=OUT/(self.name+'.png'); svg=OUT/(self.name+'.svg')
        self.im.save(png,optimize=True,dpi=(300,300))
        svg.write_text('\n'.join(self.svg),encoding='utf-8')
        print(f'{self.name}: {self.w}x{self.h}; {png.stat().st_size} bytes')


def overview():
    c=Canvas(1460,1640,'museum-components-overview')
    c.text(40,24,'LƯỢC ĐỒ COMPONENT - TỔNG QUAN',41,bold=True)
    c.text(40,80,'Các component và hợp đồng giao tiếp thực tế của project',26,color=MUTED)

    c.component(40,140,500,745,'Client - React SPA',fill=GREEN,edge=GREEN_EDGE,outer=True)
    c.component(910,140,510,745,'Backend - FastAPI',fill=GOLD,edge=GOLD_EDGE,outer=True)
    c.component(75,250,200,145,'Visitor UI',('Tra cứu · QR','Bản đồ · audio'),fill=WHITE,edge=GREEN_EDGE,name_size=27)
    c.component(305,250,200,145,'CMS UI',('Quản trị · tour','GPS · in QR'),fill=WHITE,edge=GREEN_EDGE,name_size=27)
    c.component(75,465,430,140,'HTTP API Clients',('api.js · adminApi.js',),fill=WHITE,edge=GREEN_EDGE)
    c.component(75,710,430,145,'Media / Map / QR',('HTML audio · Leaflet','qr-scanner · qrcode'),fill=WHITE,edge=GREEN_EDGE)
    c.arrow([(175,395),(175,465)])
    c.arrow([(405,395),(405,465)])

    c.component(945,250,440,145,'Application Services',('Auth · Audio · Map · Upload',),fill=WHITE,edge=GOLD_EDGE,name_size=28)
    c.component(945,465,440,140,'HTTP API Routers',('Visitor Router · Admin Router',),fill=WHITE,edge=GOLD_EDGE,name_size=28)
    c.component(945,710,440,145,'Data Access / Files',('Repositories · SQLAlchemy','StaticFiles /uploads'),fill=WHITE,edge=GOLD_EDGE,name_size=28)
    c.arrow([(1165,465),(1165,395)])
    c.arrow([(1385,325),(1400,325),(1400,780),(1385,780)])

    for y in (505,570):
        c.poly([(505,y),(540,y)]); c.port(540,y,GREEN_EDGE,GREEN)
        c.poly([(910,y),(945,y)]); c.port(910,y,GOLD_EDGE,GOLD)
    c.assembly_h([(540,505)],[(910,505)],725,505,'IPublicMuseumAPI','HTTP JSON /api',label_y=447)
    c.assembly_h([(540,570)],[(910,570)],725,570,'IAdminMuseumAPI','/api/admin · JWT*',label_y=592)

    # Images are browser resources, distinct from the JSON API facade.
    c.poly([(505,770),(522,770),(522,680),(540,680)])
    c.port(540,680,GREEN_EDGE,GREEN)
    c.poly([(910,680),(928,680),(928,770),(945,770)])
    c.port(910,680,GOLD_EDGE,GOLD)
    c.assembly_h([(540,680)],[(910,680)],725,680,'IImageHTTP','GET /uploads/*',label_y=702)

    c.component(40,1060,500,190,'TTS Service - FastAPI',('GET /synthesize → MP3','gTTS · cache LRU trong RAM'),fill=PURPLE,edge=PURPLE_EDGE,name_size=29)
    c.component(910,1060,510,190,'MySQL Data Store',('museum_audio_guide','8 bảng dữ liệu'),fill=BLUE,edge=BLUE_EDGE)
    c.poly([(290,855),(290,885)]); c.port(290,885,GREEN_EDGE,GREEN)
    c.port(290,1060,PURPLE_EDGE,PURPLE)
    c.assembly_v([(290,885)],[(290,1060)],290,972,'IAudioSynthesis','GET /synthesize → MP3',label_x=338,label_y=937)
    c.poly([(1165,855),(1165,885)]); c.port(1165,885,GOLD_EDGE,GOLD)
    c.port(1165,1060,BLUE_EDGE,BLUE)
    c.assembly_v([(1165,885)],[(1165,1060)],1165,972,'MySQL Protocol','SQLAlchemy / PyMySQL',label_x=1123,label_y=937,align='right')

    c.component(40,1350,500,120,'OpenStreetMap',('Dịch vụ tile bản đồ bên ngoài',),fill=BLUE,edge=BLUE_EDGE)
    c.component(910,1350,510,120,'Google Translate TTS',('Dịch vụ ngoài, được gọi qua gTTS',),fill=PURPLE,edge=PURPLE_EDGE,name_size=28)

    # Client Leaflet requests OSM directly. Route outside the composite frame.
    c.poly([(75,790),(40,790)]); c.port(40,790,GREEN_EDGE,GREEN)
    c.poly([(40,790),(20,790),(20,1290-15)])
    c.socket(20,1290,'down')
    c.poly([(40,1410),(20,1410),(20,1299)])
    c.circle(20,1290,9); c.port(40,1410,BLUE_EDGE,BLUE)
    c.text(60,1280,'IMapTiles · HTTPS',25,bold=True)

    # TTS, not the main backend, calls the remote Google synthesis service.
    c.port(540,1155,PURPLE_EDGE,PURPLE)
    c.port(910,1410,PURPLE_EDGE,PURPLE)
    c.assembly_h([(540,1155),(725,1155),(725,1410)],[(910,1410)],825,1410,'IGoogleTTS','gTTS / HTTPS',label_y=1350)
    c.text(40,1500,'* Đăng nhập không cần JWT; các API quản trị còn lại yêu cầu Bearer token.',23,color=MUTED)
    c.legend(1540)
    c.save()


def backend_detail():
    c=Canvas(1460,1480,'museum-components-backend')
    c.text(40,24,'COMPONENT VÀ THÀNH PHẦN CON BACKEND',40,bold=True)
    c.text(40,78,'Các nhóm module nằm trong một ứng dụng FastAPI',26,color=MUTED)
    c.component(40,190,1380,1020,'Backend chính - FastAPI',fill=GOLD,edge=GOLD_EDGE,outer=True)

    # Provided REST interfaces delegated through the Backend ports to routers.
    for x,label in [(300,'IPublicMuseumAPI'),(1150,'IAdminMuseumAPI')]:
        c.text(x,117,label,24,bold=True,align='center')
        c.circle(x,157,9)
        c.poly([(x,166),(x,190)])
        c.port(x,190,GOLD_EDGE,GOLD)

    c.component(90,300,1280,200,'API Layer',fill='#fff9e9',edge=GOLD_EDGE)
    c.component(120,382,350,103,'Visitor Router',edge=GOLD_EDGE,name_size=27)
    c.component(515,382,350,103,'Admin Router',edge=GOLD_EDGE,name_size=27)
    c.component(955,382,380,103,'JWT Guard / Security',edge=GOLD_EDGE,name_size=27)
    # Delegation reaches the corresponding concrete router; avoid crossing labels.
    c.poly([(300,190),(300,382)])
    c.poly([(1150,190),(1150,278),(550,278),(550,382)])
    c.port(300,300,GOLD_EDGE,'#fff9e9')
    c.port(550,300,GOLD_EDGE,'#fff9e9')
    c.arrow([(865,433),(955,433)])

    c.component(90,610,1280,235,'Business Services',fill='#fff9e9',edge=GOLD_EDGE)
    c.component(120,708,270,116,'AuthService',('Đăng nhập · JWT',),edge=GOLD_EDGE,name_size=27)
    c.component(435,708,270,116,'AudioService',('Hiện vật · audio URL',),edge=GOLD_EDGE,name_size=27)
    c.component(750,708,270,116,'MapService',('Phòng · POI · tour',),edge=GOLD_EDGE,name_size=27)
    c.component(1065,708,275,116,'Upload Service',('Lưu / xóa ảnh',),edge=GOLD_EDGE,name_size=27)
    c.arrow([(730,500),(730,610)])
    c.text(760,545,'Gọi nghiệp vụ',24,color=MUTED)

    c.component(90,955,760,200,'Repositories / Data Access',('Artifact · PlayLog · POI · Room · Tour · User','SQLAlchemy ORM · Session'),fill=WHITE,edge=GOLD_EDGE,name_size=29)
    c.component(960,955,410,200,'Files / StaticFiles',('uploads/artifacts/','StaticFiles → /uploads/*'),fill=WHITE,edge=GOLD_EDGE,name_size=29)
    c.arrow([(730,845),(730,955)])
    c.arrow([(1200,845),(1200,955)])
    c.text(765,890,'Đọc / ghi dữ liệu',24,color=MUTED)
    c.text(1227,887,'File I/O',24,color=MUTED)
    # Guard performs a direct user lookup through UserRepository.
    c.arrow([(90,460),(65,460),(65,1070),(90,1070)])
    c.text(105,877,'JWT Guard tra UserRepository trực tiếp',23,color=MUTED)

    c.poly([(460,1155),(460,1210)])
    c.port(460,1210,GOLD_EDGE,GOLD)
    c.assembly_v([(460,1210)],[(460,1330)],460,1270,'MySQL Protocol','SQLAlchemy / PyMySQL',label_x=510,label_y=1232)
    c.component(220,1330,480,115,'MySQL Data Store',('museum_audio_guide',),fill=BLUE,edge=BLUE_EDGE)
    c.text(790,1240,'StaticFiles đọc cùng thư mục',25,color=MUTED)
    c.text(790,1275,'mà Upload Service ghi ảnh.',25,color=MUTED)
    c.text(790,1350,'Các đường nét đứt giữa nhóm biểu diễn',24,color=MUTED)
    c.text(790,1383,'phụ thuộc tổng hợp, không phải HTTP.',24,color=MUTED)
    c.save()


if __name__ == '__main__':
    overview()
    backend_detail()
