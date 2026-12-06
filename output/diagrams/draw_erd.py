from pathlib import Path
import re
import html
import math
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output' / 'diagrams'
OUT.mkdir(parents=True, exist_ok=True)
SQL = (ROOT / 'DB.sql').read_text(encoding='utf-8-sig')
TABLES = {}
for name, body in re.findall(r'CREATE TABLE (\w+)\s*\((.*?)\n\);', SQL, re.S):
    columns = []
    composite_pk = set()
    for line in body.splitlines():
        line = line.split('--', 1)[0].strip().rstrip(',')
        match = re.match(r'PRIMARY KEY\s*\(([^)]+)\)', line)
        if match:
            composite_pk.update(x.strip() for x in match.group(1).split(','))
        match = re.match(r'(\w+)\s+(VARCHAR\(\d+\)|INT|DOUBLE|TEXT|TIMESTAMP)(.*)', line, re.I)
        if match:
            field, dtype, suffix = match.groups()
            columns.append({'name': field, 'type': dtype, 'pk': 'PRIMARY KEY' in suffix,
                            'uq': 'UNIQUE' in suffix, 'fk': False})
    for col in columns:
        col['pk'] |= col['name'] in composite_pk
    fks = re.findall(r'FOREIGN KEY\s*\((\w+)\)\s+REFERENCES\s+(\w+)\((\w+)\)\s+ON DELETE\s+(RESTRICT|CASCADE|SET NULL)', body)
    for field, parent, target, deletion in fks:
        next(c for c in columns if c['name'] == field)['fk'] = True
    TABLES[name] = {'columns': columns, 'foreign_keys': fks}

assert len(TABLES) == 8
assert sum(len(t['foreign_keys']) for t in TABLES.values()) == 7

W, H, SCALE = 1360, 1550, 3
BG = '#f7f9fc'
INK = '#182638'
MUTED = '#5c6b7c'
LINE = '#667b93'
BLUE = '#1765a3'
TEAL = '#0c7773'
PURPLE = '#65508d'
im = Image.new('RGB', (W*SCALE, H*SCALE), BG)
draw = ImageDraw.Draw(im)
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
       f'<rect width="{W}" height="{H}" fill="{BG}"/>']
fonts = {}

def font(size, bold=False, mono=False):
    key = size, bold, mono
    if key not in fonts:
        name = ('consolab.ttf' if bold else 'consola.ttf') if mono else ('arialbd.ttf' if bold else 'arial.ttf')
        fonts[key] = ImageFont.truetype('C:/Windows/Fonts/' + name, round(size*SCALE))
    return fonts[key]

def rect(x,y,w,h,fill,stroke=None,r=0):
    box = tuple(round(v*SCALE) for v in (x,y,x+w,y+h))
    draw.rounded_rectangle(box, radius=round(r*SCALE), fill=fill, outline=stroke, width=2*SCALE)
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"' + (f' stroke="{stroke}" stroke-width="2"' if stroke else '') + '/>')

def line(points, color=LINE, width=2.4):
    pts = [(round(x*SCALE), round(y*SCALE)) for x,y in points]
    draw.line(pts, fill=color, width=round(width*SCALE), joint='curve')
    svg.append('<polyline points="' + ' '.join(f'{x},{y}' for x,y in points) + f'" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"/>')

def circle(x,y,r,color=LINE):
    draw.ellipse(tuple(round(v*SCALE) for v in (x-r,y-r,x+r,y+r)), fill=BG, outline=color, width=round(2.4*SCALE))
    svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{BG}" stroke="{color}" stroke-width="2.4"/>')

def txt(x,y,text,size=25,color=INK,bold=False,mono=False):
    f = font(size,bold,mono)
    draw.text((round(x*SCALE),round(y*SCALE)), text, font=f, fill=color, anchor='lt')
    family = 'Consolas, monospace' if mono else 'Arial, sans-serif'
    svg.append(f'<text x="{x}" y="{y}" dominant-baseline="text-before-edge" font-family="{family}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{html.escape(text)}</text>')

CARD_W, HEAD, ROW = 380, 56, 31
LAYOUT = {
    'rooms': (30, 132, BLUE),
    'pois': (475, 132, BLUE),
    'artifacts': (920, 132, BLUE),
    'artifact_translations': (920, 500, TEAL),
    'tours': (30, 700, TEAL),
    'tour_pois': (475, 775, TEAL),
    'play_logs': (920, 1040, PURPLE),
    'admins': (30, 1100, PURPLE),
}

def height(name):
    return HEAD + ROW*len(TABLES[name]['columns']) + 16

def marker(endpoint, direction, kind):
    x,y=endpoint; dx,dy=direction; nx,ny=-dy,dx
    def p(distance, side=0): return (x+dx*distance+nx*side, y+dy*distance+ny*side)
    if kind in ('one','optional'):
        line([p(10,-10),p(10,10)])
        if kind=='one': line([p(18,-10),p(18,10)])
        else:
            cx,cy=p(24); circle(cx,cy,6)
    if kind=='many':
        line([p(15),p(0,-11)])
        line([p(15),p(0,11)])
        cx,cy=p(27); circle(cx,cy,6)

def edge(points, optional=False):
    line(points)
    def toward(a,b):
        dx,dy=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dy)
        return dx/length,dy/length
    marker(points[0],toward(points[0],points[1]),'optional' if optional else 'one')
    marker(points[-1],toward(points[-1],points[-2]),'many')

txt(30,24,'ERD | MUSEUM AUDIO GUIDE',40,bold=True)
txt(30,78,'8 bảng  /  7 khóa ngoại  /  Đối chiếu trực tiếp DB.sql',24,color=MUTED)

# Parent -> child. Endpoint symbols are placed inside the connector, outside cards.
edge([(410,215),(475,215)])                                      # rooms -> pois
edge([(855,280),(920,280)])                                      # pois -> artifacts
edge([(1110,132+height('artifacts')),(1110,500)])                   # artifacts -> translations
edge([(410,835),(475,835)])                                      # tours -> tour_pois
edge([(665,132+height('pois')),(665,775)])                         # pois -> tour_pois
edge([(855,555),(885,555),(885,1005),(1030,1005),(1030,1040)],True) # pois -> logs
edge([(1300,215),(1330,215),(1330,1155),(1300,1155)],True)          # artifacts -> logs

for name,(x,y,color) in LAYOUT.items():
    h=height(name)
    rect(x+3,y+4,CARD_W,h,'#e5ebf3',r=10)
    rect(x,y,CARD_W,h,'#ffffff',stroke='#cdd8e6',r=10)
    rect(x,y,CARD_W,HEAD,color,r=10)
    rect(x,y+HEAD-10,CARD_W,10,color)
    txt(x+16,y+14,name,27,color='#ffffff',bold=True)
    for i,c in enumerate(TABLES[name]['columns']):
        cy=y+HEAD+8+i*ROW
        if i%2==1: rect(x+2,cy-3,CARD_W-4,ROW,'#f4f7fb')
        tags=[]
        if c['pk']: tags.append('PK')
        if c['fk']: tags.append('FK')
        if c['uq']: tags.append('UQ')
        txt(x+15,cy,c['name'],25.5,color=BLUE if c['fk'] else INK,mono=True)
        if tags:
            label='/'.join(tags)
            label_w=font(18,True).getlength(label)/SCALE
            assert label_w<78
            txt(x+CARD_W-14-label_w,cy+4,label,18,color=color,bold=True)
    if name=='admins':
        txt(x,y+h+13,'Không có khóa ngoại liên kết.',21,color=MUTED)

rect(30,1435,1270,93,'#eaf0f7',r=10)
txt(46,1448,'PK: khóa chính   FK: khóa ngoại   UQ: duy nhất',24,color=INK)
txt(46,1483,'Quan hệ:  || đúng 1      O| 0..1      O< 0..N',23,color=MUTED)

svg.append('</svg>')
png=OUT/'museum-erd.png'
vector=OUT/'museum-erd.svg'
im.save(png,optimize=True,dpi=(300,300))
vector.write_text('\n'.join(svg),encoding='utf-8')

# Editable Mermaid companion: data types and nullable FK semantics from SQL.
mm=['erDiagram',
'    rooms ||--o{ pois : "room_id / RESTRICT"',
'    pois ||--o{ artifacts : "poi_id / RESTRICT"',
'    artifacts ||--o{ artifact_translations : "artifact_id / CASCADE"',
'    tours ||--o{ tour_pois : "tour_id / CASCADE"',
'    pois ||--o{ tour_pois : "poi_id / CASCADE"',
'    artifacts |o--o{ play_logs : "artifact_id / SET NULL"',
'    pois |o--o{ play_logs : "poi_id / SET NULL"']
for name, table in TABLES.items():
    mm.append(f'    {name} {{')
    for c in table['columns']:
        tags=', '.join(k for k,key in [('PK','pk'),('FK','fk'),('UK','uq')] if c[key])
        mm.append(f'        {c["type"]} {c["name"]}' + (' '+tags if tags else ''))
    mm.append('    }')
(OUT/'museum-erd.mmd').write_text('\n'.join(mm)+'\n',encoding='utf-8')
print(f'PNG: {png}\nSVG: {vector}\nTables: {len(TABLES)}; fields: {sum(len(t["columns"]) for t in TABLES.values())}; foreign keys: 7')
