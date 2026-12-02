# 宅建 2027 学習ノート

2027年度 宅建士試験に向けた、PC・スマホ兼用の学習Webアプリ（静的HTML、サーバー不要）。
テキストで読んだページ範囲を指定すると、その範囲に関係する過去問・問題集・テキストの○×問題を出題する。

## 機能
- 範囲出題：テキスト（基礎編／応用編①②③）とページ「から〜まで」をプルダウンで選択（節タイトルつき）
  - 過去問 4肢択一（H20〜R8 の21回・1,050問）／ 過去問 一問一答（各肢を○×化）
  - 問題集 4肢択一（神問題集 332問）／ 問題集 一問一答（約990問）
  - テキストの○×（応用編の「○×で答えましょう」393問）
  - 絞り込み：未回答・間違えた・復習日が来た（間違えた問題は 1→3→7→14→30→60日の間隔で再出題）
  - 出題の順番（既定）：過去問でよく出るテーマから。テキストの各頁の内容が過去21回の本試験のうち何回出題されたか（解説の引用頁で集計、前後の頁は0.8倍で考慮）の多い順。同じなら新しい年度が先。ページ順・ランダムにも切替可。各問に「過去21回中○回出題」を表示
- 解説
  - 過去問：テキストの記述に沿って作成し、引用ページ（例「応用② p.8」）を付ける。2027年4月1日時点の法令で正誤が変わる問題は「法改正で正解が変化」の印と2027年基準の正解を表示
  - 問題集：本の肢別解説・Ken's Point をそのまま表示し、テキストの該当ページと問題集のページを付ける
- 本試験モード：年度別50問・2時間（5問免除は1時間50分）・合格点と比較。正解がなくなった問題・統計問題は全員正解扱い
- 記録：試験日までの日数、過去問・一問一答・問題集の正答率、分野別正答率、直近14日の回答数、演習済み範囲
- 同期：GitHub の非公開 Gist に学習記録を保存（⚙設定でトークンを入力。各端末で一度だけ）

## スマホ版（公開サイト＋非公開データ）
- 公開URL：https://kahoo-de3.github.io/takken-study/ （このリポジトリの main /docs）
- アプリ本体（docs/ の HTML・JS・CSS・アイコン・sw.js・manifest）だけを公開リポジトリの GitHub Pages で配信する。問題データ（docs/data/*.json）は置かない
- 問題データは非公開リポジトリ（既定 `kahoo-de3/takken-data`、⚙設定で変更可）の直下に books/questions/textq/kami.json を置き、アプリが GitHub API（トークン）で読み込んで端末の Cache Storage に保存する。起動時に最新コミットを確認し、更新があれば取り直す
- トークン（Fine-grained）：Repository access＝takken-data のみ・Contents: Read-only、Account permissions＝Gists: Read and write
- PWA：manifest.webmanifest と sw.js（アプリ本体をオフライン用に保存）。ホーム画面に追加すると全画面アプリとして起動する
- 読み込みの優先順：data/（PCのローカル起動）→ 端末に保存済みのデータ → 非公開リポジトリ
- データを作り直したら、docs/data/*.json を非公開リポジトリに push するだけでスマホにも反映される

## データの作り方（tools/）
| 手順 | スクリプト | 出力 |
|---|---|---|
| 1. PDF→画像 | `pdf_jpegs.py <pdf> <out> <prefix>`（埋め込みJPEGを抽出。PyMuPDF は使えない環境） | 写真 |
| 2. OCR | `ocr_batch.ps1 -ListFile … -OutDir …`（Windows標準の日本語OCR） | source/ocr_kako, source/ocr_text |
| 3. 過去問の分解 | `parse_kako.py .` | source/kako/*.json（手修正は source/kako_fix/） |
| 4. テキストの頁組み立て | `build_text_pages.py .` | source/text_pages/*.json（頁番号は隅の数字＋並びの整合で決定） |
| 5. 過去問⇔頁の対応 | `map_refs.py .` | source/refs.json（文字2-gram TF-IDF） |
| 6. 解説（ワークフロー） | `make_packs.py .` → 生成ワークフロー → `merge_wf.py . <transcript_dir>…` | source/expl/wf.json, source/law.json, source/wf/fixes.json |
| 7. 法改正の検証 | `make_verify_list.py .` → 検証ワークフロー → `merge_wf.py`（後のディレクトリが優先） | 同上 |
| 8. テキストの○× | 写真から書き起こし（ワークフロー）→ `merge_textq.py . <transcript_dir>` | source/textq.json |
| 9. 問題集 | `prep_kami.py . <raw> <ocr>` → 書き起こしワークフロー → `merge_kami.py . <transcript_dir>` | source/kami.json（応用編の「神問題集 第○章・問○」参照で節に対応付け） |
| 10. アプリ用データ | `build_data.py .` | docs/data/*.json |

目次（節タイトルと開始頁）は `source/toc.json`。ワークフロー用の閲覧ツールは `show_pack.py`。

### 整合性の点検（`audit.py .`）
分野の問数（H20 は区分が違う：権利16・法令9・税価格4・業法16・免除5）、過去問の分野と引用頁の節の分野、問題集のテーマと割り当てた節、
テキスト○×の分野、目次タイトルと開始頁を照合する。内容上の関連があって問題なしと判断したものは `source/audit_ok.json`、
外した引用頁は `source/cite_fix.json` に理由つきで記録。問題集は「テーマ名 → 応用編の節（merge_kami.py の THEME_SECTIONS）／基礎①の節（THEME_KISO）」で割り当てる。

## 注意
- **著作権**：テキスト・過去問・問題集とも著作物。`source/` と `docs/data/` は .gitignore 済み。公開する場合もアプリ本体だけを公開し、データは非公開の場所（Gist等）から読み込む構成にする
- **法改正**：2027年度試験は2027年4月1日時点の法令で出題。改正判定は e-Gov 法令API v2（`https://laws.e-gov.go.jp/api/2/law_data/<法令ID>?response_format=json`、`asof=` で過去時点）で条文を確認できる
- 撮り直した問題（第1章 問34・39・61）は `source/kami_manual.json` に手入力し、`merge_kami.py` が優先して使う
- ローカル起動：エクスプローラーで `launch.bat` をダブルクリック（`tools/serve.py` がポート8150で起動し、応答を待ってからブラウザを開く。起動済みならブラウザを開くだけ）。このPCは `NoDefaultCurrentDirectoryInExePath=1` なので、バッチ内では python をフルパスで探している
