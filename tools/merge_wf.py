"""ワークフローの結果（journal.jsonl / agent-*.jsonl）を取り出して、解説・法改正・OCR修正のファイルに統合し、
公式の正解との整合をチェックする。

usage: python -I tools/merge_wf.py <project_dir> <workflow_transcript_dir> [<transcript_dir2> ...]
出力: source/expl/wf.json（解説）, source/law.json（法改正）, source/wf/fixes.json（OCR修正）,
      source/wf/problems.json（公式の正解との食い違い・欠落）, source/wf/law_flags.json（revised/obsolete の一覧）
後のディレクトリほど優先（修正・検証ワークフローの結果で上書き）。
"""
import json, os, sys, glob, re

PJ = sys.argv[1]
S = lambda *p: os.path.join(PJ, 'source', *p)

def iter_outputs(d):
    """(label, output_dict) を返す。journal に結果が無い場合は各エージェントの StructuredOutput 呼び出しから拾う"""
    labels, got = {}, {}
    jp = os.path.join(d, 'journal.jsonl')
    if os.path.exists(jp):
        for ln in open(jp, encoding='utf-8'):
            try: e = json.loads(ln)
            except Exception: continue
            if e.get('agentId') and e.get('label'): labels[e['agentId']] = e['label']
            for k in ('result', 'output', 'value'):
                v = e.get(k)
                if isinstance(v, dict) and ('results' in v or 'verdicts' in v):
                    got[e.get('agentId') or e.get('label')] = (e.get('label') or labels.get(e.get('agentId'), '?'), v)
    for f in glob.glob(os.path.join(d, 'agent-*.jsonl')):
        aid = os.path.basename(f)[6:-6]
        if aid in got: continue
        last = None
        for ln in open(f, encoding='utf-8'):
            if 'StructuredOutput' not in ln: continue
            try: e = json.loads(ln)
            except Exception: continue
            msg = e.get('message') or {}
            for c in (msg.get('content') or []) if isinstance(msg.get('content'), list) else []:
                if c.get('type') == 'tool_use' and c.get('name') == 'StructuredOutput':
                    last = c.get('input')
        if isinstance(last, dict):
            got[aid] = (labels.get(aid, '?'), last)
    return list(got.values())

def ct(t):
    """解説の先頭に付いた ○／× を除く（アプリ側で記号を付けるため）"""
    return re.sub(r'^\s*[○×〇✕]\s*[。、:：]?\s*', '', t or '')

def conv_cite(cs):
    out = []
    for c in cs or []:
        if isinstance(c, dict) and c.get('book') in ('kiso1', 'oyo1', 'oyo2', 'oyo3') and isinstance(c.get('page'), int):
            if [c['book'], c['page']] not in out: out.append([c['book'], c['page']])
    return out

expl = json.load(open(S('expl', 'wf.json'), encoding='utf-8')) if os.path.exists(S('expl', 'wf.json')) else {}
law = json.load(open(S('law.json'), encoding='utf-8')) if os.path.exists(S('law.json')) else {}
fixes = json.load(open(S('wf', 'fixes.json'), encoding='utf-8')) if os.path.exists(S('wf', 'fixes.json')) else {}
n_in = 0
for d in sys.argv[2:]:
    for label, o in iter_outputs(d):
        for r in o.get('results', []):
            n_in += 1
            rid = r['id']
            expl[rid] = {'summary': r.get('summary', ''),
                         **({'choices': [{'ok': c['ok'], 'text': ct(c['text']), 'cite': conv_cite(c.get('cite'))} for c in r['choices']]} if r.get('choices') else {}),
                         **({'items': [{'label': i['label'], 'ok': i['ok'], 'text': ct(i['text']), 'cite': conv_cite(i.get('cite'))} for i in r['items']]} if r.get('items') else {})}
            lw = r.get('law') or {'status': 'ok', 'note': ''}
            if lw.get('status') and lw['status'] != 'ok':
                law[rid] = {k: v for k, v in lw.items() if k in ('status', 'note', 'answer')}
            else:
                law.pop(rid, None)
            if r.get('fix'): fixes[rid] = r['fix']
        for v in o.get('verdicts', []):  # 法改正の検証結果
            rid = v['id']
            if v.get('status') == 'ok': law.pop(rid, None)
            else: law[rid] = {k: v[k] for k in ('status', 'note', 'answer') if k in v}
            if v.get('result'):
                r = v['result']
                expl[rid] = {'summary': r.get('summary', ''),
                             **({'choices': [{'ok': c['ok'], 'text': ct(c['text']), 'cite': conv_cite(c.get('cite'))} for c in r['choices']]} if r.get('choices') else {}),
                             **({'items': [{'label': i['label'], 'ok': i['ok'], 'text': ct(i['text']), 'cite': conv_cite(i.get('cite'))} for i in r['items']]} if r.get('items') else {})}

# 統計問題（問48）は毎年数値が変わる
for rid in list(expl):
    if rid.endswith('-48'):
        law[rid] = {'status': 'obsolete', 'note': '統計問題は毎年最新の数値で出題されます。数値は覚えず、出題形式の確認に使ってください。'}

os.makedirs(S('wf'), exist_ok=True)
json.dump(expl, open(S('expl', 'wf.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
json.dump(law, open(S('law.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(fixes, open(S('wf', 'fixes.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# 整合チェック
ix = json.load(open(S('wf', 'packs', '_index.json'), encoding='utf-8'))
problems = []
for b in ix['batches']:
    for rid in b['ids']:
        r = expl.get(rid)
        if not r: problems.append({'id': rid, 'batch': b['name'], 'problem': 'missing'}); continue
        e = ix['expect'].get(rid)
        st = law.get(rid, {}).get('status', 'ok')
        if not e or st in ('revised', 'obsolete'): continue
        if e['type'] == 'choices':
            got = [c['ok'] for c in r.get('choices', [])]
            if got != e['ok']: problems.append({'id': rid, 'batch': b['name'], 'problem': 'choices', 'expected': e['ok'], 'got': got})
        elif e['type'] == 'items':
            got = {i['label']: i['ok'] for i in r.get('items', [])}
            if any(got.get(k) != v for k, v in e['ok'].items()): problems.append({'id': rid, 'batch': b['name'], 'problem': 'items', 'expected': e['ok'], 'got': got})
        elif e['type'] == 'count':
            n = sum(1 for i in r.get('items', []) if i['ok'])
            if n != e['n_ok'] or not r.get('items'): problems.append({'id': rid, 'batch': b['name'], 'problem': 'count', 'expected_n_ok': e['n_ok'], 'got_n_ok': n})
        if not any(x.get('cite') for x in r.get('choices', []) + r.get('items', [])):
            problems.append({'id': rid, 'batch': b['name'], 'problem': 'no_cite'})
flags = [{'id': k, 'batch': next((b['name'] for b in ix['batches'] if k in b['ids']), ''), **v} for k, v in law.items()
         if v.get('status') in ('revised', 'obsolete') and not k.endswith('-48')]
json.dump(problems, open(S('wf', 'problems.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(flags, open(S('wf', 'law_flags.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
from collections import Counter
print('results read', n_in, '| explanations', len(expl), '| law', dict(Counter(v['status'] for v in law.values())),
      '| fixes', len(fixes), '| problems', dict(Counter(p['problem'] for p in problems)), '| flags to verify', len(flags))
