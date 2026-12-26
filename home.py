"""Start screen artwork, drawn at twice logical resolution for HiDPI displays."""
from PyQt5.QtCore import Qt
from look import box,label,action,card,artwork,btn

DIAGRAM="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 390 250">
<g fill="#62E1BC" opacity=".2"><circle cx="205" cy="127" r="120"/><circle cx="205" cy="127" r="95"/></g>
<rect x="56" y="38" width="296" height="184" rx="13" fill="#0D2537" opacity=".4"/>
<rect x="46" y="25" width="296" height="184" rx="13" fill="#F8FCFF"/>
<rect x="64" y="43" width="71" height="7" rx="3" fill="#1B4357"/>
<rect x="64" y="57" width="110" height="4" rx="2" fill="#C1D1DA"/>
<g fill="#C1D1DA"><circle cx="302" cy="47" r="3"/><circle cx="312" cy="47" r="3"/><circle cx="322" cy="47" r="3"/></g>
<path d="M112 129H133V95H161M133 129V163H161M238 95H258V163H238M258 129H283" fill="none" stroke="#617A91" stroke-width="2.5"/>
<g fill="#617A91"><path d="M155 90l8 5-8 5zM155 158l8 5-8 5zM276 124l8 5-8 5z"/></g>
<rect x="67" y="110" width="46" height="38" rx="8" fill="#AECAE9"/>
<path d="M73 139l9-9 6 5 9-11 10 15z" fill="#466D99"/><circle cx="81" cy="120" r="4" fill="#FAFDFE"/>
<rect x="164" y="77" width="73" height="36" rx="7" fill="#A2EAD8"/>
<rect x="164" y="145" width="73" height="36" rx="7" fill="#E4DBFA"/>
<path d="M181 91h39M189 100h23" stroke="#288175" stroke-width="4" stroke-linecap="round"/>
<path d="M181 159h39M189 168h23" stroke="#7966AA" stroke-width="4" stroke-linecap="round"/>
<circle cx="302" cy="129" r="18" fill="#FFCC83"/>
<path d="M294 129l6 6 10-12" fill="none" stroke="#935C1D" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="158" y="71" width="85" height="48" fill="none" stroke="#038975" stroke-width="1.6" stroke-dasharray="5,3"/>
<path d="M155 68h6v6h-6zM240 68h6v6h-6zM155 116h6v6h-6zM240 116h6v6h-6z" stroke="#038975" stroke-width="1.6" fill="white"/>
<path d="M219 103l12 35 6-12 13-2z" stroke="#FFF" stroke-width="2" fill="#16364C" stroke-linejoin="round"/>
<rect x="292" y="170" width="78" height="53" rx="10" fill="#F18B54"/>
<path d="M320 210V183h9c16 0 16 17 0 17h-9" fill="none" stroke="white" stroke-width="6"/>
<g stroke="#7DE3CD" stroke-width="2.5" stroke-linecap="round"><path d="M20 68h12 M26 62v12M356 87h16 M364 79v16 M23 197h9 M27 193v9"/></g>
</svg>"""


def build_home(win):
    outer,layout=box(False,0,(30,8,30,8),'home')
    win.stack.addWidget(outer)
    area,col=box(False,16)
    area.setMaximumWidth(1030)
    layout.addStretch(3)
    layout.addWidget(area,0,Qt.AlignHCenter)
    area.setMinimumWidth(880)
    # Layout stays centred, with extra space around it on larger monitors.
    win.home_area=area
    hero,row=box(True,5,(39,26,29,26),'hero')
    hero.setMinimumHeight(275)
    hero.setMaximumHeight(326)
    content,v=box(False,10)
    v.addStretch()
    v.addWidget(label('FIGURE  /  POWERPOINT      •      本地识别','tag'))
    v.addWidget(label('把论文插图转成可编辑的 PPT','heroTitle'))
    v.addWidget(label('拖入结构图，或按 Ctrl + V 粘贴截图。','heroCopy'))
    v.addWidget(label('分开编辑文字、图形和连线，保留原始照片。','heroCopy'))
    v.addSpacing(10)
    buttons,h=box(True,12)
    win.startbtn=action('导入图片或 PDF','add',win.open,'action')
    h.addWidget(win.startbtn)
    h.addWidget(action('打开工程','folder',win.open_project,'ghost'))
    h.addStretch()
    v.addWidget(buttons)
    v.addStretch()
    row.addWidget(content,1)
    art=label('')
    art.setPixmap(artwork(DIAGRAM,345,221))
    row.addWidget(art,0,Qt.AlignCenter)
    col.addWidget(hero)
    tiles,t=box(True,16)
    t.addWidget(card('批量导入','多选文件或文件夹，调整页序','batch',win.batch,'#087C70','#DCF5EF'),1)
    t.addWidget(card('图片高清化','局部对比，放大 2× 或 4×','hd',win.hd,'#5E56B5','#EEEBFF'),1)
    t.addWidget(card('体验示例','试着修改一张神经网络图','example',win.sample,'#A55F1B','#FFF0DA'),1)
    col.addWidget(tiles)
    foot,f=box(True,12)
    f.addWidget(label('支持 PNG、JPG、WebP、TIFF、HEIC、SVG、PDF 等格式','muted'))
    f.addStretch()
    win.resetbtn=btn('新建空白工程',win.reset_project,'plain')
    f.addWidget(win.resetbtn)
    win.resume=action('继续编辑','resume',win.continue_edit,'accent')
    f.addWidget(win.resume)
    col.addWidget(foot)
    layout.addStretch(4)
