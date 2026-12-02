"""過去問の各問・各肢を、テキスト（基礎①・応用①〜③）の該当ページに対応付ける。

usage: python -I tools/map_refs.py <project_dir>
入力:  source/kako/*.json, source/text_pages/*.json
出力:  source/refs.json  {問題ID: {"q": {book: [頁...]}, "c": [[book, 頁]...肢ごと], "i": {"ア": [book, 頁]...}}}
方法:  文字2-gramの TF-IDF でページとの類似度を計算（OCRの誤字に強い）。
       応用編は科目で本と範囲を絞る（権利→応用①、業法→応用②、法令/税/免除→応用③の各範囲）。基礎①は全ページが対象。
"""
import json, os, re, sys, glob, math, collections

PJ = sys.argv[1]
TP = os.path.join(PJ, 'source', 'text_pages')
KK = os.path.join(PJ, 'source', 'kako')

SCOPE = {  # 科目 → 応用編の本と頁範囲（各本の p.3 以前は扉）
    '権利関係': ('oyo1', 4, 999), '宅建業法': ('oyo2', 4, 999),
    '法令上の制限': ('oyo3', 4, 117), '税・価格': ('oyo3', 118, 171), '免除科目': ('oyo3', 172, 999),
}

def norm(s):
    s = re.sub(r'[\s　]', '', s)
    s = re.sub(r'[A-ZＡ-Ｚa-zａ-ｚ]', 'Ａ', s)  # 人物記号（A・B…）は区別しない
    return s

def grams(s):
    s = norm(s)
    return [s[i:i + 2] for i in range(len(s) - 1) if not re.search(r'[0-9０-９、。，．・（）()「」\-ー=><]', s[i:i + 2])]

pages = []  # (book, page, Counter)
for b in ['kiso1', 'oyo1', 'oyo2', 'oyo3']:
    d = json.load(open(os.path.join(TP, f'{b}.json'), encoding='utf-8'))['pages']
    for p, v in d.items():
        g = collections.Counter(grams(v['text'] + '\n' + '\n'.join(v['heads']) * 2))
        if sum(g.values()) > 30: pages.append((b, int(p), g))
df = collections.Counter()
for _, _, g in pages: df.update(g.keys())
N = len(pages)
idf = {k: math.log(N / (1 + v)) + 1 for k, v in df.items()}

def vec(g):
    v = {k: (1 + math.log(c)) * idf.get(k, math.log(N) + 1) for k, c in g.items()}
    n = math.sqrt(sum(x * x for x in v.values())) or 1
    return {k: x / n for k, x in v.items()}

PV = [(b, p, vec(g)) for b, p, g in pages]
def cos(a, b):
    if len(a) > len(b): a, b = b, a
    return sum(x * b.get(k, 0) for k, x in a.items())

def best_pages(qv, book, lo=1, hi=999, k=3):
    sc = sorted(((cos(qv, v), p) for b, p, v in PV if b == book and lo <= p <= hi), reverse=True)
    return sc[:k]

out = {}
for f in sorted(glob.glob(os.path.join(KK, '*.json'))):
    ex = json.load(open(f, encoding='utf-8'))
    for q in ex['questions']:
        book, lo, hi = SCOPE[q['subject']]
        stem = q['stem']
        whole = stem + ''.join(i['text'] for i in q['items']) + ''.join(q['choices'] if not q['items'] else [])
        qv = vec(collections.Counter(grams(whole)))
        refs = {}
        for bk, l, h in ((book, lo, hi), ('kiso1', 22, 999)):  # 基礎①の p.21 以前は目次・前付け
            top = best_pages(qv, bk, l, h, 4)
            if not top or top[0][0] < 0.06: continue
            keep = sorted({p for s, p in top if s >= top[0][0] * 0.8})
            refs[bk] = keep
        # 肢・記述ごと（問題文を少し混ぜて文脈を持たせる）
        sv = collections.Counter(grams(stem))
        def stmt_ref(text):
            g = collections.Counter(grams(text))
            for k2, c in sv.items(): g[k2] += c * 0.3
            v = vec(g)
            r = []
            for bk, l, h in ((book, lo, hi), ('kiso1', 22, 999)):
                top = best_pages(v, bk, l, h, 1)
                if top and top[0][0] >= 0.06: r.append([bk, top[0][1]])
            return r
        rec = {'q': refs}
        if q['items']:
            rec['i'] = {i['label']: stmt_ref(i['text']) for i in q['items']}
        else:
            rec['c'] = [stmt_ref(c) for c in q['choices']]
        out[q['id']] = rec
json.dump(out, open(os.path.join(PJ, 'source', 'refs.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('mapped', len(out), 'questions')
