"""検証ワークフローの対象一覧を作る。

usage: python -I tools/make_verify_list.py <project_dir>
出力: source/wf/verify.json  [{"group": n, "kind": "law"|"repair", "items": [{"id", "pack", "reason"}]}]
対象:
  law    … 2027年基準で正解が変わる（revised）・成り立たない（obsolete）と判定された問題（統計の問48を除く）
           ＋ 2025〜2026年施行の新しい改正（区分所有法・家族法・建築基準法・拘禁刑など）に触れた caution
  repair … 解説の○×が公式の正解と食い違った問題、引用頁がない問題、解説が欠落した問題
"""
import json, os, sys, re

PJ = sys.argv[1]
S = lambda *p: os.path.join(PJ, 'source', *p)
ix = json.load(open(S('wf', 'packs', '_index.json'), encoding='utf-8'))
pack_of = {i: b['path'] for b in ix['batches'] for i in b['ids']}
law = json.load(open(S('law.json'), encoding='utf-8'))
problems = json.load(open(S('wf', 'problems.json'), encoding='utf-8'))
RECENT = r'2025年|2026年|令和6年法律|令和7年法律|区分所有法|共同親権|家族法|4号特例|新2号|拘禁刑'

law_items, rep_items = [], []
for k, v in law.items():
    if k.endswith('-48'): continue
    if v['status'] in ('revised', 'obsolete'):
        law_items.append({'id': k, 'pack': pack_of[k], 'reason': f"{v['status']} と判定"})
    elif v['status'] == 'caution' and re.search(RECENT, v.get('note', '')):
        law_items.append({'id': k, 'pack': pack_of[k], 'reason': 'caution（新しい改正に言及）'})
seen = {x['id'] for x in law_items}
for p in problems:
    if p['id'] in seen: continue
    why = {'missing': '解説が欠落', 'no_cite': '引用頁がない', 'choices': '肢の○×が公式の正解と食い違い',
           'items': '記述の○×が公式の正解と食い違い', 'count': '○の個数が公式の正解と食い違い'}[p['problem']]
    rep_items.append({'id': p['id'], 'pack': pack_of[p['id']], 'reason': why})
    seen.add(p['id'])

def chunk(xs, n):
    xs = sorted(xs, key=lambda x: x['pack'] + x['id'])
    return [xs[i:i + n] for i in range(0, len(xs), n)]
groups = [{'kind': 'law', 'items': c} for c in chunk(law_items, 3)] + [{'kind': 'repair', 'items': c} for c in chunk(rep_items, 4)]
for i, g in enumerate(groups): g['group'] = i
json.dump(groups, open(S('wf', 'verify.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('law', len(law_items), 'repair', len(rep_items), 'groups', len(groups))
