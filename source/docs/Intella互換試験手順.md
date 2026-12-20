# AFF4-L → Vound Intella 互換試験手順

現状の判定は **NOT_TESTED** です。S-Imager のローカル検証（内蔵リーダー・pyaff4）が PASS でも、Intella で正しく取り込めた証明にはなりません。Intella がある PC で以下を行い、結果を記録してください。試料は模擬データだけを使い、実証拠では行わないでください。

## 1. 模擬試料の作成（S-Imager を動かす PC）

```
.venv\Scripts\python tools\intella_fixture.py D:\SImager-Intella-Test --small-files 1000 --large-mib 64
```

`D:\SImager-Intella-Test\fixture` に試料、`expected.json` / `expected.csv` に期待値（パス・サイズ・MD5・SHA-256・時刻）ができます。試料には次が含まれます: 日本語名、空白、絵文字・ハングル・アラビア文字、`%20` を含む名前、空ファイル、同名ファイル（別フォルダ）、30 階層以上、300 文字超のパス、ADS、64 MiB の大きいファイル（aff4:ImageStream で格納される）、小ファイル 1,000 件、空フォルダ、時刻を 2001-02-03 04:05:06 UTC に設定したファイル。

## 2. AFF4-L の作成

S-Imager の「論理保全」タブで `fixture` フォルダを取得元に、試料とは**別の物理ディスク**を保存先にして取得します。結果が「取得完了」かつ検証 PASS であることを確認します。`<名前>.aff4`、`<名前>.manifest.json`、`<名前>.manifest.csv`、ログを Intella の PC に渡します。

## 3. Intella で取り込み・照合

記録すること: Intella の製品名・バージョン、Windows のバージョン、取り込み方法（ソースの種類）、取り込みログ、警告・例外の全文、試験日時。

項目ごとに Intella の表示（またはエクスポートした一覧）と `manifest.csv` を比べます。

| 項目 | 比べ方 | 判定 |
|---|---|---|
| 取り込み | エラーなく取り込めるか | PASS / FAIL |
| ファイル総数 | 通常ファイル数（フォルダ項目・ADS を分けて数える） | |
| ファイル名・元のパス | 日本語・絵文字・ハングル・アラビア文字・`%20`・空白が化けずに出るか | |
| 長いパス・深い階層 | 300 文字超・30 階層の項目があるか、パスが切れていないか | |
| サイズ | manifest の「サイズ」と一致 | |
| MD5 / SHA-256 | Intella が表示するハッシュと manifest が一致。Intella 2.7.1 以降はチェックサム不一致を Features / Exceptions に出すので、例外がないことも確認 | |
| タイムスタンプ | 作成・更新・アクセス・変更（ChangeTime）。まず manifest の値と比べる（稼働中の Windows では読み込みでアクセス日時が変わることがあるため、試料の作成時とは比べない）。タイムゾーン表示に注意 | |
| ADS | `ファイル名:ストリーム名` の項目として見えるか（AFF4-L 1.1 に ADS の語彙がないため別項目で格納している） | |
| 空ファイル | サイズ 0 で存在するか | |
| 大きいファイル | 64 MiB の項目の内容とハッシュ | |
| 同名ファイル | 別フォルダの同名ファイルが両方あるか | |
| 空フォルダ | AFF4-L には格納しない仕様（manifest のみ）。Intella に出ないのが期待どおり | 表示されない=想定どおり |
| 所有者・ACL | AFF4-L に格納しない（manifest のみ）。Intella に出ないのが期待どおり | 表示されない=想定どおり |

Intella に項目が表示されない場合、その項目は **NOT_OBSERVABLE**（観測不能）とし、PASS にしないでください。取り込み自体が失敗した場合は FAIL です。

## 4. 参考比較（Intella 2.7 以降）

Intella 2.7 以降は AFF4-L への書き出しができます。同じ `fixture` を Intella で AFF4-L に書き出し、両方の `information.turtle` を比べると、Intella が期待する語彙・パスの書き方との違いが分かります。

```
python -c "import zipfile,sys;print(zipfile.ZipFile(sys.argv[1]).read('information.turtle').decode())" 出力.aff4 > intella.turtle
```

特に次の書き方を確認してください。

- `aff4:originalFileName` の書き方（絶対パスか相対パスか、`\` か `/` か）
- 時刻の型（`xsd:dateTime` / `xsd:datetime`）とタイムゾーン
- `aff4:ZipSegment` / `aff4:zip_segment` の表記
- `version.txt` の内容
- フォルダ（`aff4:Folder`）を出しているか

違いが見つかった場合は、その差分を共有してください。S-Imager 側を合わせます。

## 5. 共有してほしいもの

Intella のバージョン、取り込み可否、項目別の判定表、警告の全文、画面のスクリーンショットかエクスポートした一覧、（あれば）Intella が書き出した AFF4-L の `information.turtle`。実証拠や個人情報は送らず、模擬試料だけを使ってください。
