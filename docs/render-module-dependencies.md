# KRRの分離crateと依存方向

Issue #149の分離後構成を、KRR統合候補の `Cargo.toml` と `Cargo.lock` から記録する。矢印は利用側から依存先へ向ける。分離crateの公開版・archive checksum・`.cargo_vcs_info.json` の公開元SHA・所有repo CIは [`docs/release/module-proofs.json`](release/module-proofs.json) に固定し、この文書ではCargo上の実依存と責務を説明する。

## 現行の製品依存

```mermaid
flowchart TB
    CLI["katana-render-runtime-cli 0.4.28"] --> KRR["katana-render-runtime 0.4.28<br/>KRR公開窓口"]
    KRR --> Contract["katana-render-contract 0.1.0"]
    KRR --> Support["katana-render-support 0.1.0"]
    KRR --> SVG["katana-svg-engine 0.4.51"]
    KRR --> HTML["katana-render-html 0.4.27"]
    KRR --> Mermaid["katana-render-mermaid 0.4.26"]
    KRR --> Drawio["katana-render-drawio 0.4.27"]
    KRR --> MathJax["katana-render-mathjax 0.4.28"]
    KRR --> PlantUML["katana-render-plantuml 0.4.27"]
    Drawio --> DrawioAssets["katana-render-drawio-assets 0.4.26"]
    Drawio --> Support
    Drawio --> Contract
    Drawio --> HTML
    Drawio --> Bridge["katana-diagram-bridge 0.1.25"]
    Drawio --> JS["katana-js-runtime 0.1.2"]
    Drawio --> SVG
    HTML --> JS
    HTML --> SVG
    Mermaid --> Bridge
    Mermaid --> JS
    Mermaid --> SVG
    MathJax --> Bridge
    MathJax --> JS
    Bridge --> JS
    Bridge --> SVG
    Bridge --> Support
    SVG --> Support
    Support --> Contract
    PlantUML --> Contract
    PlantUML --> Support
    HTML --> Support
    HTML --> Contract
    Mermaid --> Support
    Mermaid --> Contract
    MathJax --> Support
    MathJax --> Contract
```

`Cargo.lock` で解決された分離crateは11件で、全て `registry+https://github.com/rust-lang/crates.io-index` から取得され、manifestの版・checksumと一致する。KRR本体、runtime-assets、CLIはこのworkspaceのローカルpackageであり、registry依存ではない。したがって、KRR本体から分離crateへの依存は製品依存、CLIからKRRへの依存はファサード依存として扱う。

### 製品依存と開発依存の境界

`crates/katana-render-runtime/Cargo.toml` の通常依存は contract、support、SVG、HTML、Mermaid、Draw.io、MathJax、PlantUMLである。これらはKRRの公開ファサードが実行時に必要とする依存で、`Cargo.lock` の依存配列にも現れる。

同manifestの `dev-dependencies` にある `katana-render-runtime-assets` と `katana-render-drawio-assets` は、統合テスト・資産互換テスト用であり、KRR本体の製品依存ではない。`base64`、`image`、`tempfile` 等のテスト補助も同じ扱いとする。CLIの `tempfile` と画像依存もCLIテスト専用である。Cargo.lockは通常依存とdev依存を同じpackage解決表へ収録するため、依存方向の判定は各manifestのテーブルを優先する。

## 検証時だけ使う依存

```mermaid
flowchart TB
    KrrTests["KRRの統合テスト"] --> Compat["KRR互換資産"]
    KrrTests --> Assets["Draw.ioの配布資産"]
    KrrTests --> Shared["katana-render-validation"]
    KrrTests --> Proof["公開版のソースとCI結果"]
    Scoring["Mermaidの全図採点"] --> Frames["HTML公開元のフレーム検証"]
    Scoring --> Shared
    Frames --> Fixtures["KRRの固定入力 805d1992"]
    HtmlChecks["HTMLの画像・操作・性能検証"] --> Fixtures
    HtmlChecks --> Shared
    OtherChecks["Draw.io・PlantUML・MathJaxの検証"] --> Shared
```

Mermaidの[全図採点](https://github.com/yukiyukiyukihiro/katana-render-mermaid/blob/176fbf9999d8c1c959f148cc164215583950bb1b/.github/workflows/mermaid-full-scoring.yml)では、採点用にHTMLの公開元を別ディレクトリに取得する。[HTMLの検証](https://github.com/yukiyukiyukihiro/katana-render-html/blob/fca0848707ec241c91c7e7ad4a1d4afea9093aa6/.github/workflows/html-native.yml)が読むKRRの入力は分離前の固定コミットにある。どちらの検証も開発中のKRRをリンクしない。共通検証パッケージは各リポジトリが採用したコミットを使う。

KRRでは[公開元の記録](release/html-owner-proof.json)から、同一のHTMLソースで画像比較・操作・性能の各ジョブと必要なステップが成功したかを照合する。製品グラフは `scripts/release/module_graph.py` が `Cargo.lock` と全機能を有効にしたCargoの解決結果の両方に照合し、通常・ビルド・開発用の区分を検査する。

## 分離crate側の直接依存

| 利用側 | Cargo.lockで確認した分離crate依存 |
| --- | --- |
| `katana-render-contract` | なし（serde等の外部汎用crateのみ） |
| `katana-render-support` | contract |
| `katana-svg-engine` | support |
| `katana-js-runtime` | 分離crateへの依存なし |
| `katana-diagram-bridge` | js-runtime、support、svg-engine |
| `katana-render-html` | js-runtime、contract、support、svg-engine |
| `katana-render-mermaid` | diagram-bridge、js-runtime、contract、support、svg-engine |
| `katana-render-mathjax` | diagram-bridge、js-runtime、contract、support |
| `katana-render-plantuml` | contract、support |
| `katana-render-drawio-assets` | なし |
| `katana-render-drawio` | html、drawio-assets、diagram-bridge、js-runtime、contract、support、svg-engine |

Draw.ioがHTMLへ依存するのは、リッチラベルの静的HTML fragmentを描画する経路に限る。HTML、各renderer、共有基盤のいずれもKRR facadeへ戻る依存はない。

## 循環の確認

上表の分離crate部分は、`diagram-bridge → svg-engine → support → contract` を基礎に、rendererがその基礎を参照し、Draw.ioがHTMLを参照する一方向グラフである。KRR本体はrendererを参照する終端側のファサードで、CLIはKRRだけを参照する。Cargo.lockの分離crate依存をこの順でトポロジカルに並べられ、製品依存の循環はない。

dev依存もKRRからruntime-assets/drawio-assetsへ向かうだけで、分離crateからKRRへ戻らない。従って、KRRの統合テスト用資産を理由に製品crateへ逆依存を追加してはならない。

## テストの分担

| 対象 | 分離先で検査する内容 | KRR に残す内容 |
| --- | --- | --- |
| SVG・Bridge | SVG の解析と前処理、書体、参照画像との比較、Bridge の単体テスト | 公開 API の型とエラー、PlantUML 実行前後での Mermaid の描画結果の一致 |
| HTML | DOM、レイアウト、操作、画像採点、速度とメモリ | 公開型のスレッド間受け渡し、フレームの更新と終了、図を埋め込んだ表示 |
| Draw.io | 公式図、ラベルの配置、画像資産、採点 | 旧 API のパス解決、図種の変換とエラー、配布資産の一致 |
| Mermaid | 公式図、文字、採点、個別の診断 | CLI、実行パス、PlantUML と併用した描画 |
| PlantUML | 公式図、テーマ、キャッシュの内部動作 | キャッシュ指定の受け渡しと複数形式の連続描画 |
| MathJax | TeX の変換、表示設定、応答の解釈 | 共通の図種選択、実行パスと同梱資産の解決 |

`just depends-update-all` は更新後に KRR の検査を行い、依存グラフと公開元の検証記録を照合する。
各機能の公式画像生成や全件採点は、表の担当リポジトリで実行する。
KRR の Rust テストは、パス解決などの単体テストを土台に、公開 API と配布資産の契約、複数形式の連続描画を検査する。
HTML と図の結合検査では、Mermaid と Draw.io を埋め込んだ文書を各 1 件ずつ実際に表示する。
KRR の検証ツール自体の回帰テストと、過去の検証を再現する手動コマンドは維持する。

`just ast-lint` は移植済みのテストファイル名と内部計算用の開発依存を検査する。
更新・検査・公開用の主要レシピ、Moon、ビルドと公開前のワークフローに分離先の採点コマンドが戻った場合も失敗する。

## 公開状態と証跡の区別

- 現行lockでregistry解決される11 crateの版、checksum、公開元SHA、publish run、同一SHAのowner push CIは `docs/release/module-proofs.json` に固定している。
- KRR `0.4.28`、`katana-render-runtime-assets 0.4.28`、`katana-render-runtime-cli 0.4.28` はこのworkspaceのlocal packageであり、分離crateの公開証跡とは別である。
- owner repoのrenderer固有fixture、全量score、性能/RSS、coverageはKRRのCargo依存解決だけでは証明されない。各owner CIの正式結果を、module proofのsource SHAと別途照合する。
- `Cargo.lock` のregistry checksum一致は配布物の同一性を示すが、3 OSでのリンク・実行、ファサードAPI、CLI、複数renderer組合せの受入を代替しない。

## 統合時の必須照合

1. `module-proofs.json` の11 crateについて、registry版、checksum、公開元SHA、publish run、owner push CIを再検証する。
2. KRRの通常依存とdev依存をmanifestから再取得し、dev専用資産が製品依存へ混入していないことを確認する。
3. `Cargo.lock` に未登録の `katana-render-*`、path/git依存、同名複数版がないことを確認する。
4. KRRの公開API・CLI・複数renderer統合と3 OS clean buildを、owner repo固有の全量検査とは別の統合受入として実行する。
