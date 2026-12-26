"""Figure2PPT desktop workbench."""
import io,os,sys,traceback,copy
from pathlib import Path
from PyQt5.QtCore import Qt,QThread,pyqtSignal,QSize,QTimer,QBuffer,QIODevice,QUrl
from PyQt5.QtGui import QPixmap,QIcon,QDesktopServices,QColor,QKeySequence
from PyQt5.QtWidgets import (QApplication,QMainWindow,QMessageBox,QFileDialog,QInputDialog,
    QStackedWidget,QListWidget,QListWidgetItem,QShortcut,QPlainTextEdit,QColorDialog,
    QMenu,QScrollArea,QCheckBox,QGridLayout,QProgressBar,QSizePolicy)
from PIL import Image,ImageOps
from model import TYPES,LINES,SHAPES,Part,Page,png
from photos import grid_split
from reader import load,EXT
from raster import raster,trace_colors
from project import load_project,save_project
from writer import export
from canvas import Canvas
from look import ROOT,THEME,box,label,btn,num,combo,action
from home import build_home
from dialogs import Enhance,Batch,MODES,BITMAPS
from enhance import read_bitmap,improve,improve_page
from model import atomic

class Worker(QThread):
    page=pyqtSignal(object)
    note=pyqtSignal(str)
    problem=pyqtSignal(str)
    progress=pyqtSignal(int)
    def __init__(self,files,opts,scale=1):
        super().__init__()
        self.files=files; self.opts=opts; self.scale=scale
        self.enhanced=self.skipped=0
        self.cancelled=False
    def run(self):
        for index,f in enumerate(self.files,1):
            if self.isInterruptionRequested(): break
            name=f[1] if isinstance(f,tuple) else Path(f).name
            def step(info):
                self.note.emit(f'{index} / {len(self.files)}    {name[:35]}   ·   {info}')
            try:
                step('正在读取')
                if isinstance(f,tuple):
                    pages=[raster(Image.open(io.BytesIO(f[0])),f[1],step,self.opts!=2,self.opts==3)]
                elif Path(f).suffix.lower()=='.figppt':
                    pages=load_project(f)
                else:
                    pages=load(f,step,self.opts!=0,self.opts!=2,self.opts==3)
                for p in pages:
                    if self.scale>1:
                        step('正在增强图片')
                        count,skipped=improve_page(p,self.scale,self.isInterruptionRequested)
                        if self.isInterruptionRequested():break
                        self.enhanced+=count
                        self.skipped+=skipped
                    self.page.emit(p)
                    if self.isInterruptionRequested(): break
            except Exception as err:
                self.problem.emit(f'{name}   {str(err) or type(err).__name__}')
            self.progress.emit(index)

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('图析   ·   Figure2PPT 1.2')
        self.setWindowIcon(QIcon(str(ROOT/'icon.svg')))
        self.setAcceptDrops(True)
        self.pages=[]; self.history={}; self.future={}
        self.job=None; self.errors=[]; self.dirty=False
        self.folder=str(Path.home()/'Documents')
        self.loading=False
        self.resize(1340,830)
        self.setMinimumSize(980,635)
        avail=QApplication.primaryScreen().availableGeometry()
        self.resize(min(avail.width()-25,1340),min(avail.height()-48,830))
        self.wrap,main=box(space=0,name='body')
        self.setCentralWidget(self.wrap)
        top,l=box(True,8,(18,12,18,12),'nav')
        main.addWidget(top)
        self.backbtn=action('返回首页','back',self.go_home,'back','Alt + ←   保留当前编辑内容')
        l.addWidget(self.backbtn)
        logo=label('')
        logo.setPixmap(QIcon(str(ROOT/'icon.svg')).pixmap(36,36))
        l.addWidget(logo); l.addWidget(label('图析','brand'))
        self.brand=label('Figure2PPT    1.2','sub')
        l.addWidget(self.brand); l.addStretch()
        self.method=combo(MODES)
        self.method.setToolTip('自动模式会保护小图。精细识别适合浅底、多分区、文字密集的截图。下次导入生效。')
        l.addWidget(self.method)
        self.openbtn=action('导入','add',self.open,'plain','Ctrl+O  支持多选')
        l.addWidget(self.openbtn)
        self.batchbtn=action('批量导入','batch',self.batch,'plain','Ctrl+Shift+O')
        l.addWidget(self.batchbtn)
        self.hdbtn=action('图片高清化','hd',self.hd,'plain','增强选中图片，未选图片时使用当前页原图')
        l.addWidget(self.hdbtn)
        self.savebtn=action('保存工程','save',self.save,'','Ctrl+S')
        l.addWidget(self.savebtn)
        self.exportbtn=action('导出 PPTX','export',self.output,'accent','Ctrl+E')
        l.addWidget(self.exportbtn)
        l.addWidget(btn('帮助',self.help,'plain'))
        self.stack=QStackedWidget()
        main.addWidget(self.stack,1)
        build_home(self)
        self.editor()
        bar,status=box(True,12,(18,7,18,7),'status')
        self.msg=label('在本机处理图片，无需联网','sub')
        self.msg.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.stats=label('','good')
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0,0); self.progress.setFixedSize(100,5)
        self.cancel=btn('停止后续导入',self.stop,'tiny')
        status.addWidget(self.msg,1); status.addWidget(self.progress);status.addWidget(self.cancel);status.addWidget(self.stats)
        main.addWidget(bar)
        self.stack.currentChanged.connect(self.navigation)
        self.navigation()
        self.busy(False)
        for shortcut,fn in [('Ctrl+O',self.open),('Ctrl+E',self.output),('Ctrl+S',self.save),
                            ('Ctrl+Z',self.undo),('Ctrl+Y',lambda:self.undo(True)),
                            ('Ctrl+D',self.duplicate),('Ctrl+V',self.paste),('Ctrl+0',self.canvas.fit),
                            ('Ctrl+Shift+O',self.batch),('Alt+Left',self.go_home),
                            ('Escape',self.complete)]:
            QShortcut(QKeySequence(shortcut),self,activated=fn)

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'home_area'):
            self.home_area.setFixedWidth(max(880,min(1030,self.width()-96)))
            self.brand.setVisible(self.width()>=1120 or not self.stack.currentIndex())

    def navigation(self):
        editing=self.stack.currentIndex()==1
        for b in (self.backbtn,self.openbtn,self.batchbtn,self.hdbtn,self.savebtn,self.exportbtn):
            b.setVisible(editing)
        self.brand.setVisible(self.width()>=1120 or not editing)
        self.resume.setVisible(bool(self.pages))
        self.resetbtn.setVisible(bool(self.pages))
        self.startbtn.setText(' 继续添加图片或 PDF' if self.pages else ' 导入图片或 PDF')
        if not editing:
            self.resume.setText(f' 继续编辑   ·   {len(self.pages)} 页')
            self.msg.setText('已保留当前工程，继续导入会追加页面。' if self.pages else '在本机处理图片，无需联网')
            self.stats.setText('当前工程仅保存在内存中，请及时保存' if self.dirty else '')
        else:
            self.status()

    def go_home(self):
        if self.job or not self.stack.currentIndex():return
        self.complete()
        self.stack.setCurrentIndex(0)

    def continue_edit(self):
        if not self.job and self.pages:
            self.stack.setCurrentIndex(1)
            self.canvas.setFocus()

    def reset_project(self):
        if self.job or not self.pages: return False
        if self.dirty:
            choice=QMessageBox.question(self,'新建工程','是否先保存当前工程？放弃将清空当前编辑内容。',
                QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
            if choice==QMessageBox.Cancel or (choice==QMessageBox.Save and not self.save()):return False
        self.history.clear();self.future.clear();self.pages.clear()
        self.dirty=False
        self.rebuild(-1);self.navigation()
        return True

    def sample(self):
        self.import_files([ROOT/'demo.svg'],mode=0)

    def open_project(self):
        path,_=QFileDialog.getOpenFileName(self,'打开工程并追加页面' if self.pages else '打开工程',
            self.folder,'图析工程 (*.figppt)')
        if path:
            self.folder=str(Path(path).parent)
            self.import_files([path])

    def batch(self,files=()):
        if self.job:return
        dlg=Batch(self,files)
        if dlg.exec_() and dlg.paths():
            self.folder=dlg.folder
            self.method.setCurrentIndex(dlg.method.currentIndex())
            self.import_files(dlg.paths(),scale=(1,2,4)[dlg.hd.currentIndex()])
        dlg.deleteLater()

    def hd(self):
        if self.job:return
        part=self.chosen if self.stack.currentIndex() else None
        selected=part is not None and part.kind=='image'
        path=None
        try:
            if self.stack.currentIndex():
                data=part.data if selected else self.pg.source
                name=self.pg.name+(' · 局部' if selected else '')
            else:
                path,_=QFileDialog.getOpenFileName(self,'选择要高清化的图片',self.folder,'图片 ('+BITMAPS+')')
                if not path:return
                self.folder=str(Path(path).parent)
                data=read_bitmap(path)
                name=Path(path).stem
            dlg=Enhance(self,data,name,selected,path)
            if dlg.exec_() and dlg.result:
                if selected:
                    self.apply_hd(dlg.result)
                else:
                    self.import_files([(dlg.result,name+' · 高清')])
            dlg.deleteLater()
        except Exception as err:self.warn(err)

    def apply_hd(self,data):
        if not self.chosen or self.chosen.kind!='image':return
        self.backup()
        self.chosen.data=data
        self.changed()
        self.msg.setText('图片已增强，位置和尺寸未变。Ctrl + Z 可撤销。')

    def editor(self):
        self.ed,layout=box(True,1,name='body')
        self.stack.addWidget(self.ed)
        left,l=box(False,10,(12,17,12,15),'panel')
        left.setFixedWidth(173)
        layout.addWidget(left)
        self.pcount=label('页面','section'); l.addWidget(self.pcount)
        self.thumbs=QListWidget()
        self.thumbs.setObjectName('pages')
        self.thumbs.setIconSize(QSize(118,78))
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setResizeMode(QListWidget.Adjust)
        self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.thumbs.currentRowChanged.connect(self.showpage)
        l.addWidget(self.thumbs,1)
        actions,h=box(True,4)
        for name,fn in [('↑',lambda:self.shift(-1)),('↓',lambda:self.shift(1)),('移除',self.remove_page)]:
            h.addWidget(btn(name,fn,'tiny'))
        l.addWidget(actions)
        l.addWidget(label('导出页面比例','sub'))
        self.ratio=combo(['跟随首图','宽屏  16:9']);l.addWidget(self.ratio)
        center,c=box(space=0)
        layout.addWidget(center,1)
        tool,h=box(True,5,(10,10,10,10),'panel')
        self.original=btn('对照原图',self.compare,'tiny')
        self.original.setCheckable(True)
        h.addWidget(self.original)
        add=btn('＋ 添加',None,'tiny')
        menu=QMenu(add)
        for k in ('text','rect','round','ellipse','diamond','line','arrow','both'):
            menu.addAction(TYPES[k],lambda _=False,key=k:self.choose_tool(key))
        menu.addSeparator()
        menu.addAction('从原图拆出局部图片',lambda:self.choose_tool('extract'))
        menu.addAction('重新识别原图为新页',self.again)
        add.setMenu(menu)
        h.addWidget(add)
        h.addWidget(btn('保留小图',lambda:self.choose_tool('extract'),'tiny','在原图框选照片、公式或三维模块，原样放回画布'))
        h.addWidget(btn('框选改字',lambda:self.choose_tool('label'),'tiny','在原图上拖框，替换框内的文字和碎片'))
        h.addWidget(btn('裁图',lambda:self.choose_tool('crop'),'tiny','从原图框选局部，新建识别页'))
        h.addStretch()
        h.addWidget(btn('撤销',self.undo,'tiny','Ctrl+Z'))
        h.addWidget(btn('重做',lambda:self.undo(True),'tiny','Ctrl+Y'))
        c.addWidget(tool)
        self.canvas=Canvas()
        c.addWidget(self.canvas,1)
        self.canvas.picked.connect(self.select)
        self.canvas.before.connect(self.backup)
        self.canvas.changed.connect(self.changed)
        self.canvas.completed.connect(self.complete)
        self.canvas.cropped.connect(self.crop)
        foot,h=box(True,5,(10,6,10,8),'panel')
        self.info=label('','sub')
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        h.addWidget(self.info,1)
        self.zoom=label('100%')
        self.canvas.zoomed.connect(self.zoom.setText)
        h.addWidget(btn('−',lambda:self.canvas.zoom_by(.8),'plain'))
        h.addWidget(self.zoom)
        h.addWidget(btn('＋',lambda:self.canvas.zoom_by(1.25),'plain'))
        h.addWidget(btn('适应',self.canvas.fit,'tiny','Ctrl+0'))
        c.addWidget(foot)
        side,s=box(space=10,pad=(13,15,13,12),name='panel')
        side.setFixedWidth(255)
        layout.addWidget(side)
        head,h=box(True)
        self.count=label('对象','section')
        h.addWidget(self.count); h.addStretch()
        self.filter=combo(['全部','文字','图形','图片','待核对文字','原图切片'])
        self.filter.currentIndexChanged.connect(self.refresh_list)
        h.addWidget(self.filter)
        s.addWidget(head)
        self.layers=QListWidget()
        self.layers.setMinimumHeight(95)
        self.layers.itemSelectionChanged.connect(self.from_list)
        self.layers.itemDoubleClicked.connect(lambda _:self.focus_text())
        self.layers.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        s.addWidget(self.layers,1)
        self.hint=label('点选对象调整属性，双击文字即可修改。','sub')
        self.hint.setWordWrap(True)
        s.addWidget(self.hint)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setMaximumHeight(382)
        self.scroll.setMinimumHeight(225)
        s.addWidget(self.scroll,2)
        prop,v=box(space=7,pad=(1,0,7,0),name='panel')
        self.scroll.setWidget(prop)
        self.title=label('','section');v.addWidget(self.title)
        self.edit=QPlainTextEdit()
        self.edit.setFixedHeight(57)
        self.edit.textChanged.connect(self.write_text)
        v.addWidget(self.edit)
        self.textrow,tr=box(True,5)
        self.font=combo(['Microsoft YaHei','Arial','Arial Narrow','Times New Roman','Cambria','Calibri','Consolas','SimSun','SimHei','KaiTi','Symbol'])
        self.font.setStyleSheet('QComboBox {font-size:12px;padding:5px 9px 5px 4px;}')
        self.font.setMinimumWidth(80);self.font.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.font.currentTextChanged.connect(lambda val:self.setprop('font',val))
        tr.addWidget(self.font,1)
        self.fontsize=num(1,5000); self.fontsize.setMaximumWidth(53)
        self.fontsize.setToolTip('字号，单位为原图像素')
        self.fontsize.valueChanged.connect(lambda val:self.setprop('size',val));tr.addWidget(self.fontsize)
        self.bold=btn('B',lambda:self.setprop('bold',self.bold.isChecked()),'tiny','加粗')
        self.bold.setCheckable(True);tr.addWidget(self.bold)
        v.addWidget(self.textrow)
        self.typebox=combo([]);self.typebox.activated.connect(self.change_kind);v.addWidget(self.typebox)
        self.colors,row=box(True,5)
        self.fill=btn('填充',lambda:self.color('fill'),'tiny')
        self.stroke=btn('线色',lambda:self.color('stroke'),'tiny')
        self.none=btn('无填充',lambda:self.setprop('fill',''),'tiny')
        for b in [self.fill,self.stroke,self.none]: row.addWidget(b)
        v.addWidget(self.colors)
        self.lines,row=box(True,6)
        self.widthfield=num(0,1000); self.widthfield.setMaximumWidth(60)
        self.widthfield.valueChanged.connect(lambda val:self.setprop('thick',val))
        self.dash=QCheckBox('虚线')
        self.dash.clicked.connect(lambda val:self.setprop('dashed',val))
        row.addWidget(label('线宽','sub'));row.addWidget(self.widthfield);row.addWidget(self.dash);row.addStretch()
        v.addWidget(self.lines)
        grid=QGridLayout()
        self.fields=[]
        for i,(field,name) in enumerate(zip('xywh',['X','Y','宽','高'])):
            control=num(-50000)
            control.valueChanged.connect(lambda val,k=field:self.setprop(k,val))
            self.fields.append(control)
            grid.addWidget(label(name,'sub'),i//2,(i%2)*2);grid.addWidget(control,i//2,(i%2)*2+1)
        v.addLayout(grid)
        self.images,vpic=box(False,5)
        self.pixinfo=label('','good')
        vpic.addWidget(self.pixinfo)
        vpic.addWidget(action('图片高清化','hd',self.hd,'back'))
        row,h=box(True,5)
        h.addWidget(btn('替换图片',self.replace_photo,'tiny','等比例放入当前位置'))
        h.addWidget(btn('等分切图',self.split_photo,'tiny','将多帧拼图切成可独立移动的多张原图'))
        vpic.addWidget(row)
        row,h=box(True,5)
        h.addWidget(btn('分色转形状',self.vectorize,'tiny','色块近似会损失细节，不适用于照片'))
        h.addWidget(btn('识别为新页',self.image_page,'tiny'))
        vpic.addWidget(row)
        v.addWidget(self.images)
        actions,h=box(True,5)
        for text,fn in [('置顶',lambda:self.order(True)),('置底',lambda:self.order(False)),
                        ('复制',self.duplicate),('删除',self.delete)]:
            h.addWidget(btn(text,fn,'tiny'))
        v.addWidget(actions)
        v.addStretch()

    @property
    def pg(self): return self.canvas.page
    @property
    def chosen(self):
        if self.pg and 0<=self.canvas.sel<len(self.pg.items): return self.pg.items[self.canvas.sel]

    def warn(self,text): QMessageBox.warning(self,'图析',str(text))
    def help(self):
        QMessageBox.information(self,'图析  ·  使用帮助',
          '1   导入图片、PDF 或已保存的 .figppt 工程。多张图片各占一页，可用左下角按钮调整顺序。\n\n'
          '2   滚轮缩放，按住鼠标右键平移。点选对象拖动，右下圆点调整尺寸。双击文字直接校对。框选改字会替换框内的小对象。Esc 退出当前工具。\n\n'
          '3   照片和热图会尽量以原始像素保留。如遇漏识别，点“保留小图”框选原图中的照片、复杂图标或公式。可用“等分切图”拆出连续视频帧。\n\n'
          '4   Ctrl+S 保存工程，Ctrl+E 导出 PPTX。局部图片只能整体替换，转曲文字和数学公式可能需要手动改字。待核对仅标出较低置信度的 OCR 结果。\n\n'
          '5   Alt + ← 返回首页，点“继续编辑”回到原页。批量导入支持文件夹和拖动排序。选中小图后可单独高清化，未选中图片时使用本页原图。\n\n'
          '完全离线  ·  Figure2PPT   1.2')
    def busy(self,active):
        self.progress.setVisible(active)
        self.cancel.setVisible(active)
        self.ed.setEnabled(not active)
        self.stack.widget(0).setEnabled(not active)
        for b in (self.openbtn,self.backbtn,self.batchbtn,self.hdbtn):
            b.setEnabled(not active)
        self.method.setEnabled(not active)
        self.exportbtn.setEnabled(bool(self.pages) and not active)
        self.savebtn.setEnabled(bool(self.pages) and not active)
    def stop(self):
        if self.job:
            self.job.cancelled=True
            self.job.requestInterruption()
            self.msg.setText('处理完当前页后停止')
    def open(self):
        if self.job: return
        files,_=QFileDialog.getOpenFileNames(self,'导入图片、PDF 或工程',self.folder,
                 '支持的文件 ('+EXT+' *.figppt);;图析工程 (*.figppt);;所有文件 (*)')
        if files:
            self.folder=str(Path(files[0]).parent)
            self.incoming(files)
    def incoming(self,files):
        if not files or self.job:return
        if any(Path(f).is_dir() for f in files) or len(files)>1:
            if any(Path(f).suffix.lower()=='.figppt' for f in files):
                if any(Path(f).is_dir() for f in files):
                    self.warn('请将工程文件和文件夹分开导入。')
                else:self.import_files(files)
            else:self.batch(files)
        else:self.import_files(files)
    def import_files(self,files,scale=1,mode=None):
        if self.job or not files: return
        self.busy(True)
        self.errors=[]
        self.start_count=len(self.pages)
        self.progress.setRange(0,len(files) if len(files)>1 else 0)
        self.progress.setValue(0)
        self.job=Worker(files,self.method.currentIndex() if mode is None else mode,scale)
        self.job.progress.connect(self.progress.setValue)
        self.job.note.connect(self.msg.setText)
        self.job.page.connect(self.append)
        self.job.problem.connect(self.on_error)
        self.job.finished.connect(self.done)
        self.job.start()
    def on_error(self,error):
        self.errors.append(error)
    def append(self,pg):
        self.pages.append(pg)
        if not self.job:self.busy(False)
        self.dirty=True
        self.stack.setCurrentIndex(1)
        self.add_thumb(pg,len(self.pages))
        self.pcount.setText(f'页面   {len(self.pages)}')
        if len(self.pages)==getattr(self,'start_count',0)+1 or not self.job:
            self.thumbs.setCurrentRow(len(self.pages)-1)
    def done(self):
        job=self.job
        job.deleteLater()
        self.job=None; self.busy(False)
        n=len(self.pages)-self.start_count
        if n:self.thumbs.setCurrentRow(len(self.pages)-1)
        self.navigation()
        report=f'已追加 {n} 页，共 {len(self.pages)} 页'
        if job.scale>1:
            report+=f'    ·    增强 {job.enhanced} 张图片，跳过 {job.skipped} 张'
        if job.cancelled:report='已停止    ·    '+report
        self.msg.setText(report)
        if self.errors: self.warn('部分文件未能导入\n\n'+'\n'.join(self.errors[:10]))
    def paste(self):
        if self.job: return
        if self.edit.hasFocus(): self.edit.paste();return
        clip=QApplication.clipboard()
        if clip.mimeData() and clip.mimeData().hasUrls():
            self.incoming([u.toLocalFile() for u in clip.mimeData().urls() if u.isLocalFile()])
        elif not clip.image().isNull():
            buf=QBuffer();buf.open(QIODevice.WriteOnly);clip.image().save(buf,'PNG')
            self.import_files([(bytes(buf.data()),'剪贴板')])
        else: self.msg.setText('剪贴板中没有图片')
    def dragEnterEvent(self,e):
        if not self.job and e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self,e):
        self.incoming([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()
    def crop(self,r):
        if self.job: return
        im=Image.open(io.BytesIO(self.pg.source)).crop((r.x(),r.y(),r.x()+r.width(),r.y()+r.height()))
        out=io.BytesIO();im.save(out,'PNG')
        self.import_files([(out.getvalue(),self.pg.name+' · 裁图')])
    def image_page(self):
        if self.chosen and self.chosen.data: self.import_files([(self.chosen.data,self.pg.name+' · 局部')])
    def again(self):
        if self.pg: self.import_files([(self.pg.source,self.pg.name+' · 重识别')])
    def add_thumb(self,pg,num):
        img=QPixmap();img.loadFromData(pg.source)
        name=pg.name[:9]+('…' if len(pg.name)>9 else '')
        item=QListWidgetItem(QIcon(img.scaled(115,74,Qt.KeepAspectRatio,Qt.SmoothTransformation)),f'{num}   {name}')
        item.setToolTip(pg.name+'  ·  原图')
        item.setSizeHint(QSize(124,112))
        self.thumbs.addItem(item)
    def rebuild(self,i):
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for num,pg in enumerate(self.pages,1):
            self.add_thumb(pg,num)
        self.pcount.setText(f'页面   {len(self.pages)}')
        self.thumbs.blockSignals(False)
        if self.pages: self.thumbs.setCurrentRow(i)
        else:
            self.canvas.page=None; self.canvas.sel=-1;self.stack.setCurrentIndex(0)
            self.busy(False);self.stats.clear()
    def showpage(self,i):
        if not (0<=i<len(self.pages)): return
        self.canvas.page=self.pages[i]; self.canvas.sel=-1
        self.canvas.fit(); self.complete()
        self.filter.setCurrentIndex(0)
        self.refresh(); self.status()
    def shift(self,delta):
        i=self.thumbs.currentRow(); j=i+delta
        if 0<=j<len(self.pages):
            self.pages[i],self.pages[j]=self.pages[j],self.pages[i]
            self.rebuild(j); self.dirty=True
    def remove_page(self):
        i=self.thumbs.currentRow()
        if i<0: return
        if QMessageBox.question(self,'移除页面','移除当前页及其编辑内容？原文件会保留。')!=QMessageBox.Yes:return
        key=id(self.pages.pop(i))
        self.history.pop(key,None);self.future.pop(key,None)
        self.rebuild(min(i,len(self.pages)-1))
        self.dirty=bool(self.pages)
        self.status()
    def status(self):
        if not self.pg:
            self.msg.setText('在本机处理图片，无需联网')
            self.stats.clear()
            return
        p=self.pg
        self.info.setText(f'{p.info}    {p.width} × {p.height}')
        if not self.job:
            self.msg.setText('滚轮缩放   ·   右键拖动画布   ·   双击改字   ·   拖动圆点缩放对象')
        self.stats.setText(p.summary())
        self.count.setText(f'对象   {len(p.items)}')
    def compare(self):
        self.canvas.orig=self.original.isChecked()
        self.canvas.set_tool('')
        self.canvas.update()
        self.status()
        if self.canvas.orig: self.msg.setText('正在查看原图，再次点击“对照原图”返回编辑。')
    def choose_tool(self,k):
        if not self.pg: return
        self.original.setChecked(False);self.canvas.orig=False
        self.canvas.set_tool(k)
        self.canvas.setFocus()
        msg={'crop':'框选原图局部，识别为新页','label':'框选要替换的文字，输入正确内容',
             'extract':'框选原图区域，原样保留为独立图片。框内旧对象会被替换，可撤销'}
        self.msg.setText(msg.get(k,'在画布上拖动，添加'+TYPES.get(k,''))+'   ·   Esc 取消')
    def complete(self):
        self.original.setChecked(False)
        self.canvas.orig=False;self.canvas.set_tool('');self.status()
    def refresh_list(self,*args):
        if not self.pg: return
        f=self.filter.currentIndex()
        self.layers.blockSignals(True)
        self.layers.clear()
        for i in reversed(range(len(self.pg.items))):
            p=self.pg.items[i]
            if not (True,p.kind=='text',p.kind not in ('image','text'),p.kind=='image',p.kind=='text' and p.score<.88,
                     p.kind=='image' and p.role not in ('','局部细节'))[f]: continue
            row=QListWidgetItem(p.title())
            row.setData(Qt.UserRole,i)
            row.setToolTip(f'{i+1}  {TYPES[p.kind]}  {p.text}')
            icon=QPixmap(13,13);icon.fill(QColor('#'+(p.stroke or p.fill or '90ACBA')))
            if p.kind=='image' and p.role and p.role!='局部细节':
                thumb=QPixmap()
                if thumb.loadFromData(p.data):icon=thumb.scaled(24,18,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            row.setIcon(QIcon(icon))
            self.layers.addItem(row)
            if i==self.canvas.sel: self.layers.setCurrentItem(row)
        self.layers.blockSignals(False)
    def from_list(self):
        if self.layers.currentItem():
            self.complete()
            self.canvas.select(self.layers.currentItem().data(Qt.UserRole))
    def focus_text(self):
        if self.chosen and self.chosen.kind=='text':
            self.edit.setFocus();self.edit.selectAll()
    def select(self,i):
        self.layers.blockSignals(True)
        self.layers.clearSelection()
        for j in range(self.layers.count()):
            row=self.layers.item(j)
            if row.data(Qt.UserRole)==i:
                self.layers.setCurrentItem(row);row.setSelected(True); self.layers.scrollToItem(row)
                break
        self.layers.blockSignals(False)
        self.populate()
    def populate(self):
        p=self.chosen
        self.scroll.setVisible(p is not None); self.hint.setVisible(p is None)
        if not p:
            if self.pg:
                n=sum(x.kind=='text' and x.score<.88 for x in self.pg.items)
                pics=sum(x.kind=='image' for x in self.pg.items)
                message=[]
                if n: message.append(f'有 {n} 段低置信度文字待核对。')
                if pics: message.append('照片按原像素保留。漏识别时可点“保留小图”框选。')
                self.hint.setText(''.join(message) or '点选对象调整属性，双击文字即可修改。')
            return
        self.loading=True
        text=p.kind=='text'; line=p.kind in LINES; pic=p.kind=='image'
        self.title.setText((p.role or TYPES[p.kind])+(f'    识别置信度 {p.score:.0%}' if text and p.score<.995 else ''))
        self.edit.setVisible(text); self.textrow.setVisible(text)
        self.colors.setVisible(not pic)
        self.lines.setVisible(not pic and not text)
        self.fill.setVisible(not line); self.none.setVisible(not line and not text)
        self.stroke.setVisible(not text)
        self.images.setVisible(pic)
        if pic:
            with Image.open(io.BytesIO(p.data)) as im:
                self.pixinfo.setText(f'{im.width} × {im.height} 像素  ·  等比缩放')
        self.typebox.setVisible(line or p.kind in SHAPES)
        if line or p.kind in SHAPES:
            self.typebox.clear()
            for k in (LINES if line else SHAPES): self.typebox.addItem(TYPES[k],k)
            self.typebox.setCurrentText(TYPES[p.kind])
        if text:
            self.edit.setPlainText(p.text); self.fontsize.setValue(p.size)
            self.font.setCurrentText(p.font);self.bold.setChecked(p.bold)
        self.fill.setText('字色' if text else '填充')
        for b,col in [(self.fill,p.fill),(self.stroke,p.stroke)]:
            b.setStyleSheet('border-bottom:3px solid #'+(col or 'D0DCE3')+';')
        self.widthfield.setValue(p.thick);self.dash.setChecked(p.dashed)
        for control,key in zip(self.fields,'xywh'):
            control.setMinimum(-50000 if line or key in 'xy' else .1)
            control.setValue(getattr(p,key))
        self.loading=False
    def refresh(self):
        self.refresh_list()
        self.populate()
        self.canvas.update(); self.status()
    def backup(self):
        if not self.pg: return
        self.dirty=True
        key=id(self.pg)
        stack=self.history.setdefault(key,[])
        stack.append(([copy.copy(p) for p in self.pg.items],self.canvas.sel))
        del stack[:-min(55,max(5,40000//(1+len(self.pg.items))))]
        self.future[key]=[]
    def undo(self,redo=False):
        if self.job or not self.pg or not self.stack.currentIndex(): return
        if self.edit.hasFocus() and (self.edit.document().isRedoAvailable() if redo else self.edit.document().isUndoAvailable()):
            self.edit.redo() if redo else self.edit.undo()
            return
        key=id(self.pg)
        src,dst=(self.future,self.history) if redo else (self.history,self.future)
        if src.get(key):
            dst.setdefault(key,[]).append((self.pg.items,self.canvas.sel))
            self.pg.items,self.canvas.sel=src[key].pop()
            self.changed()
    def changed(self):
        self.dirty=True
        self.complete();self.refresh()
    def setprop(self,key,val):
        p=self.chosen
        if self.loading or not p or getattr(p,key)==val: return
        self.backup()
        if p.kind=='image' and key in ('w','h'):
            if key=='w': p.h=val*p.h/max(.01,p.w)
            else:p.w=val*p.w/max(.01,p.h)
        setattr(p,key,val)
        if key=='stroke' and not p.thick: p.thick=max(1,self.pg.width/650)
        if key=='thick':
            if val==0: p.stroke=''
            elif not p.stroke: p.stroke='425B71'
        self.changed()
    def write_text(self):
        if self.loading or not self.chosen or self.chosen.kind!='text': return
        p=self.chosen
        self.backup(); p.text=self.edit.toPlainText();p.score=1
        self.refresh_list();self.canvas.update()
    def color(self,key):
        if not self.chosen:return
        col=QColorDialog.getColor(QColor('#'+(getattr(self.chosen,key) or 'FFFFFF')),self,'选择颜色')
        if col.isValid(): self.setprop(key,col.name()[1:].upper())
    def change_kind(self,i): self.setprop('kind',self.typebox.currentData())
    def order(self,top):
        if not self.chosen:return
        self.backup()
        p=self.pg.items.pop(self.canvas.sel)
        index=len(self.pg.items) if top else 0
        self.pg.items.insert(index,p);self.canvas.sel=index;self.changed()
    def duplicate(self):
        if not self.chosen or self.job or not self.stack.currentIndex():return
        self.backup()
        p=copy.copy(self.chosen);p.x+=12;p.y+=12
        self.pg.items.append(p); self.canvas.sel=len(self.pg.items)-1;self.changed()
    def delete(self):
        if not self.chosen or self.job or not self.stack.currentIndex(): return
        self.backup();self.pg.items.pop(self.canvas.sel);self.canvas.sel=-1;self.changed()
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Delete and not self.edit.hasFocus(): self.delete(); return
        super().keyPressEvent(e)
    def split_photo(self):
        part=self.chosen
        if not part or part.kind!='image':return
        cols,ok=QInputDialog.getInt(self,'等分切图','每行几张图片？',max(1,min(24,round(part.w/max(1,part.h)*9/16))),1,64)
        if not ok:return
        rows,ok=QInputDialog.getInt(self,'等分切图','共几行？',1,1,64)
        if not ok or cols*rows==1:return
        try:
            pieces=grid_split(part,cols,rows)
            self.backup()
            i=self.canvas.sel
            self.pg.items[i:i+1]=pieces
            self.changed()
            self.msg.setText(f'已保留原始像素并拆成 {len(pieces)} 张独立图片')
        except Exception as err:self.warn(err)
    def replace_photo(self):
        p=self.chosen
        if not p or p.kind!='image':return
        path,_=QFileDialog.getOpenFileName(self,'替换为原图',self.folder,'图片 (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp *.avif *.heic *.heif)')
        if not path:return
        try:
            if path.lower().endswith(('.heic','.heif')):
                from pillow_heif import register_heif_opener
                register_heif_opener()
            with Image.open(path) as image:
                if image.width*image.height>80000000: raise ValueError('请先裁剪超大图片。')
                im=ImageOps.exif_transpose(image).convert('RGBA')
            data=png(im)
            scale=min(p.w/im.width,p.h/im.height)
            self.backup()
            p.x+=(p.w-im.width*scale)/2;p.y+=(p.h-im.height*scale)/2
            p.w=im.width*scale;p.h=im.height*scale;p.data=data;p.role='替换图片'
            self.changed()
        except Exception as err:self.warn(err)
    def vectorize(self):
        p=self.chosen
        if not p or p.kind!='image': return
        n,ok=QInputDialog.getInt(self,'分色转形状','分色会损失照片细节，保留原图请取消。\n用几种颜色近似图片？',8,2,32)
        if not ok:return
        try:
            parts=trace_colors(p,n)
            self.backup()
            i=self.canvas.sel;self.pg.items[i:i+1]=parts
            self.filter.setCurrentIndex(0)
            self.changed()
            self.msg.setText(f'已转为 {len(parts)} 个可编辑色块，可按 Ctrl+Z 撤销。')
        except Exception as err:self.warn(err)
    def file_path(self,ext,title):
        import re
        default=re.sub(r'[<>:"/\\|?*]','_',self.pages[0].name)+'_可编辑.'+ext
        path,_=QFileDialog.getSaveFileName(self,title,str(Path(self.folder)/default),f'{title} (*.{ext})')
        if not path: return
        if not path.lower().endswith('.'+ext): path+='.'+ext
        self.folder=str(Path(path).parent)
        return path
    def output(self):
        if not self.pages or self.job: return
        path=self.file_path('pptx','导出 PowerPoint')
        if not path:return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try: export(self.pages,path,self.ratio.currentIndex()==1)
            finally: QApplication.restoreOverrideCursor()
            total=sum(len(pg.items) for pg in self.pages)
            pics=sum(p.kind=='image' for pg in self.pages for p in pg.items)
            self.msg.setText('导出完成   '+path)
            self.dirty=False
            msg=QMessageBox(QMessageBox.Information,'导出完成',
                f'已导出 {len(self.pages)} 页，共 {total} 个对象。'+(f'\n其中 {pics} 张为局部图片，内部内容不能直接改字。' if pics else '')+'\n\n'+path,parent=self)
            view=msg.addButton('打开 PPTX',QMessageBox.AcceptRole)
            msg.addButton('完成',QMessageBox.RejectRole)
            msg.exec_()
            if msg.clickedButton()==view: QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except PermissionError:self.warn('文件正被占用或目录不可写，请关闭同名 PPTX，或换个位置导出。')
        except Exception as err:self.warn(err)
    def save(self):
        if not self.pages or self.job:return
        path=self.file_path('figppt','保存图析工程')
        if not path:return
        try:
            save_project(self.pages,path)
            self.msg.setText('已保存   '+path);self.dirty=False
            return True
        except Exception as err:self.warn(err)
    def closeEvent(self,e):
        if self.job:
            self.stop();e.ignore();return
        if not self.dirty: return
        choice=QMessageBox.question(self,'图析','有尚未保存或导出的内容。是否保存工程？',
                    QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        if choice==QMessageBox.Cancel or (choice==QMessageBox.Save and not self.save()): e.ignore()

def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app=QApplication(sys.argv[:1]); app.setStyle('Fusion'); app.setStyleSheet(THEME)
    from PyQt5.QtCore import QTranslator,QLibraryInfo
    translator=QTranslator()
    if translator.load('qtbase_zh_CN',QLibraryInfo.location(QLibraryInfo.TranslationsPath)): app.installTranslator(translator)
    args=sys.argv[1:]
    if args and args[0]=='--convert':
        if len(args)<3 or not args[1].lower().endswith('.pptx'): return 2
        try:
            pages=[]
            for f in args[2:]:
                pages.extend(load_project(f) if f.lower().endswith('.figppt') else load(f))
            export(pages,args[1])
            return 0
        except Exception:
            if sys.stderr: traceback.print_exc()
            return 1
    if args and args[0]=='--enhance':
        if len(args)!=4 or args[1] not in ('1','2','4') or not args[3].lower().endswith('.png'):return 2
        try:
            if Path(args[2]).resolve()==Path(args[3]).resolve():return 2
            data=improve(read_bitmap(args[2]),int(args[1]))
            with atomic(args[3]) as out:Path(out).write_bytes(data)
            return 0
        except Exception:
            if sys.stderr:traceback.print_exc()
            return 1
    window=Window()
    window.show()
    if args: QTimer.singleShot(10,lambda:window.incoming(args))
    return app.exec_()

if __name__=='__main__': sys.exit(main())
