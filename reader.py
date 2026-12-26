"""Raster, PDF and SVG import. A document may yield multiple editable pages."""
from pathlib import Path
from io import BytesIO
import math,re
from collections import defaultdict,deque
from PIL import Image,ImageOps
from defusedxml import ElementTree as Safe
from model import Page,Part,png,hx,outline,font_for,CJK
from raster import raster
EXT='*.png *.jpg *.jpeg *.jfif *.webp *.bmp *.tif *.tiff *.gif *.avif *.heic *.heif *.ico *.ppm *.pgm *.svg *.pdf'
MAX_PAGES=100

def tone(color,opacity):
    if color is None or opacity==0: return ''
    if opacity is None: opacity=1.
    return hx([255*(1-(1-t)*opacity) for t in color])

def drawing(d,z):
    fill=tone(d['fill'],d['fill_opacity'])
    edge=tone(d['color'],d['stroke_opacity'])
    if not fill and not edge: return
    t=max(.4,(d['width'] or .5)*z) if edge else 0
    dashed=bool(re.search(r'\[\s*[\d.]',d.get('dashes') or ''))
    r=d['rect']
    x,y,w,h=r.x0*z,r.y0*z,r.width*z,r.height*z
    it=d['items']
    if not it: return
    codes=''.join(i[0] for i in it)
    if codes=='l':
        a,b=it[0][1:3]
        if edge: return Part('line',a.x*z,a.y*z,(b.x-a.x)*z,(b.y-a.y)*z,stroke=edge,thick=t,dashed=dashed)
        return
    if w+h<.2: return
    if codes=='re' and min(w,h)<.05 and edge:
        return Part('line',x,y,w,h,stroke=edge,thick=t,dashed=dashed)
    if codes=='re' or (codes in ('llll','lll') and (fill or d['closePath']) and
           all(abs(a.x-b.x)<.01 or abs(a.y-b.y)<.01 for _,a,b in it)):
        return Part('rect',x,y,w,h,fill,edge,t,dashed=dashed)
    if codes=='cccc' and all(abs(c[1].x-r.x0-r.width/2)<.1 or abs(c[1].y-r.y0-r.height/2)<.1 for c in it):
        return Part('ellipse',x,y,w,h,fill,edge,t,dashed=dashed)
    if codes in ('clclclcl','lclclclc') and all(abs(i[1].x-i[2].x)<.01 or abs(i[1].y-i[2].y)<.01 for i in it if i[0]=='l'):
        c=next(i for i in it if i[0]=='c')
        return Part('round',x,y,w,h,fill,edge,t,radius=abs(c[-1].x-c[1].x)*z,dashed=dashed)
    commands=[]
    prev=None
    for seg in it:
        op=seg[0]
        if op in ('re','qu'):
            q=seg[1]
            commands.extend([('M' if k==0 else 'L',p.x*z,p.y*z) for k,p in enumerate(
                (q.tl,q.tr,q.br,q.bl) if op=='re' else (q.ul,q.ur,q.lr,q.ll))])
            commands.append(('Z',))
            prev=None
        elif op in ('l','c'):
            if prev!=seg[1]: commands.append(('M',seg[1].x*z,seg[1].y*z))
            commands.append((op.upper(),*[v*z for p in seg[2:] for v in p]))
            prev=seg[-1]
    if d['closePath'] and commands: commands.append(('Z',))
    return outline(commands,fill,edge,t,dashed)

def attach_heads(parts):
    """Join small filled PDF arrowheads to their collinear shafts."""
    heads=[p for p in parts if p.kind=='path' and p.fill and 3<=len(p.path)<=6 and all(c[0] in 'MLZ' for c in p.path)]
    used=set()
    for ln in parts:
        if ln.kind!='line': continue
        length=math.hypot(ln.w,ln.h)
        if length<4: continue
        vx,vy=ln.w/length,ln.h/length
        ends=[None,None]
        for i,(x,y,sign) in enumerate(((ln.x,ln.y,-1),(ln.x+ln.w,ln.y+ln.h,1))):
            for p in heads:
                span=max(p.w,p.h)
                if id(p) in used or ln.stroke!=p.fill or span>min(length*.66,ln.thick*12+4): continue
                if math.hypot(x-p.x-p.w/2,y-p.y-p.h/2)>span*.79: continue
                pts=[(p.x+c[1]*p.w,p.y+c[2]*p.h) for c in p.path if len(c)>1]
                if len(pts)<3: continue
                tip=max(pts,key=lambda a:sign*(a[0]*vx+a[1]*vy))
                if abs((tip[0]-x)*vy-(tip[1]-y)*vx)>span*.24: continue
                ends[i]=tip
                used.add(id(p))
                break
        if any(ends):
            a=ends[0] or (ln.x,ln.y)
            b=ends[1] or (ln.x+ln.w,ln.y+ln.h)
            if not ends[1]: a,b=b,a
            ln.x,ln.y=a
            ln.w,ln.h=b[0]-a[0],b[1]-a[1]
            ln.kind='both' if all(ends) else 'arrow'
    return [p for p in parts if id(p) not in used]

def svg_styles(data):
    root=Safe.fromstring(data)
    styles=defaultdict(deque)
    lines=deque()
    def visit(e,parent):
        kind=e.tag.split('}')[-1]
        if kind in ('script','foreignObject'): raise ValueError('SVG 包含脚本或网页内容，请先另存为普通 SVG。')
        for k,v in e.attrib.items():
            if k.split('}')[-1]=='href' and not v.strip().startswith(('#','data:image/')):
                raise ValueError('SVG 引用了外部文件，请先把所有图片嵌入 SVG。')
        props=dict(parent)
        props.update(e.attrib)
        for s in e.get('style','').split(';'):
            key,_,val=s.partition(':')
            if val: props[key.strip()]=val.strip()
        if kind=='text':
            label=''.join(e.itertext()).strip()
            styles[label].append(props)
        if kind=='line' or (kind=='path' and re.fullmatch(r'\s*[mM][0-9\s.,eE+-]+[lLhHvV]?[0-9\s.,eE+-]*',e.get('d',''))):
            lines.append(tuple(props.get(k,'none')!='none' for k in ('marker-start','marker-end')))
        if kind in ('defs','clipPath','marker','symbol'): return
        for el in e: visit(el,props)
    visit(root,{})
    return styles,lines

def vector(pg,name,progress,style=None,force=False,ocr=True,detail=False):
    import pymupdf as fitz
    long=max(pg.rect.width,pg.rect.height)
    if long<=0: raise ValueError('画布尺寸无效')
    z=min(5.,max(1.,1650/long),2600/long)
    pix=pg.get_pixmap(matrix=fitz.Matrix(z,z),alpha=False,colorspace=fitz.csRGB)
    W,H=pix.width,pix.height
    def pixels():
        return raster(Image.frombytes('RGB',(W,H),pix.samples),name,progress,ocr,detail)
    if force or pg.rotation: return pixels()
    progress('读取矢量图形和文字层')
    blocks=pg.get_text('dict')['blocks']
    drawings=pg.get_drawings()
    if len(drawings)>4500: return pixels()
    if not drawings and not any(b['type']==0 for b in blocks):
        if len(blocks)==1 and blocks[0]['type']==1:
            block=blocks[0]
            r=fitz.Rect(block['bbox'])
            if (abs(r.width-pg.rect.width)<.5 and abs(r.height-pg.rect.height)<.5
                and block['transform'][0]>0 and block['transform'][3]>0
                and abs(block['width']/block['height']-W/H)<.01):
                try:
                    embedded=Image.open(BytesIO(block['image']))
                    embedded.load()
                except (OSError,ValueError): return pixels()
                return raster(embedded,name,progress,ocr,detail)
        return pixels()
    paths=[]
    for d in drawings:
        part=drawing(d,z)
        if not part: continue
        if part.kind=='line' and style and style[1]:
            start,end=style[1].popleft()
            if start or end:
                part.kind='both' if start and end else 'arrow'
                if not end:
                    part.x+=part.w; part.y+=part.h
                    part.w*=-1; part.h*=-1
        paths.append(part)
    shapes=attach_heads(paths)
    bg='FFFFFF'
    if shapes and shapes[0].kind=='rect' and shapes[0].fill and shapes[0].w>=W-1 and shapes[0].h>=H-1:
        bg=shapes.pop(0).fill
    words=[]
    pics=[]
    for block in blocks:
        if block['type']==1:
            x,y,r,b=[m*z for m in block['bbox']]
            if (r-x)*(b-y)>.8*W*H and not any(o['type']==0 for o in blocks): return pixels()
            try:
                im=Image.open(BytesIO(block['image']))
                if im.width*im.height>80000000: return pixels()
                if block.get('mask'): im.putalpha(Image.open(BytesIO(block['mask'])).resize(im.size).convert('L'))
                pics.append(Part('image',x,y,r-x,b-y,data=png(im.convert('RGBA')),role='内嵌原图'))
            except (OSError,ValueError): return pixels()
            continue
        for line in block.get('lines',[]):
            vx,vy=line['dir']
            angle=math.degrees(math.atan2(vy,vx))
            for s in line['spans']:
                txt=s['text']
                if not txt.strip() or s.get('alpha')==0: continue
                if '\ufffd' in txt: return pixels()
                x,y,r,b=[m*z for m in s['bbox']]
                size=s['size']*z
                attrs=style[0][txt.strip()].popleft() if style and style[0][txt.strip()] else {}
                font=font_for(txt,attrs.get('font-family',s['font']))
                bold=bool(s['flags']&16) or attrs.get('font-weight') in ('bold','600','700','800','900')
                italic=bool(s['flags']&2) or attrs.get('font-style')=='italic'
                width=abs((r-x)*vx)+abs((b-y)*vy)
                height=size*1.3
                cx=(x+r)/2
                cy=(y+b)/2
                if abs(angle)<.1:
                    cy=s['origin'][1]*z-(.37 if re.search(CJK,txt) else .35)*size
                    cx-=width*{'middle':.5,'end':1}.get(attrs.get('text-anchor'),0)
                words.append(Part('text',cx-width/2,cy-height/2,width,height,
                      fill='%06X'%s['color'],text=txt,size=size,font=font,bold=bold,italic=italic,angle=angle))
    if not (words or shapes or pics): return pixels()
    return Page(name,W,H,pix.tobytes('png'),shapes+pics+words,bg,
                ('SVG' if style else 'PDF')+' 矢量'+(' · 无文字层，可按位图重识别' if not words else ''))

def load(path,progress=lambda s:None,force=False,ocr=True,detail=False):
    path=Path(path)
    ext=path.suffix.lower()
    if ext in ('.pdf','.svg'):
        import pymupdf as fitz
        data=path.read_bytes()
        style=None
        svg_data=None
        if ext=='.svg':
            style=svg_styles(data)
            svg_data=data
            with fitz.open(stream=data,filetype='svg') as svg: data=svg.convert_to_pdf()
        with fitz.open(stream=data,filetype='pdf') as doc:
            if doc.needs_pass: raise ValueError('请先解锁 PDF。')
            if len(doc)>MAX_PAGES: raise ValueError('请先把 PDF 拆成每份不超过 100 页。')
            for i,pg in enumerate(doc):
                name=path.stem+(f' · {i+1}' if len(doc)>1 else '')
                page=None
                if style:
                    # Qt honours inherited SVG anchors and system fonts in the reference view.
                    from PyQt5.QtGui import QImage,QPainter
                    from PyQt5.QtCore import QBuffer,QByteArray,QIODevice
                    from PyQt5.QtSvg import QSvgRenderer
                    from PyQt5.QtWidgets import QApplication
                    if QApplication.instance() is not None:
                        renderer=QSvgRenderer(QByteArray(svg_data))
                        if renderer.isValid():
                            long=max(pg.rect.width,pg.rect.height)
                            scale=min(5.,max(1.,1650/max(1,long)),2600/max(1,long))
                            canvas=QImage(math.ceil(pg.rect.width*scale),math.ceil(pg.rect.height*scale),QImage.Format_RGB32)
                            canvas.fill(0xffffffff)
                            painter=QPainter(canvas)
                            renderer.render(painter)
                            painter.end()
                            buf=QBuffer()
                            buf.open(QIODevice.WriteOnly)
                            canvas.save(buf,'PNG')
                            if force:
                                page=raster(Image.open(BytesIO(bytes(buf.data()))),name,progress,ocr,detail)
                            else:
                                page=vector(pg,name,progress,style,False,ocr)
                                page.source=bytes(buf.data())
                yield page or vector(pg,name,progress,style,force,ocr,detail)
        return
    if ext in ('.heif','.heic'):
        from pillow_heif import register_heif_opener
        register_heif_opener()
    with Image.open(path) as im:
        total=getattr(im,'n_frames',1) if im.format=='TIFF' else 1
        if total>MAX_PAGES: raise ValueError('TIFF 超过 100 页，请先拆分。')
        for i in range(total):
            im.seek(i)
            if im.width*im.height>80000000: raise ValueError('超过 8000 万像素，请先裁剪。')
            yield raster(ImageOps.exif_transpose(im),path.stem+(f' · {i+1}' if total>1 else ''),progress,ocr,detail)
