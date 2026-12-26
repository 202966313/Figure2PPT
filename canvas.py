import math,io
from PIL import Image
from functools import lru_cache
from PyQt5.QtCore import Qt,QRectF,QPointF,pyqtSignal
from PyQt5.QtGui import (QPainter,QColor,QPen,QFont,QImage,QPolygonF,QPainterPath,QBrush,QTransform)
from PyQt5.QtWidgets import QWidget,QInputDialog
from model import Part,LINES,font_for,png

@lru_cache(32)
def as_image(data):
    return QImage.fromData(data)

def vector_path(p):
    path=QPainterPath()
    for cmd,*vals in p.path:
        points=[p.y+v*p.h if i%2 else p.x+v*p.w for i,v in enumerate(vals)]
        if cmd=='M': path.moveTo(*points)
        elif cmd=='L': path.lineTo(*points)
        elif cmd=='C': path.cubicTo(*points)
        elif cmd=='Q': path.quadTo(*points)
        else: path.closeSubpath()
    return path

def draw(g,p):
    g.save()
    box=QRectF(*p.bounds())
    if p.angle:
        g.translate(box.center()); g.rotate(p.angle); g.translate(-box.center())
    if p.kind=='text':
        font=QFont(p.font)
        font.setPixelSize(max(1,round(p.size)))
        font.setBold(p.bold); font.setItalic(p.italic)
        font.setHintingPreference(QFont.PreferNoHinting)
        g.setFont(font)
        g.setPen(QColor('#'+(p.fill or '152D4C')))
        g.drawText(box,Qt.AlignCenter|Qt.TextDontClip,p.text)
    elif p.kind=='image': g.drawImage(box,as_image(p.data))
    else:
        if p.stroke:
            pen=QPen(QColor('#'+p.stroke),p.thick,Qt.DashLine if p.dashed else Qt.SolidLine)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.FlatCap)
            g.setPen(pen)
        else: g.setPen(Qt.NoPen)
        g.setBrush(QBrush(QColor('#'+p.fill)) if p.fill else Qt.NoBrush)
        if p.kind in LINES:
            a,b=QPointF(p.x,p.y),QPointF(p.x+p.w,p.y+p.h)
            g.drawLine(a,b)
            def head(end,start):
                d=math.hypot(p.w,p.h)
                unit=(end-start)/max(.001,d)
                q=min(d*.42,p.thick*4.6)
                side=QPointF(-unit.y(),unit.x())*(q/2)
                base=end-unit*q
                g.setPen(Qt.NoPen); g.setBrush(QColor('#'+(p.stroke or '354A5D')))
                g.drawPolygon(QPolygonF([end,base+side,base-side]))
            if p.kind in ('arrow','both'): head(b,a)
            if p.kind=='both': head(a,b)
        elif p.kind=='ellipse': g.drawEllipse(box)
        elif p.kind=='diamond':
            x,y=box.center().x(),box.center().y()
            g.drawPolygon(QPolygonF([QPointF(x,box.top()),QPointF(box.right(),y),
                                    QPointF(x,box.bottom()),QPointF(box.left(),y)]))
        elif p.kind=='round':
            r=p.radius or .166*min(p.w,p.h)
            g.drawRoundedRect(box,r,r)
        elif p.kind=='path': g.drawPath(vector_path(p))
        else: g.drawRect(box)
    g.restore()

class Canvas(QWidget):
    picked=pyqtSignal(int)
    changed=pyqtSignal()
    before=pyqtSignal()
    zoomed=pyqtSignal(str)
    completed=pyqtSignal()
    cropped=pyqtSignal(object)
    def __init__(self):
        super().__init__()
        self.page=None; self.sel=-1
        self.orig=False; self.tool=''
        self.drag=''; self.dragged=False
        self.start=QPointF(); self.now=QPointF()
        self.zoom=1.; self.pan=QPointF()
        self.setMinimumSize(290,235); self.setFocusPolicy(Qt.StrongFocus)

    def fit(self):
        self.zoom=1.; self.pan=QPointF()
        self.zoomed.emit('100%'); self.update()

    def matrix(self):
        w,h=self.page.width,self.page.height
        scale=min((self.width()-46)/w,(self.height()-46)/h)*self.zoom
        return (QPointF((self.width()-w*scale)/2,(self.height()-h*scale)/2)+self.pan,scale)

    def to_page(self,pt):
        offset,k=self.matrix()
        return (QPointF(pt)-offset)/k

    def select(self,i):
        self.sel=i; self.picked.emit(i); self.update()

    def set_tool(self,tool):
        self.tool=tool
        self.drag=''
        self.setCursor(Qt.CrossCursor if tool else Qt.ArrowCursor)
        self.update()

    def paintEvent(self,event):
        g=QPainter(self)
        g.fillRect(self.rect(),QColor('#E9EFF4'))
        g.setRenderHints(QPainter.Antialiasing|QPainter.TextAntialiasing|QPainter.SmoothPixmapTransform)
        if not self.page: return
        offset,k=self.matrix()
        g.translate(offset); g.scale(k,k)
        bounds=QRectF(0,0,self.page.width,self.page.height)
        g.fillRect(bounds.adjusted(-1/k,-1/k,1/k,2/k),QColor('#CFDAE3'))
        g.fillRect(bounds,QColor('#'+self.page.bg))
        g.save()
        g.setClipRect(bounds)
        if self.orig or self.tool in ('crop','label','extract'):
            g.drawImage(bounds,as_image(self.page.source))
        else:
            for item in self.page.items: draw(g,item)
        g.restore()
        if self.drag=='new':
            g.setPen(QPen(QColor('#008377'),1.7/k,Qt.DashLine))
            g.setBrush(QColor(0,154,134,35))
            if self.tool in LINES: g.drawLine(self.start,self.now)
            else: g.drawRect(QRectF(self.start,self.now).normalized())
        elif 0<=self.sel<len(self.page.items) and not self.orig and not self.tool:
            item=self.page.items[self.sel]
            box=QRectF(*item.bounds())
            pen=QPen(QColor('#05867A'),1.7/k,Qt.DashLine)
            g.setPen(pen); g.setBrush(Qt.NoBrush)
            if item.kind in LINES: g.drawLine(QPointF(item.x,item.y),QPointF(item.x+item.w,item.y+item.h))
            else: g.drawRect(box.adjusted(-2/k,-2/k,2/k,2/k))
            g.setPen(QPen(QColor('white'),1.2/k))
            g.setBrush(QColor('#05867A'))
            g.drawEllipse(QPointF(item.x+item.w,item.y+item.h),5/k,5/k)

    def zoom_by(self,factor,point=None):
        if not self.page: return
        goal=max(.3,min(12,self.zoom*factor))
        center=QPointF(self.width()/2,self.height()/2)
        pt=point or center
        self.pan=pt-center-(pt-center-self.pan)*(goal/self.zoom)
        self.zoom=goal; self.zoomed.emit(f'{goal*100:.0f}%'); self.update()

    def wheelEvent(self,e):
        self.zoom_by(1.15 if e.angleDelta().y()>0 else 1/1.15,QPointF(e.pos()))

    def hit(self,p):
        tol=5/self.matrix()[1]
        for i in range(len(self.page.items)-1,-1,-1):
            a=self.page.items[i]
            if a.kind in LINES:
                d=p-QPointF(a.x,a.y)
                u=(d.x()*a.w+d.y()*a.h)/max(.01,a.w*a.w+a.h*a.h)
                if -.06<=u<=1.06 and math.hypot(d.x()-u*a.w,d.y()-u*a.h)<tol+a.thick*.6: return i
            else:
                box=QRectF(*a.bounds())
                if a.angle: box=QTransform().translate(box.center().x(),box.center().y()).rotate(a.angle).mapRect(box.translated(-box.center()))
                if not box.adjusted(-tol/2,-tol/2,tol/2,tol/2).contains(p): continue
                if a.kind=='path' and a.path and not a.angle:
                    if not vector_path(a).intersects(QRectF(p.x()-tol,p.y()-tol,2*tol,2*tol)):continue
                if a.kind=='image' and a.role=='局部细节' and not a.angle:
                    im=as_image(a.data)
                    ix=int((p.x()-a.x)*im.width()/max(.01,a.w))
                    iy=int((p.y()-a.y)*im.height()/max(.01,a.h))
                    if not im.valid(ix,iy) or im.pixelColor(ix,iy).alpha()<10:continue
                return i
        return -1

    def mousePressEvent(self,e):
        if not self.page: return
        self.setFocus(); self.dragged=False
        p=self.to_page(e.pos())
        self.start=self.now=p
        if e.button()!=Qt.LeftButton or (self.orig and not self.tool):
            self.drag='pan'; self.old=e.pos(); return
        if self.tool: self.drag='new'; return
        if self.sel>=0:
            item=self.page.items[self.sel]
            if math.hypot(p.x()-item.x-item.w,p.y()-item.y-item.h)<9/self.matrix()[1]:
                self.ratio=item.w/max(.01,item.h)
                self.drag='resize'; return
        self.select(self.hit(p))
        if self.sel>=0: self.drag='move'

    def mouseMoveEvent(self,e):
        if not self.drag or not self.page: return
        if self.drag=='pan':
            self.pan+=QPointF(e.pos()-self.old); self.old=e.pos(); self.update(); return
        p=self.to_page(e.pos())
        if self.drag=='new': self.now=p
        elif self.sel>=0:
            if not self.dragged:
                if (p-self.start).manhattanLength()<1/self.matrix()[1]: return
                self.before.emit(); self.dragged=True
            item=self.page.items[self.sel]
            if self.drag=='move':
                delta=p-self.now
                item.x+=delta.x(); item.y+=delta.y()
                self.now=p
            elif self.drag=='resize':
                item.w=p.x()-item.x; item.h=p.y()-item.y
                if item.kind not in LINES:
                    item.w=max(3,item.w); item.h=max(3,item.h)
                    if item.kind=='image' and self.ratio>0:
                        item.w=max(3,(item.w*self.ratio+item.h)*self.ratio/(1+self.ratio**2))
                        item.h=item.w/self.ratio
        self.update()

    def mouseReleaseEvent(self,e):
        if not self.page: return
        what=self.drag; self.drag=''
        if what=='new':
            end=self.to_page(e.pos())
            rect=QRectF(self.start,end).normalized().intersected(QRectF(0,0,self.page.width,self.page.height))
            self.new(rect,end)
            self.completed.emit()
        elif what in ('move','resize') and self.dragged: self.changed.emit()
        self.update()

    def new(self,r,end):
        tool=self.tool
        x,y,w,h=r.getRect()
        if tool=='crop':
            if w>10 and h>10: self.cropped.emit(r.toAlignedRect())
            return
        unit=max(1,self.page.width/530)
        if tool=='extract':
            if w<4 or h<4:return
            rect=r.toAlignedRect()
            x,y,w,h=rect.getRect()
            im=Image.open(io.BytesIO(self.page.source)).crop((x,y,x+w,y+h))
            part=Part('image',x,y,w,h,data=png(im),role='手动原图切片')
        elif tool in ('label','text'):
            txt,ok=QInputDialog.getMultiLineText(self,'新增文字','输入文字，可换行')
            if not (ok and txt): return
            if w<5 or h<5:
                x,y=self.start.x(),self.start.y()
                h=unit*14; w=max(h,len(txt)*h*.66)
            size=max(4,h/(1.28*len(txt.splitlines())))
            part=Part('text',x,y,w,h,'183451',text=txt,font=font_for(txt),size=size)
        elif tool in LINES:
            if (end-self.start).manhattanLength()<5: return
            part=Part(tool,self.start.x(),self.start.y(),end.x()-self.start.x(),end.y()-self.start.y(),
                      stroke='455D77',thick=unit*1.35)
        else:
            if w<4 or h<4: return
            part=Part(tool,x,y,w,h,'E1F4F0','147B71',unit)
        self.before.emit()
        if tool in ('label','extract'):
            # Remove only small, enclosed fragments. Never discard a larger underlying node.
            self.page.items[:]=[a for a in self.page.items if not r.adjusted(-2,-2,2,2).contains(QRectF(*a.bounds()).normalized())
                                  and not (a.kind=='text' and r.contains(QRectF(*a.bounds()).center()))]
            # Clear the old pixels in intersecting bitmap layers. Undo retains the old bytes.
            for obj in self.page.items:
                if obj.kind!='image' or not obj.data or obj.angle: continue
                hit=r.intersected(QRectF(*obj.bounds()))
                if hit.isEmpty(): continue
                layer=Image.open(io.BytesIO(obj.data)).convert('RGBA')
                sx,sy=layer.width/obj.w,layer.height/obj.h
                zone=(math.floor((hit.left()-obj.x)*sx),math.floor((hit.top()-obj.y)*sy),
                      math.ceil((hit.right()-obj.x)*sx),math.ceil((hit.bottom()-obj.y)*sy))
                layer.paste((0,0,0,0),zone)
                obj.data=png(layer)
        if tool not in ('text','label','extract') and tool not in LINES:
            idx=next((i for i,p in enumerate(self.page.items) if p.kind=='text'),len(self.page.items))
            self.page.items.insert(idx,part)
        else:
            idx=len(self.page.items); self.page.items.append(part)
        self.sel=idx; self.changed.emit()

    def mouseDoubleClickEvent(self,e):
        if self.tool or self.orig or self.sel<0: return
        part=self.page.items[self.sel]
        if part.kind!='text': return
        self.drag=''
        txt,ok=QInputDialog.getMultiLineText(self,'编辑文字','修改当前文本框',part.text)
        if ok and txt and txt!=part.text:
            self.before.emit(); part.text=txt; part.score=1
            self.changed.emit()
