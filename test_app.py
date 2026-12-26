"""Run in the source directory on Windows with Python 3.12, Qt and requirements installed."""
import unittest,tempfile
from pathlib import Path
from collections import Counter
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt,QPointF,QRectF
from PyQt5.QtWidgets import QApplication
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from main import Window
from reader import load
from writer import export
from project import save_project,load_project
from raster import trace_colors
from model import Part
from model import Page,png
from io import BytesIO
from PIL import Image
from enhance import check_size,improve,improve_page
from dialogs import Batch,Enhance,collect_files
ROOT=Path(__file__).resolve().parent

class Roundtrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])

    def test_home_and_resume(self):
        w=Window()
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        w.append(next(load(ROOT/'demo.svg')))
        w.canvas.select(1)
        w.duplicate()
        pg=w.pg
        index=w.canvas.sel
        w.canvas.zoom_by(1.25)
        w.backbtn.click()
        self.assertEqual(w.stack.currentIndex(),0)
        self.assertTrue(w.resume.isVisible())
        w.delete()
        self.assertEqual(len(pg.items),22)
        w.resume.click()
        self.assertIs(w.pg,pg)
        self.assertEqual(w.canvas.sel,index)
        self.assertEqual(w.canvas.zoom,1.25)
        w.undo()
        self.assertEqual(len(pg.items),21)
        w.dirty=False
        w.go_home()
        self.assertTrue(w.reset_project())
        self.assertFalse(w.pages or w.history or w.future or w.pg)
        w.close()

    def test_folder_and_queue(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'inside').mkdir()
            for name in ('f10.svg','f2.svg','inside/f12.SVG'):
                (root/name).write_bytes((ROOT/'demo.svg').read_bytes())
            (root/'unsupported.doc').touch()
            self.assertEqual(len(collect_files([root],True)),3)
            w=Window()
            w.setAttribute(Qt.WA_DontShowOnScreen)
            dlg=Batch(w,[root,root/'f2.svg'])
            self.assertEqual([Path(p).stem for p in dlg.paths()],['f2','f10'])
            dlg.recursive.setChecked(True)
            dlg.add([root])
            self.assertEqual(len(dlg.paths()),3)
            dlg.queue.setCurrentRow(2)
            dlg.remove()
            w.import_files(dlg.paths())
            for _ in range(200):
                QTest.qWait(50)
                if not w.job: break
            self.assertFalse(w.job or w.errors)
            self.assertEqual([p.name for p in w.pages],['f2','f10'])
            self.assertEqual(w.thumbs.count(),2)
            self.assertEqual(w.progress.value(),2)
            w.dirty=False
            w.close()

    def test_hd_roundtrip_and_undo(self):
        with tempfile.TemporaryDirectory() as d:
            src=Image.new('RGBA',(64,48),(255,0,0,0))
            src.paste((24,80,163,255),(12,5,57,32))
            data=png(src)
            self.assertRaises(ValueError,check_size,(3000,2000),4)
            self.assertEqual(Image.open(BytesIO(improve(data,4))).size,(256,192))
            part=Part('image',1,2,64,48,data=data,role='原图切片')
            pg=Page('test',80,60,data,[part,Part('text',5,43,30,12,fill='111111',text='Label')])
            w=Window()
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.append(pg)
            w.canvas.select(0)
            dlg=Enhance(w,data,'test',True)
            for ratio in (1,2,0):dlg.scale.setCurrentIndex(ratio)
            for _ in range(100):
                QTest.qWait(20)
                if not dlg.job:break
            self.assertIsNotNone(dlg.result)
            w.apply_hd(dlg.result)
            self.assertEqual(w.chosen.bounds(),(1,2,64,48))
            self.assertEqual(pg.source,data)
            enhanced=Image.open(BytesIO(w.chosen.data))
            self.assertEqual(enhanced.size,(128,96))
            self.assertEqual(enhanced.getpixel((0,0))[3],0)
            out=Path(d)/'hd.figppt'
            save_project(w.pages,out)
            reopened=next(load_project(out))
            deck=Path(d)/'hd.pptx'
            export([reopened],deck)
            shapes=Presentation(deck).slides[0].shapes
            self.assertEqual(shapes[0].image.blob,dlg.result)
            self.assertEqual(shapes[1].text,'Label')
            w.undo()
            self.assertEqual(w.chosen.data,data)
            self.assertEqual(improve_page(pg,2),(1,0))
            self.assertEqual(pg.items[1].text,'Label')
            w.dirty=False
            w.close()

    def test_photo_roundtrip(self):
        from photos import protect,grid_split
        from model import Page,png
        from PIL import Image
        import numpy as np
        from io import BytesIO
        rng=np.random.default_rng(102)
        a=np.full((210,480,3),255,np.uint8)
        a[32:164,48:260]=rng.integers(10,179,(132,212,3),dtype=np.uint8)
        im=Image.fromarray(a)
        work,pictures,mask=protect(a,im)
        self.assertEqual(len(pictures),1)
        p=pictures[0]
        self.assertTrue(mask[40,100])
        expected=a[p.y:p.y+p.h,p.x:p.x+p.w]
        tiles=grid_split(p,3,2)
        self.assertEqual(len(tiles),6)
        decoded=[np.asarray(Image.open(BytesIO(q.data))) for q in tiles]
        restored=np.vstack([np.hstack(decoded[:3]),np.hstack(decoded[3:])])
        self.assertTrue(np.array_equal(restored,expected))
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'photo.pptx'
            export([Page('photo',*im.size,png(im),pictures)],out)
            prs=Presentation(out)
            self.assertEqual(prs._element.get('autoCompressPictures'),'0')
            raw=prs.slides[0].shapes[0].image.blob
            self.assertTrue(np.array_equal(np.asarray(Image.open(BytesIO(raw))),expected))
    def test_vector_and_pixels(self):
        with tempfile.TemporaryDirectory() as d:
            w=Window()
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.show()
            w.import_files([ROOT/'demo.svg',ROOT/'demo.png'])
            for _ in range(600):
                QTest.qWait(100)
                if not w.job or w.errors: break
            self.assertFalse(w.errors)
            self.assertEqual(len(w.pages),2)
            for pg in w.pages:
                counts=Counter(q.kind for q in pg.items)
                self.assertEqual(counts,{'text':11,'ellipse':1,'round':4,'arrow':5})
                self.assertIn('局部特征提取',[q.text for q in pg.items])
                self.assertIn('Dual-branch feature fusion',[q.text for q in pg.items])
            w.canvas.select(next(i for i,q in enumerate(w.pg.items) if q.text=='输入图像'))
            w.edit.setPlainText('替换文字')
            self.assertEqual(w.chosen.text,'替换文字')
            w.undo()
            self.assertEqual(w.chosen.text,'输入图像')
            w.duplicate()
            self.assertEqual(len(w.pg.items),22)
            w.delete()
            self.assertEqual(len(w.pg.items),21)
            w.canvas.set_tool('extract')
            w.canvas.new(QRectF(859,329,223,220),QPointF(1082,549))
            self.assertEqual(w.chosen.kind,'image')
            parts=trace_colors(w.chosen)
            self.assertGreater(len(parts),1)
            self.assertTrue(all(q.kind=='path' for q in parts))
            w.undo()
            project=Path(d)/'批量.figppt'
            save_project(w.pages,project)
            pages=list(load_project(project))
            out=Path(d)/'diagram.pptx'
            export(pages,out)
            deck=Presentation(out)
            self.assertEqual(len(deck.slides),2)
            for slide in deck.slides:
                self.assertEqual(len(slide.shapes),21)
                kinds=Counter(s.shape_type for s in slide.shapes)
                self.assertEqual(kinds[MSO_SHAPE_TYPE.LINE],5)
                self.assertEqual(kinds[MSO_SHAPE_TYPE.TEXT_BOX],11)
                self.assertEqual(kinds[MSO_SHAPE_TYPE.PICTURE],0)
                self.assertEqual(slide._element.xml.count('<a:tailEnd'),5)
            w.dirty=False;w.close()

if __name__=='__main__': unittest.main(verbosity=2)
