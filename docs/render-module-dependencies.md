# KRRの分離crateと依存方向

Issue #149の分離後構成を、KRR `release/v0.4.27` の `Cargo.toml` と `Cargo.lock` から記録する。矢印は利用側から依存先へ向ける。分離crateの公開版・archive checksum・`.cargo_vcs_info.json` の公開元SHA・所有repo CIは [`docs/release/module-proofs.json`](release/module-proofs.json) に固定し、この文書ではCargo上の実依存と責務を説明する。

## 現行の製品依存

```mermaid
flowchart TB
    CLI["katana-render-runtime-cli 0.4.27"] --> KRR["katana-render-runtime 0.4.27<br/>KRR公開窓口"]
    KRR --> Contract["katana-render-contract 0.1.0"]
    KRR --> Support["katana-render-support 0.1.0"]
    KRR --> SVG["katana-svg-engine 0.4.39"]
    KRR --> HTML["katana-render-html 0.4.26"]
    KRR --> Mermaid["katana-render-mermaid 0.4.26"]
    KRR --> Drawio["katana-render-drawio 0.4.26"]
    KRR --> MathJax["katana-render-mathjax 0.4.28"]
    KRR --> PlantUML["katana-render-plantuml 0.4.27"]
    Drawio --> DrawioAssets["katana-render-drawio-assets 0.4.26"]
    Drawio --> Support
    Drawio --> Contract
    Drawio --> HTML
    Drawio --> Bridge["katana-diagram-bridge 0.1.13"]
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

## 公開状態と証跡の区別

- 現行lockでregistry解決される11 crateの版、checksum、公開元SHA、publish run、同一SHAのowner push CIは `docs/release/module-proofs.json` に固定している。
- KRR `0.4.27`、`katana-render-runtime-assets 0.4.27`、`katana-render-runtime-cli 0.4.27` はこのworkspaceのlocal packageであり、分離crateの公開証跡とは別である。
- owner repoのrenderer固有fixture、全量score、性能/RSS、coverageはKRRのCargo依存解決だけでは証明されない。各owner CIの正式結果を、module proofのsource SHAと別途照合する。
- `Cargo.lock` のregistry checksum一致は配布物の同一性を示すが、3 OSでのリンク・実行、ファサードAPI、CLI、複数renderer組合せの受入を代替しない。

## 統合時の必須照合

1. `module-proofs.json` の11 crateについて、registry版、checksum、公開元SHA、publish run、owner push CIを再検証する。
2. KRRの通常依存とdev依存をmanifestから再取得し、dev専用資産が製品依存へ混入していないことを確認する。
3. `Cargo.lock` に未登録の `katana-render-*`、path/git依存、同名複数版がないことを確認する。
4. KRRの公開API・CLI・複数renderer統合と3 OS clean buildを、owner repo固有の全量検査とは別の統合受入として実行する。
