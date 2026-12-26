"""Detect picture islands separately from text/line art. Only analysis uses a thumbnail."""
from io import BytesIO
import numpy as np
import cv2 as cv
from PIL import Image
from model import Part,png

def picture(im,x,y,w,h,role='原图切片'):
    return Part('image',x,y,w,h,data=png(im.crop((x,y,x+w,y+h))),role=role)

def grid_split(part,cols,rows=1):
    im=Image.open(BytesIO(part.data))
    if min(cols,rows)<1 or cols>im.width or rows>im.height or cols*rows>256:
        raise ValueError('分割数量超出图片尺寸或超过 256 块。')
    xs=[round(i*im.width/cols) for i in range(cols+1)]
    ys=[round(i*im.height/rows) for i in range(rows+1)]
    result=[]
    for j,(t,b) in enumerate(zip(ys,ys[1:])):
        for i,(l,r) in enumerate(zip(xs,xs[1:])):
            result.append(Part('image',part.x+l*part.w/im.width,part.y+t*part.h/im.height,
                    (r-l)*part.w/im.width,(b-t)*part.h/im.height,
                    data=png(im.crop((l,t,r,b))),role=f'分割图片 {j*cols+i+1}'))
    return result

def frame_bounds(a):
    """Split only regularly spaced seams with a measured jump between neighbours."""
    h,w=a.shape[:2]
    if w<3.4*h or h<20: return [0,w]
    stripe=a[2:-2].astype('float32')
    gradient=np.mean(abs(np.diff(stripe,axis=1)),axis=(0,2))
    typical=np.median(gradient)
    best=0
    cuts=[0,w]
    for n in range(max(2,int(w/h/2.25)),min(26,round(w/h/1.2)+1)):
        ratio=w/(n*h)
        if not 1.15<=ratio<=2.3:continue
        edges=[]
        for j in range(1,n):
            mid=round(w*j/n)-1
            r=max(2,int(w/n*.024))
            edges.append(mid-r+int(np.argmax(gradient[mid-r:mid+r+1])))
        strengths=gradient[edges]/max(typical,1)
        score=np.mean(np.clip(strengths,0,4))/(1+1.55*abs(ratio-16/9))
        if min(strengths)>1.38 and np.median(strengths)>1.95 and score>best:
            best=score
            cuts=[0]+[int(q)+1 for q in edges]+[w]
    return cuts

def is_texture(block):
    h,w=block.shape[:2]
    z=min(1.,190/max(h,w))
    if z<1: block=cv.resize(block,None,fx=z,fy=z,interpolation=cv.INTER_AREA)
    sm=cv.medianBlur(block,5)
    idx=((sm.astype('int32')//20)@[256,16,1]).ravel()
    bins=np.bincount(idx)/idx.size
    bins=bins[bins>0]
    entropy=-(bins*np.log2(bins)).sum()
    dominant=np.sort(bins)[-2:].sum()
    gray=cv.cvtColor(sm,cv.COLOR_RGB2GRAY)
    contrast=np.percentile(gray,80)-np.percentile(gray,25)
    return ((entropy>3.67 and dominant<.41) or
            (entropy>3.33 and dominant<.46 and contrast>48) or
            (entropy>3.45 and dominant<.54 and np.median(gray)<148 and min(h,w)>36 and w/h<1.5))

def photo_boxes(img):
    H,W=img.shape[:2]
    gray=cv.cvtColor(img,cv.COLOR_RGB2GRAY)
    # Light paper and dark mode both occur in screenshots.
    dark=np.median(gray)<104
    active=(gray>54 if dark else gray<206).astype('uint8')
    k=max(5,min(13,round(max(H,W)/240)|1))
    active=cv.morphologyEx(active,cv.MORPH_OPEN,np.ones((k,k),np.uint8))
    n,labels,stats,_=cv.connectedComponentsWithStats(active)
    candidates=[]
    for i in np.argsort(-stats[1:,4])+1:
        x,y,w,h,area=map(int,stats[i])
        if area<420:break
        if min(w,h)<18 or area<w*h*.55 or w*h>W*H*.86:continue
        block=img[y:y+h,x:x+w]
        if not is_texture(block):continue
        # A panel that contains many labels on white is not a single photo.
        g=gray[y:y+h,x:x+w]
        if np.mean(g<40 if dark else g>242)>.27:continue
        bounds=frame_bounds(block)
        for j,(l,r) in enumerate(zip(bounds,bounds[1:])):
            pad=1
            left=max(0,x+l-(pad if not j else 0))
            right=min(W,x+r+(pad if r==w else 0))
            top=max(0,y-pad)
            bottom=min(H,y+h+pad)
            role=f'视频帧 {j+1}' if len(bounds)>2 else '原图切片'
            candidates.append((left,top,right,bottom,role))
        if len(candidates)>=250: break
    return sorted(candidates,key=lambda r:(r[1],r[0]))

def protect(img,original,recognition=(),z=1.):
    """Return a cleaned analysis canvas, and independent, source-resolution PNG crops."""
    H,W=img.shape[:2]
    boxes=photo_boxes(img)
    if not boxes:return img,[],None
    work=img.copy()
    exclusion=np.zeros((H,W),np.uint8)
    pictures=[]
    sx,sy=original.width/W,original.height/H
    labels=[]
    for corners,txt,score in recognition:
        if len(txt.strip())>=2 and score>.7:
            coords=np.asarray(corners)/z
            labels.append((*coords.mean(axis=0),*np.ptp(coords,axis=0)))
    for x,y,r,b,role in boxes:
        # A two-colour module may appear richly textured because of tiny text.
        # Prefer a native text layer if the candidate cuts through an OCR label.
        if any(min(r,cx+tw/2)-max(x,cx-tw/2)>.33*min(tw,r-x)
               and min(b,cy+th/2)-max(y,cy-th/2)>.5*min(th,b-y)
               and (tw>.36*(r-x) or th>.4*(b-y)) for cx,cy,tw,th in labels):
            continue
        # Sample the surrounding colour. Nothing from the recoloured analysis
        # buffer is used to create the exported photo.
        ring=img[max(0,y-2):min(H,b+2),max(0,x-2):min(W,r+2)]
        samples=np.vstack((ring[0],ring[-1],ring[:,0],ring[:,-1]))
        bg=np.median(samples,axis=0).astype('uint8')
        work[y:b,x:r]=bg
        exclusion[y:b,x:r]=1
        crop=original.crop((round(x*sx),round(y*sy),round(r*sx),round(b*sy)))
        pictures.append(Part('image',x,y,r-x,b-y,data=png(crop),role=role))
    return work,pictures,exclusion if pictures else None
