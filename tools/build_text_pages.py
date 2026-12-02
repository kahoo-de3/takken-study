"""テキスト写真のOCR結果から「本・ページ番号ごとの本文」を組み立てる。

usage: python -I tools/build_text_pages.py <project_dir>
入力:  source/ocr_text/<book>_<開始頁>_<写真番号>_r<回転>.json（写真1枚＝見開き2ページ。回転は0/90/180/270を試したもの）
出力:  source/text_pages/<book>.json  {"pages": {"22": {"text": 本文, "heads": [見出し候補], "photo": 写真ID, "side": "L"|"R"}}}
       source/text_pages/_report.txt  ページ番号の検出状況
ページ番号の決め方: 見開きの左右それぞれの下端/上端にある 1〜3 桁の数字を候補にし、
左=偶数・右=奇数、写真の順に単調増加、という制約で決める。見つからない写真は前後から補間する。
"""
import json, os, re, sys, glob, statistics, collections

PJ = sys.argv[1]
SRC = os.path.join(PJ, 'source', 'ocr_text')
OUT = os.path.join(PJ, 'source', 'text_pages')
CORNER = os.path.join(PJ, 'source', 'ocr_corner')
# 元PDFのファイル名にあるページ範囲（book, 開始頁）→（開始頁, 終了頁）
RANGE = {('kiso1', 1): (1, 41), ('kiso1', 42): (42, 99), ('kiso1', 100): (100, 143), ('kiso1', 144): (144, 225),
         ('oyo1', 1): (1, 71), ('oyo1', 72): (72, 159), ('oyo1', 160): (160, 227),
         ('oyo2', 4): (4, 77), ('oyo2', 78): (78, 158),
         ('oyo3', 4): (4, 71), ('oyo3', 72): (72, 133), ('oyo3', 134): (134, 205)}
os.makedirs(OUT, exist_ok=True)
NONASCII = r'[^\x00-\x7f]'

def unspace(s):
    s = re.sub(rf'(?<={NONASCII}) +', '', s)
    s = re.sub(rf' +(?={NONASCII})', '', s)
    s = re.sub(r'(?<=\d) (?=[\d.,])|(?<=[.,]) (?=\d)', '', s)
    return s.strip()

def hira(lines):
    return len(re.findall(r'[ぁ-ん]', ''.join(l['t'] for l in lines)))

# 写真ごとに最も文字が読めた回転を採用
photos = collections.defaultdict(dict)
for f in glob.glob(os.path.join(SRC, '*.json')):
    n = os.path.basename(f)[:-5]
    base, rot = n.rsplit('_r', 1)
    photos[base][int(rot)] = f
best = {}
for base, rs in photos.items():
    cand = []
    for r, f in rs.items():
        d = json.load(open(f, encoding='utf-8-sig'))
        cand.append((hira(d['lines']), r, d))
    cand.sort(key=lambda x: -x[0])
    best[base] = cand[0]

def split_x(d):
    """見開きの綴じ目（左右ページの境目）の x を探す：中央付近で行が最もまたがない位置"""
    W = d['w']; ls = d['lines']
    bestx, bestc = W // 2, 10 ** 9
    for x in range(int(W * 0.36), int(W * 0.64), 10):
        c = sum(1 for l in ls if l['x'] < x < l['x'] + l['w'])
        if c < bestc: bestc, bestx = c, x
    return bestx

def page_num_candidates(lines, H, side):
    out = []
    for l in lines:
        t = unspace(l['t'])
        if re.fullmatch(r'\d{1,3}', t) and (l['y'] > H * 0.80 or l['y'] < H * 0.12):
            out.append((int(t), l))
    return out

report = []
books = collections.defaultdict(list)
for base in sorted(best):
    book, start, idx = base.split('_')
    books[book].append((int(start), int(idx), base))

for book, items in books.items():
    items.sort()
    rows = []
    for start, idx, base in items:
        score, rot, d = best[base]
        sx = split_x(d)
        L = [l for l in d['lines'] if l['x'] + l['w'] / 2 < sx]
        R = [l for l in d['lines'] if l['x'] + l['w'] / 2 >= sx]
        cl = [n for n, _ in page_num_candidates(L, d['h'], 'L')]
        cr = [n for n, _ in page_num_candidates(R, d['h'], 'R')]
        # 隅を拡大して読み直した結果（source/ocr_corner）があれば候補に加える
        for tag in ('bot', 'top'):
            cf = os.path.join(CORNER, f'{base}_r{rot}_{tag}.json')
            if not os.path.exists(cf): continue
            for l in json.load(open(cf, encoding='utf-8-sig'))['lines']:
                t = unspace(l['t'])
                if re.fullmatch(r'\d{1,3}', t):
                    (cl if (l['x'] + l['w'] / 2) / 1.8 < sx else cr).append(int(t))
        rows.append({'base': base, 'start': start, 'score': score, 'rot': rot, 'L': L, 'R': R, 'cl': cl, 'cr': cr, 'h': d['h']})
    # 左ページ番号 p（偶数）を、写真の並び全体で最も矛盾が少なくなるよう決める（動的計画法）
    #   候補に一致 → 加点 / 前の写真の +2 → 自然 / 飛び → 小減点 / 同じ・逆戻り → 大減点
    for r in rows:
        lo, hi = RANGE[(book, r['start'])]
        sc = collections.Counter()
        for n in r['cl']:
            if n % 2 == 0 and lo - 2 <= n <= hi: sc[n] += 1
        for n in r['cr']:
            if n % 2 == 1 and lo - 2 <= n <= hi + 1: sc[n - 1] += 1
        for n in list(sc):
            if n in [x for x in r['cl']] and n + 1 in r['cr']: sc[n] += 2
        r['sc'] = sc
        r['opts'] = list(range(lo - lo % 2 - 2, hi + 2, 2))
    INF = 1e9
    dp = [dict() for _ in rows]
    for i, r in enumerate(rows):
        for p in r['opts']:
            emit = -3.0 * r['sc'].get(p, 0)
            if i == 0 or rows[i - 1]['start'] != r['start']:
                lo = RANGE[(book, r['start'])][0]
                base_cost = abs(p - (lo - lo % 2)) * 0.25
                prevbest = (min(dp[i - 1].values(), key=lambda x: x[0])[0] if i else 0)
                dp[i][p] = (prevbest + base_cost + emit, None)
                continue
            best_prev = (INF, None)
            for q, (c, _) in dp[i - 1].items():
                dlt = p - q
                tr = 0 if dlt == 2 else (dlt - 2) * 0.5 if dlt > 2 else 2.5 if dlt == 0 else 8
                if c + tr < best_prev[0]: best_prev = (c + tr, q)
            dp[i][p] = (best_prev[0] + emit, best_prev[1])
    # 復元
    p = min(dp[-1], key=lambda k: dp[-1][k][0])
    for i in range(len(rows) - 1, -1, -1):
        rows[i]['p'] = p
        rows[i]['found'] = rows[i]['sc'].get(p, 0) > 0
        prevp = dp[i][p][1]
        if prevp is None and i > 0:
            prevp = min(dp[i - 1], key=lambda k: dp[i - 1][k][0])
        p = prevp
    pages = {}
    for r in rows:
        for side, ls, pno in (('L', r['L'], r['p']), ('R', r['R'], r['p'] + 1)):
            if not ls: continue
            hs = [l['h'] for l in ls]
            hmed = statistics.median(hs)
            ls2 = sorted([l for l in ls if l['h'] >= 0.6 * hmed], key=lambda l: (round(l['y'] / (hmed * 0.8)), l['x']))
            body = [unspace(l['t']) for l in ls2 if not re.fullmatch(r'\d{1,3}', unspace(l['t']))]
            heads = [unspace(l['t']) for l in ls2 if l['h'] >= 1.45 * hmed and len(unspace(l['t'])) >= 3]
            big = [[unspace(l['t']), round(l['h'] / hmed, 2), round(l['y'] / r['h'], 3)] for l in ls2
                   if l['h'] >= 1.9 * hmed and len(unspace(l['t'])) >= 2]
            key = str(pno)
            if key in pages and len(pages[key]['text']) > len(''.join(body)): continue
            pages[key] = {'text': '\n'.join(body), 'heads': heads[:8], 'big': big[:8], 'photo': r['base'], 'side': side,
                          'quality': r['score'], 'pnum_found': r['found']}
    json.dump({'book': book, 'pages': dict(sorted(pages.items(), key=lambda kv: int(kv[0])))},
              open(os.path.join(OUT, f'{book}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    nums = sorted(int(k) for k in pages)
    found = sum(1 for r in rows if r['found'])
    missing = [n for n in range(nums[0], nums[-1] + 1) if str(n) not in pages]
    report.append(f'{book}: 写真{len(rows)}枚 ページ番号検出{found}枚 ページ{nums[0]}〜{nums[-1]}（{len(pages)}頁） 欠番{missing}')
    for r in rows:
        report.append(f"  {r['base']} rot={r['rot']} hira={r['score']} p={r['p']}-{r['p'] + 1} {'検出' if r['found'] else '推定'} candL={r['cl'][:4]} candR={r['cr'][:4]}")
open(os.path.join(OUT, '_report.txt'), 'w', encoding='utf-8').write('\n'.join(report))
print('\n'.join(l for l in report if not l.startswith('  ')))
