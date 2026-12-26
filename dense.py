"""Text separation and layered recovery for crowded, illustrated diagrams."""
import math,re
import numpy as np
import cv2 as cv
from PIL import Image
from model import Part,Page,font_for,hx,png
from raster import mode,diff,connector,text_size,trace

def boundaries(ink,txt):
    """Insert missing spaces for Latin OCR, including run-together words in small captions."""
    from raster import font_at_100
    if not re.fullmatch(r'''[a-zA-Z0-9._:;,'"’()/+·&= %\-]{4,}''',txt) or re.fullmatch(r'[\d,.%]+',txt):return txt
    f=font_at_100('Arial',False)
    plain=txt.replace(' ','')
    if not plain:return txt
    h,w=ink.shape
    cols=np.where(ink.any(axis=0))[0]
    if not len(cols): return txt
    gaps=[((x+y+1)/2,y-x-1) for x,y in zip(cols,cols[1:]) if y-x>max(2.5,h*.235)]
    if not gaps: return txt
    # Account for the width occupied by detected gaps before mapping letters.
    widths=np.array([f.getlength(ch) for ch in plain])
    mid=widths.cumsum()[:-1]/widths.sum()
    if not mid.size: return txt
    cuts={len(txt[:i].replace(' ','')) for i,ch in enumerate(txt) if ch==' '}
    spaces=sum(g for _,g in gaps)
    before=0.
    for place,gap in gaps:
        u=(place-gap*.5-before)/max(w-spaces,1)
        before+=gap
        at=int(np.argmin(abs(mid-u)))+1
        if any(abs(at-j)<=1 for j in cuts): continue
        if abs(mid[at-1]-u)*w>max(4,h*.32):continue
        if at==1 and plain[0].isupper() and plain[1].islower():continue
        if plain[at-1] not in '(-' and plain[at] not in ').,-':cuts.add(at)
    out=''.join((' ' if i in cuts else '')+ch for i,ch in enumerate(plain))
    out=re.sub(r'\s*([/&])\s*',r' \1 ',out) if re.search(r'\s[/&]|[/&]\s',out) else out
    if ':' in out:out=re.sub(r'(\d)([a-z]{4,})',r'\1 \2',out)
    return out

def dense_labels(img,boxes,z,exclude=None):
    H,W=img.shape[:2]
    clean=img.copy()
    words=[]
    for corners,txt,conf in boxes or []:
        txt=txt.strip()
        if not txt or not re.search(r'[\w\u2200-\u22ff+%=&]',txt):continue
        if txt in ('+++','++','...','…'): continue
        box=np.array(corners)/z
        cx,cy=box.mean(axis=0)
        bw,bh=np.ptp(box,axis=0)
        if min(bh,bw)<4:continue
        pad=max(2,round(bh*.14))
        margin=np.array([max(pad,round(.32*bh)),pad])
        l,t=np.maximum(np.floor(box.min(axis=0)).astype(int)-margin,0)
        r,b=np.minimum(np.ceil(box.max(axis=0)).astype(int)+margin+1,[W,H])
        if not (r>l+4 and b>t+4):continue
        if exclude is not None and exclude[round(min(H-1,cy)),round(min(W-1,cx))]: continue
        block=img[t:b,l:r]
        gray=cv.cvtColor(block,cv.COLOR_RGB2GRAY)
        core=gray[pad:-pad,pad:-pad]
        if not core.size:continue
        a,top=np.percentile(core,[6,83])
        if top-a<32:continue
        light=np.median(core)<100 and a<68 and top>155
        if light: gray=255-gray
        a,top=np.percentile(gray[pad:-pad,pad:-pad],[5,84])
        ink=(gray<top-.41*(top-a)).astype('uint8')
        # Disconnect descenders touching a table rule before finding glyphs.
        rule=cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones((1,max(19,int(bw*.83))),np.uint8))
        ink[rule>0]=0
        num,labs,stats,centers=cv.connectedComponentsWithStats(ink)
        wanted=[]
        for i,(x,y,w,h,area) in enumerate(stats[1:],1):
            mx,my=centers[i]+[l,t]
            if abs(my-cy)>bh*.405 or abs(mx-cx)>bw/2+1 and not (abs(mx-cx)<=bw/2+.22*bh and h>.48*bh): continue
            if w>bh*3.5 and h<bh*.35 or h>bh*1.13:continue
            if h>.82*bh and (y==0 or y+h>=b-t) and w<.44*bh:continue
            if w>bw*.72 and len(txt)>3 and (x==0 or y==0 or x+w>=r-l or y+h>=b-t):continue
            if len(txt)>2 and (w>bw*.8 and h<bh*.31 or h>.95*bh and w<.16*bh):continue
            if min(x,y)==0 and (w>bw*.85 or h>bh*.84): continue
            wanted.append(i)
        mask=np.isin(labs,wanted).astype('uint8')
        # Fragments of another baseline should not expand the current line.
        if len(txt)>2:
            rows=np.where(mask.any(axis=1))[0]
            if len(rows)>2:
                groups=np.split(rows,np.where(np.diff(rows)>2)[0]+1)
                if len(groups)>1:
                    main=max(groups,key=lambda g:mask[g].sum())
                    for g in groups:
                        if g is not main and abs(g.mean()+t-cy)>bh*.32: mask[g]=0
        yy,xx=np.where(mask)
        if len(xx)<4:continue
        left,right=int(xx.min()),int(xx.max())+1
        up,down=int(yy.min()),int(yy.max())+1
        w,h=right-left,down-up
        if w<bw*.43 or h<bh*.20:continue
        if txt=='+' and (h>=bh*1.05 or w>=bw):continue
        inside=mask[up:down,left:right]
        txt=boundaries(inside,txt)
        # Dark writing on pastel fills is common. Sample the body of the label,
        # avoiding outside panel edges, and remove just the connected glyphs.
        center=block[up:down,left:right]
        tone=gray[up:down,left:right]
        bg=mode(center[tone>=np.percentile(tone,67)])
        fg=mode(center[tone<=np.percentile(tone,6)])
        # Include nearby dots on i/j, ascenders and descenders crossing an OCR box.
        for i,(x,y,cw,ch,area) in enumerate(stats[1:],1):
            if cw<bh*.34 and ch<bh*.37 and left<=x+cw/2<=right and up-2<=y and y+ch<=down+2:
                mask[labs==i]=1
            if cw<=bh*.22 and ch<bh*.8 and x+cw>=left-5 and x<=right+3 and y>=up-1 and y+ch<=down+1:
                mask[labs==i]=1
        erase=cv.dilate(mask,np.ones((3,3),np.uint8))
        erase[(labs!=0)&(mask==0)]=0
        erase[rule>0]=0
        clean[t:b,l:r][erase>0]=bg
        font=font_for(txt)
        size=text_size(txt,w+1,h+1,font)
        if font=='Arial' and size<h*1.25 and len(txt)>2:
            font='Arial Narrow'
            size=min(size*1.20,(h+.7)*1.38)
        x0=l+left;y0=t+up
        # A long blank gap in a single OCR line can separate adjacent columns.
        cols=np.flatnonzero(inside.any(axis=0))
        if len(cols)>1 and ' ' in txt and np.diff(cols).max()>max(9,.76*h):
            k=int(np.argmax(np.diff(cols)))
            space=min([i for i,c in enumerate(txt) if c==' '],key=lambda i:abs(i/len(txt)-cols[k]/w))
            if abs(space/len(txt)-cols[k]/w)<.19:
                for start,end,value in ((0,cols[k]+1,txt[:space]),(cols[k+1],w,txt[space+1:])):
                    fw=end-start
                    sz=min(size,text_size(value,fw+1,h+1,font)*(1.2 if font=='Arial Narrow' else 1))
                    words.append(Part('text',int(x0+start),float(y0+h/2-sz*.625),int(fw),float(sz*1.25),
                           fill=hx(fg),text=value,size=float(sz),font=font,score=float(conf)))
                continue
        words.append(Part('text',int(x0),float(y0+h/2-size*.625),w,float(size*1.25),
                 fill=hx(fg),text=txt,size=float(size),font=font,score=float(conf)))
    return words,clean


def regions(clean,bg):
    H,W=clean.shape[:2]
    gray=cv.cvtColor(clean,cv.COLOR_RGB2GRAY)
    taken=[]
    for threshold,smooth in ((124,False),(94,False),(194,False),(243,True),(215,True)):
        active=(gray<threshold).astype(np.uint8)
        if smooth:
            active=cv.morphologyEx(active,cv.MORPH_OPEN,np.ones((7,7),np.uint8))
        paths,_=cv.findContours(active,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
        for path in sorted(paths,key=cv.contourArea,reverse=True)[:700]:
            x,y,w,h=cv.boundingRect(path)
            if min(w,h)<16 or w*h<470 or w*h>.94*W*H: continue
            if cv.contourArea(path)/w/h<(.895 if smooth else .88):continue
            if any(max(abs(a.x-x),abs(a.y-y),abs(a.w-w),abs(a.h-h))<max(5,min(w,h)*.04) for a in taken):continue
            if smooth and w*h<3000:continue
            if not smooth and w*h>12000 and threshold!=194:continue
            if not smooth and w*h>15000 and min(w,h)<32:continue
            region=clean[y:y+h,x:x+w]
            lum=gray[y:y+h,x:x+w]
            # Sample an inner ring and require agreement between opposite sides.
            inset=min(6,max(3,round(min(w,h)*.1)))
            k=inset
            band=np.vstack((region[k,2*k:-2*k],region[-k-1,2*k:-2*k],
                            region[2*k:-2*k,k],region[2*k:-2*k,-k-1]))
            if not len(band):continue
            fill=mode(band)
            if not smooth and w*h>15000:
                core=region[k:-k,k:-k]
                fill=mode(core)
                if diff(fill,bg)<12:fill=bg
            elif np.mean(diff(band,fill)<22)<.61: continue
            if smooth and diff(fill,bg)<8: continue
            # Detect strokes along both axes; ignore crossing wires and labels.
            zz=min(3,min(w,h)//4)
            samples=[]
            for side in (region,region[::-1],region.transpose(1,0,2),region.transpose(1,0,2)[::-1]):
                scan=side[:zz,zz:-zz]
                samples.append(np.median(scan[scan.sum(axis=2).argmin(axis=0),np.arange(scan.shape[1])],axis=0))
            edge=np.median(samples,axis=0)
            stroke=''
            if not smooth and np.mean(edge)>np.mean(fill)-18 and diff(fill,bg)<30: continue
            if np.mean(edge)<np.mean(fill)-24:
                stroke=hx(edge)
            if smooth and not stroke and w*h>12500 and min(w,h)>65 and diff(fill,bg)>18:
                stroke=hx(np.clip(fill.astype(int)-35,0,255))
            # A broad box containing several adjacent colour swatches is not a node.
            if not smooth and min(w,h)<=22 and w>2.7*h:continue
            rect='round'
            radius=min(11,round(min(w,h)*.185))
            if smooth and (w>5.5*h or not stroke and min(w,h)>45): rect='rect'
            if smooth and w>5*h: stroke=''
            if not smooth and not stroke and diff(fill,bg)<15:continue
            part=Part(rect,x+.5,y+.5,w-1,h-1,hx(fill),stroke,1.15 if stroke else 0,radius=radius)
            taken.append(part)
            if len(taken)>500: break
    for p in taken:
        if p.kind!='rect' or p.w<4*p.h:continue
        for panel in taken:
            if (panel.h>2*p.h and abs(panel.x-p.x)<=3 and abs(panel.y-p.y)<=4
                and abs(panel.w-p.w)<5):
                bot=p.y+p.h
                p.x=panel.x+1;p.y=panel.y+1;p.w=panel.w-2;p.h=bot-p.y
                break
    return sorted(taken,key=lambda q:-q.w*q.h)

def dense_graphics(clean,bg,exclude):
    """Recover independent panel, module and wire layers. No full-canvas picture."""
    H,W=clean.shape[:2]
    shapes=regions(clean,bg)
    estimate=np.full_like(clean,bg)
    horizontal=np.zeros((H,W),np.uint8)
    vertical=np.zeros((H,W),np.uint8)
    for p in shapes:
        x,y,w,h=int(p.x),int(p.y),int(p.w)+1,int(p.h)+1
        fill=tuple(bytes.fromhex(p.fill))
        estimate[y:y+h,x:x+w]=fill
        # Suppress boundary pixels only along the frame, keeping separate links.
        for yy in (y,y+h-1):cv.line(horizontal,(x,yy),(x+w-1,yy),1,3)
        for xx in (x,x+w-1):cv.line(vertical,(xx,y),(xx,y+h-1),1,3)
        if p.kind=='round':
            k=max(2,round(p.radius*.6))
            for a in (x,x+w-k):
                for b in (y,y+h-k):
                    horizontal[b:b+k,a:a+k]=1
                    vertical[b:b+k,a:a+k]=1
    blocked=(horizontal|vertical)
    darkness=cv.cvtColor(clean,cv.COLOR_RGB2GRAY)
    ink=(darkness<94).astype('uint8')
    bridge_x=(cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones((1,9),np.uint8))>0)&(horizontal==0)
    bridge_y=(cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones((9,1),np.uint8))>0)&(vertical==0)
    f=(diff(clean,estimate)>35)&((blocked==0)|bridge_x|bridge_y)
    # Ignore the narrow scanner/screenshot border.
    if H>100 and W>100:
        for row in (f,f[::-1],f.T,f.T[::-1]):
            for i in range(4):
                if np.mean(row[i])<.55:break
                row[i]=False
    if exclude is not None:f[exclude>0]=False
    m=f.astype('uint8')
    count,lab,stats,_=cv.connectedComponentsWithStats(m)
    parts=[]
    for i,(x,y,w,h,a) in enumerate(stats[1:],1):
        x,y,w,h,a=map(int,(x,y,w,h,a))
        if a<5 or w*h>.85*W*H:continue
        if min(x,y,W-x-w,H-y-h)<=1 and min(w,h)<7:continue
        mask=(lab[y:y+h,x:x+w]==i).astype('uint8')
        block=clean[y:y+h,x:x+w]
        pixels=block[mask>0]
        dark=pixels.mean(axis=1)
        color=hx(mode(pixels[dark<=np.percentile(dark,28)]))
        item=None
        item=straight_link(mask,x,y,color)
        if item is None:
            if max(w,h)<=4:
                item=Part('ellipse',x,y,w,h,color)
            elif min(w,h)>=4 and a<.52*w*h and np.percentile(dark,8)<72 and a<55000 and w*h<500000:
                # Trace silhouettes at subpixel resolution. Holes, junctions
                # and bends stay together as a native editable freeform.
                fg=mask*(block.mean(axis=2)<151)
                if fg.sum()>.38*a:
                    upscaled=cv.resize(fg.astype('float32'),None,fx=3,fy=3,interpolation=cv.INTER_LINEAR)
                    item=trace((upscaled>.43).astype('uint8'),0,0,color)
                    if item:
                        item.x=x+item.x/3;item.y=y+item.y/3;item.w/=3;item.h/=3
                        item.role='自由轮廓'
            elif np.std(pixels,axis=0).mean()<20 and a>60 and min(w,h)>=8 and a>w*h*.6:
                item=trace(mask,x,y,color)
            if not item:
                item=Part('image',x,y,w,h,data=png(Image.fromarray(np.dstack((block,mask*255)))),role='局部细节')
        parts.append(item)
        if len(parts)>1700:raise ValueError('细节过多，请先裁剪图片。')
    return shapes+parts



def straight_link(mask,x,y,color):
    """A straight shaft has a stable centre line and widens only at its very end."""
    h,w=mask.shape
    if max(w,h)<12 or min(w,h)>max(w,h)*.87:return
    horizontal=w>=h
    a=mask if horizontal else mask.T
    width=a.sum(axis=0)
    n=len(width)
    if not width.all():return
    mid=width[n//3:n*2//3]
    t=float(np.median(mid))
    cent=(np.arange(a.shape[0])+.5)@a/width
    c=float(np.median(cent))
    if np.percentile(abs(cent-c),96)>1.3 or t>5:return
    left=width[:n//3].max()
    right=width[-n//3:].max()
    if max(width)>max(14,t*5.5) or max(mid)>max(t*1.8,t+2):return
    if max(left,right)<t*1.72+1:
        if a.shape[0]>t+2:return
        name='line'
    else:
        if max(left,right)>max(t*9,13) or abs(cent[0]-cent[-1])>2.7:return
        if min(left,right)>t*1.72+1 and min(left,right)<max(left,right)*.75:return
        name='both' if min(left,right)>t*1.72+1 else 'arrow'
    thick=max(.85,min(2.4,t*.67))
    if name!='line':thick=max(thick,min(2.1,max(left,right)/5.2))
    a0,b0=(x,y+c) if horizontal else (x+c,y)
    dw,dh=(w,0) if horizontal else (0,h)
    if left>right and name=='arrow': a0+=dw;b0+=dh;dw=-dw;dh=-dh
    return Part(name,a0,b0,dw,dh,stroke=color,thick=thick)

