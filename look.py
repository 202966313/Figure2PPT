from PyQt5.QtCore import Qt,QSize,QByteArray
from PyQt5.QtGui import QCursor,QPixmap,QPainter,QIcon
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QComboBox,QFrame,QDoubleSpinBox)
from pathlib import Path
ROOT=Path(__file__).resolve().parent
THEME="""
QWidget { font: 13px 'Microsoft YaHei UI'; color: #233D52; }
QMainWindow, #panel { background: white; }
#body {background:#E9EFF4;}
#nav {background: #FCFDFE; border-bottom: 1px solid #DCE5EB;}
#status {background:#F9FCFD;border-top:1px solid #DCE5EB;}
QLabel { background:transparent; }
QLabel#brand { font: bold 21px 'Microsoft YaHei UI';color:#122D42; }
QLabel#title { font: bold 25px 'Microsoft YaHei UI';color:#122D42;}
QLabel#section { font:bold 14px 'Microsoft YaHei UI'; color:#152F47; }
QLabel#sub { color:#647B90; font-size:12px; }
QLabel#good { color:#08776D; font-weight:bold; }
QLabel#warn { color:#A35A12; font-size:12px; }
QPushButton { background:#FFFFFF; border:1px solid #D2DEE5; padding:6px 11px; border-radius:6px; min-height:18px; }
QPushButton:hover { background:#F1F9F8; border-color:#97C7C1; color:#006C63; }
QPushButton:pressed,QPushButton:checked {background:#D6F2ED; color:#00685E; border-color:#6CB9AB;}
QPushButton#accent {background:#08776D; color:white; border:1px solid #08776D; padding:8px 20px; font-weight:bold; }
QPushButton#accent:hover { background:#07675F; }
QPushButton#soft {background:#E2F4F1; color:#08776D; border:1px solid #C8E8E4; padding:8px 17px; font-weight:bold;}
QPushButton#tiny { padding:4px 8px; font-size:12px;}
QPushButton#plain { border:none; background:transparent; padding:5px 7px;}
QPushButton#plain:hover { color:#08776D; background:#E7F5F3; }
QPushButton:disabled,QPushButton#accent:disabled { background:#ECF0F3; color:#99ABB7; border-color:#E5ECEF; }
QLineEdit, QComboBox, QDoubleSpinBox,QPlainTextEdit { border:1px solid #D1DFE7; background:white; border-radius:5px; padding:5px;selection-background-color:#08776D; }
QComboBox { padding:5px 8px; min-height:20px; }
QComboBox QAbstractItemView { background:white; selection-background-color:#DCF4F1;selection-color:#086C64; }
QListWidget { border:none; outline:0; background:white; }
QListWidget::item { padding:6px; border-radius:5px; margin-bottom:2px; }
QListWidget::item:selected { background:#DFF3EF; color:#08695F; }
QListWidget::item:hover:!selected { background:#F0F5F8; }
QListWidget#pages::item { border:1px solid #E1E8EE; padding:7px; margin-bottom:8px; }
QListWidget#pages::item:selected { border:1px solid #198777; }
QScrollArea { border:none; background:white; }
QScrollBar:vertical { background:#F7F9FA; width:9px; margin:0; }
QScrollBar::handle:vertical { background:#C5D3DC; border-radius:4px;min-height:20px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QToolTip { background:#18354C; color:white; border:none; padding:5px; }
QMenu { background:white; border:1px solid #D1DFE7; padding:4px; }
QMenu::item {padding:7px 24px;}
QMenu::item:selected { background:#DFF3EF; }
QProgressBar {border:0; background:#D6EEE8; border-radius:2px}
QProgressBar::chunk {background:#099985; border-radius:2px}
QDialog {background:#F5F8FB;}
#body {background:#DFE7EF;}
#home {background:#F2F6FA;}
#nav, #status {background:white;}
#hero {background:qlineargradient(x1:0,y1:0,x2:1,y2:.6, stop:0 #10293E, stop:1 #13495A);border-radius:20px;}
QLabel#heroTitle {font:bold 32px 'Microsoft YaHei UI';color:white;}
QLabel#heroCopy {font:14px 'Microsoft YaHei UI';color:#C2D9E3;}
QLabel#tag {font:bold 12px 'Microsoft YaHei UI';color:#87EAD5;}
QLabel#muted {font:13px 'Microsoft YaHei UI';color:#596F82;}
QLabel#section {font:bold 15px 'Microsoft YaHei UI';color:#183247;}
QLabel#badge {background:#E3F5F0;color:#097968;border-radius:10px;padding:4px 12px;font:bold 12px 'Microsoft YaHei UI';}
QPushButton#action {background:#75E4C7;color:#0E3740;border:none;padding:12px 21px;font:bold 15px 'Microsoft YaHei UI';border-radius:9px;}
QPushButton#action:hover {background:#9EF7DF;}
QPushButton#ghost {background:#26495A;color:white;border:1px solid #517383;padding:11px 18px;font:14px 'Microsoft YaHei UI';border-radius:9px;}
QPushButton#ghost:hover {background:#376477;}
QPushButton#card {background:white;border:1px solid #DBE5ED;border-radius:14px;padding:0;min-height:134px;max-height:134px;}
QPushButton#card:hover {background:#F9FFFE;border-color:#38A99F;}
QPushButton#card:pressed {background:#E1F7F3;}
QComboBox::drop-down {border:none;width:22px;}
QComboBox::down-arrow {width:9px;height:9px;}
QComboBox {padding:5px 12px 5px 8px;}
QPushButton#back {padding:7px 11px;border:none;background:#E8F5F2;color:#086D63;font-weight:bold;}
QPushButton#back:hover {background:#D5EFEA;}
QPushButton#soft:hover {background:#CEEFE7;}
QPushButton#tiny {border-radius:6px;padding:5px 7px;}
QPushButton:focus {border:1px solid #36AE9C;}
QListWidget#queue {background:white;alternate-background-color:#F4F8FB;border:1px solid #D6E2E9;border-radius:9px;padding:6px;}
QListWidget#queue::item {padding:9px;}
QLabel#view {background:white;border:1px solid #D6E2E9;border-radius:9px;}
QLabel#caption {font:12px 'Microsoft YaHei UI';color:#587084;}
QSlider::groove:horizontal {border-radius:3px;height:6px;background:#CCDFE5;}
QSlider::handle:horizontal {margin:-5px 0;width:16px;border-radius:8px;background:#08776D;}
QSlider::sub-page:horizontal {background:#51BDAF;border-radius:3px;}
"""

PATHS={
    'back':'M19 12H4 M11 5L4 12l7 7',
    'add':'M12 5v14 M5 12h14',
    'batch':'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
    'hd':'M9 2C9 7 7 10 2 10C7 10 9 13 9 18C9 13 11 10 16 10C11 10 9 7 9 2Z M18 13v8 M14 17h8 M19 2v5 M16.5 4.5h5',
    'folder':'M2 19V5Q2 4 3 4h6l2 3h9q1 0 1 1v11q0 1-1 1H3q-1 0-1-1z M3 10h17',
    'save':'M3 4h14l4 4v12H3z M7 4v6h9V4 M7 20v-6h10v6',
    'export':'M12 2v13 M6 9l6 6 6-6 M3 15v6h18v-6',
    'file':'M4 3h16v18H4z M4 17l5-5 4 4 3-3 4 4 M14 8h2 M15 7v2',
    'resume':'M4 12h16 M14 6l6 6-6 6',
    'example':'M3 3h18v14H3z M12 17v4 M7 21h10 M7 12l4-4 3 3 3-3'
}

def artwork(svg,w,h):
    pix=QPixmap(w*2,h*2)
    pix.fill(Qt.transparent)
    painter=QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode('utf8'))).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return pix

def symbol(key,color='#117E73',size=18):
    return artwork(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[key]}" stroke="{color}" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',size,size)

def action(text,key,fn,style='',tip=''):
    b=btn(' '+text,fn,style,tip)
    color={'accent':'white','action':'#113C41','ghost':'white'}.get(style,'#147A70')
    b.setIcon(QIcon(symbol(key,color)))
    b.setIconSize(QSize(17,17))
    return b

def card(name,desc,key,fn,fg,bg):
    b=btn('',fn,'card')
    b.setAccessibleName(name)
    b.setSizePolicy(b.sizePolicy().Expanding,b.sizePolicy().Fixed)
    b.setFixedHeight(138)
    l=QVBoxLayout(b); l.setContentsMargins(21,18,20,18);l.setSpacing(5)
    top=QHBoxLayout()
    pic=label('');pic.setPixmap(symbol(key,fg,22))
    pic.setStyleSheet(f'background:{bg};border-radius:10px;padding:8px;')
    go=label('');go.setPixmap(symbol('resume','#8196A9',18))
    top.addWidget(pic);top.addStretch();top.addWidget(go)
    l.addLayout(top);l.addStretch()
    l.addWidget(label(name,'section'));l.addWidget(label(desc,'muted'))
    for widget in b.findChildren(QWidget):
        widget.setAttribute(Qt.WA_TransparentForMouseEvents)
    return b
def box(horizontal=False,space=8,pad=0,name=''):
    widget=QWidget()
    if name: widget.setObjectName(name)
    layout=(QHBoxLayout if horizontal else QVBoxLayout)(widget)
    if isinstance(pad,int): pad=(pad,)*4
    layout.setContentsMargins(*pad); layout.setSpacing(space)
    return widget,layout

def label(text,style=''):
    a=QLabel(text)
    if style: a.setObjectName(style)
    a.setTextFormat(Qt.PlainText)
    return a

def btn(text,fn,style='',tip=''):
    b=QPushButton(text)
    if fn: b.clicked.connect(lambda checked=False:fn())
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    if tip: b.setToolTip(tip)
    return b

class Dropdown(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(self.palette().text().color())
        x,y=self.width()-15,self.height()//2
        p.drawLine(x-4,y-2,x,y+2)
        p.drawLine(x,y+2,x+4,y-2)

def combo(entries):
    a=Dropdown()
    a.addItems(entries)
    return a

def num(low=0,high=50000):
    a=QDoubleSpinBox()
    a.setRange(low,high); a.setDecimals(1)
    a.setKeyboardTracking(False)
    a.setButtonSymbols(QDoubleSpinBox.NoButtons); a.setMinimumWidth(45)
    return a
