"""Add editable UML components to the existing COMPONENT page only.

The other diagram pages remain byte-for-byte identical. Nodes, nested groups,
ports, provided/required symbols and connectors are native mxGraph cells.
"""
from pathlib import Path
import xml.etree.ElementTree as ET
import re
import html
import hashlib
import json

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'PRD.original.drawio'
OUTPUT = HERE / 'PRD.component.drawio'
PAGE_ID = 'fHYijRM1O2bpKydIT-LX'
INK, LINE, MUTED = '#203047', '#45617a', '#52677c'
GREEN, GREEN_EDGE = '#e3f2e8', '#3b805d'
GOLD, GOLD_EDGE = '#fff1cf', '#a57a24'
BLUE, BLUE_EDGE = '#dcecf8', '#3777a5'
PURPLE, PURPLE_EDGE = '#eee6f7', '#7b5b99'


class Model:
    def __init__(self):
        self.model = ET.Element('mxGraphModel', {
            'dx':'0','dy':'0','grid':'1','gridSize':'10','guides':'1',
            'tooltips':'1','connect':'1','arrows':'1','fold':'1','page':'0',
            'pageScale':'1','pageWidth':'1600','pageHeight':'1800',
            'math':'0','shadow':'0','background':'#ffffff',
        })
        self.root = ET.SubElement(self.model,'root')
        ET.SubElement(self.root,'mxCell',{'id':'0'})
        ET.SubElement(self.root,'mxCell',{'id':'1','parent':'0'})
        self.absolute = {'1':(0,0,0,0)}
        self.cells = {}

    def vertex(self,id,x,y,w,h,value='',style='',parent='1',absolute=True):
        if absolute:
            px,py,*_ = self.absolute[parent]
            local_x,local_y = x-px,y-py
        else:
            px,py,*_ = self.absolute[parent]
            local_x,local_y=x,y
            x,y=px+x,py+y
        c=ET.SubElement(self.root,'mxCell',{'id':id,'value':value,'style':style,'vertex':'1','parent':parent})
        ET.SubElement(c,'mxGeometry',{'x':str(local_x),'y':str(local_y),'width':str(w),'height':str(h),'as':'geometry'})
        self.absolute[id]=(x,y,w,h)
        self.cells[id]=c
        return id

    def text(self,id,x,y,w,h,text,size=25,bold=False,parent='1',color=INK,align='left'):
        return self.vertex(id,x,y,w,h,html.escape(text),
            f'text;html=1;whiteSpace=wrap;strokeColor=none;fillColor=none;align={align};verticalAlign=top;fontFamily=Arial;fontSize={size};fontColor={color};fontStyle={1 if bold else 0};spacing=0;',parent)

    def board(self,id,x,y,w,h):
        return self.vertex(id,x,y,w,h,'','group;container=1;collapsible=0;recursiveResize=0;connectable=0;',parent='1')

    def component(self,id,x,y,w,h,name,details=(),fill='#ffffff',stroke=LINE,parent='1',size=28):
        # A native UML component is a rectangle with stereotype + component icon.
        # The single HTML label remains editable by double-clicking the component.
        stereo_align='left' if w<400 else 'center'
        parts=[f'<div style="text-align:{stereo_align};font-size:20px;line-height:20px;color:{stroke};">&lt;&lt;component&gt;&gt;</div>',
               f'<div style="font-size:{size}px;line-height:{size+3}px;font-weight:bold;margin-top:5px;color:{INK};">{html.escape(name)}</div>']
        if details:
            parts.append('<div style="font-size:23px;color:'+MUTED+';margin-top:12px;line-height:1.2;">'+'<br>'.join(html.escape(d) for d in details)+'</div>')
        self.vertex(id,x,y,w,h,''.join(parts),
            f'rounded=0;whiteSpace=wrap;html=1;container=1;collapsible=0;recursiveResize=0;fillColor={fill};strokeColor={stroke};strokeWidth=2.5;align=center;verticalAlign=top;spacingTop=13;spacingLeft=13;spacingRight=13;fontFamily=Arial;fontColor={INK};',parent)
        ico=f'fillColor={fill};strokeColor={stroke};strokeWidth=1.8;movable=0;resizable=0;rotatable=0;editable=0;connectable=0;selectable=0;'
        self.vertex(id+'-icon',w-34,14,23,27,'',ico,parent=id,absolute=False)
        self.vertex(id+'-icon-tab1',w-40,19,12,7,'',ico,parent=id,absolute=False)
        self.vertex(id+'-icon-tab2',w-40,32,12,7,'',ico,parent=id,absolute=False)
        return id

    def port(self,id,owner,fx,fy,fill='#ffffff',stroke=LINE):
        x,y,w,h=self.absolute[owner]
        c=ET.SubElement(self.root,'mxCell',{'id':id,'value':'','style':f'shape=rectangle;perimeter=rectanglePerimeter;fillColor={fill};strokeColor={stroke};strokeWidth=2;resizable=0;rotatable=0;','vertex':'1','parent':owner})
        g=ET.SubElement(c,'mxGeometry',{'x':str(fx),'y':str(fy),'width':'12','height':'12','relative':'1','as':'geometry'})
        ET.SubElement(g,'mxPoint',{'x':'-6','y':'-6','as':'offset'})
        self.absolute[id]=(x+w*fx-6,y+h*fy-6,12,12)
        self.cells[id]=c
        return id

    def edge(self,id,source,target,parent,points=(),dependency=False,exit=None,entry=None):
        style=f'edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor={LINE};strokeWidth=2.5;startArrow=none;endArrow={"open" if dependency else "none"};endFill=0;'
        if dependency: style+='dashed=1;dashPattern=8 6;endSize=13;jumpStyle=gap;jumpSize=6;'
        if exit is not None: style+=f'exitX={exit[0]};exitY={exit[1]};exitPerimeter=0;'
        if entry is not None: style+=f'entryX={entry[0]};entryY={entry[1]};entryPerimeter=0;'
        c=ET.SubElement(self.root,'mxCell',{'id':id,'style':style,'edge':'1','parent':parent,'source':source,'target':target})
        g=ET.SubElement(c,'mxGeometry',{'relative':'1','as':'geometry'})
        if points:
            arr=ET.SubElement(g,'Array',{'as':'points'})
            px,py,*_=self.absolute[parent]
            for x,y in points: ET.SubElement(arr,'mxPoint',{'x':str(x-px),'y':str(y-py)})
        self.cells[id]=c
        return id

    def interface(self,id,cx,cy,parent,orientation='h',label='',sub='',label_y=None,label_x=None):
        grp=self.vertex(id,cx-17,cy-17,34,34,'','group;container=1;connectable=0;recursiveResize=0;',parent)
        # Default requiredInterface is a half-circle; east opens toward a provider
        # on the right, south opens toward a provider below the consumer.
        direction='east' if orientation=='h' else 'south'
        self.vertex(id+'-socket',cx-15,cy-15,30,30,'',f'shape=requiredInterface;direction={direction};fillColor=none;strokeColor={LINE};strokeWidth=2.5;resizable=0;rotatable=1;',grp)
        self.vertex(id+'-ball',cx-9,cy-9,18,18,'',f'ellipse;perimeter=ellipsePerimeter;aspect=fixed;fillColor=#ffffff;strokeColor={LINE};strokeWidth=2.5;resizable=0;',grp)
        if label:
            lx=cx-180 if label_x is None else label_x
            ly=cy-63 if label_y is None else label_y
            self.text(id+'-label',lx,ly,360,28,label,24,True,parent=grp,align='center')
            if sub:self.text(id+'-sub',lx,ly+29,360,27,sub,22,parent=grp,color=MUTED,align='center')
        return id+'-socket',id+'-ball'

    def assembly(self,id,consumer,provider,cx,cy,parent,orientation='h',label='',sub='',consumer_points=(),provider_points=(),label_y=None,label_x=None):
        socket,ball=self.interface(id,cx,cy,parent,orientation,label,sub,label_y,label_x)
        if orientation=='h':
            self.edge(id+'-requires',consumer,socket,parent,consumer_points,entry=(0,.5))
            self.edge(id+'-provides',provider,ball,parent,provider_points,entry=(1,.5))
        else:
            self.edge(id+'-requires',consumer,socket,parent,consumer_points,entry=(.5,0))
            self.edge(id+'-provides',provider,ball,parent,provider_points,entry=(.5,1))


m=Model()


def overview():
    b=m.board('component-overview',40,40,1460,1720)
    def P(x,y):return x+40,y+40
    def comp(id,x,y,w,h,name,details=(),fill='#ffffff',stroke=LINE,parent=b,size=28):
        return m.component(id,*P(x,y),w,h,name,details,fill,stroke,parent,size)
    def txt(id,x,y,w,h,s,size=25,bold=False,color=INK):return m.text(id,*P(x,y),w,h,s,size,bold,b,color)
    txt('overview-title',40,24,1380,50,'1. LƯỢC ĐỒ COMPONENT - TỔNG QUAN',40,True)
    txt('overview-sub',40,82,1380,40,'Project Museum Audio Guide | UML component và giao diện',26,color=MUTED)
    client=comp('client',40,140,500,745,'Client - React SPA',fill=GREEN,stroke=GREEN_EDGE)
    backend=comp('backend',910,140,510,745,'Backend - FastAPI',fill=GOLD,stroke=GOLD_EDGE)
    visitor=comp('visitor-ui',75,250,200,145,'Visitor UI',('Tra cứu · QR','Bản đồ · audio'),parent=client,stroke=GREEN_EDGE,size=26)
    cms=comp('cms-ui',305,250,200,145,'CMS UI',('Quản trị · tour','GPS · in QR'),parent=client,stroke=GREEN_EDGE,size=26)
    clients=comp('api-clients',75,465,430,140,'HTTP API Clients',('api.js · adminApi.js',),parent=client,stroke=GREEN_EDGE)
    media=comp('media-map-qr',75,710,430,145,'Media / Map / QR',('HTML audio · Leaflet','qr-scanner · qrcode'),parent=client,stroke=GREEN_EDGE)
    m.edge('visitor-uses-clients',visitor,clients,b,dependency=True,exit=(.5,1),entry=(.23,0))
    m.edge('cms-uses-clients',cms,clients,b,dependency=True,exit=(.5,1),entry=(.77,0))
    m.edge('visitor-uses-media',visitor,media,b,[P(58,320),P(58,760)],True,exit=(0,.5),entry=(0,.35))
    m.edge('cms-uses-media',cms,media,b,[P(520,320),P(520,650),P(400,650)],True,exit=(1,.5),entry=(.76,0))
    services=comp('application-services',945,250,440,145,'Application Services',('Auth · Audio · Map · Upload',),parent=backend,stroke=GOLD_EDGE)
    routers=comp('http-routers',945,465,440,140,'HTTP API Routers',('Visitor Router · Admin Router',),parent=backend,stroke=GOLD_EDGE)
    data=comp('data-files',945,710,440,145,'Data Access / Files',('Repositories · SQLAlchemy','StaticFiles /uploads'),parent=backend,stroke=GOLD_EDGE)
    m.edge('routers-uses-services',routers,services,b,dependency=True,exit=(.5,0),entry=(.5,1))
    m.edge('services-use-data',services,data,b,[P(1400,325),P(1400,780)],True,exit=(1,.5),entry=(1,.5))
    for key,y,label,sub,ly in [('public',505,'IPublicMuseumAPI','HTTP JSON /api',447),('admin',570,'IAdminMuseumAPI','/api/admin · JWT*',592)]:
        cp=m.port('client-'+key,client,1,(y-140)/745,GREEN,GREEN_EDGE)
        bp=m.port('backend-'+key,backend,0,(y-140)/745,GOLD,GOLD_EDGE)
        m.edge('delegate-client-'+key,clients,cp,b,exit=(1,(y-465)/140),entry=(.5,.5))
        m.edge('delegate-backend-'+key,bp,routers,b,exit=(.5,.5),entry=(0,(y-465)/140))
        m.assembly('interface-'+key,cp,bp,*P(725,y),b,label=label,sub=sub,label_y=P(0,ly)[1])
    ci=m.port('client-images',client,1,(680-140)/745,GREEN,GREEN_EDGE)
    bi=m.port('backend-images',backend,0,(680-140)/745,GOLD,GOLD_EDGE)
    m.edge('delegate-client-images',media,ci,b,[P(522,770),P(522,680)],exit=(1,.42),entry=(.5,.5))
    m.edge('delegate-backend-images',bi,data,b,[P(928,680),P(928,770)],exit=(.5,.5),entry=(0,.42))
    m.assembly('interface-images',ci,bi,*P(725,680),b,label='IImageHTTP',sub='GET /uploads/*',label_y=P(0,702)[1])
    tts=comp('tts-service',40,1060,500,190,'TTS Service - FastAPI',('GET /synthesize → MP3','gTTS · cache LRU trong RAM'),fill=PURPLE,stroke=PURPLE_EDGE)
    db=comp('mysql',910,1060,510,190,'MySQL Data Store',('museum_audio_guide','8 bảng dữ liệu'),fill=BLUE,stroke=BLUE_EDGE)
    ct=m.port('client-tts',client,.5,1,GREEN,GREEN_EDGE)
    tt=m.port('tts-audio',tts,.5,0,PURPLE,PURPLE_EDGE)
    m.edge('delegate-client-tts',media,ct,b,exit=(.5,1),entry=(.5,.5))
    m.assembly('interface-audio',ct,tt,*P(290,972),b,'v','IAudioSynthesis','GET /synthesize → MP3',label_y=P(0,935)[1],label_x=P(315,0)[0])
    bd=m.port('backend-sql',backend,.5,1,GOLD,GOLD_EDGE)
    ds=m.port('mysql-sql',db,.5,0,BLUE,BLUE_EDGE)
    m.edge('delegate-data-sql',data,bd,b,exit=(.5,1),entry=(.5,.5))
    m.assembly('interface-sql',bd,ds,*P(1165,972),b,'v','MySQL Protocol','SQLAlchemy / PyMySQL',label_y=P(0,935)[1],label_x=P(755,0)[0])
    osm=comp('openstreetmap',40,1350,500,120,'OpenStreetMap',('Dịch vụ tile bản đồ bên ngoài',),fill=BLUE,stroke=BLUE_EDGE)
    google=comp('google-tts',910,1350,510,120,'Google Translate TTS',('Dịch vụ ngoài, được gọi qua gTTS',),fill=PURPLE,stroke=PURPLE_EDGE)
    cm=m.port('client-tiles',client,0,(790-140)/745,GREEN,GREEN_EDGE)
    op=m.port('osm-tiles',osm,0,.5,BLUE,BLUE_EDGE)
    m.edge('delegate-map-tiles',media,cm,b,exit=(0,.55),entry=(.5,.5))
    m.assembly('interface-tiles',cm,op,*P(20,1290),b,'v','IMapTiles','HTTPS /{z}/{x}/{y}.png',consumer_points=[P(20,790)],provider_points=[P(20,1410)],label_y=P(0,1277)[1],label_x=P(55,0)[0])
    tg=m.port('tts-google',tts,1,.5,PURPLE,PURPLE_EDGE)
    gp=m.port('google-speech',google,0,.5,PURPLE,PURPLE_EDGE)
    m.assembly('interface-google',tg,gp,*P(825,1410),b,'h','IGoogleTTS','gTTS / HTTPS',consumer_points=[P(725,1155),P(725,1410)],label_y=P(0,1350)[1],label_x=P(650,0)[0])
    txt('overview-note-jwt',40,1500,1370,35,'* Login không cần token; các API quản trị còn lại yêu cầu JWT Bearer.',23,color=MUTED)
    m.vertex('overview-legend',*P(40,1545),1380,125,'',f'fillColor=#f3f6fa;strokeColor=#cbd6e2;container=1;',b)
    txt('overview-legend-1',60,1560,1340,35,'○ Cung cấp  |  ổ cắm: yêu cầu  |  □ Cổng  |  nét đứt → thành phần được dùng',25)
    txt('overview-legend-2',60,1600,1340,55,'Nét liền: lắp ghép giao diện / ủy quyền. Audio thu sẵn tải theo audio_url; nhánh TTS do trình duyệt gọi trực tiếp.',23,color=MUTED)


def backend_detail():
    ox,oy=1650,40
    b=m.board('backend-detail',ox,oy,1460,1660)
    def P(x,y):return x+ox,y+oy
    def comp(id,x,y,w,h,name,details=(),fill='#ffffff',stroke=GOLD_EDGE,parent=None,size=28):
        return m.component(id,*P(x,y),w,h,name,details,fill,stroke,parent or b,size)
    def txt(id,x,y,w,h,s,size=25,bold=False,color=INK):return m.text(id,*P(x,y),w,h,s,size,bold,b,color)
    txt('detail-title',40,24,1380,50,'2. THÀNH PHẦN CON BACKEND',40,True)
    txt('detail-sub',40,80,1380,40,'Các module logic trong cùng một ứng dụng FastAPI',26,color=MUTED)
    server=comp('detail-server',40,190,1380,1020,'Backend chính - FastAPI',fill=GOLD)
    api=comp('detail-api',90,300,1280,200,'API Layer',fill='#fff9e9',parent=server)
    vr=comp('detail-visitor',120,382,350,103,'Visitor Router',parent=api,size=27)
    ar=comp('detail-admin',515,382,350,103,'Admin Router',parent=api,size=27)
    guard=comp('detail-guard',955,382,380,103,'JWT Guard / Security',parent=api,size=27)
    m.edge('detail-admin-uses-guard',ar,guard,b,dependency=True,exit=(1,.5),entry=(0,.5))
    for key,px,child,childx in [('public',300,vr,300),('admin',1150,ar,550)]:
        sp=m.port('detail-server-'+key,server,(px-40)/1380,0,GOLD,GOLD_EDGE)
        ap=m.port('detail-api-'+key,api,(childx-90)/1280,0,'#fff9e9',GOLD_EDGE)
        m.edge('detail-delegate-'+key,sp,ap,b,[P(px,278),P(childx,278)] if px!=childx else [],exit=(.5,.5),entry=(.5,.5))
        m.edge('detail-delegate-router-'+key,ap,child,b,exit=(.5,.5),entry=((childx-(120 if key=='public' else 515))/350,0))
        ball=m.vertex('detail-provided-'+key,*P(px-9,148),18,18,'',f'ellipse;perimeter=ellipsePerimeter;fillColor=#ffffff;strokeColor={LINE};strokeWidth=2.5;',b)
        m.edge('detail-provided-stem-'+key,sp,ball,b,exit=(.5,.5),entry=(.5,1))
        txt('detail-label-'+key,px-190,117,380,35,'IPublicMuseumAPI' if key=='public' else 'IAdminMuseumAPI',24,True)
    services=comp('detail-services',90,610,1280,235,'Business Services',fill='#fff9e9',parent=server)
    auth=comp('detail-auth',120,708,270,116,'AuthService',('Đăng nhập · JWT',),parent=services,size=27)
    audio=comp('detail-audio',435,708,270,116,'AudioService',('Hiện vật · audio URL',),parent=services,size=27)
    maps=comp('detail-map',750,708,270,116,'MapService',('Phòng · POI · tour',),parent=services,size=27)
    upload=comp('detail-upload',1065,708,275,116,'Upload Service',('Lưu / xóa ảnh',),parent=services,size=27)
    m.edge('detail-api-services',api,services,b,dependency=True,exit=(.5,1),entry=(.5,0))
    txt('detail-api-services-label',760,545,500,35,'Phụ thuộc nhóm nghiệp vụ',24,color=MUTED)
    repos=comp('detail-repositories',90,955,760,200,'Repositories / Data Access',('Artifact · PlayLog · POI · Room · Tour · User','SQLAlchemy ORM · Session'),parent=server)
    files=comp('detail-files',960,955,410,200,'Files / StaticFiles',('uploads/artifacts/','StaticFiles → /uploads/*'),parent=server)
    m.edge('detail-services-repos',services,repos,b,dependency=True,exit=(.5,1),entry=(.84,0))
    m.edge('detail-upload-files',upload,files,b,dependency=True,exit=(.5,1),entry=(.6,0))
    # Actual direct lookup: source is the JWT Guard component, not the API frame.
    m.edge('detail-guard-userrepo',guard,repos,b,[P(1390,430),P(1390,920),P(875,920),P(875,1080)],True,exit=(1,.5),entry=(1,.6))
    txt('detail-guard-note',105,875,560,60,'JWT Guard dùng UserRepository trực tiếp.',23,color=MUTED)
    txt('detail-data-note',765,887,210,55,'Đọc / ghi dữ liệu',23,color=MUTED)
    txt('detail-file-note',1235,882,125,45,'File I/O',23,color=MUTED)
    sql=m.port('detail-server-sql',server,(460-40)/1380,1,GOLD,GOLD_EDGE)
    m.edge('detail-repos-sql',repos,sql,b,exit=(.487,1),entry=(.5,.5))
    db=comp('detail-db',220,1330,480,115,'MySQL Data Store',('museum_audio_guide',),fill=BLUE,stroke=BLUE_EDGE)
    dbport=m.port('detail-db-port',db,.5,0,BLUE,BLUE_EDGE)
    m.assembly('detail-mysql-interface',sql,dbport,*P(460,1270),b,'v','MySQL Protocol','SQLAlchemy / PyMySQL',label_y=P(0,1230)[1],label_x=P(500,0)[0])
    txt('detail-static-note',820,1240,560,85,'StaticFiles đọc cùng thư mục mà Upload Service ghi ảnh.',25,color=MUTED)
    txt('detail-aggregate-note',820,1350,560,90,'Mũi tên giữa các khung nhóm là phụ thuộc tổng hợp, không phải HTTP.',24,color=MUTED)
    txt('detail-tts-note',40,1510,1370,100,'Lưu ý: AudioService chỉ tạo/chọn audio_url. Không có lời gọi HTTP Backend → TTS trong code hiện tại. TTS là dịch vụ riêng và không truy cập MySQL.',25,color=MUTED)


overview()
backend_detail()

# Structural checks before replacing only the target page.
ids=[c.get('id') for c in m.root.findall('mxCell')]
assert len(ids)==len(set(ids))
known=set(ids)
for c in m.root.findall('mxCell'):
    if c.get('parent') is not None: assert c.get('parent') in known,c.attrib
    if c.get('edge')=='1':
        assert c.get('source') in known and c.get('target') in known,c.attrib
    if c.get('vertex')=='1':
        g=c.find('mxGeometry')
        assert float(g.get('width'))>0 and float(g.get('height'))>0
assert not any('image=' in c.get('style','') for c in m.root.findall('mxCell'))

raw=SOURCE.read_text(encoding='utf-8-sig')
original=ET.fromstring(raw)
target=next(d for d in original.findall('diagram') if d.get('id')==PAGE_ID)
diagram=ET.Element('diagram',dict(target.attrib))
diagram.append(m.model)
pattern=re.compile(r'<diagram\b[^>]*\bid=[\'"]'+re.escape(PAGE_ID)+r'[\'"][^>]*>.*?</diagram>',re.S)
assert len(pattern.findall(raw))==1
updated=pattern.sub(lambda _:ET.tostring(diagram,encoding='unicode'),raw,count=1)
result=ET.fromstring(updated)
assert len(original.findall('diagram'))==len(result.findall('diagram'))==2
for old,new in zip(original.findall('diagram'),result.findall('diagram')):
    if old.get('id')!=PAGE_ID:
        assert ET.tostring(old)==ET.tostring(new),'Non-target page changed'
OUTPUT.write_text(updated,encoding='utf-8')
standalone=ET.Element('mxfile',{'host':'app.diagrams.net','pages':'1'})
standalone.append(diagram)
(HERE/'museum-components-editable.drawio').write_text(ET.tostring(standalone,encoding='unicode'),encoding='utf-8')
print(json.dumps({'output':str(OUTPUT),'pages':[(d.get('name'),d.get('id')) for d in result.findall('diagram')],
 'native_shapes':sum(c.get('vertex')=='1' for c in m.root.findall('mxCell')),
 'native_connectors':sum(c.get('edge')=='1' for c in m.root.findall('mxCell')),
 'images':0,'other_page_preserved':True,'sha256':hashlib.sha256(OUTPUT.read_bytes()).hexdigest()},ensure_ascii=False))
