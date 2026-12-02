"""入力パック／テキスト頁を読みやすく表示する（ワークフローのエージェント用）。

usage:
  python -I tools/show_pack.py <pack.json> questions [ID ...] … パック内の問題を表示（ID指定でその問題だけ）
  python -I tools/show_pack.py result <ID> [<ID> ...]         … 生成済みの解説・法改正判定を表示
  python -I tools/show_pack.py <pack.json> pages              … パック同梱のテキスト頁（本文）を全件表示
  python -I tools/show_pack.py page <book> <頁> [<頁> ...]     … 任意のテキスト頁を表示（book: kiso1/oyo1/oyo2/oyo3）
  python -I tools/show_pack.py grep <book|all> <語>            … テキスト全頁から語を含む頁を探す（前後の文脈つき）
"""
import json, os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
PJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKNAME = {'kiso1': '基礎', 'oyo1': '応用①', 'oyo2': '応用②', 'oyo3': '応用③'}

def tp(b):
    return json.load(open(os.path.join(PJ, 'source', 'text_pages', f'{b}.json'), encoding='utf-8'))['pages']

a = sys.argv[1:]
if a[0] == 'page':
    pages = tp(a[1])
    for p in a[2:]:
        v = pages.get(str(p))
        print(f'===== {a[1]}（{BOOKNAME[a[1]]}）p.{p}')
        print(v['text'] if v else '（この頁の写真なし）')
elif a[0] == 'result':  # 生成済みの解説・法改正判定を表示
    ex = json.load(open(os.path.join(PJ, 'source', 'expl', 'wf.json'), encoding='utf-8'))
    law = json.load(open(os.path.join(PJ, 'source', 'law.json'), encoding='utf-8'))
    for rid in a[1:]:
        r = ex.get(rid)
        print(f'===== {rid}　law: {json.dumps(law.get(rid, {"status": "ok"}), ensure_ascii=False)}')
        if not r: print('（未生成）'); continue
        print('summary:', r['summary'])
        for n, c in enumerate(r.get('choices', [])): print(f"  肢{n + 1} ok={c['ok']} {c['text']} cite={c['cite']}")
        for i in r.get('items', []): print(f"  {i['label']} ok={i['ok']} {i['text']} cite={i['cite']}")
elif a[0] == 'grep':
    books = ['kiso1', 'oyo1', 'oyo2', 'oyo3'] if a[1] == 'all' else [a[1]]
    for b in books:
        for p, v in tp(b).items():
            t = v['text'].replace('\n', '')
            for m in list(re.finditer(re.escape(a[2]), t))[:2]:
                print(f'{b} p.{p}: …{t[max(0, m.start() - 60):m.end() + 60]}…')
else:
    pk = json.load(open(a[0], encoding='utf-8'))
    if a[1] == 'questions':
        only = set(a[2:])
        for q in pk['questions']:
            if only and q['id'] not in only: continue
            print(f"===== {q['id']}（{q['exam']} 問{q['no']}・{q['subject']}）公式の正解: {q['official_answer']}" + ('　※OCR由来の本文' if q['ocr_source'] else ''))
            print('問題文:', q['stem'])
            for i in q['items']: print(f"  {i['label']} {i['text']}")
            for n, c in enumerate(q['choices']): print(f'  {n + 1} {c}')
            print('  候補頁:', ', '.join(f"{BOOKNAME[b]} p.{','.join(map(str, ps))}" for b, ps in q['candidate_pages'].items()))
    else:
        for b, ps in pk['textbook_pages'].items():
            for p, v in sorted(ps.items(), key=lambda kv: int(kv[0])):
                print(f"===== {b}（{BOOKNAME[b]}）p.{p}　節: {v['section']}")
                print(v['text'])
