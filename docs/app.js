/* 宅建 2027 学習ノート
 * データ: data/books.json（テキストのページ索引）, data/questions.json（過去問＋解説）, data/textq.json（テキストの問題）
 * 学習記録: localStorage 'tk_prog'、GitHub Gist で端末間同期
 */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const DAY = 86400000;
const BOOK_SHORT = { kiso1: '基礎', oyo1: '応用①', oyo2: '応用②', oyo3: '応用③' };
const SUBJECTS = ['権利関係', '法令上の制限', '税・価格', '宅建業法', '免除科目'];
const SRS_DAYS = [1, 3, 7, 14, 30, 60];
const GIST_FILE = 'takken-study-progress.json';

const S = {
  books: [], exams: [], qs: [], tq: [], kami: [], qById: {}, examById: {},
  prog: null, set: null, session: null, exam: null, syncTimer: null, syncing: false,
};

/* ---------- 保存 ---------- */
function loadJSON(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }
function emptyProg() { return { v: 1, upd: 0, att: {}, srs: {}, exams: [], read: {}, sessions: [] }; }
function saveProg(sync = true) {
  S.prog.upd = Date.now();
  localStorage.setItem('tk_prog', JSON.stringify(S.prog));
  if (sync) scheduleSync();
}
function saveSet() { localStorage.setItem('tk_set', JSON.stringify(S.set)); }
function toast(msg, ms = 2200) {
  const t = $('#toast'); t.textContent = msg; t.classList.remove('hidden');
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add('hidden'), ms);
}

/* ---------- データ読み込み ---------- */
async function getJSON(url) {
  const r = await fetch(url + '?t=' + Date.now(), { cache: 'no-store' });
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return r.json();
}
/* 問題データの読み込み先（優先順）
   1. data/*.json …… PCのローカル起動（launch.bat）
   2. 端末に保存済みのデータ（Cache Storage）…… スマホでオフラインでも使える
   3. 非公開リポジトリ（GitHub API、⚙設定のトークンで読む）…… 公開サイトには問題データを置かない */
const DATA_FILES = ['books', 'questions', 'textq', 'kami'];
const DEFAULT_DATA_REPO = 'kahoo-de3/takken-data';  // 問題データを置く非公開リポジトリ（owner/name）
const DATA_CACHE = 'takken-data';
const hasCache = () => typeof caches !== 'undefined';
async function loadLocalData() {
  const r = await Promise.allSettled(DATA_FILES.map(f => getJSON(`data/${f}.json`)));
  if (r[0].status !== 'fulfilled' || r[1].status !== 'fulfilled') return null;
  return Object.fromEntries(DATA_FILES.map((f, i) => [f, r[i].status === 'fulfilled' ? r[i].value : null]));
}
async function loadCachedData() {
  if (!hasCache()) return null;
  try {
    const c = await caches.open(DATA_CACHE), out = {};
    for (const f of DATA_FILES) { const m = await c.match(`./__data/${f}.json`); out[f] = m ? await m.json() : null; }
    return out.books && out.questions ? out : null;
  } catch { return null; }
}
function dataRepo() { return (S.set.dataRepo || '').trim(); }
/* 問題データ4ファイルの版（GitHub上のファイルの sha を連結）。作業用の source/ だけを更新したときは変わらないので、取り直さない */
async function repoHeadSha() {
  const ls = await gh(`/repos/${dataRepo()}/contents/`);
  return DATA_FILES.map(f => ((ls || []).find(x => x.name === f + '.json') || {}).sha || '').join(',');
}
async function fetchRepoData(sha) {
  const out = {};
  for (const f of DATA_FILES) {
    const r = await fetch(`https://api.github.com/repos/${dataRepo()}/contents/${f}.json`, {
      headers: { Authorization: 'Bearer ' + token(), Accept: 'application/vnd.github.raw+json', 'X-GitHub-Api-Version': '2022-11-28' }, cache: 'no-store' });
    if (!r.ok) { const e = new Error(`${f}.json ${r.status}`); e.status = r.status; throw e; }
    out[f] = await r.json();
  }
  if (hasCache()) {
    const c = await caches.open(DATA_CACHE);
    for (const f of DATA_FILES) await c.put(`./__data/${f}.json`, new Response(JSON.stringify(out[f]), { headers: { 'Content-Type': 'application/json' } }));
  }
  S.set.dataSha = sha; S.set.dataAt = Date.now(); saveSet();
  return out;
}
/* 非公開リポジトリに新しい問題データがあれば取り込む（起動時・設定から） */
async function refreshRepoData(manual = false) {
  if (S.dataSrc === 'local') { if (manual) toast('PCのローカルデータを使用中です'); return false; }
  if (!token() || !dataRepo()) { if (manual) toast('トークンとデータの保存場所を設定してください'); return false; }
  try {
    const sha = await repoHeadSha();
    if (sha && sha === S.set.dataSha && S.qs.length) { if (manual) toast('問題データは最新です'); return false; }
    toast('問題データを読み込んでいます…', 6000);
    const d = await fetchRepoData(sha);
    applyData(d); S.dataSrc = 'repo';
    setupPractice(); setupExam(); renderDataInfo();
    toast(`問題データを読み込みました（過去問${S.qs.length}問・問題集${S.kami.length}問）`, 3500);
    return true;
  } catch (e) {
    S.dataErr = e.status === 401 ? 'トークンが無効です' : (e.status === 403 || e.status === 404) ? 'トークンにデータ用リポジトリの「Contents: 読み取り」権限があるか確認してください' : '通信できませんでした（オフライン？）';
    renderDataInfo();
    if (manual || !S.qs.length) toast('問題データを読み込めませんでした：' + S.dataErr, 4000);
    return false;
  }
}
async function loadData() {
  let d = await loadLocalData();
  if (d) { S.dataSrc = 'local'; applyData(d); return; }
  d = await loadCachedData();
  if (d) { S.dataSrc = 'cache'; applyData(d); setTimeout(() => refreshRepoData(), 1500); return; }
  S.dataSrc = 'none';
}
function applyData(d) {
  const b = { status: d.books ? 'fulfilled' : 'rejected', value: d.books }, q = { status: d.questions ? 'fulfilled' : 'rejected', value: d.questions };
  const t = { status: d.textq ? 'fulfilled' : 'rejected', value: d.textq }, k = { status: d.kami ? 'fulfilled' : 'rejected', value: d.kami };
  if (b.status === 'fulfilled') {
    S.books = b.value.books; S.nExams = b.value.n_exams || 21;
    // 頁ごとの出題回数（f）と節ごとの出題回数（sf）を引けるようにする
    for (const bk of S.books) {
      bk.f = {}; bk.sf = {}; bk.secMax = {};
      for (const e of bk.pages || []) { if (e.f) bk.f[e.p] = e.f; if (e.sf) bk.sf[e.p] = e.sf; }
      // 節（start の頁から次の start の手前まで）ごとの最大出題回数
      let grp = [];
      const flush = () => { const m = Math.max(0, ...grp.map(p => bk.f[p] || 0)); grp.forEach(p => bk.secMax[p] = m); grp = []; };
      for (const e of bk.pages || []) { if (e.start) flush(); grp.push(e.p); }
      flush();
    }
  }
  if (q.status === 'fulfilled') { S.exams = q.value.exams; S.qs = q.value.questions; }
  if (t.status === 'fulfilled') S.tq = t.value.questions;
  if (k.status === 'fulfilled') S.kami = k.value.questions.filter(x => x.readable !== false);
  S.qById = Object.fromEntries(S.qs.map(x => [x.id, x]));
  S.examById = Object.fromEntries(S.exams.map(x => [x.id, x]));
}

/* ---------- 共通の小物 ---------- */
function cite(c) { return `<span class="cite">${esc(BOOK_SHORT[c[0]] || c[0])} p.${esc(c[1])}${c[2] && c[2] !== c[1] ? '–' + esc(c[2]) : ''}</span>`; }
function cites(arr) { return (arr || []).map(cite).join(''); }
function examLabel(q) { const e = S.examById[q.exam]; return `${e ? e.label : q.exam} 問${q.no}`; }
function subjTag(s) { return `<span class="tag s-${esc(s)}">${esc(s)}</span>`; }
function lawTag(q) {
  if (!q.law || q.law.status === 'ok') return '';
  const t = { obsolete: '法改正等で前提が変化', revised: '法改正で正解が変化', caution: '要確認（改正・用語）' }[q.law.status] || '';
  return t ? `<span class="tag law ${q.law.status}">${t}</span>` : '';
}
/* 2027年基準の正解。法改正で変わった問題は law.answer（空配列＝正解の選択肢なし） */
function currentAnswer(q) {
  if (q.law && (q.law.status === 'revised' || q.law.status === 'obsolete') && Array.isArray(q.law.answer)) return q.law.answer;
  return q.answer || [];
}
/* 本試験モードの採点：正解がなくなった問題・前提が変わった問題は全員正解扱い */
function examCorrect(q, pick) {
  const a = currentAnswer(q);
  if (!a.length || (q.law && q.law.status === 'obsolete')) return true;
  return a.includes(pick);
}
function polarity(q) {
  if (q.polarity) return q.polarity;
  const s = q.stem;
  if (/いくつあるか/.test(s)) return 'count';
  if (/組合せ/.test(s)) return 'combo';
  if (/(誤っている|正しくない|不適切な|適切でない)もの/.test(s)) return 'neg';
  return 'pos';
}
function pageRange(refs, book) { const ps = (refs && refs[book]) || []; return ps; }
function bookOf(id) { return S.books.find(b => b.id === id); }
/* 出題頻度：その頁の内容が過去の本試験（21回）のうち何回出題されたか。
   隣の頁の続きの記述も拾えるよう、前後の頁は 0.8 倍で考慮する */
function pageFreq(book, p) {
  const f = (bookOf(book) || {}).f || {};
  return Math.max(f[p] || 0, 0.8 * (f[p - 1] || 0), 0.8 * (f[p + 1] || 0));
}
function freqOf(book, pages, from, to) {
  const inr = pages.filter(p => p >= from && p <= to);
  const use = inr.length ? inr : pages;
  return use.length ? Math.max(...use.map(p => pageFreq(book, p))) : 0;
}
function freqTag(n) {
  if (!n) return '';
  const r = Math.round(n), cls = r >= 15 ? 'hot' : r >= 8 ? 'warm' : '';
  return `<span class="tag freq ${cls}" title="このテーマ（テキストの該当ページ）が過去${S.nExams}回の本試験で出題された回数">過去${S.nExams}回中${r}回出題</span>`;
}

/* 1つの選択肢・記述が「正しい記述」かどうか（一問一答用） */
function statementTruth(q, key) {
  const ex = q.expl;
  if (typeof key === 'string') { // ア〜エ
    const it = ex && ex.items && ex.items.find(i => i.label === key);
    return it ? it.ok : null;
  }
  if (ex && ex.choices && ex.choices[key] && typeof ex.choices[key].ok === 'boolean') return ex.choices[key].ok;
  const pol = polarity(q), ans = currentAnswer(q);
  if (q.law && q.law.status === 'obsolete') return null;
  if (pol === 'pos' && ans.length === 1) return ans[0] === key + 1;
  if (pol === 'neg' && ans.length === 1) return ans[0] !== key + 1;
  return null;
}

/* ---------- 演習：範囲選択 ---------- */
function setupPractice() {
  const sel = $('#book');
  const books = S.books.length ? S.books : [
    { id: 'kiso1', label: '基礎編（1冊目の教科書）', pages: [] }, { id: 'oyo1', label: '応用編① 権利関係', pages: [] },
    { id: 'oyo2', label: '応用編② 宅建業法', pages: [] }, { id: 'oyo3', label: '応用編③ 法令上の制限・税・価格', pages: [] }];
  if (!S.books.length) S.books = books;
  sel.innerHTML = books.map(b => `<option value="${b.id}">${esc(b.label)}</option>`).join('');
  const last = S.set.range || {};
  if (last.book && bookOf(last.book)) sel.value = last.book;
  fillPages(last.from, last.to);
  sel.onchange = () => { fillPages(); updateHit(); };
  $('#pfrom').onchange = () => { if (+$('#pto').value < +$('#pfrom').value) $('#pto').value = $('#pfrom').value; updateHit(); };
  $('#pto').onchange = () => { if (+$('#pto').value < +$('#pfrom').value) $('#pfrom').value = $('#pto').value; updateHit(); };
  segInit('#mode', updateHit); segInit('#filter', updateHit);
  $('#count').value = String(S.set.count ?? 20);
  $('#count').onchange = () => { S.set.count = +$('#count').value; saveSet(); updateHit(); };
  $('#order').value = S.set.order || 'freq';
  $('#order').onchange = () => { S.set.order = $('#order').value; saveSet(); updateHit(); };
  $('#hideChanged').onchange = updateHit;
  $('#start').onclick = startPractice;
  updateHit();
}
function fillPages(from, to) {
  const b = bookOf($('#book').value);
  let pages = b.pages && b.pages.length ? b.pages : [];
  if (!pages.length) { const max = b.maxPage || 230; pages = Array.from({ length: max }, (_, i) => ({ p: i + 1 })); }
  const opt = pages.map(pg => `<option value="${pg.p}">p.${pg.p}${pg.s ? '　' + (pg.start ? '▶ ' : '') + esc(pg.s.slice(0, 30)) : ''}</option>`).join('');
  $('#pfrom').innerHTML = opt; $('#pto').innerHTML = opt;
  const first = Math.max(0, pages.findIndex(x => x.start)); // 前付け（目次など）は既定の範囲から外す
  $('#pfrom').value = from && pages.some(x => x.p == from) ? from : pages[first].p;
  $('#pto').value = to && pages.some(x => x.p == to) ? to : pages[Math.min(pages.length - 1, first + 9)].p;
}
function segInit(id, cb) {
  $$(id + ' button').forEach(btn => btn.onclick = () => { $$(id + ' button').forEach(x => x.classList.toggle('on', x === btn)); cb && cb(); });
}
function segVal(id) { return $(id + ' button.on').dataset.v; }

function lastAtt(key) { const a = S.prog.att[key]; return a && a.length ? a[a.length - 1] : null; }
function passFilter(key, filter) {
  if (filter === 'all') return true;
  const la = lastAtt(key);
  if (filter === 'new') return !la;
  if (filter === 'wrong') return la && !la[1];
  if (filter === 'due') { const s = S.prog.srs[key]; return s && s.d <= Date.now(); }
  return true;
}
function buildItems() {
  const book = $('#book').value, from = +$('#pfrom').value, to = +$('#pto').value;
  const mode = segVal('#mode'), filter = segVal('#filter'), hide = $('#hideChanged').checked;
  const inRange = ps => ps.some(p => p >= from && p <= to);
  const firstPage = ps => Math.min(...ps.filter(p => p >= from && p <= to));
  let items = [];
  if (mode === 'mc' || mode === 'tf') {
    for (const q of S.qs) {
      // 範囲の判定は、解説の引用頁（本文を確認済み）を優先。引用頁がない問題だけ自動推定の頁を使う
      const ps = q.cp ? (q.cp[book] || []) : pageRange(q.refs, book);
      if (!ps.length || !inRange(ps)) continue;
      if (hide && q.law && (q.law.status === 'obsolete' || (mode === 'mc' && q.law.status === 'revised' && !currentAnswer(q).length))) continue;
      const qp = ps;
      const year = (S.examById[q.exam] || {}).year || 0;
      if (mode === 'mc') items.push({ kind: 'mc', key: q.id, q, page: firstPage(ps), freq: freqOf(book, qp, from, to), year });
      else {
        const pol = polarity(q);
        const keys = (pol === 'count' || pol === 'combo') ? (q.items || []).map(i => i.label) : [0, 1, 2, 3];
        for (const k of keys) {
          const truth = statementTruth(q, k);
          if (truth === null) continue;
          // 記述ごとの参照ページ（解説の引用 → 自動対応付け の順）で絞る
          const ec = typeof k === 'string' ? (q.expl?.items || []).find(i => i.label === k) : q.expl?.choices?.[k];
          let cp = ec && ec.cite ? ec.cite.filter(c => c[0] === book).map(c => c[1]) : [];
          if (!cp.length) { const r = typeof k === 'string' ? q.iref?.[k] : q.cref?.[k]; cp = (r || []).filter(c => c[0] === book).map(c => c[1]); }
          if (cp.length && !cp.some(p => p >= from - 1 && p <= to + 1)) continue;
          items.push({ kind: 'tf', key: `${q.id}#${typeof k === 'string' ? k : k + 1}`, q, k, truth, page: firstPage(ps), freq: freqOf(book, cp.length ? cp : qp, from, to), year });
        }
      }
    }
  } else if (mode === 'kb' || mode === 'kt') {
    for (const k of S.kami) {
      const ps = pageRange(k.refs, book);
      if (!ps.length || !inRange(ps)) continue;
      const freq = freqOf(book, ps, from, to), imp = k.importance || 0;
      if (mode === 'kb') { if (k.choices && k.choices.length) items.push({ kind: 'kb', key: 'kb:' + k.id, k, page: firstPage(ps), freq, imp }); }
      else (k.mini || []).forEach((m, j) => items.push({ kind: 'kt', key: `kb:${k.id}#${j + 1}`, k, m, j, page: firstPage(ps), freq, imp }));
    }
  } else {
    const bk = bookOf(book) || {};
    for (const t of S.tq) {
      if (t.unsure || t.book !== book || t.page < from || t.page > to) continue;
      items.push({ kind: 'tq', key: 'tq:' + t.id, t, page: t.page, freq: (bk.secMax || {})[t.page] || 0 });
    }
  }
  items = items.filter(it => passFilter(it.key, filter));
  const order = $('#order').value;
  const byPage = (a, b) => a.page - b.page || (a.key > b.key ? 1 : -1);
  if (order === 'random') items.sort(() => Math.random() - .5);
  else if (order === 'page') items.sort(byPage);
  else items.sort((a, b) => (b.freq || 0) - (a.freq || 0) || (b.imp || 0) - (a.imp || 0) || (b.year || 0) - (a.year || 0) || byPage(a, b));
  return items;
}
function updateHit() {
  const items = buildItems();
  const mode = segVal('#mode');
  const unit = mode === 'tf' ? '肢' : '問';
  let extra = '';
  if (mode === 'mc') { const n = items.filter(i => i.q.law && (i.q.law.status === 'revised' || i.q.law.status === 'obsolete')).length; extra = n ? `（うち法改正の影響あり ${n}問）` : ''; }
  const noData = mode === 'tq' ? !S.tq.length : (mode === 'kb' || mode === 'kt') ? !S.kami.length : !S.qs.length;
  const hot = items.filter(i => Math.round(i.freq || 0) >= 15).length;
  const hotTxt = hot ? `<br><span class="note">うち過去${S.nExams}回中15回以上出たテーマ：${hot}${unit}${$('#order').value === 'freq' ? '（この順に先に出ます）' : ''}</span>` : '';
  const cnt = +$('#count').value, take = cnt && cnt < items.length ? cnt : items.length;
  const takeTxt = take < items.length ? `　→ そのうち <b>${take}</b> ${unit}を出題` : '';
  $('#hit').innerHTML = noData ? '<span class="note">この形式のデータはまだ準備中です。</span>'
    : `この範囲の出題：<b>${items.length}</b> ${unit}${takeTxt} ${extra}${hotTxt}`;
  $('#start').disabled = !items.length;
}
function markRead(book, from, to) {
  const r = (S.prog.read[book] = S.prog.read[book] || []);
  r.push([from, to]); r.sort((a, b) => a[0] - b[0]);
  const m = [];
  for (const x of r) { if (m.length && x[0] <= m[m.length - 1][1] + 1) m[m.length - 1][1] = Math.max(m[m.length - 1][1], x[1]); else m.push([...x]); }
  S.prog.read[book] = m;
}
const MODE_LABEL = { mc: '過去問 4肢択一', tf: '過去問 一問一答', kb: '問題集 4肢択一', kt: '問題集 一問一答', tq: 'テキストの○×' };
function startPractice() {
  let items = buildItems();
  if (!items.length) return;
  const cnt = +$('#count').value;
  if (cnt && items.length > cnt) items = items.slice(0, cnt);  // 並び順（頻度順など）の先頭から
  const book = $('#book').value, from = +$('#pfrom').value, to = +$('#pto').value, mode = segVal('#mode');
  S.set.range = { book, from, to }; saveSet();
  markRead(book, from, to); saveProg();
  startSession(items, { book, from, to, mode });
}
function startSession(items, meta) {
  S.session = { items, i: 0, answers: {}, start: Date.now(), meta, saved: false };
  $('#setup').classList.add('hidden'); $('#report').classList.add('hidden'); $('#quiz').classList.remove('hidden');
  renderItem();
}
function backToSetup() {
  $('#quiz').classList.add('hidden'); $('#report').classList.add('hidden'); $('#setup').classList.remove('hidden');
  updateHit(); window.scrollTo(0, 0);
}
$('#quit').onclick = () => {
  const n = S.session ? Object.keys(S.session.answers).length : 0;
  if (n && !S.session.saved && confirm(`${n}問に解答済みです。結果レポートを見てから戻りますか？\n（キャンセルでそのまま範囲選択へ）`)) { showReport(); return; }
  backToSetup();
};
$('#finish').onclick = () => {
  if (!Object.keys(S.session.answers).length) { toast('まだ1問も解答していません'); return; }
  showReport();
};
$('#prev').onclick = () => { if (S.session.i > 0) { S.session.i--; renderItem(); } };
$('#next').onclick = () => {
  if (S.session.i < S.session.items.length - 1) { S.session.i++; renderItem(); }
  else showReport();
};

/* ---------- 結果レポート ---------- */
function itemLabel(it) {
  if (it.kind === 'mc') return examLabel(it.q);
  if (it.kind === 'tf') return `${examLabel(it.q)} ${typeof it.k === 'string' ? '記述' + it.k : '肢' + (it.k + 1)}`;
  if (it.kind === 'kb' || it.kind === 'kt') return `問題集 第${it.k.chapter}章 問${String(it.k.no).padStart(3, '0')}${it.kind === 'kt' ? ` 一問一答(${it.j + 1})` : ''}`;
  return `${BOOK_SHORT[it.t.book]} p.${it.t.page} Q${it.t.no}`;
}
function itemText(it) {
  const t = it.kind === 'mc' ? it.q.stem
    : it.kind === 'tf' ? (typeof it.k === 'string' ? (it.q.items.find(i => i.label === it.k) || {}).text : it.q.choices[it.k])
    : it.kind === 'kb' ? it.k.stem : it.kind === 'kt' ? it.m.q : it.t.q;
  return (t || '').length > 60 ? t.slice(0, 60) + '…' : (t || '');
}
function itemSubject(it) { return it.q ? it.q.subject : it.k ? it.k.subject : it.t.subject; }
function sectionOf(book, p) {
  const bk = bookOf(book), e = bk && (bk.pages || []).find(x => x.p === p);
  return e && e.s ? e.s : `p.${p}`;
}
function showReport() {
  const s = S.session, m = s.meta || {};
  const done = s.items.filter(it => s.answers[it.key] !== undefined);
  const ok = done.filter(it => s.answers[it.key]).length, n = done.length;
  const pct = n ? Math.round(ok / n * 100) : 0;
  const dur = Math.round((Date.now() - s.start) / 1000);
  const durTxt = dur >= 60 ? `${Math.floor(dur / 60)}分${dur % 60}秒` : `${dur}秒`;
  const unit = m.mode === 'tf' ? '肢' : '問';
  if (!s.saved && n) {  // 記録タブの「最近の演習」に残す
    S.prog.sessions = S.prog.sessions || [];
    S.prog.sessions.push({ ts: Date.now(), book: m.book, from: m.from, to: m.to, mode: m.mode, n, ok, dur, total: s.items.length });
    if (S.prog.sessions.length > 200) S.prog.sessions = S.prog.sessions.slice(-200);
    saveProg(); s.saved = true;
  }
  const tally = keyFn => {
    const t = {};
    for (const it of done) { const k = keyFn(it); const x = (t[k] = t[k] || [0, 0]); x[1]++; if (s.answers[it.key]) x[0]++; }
    return Object.entries(t);
  };
  const row = ([k, [o, a]]) => {
    const p = Math.round(o / a * 100);
    return `<tr><td>${esc(k)}</td><td style="width:34%"><div class="bar"><i style="width:${p}%"></i></div></td><td class="num ${p < 60 ? 'weak' : ''}">${p}%</td><td class="num">${o}/${a}</td></tr>`;
  };
  const bySec = tally(it => sectionOf(m.book, it.page)).sort((a, b) => a[1][0] / a[1][1] - b[1][0] / b[1][1]);
  const bySub = tally(it => itemSubject(it) || '—');
  const hot = done.filter(it => Math.round(it.freq || 0) >= 15), hotOk = hot.filter(it => s.answers[it.key]).length;
  const wrong = done.filter(it => !s.answers[it.key]);
  const verdict = pct >= 80 ? 'よくできました。この範囲は定着しています。'
    : pct >= 60 ? 'あと一歩です。間違えた問題の解説を見直しましょう。'
    : 'テキストの該当ページを読み直してから、もう一度解いてみましょう。';
  const r = $('#report');
  r.innerHTML = `<h2>結果レポート</h2>
    <div class="note">${esc(MODE_LABEL[m.mode] || '')}　${esc((bookOf(m.book) || {}).label || '')} p.${m.from}〜${m.to}</div>
    <div class="rep-score"><span class="big" style="color:var(${pct >= 70 ? '--ok' : '--ng'})">${pct}%</span>
      <span>${ok} / ${n} ${unit} 正解${n < s.items.length ? `（全${s.items.length}${unit}中 ${n}${unit}を解答）` : ''}</span>
      <span class="note">所要 ${durTxt}</span></div>
    <p>${verdict}</p>
    ${hot.length ? `<p class="note">過去${S.nExams}回中15回以上出たテーマ：${hotOk} / ${hot.length} 正解</p>` : ''}
    <div class="rep-sec"><h2>節ごとの正答率（苦手な順）</h2><table class="stat">${bySec.map(row).join('')}</table></div>
    ${bySub.length > 1 ? `<div class="rep-sec"><h2>分野ごとの正答率</h2><table class="stat">${bySub.map(row).join('')}</table></div>` : ''}
    <div class="rep-sec"><h2>間違えた${unit}（${wrong.length}）</h2>
      ${wrong.length ? `<ul class="rep-list">${wrong.map(it => `<li data-i="${s.items.indexOf(it)}"><span class="mk x">×</span><span><span class="lb">${esc(itemLabel(it))}${it.freq ? `　過去${S.nExams}回中${Math.round(it.freq)}回出題` : ''}</span>${esc(itemText(it))}</span></li>`).join('')}</ul>
        <p class="note">タップすると、その問題の解説を見直せます。</p>` : '<p class="note">全問正解です。</p>'}</div>
    <div class="btnrow">
      ${wrong.length ? `<button class="primary" id="repRetry">間違えた${unit}だけもう一度（${wrong.length}）</button>` : ''}
      <button class="ghost" id="repAll">全問の解説を見直す</button>
      <button class="ghost" id="repBack">範囲選択へ戻る</button>
    </div>`;
  $('#quiz').classList.add('hidden'); $('#setup').classList.add('hidden'); r.classList.remove('hidden');
  window.scrollTo(0, 0);
  $$('.rep-list li', r).forEach(li => li.onclick = () => reviewAt(+li.dataset.i));
  if ($('#repRetry')) $('#repRetry').onclick = () => startSession(wrong.map(it => ({ ...it, picked: undefined })), { ...m });
  $('#repAll').onclick = () => reviewAt(s.items.indexOf(done[0]));
  $('#repBack').onclick = backToSetup;
}
function reviewAt(i) {
  S.session.i = Math.max(0, i);
  $('#report').classList.add('hidden'); $('#quiz').classList.remove('hidden');
  renderItem();
}

/* ---------- 出題の描画 ---------- */
function renderStem(q) {
  let h = esc(q.stem);
  if (q.items && q.items.length) h += '<ul class="items">' + q.items.map(i => `<li>${esc(i.label)}　${esc(i.text)}</li>`).join('') + '</ul>';
  return h;
}
function renderItem() {
  const s = S.session, it = s.items[s.i];
  $('#qpos').textContent = `${s.i + 1} / ${s.items.length}`;
  $('#result').classList.add('hidden'); $('#qnav').classList.add('hidden');
  const ans = $('#answers'); ans.className = 'answers';
  if (it.kind === 'mc') {
    const q = it.q;
    $('#qmeta').innerHTML = `<span class="tag">${esc(examLabel(q))}</span>${subjTag(q.subject)}${freqTag(it.freq)}${lawTag(q)}`;
    $('#qbody').innerHTML = renderStem(q);
    ans.innerHTML = q.choices.map((c, i) => `<button data-i="${i}"><span class="n">${i + 1}</span><span>${esc(c)}</span></button>`).join('');
    $$('button', ans).forEach(b => b.onclick = () => answerMC(+b.dataset.i));
  } else if (it.kind === 'tf') {
    const q = it.q;
    const text = typeof it.k === 'string' ? q.items.find(i => i.label === it.k).text : q.choices[it.k];
    $('#qmeta').innerHTML = `<span class="tag">${esc(examLabel(q))} ${typeof it.k === 'string' ? '記述' + it.k : '肢' + (it.k + 1)}</span>${subjTag(q.subject)}${freqTag(it.freq)}${lawTag(q)}`;
    const ctx = q.stem.replace(/次の(記述|うち).*$/, '').replace(/に関する$/, 'に関して');
    const hint = /違反|不適当|不適切/.test(q.stem) ? '<div class="note">（○＝適法・妥当、×＝違反・不適当）</div>' : '';
    $('#qbody').innerHTML = `<div class="note">${esc(ctx)}</div><div style="margin-top:6px"><b>${esc(text)}</b></div>${hint}`;
    ans.classList.add('tf');
    ans.innerHTML = `<button data-v="1">○</button><button data-v="0">×</button>`;
    $$('button', ans).forEach(b => b.onclick = () => answerTF(b.dataset.v === '1'));
  } else if (it.kind === 'kb' || it.kind === 'kt') {
    const k = it.k;
    $('#qmeta').innerHTML = kamiMeta(k, it.kind === 'kt' ? `一問一答(${it.j + 1})` : '') + freqTag(it.freq);
    if (it.kind === 'kb') {
      $('#qbody').innerHTML = renderStem(k);
      ans.innerHTML = k.choices.map((c, i) => `<button data-i="${i}"><span class="n">${i + 1}</span><span>${esc(c)}</span></button>`).join('');
      $$('button', ans).forEach(b => b.onclick = () => answerKB(+b.dataset.i));
    } else {
      $('#qbody').innerHTML = `<b>${esc(it.m.q)}</b>`;
      ans.classList.add('tf');
      ans.innerHTML = `<button data-v="1">○</button><button data-v="0">×</button>`;
      $$('button', ans).forEach(b => b.onclick = () => answerKT(b.dataset.v === '1' ? 'o' : 'x'));
    }
  } else {
    const t = it.t;
    $('#qmeta').innerHTML = `<span class="tag">${esc(BOOK_SHORT[t.book])} p.${t.page} の問題</span>${t.subject ? subjTag(t.subject) : ''}${freqTag(it.freq)}`;
    $('#qbody').innerHTML = esc(t.q);
    if (t.kind === 'tf') {
      ans.classList.add('tf');
      ans.innerHTML = `<button data-v="1">○</button><button data-v="0">×</button>`;
      $$('button', ans).forEach(b => b.onclick = () => answerTQ(b.dataset.v === '1' ? 'o' : 'x'));
    } else {
      ans.innerHTML = t.choices.map((c, i) => `<button data-i="${i}"><span class="n">${i + 1}</span><span>${esc(c)}</span></button>`).join('');
      $$('button', ans).forEach(b => b.onclick = () => answerTQ(+b.dataset.i + 1));
    }
  }
  if (s.answers[it.key] !== undefined) showDone(it);
  window.scrollTo(0, 0);
}
function record(key, ok, choice) {
  const a = (S.prog.att[key] = S.prog.att[key] || []);
  const now = Date.now();
  a.push([now, ok ? 1 : 0, choice]);
  if (a.length > 30) a.splice(0, a.length - 30);
  const cur = S.prog.srs[key] || { b: 0 };
  const b = ok ? Math.min(cur.b + 1, SRS_DAYS.length) : 1;
  S.prog.srs[key] = { b, d: now + SRS_DAYS[Math.max(0, b - 1)] * DAY, u: now };
  saveProg();
}
function answerMC(i) {
  const it = S.session.items[S.session.i]; if (S.session.answers[it.key] !== undefined) return;
  const ans = currentAnswer(it.q), ok = ans.includes(i + 1);
  S.session.answers[it.key] = ok; it.picked = i;
  record(it.key, ok, i + 1); showDone(it);
}
function answerTF(v) {
  const it = S.session.items[S.session.i]; if (S.session.answers[it.key] !== undefined) return;
  const ok = v === it.truth; S.session.answers[it.key] = ok; it.picked = v;
  record(it.key, ok, v ? 'o' : 'x'); showDone(it);
}
function answerTQ(v) {
  const it = S.session.items[S.session.i]; if (S.session.answers[it.key] !== undefined) return;
  const ok = String(v) === String(it.t.answer); S.session.answers[it.key] = ok; it.picked = v;
  record(it.key, ok, v); showDone(it);
}
function answerKB(i) {
  const it = S.session.items[S.session.i]; if (S.session.answers[it.key] !== undefined) return;
  const ok = (it.k.answer || []).includes(i + 1);
  S.session.answers[it.key] = ok; it.picked = i;
  record(it.key, ok, i + 1); showDone(it);
}
function answerKT(v) {
  const it = S.session.items[S.session.i]; if (S.session.answers[it.key] !== undefined) return;
  const ok = v === it.m.answer; S.session.answers[it.key] = ok; it.picked = v;
  record(it.key, ok, v); showDone(it);
}
function kamiMeta(k, extra) {
  const star = k.importance ? `<span class="tag">重要度 ${'★'.repeat(k.importance)}</span>` : '';
  const src = k.source ? `<span class="tag">${esc(k.source)}</span>` : '';
  return `<span class="tag">問題集 第${k.chapter}章 問${String(k.no).padStart(3, '0')}${extra ? ' ' + esc(extra) : ''}</span>${subjTag(k.subject)}${k.theme ? `<span class="tag">${esc(k.theme)}</span>` : ''}${star}${src}`;
}
function kamiCites(k) {
  // 連続する頁だけをまとめる（例 [41,42,70] → p.41–42, p.70）
  const runs = ps => { const s = [...ps].sort((a, b) => a - b), out = []; for (const p of s) { const r = out[out.length - 1]; if (r && p === r[1] + 1) r[1] = p; else out.push([p, p]); } return out; };
  const tx = Object.entries(k.refs || {}).flatMap(([b, ps]) => runs(ps).map(([a, z]) => cite([b, a, z]))).join('');
  const kp = k.pages && k.pages.length ? `<span class="cite">問題集 p.${esc(k.pages[0])}${k.pages[1] ? '–' + esc(k.pages[1]) : ''}</span>` : '';
  return `<div class="row">参照：${tx}${kp}</div>`;
}
function kamiExplHTML(k) {
  let h = '<div class="expl">';
  const rows = (k.expl_items && k.expl_items.length) ? k.expl_items.map(e => ['記述' + e.label, e]) : (k.expl_choices || []).map((e, i) => ['肢' + (i + 1), e]);
  for (const [label, e] of rows) h += `<div class="row"><b>${esc(label)}</b> <span class="mark ${e.ok ? 'o' : 'x'}">${e.ok ? '○' : '×'}</span>${esc(e.text)}</div>`;
  if (k.ken) h += `<div class="row kenpoint">${/^\S{1,12}のポイント/.test(k.ken) ? '' : "<b>Ken's Point</b>　"}${esc(k.ken)}</div>`;
  if (k.law) h += `<div class="lawnote">⚠ ${esc(k.law)}</div>`;
  return h + kamiCites(k) + '</div>';
}
function showDone(it) {
  const ok = S.session.answers[it.key];
  const res = $('#result'); res.classList.remove('hidden'); $('#qnav').classList.remove('hidden');
  const ansEl = $('#answers');
  let html = '';
  if (it.kind === 'kb') {
    const k = it.k, ans = k.answer || [];
    $$('button', ansEl).forEach(b => { const i = +b.dataset.i; b.disabled = true; if (ans.includes(i + 1)) b.classList.add('correct'); else if (i === it.picked) b.classList.add('wrong'); });
    res.innerHTML = `<div class="verdict ${ok ? 'ok' : 'ng'}">${ok ? '○ 正解' : '× 不正解'}　正解は ${ans.join('・')}</div>` + kamiExplHTML(it.k);
    return;
  }
  if (it.kind === 'kt') {
    const a = it.m.answer;
    $$('button', ansEl).forEach(b => { b.disabled = true; const v = b.dataset.v === '1' ? 'o' : 'x'; if (v === a) b.classList.add('correct'); else if (v === it.picked) b.classList.add('wrong'); });
    res.innerHTML = `<div class="verdict ${ok ? 'ok' : 'ng'}">${ok ? '○ 正解' : '× 不正解'}　正解は ${a === 'o' ? '○' : '×'}</div><div class="expl"><div class="row">${esc(it.m.expl)}</div>${kamiCites(it.k)}</div>`;
    return;
  }
  if (it.kind === 'mc') {
    const q = it.q, ans = currentAnswer(q);
    $$('button', ansEl).forEach(b => { const i = +b.dataset.i; b.disabled = true; if (ans.includes(i + 1)) b.classList.add('correct'); else if (i === it.picked) b.classList.add('wrong'); });
    const ansTxt = ans.length ? `正解は ${ans.join('・')}` : '2027年基準では正解の選択肢がありません';
    const old = q.law && q.law.status === 'revised' && (q.answer || []).join() !== ans.join() ? `（出題当時の正解は ${(q.answer || []).join('・')}）` : '';
    html = `<div class="verdict ${ok ? 'ok' : 'ng'}">${ok ? '○ 正解' : '× 不正解'}　${ansTxt}${old}</div>` + explHTML(q, null);
  } else if (it.kind === 'tf') {
    $$('button', ansEl).forEach(b => { b.disabled = true; const v = b.dataset.v === '1'; if (v === it.truth) b.classList.add('correct'); else if (v === it.picked) b.classList.add('wrong'); });
    html = `<div class="verdict ${ok ? 'ok' : 'ng'}">${ok ? '○ 正解' : '× 不正解'}　この記述は「${it.truth ? '正しい（○）' : '誤り（×）'}」</div>` + explHTML(it.q, it.k);
  } else {
    const t = it.t;
    $$('button', ansEl).forEach(b => { b.disabled = true; const v = b.dataset.v ? (b.dataset.v === '1' ? 'o' : 'x') : String(+b.dataset.i + 1); if (v === String(t.answer)) b.classList.add('correct'); else if (v === String(it.picked)) b.classList.add('wrong'); });
    html = `<div class="verdict ${ok ? 'ok' : 'ng'}">${ok ? '○ 正解' : '× 不正解'}　正解は ${t.answer === 'o' ? '○' : t.answer === 'x' ? '×' : t.answer}</div>`
      + `<div class="expl">${t.expl ? esc(t.expl) : ''} ${cites(t.cite || [[t.book, t.page]])}</div>`;
  }
  res.innerHTML = html;
}
function explHTML(q, only) {
  const ex = q.expl;
  let h = '';
  if (q.law && q.law.status !== 'ok' && q.law.note) h += `<div class="lawnote">⚠ ${esc(q.law.note)}</div>`;
  if (!ex) {
    const refs = Object.entries(q.refs || {}).map(([b, ps]) => ps.length ? cite([b, Math.min(...ps), Math.max(...ps)]) : '').join('');
    return h + `<div class="expl pending">解説は準備中です。関連ページ：${refs || '—'}</div>`;
  }
  h += '<div class="expl">';
  if (ex.summary && only === null) h += `<div class="row">${esc(ex.summary)}</div>`;
  const rows = [];
  (ex.items || []).forEach(i => rows.push({ key: i.label, label: '記述' + i.label, r: i }));
  (ex.choices || []).forEach((c, i) => rows.push({ key: i, label: '肢' + (i + 1), r: c }));
  for (const row of rows) {
    if (only !== null && row.key !== only) continue;
    if (!row.r || !row.r.text) continue;
    const mk = row.r.ok === true ? '<span class="mark o">○</span>' : row.r.ok === false ? '<span class="mark x">×</span>' : '';
    h += `<div class="row"><b>${esc(row.label)}</b> ${mk}${esc(row.r.text)} ${cites(row.r.cite)}</div>`;
  }
  return h + '</div>';
}

/* ---------- 本試験モード ---------- */
function setupExam() {
  const sel = $('#examSel');
  sel.innerHTML = [...S.exams].reverse().map(e => `<option value="${e.id}">${esc(e.label)}（合格点 ${e.pass_line}点）</option>`).join('');
  $('#examStart').onclick = startExam;
  $('#examQuit').onclick = () => { if (confirm('中断しますか？（解答は保存されません）')) endExamUI(); };
  $('#examSubmit').onclick = () => { if (confirm('採点しますか？')) submitExam(); };
  $('#examPrev').onclick = () => { if (S.exam.i > 0) { S.exam.i--; renderExamQ(); } };
  $('#examNext').onclick = () => { if (S.exam.i < S.exam.qs.length - 1) { S.exam.i++; renderExamQ(); } };
  renderExamHistory();
}
function startExam() {
  const e = S.examById[$('#examSel').value]; if (!e) return;
  const menjo = $('#examMenjo').checked;
  const qs = S.qs.filter(q => q.exam === e.id && !(menjo && q.no >= 46)).sort((a, b) => a.no - b.no);
  S.exam = { e, qs, menjo, i: 0, ans: {}, start: Date.now(), limit: (menjo ? 110 : 120) * 60000 };
  $('#examSetup').classList.add('hidden'); $('#examResult').classList.add('hidden'); $('#examRun').classList.remove('hidden');
  renderExamQ(); tickExam(); S.exam.timer = setInterval(tickExam, 1000);
}
function tickExam() {
  const left = Math.max(0, S.exam.limit - (Date.now() - S.exam.start));
  const h = Math.floor(left / 3600000), m = Math.floor(left / 60000) % 60, s = Math.floor(left / 1000) % 60;
  $('#examTimer').textContent = `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  if (left === 0) { toast('時間終了です。採点します'); submitExam(); }
}
function renderExamQ() {
  const x = S.exam, q = x.qs[x.i];
  $('#examSheet').innerHTML = x.qs.map((qq, i) => `<button class="${x.ans[qq.id] ? 'done' : ''} ${i === x.i ? 'cur' : ''}" data-i="${i}">${qq.no}</button>`).join('');
  $$('#examSheet button').forEach(b => b.onclick = () => { x.i = +b.dataset.i; renderExamQ(); });
  $('#examMeta').innerHTML = `<span class="tag">問${q.no}</span>${subjTag(q.subject)}`;
  $('#examBody').innerHTML = renderStem(q);
  $('#examAnswers').innerHTML = q.choices.map((c, i) => `<button data-i="${i}" class="${x.ans[q.id] === i + 1 ? 'picked' : ''}"><span class="n">${i + 1}</span><span>${esc(c)}</span></button>`).join('');
  $$('#examAnswers button').forEach(b => b.onclick = () => { x.ans[q.id] = +b.dataset.i + 1; if (x.i < x.qs.length - 1) x.i++; renderExamQ(); });
  window.scrollTo(0, 0);
}
function submitExam() {
  const x = S.exam; if (!x) return;
  clearInterval(x.timer);
  let score = x.menjo ? 5 : 0; const bySub = {};
  for (const q of x.qs) {
    const ok = examCorrect(q, x.ans[q.id]);
    if (ok) score++;
    const b = (bySub[q.subject] = bySub[q.subject] || [0, 0]); b[1]++; if (ok) b[0]++;
    if (x.ans[q.id]) record(q.id, ok, x.ans[q.id]);
  }
  const dur = Date.now() - x.start;
  S.prog.exams.push({ id: x.e.id, ts: Date.now(), score, menjo: x.menjo, dur });
  saveProg();
  const pass = score >= x.e.pass_line;
  const wrong = x.qs.filter(q => !examCorrect(q, x.ans[q.id]));
  const free = x.qs.filter(q => !currentAnswer(q).length || (q.law && q.law.status === 'obsolete')).map(q => q.no);
  $('#examRun').classList.add('hidden');
  const r = $('#examResult'); r.classList.remove('hidden');
  r.innerHTML = `<h2>${esc(x.e.label)} の結果</h2>
    <div class="big" style="color:var(${pass ? '--ok' : '--ng'})">${score} / 50 点　${pass ? '合格ライン到達' : '合格ラインまであと' + (x.e.pass_line - score) + '点'}</div>
    <p class="note">合格点 ${x.e.pass_line}点 ／ 所要 ${Math.round(dur / 60000)}分${x.menjo ? ' ／ 5問免除（問46〜50は加点済み）' : ''}${free.length ? ` ／ 法改正・統計で2027年基準の正解がない問${free.join('・')}は全員正解扱い` : ''}</p>
    <table class="stat"><tr><th>分野</th><th>正解</th></tr>${SUBJECTS.filter(s => bySub[s]).map(s => `<tr><td>${s}</td><td class="num">${bySub[s][0]} / ${bySub[s][1]}</td></tr>`).join('')}</table>
    <h2 style="margin-top:14px">間違えた問題（${wrong.length}）</h2>
    <div>${wrong.map(q => `<button class="ghost" style="margin:3px" data-q="${q.id}">問${q.no}</button>`).join('')}</div>
    <div class="btnrow"><button class="primary" id="examBack">戻る</button></div>`;
  $$('#examResult [data-q]').forEach(b => b.onclick = () => reviewQuestions([b.dataset.q, ...wrong.map(q => q.id).filter(id => id !== b.dataset.q)]));
  $('#examBack').onclick = endExamUI;
  S.exam = null;
}
function endExamUI() {
  if (S.exam) clearInterval(S.exam.timer);
  S.exam = null;
  $('#examRun').classList.add('hidden'); $('#examResult').classList.add('hidden'); $('#examSetup').classList.remove('hidden');
  renderExamHistory();
}
function renderExamHistory() {
  const h = [...S.prog.exams].reverse().slice(0, 12);
  $('#examHistory').innerHTML = h.length ? `<h2 style="margin-top:16px">これまでの結果</h2><table class="stat">${h.map(x => {
    const e = S.examById[x.id]; const d = new Date(x.ts);
    return `<tr><td>${d.getMonth() + 1}/${d.getDate()}</td><td>${esc(e ? e.label : x.id)}</td><td class="num">${x.score}点${x.menjo ? '（免除）' : ''}</td><td>${e && x.score >= e.pass_line ? '○' : ''}</td></tr>`;
  }).join('')}</table>` : '';
}
/* 解説の見直し（本試験の結果などから） */
function reviewQuestions(ids) {
  const items = ids.map(id => S.qById[id]).filter(Boolean).map(q => ({ kind: 'mc', key: q.id, q, page: 0 }));
  S.session = { items, i: 0, answers: {} };
  showView('practice');
  $('#setup').classList.add('hidden'); $('#quiz').classList.remove('hidden');
  renderItem();
}

/* ---------- 記録 ---------- */
function renderStats() {
  const now = Date.now();
  const days = daysLeft();
  const keys = Object.keys(S.prog.att);
  const mcKeys = keys.filter(k => !k.includes('#') && !k.startsWith('tq:') && !k.startsWith('kb:'));
  const tfKeys = keys.filter(k => k.includes('#') && !k.startsWith('kb:'));
  const kbKeys = keys.filter(k => k.startsWith('kb:'));
  const acc = ks => { let n = 0, o = 0; ks.forEach(k => { const a = lastAtt(k); if (a) { n++; o += a[1]; } }); return [o, n]; };
  const [mo, mn] = acc(mcKeys), [to, tn] = acc(tfKeys), [ko, kn] = acc(kbKeys);
  const due = Object.values(S.prog.srs).filter(s => s.d <= now).length;
  // 分野別（4肢・一問一答の直近結果）
  const bySub = {};
  for (const k of [...mcKeys, ...tfKeys]) {
    const q = S.qById[k.split('#')[0]]; if (!q) continue;
    const a = lastAtt(k); const b = (bySub[q.subject] = bySub[q.subject] || [0, 0]); b[1]++; b[0] += a[1];
  }
  // 直近14日の回答数
  const daily = Array(14).fill(0);
  for (const a of Object.values(S.prog.att)) for (const x of a) { const d = Math.floor((startOfDay(now) - startOfDay(x[0])) / DAY); if (d >= 0 && d < 14) daily[13 - d]++; }
  const dmax = Math.max(1, ...daily);
  // 読んだ範囲
  const readRows = S.books.map(b => {
    const r = S.prog.read[b.id] || []; const total = b.pages && b.pages.length ? b.pages.length : (b.maxPage || 0);
    const pagesRead = b.pages && b.pages.length ? b.pages.filter(p => r.some(x => p.p >= x[0] && p.p <= x[1])).length : 0;
    const pct = total ? Math.round(pagesRead / total * 100) : 0;
    return `<tr><td>${esc(b.label)}</td><td style="width:40%"><div class="bar"><i style="width:${pct}%"></i></div></td><td class="num">${pct}%</td></tr>`;
  }).join('');
  $('#stats').innerHTML = `
    <div class="kpis">
      <div class="kpi"><div class="l">試験まで</div><div class="big">${days}<small style="font-size:.5em">日</small></div></div>
      <div class="kpi"><div class="l">過去問（4肢）正答率</div><div class="big">${mn ? Math.round(mo / mn * 100) : '–'}<small style="font-size:.5em">%</small></div><div class="l">${mo}/${mn}問</div></div>
      <div class="kpi"><div class="l">一問一答 正答率</div><div class="big">${tn ? Math.round(to / tn * 100) : '–'}<small style="font-size:.5em">%</small></div><div class="l">${to}/${tn}肢</div></div>
      <div class="kpi"><div class="l">問題集 正答率</div><div class="big">${kn ? Math.round(ko / kn * 100) : '–'}<small style="font-size:.5em">%</small></div><div class="l">${ko}/${kn}問</div></div>
      <div class="kpi"><div class="l">今日の復習</div><div class="big">${due}</div><div class="l">「復習日が来た」で出題</div></div>
    </div>
    <h2>直近14日の回答数</h2>
    <div style="display:flex;gap:3px;align-items:flex-end;height:70px;margin-bottom:14px">${daily.map(v => `<div title="${v}" style="flex:1;background:var(--main2);opacity:${v ? 1 : .15};height:${Math.max(4, v / dmax * 70)}px;border-radius:3px"></div>`).join('')}</div>
    <h2>分野別の正答率（直近の結果）</h2>
    <table class="stat">${SUBJECTS.map(s => { const b = bySub[s] || [0, 0]; const p = b[1] ? Math.round(b[0] / b[1] * 100) : 0; return `<tr><td>${subjTag(s)}</td><td style="width:40%"><div class="bar"><i style="width:${p}%"></i></div></td><td class="num">${b[1] ? p + '%' : '–'}</td><td class="num">${b[0]}/${b[1]}</td></tr>`; }).join('')}</table>
    <h2 style="margin-top:14px">テキストの演習済み範囲</h2>
    <table class="stat">${readRows}</table>
    <h2 style="margin-top:14px">最近の演習</h2>
    ${(S.prog.sessions || []).length ? `<table class="stat">${[...S.prog.sessions].reverse().slice(0, 15).map(x => {
      const d = new Date(x.ts), p = x.n ? Math.round(x.ok / x.n * 100) : 0;
      return `<tr><td>${d.getMonth() + 1}/${d.getDate()}</td><td>${esc(BOOK_SHORT[x.book] || x.book)} p.${x.from}〜${x.to}<br><span class="note">${esc(MODE_LABEL[x.mode] || '')}</span></td><td class="num ${p < 60 ? 'weak' : ''}">${p}%</td><td class="num">${x.ok}/${x.n}</td></tr>`;
    }).join('')}</table>` : '<p class="note">演習を終えると、ここに結果が残ります。</p>'}`;
}
function startOfDay(t) { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); }
function daysLeft() { const d = new Date(S.set.examDate + 'T00:00:00'); return Math.max(0, Math.ceil((d - startOfDay(Date.now())) / DAY)); }
function renderCountdown() { $('#countdown').textContent = `試験まで ${daysLeft()}日`; }

/* ---------- Gist 同期 ---------- */
function token() { return localStorage.getItem('tk_token') || ''; }
async function gh(path, opt = {}) {
  const r = await fetch('https://api.github.com' + path, {
    ...opt, headers: { Authorization: 'Bearer ' + token(), Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', ...(opt.body ? { 'Content-Type': 'application/json' } : {}) },
  });
  if (!r.ok) { const e = new Error('GitHub ' + r.status); e.status = r.status; throw e; }
  return r.status === 204 ? null : r.json();
}
async function findGist() {
  if (S.set.gistId) return S.set.gistId;
  for (let p = 1; p <= 5; p++) {
    const list = await gh(`/gists?per_page=100&page=${p}`);
    const g = list.find(g => g.files && g.files[GIST_FILE]);
    if (g) { S.set.gistId = g.id; saveSet(); return g.id; }
    if (list.length < 100) break;
  }
  const g = await gh('/gists', { method: 'POST', body: JSON.stringify({ description: '宅建2027 学習ノート 同期データ（自動作成）', public: false, files: { [GIST_FILE]: { content: JSON.stringify(S.prog) } } }) });
  S.set.gistId = g.id; saveSet(); return g.id;
}
function mergeProg(a, b) {
  const m = emptyProg();
  m.upd = Math.max(a.upd || 0, b.upd || 0);
  for (const src of [a, b]) {
    for (const [k, arr] of Object.entries(src.att || {})) {
      const t = (m.att[k] = m.att[k] || []);
      for (const x of arr) if (!t.some(y => y[0] === x[0])) t.push(x);
    }
    for (const [k, s] of Object.entries(src.srs || {})) if (!m.srs[k] || (s.u || 0) > (m.srs[k].u || 0)) m.srs[k] = s;
    for (const e of src.exams || []) if (!m.exams.some(y => y.ts === e.ts)) m.exams.push(e);
    for (const e of src.sessions || []) if (!m.sessions.some(y => y.ts === e.ts)) m.sessions.push(e);
    for (const [bk, rs] of Object.entries(src.read || {})) for (const r of rs) { m.read[bk] = m.read[bk] || []; m.read[bk].push(r); }
  }
  for (const k in m.att) m.att[k].sort((x, y) => x[0] - y[0]);
  m.exams.sort((x, y) => x.ts - y.ts);
  for (const bk in m.read) { const r = m.read[bk].sort((x, y) => x[0] - y[0]); const out = []; for (const x of r) { if (out.length && x[0] <= out[out.length - 1][1] + 1) out[out.length - 1][1] = Math.max(out[out.length - 1][1], x[1]); else out.push([...x]); } m.read[bk] = out; }
  return m;
}
function setSyncBadge(txt, title) { const b = $('#syncBadge'); b.textContent = txt; b.title = title || ''; }
function scheduleSync() { if (!token()) return; clearTimeout(S.syncTimer); S.syncTimer = setTimeout(sync, 4000); }
async function sync(manual = false) {
  if (!token()) { setSyncBadge('同期なし', '設定でトークンを入力すると同期します'); if (manual) toast('トークンが未設定です'); return; }
  if (S.syncing) return; S.syncing = true; setSyncBadge('同期中…');
  try {
    const id = await findGist();
    const g = await gh('/gists/' + id);
    const f = g.files[GIST_FILE];
    let remote = emptyProg();
    if (f) remote = f.truncated ? await (await fetch(f.raw_url)).json() : JSON.parse(f.content || '{}');
    const merged = mergeProg(S.prog, remote);
    const out = JSON.stringify(merged);
    S.prog = merged; localStorage.setItem('tk_prog', out);
    if (out !== JSON.stringify(mergeProg(remote, emptyProg())) || !f) {
      await gh('/gists/' + id, { method: 'PATCH', body: JSON.stringify({ files: { [GIST_FILE]: { content: out } } }) });
    }
    S.set.lastSync = Date.now(); saveSet();
    setSyncBadge('同期済', new Date().toLocaleString());
    $('#syncInfo').textContent = `最終同期：${new Date().toLocaleString()}（Gist ID: ${id.slice(0, 7)}…）`;
    if (manual) toast('同期しました');
    refreshViews();
  } catch (e) {
    if (e.status === 404 && S.set.gistId) { S.set.gistId = ''; saveSet(); }
    setSyncBadge('同期失敗', String(e.message));
    $('#syncInfo').textContent = e.status === 401 ? 'トークンが無効です（期限切れ・貼り付けミスの可能性）' : e.status === 403 || e.status === 404 ? 'トークンに Gists の Read and write 権限があるか確認してください' : '同期に失敗しました（通信状態を確認してください）：' + e.message;
    if (manual) toast('同期に失敗しました');
  } finally { S.syncing = false; }
}

/* ---------- 設定 ---------- */
function setupSettings() {
  $('#token').value = token() ? '••••••••（保存済み）' : '';
  $('#token').onfocus = () => { if ($('#token').value.startsWith('••')) $('#token').value = ''; };
  $('#tokenSave').onclick = () => {
    const v = $('#token').value.trim();
    if (!/^(github_pat_|ghp_)[A-Za-z0-9_]{20,}$/.test(v)) { toast('トークンの形式が違います（github_pat_ で始まる文字列）'); return; }
    localStorage.setItem('tk_token', v); S.set.gistId = ''; saveSet();
    $('#token').value = '••••••••（保存済み）'; sync(true);
    if (S.dataSrc !== 'local') refreshRepoData(true);
  };
  $('#dataRepo').value = dataRepo();
  $('#dataRepo').onchange = () => { S.set.dataRepo = $('#dataRepo').value.trim(); S.set.dataSha = ''; saveSet(); };
  $('#dataRefresh').onclick = () => refreshRepoData(true);
  $('#syncNow').onclick = () => sync(true);
  $('#tokenClear').onclick = () => { if (confirm('この端末のトークンを消しますか？（学習記録とGistは消えません）')) { localStorage.removeItem('tk_token'); S.set.gistId = ''; saveSet(); $('#token').value = ''; setSyncBadge('同期なし'); } };
  $('#examDate').value = S.set.examDate;
  $('#examDate').onchange = () => { S.set.examDate = $('#examDate').value || '2027-10-17'; saveSet(); renderCountdown(); };
  $('#exportBtn').onclick = () => {
    const blob = new Blob([JSON.stringify(S.prog)], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = `takken-progress-${new Date().toISOString().slice(0, 10)}.json`; a.click();
  };
  $('#importFile').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try { const d = JSON.parse(await f.text()); S.prog = mergeProg(S.prog, d); saveProg(); toast('読み込みました（今の記録と合わせました）'); refreshViews(); }
    catch { toast('読み込めませんでした'); }
  };
  renderDataInfo();
}
function renderDataInfo() {
  const src = { local: 'このPCのデータ（ローカル起動）', cache: 'この端末に保存済みのデータ', repo: '非公開リポジトリから取得したデータ', none: 'まだありません' }[S.dataSrc] || '—';
  const when = S.set.dataAt && S.dataSrc !== 'local' ? `（${new Date(S.set.dataAt).toLocaleString()} 取得）` : '';
  $('#dataStatus').innerHTML = `問題データ：<b>${src}</b>${when}${S.dataErr ? `<br><span style="color:var(--ng)">${esc(S.dataErr)}</span>` : ''}`;
  const nPages = S.books.reduce((s, b) => s + (b.pages ? b.pages.length : 0), 0);
  $('#dataInfo').innerHTML = S.qs.length ? `過去問：${S.exams.length}回分 ${S.qs.length}問 ／ 問題集：${S.kami.length}問 ／ テキストの○×：${S.tq.length}問 ／ テキストのページ索引：${nPages}ページ<br>
    過去問は（一財）不動産適正取引推進機構の公表問題です。2027年度試験は2027年4月1日時点の法令で出題されるため、改正の影響がある問題には印を付けています。解説は所有テキストの記述に沿って作成しています。`
    : '問題データがまだこの端末にありません。上の「トークン」を保存すると、非公開リポジトリから読み込みます。';
  if (!S.qs.length) $('#hit').innerHTML = '<span class="note">問題データがまだありません。下の「⚙設定」でトークンを保存すると読み込みます（初回だけ・約5MB）。</span>';
}

/* ---------- 画面切り替え ---------- */
function showView(v) {
  $$('.view').forEach(x => x.classList.toggle('active', x.id === 'view-' + v));
  $$('nav.tabs button').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  if (v === 'stats') renderStats();
  if (v === 'exam' && !S.exam) renderExamHistory();
  window.scrollTo(0, 0);
}
function refreshViews() {
  if ($('#view-stats').classList.contains('active')) renderStats();
  if (!$('#setup').classList.contains('hidden')) updateHit();
}
$$('nav.tabs button').forEach(b => b.onclick = () => showView(b.dataset.view));
$('#syncBadge').onclick = () => sync(true);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') sync(); });

/* ---------- 起動 ---------- */
(async function init() {
  S.prog = Object.assign(emptyProg(), loadJSON('tk_prog', {}));
  S.set = Object.assign({ examDate: '2027-10-17', gistId: '', range: null, dataRepo: DEFAULT_DATA_REPO }, loadJSON('tk_set', {}));
  renderCountdown();
  await loadData();
  setupPractice(); setupExam(); setupSettings();
  if (S.dataSrc === 'none') { if (token()) refreshRepoData(); else showView('settings'); }
  sync();
  // ホーム画面に追加したとき・オフラインで使えるようにする（https か localhost のときだけ有効）
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }
})();
