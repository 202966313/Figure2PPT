"""Native DrawingML exporter. The reference canvas is never embedded."""
import io, re, zipfile, math
from lxml import etree as ET
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.util import Inches,Pt
from pptx.oxml.ns import qn
from model import TYPES, LINES, atomic

NATIVE={'rect':MSO_SHAPE.RECTANGLE,'round':MSO_SHAPE.ROUNDED_RECTANGLE,
        'diamond':MSO_SHAPE.DIAMOND,'ellipse':MSO_SHAPE.OVAL}

def child(parent,tag,**kw):
    return ET.SubElement(parent,qn('a:'+tag),{k:str(v) for k,v in kw.items()})

def paint(fill,color):
    if color:
        fill.solid()
        fill.fore_color.rgb=RGBColor.from_string(color)
    else: fill.background()

def geometry(shape,parts):
    sp=shape._element.spPr
    old=sp.find(qn('a:prstGeom'))
    geom=ET.Element(qn('a:custGeom'))
    sp.replace(old,geom)
    for tag in ['avLst','gdLst','ahLst','cxnLst']: child(geom,tag)
    child(geom,'rect',l='l',t='t',r='r',b='b')
    path=child(child(geom,'pathLst'),'path',w=100000,h=100000)
    for command,*xy in parts:
        node=child(path,{'M':'moveTo','L':'lnTo','C':'cubicBezTo','Q':'quadBezTo','Z':'close'}[command])
        for x,y in zip(xy[::2],xy[1::2]):
            child(node,'pt',x=round(x*100000),y=round(y*100000))

def add(slide,p,s,dx,dy,index):
    x,y=round(dx+p.x*s),round(dy+p.y*s)
    w,h=round(p.w*s),round(p.h*s)
    if p.kind=='image':
        a=slide.shapes.add_picture(io.BytesIO(p.data),x,y,max(1,w),max(1,h))
    elif p.kind=='text':
        # Center the line, leaving a small allowance for font substitutions.
        pad=round(max(1,abs(w)*.04))
        a=slide.shapes.add_textbox(x-pad,y,w+2*pad,h)
        f=a.text_frame
        f.word_wrap=False
        f.auto_size=MSO_AUTO_SIZE.NONE
        f.margin_left=f.margin_right=f.margin_top=f.margin_bottom=0
        f.vertical_anchor=MSO_ANCHOR.MIDDLE
        for i,txt in enumerate(p.text.split('\n')):
            par=f.add_paragraph() if i else f.paragraphs[0]
            par.alignment=PP_ALIGN.CENTER
            par.space_before=par.space_after=0
            r=par.add_run()
            r.text=re.sub(r'[\x00-\x08\x0b-\x1f\ufffe\uffff]','',txt)
            font=r.font
            font.name=p.font
            font.size=Pt(max(1,min(4000,p.size*s/12700)))
            font.bold=p.bold
            font.italic=p.italic
            font.color.rgb=RGBColor.from_string(p.fill or '142336')
            prop=r._r.get_or_add_rPr()
            child(prop,'ea',typeface=p.font if p.font in ('Microsoft YaHei','SimSun','SimHei','KaiTi') else 'Microsoft YaHei')
            prop.set('lang','zh-CN')
            prop.set('altLang','en-US')
    else:
        if p.kind in LINES:
            a=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,x,y,x+w,y+h)
        else:
            a=slide.shapes.add_shape(NATIVE.get(p.kind,MSO_SHAPE.RECTANGLE),x,y,max(1,w),max(1,h))
            if p.kind=='path': geometry(a,p.path)
            if p.kind=='round' and p.radius>0:
                a.adjustments[0]=min(.5,p.radius/max(.01,min(p.w,p.h)))
            paint(a.fill,p.fill)
            a.text_frame.clear()
        style=a._element.find(qn('p:style'))
        if style is not None: a._element.remove(style)
        paint(a.line.fill,p.stroke)
        if p.stroke:
            a.line.width=max(1000,min(20116800,round(p.thick*s)))
            if p.dashed: a.line.dash_style=MSO_LINE_DASH_STYLE.DASH
            ln=a._element.spPr.get_or_add_ln()
            if p.kind=='both': child(ln,'headEnd',type='triangle',w='lg',len='lg')
            if p.kind in ('arrow','both'): child(ln,'tailEnd',type='triangle',w='lg',len='lg')
    a.name=f'{index:03}  {p.role or TYPES[p.kind]}'+('  '+re.sub(r'[\x00-\x1f]',' ',p.text[:35]) if p.text else '')
    if p.angle: a.rotation=float(p.angle)%360

def export(pages,path,wide=False):
    if not pages: raise ValueError('请先添加图片')
    prs=Presentation()
    prs._element.set('autoCompressPictures','0')
    aspect=16/9 if wide else pages[0].width/pages[0].height
    aspect=min(13.333,max(1/13.333,aspect))
    W=prs.slide_width=Inches(13.333*min(1,aspect))
    H=prs.slide_height=Inches(13.333/max(1,aspect))
    for page in pages:
        slide=prs.slides.add_slide(prs.slide_layouts[6])
        paint(slide.background.fill,page.bg)
        s=min(W/page.width,H/page.height)
        dx=(W-s*page.width)/2
        dy=(H-s*page.height)/2
        for i,p in enumerate(page.items):
            add(slide,p,s,dx,dy,i+1)
    prs.core_properties.title=pages[0].name
    prs.core_properties.author='图析 Figure2PPT'
    with atomic(path) as temp:
        prs.save(temp)
        check=Presentation(temp)
        if len(check.slides)!=len(pages) or any(len(sl.shapes)!=len(pg.items) for sl,pg in zip(check.slides,pages)):
            raise ValueError('PPTX 回读的对象数不符，请重试。')
