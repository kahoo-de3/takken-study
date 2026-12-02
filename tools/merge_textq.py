"""テキストの○×問題の書き起こし（ワークフロー結果）を source/textq.json に反映する。

usage: python -I tools/merge_textq.py <project_dir> <workflow_transcript_dir>
- 書き起こしがある問題枠はそれで置き換え、ない枠は OCR 版（unsure 付き）を残す
- 実行前の OCR 版は source/textq_ocr.json に退避する
"""
import json, os, sys, glob, shutil

PJ, WD = sys.argv[1], sys.argv[2]
S = lambda *p: os.path.join(PJ, 'source', *p)

def outputs(d):
    labels, got = {}, {}
    jp = os.path.join(d, 'journal.jsonl')
    if os.path.exists(jp):
        for ln in open(jp, encoding='utf-8'):
            try: e = json.loads(ln)
            except Exception: continue
            if e.get('agentId') and e.get('label'): labels[e['agentId']] = e['label']
            for k in ('result', 'output', 'value'):
                v = e.get(k)
                if isinstance(v, dict) and 'questions' in v: got[e.get('agentId') or e.get('label')] = v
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

def subj(book, p):
    if book == 'oyo1': return '権利関係'
    if book == 'oyo2': return '宅建業法'
    return '法令上の制限' if p <= 117 else '税・価格' if p <= 171 else '免除科目'

src = S('textq_ocr.json') if os.path.exists(S('textq_ocr.json')) else S('textq.json')
ocr = json.load(open(src, encoding='utf-8'))['questions']
if not os.path.exists(S('textq_ocr.json')): shutil.copy(S('textq.json'), S('textq_ocr.json'))
tr = {}
for o in outputs(WD):
    for q in o['questions']:
        if not q.get('q') or q.get('answer') not in ('o', 'x'): continue
        rid = f"{q['book']}-p{q['page']}-q{q['no']}"
        cite = [[q['book'], q['page']]] + ([[q['book'], q['answer_page']]] if q.get('answer_page') and q['answer_page'] != q['page'] else [])
        tr[rid] = {'id': rid, 'book': q['book'], 'page': q['page'], 'no': q['no'], 'subject': subj(q['book'], q['page']),
                   'kind': 'tf', 'q': q['q'].strip(), 'answer': q['answer'], 'expl': q['expl'].strip(), 'cite': cite, 'src': 'photo'}
covered_pages = {(r['book'], r['page']) for r in tr.values()}
out = list(tr.values()) + [r for r in ocr if (r['book'], r['page']) not in covered_pages and r['id'] not in tr]
out.sort(key=lambda r: (r['book'], r['page'], r['no']))
json.dump({'questions': out}, open(S('textq.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('transcribed', len(tr), '| kept OCR', len(out) - len(tr), '| usable', sum(1 for r in out if not r.get('unsure')))
