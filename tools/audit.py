"""設問と分類の整合性チェック（docs/data を対象）。問題があれば一覧を出す。

usage: python -I tools/audit.py <project_dir>
1. 過去問の分野の問数：各回 権利14・法令8・税価格3・業法20・免除5（H20 は 16・9・4・16・5）
2. 過去問の分野と、解説の引用頁（応用編）の分野
3. 過去問の分野と、解説の引用頁（基礎①）の節の分野
4. 問題集の分野・テーマと、割り当てた節（応用編・基礎①）
5. テキストの○×問題の分野と頁
6. 目次：各節のタイトルが開始頁の本文にあるか
"""
import json, os, re, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
PJ = sys.argv[1]
D = lambda f: json.load(open(os.path.join(PJ, 'docs', 'data', f), encoding='utf-8'))
toc = json.load(open(os.path.join(PJ, 'source', 'toc.json'), encoding='utf-8'))
tp = {b: json.load(open(os.path.join(PJ, 'source', 'text_pages', f'{b}.json'), encoding='utf-8'))['pages'] for b in toc}
qs, kami, tq = D('questions.json')['questions'], D('kami.json')['questions'], D('textq.json')['questions']
issues = collections.defaultdict(list)

def applied_subject(b, p):
    if b == 'oyo1': return '権利関係'
    if b == 'oyo2': return '宅建業法'
    return '法令上の制限' if p <= 117 else '税・価格' if p <= 171 else '免除科目'
KS = sorted(toc['kiso1'])
def kiso_title(p):
    s = [t for sp, t in KS if sp <= p]; return s[-1] if s else ''
def kiso_subject(p):
    m = re.match(r'(\d)章(\d+|コラム)', kiso_title(p))
    if not m or m.group(2) == 'コラム': return None
    c, n = int(m.group(1)), int(m.group(2))
    if c == 2: return '権利関係' if n <= 4 or n in (22, 23) else '法令上の制限'
    if c == 5: return '宅建業法' if n == 1 else '税・価格'
    return '権利関係' if c == 7 else '宅建業法'
def sec_title(b, p):
    s = [t for sp, t in sorted(toc[b]) if sp <= p]; return s[-1] if s else ''

# 1
cnt = collections.defaultdict(collections.Counter)
for q in qs: cnt[q['exam']][q['subject']] += 1
for e, c in cnt.items():
    want = {'権利関係': 16, '法令上の制限': 9, '税・価格': 4, '宅建業法': 16, '免除科目': 5} if e == 'H20' else \
           {'権利関係': 14, '法令上の制限': 8, '税・価格': 3, '宅建業法': 20, '免除科目': 5}
    if dict(c) != want: issues['1 分野の問数'].append(f'{e}: {dict(c)}')
# 2, 3
for q in qs:
    cp = q.get('cp') or {}
    ap = [applied_subject(b, p) for b, ps in cp.items() if b != 'kiso1' for p in ps]
    if ap and q['subject'] not in ap and q['subject'] != '免除科目':
        issues['2 過去問×応用編の引用'].append(f"{q['id']}（{q['subject']}）→ {collections.Counter(ap).most_common(1)[0][0]}")
    ks = [kiso_subject(p) for p in cp.get('kiso1', [])]
    ks = [s for s in ks if s]
    if ks and q['subject'] not in ks:
        issues['3 過去問×基礎①の引用'].append(f"{q['id']}（{q['subject']}）→ " + '・'.join(sorted({kiso_title(p)[:16] for p in cp['kiso1']})))
# 4
for k in kami:
    for b, ps in k['refs'].items():
        if b == 'kiso1':
            s = {kiso_subject(p) for p in ps} - {None}
            if s and k['subject'] not in s and not (k['subject'] == '免除科目' and '景品' in k['theme']):
                issues['4 問題集×基礎①'].append(f"{k['id']} {k['theme']}（{k['subject']}）→ {kiso_title(ps[0])[:18]}")
        else:
            subj = {applied_subject(b, p) for p in ps}
            if k['subject'] not in subj: issues['4 問題集×応用編の分野'].append(f"{k['id']} {k['theme']} {k['subject']} → {subj}")
# 5
for t in tq:
    if t['subject'] != applied_subject(t['book'], t['page']): issues['5 テキスト○×の分野'].append(f"{t['id']} {t['subject']}")
# 6
def grams(s):
    s = re.sub(r'[\s　0-9０-９A-Za-z、。・「」『』（）()？?！!〜~ー\-＝=><“”"\'’①-⑨]', '', s)
    return {s[i:i + 2] for i in range(len(s) - 1)}
ALIAS = {'宅地造成及び特定盛土等規制法': '盛土規制法', '景品表示法（公正競争規約）': '景品表示法', '開発許可制度': '開発行為の規制等',
         '所得税（譲渡所得）': '所得税', '不動産鑑定評価': '不動産鑑定評価基準', '宅建業の免許': '免許', '借地借家法（借地）': '借地借家法(借地)',
         '借地借家法（借家）': '借地借家法(借家)', '重要事項の説明（35条書面）': '重要事項の説明', '37条書面': '37条書面(契約書)'}
n6 = 0
for b, ents in toc.items():
    for p, title in ents:
        t = re.sub(r'^\d章\d*\s*|^\d章コラム\s*|自ら売主制限[①-⑦]\s*|相続[①-③]\s*', '', ALIAS.get(title, title))
        g = grams(t)
        if not g: continue
        n6 += 1
        v = tp[b].get(str(p))
        txt = (v['text'][:700] + ''.join(v.get('heads', [])) + ''.join(x[0] for x in v.get('big', []))) if v else ''
        if len(g & grams(txt)) / len(g) < 0.5:
            nb = max((len(g & grams((tp[b].get(str(p + d)) or {}).get('text', '')[:400])) / len(g), d) for d in (-1, 1))
            issues['6 目次の開始頁'].append(f'{b} p.{p} {title}（隣の頁 {p + nb[1]:+d}: {nb[0]:.2f}）'.replace(f'{p + nb[1]:+d}', str(p + nb[1])))
okf = os.path.join(PJ, 'source', 'audit_ok.json')
OK = json.load(open(okf, encoding='utf-8')) if os.path.exists(okf) else {}
print(f'点検: 過去問 {len(qs)} ／ 問題集 {len(kami)} ／ テキスト○× {len(tq)} ／ 目次の節 {n6}')
confirmed, left = [], collections.defaultdict(list)
for k in sorted(issues):
    for x in issues[k]:
        key = next((o for o in OK if x.startswith(o)), None)
        if key: confirmed.append(f'{x}　… {OK[key]}')
        else: left[k].append(x)
for k in sorted(left):
    print(f'\n## 要対応 {k}: {len(left[k])}件')
    for x in left[k]: print('  ', x)
print(f'\n## 確認済み（内容上の関連あり・問題なし）: {len(confirmed)}件')
for x in confirmed: print('  ', x)
if not left: print('\n要対応の不整合: なし')
