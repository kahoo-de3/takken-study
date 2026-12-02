"""問題集（神問題集）の写真を、正しい向きにそろえて左右のページに切り分け、書き起こし用パックを作る。

usage: python -I tools/prep_kami.py <project_dir> <raw_dir> <ocr_dir> [per_pack]
  raw_dir: tools/pdf_jpegs.py で取り出した写真（k1_001_00.jpg = 第1章PDF(問1〜)の0枚目）
  ocr_dir: 0度/180度の候補を Windows OCR にかけた結果（<name>_r0.json, <name>_r180.json）
出力: source/wf/kami_img/<k>_<問番号3桁>_L.jpg / _R.jpg（左＝問題ページ、右＝解説ページ）
      source/wf/kami_packs/kNN.json（書き起こしワークフローの入力。1パック per_pack 問）
"""
import json, os, re, sys, glob
from PIL import Image

PJ, RAW, OCR = sys.argv[1:4]
PER = int(sys.argv[4]) if len(sys.argv) > 4 else 6
IMG = os.path.join(PJ, 'source', 'wf', 'kami_img'); os.makedirs(IMG, exist_ok=True)
PK = os.path.join(PJ, 'source', 'wf', 'kami_packs'); os.makedirs(PK, exist_ok=True)

def hira(f):
    if not os.path.exists(f): return -1
    d = json.load(open(f, encoding='utf-8-sig'))
    return len(re.findall(r'[ぁ-ん]', ''.join(l['t'] for l in d['lines'])))

items = []
for f in sorted(glob.glob(os.path.join(RAW, '*.jpg'))):
    n = os.path.basename(f)[:-4]
    k, start, idx = n.split('_')
    no = int(start) + int(idx)
    s0, s180 = hira(os.path.join(OCR, f'{n}_r0.json')), hira(os.path.join(OCR, f'{n}_r180.json'))
    rot = 180 if s180 > s0 else 0
    im = Image.open(f)
    if rot: im = im.rotate(180)
    W, H = im.size
    for side, box in (('L', (0, 0, int(W * 0.56), H)), ('R', (int(W * 0.44), 0, W, H))):
        c = im.crop(box); c.thumbnail((1500, 2250))
        c.save(os.path.join(IMG, f'{k}_{no:03d}_{side}.jpg'), quality=88)
    items.append({'k': k, 'chapter': int(k[1]), 'no': no, 'photo': n, 'rot': rot, 'score': max(s0, s180),
                  'L': os.path.join(IMG, f'{k}_{no:03d}_L.jpg').replace(os.sep, '/'),
                  'R': os.path.join(IMG, f'{k}_{no:03d}_R.jpg').replace(os.sep, '/')})
packs = []
for ch in (1, 2, 3):
    xs = [x for x in items if x['chapter'] == ch]
    for i in range(0, len(xs), PER):
        name = f'k{len(packs):02d}'
        json.dump({'pack': name, 'questions': xs[i:i + PER]}, open(os.path.join(PK, name + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        packs.append(name)
low = [(x['photo'], x['score']) for x in items if x['score'] < 300]
print('photos', len(items), 'rot180', sum(x['rot'] == 180 for x in items), 'packs', len(packs), 'low-text', low[:10])
