"""Build a Windows x64 single-file app from an isolated Python 3.12 environment."""
from pathlib import Path
import os,sys,subprocess
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QIcon
from PIL import Image
import argparse
root=Path(__file__).resolve().parent
a=argparse.ArgumentParser()
a.add_argument('--out',default=str(root/'dist'))
a.add_argument('--build',default=str(root/'build'))
args=a.parse_args()
work=Path(args.build).resolve()
out=Path(args.out).resolve()
work.mkdir(parents=True,exist_ok=True)
qt=QApplication([])
QIcon(str(root/'icon.svg')).pixmap(256,256).save(str(work/'icon.png'))
Image.open(work/'icon.png').save(work/'app.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--windowed','--noupx',
     '--name=Figure2PPT','--distpath',str(out),'--workpath',str(work),'--specpath',str(work),
     '--icon',str(work/'app.ico'),'--collect-data','rapidocr_onnxruntime',
     '--collect-binaries','onnxruntime','--collect-binaries','pymupdf',
     '--add-data',str(root/'demo.svg')+os.pathsep+'.',
     '--add-data',str(root/'icon.svg')+os.pathsep+'.',
     '--hidden-import','PyQt5.QtSvg','--hidden-import','PIL.AvifImagePlugin',
     '--exclude-module','tkinter','--exclude-module','sympy','--exclude-module','matplotlib',
     '--exclude-module','IPython','--exclude-module','onnxruntime.tools','--exclude-module','torch',
     str(root/'main.py')]
subprocess.run(cmd,check=True)
