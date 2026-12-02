"""アプリ用データ（docs/data/*.json）を組み立てる。

usage: python -I tools/build_data.py <project_dir>
入力:  source/kako/*.json（過去問）, source/refs.json（テキスト頁との対応）, source/text_pages/*.json（頁と見出し）,
       source/law.json（法改正フラグ・任意）, source/expl/*.json（解説・任意）, source/textq.json（テキストの○×問題・任意）
出力:  docs/data/books.json, docs/data/questions.json, docs/data/textq.json
※ docs/data/ は著作物（過去問・テキスト由来）を含むため .gitignore 済み。公開時は非公開の置き場所から読み込む。
"""
import json, os, re, sys, glob

PJ = sys.argv[1]
S = lambda *p: os.path.join(PJ, 'source', *p)
OUT = os.path.join(PJ, 'docs', 'data')
os.makedirs(OUT, exist_ok=True)

BOOKS = [
    ('kiso1', '基礎編（1冊目の教科書）', '基礎'),
    ('oyo1', '応用編① 権利関係', '応用①'),
    ('oyo2', '応用編② 宅建業法', '応用②'),
    ('oyo3', '応用編③ 法令上の制限・税・価格・免除科目', '応用③'),
]

def clean_title(t):
    t = re.sub(r'^[\s、。,.・\-ー~〜一冖:：;()（）0-9０-９①-⑳⑩◎●■□]+', '', t)
    t = re.sub(r'[\s,，。]+$', '', t)
    if len(t) < 3 or re.search(r'[0=＝><]|宅建業法$|権利関係$|法令上の制限$', t): return ''
    return t[:26]

def section_titles(book, pages):
    """節の開始ページとタイトルを推定する"""
    starts = {}
    for p, v in pages.items():
        big = v.get('big', [])
        if book != 'kiso1':
            if not re.search(r'神問題集', v['text']): continue
            cand = sorted([b for b in big if b[2] < 0.45], key=lambda b: -b[1])
        else:
            cand = [b for b in big if b[2] < 0.3 and 2.1 <= b[1] <= 5.0]
        for t, h, y in cand:
            ct = clean_title(t)
            if ct and not re.search(r'物件を|を始める|を締結する|営業活動|重要事項説明書$', ct):
                starts[int(p)] = ct; break
    return starts

books_out = []
for bid, label, short in BOOKS:
    pages = json.load(open(S('text_pages', f'{bid}.json'), encoding='utf-8'))['pages']
    toc = json.load(open(S('toc.json'), encoding='utf-8')) if os.path.exists(S('toc.json')) else {}
    starts = {p: t for p, t in toc[bid]} if bid in toc else section_titles(bid, pages)
    nums = sorted(int(p) for p in pages)
    lo, hi = nums[0], nums[-1]
    cur, plist = '', []
    for p in range(lo, hi + 1):
        if p in starts: cur = starts[p]
        e = {'p': p}
        if cur: e['s'] = cur
        if p in starts: e['start'] = 1
        if str(p) not in pages: e['missing'] = 1
        plist.append(e)
    books_out.append({'id': bid, 'label': label, 'short': short, 'pages': plist, 'sections': len(starts)})
json.dump({'books': books_out}, open(os.path.join(OUT, 'books.json'), 'w', encoding='utf-8'), ensure_ascii=False)

refs = json.load(open(S('refs.json'), encoding='utf-8'))
law = json.load(open(S('law.json'), encoding='utf-8')) if os.path.exists(S('law.json')) else {}
expl = {}
for f in glob.glob(S('expl', '*.json')):
    expl.update(json.load(open(f, encoding='utf-8')))

def polarity(q):
    s = q['stem']
    if re.search(r'いくつあるか', s): return 'count'
    if re.search(r'組み?合わ?せ|全て掲げた', s): return 'combo'
    if re.search(r'違反しないもの|違反するおそれのないもの|誤りでないもの', s): return 'pos'
    if re.search(r'(誤っている|誤りである|正しくない|不適当な|不適切な|適切でない|違反する|規定されていない)もの', s): return 'neg'
    return 'pos'

fixes = json.load(open(S('wf', 'fixes.json'), encoding='utf-8')) if os.path.exists(S('wf', 'fixes.json')) else {}
cite_fix = json.load(open(S('cite_fix.json'), encoding='utf-8')) if os.path.exists(S('cite_fix.json')) else {}
def apply_fix(q):
    """解説ワークフローが見つけた OCR 誤りの修正を当てる（形が合うものだけ）"""
    fx = fixes.get(q['id'])
    if not fx: return q
    q = dict(q)
    if isinstance(fx.get('stem'), str) and len(fx['stem']) >= 10: q['stem'] = fx['stem']
    if isinstance(fx.get('choices'), list) and len(fx['choices']) == len(q['choices']) and all(isinstance(c, str) and c for c in fx['choices']):
        q['choices'] = fx['choices']
    if isinstance(fx.get('items'), list) and fx['items'] and all(i.get('text') for i in fx['items']):
        labs = [i['label'] for i in q['items']]
        if not labs or [i['label'] for i in fx['items']] == labs or len(fx['items']) >= len(labs):
            q['items'] = [{'label': i['label'], 'text': i['text']} for i in fx['items']]
    return q

exams, qs = [], []
for f in sorted(glob.glob(S('kako', '*.json')), key=lambda f: json.load(open(f, encoding='utf-8'))['year'] * 10 + (2 if f.endswith('-2.json') else 1)):
    ex = json.load(open(f, encoding='utf-8'))
    exams.append({'id': ex['id'], 'label': ex['label'], 'year': ex['year'], 'pass_line': ex['pass_line']})
    for q in ex['questions']:
        q = apply_fix(q)
        r = refs.get(q['id'], {})
        o = {'id': q['id'], 'exam': ex['id'], 'no': q['no'], 'subject': q['subject'], 'stem': q['stem'],
             'items': q['items'], 'choices': q['choices'], 'answer': q['answer'], 'polarity': polarity(q),
             'refs': r.get('q', {})}
        if 'c' in r: o['cref'] = r['c']
        if 'i' in r: o['iref'] = r['i']
        if q['id'] in law: o['law'] = law[q['id']]
        if q['id'] in expl:
            o['expl'] = expl[q['id']]
            cf = cite_fix.get(q['id'])
            if cf:  # 点検で不適切と判断した引用頁を外す（source/cite_fix.json）
                rm = [tuple(x) for x in cf.get('remove', [])]
                ex2 = json.loads(json.dumps(o['expl']))
                for e in (ex2.get('choices') or []) + (ex2.get('items') or []):
                    e['cite'] = [c for c in e.get('cite', []) if tuple(c) not in rm]
                o['expl'] = ex2
        qs.append(o)
# ---------- 出題頻度：テキストの各頁の内容が過去何回の試験で出題されたか ----------
# 解説の引用頁（エージェントが本文を確認した頁）を使う。1回の試験で何問出ても1回と数える
import collections
page_exams = collections.defaultdict(set)
for o in qs:
    cp = collections.defaultdict(set)
    ex = o.get('expl') or {}
    for e in (ex.get('choices') or []) + (ex.get('items') or []):
        for b, p in e.get('cite', []):
            page_exams[(b, p)].add(o['exam']); cp[b].add(p)
    if cp: o['cp'] = {b: sorted(ps) for b, ps in cp.items()}
toc_all = json.load(open(S('toc.json'), encoding='utf-8'))
for bk in books_out:
    starts = sorted(sp for sp, _ in toc_all.get(bk['id'], []))
    sec_of = lambda p: max([x for x in starts if x <= p] or [0])
    sec_exams = collections.defaultdict(set)
    for (b, p), es in page_exams.items():
        if b == bk['id']: sec_exams[sec_of(p)] |= es
    for e in bk['pages']:
        f = len(page_exams.get((bk['id'], e['p']), ()))
        if f: e['f'] = f
        sf = len(sec_exams.get(sec_of(e['p']), ()))
        if sf: e['sf'] = sf
json.dump({'books': books_out, 'n_exams': len(exams)}, open(os.path.join(OUT, 'books.json'), 'w', encoding='utf-8'), ensure_ascii=False)
json.dump({'exams': exams, 'questions': qs}, open(os.path.join(OUT, 'questions.json'), 'w', encoding='utf-8'), ensure_ascii=False)

kami = json.load(open(S('kami.json'), encoding='utf-8')) if os.path.exists(S('kami.json')) else {'questions': []}
for k in kami['questions']: k.pop('map', None)
json.dump(kami, open(os.path.join(OUT, 'kami.json'), 'w', encoding='utf-8'), ensure_ascii=False)
tq = json.load(open(S('textq.json'), encoding='utf-8')) if os.path.exists(S('textq.json')) else {'questions': []}
json.dump(tq, open(os.path.join(OUT, 'textq.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('books', [(b['id'], len(b['pages']), b['sections']) for b in books_out], 'questions', len(qs),
      'expl', sum(1 for q in qs if 'expl' in q), 'textq', len(tq['questions']), 'kami', len(kami['questions']))
