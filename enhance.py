"""Offline, deterministic enlargement. Only touch the bitmap the user chose."""
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps
from model import png

PIXELS = 24_000_000
RATIOS = (2, 4, 1)


def check_size(size, scale):
    if scale not in RATIOS:
        raise ValueError('请选择原尺寸、2× 或 4×。')
    width, height = (n * scale for n in size)
    if width * height > PIXELS or max(width, height) > 32000:
        raise ValueError('增强结果超过 2400 万像素或单边超过 32000 像素。请降低倍率或先裁剪。')
    return width, height


def read_bitmap(path):
    if Path(path).suffix.lower() in ('.heic', '.heif'):
        from pillow_heif import register_heif_opener
        register_heif_opener()
    with Image.open(path) as im:
        check_size(im.size, 1)
        im = ImageOps.exif_transpose(im)
        return png(im.convert('RGBA' if im.has_transparency_data else 'RGB'))


def improve(data, scale=2, strength=65):
    """Resize in premultiplied alpha, sharpen color only and preserve coverage."""
    with Image.open(BytesIO(data)) as source:
        size = check_size(source.size, scale)
        alpha = source.has_transparency_data
        base = source.convert('RGBA' if alpha else 'RGB')
    if scale != 1:
        base = base.resize(size, Image.Resampling.LANCZOS)
    if strength:
        strength = max(0, min(120, int(strength)))
        kernel = ImageFilter.UnsharpMask(radius=max(1, .63 * scale),
                                          percent=strength, threshold=3)
        if alpha:
            # Do not sharpen across transparency edges or darken their borders.
            coverage = base.getchannel('A')
            mask = coverage.filter(ImageFilter.MinFilter(3)).point(lambda p: 255 if p == 255 else 0)
            colors = base.convert('RGB')
            base.paste(colors.filter(kernel), mask=mask)
            base.putalpha(coverage)
        else:
            base = base.filter(kernel)
    return png(base)


def improve_page(pg, scale, stop=lambda: False):
    """Retain geometry, vector objects, editable text and the original reference."""
    count = skipped = 0
    for part in pg.items:
        if stop():
            break
        if part.kind != 'image' or not part.data:
            continue
        try:
            part.data = improve(part.data, scale)
            count += 1
        except (ValueError, OSError, MemoryError):
            skipped += 1
    return count, skipped
