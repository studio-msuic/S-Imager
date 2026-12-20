[English](README.md) | **日本語**

<picture><source media="(prefers-color-scheme: dark)" srcset="images/logo-dark.svg"><img src="images/logo.svg" width="168" alt="Studio MSUIC"></picture>

# S-Imager

ディスクやファイルの保全、メモリ取得、イメージの検証・変換に対応した Windows 用ツールです。

[![Windows 64 ビット版をダウンロード](images/download.svg)](https://github.com/studio-msuic/S-Imager/releases/download/v0.1.0-build.5/S-Imager_v0.1.0_win64_20261220_5.7z)

**[本体を直接ダウンロード（7z・45.7 MB）](https://github.com/studio-msuic/S-Imager/releases/download/v0.1.0-build.5/S-Imager_v0.1.0_win64_20261220_5.7z)**　·　v0.1.0 ビルド5　·　[リリース詳細](https://github.com/studio-msuic/S-Imager/releases/tag/v0.1.0-build.5)

[Google ドライブから本体を入手](https://drive.google.com/file/d/1458fqujIw8IXqfkh7xol8U6zM6I8mWF5/view?usp=drive_link)

「Code → Download ZIP」や「Source code」は公開資料のアーカイブです。アプリの起動には上の **7z** をお使いください。

## はじめに

1. 7z をフォルダーごと展開し、**S-Imager.exe** を開きます。付属の `_internal` フォルダーも必要です。
2. 保全する対象と保存先を確認します。物理ディスクを扱う場合は管理者権限が必要です。
3. 取得元と保存先を取り違えないよう、容量・型番・シリアル番号を照合してから作業を開始してください。

> 初めて使う場合はテスト用イメージで操作を確認してください。復元・複製は転送先の内容を上書きします。

[操作マニュアル](docs/Manual.ja.md)　·　[よくある質問](docs/FAQ.ja.md)　·　[更新履歴と SHA-256](CHANGELOG.ja.md)

![「バグ報告…」から開く報告先の選択画面](images/screen.png)

## 不具合の報告

[GitHub Issues で報告する](https://github.com/studio-msuic/S-Imager/issues/new/choose)（公開）　·　[Google フォームで報告する](https://docs.google.com/forms/d/e/1FAIpQLSd323rFCmwXDBKb54AxhF7VSpAK2-WLWXejBZGLqVEtgUNjNg/viewform)（回答非公開・ログイン不要）

アプリ上部の「バグ報告…」からも選択できます。ログや調査データは自動送信されません。

個人情報、シリアル番号、パスワード、回復キー、調査データや未編集のログは投稿しないでください。

## 配布条件

本リポジトリは実行ファイルの配布、利用案内とソースコードの公開用です。ソースコードは [source](source/) フォルダにあります。自作プログラム部分には [Apache License 2.0](LICENSE) が適用されます。[著作権表示](NOTICE) と [第三者ソフトウェアの一覧](THIRD_PARTY_NOTICES.txt) をご確認ください。同梱部品の許諾文は展開後の `licenses` など、一覧に記載の場所にあります。
