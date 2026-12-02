"""アプリのアイコン（ホーム画面用）を描く。usage: python -I tools/make_icons.py <project_dir>"""
import os, sys
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(sys.argv[1], 'docs', 'icons')
os.makedirs(OUT, exist_ok=True)
FONT = r'C:\Windows\Fonts\BIZ-UDGothicB.ttc'
BLUE, WHITE, ACCENT = (31, 78, 121), (255, 255, 255), (242, 183, 5)


def draw(size, maskable=False):
    s = size * 4  # 大きく描いて縮小（なめらかにする）
    im = Image.new('RGB', (s, s), BLUE)
    d = ImageDraw.Draw(im)
    pad = int(s * (0.18 if maskable else 0.08))  # maskable は円形に切り抜かれても文字が残るよう余白を広く
    f1 = ImageFont.truetype(FONT, int((s - 2 * pad) * 0.42))
    f2 = ImageFont.truetype(FONT, int((s - 2 * pad) * 0.20))
    w = d.textlength('宅建', font=f1)
    d.text(((s - w) / 2, pad + (s - 2 * pad) * 0.12), '宅建', font=f1, fill=WHITE)
    w2 = d.textlength('2027', font=f2)
    y2 = pad + (s - 2 * pad) * 0.64
    d.rounded_rectangle([(s - w2) / 2 - s * 0.04, y2 - s * 0.01, (s + w2) / 2 + s * 0.04, y2 + (s - 2 * pad) * 0.24],
                        radius=int(s * 0.03), fill=ACCENT)
    d.text(((s - w2) / 2, y2), '2027', font=f2, fill=BLUE)
    return im.resize((size, size), Image.LANCZOS)


draw(192).save(os.path.join(OUT, 'icon-192.png'))
draw(512).save(os.path.join(OUT, 'icon-512.png'))
draw(512, maskable=True).save(os.path.join(OUT, 'icon-maskable-512.png'))
draw(180).save(os.path.join(OUT, 'apple-touch-icon.png'))
print('icons written to', OUT)
