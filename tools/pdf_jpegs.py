"""PDF に埋め込まれた JPEG（/DCTDecode）画像をそのまま取り出す（外部ライブラリ不要）。
usage: python -I tools/pdf_jpegs.py <pdf> <out_dir> <prefix>
ページ順は /Kids の並び → 各ページの XObject 参照 → 画像オブジェクト、の順で解決する。"""
import re, sys, os, zlib
pdf, out, prefix = sys.argv[1:4]
data = open(pdf, 'rb').read()
objs = {}
for m in re.finditer(rb'(\d+)\s+0\s+obj\b', data):
    objs[int(m.group(1))] = m.end()
def obj_dict(n):
    s = objs[n]; e = data.find(b'endobj', s); return data[s:e]
def stream_bytes(n):
    body_start = objs[n]
    st = data.find(b'stream', body_start)
    st += 6
    if data[st:st + 2] == b'\r\n': st += 2
    elif data[st:st + 1] in (b'\n', b'\r'): st += 1
    head = data[body_start:st]
    m = re.search(rb'/Length\s+(\d+)(\s+0\s+R)?', head)
    if m and not m.group(2): ln = int(m.group(1))
    elif m:
        ln = int(re.search(rb'(\d+)', obj_dict(int(m.group(1)))).group(1))
    else:
        ln = data.find(b'endstream', st) - st
    return head, data[st:st + ln]
# ページ木をたどる
cat = re.search(rb'/Type\s*/Catalog.*?/Pages\s+(\d+)\s+0\s+R', data, re.S)
def pages_of(n):
    d = obj_dict(n)
    if re.search(rb'/Type\s*/Pages', d):
        kids = re.search(rb'/Kids\s*\[(.*?)\]', d, re.S).group(1)
        res = []
        for k in re.findall(rb'(\d+)\s+0\s+R', kids): res += pages_of(int(k))
        return res
    return [n]
pages = pages_of(int(cat.group(1)))
def xobjects(pn):
    d = obj_dict(pn)
    m = re.search(rb'/Resources\s+(\d+)\s+0\s+R', d)
    res = obj_dict(int(m.group(1))) if m else d
    m = re.search(rb'/XObject\s*(\d+)\s+0\s+R', res)
    xo = obj_dict(int(m.group(1))) if m else (re.search(rb'/XObject\s*<<(.*?)>>', res, re.S).group(1) if re.search(rb'/XObject\s*<<', res) else b'')
    return [int(x) for x in re.findall(rb'/\w+\s+(\d+)\s+0\s+R', xo)]
rot = []
n = 0
for i, pn in enumerate(pages):
    r = re.search(rb'/Rotate\s+(-?\d+)', obj_dict(pn))
    best = None
    for x in xobjects(pn):
        head, b = stream_bytes(x)
        if b'/DCTDecode' in head and b'/Image' in head:
            if best is None or len(b) > len(best): best = b
    if best is None: print('no jpeg on page', i); continue
    open(os.path.join(out, f'{prefix}_{i:02d}.jpg'), 'wb').write(best); n += 1
    rot.append(int(r.group(1)) if r else 0)
print(os.path.basename(pdf), 'pages', len(pages), 'jpegs', n, 'rotate', sorted(set(rot)))
