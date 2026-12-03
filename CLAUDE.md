# CLAUDE.md — 宅建 2027 学習ノート

別のPC・別のセッションの Claude がこのプロジェクトを続けるための引き継ぎメモ。使い方・データの作り方の詳細は README.md。

## これは何か
2027年度 宅建士試験（2027-10-17 見込み。正式日程は例年6月頃の公告で確定）に向けた、ユーザー本人用の学習Webアプリ。
テキスト（基礎編＝『改訂2版 水野健の宅建士 1冊目の教科書』、応用編①権利関係・②宅建業法・③法令上の制限＋税・価格＋免除科目）を
読み進めながら、**読んだページ範囲を選ぶと、その範囲の過去問・問題集・テキストの○×問題が出る**。PCとスマホの両方で使う。

- 公開URL：https://kahoo-de3.github.io/takken-study/（このリポジトリの main /docs を GitHub Pages で配信、`docs/.nojekyll` あり）
- 問題データ：**非公開リポジトリ `kahoo-de3/takken-data`**（直下に books / questions / textq / kami.json、`source/` に作業データ）
- PCのローカル起動：`launch.bat`（`tools/serve.py` がポート8150で docs/ を配信。docs/data/ があればそれを使う）

## 絶対に守ること
- **著作物（テキスト・問題集・過去問の本文、解説データ）をこの公開リポジトリに入れない。** `source/` と `docs/data/` は .gitignore 済み。データは takken-data（非公開）にだけ置く
- トークン（GitHub fine-grained PAT）を作る・入力するのはユーザー本人。Claude はトークンの値を読まない・貼らない・コミットしない
- 公開（public リポジトリの作成、Pages の有効化）は必ずユーザーの承認を得てから
- 画面は**常に白ベース**（ユーザーの希望。端末のダークモードに追従させない）

## 仕組み
- `docs/` …… 静的アプリ（index.html / app.js / style.css / sw.js / manifest.webmanifest / icons/）。依存ライブラリなし
- 問題データの読み込み順：①`docs/data/*.json`（ローカル起動）→ ②端末の Cache Storage（オフライン）→ ③takken-data を GitHub API で取得（⚙設定のトークン）。
  起動時に takken-data の4ファイルの sha を比べ、変わっていれば取り直す（`source/` だけの更新では取り直さない）
- 学習記録：localStorage（`tk_prog`）＋非公開 Gist（`takken-study-progress.json`）で端末間同期
- トークンの権限：takken-data のみ Contents/Metadata 読み取り ＋ Account の Gists 読み書き。期限 2027-11-30
- PWA：ホーム画面に追加でき、一度読み込めばオフラインで使える

## 出題と分類のルール（決定済み）
- 出題形式：過去問4肢／過去問一問一答（肢を○×化）／問題集4肢／問題集一問一答／テキストの○×
- 出題順の既定は**「過去問でよく出るテーマから」**：テキスト各頁の内容が過去21回中何回出たか（解説の引用頁で集計、`books.json` の `f`）の多い順
- 出題数（既定20）と、終了後の結果レポート（正答率・節別・分野別・間違えた問題・再挑戦）あり
- 過去問を範囲に入れる判定は**解説の引用頁（`cp`）を優先**（自動推定の頁 `refs` は引用頁がないときだけ）
- 過去問の分野：H21以降は 権利1-14・法令15-22・税価格23-25・業法26-45・免除46-50。**H20だけ 権利1-16・法令17-25・税価格26-29・業法30-45**
- 応用③の分野の境目：法令上の制限 ≤p.117、税・価格 p.118〜171、免除科目 ≥p.172
- 問題集は「テーマ名 → 応用編の節（`tools/merge_kami.py` の THEME_SECTIONS）／基礎編の節（THEME_KISO）」で割り当てる。基礎編に節のないテーマ（相殺・請負・委任・不法行為・保証・共有・贈与税・土地・建物 など）は基礎編に載せない
- 目次（節タイトルと開始頁）は `source/toc.json`。応用編は問題集のテーマ名と紙面で確定させた（2026-12-03）
- 整合性の点検は `python -I tools/audit.py .`（要対応0件が正常。内容上つながりのある分野違いは `source/audit_ok.json`、外した引用は `source/cite_fix.json` に理由つき）

## 法改正
- 2027年度試験は **2027年4月1日時点の法令** で出題。過去問ごとに `law`（revised＝正解が変わる／obsolete＝成り立たない／caution＝注意）を付けた。revised/obsolete は e-Gov 等の一次情報で確認済みのものだけ
- 条文確認は e-Gov 法令API v2：`https://laws.e-gov.go.jp/api/2/law_data/<法令ID>?response_format=json&elm=...`（`asof=YYYY-MM-DD` で過去時点）。e-Gov のWebページはJS描画なので取得できない
- **残タスク：2027年4月以降に法改正の再チェック**（2027年1〜3月成立・4/1施行の改正、例年の税制改正など）

## データを作り直すとき
- 作業データは takken-data の `source/`（写真の切り抜き `source/wf/kami_img`・`quiz_img` は容量のため除外。元のPDF・写真から `tools/prep_*.py` で作り直せる）。takken-data を clone して `source/` をこのリポジトリ直下に置けば、README の手順（`tools/*.py`）がそのまま動く
- `python -I tools/build_data.py .` → `docs/data/*.json` を takken-data の直下に commit & push すれば、スマホにも反映される
- アプリ本体を変えたら、このリポジトリに push（`gh api repos/kahoo-de3/takken-study/pages/builds/latest` でビルド完了を確認）。JS/CSS を変えたら index.html の `?v=` を上げる
- 素材（テキスト・過去問・問題集の写真PDF）は GitHub には置いていない。**ユーザーが個人の Google Drive に保管している**（写真から書き起こし直す・紙面で確かめるときだけ必要。普段の修正には不要）。必要になったらユーザーに手元へ置いてもらう

## 環境の注意（Windows）
- PyMuPDF（fitz）はアプリ制御ポリシーでDLLがブロックされることがある → PDFの写真は `tools/pdf_jpegs.py`（純Python）で取り出す。PIL は使える
- OCR は Windows 標準の日本語OCR（`tools/ocr_batch.ps1`、パスはバックスラッシュの絶対パスで渡す）
- 環境変数 `NoDefaultCurrentDirectoryInExePath=1` の環境がある（cmd がカレントの exe/bat を探さない）→ launch.bat は python をフルパスで探す
- 大量の解説作成・検証・写真の書き起こしは Workflow（複数エージェント）で行った。利用上限で止まったら `resumeFromRunId` で続きから
