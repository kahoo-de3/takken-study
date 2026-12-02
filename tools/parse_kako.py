"""過去問PDFのテキスト（文字データ or OCR結果）を 問題文・選択肢・正解 に分解して JSON にする。

usage: python -I tools/parse_kako.py <project_dir>
入力:  source/kako_text/<ID>.json   … PDFのページ別テキスト（R5〜R8は本文もここ、全回とも最終ページに正解番号表）
       source/ocr_kako/<ID>_pNN.json … 画像PDF（H20〜R4）のOCR結果（行テキスト＋座標）
       source/kako_fix/answers.json  … 正解番号表が読めない回の手入力（R3-1）
       source/kako_fix/<ID>.json     … 問題単位の手修正（問題文・選択肢の差し替え）
出力:  source/kako/<ID>.json, source/kako/_report.txt（要確認箇所の一覧）
"""
import json, os, re, sys, unicodedata, statistics

PJ = sys.argv[1]
SRC_T = os.path.join(PJ, 'source', 'kako_text')
SRC_O = os.path.join(PJ, 'source', 'ocr_kako')
FIX = os.path.join(PJ, 'source', 'kako_fix')
OUT = os.path.join(PJ, 'source', 'kako')
os.makedirs(OUT, exist_ok=True)

EXAMS = [  # id, 表示名, 西暦
    ('H20', '平成20年度', 2008), ('H21', '平成21年度', 2009), ('H22', '平成22年度', 2010),
    ('H23', '平成23年度', 2011), ('H24', '平成24年度', 2012), ('H25', '平成25年度', 2013),
    ('H26', '平成26年度', 2014), ('H27', '平成27年度', 2015), ('H28', '平成28年度', 2016),
    ('H29', '平成29年度', 2017), ('H30', '平成30年度', 2018), ('R1', '令和元年度', 2019),
    ('R2-1', '令和2年度（10月）', 2020), ('R2-2', '令和2年度（12月）', 2020),
    ('R3-1', '令和3年度（10月）', 2021), ('R3-2', '令和3年度（12月）', 2021),
    ('R4', '令和4年度', 2022), ('R5', '令和5年度', 2023), ('R6', '令和6年度', 2024),
    ('R7', '令和7年度', 2025), ('R8', '令和8年度', 2026),
]
# 合格点（PDFに記載がない回の補完用。PDFに記載があればそちらを優先し、食い違いはレポートに出す）
PASS_LINE = {'H20': 33, 'H21': 33, 'H22': 36, 'H23': 36, 'H24': 33, 'H25': 33, 'H26': 32, 'H27': 31,
             'H28': 35, 'H29': 35, 'H30': 37, 'R1': 35, 'R2-1': 38, 'R2-2': 36, 'R3-1': 34, 'R3-2': 34,
             'R4': 36, 'R5': 36, 'R6': 37, 'R7': 33, 'R8': 33}

# 出題区分（問番号の範囲）。H21（2009年）から宅建業法が20問になり、区分が変わった
LAYOUT_H20 = [(16, '権利関係'), (25, '法令上の制限'), (29, '税・価格'), (45, '宅建業法'), (50, '免除科目')]
LAYOUT = [(14, '権利関係'), (22, '法令上の制限'), (25, '税・価格'), (45, '宅建業法'), (50, '免除科目')]

def subject_of(no, exam_id=''):
    for last, name in (LAYOUT_H20 if exam_id == 'H20' else LAYOUT):
        if no <= last: return name
    return '免除科目'

Z2H = str.maketrans('０１２３４５６７８９lIiOo|', '0123456789' + '111001')
NONASCII = r'[^\x00-\x7f]'

def unspace(s):
    """OCRは1文字ごとに空白が入るので、日本語の前後の空白を除去する"""
    s = re.sub(rf'(?<={NONASCII}) +', '', s)
    s = re.sub(rf' +(?={NONASCII})', '', s)
    s = re.sub(r'(?<=\d) (?=[\d.,])|(?<=[.,]) (?=\d)', '', s)  # 「3 , 000」「1. lm」
    return s.strip()

def ocr_fix(s):
    """OCRによくある誤認識の機械的な補正（文脈に依存しないものだけ）"""
    s = re.sub(rf'(?<={NONASCII})([a-z])(?={NONASCII}|$)', lambda m: m.group(1).upper(), s)  # 「子c」→「子C」
    rep = [('いくっ', 'いくつ'), ('ある・か', 'あるか'), ('ーっ', '一つ'), ('一一つ', '二つ'), ('ニつ', '二つ'), ('かっ、', 'かつ、'), ('かっ,', 'かつ,'), ('1.lm', '1.1m')]
    for a, b in rep:
        s = s.replace(a, b)
    return s

def is_noise(t):
    t2 = t.strip().replace('　', '')
    return (t2 == '' or re.fullmatch(r'[-—─―ー－一\s]*[0-9０-９]+[-—─―ー－一\s]*', t2) is not None)

# ---------- 入力の行化 ----------
def lines_from_text_pdf(pages):
    out = []
    for pg in pages:
        for ln in pg.split('\n'):
            if is_noise(ln): continue
            out.append({'t': ln.rstrip(), 'ind': None})
    return out

def lines_from_ocr(exam_id, npages):
    out = []
    for i in range(1, npages - 1):  # 表紙と正解番号表を除く
        fn = os.path.join(SRC_O, f'{exam_id}_p{i:02d}.json')
        if not os.path.exists(fn): continue
        d = json.load(open(fn, encoding='utf-8-sig'))
        ls = [l for l in d['lines'] if l['t'].strip()]
        if not ls: continue
        hmed = statistics.median([l['h'] for l in ls])
        body = [l for l in ls if l['h'] >= 0.62 * hmed and len(unspace(l['t'])) >= 6]
        xs = sorted(l['x'] for l in body) or [0]
        margin = xs[int(len(xs) * 0.12)]
        # 同じ高さの断片を1行にまとめる（選択肢番号「1」が本文と別の行として読まれることがある）
        ls = sorted([l for l in ls if l['h'] >= 0.62 * hmed], key=lambda l: l['y'] + l['h'] / 2)  # ルビを除外
        rows = []
        for l in ls:
            yc = l['y'] + l['h'] / 2
            if rows and abs(yc - rows[-1]['yc']) < 0.5 * hmed: rows[-1]['ls'].append(l)
            else: rows.append({'yc': yc, 'ls': [l]})
        for r in rows:
            parts = sorted(r['ls'], key=lambda l: l['x'])
            texts = [ocr_fix(unspace(p['t'])) for p in parts]
            if len(parts) == 1 and is_noise(texts[0]) and not re.fullmatch(r'[1-4]', texts[0].strip()): continue
            if len(parts) == 1 and re.fullmatch(r'[1-4]', texts[0].strip()) and parts[0]['x'] - margin > 28: continue
            t = ' '.join(texts)
            if all(is_noise(x) for x in texts) and not re.fullmatch(r'[1-4]', t.strip()): continue
            out.append({'t': t, 'ind': parts[0]['x'] - margin, 'page': i, 'y': int(min(p['y'] for p in parts)), 'h': int(hmed)})
    return out

# ---------- 分解 ----------
HDR_T = re.compile(r'^\s*【\s*問\s*([0-9０-９]+)\s*】\s*(.*)$')
HDR_O = re.compile(r'^\s*[【\[\(（〔『「Ｌ]?\s*[問間閻同向尚]\s*([0-9０-９lIiOo|]{1,2})\s*[】\]\)）〕』」]\s*(.*)$')
ITEM_T = re.compile(r'^\s*([アイウエオ])[ 　]+(.*)$')
ITEM_O = re.compile(r'^\s*([アイウエオ工ェ])(?![ァ-ヶ])\s*(.*)$')
CH_T = re.compile(r'^\s*([1-4１-４]) ?　\s*(.*)$')
CH_O = re.compile(r'^\s*([1-4１-４lI|])\s*(.*)$')

def join(buf):
    s = ''
    for piece in buf:
        piece = piece.strip()
        if s and re.search(r'[A-Za-z0-9]$', s) and re.match(r'^[A-Za-z0-9]', piece):
            s += ' '
        s += piece
    return re.sub(r'[ 　]{2,}', ' ', s).strip()

HDR_O2 = re.compile(r'^\s*([0-9]{1,2})\s*[】\]]\s*(.*)$')  # 「【問」が読み落とされ「12】…」になった見出し

def parse_lines(lines, is_ocr):
    qs, cur = [], None
    def new_q(no, first, nohdr=False):
        return {'no': no, 'stem': [first] if first.strip() else [], 'items': [], 'choices': [], 'state': 'stem',
                'tail': [], 'nohdr': nohdr, 'pos': None}
    for ln in lines:
        t = ln['t']; ind = ln['ind']
        margin_line = (ind is None) or ind < 28
        expect_q = (cur['no'] + 1) if cur else 1
        # --- 問題の見出し ---
        if is_ocr:
            m = HDR_O.match(t)
            if m and ind is not None and ind > 80: m = None
            if not m:
                m2 = HDR_O2.match(t)
                if m2 and expect_q <= int(m2.group(1)) <= expect_q + 3: m = m2
        else:
            m = HDR_T.match(t)
        if m:
            no = int(m.group(1).translate(Z2H))
            if is_ocr and not (expect_q <= no <= expect_q + 3):
                no = expect_q  # 読めた番号がありえない値のときだけ連番で補う
            if cur: qs.append(cur)
            cur = new_q(no, m.group(2))
            if ln.get('page') is not None: cur['pos'] = [ln['page'], ln['y']]
            continue
        if cur is None: continue
        if ln.get('page') is not None:
            cur['pos'] = cur['pos'] or [ln['page'], ln['y']]
            cur['pos_end'] = [ln['page'], ln['y'] + ln['h']]
        expect = len(cur['choices']) + 1
        # --- 4肢そろった後の字下げなし行＝見出しが読み落とされた次の問題 ---
        if is_ocr and expect == 5 and margin_line and not re.match(r'^\s*[1-4]', t):
            qs.append(cur); cur = new_q(expect_q, t, nohdr=True); cur['pos'] = [ln['page'], ln['y']]; continue
        # --- 選択肢の開始 ---
        if expect <= 4 and margin_line:
            mc = (CH_O if is_ocr else CH_T).match(t)
            num_ok = mc and int(mc.group(1).translate(Z2H)) == expect
            if num_ok and (expect > 1 or cur['state'] != 'choice'):
                cur['choices'].append([mc.group(2)]); cur['state'] = 'choice'; continue
            if is_ocr and cur['state'] == 'choice' and not num_ok:
                if mc and mc.group(1).isdigit() and int(mc.group(1)) > expect:
                    cur['choices'][-1].append(' ' + t)  # 「3 イ、エ 4 ア、ウ、エ」のような2段組みの行 → finishで分割
                    continue
                cur['choices'].append([re.sub(r'^[lI|\s]+', '', t)]); continue  # 番号の誤読
        # --- 番号が読めなかった第1肢：問いの文（〜どれか。）が終わった後の字下げなし行 ---
        if is_ocr and cur['state'] == 'stem' and margin_line and expect == 1:
            st = join(cur['stem'])
            if (re.search(r'か。', st) and st.endswith('。')
                    and not re.search(r'いくつあるか|組合せ|掲げたもの|判決文|条文|次の文章', st)
                    and not re.match(r'^\s*(なお|ただし|（|\(|※|〔|【)', t)):
                cur['choices'].append([re.sub(r'^[lI|\s]+', '', t)]); cur['state'] = 'choice'; continue
        # --- ア〜エの記述 ---
        if cur['state'] in ('stem', 'item') and margin_line:
            mi = (ITEM_O if is_ocr else ITEM_T).match(t)
            if not mi and is_ocr:
                nxt = 'アイウエオ'[len(cur['items'])] if len(cur['items']) < 5 else None
                st = join(cur['stem'])
                if nxt and re.search(r'いくつあるか|組合せ|掲げたもの|記述', st) and (cur['items'] or st.endswith('。'))                         and (t.startswith(nxt) or (nxt == 'エ' and t[:1] in ('工', 'ェ'))):
                    mi = re.match(r'^(.)(.*)$', t)  # 「アマンション…」のように記号の直後がカタカナの行
            if mi:
                lab = 'エ' if mi.group(1) in ('工', 'ェ') else mi.group(1)
                nxt = 'アイウエオ'[len(cur['items'])] if len(cur['items']) < 5 else None
                if lab == nxt or (not is_ocr and lab not in [x[0] for x in cur['items']]):
                    cur['items'].append([lab, [mi.group(2)]]); cur['state'] = 'item'; continue
        # --- 継続行 ---
        if is_ocr and ind is not None and ind > 80 and cur['state'] in ('item', 'stem', 'choice') and len(cur['choices']) < 4                 and (cur['items'] or re.search(r'いくつあるか|組合せ|掲げた', join(cur['stem']))):
            cur['tail'].append((ind, t)); continue  # 2段組み・字下げされた短い選択肢
        if cur['state'] == 'stem': cur['stem'].append(t)
        elif cur['state'] == 'item': cur['items'][-1][1].append(t)
        else: cur['choices'][-1].append(t)
    if cur: qs.append(cur)
    return [finish(q) for q in qs if q['no'] <= 50]

def finish(q):
    ch = [join(c) for c in q['choices']]
    stem = join(q['stem'])
    items = [{'label': a, 'text': join(b)} for a, b in q['items']]
    tail_l = q['tail']
    tail = join([t for _, t in tail_l])
    flags = []
    if q.get('nohdr'): flags.append('nohdr')
    if len(ch) < 4 and not ch and len(tail_l) == 4 and max(i for i, _ in tail_l) - min(i for i, _ in tail_l) <= 15:
        ch = [re.sub(r'^[1-4lI|]\s*', '', t) for _, t in tail_l]  # 1列に並んだ選択肢（番号の読み落とし）
    if len(ch) < 4:
        s = ' '.join(f'{i + 1} {c}' for i, c in enumerate(ch)) + ' ' + tail
        m = re.match(r'^1\s*(.+?)\s*2\s*(.+?)\s*3\s*(.+?)\s*4\s*(.+)$', s.strip())
        if m and all(len(g) <= 40 for g in m.groups()):
            ch = [g.strip() for g in m.groups()]
    if len(ch) != 4 and re.search(r'いくつあるか', stem):
        rest = ' '.join(ch) + tail + ' ' + ' '.join(i['text'][-12:] for i in items)
        ch = ['一つ', '二つ', '三つ', 'なし' if 'なし' in rest else '四つ']
        flags.append('canon' if ('なし' in rest or '四つ' in rest) else 'canon-unsure')
    if len(ch) != 4 and re.search(r'組合せ', stem):
        combos = re.findall(r'[アイウエ](?:[、,・]\s*[アイウエ])+', ' '.join(ch) + ' ' + tail)
        if len(combos) == 4: ch = combos; flags.append('combo-guess')
    ch = [re.sub(r'\s+', '', c).replace('工', 'エ').replace('ェ', 'エ') if re.fullmatch(r'[アイウエオ工ェ、,・\s]+', c) else c for c in ch]
    out = {'no': q['no'], 'stem': stem, 'items': items, 'choices': ch}
    if q.get('pos'): out['_pos'] = q['pos'] + (q.get('pos_end') or q['pos'])
    if flags: out['_flags'] = flags
    return out

# ---------- 正解番号表 ----------
def parse_answers(text):
    toks = [unicodedata.normalize('NFKC', l).strip() for l in text.split('\n')]
    toks = [t for t in toks if t]
    # 「問」「1」が別行になっている形式を結合 / 「正答」「なし」を結合
    j = []
    for t in toks:
        if j and j[-1] == '問' and re.fullmatch(r'\d+', t): j[-1] = '問' + t; continue
        if j and j[-1] in ('正答', '正解') and t == 'なし': j[-1] = '正答なし'; continue
        j.append(t)
    toks = j
    if not any(re.fullmatch(r'問\s*\d+', t) for t in toks):
        nums = [t for t in toks if re.fullmatch(r'[1-4]', t)]
        if len(nums) == 50:  # 見出しなしで正解だけが50個並ぶ形式（R6）
            return {i + 1: [int(n)] for i, n in enumerate(nums)}, []
    ans, pending, notes = {}, [], []
    for t in toks:
        m = re.fullmatch(r'問\s*(\d+)', t)
        if m: pending.append(int(m.group(1))); continue
        if pending and re.fullmatch(r'[1-4](\s*(、|,|・|及び|又は|と)\s*[1-4])*|正答なし|全員正解', t):
            nums = [int(x) for x in re.findall(r'[1-4]', t)]
            ans[pending.pop(0)] = nums if nums else [1, 2, 3, 4]
            continue
        if not pending: notes.append(t)
    return ans, notes

def main():
    report, allq = [], 0
    fix_ans = json.load(open(os.path.join(FIX, 'answers.json'), encoding='utf-8')) if os.path.exists(os.path.join(FIX, 'answers.json')) else {}
    for eid, label, year in EXAMS:
        tj = json.load(open(os.path.join(SRC_T, f'{eid if eid != "R8" else "R8-Q"}.json'), encoding='utf-8'))
        pages = tj['pages']
        is_ocr = sum(len(p.strip()) for p in pages[:-1]) < 2000
        lines = lines_from_ocr(eid, len(pages)) if is_ocr else lines_from_text_pdf(pages[1:] if eid == 'R8' else pages[1:-1])
        qs = parse_lines(lines, is_ocr)
        ans_text = (json.load(open(os.path.join(SRC_T, 'R8-A.json'), encoding='utf-8'))['pages'][0] if eid == 'R8' else pages[-1])
        ans, notes = parse_answers(ans_text)
        if eid in fix_ans:
            ans = {int(k): v for k, v in fix_ans[eid].items()}
        pass_line = None
        m = re.search(r'(\d+)\s*問中\s*(\d+)\s*問以上', unicodedata.normalize('NFKC', ans_text))
        if m: pass_line = int(m.group(2))
        if pass_line is not None and pass_line != PASS_LINE[eid]:
            report.append(f'{eid}: 合格点がPDF({pass_line})と補完表({PASS_LINE[eid]})で不一致')
        if pass_line is None: pass_line = PASS_LINE[eid]
        # 手修正の適用
        fx_path = os.path.join(FIX, f'{eid}.json')
        fx = json.load(open(fx_path, encoding='utf-8')) if os.path.exists(fx_path) else {}
        byno = {q['no']: q for q in qs}
        for k, v in fx.items():
            no = int(k)
            base = byno.get(no, {'no': no, 'stem': '', 'items': [], 'choices': []})
            v = dict(v)
            cut = v.pop('_truncate_items_at', None)
            if cut:
                base['items'] = [{**i, 'text': i['text'].split(cut)[0].strip()} for i in base['items']]
            app = v.pop('_append_items', None)
            if app:
                base['items'] = base['items'] + app
            byno[no] = {**base, **v, 'no': no, '_fixed': True}
            byno[no].pop('_flags', None)
        qs = [byno[k] for k in sorted(byno)]
        for q in qs:  # ページ端の文言・次の問題の断片などを除去
            def cl(t, item=False):
                t = re.sub(r'\s*【問.*$', '', t)
                t = re.sub(r'\s*令和\s*\d+\s*年度(\s*\S*\s*)?問題(受験番号.*)?$', '', t)
                t = re.sub(r'[^。]*登録講習修了者としての受験申込みを受理された方は、免除となりますので、解答しないでください。', '', t)
                if item: t = re.sub(r'\s*(?:[1-4]\s*)+(一つ|二つ|三つ|四つ|なし)$', '', t)
                return t.strip()
            q['stem'] = cl(q['stem'])
            q['items'] = [{**i, 'text': cl(i['text'], True)} for i in q['items']]
            q['choices'] = [cl(c) for c in q['choices']]
        nums = [q['no'] for q in qs]
        if nums != list(range(1, 51)):
            report.append(f'{eid}: 問番号の並びが不正 欠={sorted(set(range(1, 51)) - set(nums))}')
        for q in qs:
            q['id'] = f"{eid}-{q['no']:02d}"
            q['exam'] = eid
            q['subject'] = subject_of(q['no'], eid)
            q['answer'] = ans.get(q['no'])
            if len(q['choices']) != 4: report.append(f"{q['id']}: 選択肢が{len(q['choices'])}個")
            for f in q.get('_flags', []):
                report.append(f"{q['id']}: " + {'canon': '選択肢を「一つ〜」の定型で補完', 'canon-unsure': '選択肢を「一つ〜」の定型で補完・4肢目が不明（要確認）', 'nohdr': '見出し行の読み落とし→問題文の1行目が欠落', 'combo-guess': '組合せの選択肢を推定（要確認）'}[f])
            if any(len(c) > 260 or re.search(r'どれか。|いくつあるか。', c) for c in q['choices']):
                report.append(f"{q['id']}: 選択肢に次の問題が混入している疑い")
            if q['answer'] is None: report.append(f"{q['id']}: 正解番号なし")
            if len(q['stem']) < 15: report.append(f"{q['id']}: 問題文が短い/空")
            if re.search(r'いくつあるか|組合せ', q['stem']) and len(q['items']) < 3 and '下線部' not in q['stem']:
                report.append(f"{q['id']}: ア〜エの記述が{len(q['items'])}個")
            labs = [i['label'] for i in q['items']]
            if labs and labs != list('アイウエオ'[:len(labs)]):
                report.append(f"{q['id']}: ア〜エの並びが不正 {labs}")
            used = set(''.join(q['choices'])) & set('アイウエオ')
            if re.search(r'組合せ', q['stem']) and labs and not used <= set(labs):
                report.append(f"{q['id']}: 選択肢の記号 {sorted(used)} が記述 {labs} にない")
            if '四つ' in q['choices'] and len(labs) != 4:
                report.append(f"{q['id']}: 「四つ」があるのに記述が{len(labs)}個")
        out = {'id': eid, 'label': label, 'year': year, 'source': 'ocr' if is_ocr else 'text',
               'pass_line': pass_line, 'answer_notes': notes, 'questions': qs}
        json.dump(out, open(os.path.join(OUT, f'{eid}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        allq += len(qs)
        report.append(f'== {eid}: {len(qs)}問 source={out["source"]} 合格点={pass_line} 正解{len(ans)}件')
    open(os.path.join(OUT, '_report.txt'), 'w', encoding='utf-8').write('\n'.join(report))
    print('total questions', allq, '/ issues', sum(1 for r in report if not r.startswith('==')))

main()
