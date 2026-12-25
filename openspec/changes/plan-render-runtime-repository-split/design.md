## Context

Issue #149の設計案を具体化する。ソース比較の基準は公開済み `v0.4.26`（`e48463b05508d2562193407d2147633b5e546f5c`）。調査した `master` の `805d1992` までに、ルートの `Cargo.toml` / `Cargo.lock` と公開3 crateのディレクトリに差分はなかった。MSRVはworkspaceの `1.96.0`、既存の公開順は assets → runtime → CLI。 [Issue #149](https://github.com/yukiyukiyukihiro/katana-render-runtime/issues/149)

## Goals / Non-Goals

- renderer固有の変更を独立して検証・公開できる境界を選ぶ。共有層と統合版の検査にかかる時間も比較する。
- `katana-render-runtime` を互換ファサードと統合リリースの正本として維持する。crate名、GitHub URLと履歴、root・`renderer`・`markdown` の公開パス、`krr`、assets API、既存の実行・保存契約を維持する。KatanA・KDV等は通常のバージョン更新で利用する。
- この初回レビューで確定する範囲は候補repoの責務、依存方向、cloneからの切り出し手順、PoCと移管の判定条件。ローカルの切り出しは方針への明示承認後に始める。公開と本移管はPoCの結果を確認して段階的に判断する。

## Decisions

### 製品機能の分離候補

| 機能軸 | 現行の所有と方針案 |
|---|---|
| Mermaid / ZenUML | KRR。ZenUMLはMermaidの実行経路に含まれるため、同じ候補として扱う |
| PlantUML | KRR。JVM/JNIと専用JARに境界があり、PoC候補として評価する |
| HTML | KRR。DOM、CSS、レイアウト、browser/session、interaction、artifactを一つの候補とし、Draw.ioが使う静的fragmentに狭い入口を設ける |
| Draw.io | KRR。専用bundle、資源、rich label、fixtureを持つため、独立候補として評価する |
| MathJax | KRR。数式のSVG描画、bundle、fixtureを持つため、独立候補として評価する |
| Office文書 | KDVと `office2pdf` の連携経路。現行KRRの公開renderer、CLI、製品依存にOffice文書変換は確認できず、KRRからの切り出し対象には含めない |

KRRの現在の公開面は `src/lib.rs` と `src/renderer/api.rs`、Office文書の呼び出し経路は実測報告で確認した。 [KRR #144](https://github.com/yukiyukiyukihiro/katana-render-runtime/issues/144)

### 依存の方向

主要な接続を示す。矢印は呼び出し側から依存先。点線は分離後の候補境界で、PoCで必要範囲を確認する。

```mermaid
flowchart TD
    User[既存利用側と krr CLI] --> Facade[KRR 公開ファサードと統合]
    Facade --> Mermaid[Mermaid / ZenUML]
    Facade --> PlantUML[PlantUML]
    Facade --> HTML[HTML]
    Facade --> Drawio[Draw.io]
    Facade --> MathJax[MathJax]
    Facade -.-> Contract[共通契約型]
    PlantUML --> JVM[JVM / JNI と専用 JAR]
    Drawio --> Fragment[HTML 静的 fragment]
    HTML --> Fragment
    Mermaid -.-> Bridge[描画用 JS ブリッジ]
    Drawio -.-> Bridge
    MathJax -.-> Bridge
    HTML --> JS[JS / V8]
    Bridge -.-> JS
    Bridge -.-> SVG[SVG / フォント]
    Fragment -.-> SVG
    KDV[KDV の Office 文書経路] --> Office[office2pdf]
```

### 既存KRRに残す責務

| 責務 | KRRに残すもの |
|---|---|
| 公開ライブラリ | `katana-render-runtime` のcrate名と公開パス。root、`renderer`、`markdown`、HTML session/artifact、DOMの公開型と関数を既存の入口から提供する。定義を移す型は同じ型をre-exportする |
| CLIと組み立て | `katana-render-runtime-cli` と `krr` のコマンド、引数、出力、終了コード。`RuntimePathResolver` はrendererの選択と構成を担当し、個別rendererの資源解決はそれぞれの実装に委譲する |
| 資産の互換窓口 | `katana-render-runtime-assets` の公開名・API・提供内容を維持する。個別vendor資産の実装正本は、移管後は各rendererが所有する |
| 統合品質と配布 | 統合fixtureと既存利用側の受入、3 OSと正式品質ゲート、組合せを固定するrelease manifest、保護されたレビューと統合版リリース。既存のGitHub URL、タグ、Issue/PR履歴、文書入口 |

移行中は未移管のrendererを既存KRRから提供する。後続の移管が合格した実装は各候補repoを正本とする。個別renderer固有のfixture・assetと個別検査は、その実装の正本と同じrepoで管理する。

### 共有基盤とPoC候補

| フォルダ・登録候補名 | 所有する責務 | 最初に固定する境界 |
|---|---|---|
| `katana-render-contract` | 公開rendererの入出力、エラー、trait、theme・policy・contextの型とserde契約 | `src/renderer/api.rs` の既存定義を候補crateの `src/lib.rs` にそのまま移植する。`markdown/types.rs` は元の場所に残し、既存の `markdown::DiagramKind` と `renderer::DiagramKind` を別の型として維持する |
| 共通描画基盤のSVG部分 | SVG parse・normalize・rasterize、フォント探索と選択・文字組み、該当fixture | `src/svg_engine*.rs`、`vendor/svg-engine/`、`src/markdown/svg_rasterize*` とフォント資産を起点にする。`src/lib.rs` の `resvg` alias、OS別の `PlatformFontStrategy`、vendorの由来・ライセンス、各入力が使う資源の契約を確認する |
| 共通描画基盤のBridge部分 | 図形のJS実行時にSVG計測やgeometryを登録する接続と、該当fixture | SVG部分と同じrepoを候補とする。各rendererは使うAPIだけを参照し、V8の汎用的な初期化・型・例外処理は既存JS実行基盤を使う |
| `katana-js-runtime` | V8の初期化・isolate・context・スクリプト実行とネイティブリンクの管理 | `src/v8_script.rs` と `vendor/private-v8/` を起点にする。root `build.rs` のV8用処理を分ける。図形・DOM・SVGブリッジは呼び出し側が所有し、図形の規則をJS基盤へ移さない |
| `katana-render-plantuml` | JVM/JNI、JARの解決・検証とcache、テーマ、PlantUML固有fixtureと評価 | `src/markdown/plantuml_renderer/` と `src/renderer/backends/plantuml.rs` を起点にする。JAR checksum、既存環境変数の優先順位、同一プロセスでのJAR固定、runtime未導入時の出力を維持する |

rendererは共通契約と実際に使用する基盤だけに依存し、共有層とrendererからKRRへの依存を禁止する。PlantUMLのJNI実装にJS/V8依存はない。現行の `renderer/output.rs` は `DiagramResult`、SVG metadata、fingerprint、`RuntimeDescriptor` を参照する。分離後の共通factoryは描画結果とdescriptorを受け取る。`renderer/runtime.rs` にある個別vendorの版・チェックサム・profileの組み立ては各rendererへ移す。共通factory・fingerprint・resource snapshotの所有先は、独立した複数の利用例で責務の一致を確認して決める。`katana-render-support` はその候補とする。

Draw.ioのrich labelからHTML静的fragmentへの依存と、図形ブリッジからSVG/JS基盤への依存を先に計測する。HTML viewer・sessionと静的fragmentを同じrepoで維持するかは、依存方向と共変更の結果で決める。

各基盤の機能一覧と利用先はIssue #149の表を一次情報とする。機能内変更はその機能と境界の検査を実行する。共通基盤の変更は依存グラフから対象を決める。たとえばHTML静的fragmentを変更した場合は、HTMLの検査に加えてDraw.ioのrich label回帰を実行する。対象を確定できない場合は、影響の可能性がある所有repoで必須検査を回収する。KRRの統合リリースでは採用版の証跡を照合し、ファサードと複数機能の組み合わせを検証する。 [Issue #149の共通基盤一覧](https://github.com/yukiyukiyukihiro/katana-render-runtime/issues/149)

移植では既存の実装・テスト・fixtureを使う。共通基盤自身のUTや、実環境が必要な基盤内の検証は、利用側rendererやKRRを依存に追加せずに実行できる範囲を持つ。KRRの公開パス、renderer経由の描画やnativeの組み合わせなど、利用側を必要とする既存の統合テストは利用側に置く。共通基盤へテスト専用の逆依存を作らない。

元の `cfg(test)` にあるV8の例外・object検査やSVGの書体診断を別crateの既存検査から使う場合は、検査側のdev-dependencyで `test-support` を有効にする。共通基盤にある既存の検査補助を同じ関数で実行する。

### リポジトリと公開の境界の見直し案（承認待ち）

別repoに分ける根拠は、実際に独立した変更・検証・配布の需要があり、既存品質を保ちながらその単位で完結できること。SVGとBridgeそれぞれの独立した利用・保守・配布の需要は確認できていない。両者を一つの共通描画基盤repoにまとめ、責務の区別はrepo内で扱う案を第一候補とする。必要に応じて同じrepo内でcrateを分ける。利用側は共通描画基盤の公開済み互換版を採用し、自分の機能の検証を行う。

```mermaid
flowchart LR
    KRR["KRR<br/>公開API・CLI・統合"] --> HTML["HTML repo"]
    KRR --> Diagrams["Mermaid・MathJax<br/>各機能repo"]
    KRR --> Drawio["Draw.io repo"]
    KRR --> PlantUML["PlantUML repo"]
    subgraph Shared["共通描画基盤 repo"]
        Bridge["図形用Bridge"] --> SVG["SVG・フォント"]
    end
    HTML -->|"文字計測・画像化"| SVG
    Diagrams -->|"図形用の処理"| Bridge
    Drawio -->|"図形用の処理"| Bridge
    Drawio -->|"ラベルの静的HTML描画"| HTML
    HTML -->|"V8の型・初期化"| JS["既存JS実行基盤"]
    Bridge -->|"図形のJS実行"| JS
```

矢印は依存する側から依存先。図は主要経路を示す。共通描画基盤の公開は、そのrepoのコミット、ロック、テスト証跡、配布物で判定する。共通描画基盤を先に公開し、利用する各機能repoは公開済み版を独立して採用する。KRRは全機能が揃ってから採用と統合公開を行う。互換範囲で後続版を受け取れるmanifestと、各実行で再現可能なlockを区別する。既存の共通検証repoはトランクベースで検証ロジックを提供し、利用側が使う版を個別に固定する。Office文書の変換経路は既存のKDVと `office2pdf` が担当する。

現行HTMLは文字計測・SVGの画像化のためにSVGへ直接アクセスする。製品コードのBridge参照は、BridgeがJS基盤へ委譲するV8初期化と型の再公開に限られるため、既存JS基盤の正規入口へ戻せるかを検証する。HTMLのネイティブフォント寿命回帰には、図形の実描画と二つのHTMLセッションを同じ子プロセスで動かすケースがある。このケースは元の入力・実プロセス・判定を保持し、共通の公開版で実行するKRR統合検証の候補とする。 [HTMLの画像化入口](https://github.com/yukiyukiyukihiro/katana-render-html/blob/b83943c927263daf5f5e1ca65655985da41c6ef1/src/renderer/backends/html_interactive/session_render_layout.rs) [図形とHTMLのフォント回帰](https://github.com/yukiyukiyukihiro/katana-render-html/blob/b83943c927263daf5f5e1ca65655985da41c6ef1/src/renderer/backends/html_browser/session_native_font_lifetime_tests.rs)

```mermaid
flowchart TD
    Candidate{"既存品質を維持して単独で変更・検証・公開できるか"}
    Candidate -->|"実測で成立"| Separate["別repoにする"]
    Candidate -->|"同時変更・同時公開が恒常的に必要"| Together["密接な実装を同じrepoにまとめる"]
```

| 検証対象 | 実行する場所と公開との関係 |
|---|---|
| SVGの入力から図形・フォント・計測結果が返る契約 | 共通描画基盤。たとえば `measure_svg_fragment_layout`、`measure_html_text_with_cache_status`、`rasterize_html_svg_with_text_provenance` の入力と結果を、SVGの正規APIと実フォント・fixtureで直接検証する。旧KRRと同じRust・LLVM・profile・計測範囲で行100%・未計測0を公開条件にする |
| SVGへの引数変換、CSSとJSの描画用接続 | 共通描画基盤。元のBridgeの入力・期待値とテストを実行し、同じrepo内のSVGとの接続を確認する |
| HTMLセッション、描画フレーム、入力・スクロール、描画品質・性能 | HTML。公開済みの共通描画基盤とJS実行基盤を使い、84条件の画像・性能・RSS、フォント・セッション・履歴証跡の既存検証を実行する |
| Mermaid・PlantUML・Draw.io・MathJaxの描画と品質 | 各所有リポジトリ。元の入力、スコア、性能、資産、カバレッジを同じ基準で検証する |
| ファサード・CLI・KDV等との契約、複数機能を組み合わせる回帰 | KRR。全所有先が揃った段階で公開版を採用し、各版の正式検証証跡を照合する。KRRで実行するのは、統合・公開互換性を確かめるための既存回帰 |

移植の判定では、旧KRRのテスト入口・個別ケース・fixture・判定基準を元パスと移植先に対応付ける。HTMLがSVGの行を通っていた場合、SVG自身の公開契約に当たる入力と期待値を特定して共通描画基盤で検証する。利用側のセッションを確かめる元テストは、その所有先で引き続き実行する。同一の検証データや判定処理は既存のfixtureまたは共通検証を参照する。共通描画基盤だけで行100%・未計測0を満たすことは未実測。追加で同時変更が必要な実装が見つかれば、共同管理する範囲を具体的なコードと検証で確定する。

分離の受入では、共通描画基盤だけを変更した検証用コミットで、利用側の参照・ロックを固定したまま、共通描画基盤の必須CIと公開用の配布物検査が通過することを確認する。各機能を単独で変更した場合も、他repoの変更・公開を要さずに当該機能の必須検査が通ることを確認する。KRRの採用と公開は最後に行う。実装変更と公開の再開はこの設計の承認後とする。

資源候補には `resource_bytes.rs` のファイルsnapshot・digest・キャッシュとmacOS向けの `FontSnapshot` を収める。これは現行のHTML file transport、SVGフォント、図形runtime loaderが共有する処理である。HTML固有のorigin・取得方針、個別rendererのvendor asset選択、共通出力とfingerprintの配置は、この移植と分けて検証する。

### cloneからの切り出し

1. 分離方針の承認後、共通基盤からKRR直下の `krr-modules/` に候補を用意し、各候補を独立して検証する。候補ディレクトリ名は登録候補名に合わせる。KRR側の差分をまとめるまで、`/krr-modules/` の除外はローカルの `.git/info/exclude` に置く。
2. KRRの固定タグを、移管候補ごとに隔離したローカルcloneとして用意する。責務ごとの許可パスに絞り、残すソース、テスト、fixture、asset、ライセンス、由来情報を元のGit tree・blobと照合する。ディレクトリ用とファイル用の絞り込みを分け、入れ子の必須ソースも照合する。
3. 抽出元のURL・タグ・SHA、対象パス、差分、検査結果を記録した後、候補cloneの `.git` を削除する。KRR本体のGit履歴は既存repoに保持する。将来の登録時に必要な初期コミットの由来、著作権表示、履歴の参照方法を決めておく。
4. 切り出し後は、各候補の既存コードを独立crateとして構成する際に、`#[path]`、`include!` 系、workspace継承、build script、fixture、共有テストへの参照を洗い出す。コンパイル、個別の品質ゲート、KRR経由の利用側検証は、それぞれ実行結果を記録する。

### PoCと採否

現行構成、同一repo内でcrateとCIを分けた構成、共有基盤と選定した機能を物理分離した構成を比較する。各構成で機能内の小修正、共有層変更、統合公開の3シナリオを揃える。ソースSHA、lockfile、fixture、ツールチェーン、OS、runner、必要なnative runtime、cold/warm条件、試行数を固定し、検査単位と件数、CI実行・待機時間、runner使用時間、最大RSS、使用ディスク、関与repo・PR・publishの件数を保存する。履歴上の共変更率は実測時間と別に記録する。

PoCの実施前に、短縮したい作業と許容する調整コストを合意する。安全に独立できない境界、頻繁な同時修正が残る境界、検査と公開調整を含めた実測コストが改善しない境界は再設計する。vendorの独立公開はnativeリンク、ABI、ライセンス、保守責任の確認対象とする。

公開版 `v0.4.26` のDraw.io修正を含むPR #147（変更471ファイル、PR HEAD `76ac4dfd9cdbf3e3a389c050945e197aa276ade7`）では、Test and BuildにLinux 92分59秒、Windows 21分37秒、macOS arm64 32分39秒を要した。同じ実行でHTML nativeの時間とRSSの検査も走った。これは現行構成の実績であり、PoCでは同じ入力・変更範囲・キャッシュ条件で比較する。 [PR #147のCI](https://github.com/yukiyukiyukihiro/katana-render-runtime/actions/runs/48099457055)

### 対照に使う公開版の検査入口

| 観測対象 | 固定する公開版の入口 |
|---|---|
| 公開型 | `src/lib.rs` のルート再公開、`src/renderer/mod.rs` と `src/renderer/api.rs`、`src/markdown/mod.rs` と `src/markdown/types.rs`。`renderer::DiagramKind` のaliasとMarkdownの別enumを個別に確認する |
| 公開crate・配布内容 | ルート `Cargo.toml` と `Cargo.lock`、runtime・assets・CLIの公開manifest、runtimeの `build.rs`。SVGとprivate V8の `PROVENANCE.json`、vendorのライセンスとchecksum、フォント・JS bundle・JARの配布条件を現行版に結び付ける |
| CLIと利用側 | `katana-render-runtime-cli` の `cli_integration`、runtimeの `non_env_integration`、Mermaid／Draw.io transfer、PlantUML描画。HTMLの公開session/artifactはKDV接続を含める |
| 統合検証 | `.github/workflows/test-and-build.yml` の3 OS構成、`just check-rust`、`just release-check`、HTML性能の現行証跡と再利用条件は `docs/performance/` を参照する |

公開契約のRustファイルは `crates/katana-render-runtime/` を基準に読む。固定 `805d199` の明示的な公開点を、今後の互換テストで次の組に照合する。

[公開版の契約基準](release-contract-baseline.json)には、`v0.4.26` のGit blobとSHA-256、6つのCargoマニフェスト、2つのロック、ルート・`renderer`・`markdown`・assetsの公開宣言、CLIとネイティブ資産の参照元を記録した。HTML性能ハーネスの `baseline` と `candidate`、CLIの `krr`、OS別依存と各crateの収録規則も照合対象に含める。実効feature、公開型の同一性、CLIの動作、公開パッケージ内容、利用側との結合は4.2の実検査で確認する。

| 公開点 | 照合する名前と契約 |
|---|---|
| ルートと `renderer` | `RenderKind` と `DiagramKind` の別名、`RenderInput`、`RenderOutput`、`Renderer`、構成・policy・theme・context・診断・エラー・profile・version、`RuntimePathResolver`。両パスのre-exportが同じ型を指すことを確認する |
| HTMLと図形のルート再公開 | `HtmlRenderer`、`HtmlBrowser*`、`HtmlArtifact*`、`HtmlFrameArtifact`、`HtmlRenderInput`、`HtmlRenderOutput`、`HtmlRuntime*`、`HTML_BROWSER_MAX_SOURCE_BYTES`、5種の図形・数式renderer、公開DOMの `Handle`、`Node`、`NodeData`、`RcDom`、`SerializableHandle`、`WeakHandle`、PlantUMLのURL・版・checksum・テーマ一覧 |
| `markdown` | `color_preset`、`drawio_renderer`、`mathjax_renderer`、`mermaid_renderer`、`plantuml_renderer`、`runtime_assets`、`svg_rasterize`、`types` の公開パスと既存の再公開。 `markdown::DiagramKind`、`markdown::types::RenderOutput` とそれぞれのrenderer側型を照合し、現行の型の区別を維持する |
| 3つの配布物 | runtimeの `Cargo.toml` の収録規則に従い、フォント、生成JSとdigest、SVG・V8の入れ子ソース、圧縮したMermaid・ZenUML・Draw.io資源、PlantUMLのJAR checksumを照合する。assets公開の2つのBrotliバイト列とアーカイブ索引、`katana-render-runtime-cli` の `krr` を個別に確認する |

公開版の変更履歴 `v0.4.25..v0.4.26` では、非merge 195件のうち、パス分類上の変更はSVG・フォント42件、HTML39件、JS/V8関連22件、Draw.io10件、描画ブリッジ8件、共通資源・出力1件だった。SVG・フォントとHTMLが同一commitで変わったのは8件、HTMLとDraw.ioは4件。`git log --no-merges --format='COMMIT %H' --name-only v0.4.25..v0.4.26` のパスを単一境界へ分類した参考値であり、改名は物理パスとして扱う。分類外のパスを含み、検査時間や分離後の変更波及を示す値には使わない。

統合履歴 `v0.4.0..v0.4.26` のfirst-parent 40件は、各commitを第一親との差分で同じパス規則に分類した。候補パスに触れた30件のうち、HTMLは26件、SVG・フォントは14件、Draw.ioは10件、描画ブリッジは8件。HTMLとSVG・フォントの共変更は12件、HTMLとDraw.ioは8件、Draw.ioと描画ブリッジは7件、Mermaidと描画ブリッジは6件だった。分類規則と全12境界の集計は[公開版の契約基準](release-contract-baseline.json)に記録した。分類外のパスが611件あり、同じ統合commitには複数の変更が入るため、結果は境界をまたぐ受入試験の対象選定に使う。CI短縮の判定には3.3の実測を用いる。

## Risks / Trade-offs

- 同じ公開型が複数のcrate版に分かれると呼び出し側で型不一致が発生する。旧パスのコンパイルテストに加え、型同一性とserdeの既存表現を検証する。
- SVG、Skia、V8のリンクとfeatureの組合せが変わり得る。`cargo metadata` と `cargo tree` で実際の解決を照合し、Linux x64、Windows x64、macOS Apple Siliconでリンク・実行を確認する。既存の直接V8依存との競合も回帰対象とする。
- fixture移管で採点・coverage・性能の母集団が変わり得る。個別repoとファサードの統合検証を対応付け、既存fixture、描画スコア、coverage 100%・未計測0、HTMLの互換性・性能基準、既存の静的検査を維持する。証跡の再利用は既存validatorが現行の対象と一致を確認したときに限る。

## Migration Plan

1. 公開版のAPI・serde、CLI出力と終了コード、資源・ネイティブbuild、SVG/寸法/viewBox・fingerprint、HTML session/artifact、消費側の検証台帳を固定する。
2. KRR本体への接続に先立って、共通基盤の候補を独立したcrateに移植し、既存の依存方向を照合する。整理した依存グラフから個別機能のPoCを進める。各分離先が揃った時点でKRRのworkspace側に取り込み、公開パス・型の互換性、既存利用側と複数機能の組み合わせを検証する。各rendererの既存fixtureと正式なスコアリングは所有repoで実行する。複数checkoutの統合試験で一時的なCargo patchを使用できる。公開候補crateを使うPoCではpatchを外したregistry解決と失敗時の復帰を検証する。
3. PoCが合格した境界から、保護されたtrunkへ小さなPRで取り込み、共有基盤 → renderer → KRR facade → CLI の順で公開する。既存assetsを更新する場合は、その利用crateより前に公開する。統合manifestに検証済みのcrate版・source SHA・checksum・featureを固定し、内部の製品依存はcrates.ioから解決する。
4. 既存のrequired checks・保護されたレビューと公開手順を維持する。公開直前に、ローカルpatchのない公開registryから3 OSでclean buildとCLIの導入を検証し、既存KatanA・KDVのソースと設定を変更せずに受入テストを行う。
5. 公開の途中失敗時は、既に公開したcrateのSHA・checksumを照合し、依存順で未公開の工程から再開する。統合ゲートが不合格なら既存ファサードの公開構成を維持する。公開済み版に問題がある場合は、前の版への復帰または修正版で対処する。

初回公開の依存関係は、各公開用checkoutの `Cargo.toml` から照合した。依存のあるcrateは、その起点となる版をレジストリから取得できることを確認してから公開用のlockfileを確定する。

| crate | 先に公開する内部依存 |
|---|---|
| `katana-render-contract`、`katana-js-runtime`、`katana-render-drawio-assets` | なし |
| `katana-render-support` | `katana-render-contract` |
| `katana-svg-engine` | `katana-render-support` |
| `katana-diagram-bridge` | `katana-js-runtime`、`katana-render-support`、`katana-svg-engine` |
| `katana-render-plantuml` | `katana-render-contract`、`katana-render-support` |
| `katana-render-html`、`katana-render-mermaid` | `katana-diagram-bridge`、`katana-js-runtime`、`katana-render-contract`、`katana-render-support`、`katana-svg-engine` |
| `katana-render-mathjax` | `katana-diagram-bridge`、`katana-js-runtime`、`katana-render-contract`、`katana-render-support` |
| `katana-render-drawio` | `katana-render-html`、`katana-render-drawio-assets`、`katana-diagram-bridge`、`katana-js-runtime`、`katana-render-contract`、`katana-render-support`、`katana-svg-engine` |

## 共通repoの開発と検証の所有

実行基盤、契約、SVG・フォント、共有サポート、共通検証のrepoはトランクベースで開発する。機能ごとの小さな変更を短命ブランチから保護されたトランクへ取り込み、検証済みcommitを公開・参照する。KRRとrenderer専用repoは個別の開発方針に従う。

現行KRRの検証は入口、実行条件、判定、fixture、結果の利用先を検証一覧で移植先と対応付ける。複数repoから使う検証ロジックは共通検証repoへ逐語移植し、利用側は検証済みリビジョンを参照する。renderer固有の入力や期待値は機能側で管理し、同じ検査実装や判定規則を各repoへ複製しない。

| 実行主体 | 正式検証の実行範囲 |
|---|---|
| レンダラー専用repo | 該当機能の全fixtureと採点、性能・RSS、coverage、単体・結合・静的検査。参照画像、スコア計算、合格閾値、実行条件を引き継ぐ |
| 共通基盤repoと影響を受けるrepo | 共通基盤の必須検査と、依存グラフで特定した利用側の回帰。各実装の所有repoから証跡を発行する |
| KRR | 公開registryのみの3 OS clean build、既存公開APIとCLI、既存利用側、複数機能の組み合わせに固有の受入。採用する依存版ごとに正式検査の証跡を照合する |

統合manifestは依存の版・source SHA・crate checksum・featureを固定する。各証跡に検査ID、ソースとlockfile、対象fixtureと閾値、OS・toolchain・seedなど判定に必要な条件、合否を束縛する。KRRは不足・不合格・依存版の不一致があれば統合を止め、該当の所有repoから証跡を回収する。

[検証移管の基準一覧](validation-baseline.json)は、現行KRRの `805d199265c015b515af11f3e5db640a59203d04` に対して、5 workflow・13 job、168 Justレシピ、テスト名を含むファイルパス1,143件を収録する。Justの明示依存と静的に読める呼び出し、CI各stepの実行条件とコマンドdigestを記録する。テストファイル数を実行ケース数には使わず、動的に決まる対象、fixture、受入の対応と実行証跡は移植時に付ける。検証時間計測の最初の移植では、既存KRRのLinux入口を維持し、スクリプト、既存テスト、文書を公開版 `v0.4.26` と照合した。

検証時間計測の7件は共通検証repoの必須CIと `main` で成功した。基準タグと現行KRRで対象3ファイルは同一。KRR側の参照切替は統合時に行う。 [移植PR](https://github.com/yukiyukiyukihiro/katana-render-validation/pull/2)

TOML読み込みの10ファイルも現行KRRのblobと一致し、既存13件を共通検証repoの必須CIと `main` で実行した。利用側を必要とするケースは固定KRRから対応するスクリプトとimport先を一時取得する。 [移植PR](https://github.com/yukiyukiyukihiro/katana-render-validation/pull/4)

PlantUML/JNIとMermaid/V8を同一プロセスで使う既存の `mixed_mermaid_svg_plantuml_jni_svg_keeps_the_svg_route_stable` は統合検査として維持する。元の `crates/katana-render-runtime/src/markdown/plantuml_renderer/runtime/bridge_mixed_renderer_tests.rs` で、JNI描画の前後にMermaidのSVGをラスタライズし、寸法とRGBAが一致することを確認する。

PlantUMLの独立候補はmacOS arm64で単体64件、結合17件が成功した。PlantUML 1.2026.10のピン済みJARとローカルJVMを使う必須ケースで、既存公式9件と代表3件のSVG、寸法、診断を検証した。この結果は独立候補のローカル実行に対応する。

描画契約のRust型は元blobと一致し、Linux x64・Windows x64・macOS arm64のCIを通して `katana-render-contract` の保護された `main` に取り込んだ。 `0.1.0` のパッケージ検証も成功し、crates.ioへのアップロードは認証エラーで中断した。 [保護されたトランクのCI](https://github.com/yukiyukiyukihiro/katana-render-contract/actions/runs/48197207713)

### HTMLの既存検証の配置

| 現行の入口 | 移管先と引き継ぐ条件 |
|---|---|
| `tests/non_env_integration.rs` から呼ぶ `html_dom_coverage`、`html_public_consumer_tests`、`html_public_layout`、`html_table_vertical_alignment` | HTML repoで元の4モジュールを既存のアサートごと実行する。KRRでは公開ファサードと既存利用側を経由する境界の契約を検証する |
| `tests/fixtures/html/feature-catalog.json`、`scripts/html/` のfidelity、dynamic、TOC、writing mode | HTML repoがfixtureとproducerを所有する。元のケース名、入力・実行バイナリとの結合、visual 6条件・script 4条件と最終99点を引き継ぐ |
| `Justfile` のdiagram consumerと `tests/fixtures/html-diagram-consumer/` | KRR統合で元のMermaid／Draw.ioの入力をChromeと比較する。interim 90、release95 95、final 99の基準を維持する |

### 採点・性能・coverageの移管対象

HTMLの速度・RSSは分離前の基準を一度確定し、以後は候補の測定だけを実行する。基準は集約値ではなく84条件ごとの生の試行を使い、元の認証済み証跡、実行物のSHA、入力と操作、試行数、計測手順、ホスト条件を照合して固定する。既存の原データがこの条件を満たせない場合のみ、同じ基準版で一度取得する。

既存の交互測定の結果と固定基準方式の結果は、それぞれ実際の方式を証跡に記録する。別時点の試行に架空のペアを作らず、候補検証は固定基準との比較に適した判定を持つ。描画・書体、全84条件、操作、各条件25試行、時間・RSS・保持メモリの閾値と多重比較の基準を維持する。旧証跡は元の方式で再検証できるようにする。

| 所有repo | 現行の検証契約と一次情報 |
|---|---|
| Mermaid／ZenUML | `mermaid-compare-ci` と `mermaid-compare-full` の代表・全量比較、EN/JA fixture、元の参照画像、canvasとcontentのRMSE/MAE 4指標の最小値、baselineとの比較を維持する。既定の品質下限はZenUMLも含め99点。`scripts/mermaid/reference_score.ts`、`reference_score_floors.ts` |
| Draw.io | `drawio-compare-ci`、`drawio-compare-basic`、`drawio-compare-full` と既存の代表・公式・template入力を維持する。既定下限99点、canvas/content MAEと寸法スコアの判定、既存baselineの規則、診断用のpHashを引き継ぐ。`scripts/drawio/reference-compare.ts`、`reference-score.ts` |
| PlantUML | `plantuml-compare` と既存の参照画像比較を維持する。固定JAR、Graphviz、各pairの現行比較と既定下限100点を引き継ぐ。SVG生成を確認する既存smokeも維持する。`scripts/plantuml/reference-compare.ts` |
| HTML | 参照ブラウザとのfidelity、dynamic、input-state、スクロール・resizeの回帰、書体と描画の証跡、既存84条件の表示時間とRSSを維持する。fidelityはinterim 90、release95 95、final 99を引き継ぐ。`scripts/html/fidelity-suite.ts`、`tests/fixtures/html/feature-catalog.json`、`docs/performance/` |
| MathJax | 既存のTeX→SVG回帰、bundle、生成物のchecksum、provenance、Rustの実行経路とstatic closureの検査を維持する。現行の受入は描画結果の契約と生成物の検証で判定する。`scripts/runtime-bundles/runtime-bundle-checks_test.ts`、`runtime-unused-check.ts` |

coverageは現行 `just coverage` の対象ソースと分母を所有repoに対応付け、100%・未計測0の判定を引き継ぐ。維持・診断用の `mermaid-reference` や `*-bench` は各所有repoに配置し、正式スコアの実行証跡とは各々の検査IDで記録する。

## Open Questions

- SVGとJSのvendor実装を独立公開した際のnative依存とライセンス上の責務。PoCで解ける範囲を確認して登録・公開前に判断する。
- Draw.ioとMathJaxのrepo粒度、共通support、HTML静的fragment。実依存とPoCの計測で確定する。
