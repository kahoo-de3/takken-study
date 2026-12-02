"""解説生成ワークフロー用の入力パックを作る（1パック＝約16問＋関連するテキスト頁の本文）。

usage: python -I tools/make_packs.py <project_dir> [batch_size]
出力: source/wf/packs/b{NN}.json, source/wf/packs/_index.json（パック一覧と各問の整合チェック用の期待値）
"""
import json, os, re, sys, glob, collections

PJ = sys.argv[1]
BS = int(sys.argv[2]) if len(sys.argv) > 2 else 16
S = lambda *p: os.path.join(PJ, 'source', *p)
OUT = S('wf', 'packs'); os.makedirs(OUT, exist_ok=True)

qs = json.load(open(os.path.join(PJ, 'docs', 'data', 'questions.json'), encoding='utf-8'))
exams = {e['id']: e for e in qs['exams']}
done = set()
for f in glob.glob(S('expl', '*.json')):
    done |= set(json.load(open(f, encoding='utf-8')).keys())
tp = {b: json.load(open(S('text_pages', f'{b}.json'), encoding='utf-8'))['pages'] for b in ['kiso1', 'oyo1', 'oyo2', 'oyo3']}
toc = json.load(open(S('toc.json'), encoding='utf-8'))
def section_of(b, p):
    cur = ''
    for sp, t in toc[b]:
        if sp <= p: cur = t
    return cur

KANSU = {'一つ': 1, '二つ': 2, '三つ': 3, '四つ': 4, '五つ': 5, 'なし': 0}
def is_neg(stem):
    if re.search(r'違反しないもの|違反するおそれのないもの|誤りでないもの', stem): return False
    return bool(re.search(r'(誤っている|誤りである|正しくない|不適当な|不適切な|適切でない|違反する|規定されていない)もの', stem))

def expectation(q):
    """公式の正解から、各肢/各記述の正誤（ok）の期待値を作る。判定できない形式は None"""
    a = q['answer'] or []
    if len(a) != 1: return None
    a0 = a[0]; pol = q['polarity']; neg = is_neg(q['stem'])
    if pol in ('pos', 'neg') and not q['items']:
        return {'type': 'choices', 'ok': [(i + 1 == a0) != neg for i in range(4)]}
    if pol == 'combo' and q['items'] and '全て掲げた' not in q['stem']:
        labs = set(re.findall(r'[アイウエオ]', q['choices'][a0 - 1]))
        return {'type': 'items', 'ok': {i['label']: (i['label'] in labs) != neg for i in q['items']}}
    if pol == 'count' and q['items']:
        k = KANSU.get(q['choices'][a0 - 1].strip())
        if k is None: return None
        return {'type': 'count', 'n_ok': (len(q['items']) - k) if neg else k}
    return None

todo = [q for q in qs['questions'] if q['id'] not in done]
APPLIED = {'権利関係': 'oyo1', '宅建業法': 'oyo2', '法令上の制限': 'oyo3', '税・価格': 'oyo3', '免除科目': 'oyo3'}
def sortkey(q):
    b = APPLIED[q['subject']]
    ps = q['refs'].get(b) or [999]
    return (b, min(ps), q['exam'], q['no'])
todo.sort(key=sortkey)

index = {'batches': [], 'expect': {}}
for bi in range(0, len(todo), BS):
    chunk = todo[bi:bi + BS]
    want = collections.defaultdict(set)
    items = []
    for q in chunk:
        cand = collections.defaultdict(set)
        for b, ps in q['refs'].items():
            for p in ps: cand[b].add(p)
        for r in (q.get('cref') or []) + list((q.get('iref') or {}).values()):
            for b, p in r: cand[b].add(p)
        for b, ps in cand.items():
            for p in ps:
                for d in ((-1, 0, 1) if b != 'kiso1' else (0, 1)):
                    if str(p + d) in tp[b]: want[b].add(p + d)
        e = expectation(q)
        index['expect'][q['id']] = e
        items.append({'id': q['id'], 'exam': exams[q['exam']]['label'], 'no': q['no'], 'subject': q['subject'],
                      'ocr_source': q['exam'] < 'R5' and q['exam'].startswith('H') or q['exam'] in ('R1', 'R2-1', 'R2-2', 'R3-1', 'R3-2', 'R4'),
                      'stem': q['stem'], 'items': q['items'], 'choices': q['choices'], 'official_answer': q['answer'],
                      'candidate_pages': {b: sorted(ps) for b, ps in cand.items()}})
    # 頁が多すぎる場合は候補頁（前後頁を除く）を優先して上限40頁
    pages = {}
    flat = sorted(((b, p) for b, ps in want.items() for p in ps), key=lambda x: (x[0], x[1]))
    if len(flat) > 40:
        core = {(b, p) for q in items for b, ps in q['candidate_pages'].items() for p in ps}
        flat = [x for x in flat if x in core][:40]
    for b, p in flat:
        pages.setdefault(b, {})[str(p)] = {'section': section_of(b, p), 'text': tp[b][str(p)]['text']}
    name = f'b{bi // BS:02d}'
    json.dump({'batch': name, 'questions': items, 'textbook_pages': pages}, open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    index['batches'].append({'name': name, 'path': os.path.join(OUT, name + '.json').replace('\\', '/'), 'ids': [q['id'] for q in items],
                             'subjects': sorted({q['subject'] for q in items}), 'n_pages': len(flat)})
json.dump(index, open(os.path.join(OUT, '_index.json'), 'w', encoding='utf-8'), ensure_ascii=False)
sizes = [os.path.getsize(os.path.join(OUT, b['name'] + '.json')) for b in index['batches']]
print('questions', len(todo), 'batches', len(index['batches']), 'pack KB min/max', min(sizes) // 1024, max(sizes) // 1024,
      'expect types', collections.Counter((e or {}).get('type', 'none') for e in index['expect'].values()))
