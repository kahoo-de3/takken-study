"""応用編テキストの「○×で答えましょう」（Q＝問題、A＝解答と解説）を抜き出して source/textq.json にする。

usage: python -I tools/extract_textq.py <project_dir>
- OCR では ○ が「0/O/〇」、× が「><」「=」などに化けるので、A の番号直後の記号で判定する
- 判定できない/対応する A がないものは "unsure": true を付ける（アプリでは出題しない）
- 手修正は source/textq_fix.json（{id: {q, answer, expl}}）で上書きできる
"""
import json, os, re, sys

PJ = sys.argv[1]
TP = os.path.join(PJ, 'source', 'text_pages')
SUBJ = {'oyo1': '権利関係', 'oyo2': '宅建業法'}

def subj(book, p):
    if book in SUBJ: return SUBJ[book]
    return '法令上の制限' if p <= 117 else '税・価格' if p <= 171 else '免除科目'

# OCR の規則的な誤り（この本のフォントで「い」→「し、」、「っ」→「0」など）を高確度のものだけ補正
FIX = [
    (r'し、(?=[るてたなまうかく])', 'い'), (r'(?<=[ぁ-ん])0(?=[てたた])', 'っ'), (r'な0、', 'ない'), (r'(?<=[ぁ-んァ-ン一-龥])0、', 'い'),
    (r'知0て', '知って'), (r'あ0て', 'あって'), (r'従0て', '従って'), (r'よ0て', 'よって'), (r'言0て', '言って'),
    (r'(?<=[一-龥])0(?=[一-龥])', 'の'), (r'(?<=[ぁ-ん一-龥])0(?=[ぁ-ん])', 'の'), (r'(?<=[ぁ-ん一-龥])=(?=[ぁ-ん一-龥])', 'に'),
    (r'(?<=[一-龥])=(?=[、。])', 'に'), (r'問(?=[をにがはの、。])', '間') if False else (r'期問', '期間'),
    (r'時問', '時間'), (r'ましよう', 'ましょう'), (r'でしよう', 'でしょう'), (r'しよう', 'しょう'),
]
def clean(s):
    for a, b in FIX: s = re.sub(a, b, s)
    s = re.sub(r'\s+', '', s)
    return s

def symbol(t):
    t = t.strip()
    if re.match(r'^(0|O|〇|○|o|Q)(?![0-9])', t): return 'o'
    if re.match(r'^(><|>く|×|X|x|メ|=|＝|><|ゝ<|\)<)', t): return 'x'
    return None

out = []
for book in ['oyo1', 'oyo2', 'oyo3']:
    pages = json.load(open(os.path.join(TP, f'{book}.json'), encoding='utf-8'))['pages']
    plist = sorted(pages, key=int)
    qs, ans = {}, {}
    for p in plist:
        lines = pages[p]['text'].split('\n')
        mode, cur = None, None
        for ln in lines:
            ln = ln.strip()
            if re.search(r'答え(まし|ま0|まい)|で答え', ln): mode = 'Q'; continue
            if re.search(r'解答と解説|解答・解説', ln): mode = 'A'; continue
            mq = re.match(r'^Q\s*(\d{1,2})\s*(.*)$', ln)
            ma = re.match(r'^A\s*(\d{1,2})\s*(.*)$', ln)
            if mq and mode != 'A':
                cur = ('Q', int(mq.group(1)), p); qs.setdefault((p, cur[1]), [p, [mq.group(2)]]); mode = 'Q'; continue
            if ma:
                n = int(ma.group(1)); rest = ma.group(2)
                # 「A30強迫…」のように番号と記号がくっつく → 末尾の0を記号とみなす
                if not symbol(rest) and len(ma.group(1)) == 2 and ma.group(1).endswith('0') and int(ma.group(1)[0]) > 0:
                    n = int(ma.group(1)[0]); rest = '0' + rest
                cur = ('A', n, p); ans[(p, n)] = [p, [rest]]; mode = 'A'; continue
            if cur and ln and not re.fullmatch(r'[\d\s]+|権利関係|宅建業法|法令上の制限|価格・税', ln):
                (qs if cur[0] == 'Q' else ans)[(cur[2], cur[1])][1].append(ln)
    # Q と A を対応付け：同じページ、なければ前後2ページ以内で番号一致
    used = set()
    for (p, n), (_, qb) in sorted(qs.items(), key=lambda kv: (int(kv[0][0]), kv[0][1])):
        a = None
        for dp in (0, 1, -1, 2):
            k = (str(int(p) + dp), n)
            if k in ans and k not in used: a = k; break
        qtext = clean(' '.join(qb))
        rec = {'id': f'{book}-p{p}-q{n}', 'book': book, 'page': int(p), 'no': n, 'subject': subj(book, int(p)),
               'kind': 'tf', 'q': qtext}
        if a:
            used.add(a)
            at = ans[a][1]
            sym = symbol(at[0])
            body = clean(' '.join(at))
            body = re.sub(r'^(0|O|〇|○|o|><|>く|×|X|x|メ|=|＝|ゝ<|\)<)', '', body)
            rec['answer'] = sym
            rec['expl'] = body
            rec['cite'] = [[book, int(p)]] if a[0] == p else [[book, int(p)], [book, int(a[0])]]
        if not a or not rec.get('answer') or len(qtext) < 12:
            rec['unsure'] = True
        out.append(rec)

fix_path = os.path.join(PJ, 'source', 'textq_fix.json')
if os.path.exists(fix_path):
    fx = json.load(open(fix_path, encoding='utf-8'))
    for r in out:
        if r['id'] in fx:
            r.update(fx[r['id']]); r.pop('unsure', None)
json.dump({'questions': out}, open(os.path.join(PJ, 'source', 'textq.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
ok = [r for r in out if not r.get('unsure')]
print('extracted', len(out), 'usable', len(ok), 'o', sum(r.get('answer') == 'o' for r in ok), 'x', sum(r.get('answer') == 'x' for r in ok))
