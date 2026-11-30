# J1スコア予想ラボ

J1リーグ全試合のスコア予想と、その根拠データを見られるサイトです。
毎朝6時に自動でデータを取り直し、予想とページを作り直します。

## フォルダの中身

| 場所 | 中身 |
|---|---|
| `config.json` | サイト名・URL・リーグ番号・シーズンなどの設定 |
| `scripts/fetch.py` | API-Football から試合データを取ってくる |
| `scripts/sample_data.py` | 架空チームのサンプルデータを作る（APIキーがないとき用） |
| `scripts/model.py` | 予想を計算する（ポアソン分布の統計モデル）。順位予想のシミュレーションも行う |
| `scripts/build.py` | ページ一式を `dist/` に作る |
| `assets/` | 見た目（CSS） |
| `data/team_names_ja.json` | 英語のチーム名を日本語名・チームカラーに変換する表 |
| `data/prediction_log.json` | 試合前の予想の記録（的中率を裏で集計） |
| `.github/workflows/daily.yml` | 毎朝6時の自動更新の設定 |
| `dist/` | 公開されるサイト本体（自動で作られる） |

## 公開までの手順

1. GitHub に新しいリポジトリを作り、このフォルダの中身をすべて入れる
2. API-Football に登録して APIキーをもらう
3. GitHub のリポジトリ → Settings → Secrets and variables → Actions → New repository secret
   - 名前: `API_FOOTBALL_KEY`
   - 値: もらった APIキー
4. Cloudflare Pages で「Git に接続」→ このリポジトリを選ぶ
   - ビルドコマンド: なし（空欄）
   - 出力ディレクトリ: `dist`
5. GitHub の Actions タブ → daily-update → Run workflow で一度手動実行
6. 公開された URL を `config.json` の `base_url` に入れる
7. Google Search Console にサイトを登録し、`sitemap.xml` を送信する

## 確認が必要な設定

- `config.json` の `league_id`（J1 は 98 の想定）と `season`（2026-27シーズンは 2026 の想定）は、
  APIキー取得後に API-Football の画面で確認してください。
- 日本語チーム名とカラーは `data/team_names_ja.json` で直せます。

## 的中率について

`data/prediction_log.json` に試合前の予想を記録し、的中率を `data/predictions.json` の `accuracy` に保存しています。
サイトにはまだ表示しません。表示したくなったら `config.json` の `show_accuracy` を `true` にします
（`accuracy_show_threshold` 以上の的中率のときだけ表示されます）。

## 手元で試す（PCがある場合）

```
python scripts/sample_data.py
python scripts/model.py
python scripts/build.py
```

`dist/index.html` をブラウザで開くと確認できます。

## 降格・上位の枠数

`config.json` の `relegation_spots`（降格チーム数）と `top_spots`（「上位」とみなす順位）を、
そのシーズンのレギュレーションに合わせて変更してください。

## Google Search Console の所有権確認

Search Console で「HTMLタグ」の確認方法を選ぶと `<meta name="google-site-verification" content="XXXX">` が表示されます。
`XXXX` の部分だけを `config.json` の `google_site_verification` に入れて保存すると、全ページに自動で追加されます。

## iPhoneだけで初回セットアップする方法

手順書（PDF）の STEP 2 を参照してください。zip をアップロードし、`.github/workflows/unpack.yml` を実行して展開します。 
