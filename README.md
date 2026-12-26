# 图析 Figure2PPT

**Windows x64 · 1.2 · 本地离线处理**

将论文结构图、截图、SVG 和 PDF 转为可编辑的 PowerPoint。识别出的文字、图形和连线可以逐项校对，照片和视频帧尽量以原始像素保留。无需上传文件或配置 API 密钥。

![图析首页](home.png)

## 使用方式

- **导入与校对**　拖入图片或粘贴截图，双击修改文字。可框选原始照片、公式和复杂图标，保留为独立图片。
- **批量导入**　添加多个文件或文件夹，去重并按数字排序。拖动调整顺序后，可合并导出多页 PPTX。
- **图片高清化**　原尺寸锐化或 2×、4× 插值放大。可局部对比、另存 PNG 或只增强选中的小图，支持撤销。
- **返回首页**　按 Alt + ← 保留编辑现场。Ctrl + S 保存工程，Ctrl + E 导出 PPTX。

![编辑器与自制示例图](editor.png)

详见[使用说明](使用说明.md)。自动识别无法保证分离每个复杂对象，数学公式、交叉箭头和密集文字需要人工核对。高清化不会还原原图中不存在的细节。科研图像默认保留原像素。

## 从源码启动

使用 Windows 64 位 Python 3.12。以下命令在解压后的源码根目录执行。首次安装依赖需要访问 Python 软件源，运行软件时无需联网。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 回归测试和打包

```powershell
.\.venv\Scripts\python.exe test_app.py
.\.venv\Scripts\python.exe main.py --convert sample.pptx demo.png demo.svg
.\.venv\Scripts\python.exe main.py --enhance 2 demo.png sample-hd.png
.\.venv\Scripts\python.exe build.py
```

生成的程序位于 `dist\Figure2PPT.exe`。模型由 rapidocr-onnxruntime 的 Python 发行包提供。打包脚本会把模型、Qt、运行库和示例一起收集。当前构建所用的完整依赖版本见 `environment.txt`。

## 代码结构

| 文件 | 职责 |
| --- | --- |
| main.py、look.py | 主窗口、识别工作线程、界面样式和命令行入口 |
| home.py、dialogs.py | 首页导航、可排序导入队列以及高清化预览 |
| enhance.py | 透明通道保护、Lanczos 放大和可调锐化 |
| canvas.py | 对象渲染、选择、拖拽、补画、局部拆分和改字 |
| reader.py | 位图、HEIF、SVG、PDF 导入和矢量对象提取 |
| raster.py | OCR 标签、背景和线条估计、简单几何检测、轮廓追踪及分色 |
| photos.py | 通过纹理、连通域和列差异定位图片及连续帧，从原始分辨率提取像素并支持等分切图 |
| dense.py | 对浅色密集图分离面板、标签、连接线、自由曲线和保留局部细节 |
| model.py、project.py | 公用对象、工程持久化和临时文件替换 |
| writer.py | 原生文本、形状、连接线及自定义 DrawingML 路径导出与回读 |
| test_app.py | 由同一幅矢量和位图样例进行转换、编辑和工程回读测试 |

测试图由本项目编写，仅演示分支网络的连接关系。它不代表真实实验结果或任何论文的研究结论。程序按输入特征估计图层，复杂输入仍需要人工校对。

## 组件信息

程序依赖 PyQt5、Qt、PyMuPDF、RapidOCR、PP-OCRv4、ONNX Runtime、OpenCV、NumPy、Pillow、python-pptx 等。依赖的版本见 environment.txt。独立源码压缩包内的 third_party 目录收录了构建环境中附带的第三方组件许可与声明。Windows 构建在本机测试，未做数字签名。
