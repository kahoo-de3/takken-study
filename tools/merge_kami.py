"""問題集（神問題集）の書き起こし結果を取り込み、テキストの頁と対応付けて source/kami.json を作る。

usage: python -I tools/merge_kami.py <project_dir> <workflow_transcript_dir>
対応付け:
  1. 応用編の各節にある「神問題集 第○章・問A〜B」の参照（OCR）→ その節の範囲
  2. 参照のない問題 → 前後の参照つき問題の節にはさまれた範囲
  3. 範囲の中で、問題文＋解説と最も似ている頁（文字2-gram TF-IDF）を最大3頁
  4. 基礎編は全頁（p.22〜）から最も似ている頁を最大2頁
"""
import json, os, re, sys, glob, math, collections

PJ, WD = sys.argv[1], sys.argv[2]
S = lambda *p: os.path.join(PJ, 'source', *p)
BOOK = {1: 'oyo1', 2: 'oyo2', 3: 'oyo3'}
MAXNO = {1: 99, 2: 111, 3: 122}

def outputs(d):
    got = {}
    jp = os.path.join(d, 'journal.jsonl')
    if os.path.exists(jp):
        for ln in open(jp, encoding='utf-8'):
            try: e = json.loads(ln)
            except Exception: continue
            v = e.get('result')
            if isinstance(v, dict) and 'questions' in v: got[e.get('agentId') or e.get('key')] = v
    for f in glob.glob(os.path.join(d, 'agent-*.jsonl')):
        aid = os.path.basename(f)[6:-6]
        if aid in got: continue
        last = None
        for ln in open(f, encoding='utf-8'):
            if 'StructuredOutput' not in ln: continue
            try: e = json.loads(ln)
            except Exception: continue
            c = (e.get('message') or {}).get('content')
            for x in c if isinstance(c, list) else []:
                if x.get('type') == 'tool_use' and x.get('name') == 'StructuredOutput': last = x.get('input')
        if isinstance(last, dict): got[aid] = last
    return list(got.values())

# ---------- テキスト頁のベクトル ----------
def norm(s):
    s = re.sub(r'[\s　]', '', s)
    return re.sub(r'[A-ZＡ-Ｚa-zａ-ｚ]', 'Ａ', s)
def grams(s):
    s = norm(s)
    return [s[i:i + 2] for i in range(len(s) - 1) if not re.search(r'[0-9０-９、。，．・（）()「」\-ー=><]', s[i:i + 2])]
tp = {b: json.load(open(S('text_pages', f'{b}.json'), encoding='utf-8'))['pages'] for b in ['kiso1', 'oyo1', 'oyo2', 'oyo3']}
pages = [(b, int(p), collections.Counter(grams(v['text'] + '\n' + '\n'.join(v.get('heads', [])) * 2))) for b in tp for p, v in tp[b].items()]
pages = [x for x in pages if sum(x[2].values()) > 30]
df = collections.Counter(); [df.update(g.keys()) for _, _, g in pages]
N = len(pages); idf = {k: math.log(N / (1 + v)) + 1 for k, v in df.items()}
def vec(g):
    v = {k: (1 + math.log(c)) * idf.get(k, math.log(N) + 1) for k, c in g.items()}
    n = math.sqrt(sum(x * x for x in v.values())) or 1
    return {k: x / n for k, x in v.items()}
PV = [(b, p, vec(g)) for b, p, g in pages]
# 「○×で答えましょう」の頁は問題文と似やすいので、本文の頁を優先する
QUIZ = {(b, int(p)) for b in tp for p, v in tp[b].items() if re.search(r'答え(まし|ま0|まい)|解答と解説', v['text'])}
def cos(a, b):
    if len(a) > len(b): a, b = b, a
    return sum(x * b.get(k, 0) for k, x in a.items())
def best(qv, book, lo, hi, k, rel=0.78):
    sc = sorted(((cos(qv, v) * (0.6 if (b, p) in QUIZ else 1), p) for b, p, v in PV if b == book and lo <= p <= hi), reverse=True)
    if not sc or sc[0][0] < 0.05: return []
    return sorted(p for s, p in sc[:k] if s >= sc[0][0] * rel)

# ---------- 参照（神問題集 第○章・問○）と節の範囲 ----------
toc = json.load(open(S('toc.json'), encoding='utf-8'))
def section_range(book, p):
    starts = sorted(s for s, _ in toc[book])
    lo = max([s for s in starts if s <= p] or [starts[0]])
    nxt = [s for s in starts if s > lo]
    hi = (nxt[0] - 1) if nxt else max(int(x) for x in tp[book])
    return lo, hi
explicit = {}  # (chapter, no) -> (book, lo, hi)
for ch, book in BOOK.items():
    refs = []
    for p, v in tp[book].items():
        for m in re.finditer(r'神?問題集\s*第?\s*[0-9０-９]\s*章?\s*[・･.]?\s*問\s*([0-9OoＯ０-９ ,、~〜\-ー]+)', v['text']):
            refs.append((int(p), m.group(1)))
    refs.sort()
    for i, (p, t) in enumerate(refs):
        t = t.translate(str.maketrans('OoＯ０１２３４５６７８９', '000' + '0123456789')).replace(' ', '')
        lo, hi = section_range(book, p)
        nums = set()
        for part in re.split(r'[、,]', t):
            m = re.match(r'^(\d+)(?:[~〜\-ー](\d*))?$', part)
            if not m: continue
            a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else (a if '~' not in part and '〜' not in part else None)
            while a > MAXNO[ch]: a //= 10
            if b is None:  # 「問1〜」のように終わりが読めない → 次の参照の最小番号の手前まで
                later = [int(re.match(r'\d+', r[1].replace(' ', '')).group()) for r in refs[i + 1:] if re.match(r'\d+', r[1].replace(' ', ''))]
                b = (min(later) - 1) if later else a
            while b > MAXNO[ch]: b //= 10
            nums |= set(range(a, max(a, b) + 1))
        for n in nums: explicit[(ch, n)] = (book, lo, hi)

# ---------- 写真の見切れで欠けた字の補い（解説と文脈で確定できるものだけ） ----------
FILL = {(3, 33): {'stem': ['正'], 'choices': [['な'], ['は、'], ['準'], []]}}
def apply_fill(key, q):
    f = FILL.get(key)
    if not f: return q
    for ch in f.get('stem', []): q['stem'] = q['stem'].replace('〓', ch, 1)
    for i, fills in enumerate(f.get('choices', [])):
        for ch in fills: q['choices'][i] = q['choices'][i].replace('〓', ch, 1)
    q['readable'] = True; q.pop('unreadable_note', None)
    return q

# ---------- 取り込み ----------
qs = {}
for o in outputs(WD):
    for q in o.get('questions', []):
        if not isinstance(q.get('no'), int) or q.get('chapter') not in (1, 2, 3): continue
        qs[(q['chapter'], q['no'])] = apply_fill((q['chapter'], q['no']), q)
# 撮り直し写真からの手入力（source/kami_manual.json）で上書き・補足
mp = S('kami_manual.json')
if os.path.exists(mp):
    for key, m in json.load(open(mp, encoding='utf-8')).items():
        ch, no = map(int, key.split('-'))
        if m.get('_patch'):
            q = qs.get((ch, no), {})
            for k, v in m.items():
                if k == '_mini_expl':
                    for idx, e in v.items(): q['mini'][int(idx)]['expl'] = e
                elif not k.startswith('_'): q[k] = v
            q['readable'] = True; q.pop('unreadable_note', None)
            qs[(ch, no)] = q
        else:
            qs[(ch, no)] = m
# ---------- 問題集のテーマ名 → テキストの節（toc.json の節名）----------
THEME_SECTIONS = {
    '条件': ['契約・意思表示'], '債務不履行・解除・危険負担': ['債務不履行・危険負担'], '契約不適合責任': ['契約不適合責任（担保責任）'],
    '借地借家法（借家）': ['借地借家法（借家）'], '借地借家法(借家)': ['借地借家法（借家）'],
    '借地借家法（借地）': ['借地借家法（借地）'], '借地借家法(借地)': ['借地借家法（借地）'],
    '地役権': ['民法その他'], '占有権': ['民法その他'], '贈与': ['民法その他'], '留置権': ['担保物権'],
    '宅地建物取引業とは': ['宅地建物取引業'], '事務所の設置': ['事務所の設置（5点セット）'], '免許': ['宅建業の免許'],
    '保証金総合': ['営業保証金', '保証協会・弁済業務保証金'], '重要事項の説明': ['重要事項の説明（35条書面）'],
    '37条書面（契約書）': ['37条書面'], '35条・37条総合': ['重要事項の説明（35条書面）', '37条書面'],
    '自ら売主・8種制限・クーリング・オフ': ['自ら売主・8種制限'], '手付金等の保全措置': ['自ら売主・8種制限'],
    '損害賠償の予定の制限': ['自ら売主・8種制限'], '自己所有に属さない物件の契約締結制限': ['自ら売主・8種制限'],
    '担保責任の特約の制限': ['自ら売主・8種制限'], '自ら売主総合': ['自ら売主・8種制限'], '報酬額の規制': ['報酬額の制限'],
    '都市計画の全体像': ['都市計画法'], '開発行為の規制等': ['開発許可制度'], '都市計画総合・都市計画制限等': ['都市計画法', '開発許可制度'],
    '建築確認': ['建築基準法'], '単体規定': ['建築基準法'], '用途規制': ['建築基準法'], '建蔽率・容積率': ['建築基準法'],
    '高さ制限': ['建築基準法'], '道路規制': ['建築基準法'], '防火・準防火地域': ['建築基準法'], '建築協定': ['建築基準法'],
    '建築基準法総合': ['建築基準法'], '盛土規制法': ['宅地造成及び特定盛土等規制法'], '所得税': ['所得税（譲渡所得）'],
    '不動産鑑定評価基準': ['不動産鑑定評価'],
    '免除科目①：住宅金融支援機構法': ['住宅金融支援機構法'], '免除科目②：不当景品類及び不当表示防止法': ['景品表示法（公正競争規約）'],
    '免除科目③：土地': ['土地'], '免除科目④：建物': ['建物'],
}
def section_bounds(book):
    starts = sorted(toc[book])
    last = max(int(x) for x in tp[book])
    return {t: (s, (starts[i + 1][0] - 1) if i + 1 < len(starts) else last) for i, (s, t) in enumerate(starts)}
SEC = {b: section_bounds(b) for b in ('oyo1', 'oyo2', 'oyo3')}
def theme_window(book, theme):
    th = re.sub(r'\s', '', theme)
    names = THEME_SECTIONS.get(th) or ([th] if th in SEC[book] else [])
    rng = [SEC[book][n] for n in names if n in SEC[book]]
    return (min(r[0] for r in rng), max(r[1] for r in rng)) if rng else None

# 基礎①の節の分野（目次の科目アイコンどおり）。問題集の基礎①への割り当ては同じ分野の節に限る
def kiso_subject(title):
    m = re.match(r'(\d)章(\d+|コラム)', title)
    if not m or m.group(2) == 'コラム': return None
    c, n = int(m.group(1)), int(m.group(2))
    if c == 2: return '権利関係' if n <= 4 or n in (22, 23) else '法令上の制限'
    if c == 5: return '宅建業法' if n == 1 else '税・価格'
    return '権利関係' if c == 7 else '宅建業法'
KISO = sorted(toc['kiso1'])
def kiso_sec_subject(p):
    s = [t for sp, t in KISO if sp <= p]
    return kiso_subject(s[-1]) if s else None

# 問題集のテーマ → 同じ内容を扱う基礎①の節（目次の「N章NN」）。基礎①に節のないテーマは載せない
R = lambda c, a, b: [f'{c}章{n:02d}' for n in range(a, b + 1)]
THEME_KISO = {
    '契約・意思表示': R(7, 1, 5), '制限行為能力者': ['7章06'], '時効': ['7章12'], '代理': R(7, 7, 11),
    '債務不履行・解除・危険負担': R(7, 13, 16), '契約不適合責任': ['6章08'], '相続': R(7, 25, 27), '物権変動': R(7, 17, 18),
    '不動産登記法': R(2, 1, 2), '抵当権・根抵当権': ['2章03'], '区分所有法': R(2, 22, 23), '賃貸借・使用貸借': R(7, 19, 22),
    '借地借家法（借家）': R(7, 19, 22) + ['7章24'], '借地借家法(借家)': R(7, 19, 22) + ['7章24'],
    '借地借家法（借地）': R(7, 23, 24), '借地借家法(借地)': R(7, 23, 24),
    '宅地建物取引業とは': ['1章01'], '事務所の設置': ['1章02'], '免許': R(1, 4, 5), '事務所以外の場所の規制': ['1章03'],
    '宅地建物取引士': R(1, 6, 7), '営業保証金': ['1章08'], '保証協会・弁済業務保証金': ['1章09'], '保証金総合': R(1, 8, 9),
    '媒介契約の規制': R(3, 1, 2), '重要事項の説明': ['5章01', '4章03'], '37条書面（契約書）': ['6章02'],
    '35条・37条総合': ['5章01', '6章02'], '広告などの諸規制': R(4, 1, 4), '自ら売主・8種制限・クーリング・オフ': R(6, 3, 4),
    '手付金等の保全措置': ['6章01', '6章06'], '損害賠償の予定の制限': ['6章05'], '自己所有に属さない物件の契約締結制限': ['6章07'],
    '担保責任の特約の制限': ['6章08'], '自ら売主総合': R(6, 3, 9), '住宅瑕疵担保履行法': ['6章10'], '報酬額の規制': R(3, 3, 5),
    '監督処分・罰則': R(6, 11, 12),
    '都市計画の全体像': R(2, 5, 7), '開発行為の規制等': R(2, 8, 11), '都市計画総合・都市計画制限等': R(2, 5, 12),
    '建築確認': ['2章18'], '単体規定': ['2章13'], '用途規制': ['2章06', '2章16'], '建蔽率・容積率': R(2, 14, 15),
    '高さ制限': ['2章16'], '道路規制': ['2章16'], '防火・準防火地域': ['2章17'], '建築協定': ['2章16'], '建築基準法総合': R(2, 13, 18),
    '国土利用計画法': ['2章19'], '農地法': ['2章20'], '土地区画整理法': R(2, 24, 25), '盛土規制法': ['2章21'],
    '不動産取得税': ['5章02'], '固定資産税': ['5章03'], '所得税': ['5章04'], '印紙税': ['5章05'], '登録免許税': ['5章06'],
    '地価公示': ['5章08'], '不動産鑑定評価基準': ['5章07'], '免除科目②：不当景品類及び不当表示防止法': ['4章01'],
}
KISO_PAGES = {}
for i, (sp, t) in enumerate(KISO):
    code = t[:4]
    end = (KISO[i + 1][0] - 1) if i + 1 < len(KISO) else 225
    KISO_PAGES[code] = list(range(sp, end + 1))

out = []
for (ch, no), q in sorted(qs.items()):
    book = BOOK[ch]
    text = ' '.join([q.get('theme', '') * 3, q.get('stem', ''), ' '.join(i['text'] for i in q.get('items', [])),
                     ' '.join(q.get('choices', [])), ' '.join(e['text'] for e in q.get('expl_choices', []) + q.get('expl_items', [])),
                     q.get('ken_point', '')])
    qv = vec(collections.Counter(grams(text)))
    tw = theme_window(book, q.get('theme', ''))
    if tw:
        lo, hi = tw; how = 'theme'
    elif (ch, no) in explicit:
        _, lo, hi = explicit[(ch, no)]; how = 'ref'
    else:
        prev = max([n for (c, n) in explicit if c == ch and n < no] or [0])
        nxt = min([n for (c, n) in explicit if c == ch and n > no] or [MAXNO[ch] + 1])
        lo = explicit[(ch, prev)][1] if prev else 4
        hi = explicit[(ch, nxt)][2] if nxt <= MAXNO[ch] else 999
        how = 'window'
    ps = best(qv, book, lo, hi, 3) or [lo]
    refs = {book: ps}
    p0 = ps[0]
    subject = {1: '権利関係', 2: '宅建業法'}.get(ch) or ('法令上の制限' if p0 <= 117 else '税・価格' if p0 <= 171 else '免除科目')
    # 基礎①：テーマに対応する基礎①の節（THEME_KISO）の中で最も似た頁。対応する節がないテーマは割り当てない
    codes = THEME_KISO.get(re.sub(r'\s', '', q.get('theme', '')), [])
    kcand = sorted({p for c in codes for p in KISO_PAGES.get(c, [])})
    if kcand:
        sc = sorted(((cos(qv, v), p) for b, p, v in PV if b == 'kiso1' and p in kcand), reverse=True)
        kp = sorted(p for s, p in sc[:2] if s >= sc[0][0] * 0.8) if sc else [kcand[0]]
        refs['kiso1'] = kp
    readable = q.get('readable', True)
    # 本問は読めて、一問一答の解説の末尾だけが見切れている問題は出題に使う
    if not readable and q.get('choices') and len(q['choices']) == 4 and q.get('answer') and re.search(r'一問一答', q.get('unreadable_note', ''))             and not re.search(r'ピンぼけ|判読不能', q.get('unreadable_note', '')):
        readable = True
    out.append({'id': f'k{ch}-{no:03d}', 'chapter': ch, 'no': no, 'subject': subject, 'readable': readable,
                'theme': q.get('theme', ''), 'importance': q.get('importance', 0), 'source': q.get('source', ''),
                'pages': q.get('book_pages', []), 'stem': q.get('stem', ''), 'items': q.get('items', []), 'choices': q.get('choices', []),
                'answer': q.get('answer', []), 'expl_choices': q.get('expl_choices', []), 'expl_items': q.get('expl_items', []),
                'ken': q.get('ken_point', ''), 'mini': q.get('mini', []), 'refs': refs, 'map': how,
                **({'unreadable_note': q['unreadable_note']} if q.get('unreadable_note') else {})})
json.dump({'questions': out}, open(S('kami.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
missing = [f'{c}-{n}' for c in (1, 2, 3) for n in range(1, MAXNO[c] + 1) if (c, n) not in qs]
bad = [x['id'] for x in out if not x['readable']]
print('questions', len(out), '| by ref', sum(x['map'] == 'ref' for x in out), '| window', sum(x['map'] == 'window' for x in out),
      '| unreadable', bad, '| not yet transcribed', len(missing), '| explicit refs', len(explicit))
