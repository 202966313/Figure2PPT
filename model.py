"""Shared units are pixels on the source canvas. Only connectors have signed extents."""
from __future__ import annotations
import io, os, re, tempfile, math
from dataclasses import dataclass, field
from pathlib import Path
from PIL import Image
from contextlib import contextmanager

TYPES = dict(text='文字',rect='矩形',round='圆角矩形',ellipse='椭圆',diamond='菱形',
             line='直线',arrow='箭头',both='双向箭头',path='自由曲线',image='局部图片')
LINES=('line','arrow','both')
SHAPES=('rect','round','ellipse','diamond')
CJK=r'[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]'

@dataclass
class Part:
    kind:str
    x:float
    y:float
    w:float
    h:float
    fill:str=''
    stroke:str=''
    thick:float=0
    text:str=''
    size:float=24
    font:str='Arial'
    bold:bool=False
    italic:bool=False
    score:float=1
    path:list=field(default_factory=list)
    data:bytes=b''
    dashed:bool=False
    angle:float=0
    radius:float=0
    role:str=''
    def bounds(self):
        return min(self.x,self.x+self.w),min(self.y,self.y+self.h),abs(self.w),abs(self.h)
    def title(self):
        if self.kind=='text':
            return ('⚠ ' if self.score<.88 else '')+self.text.replace('\n',' ')[:36]
        return self.role or TYPES[self.kind]

@dataclass
class Page:
    name:str
    width:int
    height:int
    source:bytes
    items:list[Part]
    bg:str='FFFFFF'
    info:str=''
    def summary(self):
        nt=sum(p.kind=='text' for p in self.items)
        ni=sum(p.kind=='image' for p in self.items)
        return f'{nt} 段文字   {len(self.items)-nt-ni} 个图形   {ni} 张图片'

def png(im):
    b=io.BytesIO()
    im.save(b,'PNG',compress_level=2)
    return b.getvalue()

def outline(commands, fill, stroke='', thick=0, dashed=False):
    """Keep the geometry relative to the object's editable PowerPoint bounds."""
    xs=[n for c in commands for n in c[1::2]]
    ys=[n for c in commands for n in c[2::2]]
    if not xs or len(xs)<2: return None
    x,y=min(xs),min(ys)
    w,h=max(max(xs)-x,.2),max(max(ys)-y,.2)
    norm=[(c[0],*[((n-y)/h if i%2 else (n-x)/w) for i,n in enumerate(c[1:])]) for c in commands]
    return Part('path',x,y,w,h,fill,stroke,thick,path=norm,dashed=dashed)

@contextmanager
def atomic(dest):
    dest=Path(dest).absolute()
    handle,tmp=tempfile.mkstemp(suffix=dest.suffix,dir=dest.parent)
    os.close(handle)
    try:
        yield tmp
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def rgb(c):
    return tuple(bytes.fromhex(c))

def hx(c):
    return ''.join(f'{max(0,min(255,round(float(v)))):02X}' for v in c[:3])

def font_for(text, name='',bold=False,italic=False):
    if re.search(CJK,text): return 'Microsoft YaHei'
    s=name.lower()
    if 'times' in s or 'roman' in s or 'serif' in s and 'sans' not in s: return 'Times New Roman'
    if 'courier' in s or 'mono' in s: return 'Consolas'
    if 'cambria' in s: return 'Cambria'
    if 'calibri' in s: return 'Calibri'
    if 'symbol' in s: return 'Symbol'
    return 'Arial'
