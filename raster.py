"""Offline OCR and geometry recovery for flat, labelled scientific diagrams."""
import os, math, re
from pathlib import Path
from functools import lru_cache
import cv2 as cv
import numpy as np
from PIL import Image,ImageFont
from model import Page,Part,outline,font_for,CJK,hx,rgb,png

@lru_cache(1)
def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1,
                    det_limit_type='max',det_limit_side_len=1792,max_side_len=1800)

def diff(a,b):
    return np.max(np.abs(a.astype(np.int16)-np.asarray(b,dtype=np.int16)),axis=-1)

def mode(a):
    a=a.reshape(-1,3)
    if len(a)>30000: a=a[::len(a)//20000]
    bins=(a.astype(np.int32)//8) @ [1024,32,1]
    return np.median(a[bins==np.bincount(bins).argmax()],axis=0).astype(np.uint8)

@lru_cache(16)
def font_at_100(name,bold):
    root=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    face=('msyh'+('bd' if bold else '')+'.ttc' if name=='Microsoft YaHei'
          else 'arial'+('bd' if bold else '')+'.ttf')
    try: return ImageFont.truetype(str(root/face),100)
    except OSError: return ImageFont.load_default(100)

def text_size(text,width,height,name,bold=False):
    font=font_at_100(name,bold)
    x,y,r,b=font.getbbox(text)
    return max(3,min(height*1.65,100*width/max(1,r-x),112*height/max(1,b-y)))

def restore_spaces(txt,ink):
    # A Latin word gap leaves several completely empty pixel columns.
    if not re.fullmatch(r"[A-Za-z0-9.,:() /_+-]{5,}",txt): return txt
    ys,xs=np.where(ink)
    left=xs.min()
    w=xs.max()-left+1
    h=ys.max()-ys.min()+1
    cols=np.flatnonzero(ink.any(axis=0))-left
    gaps=[(a+b)/2 for a,b in zip(cols[:-1],cols[1:]) if b-a>max(4,.34*h)]
    if not gaps: return txt
    plain=txt.replace(' ','')
    font=font_at_100('Arial',False)
    cuts={len(txt[:i].replace(' ','')) for i,c in enumerate(txt) if c==' '}
    for gap in gaps:
        widths=[(font.getlength(plain[:i])+font.getlength(' ')*sum(j<i for j in cuts)) for i in range(1,len(plain))]
        if not widths: continue
        total=font.getlength(plain)+font.getlength(' ')*len(cuts)
        i=int(np.argmin(abs(np.array(widths)*w/total-gap)))+1
        if all(abs(i-j)>1 for j in cuts): cuts.add(i)
    return ''.join((' ' if i in cuts else '')+c for i,c in enumerate(plain))

def detect_labels(img):
    h,w=img.shape[:2]
    z=min(2.4, min(1792,max(1300,max(h,w)))/max(h,w))
    pre=cv.resize(img,None,fx=z,fy=z,interpolation=cv.INTER_CUBIC if z>1 else cv.INTER_AREA)
    results,_=engine()(cv.cvtColor(pre,cv.COLOR_RGB2BGR),use_cls=False,
                        box_thresh=.43,text_score=.43,unclip_ratio=1.55)
    return results or [],z

def read_labels(img,recognition=None):
    h,w=img.shape[:2]
    results,z=recognition or detect_labels(img)
    items=[]
    rest=img.copy()
    for pts,txt,conf in results or []:
        txt=txt.strip()
        if not txt or not re.search(r'[\w\u2200-\u22ff+%=&]',txt): continue
        if len(txt)==1 and conf<.66: continue
        box=np.array(pts)/z
        pad=max(2,round(min(np.ptp(box,axis=0))*.14))
        l,t=np.maximum(np.floor(box.min(axis=0)).astype(int)-pad,[0,0])
        r,b=np.minimum(np.ceil(box.max(axis=0)).astype(int)+pad+1,[w,h])
        if r-l<4 or b-t<5: continue
        region=img[t:b,l:r]
        bg=mode(np.concatenate([region[0],region[-1],region[:,0],region[:,-1]]))
        delta=diff(region,bg)
        peak=np.percentile(delta,98)
        if peak<18: continue
        ink=(delta>max(14,peak*.34)).astype('uint8')
        # A coloured connector may cross an OCR box just below a black glyph.
        # Ignore colours outside the foreground/background antialiasing mixture.
        core=region[pad:-pad,pad:-pad]
        strength=delta[pad:-pad,pad:-pad]
        if core.size and (strength>peak*.72).any():
            pen=mode(core[strength>peak*.72]).astype(np.float32)-bg
            vec=region.astype(np.float32)-bg
            mix=np.clip((vec @ pen)/max(1.,float(pen @ pen)),0,1)
            ink[np.max(abs(vec-mix[:,:,None]*pen),axis=2)>58]=0
        # Keep long horizontal or vertical lines even if the detector touched a frame.
        n,labels,stats,_=cv.connectedComponentsWithStats(ink)
        for s,(xx,yy,ww,hh,area) in enumerate(stats[1:],1):
            beyond=(yy>=b-t-pad or yy+hh<=pad or xx>=r-l-pad or xx+ww<=pad)
            if beyond or (ww>.79*(r-l) and hh<.21*(b-t) and ww>7*hh) or (hh>.85*(b-t) and ww<.12*(r-l) and hh>7*ww and (xx<2 or xx+ww>=r-l-2)):
                ys2,xs2=slice(yy,yy+hh),slice(xx,xx+ww)
                ink[ys2,xs2][labels[ys2,xs2]==s]=0
        ys,xs=np.where(ink)
        if len(xs)<5: continue
        x0,x1=xs.min(),xs.max()+1
        y0,y1=ys.min(),ys.max()+1
        color=mode(region[(ink>0)&(delta>=np.percentile(delta[ink>0],72))])
        erase=cv.dilate(ink,np.ones((3,3),np.uint8))
        rest[t:b,l:r][erase>0]=bg
        txt=restore_spaces(txt,ink)
        name=font_for(txt)
        angle=0
        iw,ih=int(x1-x0),int(y1-y0)
        cx,cy=l+(x0+x1)/2,t+(y0+y1)/2
        if ih>1.7*iw and len(txt)>1:
            angle=270
            iw,ih=ih,iw
        size=text_size(txt,iw+1,ih+1,name)
        bold=len(xs)/(iw*ih)>(.42 if name=='Arial' else .47)
        if bold: size=text_size(txt,iw+1,ih+1,name,True)
        items.append(Part('text',float(cx-iw/2),float(cy-size*.65),iw,size*1.3,
                         fill=hx(color),text=txt,font=name,size=size,bold=bold,
                         score=float(conf),angle=angle))
    return items,rest

def classify(c,w,h,x,y):
    area=cv.contourArea(c)/(w*h)
    if area<.41: return None,0
    pts=c[:,0].astype(float)-[x,y]
    v=np.abs((pts+.5)/[w,h]*2-1)
    # Both diamonds and ellipses must fit their entire normalized boundary.
    if .435<area<.56 and np.percentile(abs(v.sum(axis=1)-1),92)<.085: return 'diamond',0
    if .70<area<.84 and np.percentile(abs(np.linalg.norm(v,axis=1)-1),93)<.063: return 'ellipse',0
    if area>.825:
        d=np.linalg.norm((1-v)*[w/2,h/2],axis=1)
        radius=min(min(w,h)*.5,max(0,(np.percentile(d,1)-1)*2.4142))
        if np.percentile(v.max(axis=1),15)<.935 and area<.88: return None,0
        return ('round' if radius>max(4,.063*min(w,h)) else 'rect'),radius
    return None,0

def nodes(img,bg):
    H,W=img.shape[:2]
    blur=cv.GaussianBlur(img,(3,3),.65)
    edges=cv.Canny(blur,20,48,L2gradient=True)
    edges=cv.morphologyEx(edges,cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
    contours,_=cv.findContours(edges,cv.RETR_LIST,cv.CHAIN_APPROX_NONE)
    accepted=[]
    predicted=np.full_like(img,bg)
    boundary=np.zeros((H,W),np.uint8)
    lim=max(12,round(max(H,W)/140))
    for c in sorted(contours,key=cv.contourArea,reverse=True)[:2500]:
        x,y,w,h=cv.boundingRect(c)
        if min(w,h)<lim or w*h<lim*lim*1.3 or w*h>.996*W*H: continue
        typ,radius=classify(c,w,h,x,y)
        if not typ: continue
        if any(abs((x+w/2)-(p.x+p.w/2))<5 and abs((y+h/2)-(p.y+p.h/2))<5 and
               max(abs(w-p.w),abs(h-p.h))<max(12,p.thick*3+5) for p in accepted): continue
        region=img[y:y+h,x:x+w]
        mask=np.zeros((h,w),np.uint8)
        cv.drawContours(mask,[c-[x,y]],-1,1,-1)
        dist=cv.distanceTransform(cv.copyMakeBorder(mask,1,1,1,1,cv.BORDER_CONSTANT,value=0),
                                  cv.DIST_L2,5)[1:-1,1:-1]
        margin=min(12,min(w,h)*.26)
        inner=(dist>margin)&(dist<=margin+max(2,min(w,h)*.065))
        if not np.any(inner): continue
        fill=mode(region[inner])
        if np.mean(diff(region[inner],fill)<25)<.62: continue
        # Estimate border from several successive interior bands.
        tones=[mode(region[(dist>i)&(dist<=i+1)]) for i in range(int(margin)) if np.any((dist>i)&(dist<=i+1))]
        differences=diff(np.array(tones),fill)
        thick=0
        for j,v in enumerate(differences):
            if v<24 and j>0: break
            if v>=24: thick=j+1
        if thick>=len(tones) and thick>4: continue
        stroke=''
        if thick:
            col=tones[np.argmax(differences[:thick])]
            if diff(col,bg)<12 and diff(fill,bg)>25 and thick<=2: thick=0
            else:
                stroke=hx(col)
                thick=max(1,thick-1)
        # When an arrow meets the outline, only the inner contour can be closed.
        # Recover the stroke from the band just outside this inner contour.
        outside=0
        if thick<=1:
            pad=10
            if x>=pad and y>=pad and x+w+pad<=W and y+h+pad<=H:
                inv=1-np.pad(mask,pad)
                ext=cv.distanceTransform(inv,cv.DIST_L2,5)
                larger=img[y-pad:y+h+pad,x-pad:x+w+pad]
                bands=[mode(larger[(ext>i)&(ext<=i+1)]) for i in range(9)]
                base=bands[-1]
                if diff(bands[1],base)>28 and diff(bands[1],fill)>28:
                    for j,v in enumerate(bands):
                        if diff(v,base)<25: break
                        outside=j+1
                    if 1<outside<8:
                        stroke=hx(bands[1])
                        thick=outside
                    else: outside=0
        if not stroke and diff(fill,mode(predicted[y:y+h,x:x+w][inner]))<12: continue
        inset=thick/2+.5-outside
        accepted.append(Part(typ,x+inset,y+inset,w-2*inset,h-2*inset,hx(fill),stroke,thick,radius=radius))
        predicted[y:y+h,x:x+w][mask>0]=fill
        cv.drawContours(boundary,[c],-1,255,round(2*thick+6))
        if typ=='rect':
            cv.rectangle(boundary,(x,y),(x+w-1,y+h-1),255,round(2*thick+4))
        if len(accepted)>=600: break
    compare=diff(predicted,img)
    return accepted, ((compare>31)&(boundary==0)).astype('uint8')

def connector(mask,x,y,color):
    ys,xs=np.where(mask)
    pts=np.stack([xs,ys],axis=1).astype(float)
    center=pts.mean(axis=0)
    if len(pts)<5: return
    cov=np.cov(pts.T)
    _,eig=np.linalg.eigh(cov)
    tang=eig[:,-1]
    if tang[np.argmax(abs(tang))]<0: tang=-tang
    normal=np.array([-tang[1],tang[0]])
    along=(pts-center)@tang
    across=(pts-center)@normal
    length=along.ptp()+1
    breadth=across.ptp()+1
    if length<12 or length<1.32*breadth: return
    u=(along-along.min())/max(1,length-1)
    middle=(u>.28)&(u<.72)
    if not np.any(middle): return
    width=max(1,np.sum(middle)/(.44*length))
    base=np.median(across[middle])
    if np.percentile(abs(across[middle]-base),96)>width*.62+1.1 or width>length*.22: return
    spans=[]
    for ends in (u<.28,u>.72):
        if not np.any(ends): return
        spans.append(np.ptp(across[ends])+1)
    start,end=[v>max(1.68*width,width+2.4) for v in spans]
    if not (start or end) and breadth>width*1.6+1: return
    if not (start or end) and length<width*5: return
    a,b=[center+tang*q+normal*base+[x+.5,y+.5] for q in (along.min(),along.max())]
    if start and not end: a,b=b,a
    d=b-a
    if abs(d[0])<1.35: a[0]+=d[0]/2; d[0]=0
    if abs(d[1])<1.35: a[1]+=d[1]/2; d[1]=0
    return Part('both' if start and end else ('arrow' if start or end else 'line'),
                *a,*d,stroke=color,thick=round(width,2))

def trace(mask,x,y,color):
    paths,_=cv.findContours(mask,cv.RETR_CCOMP,cv.CHAIN_APPROX_SIMPLE)
    commands=[]
    for path in paths:
        pts=cv.approxPolyDP(path,.65,True).reshape(-1,2)
        if len(pts)<3: continue
        commands.extend([('M' if i==0 else 'L',int(a+x)+.5,int(b+y)+.5) for i,(a,b) in enumerate(pts)])
        commands.append(('Z',))
    return outline(commands,color)

def trace_colors(image,colors=10):
    # Optional palette tracing for a selected image. Each island is a separate shape.
    import io
    im=Image.open(io.BytesIO(image.data)).convert('RGBA')
    im.thumbnail((900,900))
    q=im.convert('RGB').quantize(colors,dither=Image.Dither.NONE)
    pal=q.getpalette()
    alpha=np.asarray(im)[:,:,3]>96
    result=[]
    for idx in np.unique(q):
        mask=((np.asarray(q)==idx)&alpha).astype('uint8')
        n,labs,stats,_=cv.connectedComponentsWithStats(mask)
        for k in np.argsort(-stats[1:,4])+1:
            x,y,w,h,a=stats[k]
            if a<8: break
            m=(labs[y:y+h,x:x+w]==k).astype('uint8')
            part=trace(m,x,y,hx(pal[3*idx:3*idx+3]))
            if not part: continue
            part.x=image.x+part.x*image.w/im.width
            part.y=image.y+part.y*image.h/im.height
            part.w*=image.w/im.width
            part.h*=image.h/im.height
            result.append(part)
            if len(result)>700: raise ValueError('颜色区域过碎。请先裁小图片，再尝试分色。')
    if not result: raise ValueError('未找到足够大的色块。')
    return result

def fragments(img,mask):
    # Close small gaps in photos without merging adjacent flat components.
    H,W=mask.shape
    n,labs,stats,_=cv.connectedComponentsWithStats(mask)
    minarea=max(5,int(max(W,H)**2/490000))
    remain=[i for i in range(1,n) if stats[i,4]>=minarea]
    if len(remain)>1200:
        near=cv.dilate(mask,np.ones((7,7),np.uint8))
        n,labs,stats,_=cv.connectedComponentsWithStats(near)
        remain=[i for i in range(1,n) if stats[i,4]>=55]
    parts=[]
    if len(remain)>1400: raise ValueError('图像噪点过多，请裁剪结构图或改用清晰的原图。')
    for i in remain:
        x,y,w,h,area=[int(v) for v in stats[i]]
        block=img[y:y+h,x:x+w]
        m=((labs[y:y+h,x:x+w]==i)&(mask[y:y+h,x:x+w]>0)).astype('uint8')
        if m.sum()<minarea: continue
        pixels=block[m>0]
        col=mode(pixels)
        flat=np.mean(diff(pixels,col)<34)
        part=None
        if flat>.43:
            part=connector(m,x,y,hx(col))
            detailed=(min(w,h)>=18 and len(pixels)>.45*w*h and
                      np.std(pixels,axis=0).mean()>28 and flat<.82)
            if not part and max(w,h)>2 and not detailed: part=trace(m,x,y,hx(col))
        if not part:
            raw=Image.fromarray(np.dstack([block,m*255]))
            part=Part('image',x,y,w,h,data=png(raw))
        parts.append(part)
    return parts

def raster(im,name,progress=lambda s:None,ocr=True,detail=False):
    from photos import protect
    from dense import dense_labels,dense_graphics
    if im.mode!='RGB':
        layer=im.convert('RGBA')
        im=Image.new('RGB',im.size,'white')
        im.paste(layer,mask=layer.getchannel('A'))
    if min(im.size)<8: raise ValueError('图片尺寸过小。')
    original=im
    if max(im.size)>3200:
        im=original.copy()
        im.thumbnail((3200,3200),Image.Resampling.LANCZOS)
    img=np.asarray(im)
    progress('读取中英文标签')
    found,z=detect_labels(img) if ocr else ([],1.)
    if detail or len(found)>=26:
        # Normalise only the segmentation scale. The source pixels are never upsampled on export.
        scale=min(2.,1468/max(im.size)) if max(im.size)<1100 else min(1.,1900/max(im.size))
        if scale!=1.:
            im=im.resize((max(1,round(im.width*scale)),max(1,round(im.height*scale))),
                         Image.Resampling.LANCZOS if scale<1 else Image.Resampling.BICUBIC)
            img=np.asarray(im)
            z/=scale
    progress('保护照片、视频帧与特征图')
    work,pictures,exclude=protect(img,original,found,z)
    bg=mode(work)
    dense=detail or (len(found)>=26 or len(pictures)>=4) and np.mean(bg)>175
    if dense:
        words,rest=dense_labels(work,found,z,exclude)
        progress('分离密集图层与交叉连线')
        objects=dense_graphics(rest,bg,exclude)
    else:
        if exclude is not None:
            found=[f for f in found if not exclude[tuple(np.minimum(np.mean(f[0],axis=0)/z,
                            [im.width-1,im.height-1]).astype(int)[::-1])]]
        words,rest=read_labels(work,(found,z)) if ocr else ([],work)
        progress('定位节点和连接线')
        edge=mode(np.concatenate([rest[0],rest[-1],rest[:,0],rest[:,-1]]))
        if diff(bg,edge)<70:bg=edge
        shapes,mask=nodes(rest,bg)
        if exclude is not None:mask[exclude>0]=0
        objects=shapes+fragments(rest,mask)
    info='精细识别' if dense else ('位图识别' if ocr else '仅轮廓')
    if pictures:info+=f' · {len(pictures)} 张原图切片'
    if im.size!=original.size:
        sx=original.width/im.width;sy=original.height/im.height
        for p in objects+words:
            p.x*=sx;p.y*=sy;p.w*=sx;p.h*=sy
            p.size*=sy;p.thick*=sy;p.radius*=sy
        for p in pictures:
            left=round(p.x*sx);top=round(p.y*sy)
            p.w=round((p.x+p.w)*sx)-left;p.h=round((p.y+p.h)*sy)-top
            p.x=left;p.y=top
    return Page(name,*original.size,png(original),objects+pictures+words,hx(bg),info)
