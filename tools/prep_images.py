"""PDF -> OCR用画像を書き出す。
usage: python -I prep_images.py <宅建素材dir> <img_kako_dir> <img_text_dir> <kako_text_out_dir>
- 過去問: 文字データがあるPDF(R5〜R8)はテキストをそのまま保存、画像PDFはページ画像を書き出し
- テキスト: 写真ページを書き出し。縦長ページ(横向き写真)は90/270度の両方を書き出してOCRで向きを判定
"""
import fitz, os, sys, glob, re, json
from PIL import Image
src, okako, otext, ktext = sys.argv[1:5]
BOOK = {'基礎①': 'kiso1', '応用①': 'oyo1', '応用②': 'oyo2', '応用③': 'oyo3'}
MAXD = 3400
kl, tl = [], []
for p in sorted(glob.glob(os.path.join(src, '過去問', '*.pdf'))):
    n = os.path.splitext(os.path.basename(p))[0]
    d = fitz.open(p)
    texts = [d[i].get_text() for i in range(d.page_count)]
    json.dump({'id': n, 'pages': texts}, open(os.path.join(ktext, n + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    body_chars = sum(len(t.strip()) for t in texts[:-1])
    if body_chars < 2000 and n != 'R8-A':
        for i in range(d.page_count):
            pg = d[i]; z = MAXD / max(pg.rect.width, pg.rect.height)
            fn = os.path.join(okako, f"{n}_p{i:02d}.png")
            d[i].get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY).save(fn)
            kl.append(fn)
for p in sorted(glob.glob(os.path.join(src, 'テキスト', '*.pdf'))):
    n = os.path.splitext(os.path.basename(p))[0]
    m = re.match(r'(基礎①|応用①|応用②|応用③)(\d+)-(\d+)', n)
    book, start = BOOK[m.group(1)], int(m.group(2))
    d = fitz.open(p)
    for i in range(d.page_count):
        pg = d[i]; z = MAXD / max(pg.rect.width, pg.rect.height)
        pix = pg.get_pixmap(matrix=fitz.Matrix(z, z))
        img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        base = f"{book}_{start:03d}_{i:02d}"
        rots = (90, 270) if img.width < img.height else (0,)
        for r in rots:
            fn = os.path.join(otext, f"{base}_r{r}.jpg")
            (img.rotate(r, expand=True) if r else img).save(fn, quality=88)
            tl.append(fn)
open(os.path.join(okako, '_list.txt'), 'w', encoding='utf-8').write('\n'.join(kl))
open(os.path.join(otext, '_list.txt'), 'w', encoding='utf-8').write('\n'.join(tl))
print('kako images', len(kl), 'text images', len(tl))
