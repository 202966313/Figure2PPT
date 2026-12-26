"""Editable local projects, using plain JSON without pickled objects or external links."""
import base64,json,gzip,math,re
from dataclasses import asdict
from model import Part,Page,TYPES,atomic

def encode(data):
    if isinstance(data,bytes): return base64.b64encode(data).decode('ascii')
    return float(data)

def save_project(pages,dest):
    with atomic(dest) as path,gzip.open(path,'wt',encoding='utf-8',compresslevel=3) as out:
        json.dump({'version':1,'pages':[asdict(p) for p in pages]},out,default=encode,ensure_ascii=False,allow_nan=False)
        if out.tell()>256*1024**2:
            raise ValueError('工程展开后超过 256 MB，请先导出 PPTX，或分成更小的工程保存。')

def load_project(path):
    with gzip.open(path,'rb') as fp:
        data=fp.read(256*1024**2+1)
        if len(data)>256*1024**2: raise ValueError('工程展开后大于 256 MB，请拆分后使用。')
    obj=json.loads(data)
    if obj['version']!=1: raise ValueError('工程版本暂不兼容')
    def check_color(c):
        if c and not re.fullmatch('[0-9a-fA-F]{6}',c): raise ValueError('工程颜色无效')
    def check_num(n):
        if not isinstance(n,(float,int)) or not math.isfinite(n) or abs(n)>1e6: raise ValueError('工程尺寸无效')
    for p in obj['pages']:
        if not (1<=p['width']<=100000 and 1<=p['height']<=100000): raise ValueError('工程页面无效')
        check_color(p['bg'])
        p['source']=base64.b64decode(p['source'],validate=True)
        parts=[]
        for entry in p['items']:
            entry['data']=base64.b64decode(entry['data'],validate=True)
            a=Part(**entry)
            if a.kind not in TYPES or not isinstance(a.text,str) or not isinstance(a.font,str) or not isinstance(a.role,str): raise ValueError('工程对象无效')
            if a.kind=='image':
                from PIL import Image
                import io
                with Image.open(io.BytesIO(a.data)) as im:im.verify()
            for n in [a.x,a.y,a.w,a.h,a.angle,a.thick,a.radius,a.size,a.score]: check_num(n)
            if not 0<a.size<50000 or a.thick<0: raise ValueError('字号或线宽无效')
            check_color(a.fill); check_color(a.stroke)
            for cmd,*coords in a.path:
                if len(coords)!={'M':2,'L':2,'C':6,'Q':4,'Z':0}[cmd]: raise ValueError('工程路径无效')
                for n in coords: check_num(n)
            parts.append(a)
        p['items']=parts
        yield Page(**p)
