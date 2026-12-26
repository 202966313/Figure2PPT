"""Import queue and local bitmap enhancement tools."""
import io
import re
from pathlib import Path
from PIL import Image
from PyQt5.QtCore import Qt, QThread
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QListWidget, QListWidgetItem, QSlider,
    QFileDialog, QCheckBox, QMessageBox, QAbstractItemView, QSizePolicy)
from reader import EXT
from look import action, btn, combo, box, label
from enhance import check_size, improve, RATIOS
from model import atomic

FORMATS={p[1:] for p in EXT.split()}
BITMAPS=' '.join(p for p in EXT.split() if p not in ('*.svg','*.pdf'))
MODES=['自动识别','按位图识别','仅提取轮廓','精细识别']


def natural_key(path):
    return tuple((1,int(p)) if p.isdecimal() else (0,p.casefold())
                 for p in re.split(r'(\d+)',str(path)))


def collect_files(paths, recursive=False, existing=()):
    found = {}
    seen = {Path(p).resolve() for p in existing}
    for source in map(Path, paths):
        if source.is_dir():
            group = source.rglob('*') if recursive else source.iterdir()
        else:
            group = [source]
        for f in group:
            if f.suffix.lower() in FORMATS and f.is_file():
                key = f.resolve()
                if key not in seen:
                    found[key] = str(f.absolute())
    return sorted(found.values(), key=natural_key)


class Batch(QDialog):
    def __init__(self, parent, files=()):
        super().__init__(parent)
        self.setWindowTitle('图析  ·  批量导入')
        self.resize(760,550)
        self.folder=parent.folder
        self.setAcceptDrops(True)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(13)
        bar,h=box(True)
        h.addWidget(label('批量导入','title'))
        h.addStretch()
        self.count=label('','badge')
        h.addWidget(self.count)
        layout.addWidget(bar)
        layout.addWidget(label('拖入图片、PDF 或文件夹。按文件名中的数字排序，可拖动行调整顺序。','muted'))
        tools,h=box(True)
        h.addWidget(action('选择文件','add',self.pick_files,'soft'))
        h.addWidget(action('添加文件夹','folder',self.pick_directory))
        self.recursive=QCheckBox('包含子文件夹')
        self.recursive.setToolTip('请在添加文件夹之前勾选')
        h.addWidget(self.recursive)
        h.addStretch()
        h.addWidget(btn('移除所选',self.remove,'tiny'))
        h.addWidget(btn('清空列表',self.clear,'tiny'))
        layout.addWidget(tools)
        self.queue=QListWidget()
        self.queue.setObjectName('queue')
        self.queue.setDragDropMode(QAbstractItemView.InternalMove)
        self.queue.setDefaultDropAction(Qt.MoveAction)
        self.queue.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.queue.setAlternatingRowColors(True)
        self.queue.setTextElideMode(Qt.ElideMiddle)
        layout.addWidget(self.queue,1)
        opts,h=box(True)
        h.addWidget(label('识别方式'))
        self.method=combo(MODES)
        self.method.setCurrentIndex(parent.method.currentIndex())
        h.addWidget(self.method)
        h.addSpacing(15)
        h.addWidget(label('图片处理'))
        self.hd=combo(['保留原像素','高清化 2×','高清化 4×'])
        h.addWidget(self.hd)
        h.addStretch()
        layout.addWidget(opts)
        layout.addWidget(label('高清化只增强拆出的图片。文字、图形和原图对照保持不变，超出尺寸限制的图片按原样保留。','caption'))
        footer,h=box(True)
        h.addWidget(action('返回','back',self.reject,'plain'))
        h.addStretch()
        h.addWidget(label('追加到当前工程' if parent.pages else '每张图一页，多页文档逐页导入','muted'))
        self.start=btn('开始导入',self.accept,'accent')
        h.addWidget(self.start)
        layout.addWidget(footer)
        self.add(files)

    def paths(self):
        return [self.queue.item(i).data(Qt.UserRole) for i in range(self.queue.count())]

    def update_count(self):
        n=self.queue.count()
        self.count.setText(f'{n} 个文件')
        self.start.setEnabled(n>0)

    def add(self, paths):
        try:
            files=collect_files(paths,self.recursive.isChecked(),self.paths())
        except OSError as exc:
            QMessageBox.warning(self,'无法读取文件夹',str(exc))
            return
        for path in files:
            p=Path(path)
            item=QListWidgetItem(f'{p.name}      ·      {p.parent.name}')
            item.setToolTip(path)
            item.setData(Qt.UserRole,path)
            self.queue.addItem(item)
        self.update_count()
        if paths and not files:
            self.count.setText('没有新的可用文件  ·  '+self.count.text())

    def pick_files(self):
        files,_=QFileDialog.getOpenFileNames(self,'添加文件',self.folder,'图片和 PDF ('+EXT+')')
        if files:
            self.folder=str(Path(files[0]).parent)
            self.add(files)

    def pick_directory(self):
        folder=QFileDialog.getExistingDirectory(self,'添加文件夹',self.folder)
        if folder:
            self.folder=folder
            self.add([folder])

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self,e):
        self.add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()

    def remove(self):
        for row in sorted((self.queue.row(i) for i in self.queue.selectedItems()),reverse=True):
            self.queue.takeItem(row)
        self.update_count()

    def clear(self):
        self.queue.clear()
        self.update_count()


class Processor(QThread):
    def __init__(self,data,ratio,strength):
        super().__init__()
        self.args=(data,ratio,strength)
        self.result=None
        self.error=None

    def run(self):
        try:
            self.result=improve(*self.args)
        except Exception as exc:
            self.error=str(exc) or '处理失败，请尝试更小尺寸。'


class Enhance(QDialog):
    """Coalesce quick setting changes. Never commit stale or unfinished results."""
    def __init__(self,parent,data,name,selected=False,source_path=None):
        super().__init__(parent)
        self.setWindowTitle('图析  ·  图片高清化')
        self.resize(820,540)
        self.data=data
        self.name=name
        self.source_path=source_path
        with Image.open(io.BytesIO(data)) as im: self.size_in=im.size
        check_size(self.size_in,1)
        self.job=None
        self.result=None
        self.selected=selected
        self.cx=self.cy=.5
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20); layout.setSpacing(14)
        bar,h=box(True)
        h.addWidget(label('图片高清化','title'))
        h.addWidget(label('选中图片' if selected else '原始图片','badge'))
        h.addStretch()
        self.detail=QCheckBox('局部对比')
        self.detail.toggled.connect(self.preview)
        h.addWidget(self.detail)
        layout.addWidget(bar)
        views,h=box(True,16)
        self.panes=[]
        for side in ['原图','增强后']:
            view,v=box(False,7)
            info=label(side,'section')
            pane=label('','view')
            pane.setAlignment(Qt.AlignCenter)
            pane.setMinimumSize(260,190)
            pane.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
            pane.setCursor(Qt.CrossCursor)
            pane.setToolTip('全图模式下单击任意位置，查看对应区域的放大对比。')
            pane.mousePressEvent=lambda e,w=pane:self.focus_at(e,w)
            v.addWidget(info);v.addWidget(pane,1)
            h.addWidget(view,1)
            self.panes.append((info,pane))
        layout.addWidget(views,1)
        controls,h=box(True,12)
        h.addWidget(label('放大倍率'))
        self.scale=combo(['2×  放大','4×  放大','1×  仅锐化'])
        h.addWidget(self.scale)
        h.addSpacing(14)
        h.addWidget(label('锐化强度'))
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(0,120);self.slider.setValue(65)
        self.slider.setTracking(False)
        h.addWidget(self.slider,1)
        self.amount=label('65','good');self.amount.setMinimumWidth(30)
        h.addWidget(self.amount)
        layout.addWidget(controls)
        self.note=label('','muted')
        layout.addWidget(self.note)
        layout.addWidget(label('本机使用 Lanczos 插值和锐化，无法还原缺失的真实细节。另存 PNG 不会修改当前工程。','caption'))
        footer,h=box(True)
        self.exit=action('返回','back',self.reject,'plain')
        h.addWidget(self.exit)
        h.addStretch()
        self.download=action('另存 PNG','export',self.save)
        h.addWidget(self.download)
        self.use=btn('应用到选中图片' if selected else '作为新页识别',self.accept,'accent')
        h.addWidget(self.use)
        layout.addWidget(footer)
        self.scale.currentIndexChanged.connect(self.start)
        self.slider.valueChanged.connect(self.start)
        self.slider.sliderMoved.connect(lambda v:self.amount.setText(str(v)))
        self.start()

    def accept(self):
        if self.result and not self.job:
            super().accept()

    def params(self):
        return RATIOS[self.scale.currentIndex()],self.slider.value()

    def start(self):
        self.amount.setText(str(self.slider.value()))
        self.result=None
        self.use.setEnabled(False)
        self.download.setEnabled(False)
        self.note.setText('正在本机处理，请稍候…')
        self.preview()
        if self.job: return
        self.job=Processor(self.data,*self.params())
        self.job.finished.connect(self.ready)
        self.job.start()

    def ready(self):
        job=self.job
        self.job=None
        job.deleteLater()
        if job.args[1:]!=self.params():
            self.start()
            return
        self.result=job.result
        self.note.setText(job.error or '单击全图中的文字或小图，查看该处的放大对比。')
        self.use.setEnabled(bool(self.result))
        self.download.setEnabled(bool(self.result))
        self.preview()

    def focus_at(self,e,pane):
        if self.detail.isChecked():
            self.detail.setChecked(False)
            return
        pix=pane.pixmap()
        if not pix or pix.isNull():return
        self.cx=min(1,max(0,.5+(e.x()-pane.width()/2)/pix.width()))
        self.cy=min(1,max(0,.5+(e.y()-pane.height()/2)/pix.height()))
        self.detail.setChecked(True)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'scale'): self.preview()

    def preview(self):
        for index,(info,pane) in enumerate(self.panes):
            data=self.result if index else self.data
            if not data:
                pane.clear();pane.setText('等待增强结果')
                info.setText('增强后')
                continue
            pix=QPixmap()
            pix.loadFromData(data)
            title='增强后' if index else '原图'
            info.setText(f'{title}    {pix.width()} × {pix.height()} px')
            if self.detail.isChecked():
                factor=self.params()[0] if index else 1
                w=min(self.size_in[0],max(1,(pane.width()-24)//4))*factor
                h=min(self.size_in[1],max(1,(pane.height()-24)//4))*factor
                x=max(0,min(pix.width()-w,int(self.cx*pix.width()-w/2)))
                y=max(0,min(pix.height()-h,int(self.cy*pix.height()-h/2)))
                pix=pix.copy(x,y,w,h)
            quality=Qt.SmoothTransformation
            pane.setPixmap(pix.scaled(pane.width()-24,pane.height()-24,Qt.KeepAspectRatio,quality))

    def save(self):
        if not self.result:return
        safe=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',self.name)[:90]
        path,_=QFileDialog.getSaveFileName(self,'另存 PNG',str(Path(self.parent().folder)/(safe+'_高清.png')),'PNG (*.png)')
        if not path:return
        if not path.lower().endswith('.png'): path+='.png'
        try:
            if self.source_path and Path(path).resolve()==Path(self.source_path).resolve():
                raise ValueError('请选择新文件名，避免覆盖原图。')
            with atomic(path) as dest: Path(dest).write_bytes(self.result)
            self.note.setText('已另存为 '+Path(path).name)
        except Exception as exc: QMessageBox.warning(self,'保存失败',str(exc))

    def reject(self):
        if self.job:
            self.job.finished.disconnect(self.ready)
            self.job.wait()
            self.job.deleteLater()
            self.job=None
        super().reject()
