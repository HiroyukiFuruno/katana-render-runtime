# リリース手順

## ローカルで使い捨ての Rust 検証をする場合

次のコマンドは実行ごとに新しい出力先を取り、終了後に回収します。記録を残す場合は出力先の外へ保存してください。

```sh
python3 scripts/hooks/managed_validation_output.py --family scratch --scratch-cargo \
  --output "tmp/validation-scratch/check-$(uuidgen)" -- \
  rtk proxy just --command cargo build --locked --lib -p kdr-linter
```

`bun install --frozen-lockfile` で共通検証ツールを導入し、`sccache` が使える場合に、通常のローカルの
`--locked` 付き check、test、clippy、build で互換性のある registry ライブラリを共有します。
OS・CPU 別の `~/.cache/katana/sccache-<os>-<arch>/objects` を上限 4 GiB で使い、作業中の crate と
path 依存は毎回コンパイルします。未導入時と `WORKSPACE_RUST_CACHE=0` 指定時は通常の Cargo を使います。
独自の wrapper 設定を優先します。出力先を指定済みの場合、CI、公開、正式な性能測定では既存の手順を使ってください。
中断時は子孫の終了と未使用を確認できるまで出力を残し、次回の管理処理で再確認します。

## 方針

`katana-render-runtime` は実装の本体として公開し、`katana-diagram-renderer` への互換ルートは公開対象に含めません。

`release/vX.Y.Z` ブランチから `master` へ取り込み依頼（Pull Request）を作る。
その取り込み依頼（Pull Request）では通常の品質ゲート（quality gate）とリリース前検査を必須にする。
PR 作成前には `lefthook run pre-pr` を実行し、対象版番号（version）より前の完了済み OpenSpec change が `openspec/changes/archive/` に移動済みであることを確認する。同じ版番号の change に downstream 公開後の作業が残る場合は、その change を release PR の archive 条件に含めない。
`master` は必須検査が成功したPRからのマージだけを受け付ける。マージ済みのリリースPRを起点に、GitHub Actionsがマージコミットへタグを付け、crates.ioとGitHub Releaseへ公開する。

## 公開候補のコードフリーズ

1. リリースに含める修正、依存関係、lockfile、生成資産を確定し、自己レビューを完了する。長時間の検証を始める前に `just release-target-check` を実行する。
2. clean な作業ツリーで、候補のコミットSHA、依存更新の証跡、検証の出力先を台帳に記録し、その候補をフリーズする。性能測定・描画比較・完全品質ゲート・PRレビュー・CIの結果を候補のSHAに対応付ける。測定が終わるまで作業ツリーを変更しない。
3. レビューで必須の修正が出た場合や既存の公開条件が失敗した場合は、変更内容と影響範囲を確定してフリーズをやり直す。再ビルドが必要な修正を行うときは、適合を確認できた依存更新も同じ候補にまとめる。新しい版が見つかったという理由だけで、進行中の測定と公開候補を更新しない。
4. 候補を更新したら、影響を受ける検証を実行する。同一条件・同一成果物と既存の検証器で証明できる結果は再利用する。必須の品質条件と最新SHAのレビュー・CIを確認してから、保護されたマージへ進む。

完全検査より前に終える実装、検証基盤の修正、個別確認は作業台帳の該当項目に `blocks_full_quality_gate: true` を付ける。全項目の完了と証跡を記録し、自己レビューを済ませてから完全検査を起動する。CI・マージ・公開など、完全検査より後の工程はこの指定の対象外とする。

Linuxで検査環境に依存する失敗を直す場合は、固定した公開候補を手動検証に渡す。Rustのツールチェーンとコンポーネント、Bun、uv、契約テスト用RTKを必須CIと揃え、共通の契約検査を使用する。失敗が続く場合は同じスクリプトの `--collect-failures` で全スイートを一度ずつ実行し、修正をまとめてから再検証する。必須Linux CIはこの契約検査をRustのコンパイルや描画比較より先に実行する。CIのstep時間と再実行回数は、開発フローの改善前後で比較する。

### PRレビューのコードフリーズ

- 初回レビューで確認したP0とP1は、このPRで修正する。初回のP2とP3は、公開条件と影響範囲を確認して扱いを決める。
- 2回目以降に初めて見つかったP0は、このPRで修正する。新規のP1・P2・P3は、再現条件と受入条件を後続Issueに残す。小さな指摘は、個別対応の明示指示がなければ関連Issueにまとめる。
- 後続対応する指摘は、該当スレッドへIssueのリンクを返信してから解決する。初回から残るP1、公開条件の未達、最新コミットのレビューと必須CI、保護マージは引き続き公開前に確認する。
- 指摘に再現用コードやコマンドを添える場合は、コードブロックに記載する。

## 必須検査

GitHub のブランチ保護（branch protection）では、少なくとも次を必須検査（required check）にする。

- `Test and Build (ubuntu-latest, linux64)`
- `Test and Build (mac-arm64)`
- `Test and Build (windows-latest, win64)`
- `preflight`

同一リポジトリの `release/ci-*` で公開・CIの運用ファイルだけを変更する場合、push前とReady PRではベースと候補の完全なコミットSHAから差分を判定し、公開・CIの契約検査を実行する。製品、依存、ビルド設定など許可リスト外の差分が一つでもあれば完全検査を実行する。バージョン付きのリリースPRは常に完全検査を実行する。

macOS検査の対象はApple Silicon。保守者はDraftの候補コミットをクリーンな状態で開き、次のコマンドでローカル検査を実行し、結果の要約をPRへ投稿できる。

```sh
python3 scripts/release/local_macos_evidence.py --repo yukiyukiyukihiro/katana-render-runtime --pr <PR番号> --publish
```

Ubuntuの検査範囲判定で、ジョブの割り当て前に証跡を検証する。対象は同じリポジトリのPRに限り、保守者、期限、PR番号、ベースと候補のコミット、検査定義、ツール、ブラウザーを含む全検査の結果を照合する。対象OSはCIの基準と同じメジャーか1つ先に限る。ローカルのJavaはTemurin 25を使い、Graphvizとともに検査用ディレクトリへ展開する。

照合に成功すると、macOS枠のジョブはUbuntuで証跡の採用を確認する。証跡がない場合や、取得失敗、期限切れ、不一致の場合は `macos-latest` で実検査を行う。LinuxとWindowsの検査はそのまま実行する。

v0.4.24と、HTML性能をIssue #106へ延期したv0.4.25・v0.4.26では、macOS 26のCIで固定Chromium観測器が描画済み書体のフェイスを特定できない場合がある。[v0.4.24のCI診断](https://github.com/yukiyukiyukihiro/katana-render-runtime/actions/runs/46114338296) と [v0.4.25のCI診断](https://github.com/yukiyukiyukihiro/katana-render-runtime/actions/runs/47511783607) では、フォントファイルのSHA-256を取得した20件のうち4件で確認した。macOS 27のApple Siliconで全84条件の画像が90点以上かつ出力フォントが一致し、同じPR・ベース・候補に対応する有効な保守者証跡がある場合に限り、macOS 26のCIでその結果を使う。証跡の取得や照合に失敗した場合はCIで同じ84条件を実行する。この証跡は暫定版の描画・書体判定に使い、時間・メモリ測定の合格には使わない。95点検証は別途必須とする。

v0.4.26ではDraw.io不具合修正を優先するため、HTML性能の残りの採取・未達原因の切り分けを#106に持ち越す。対象は承認済みの固定描画入力に限り、HTML性能を合格とは記録しない。後続版では通常の性能判定を要求する。

Cargo 1.100の中間成果物配置変更については、既存の容量管理が新配置に対応するまで、上流の移行用設定 `__CARGO_TEMPORARY_BUILD_DIR_NEW_LAYOUT_OPT_OUT=1` を管理されたローカル・CIビルドで統一する。Cargoの版および容量上限・保護検査は変更しない。新配置対応と移行用設定の除去は#148で追跡する。

## リリース前検査

同一リポジトリ内のリリースPRをReadyにすると、`CI` が3 OSの検査とHTML検証を実行する。同じ実行内の `preflight` が必要な性能証跡を確認し、`just release-preflight-check` で実際に梱包した配布物を検査する。GitHubのブランチ保護が、これらの必須検査の合格とマージ対象の一致を確認する。

Ubuntu CIはruntime asset script test、automation contract test、runtime package asset check、行カバレッジ100%・未到達行0を確認する。カバレッジの上限は45分で、失敗時はディスク使用量・プロセス一覧・集計の診断を記録する。手動の `release-preflight` はリリースブランチでのみ実行する。

`just release-check` はローカルの完全検査である。PR経路の `just release-preflight-check` は、リリース固有検査を行う。いずれもrelease予定版番号（version）より前のOpenSpec changeがactive側に残っている場合は失敗する。リリース前検査の内容は次の通り。

- 版番号（version）が GitHub Release / remote tag 上の自然な次版であること。`v0.3.0` は rename release として KDR の版番号を引き継ぐ
- ユーザーが対象versionへ含めるよう指定した全commitをrelease branchが祖先として含むこと
- 対象タグ（tag）が remote 上の既存タグを上書きしないこと
- 対象版番号（version）が crates.io に未公開であること
- リリース固有のOpenSpec archive確認
- `katana-render-runtime` の梱包（package）後のライブラリ検査、公開の事前実行（publish dry-run）とpackage収録確認
- 完全品質検査（`just release-check` または再利用するUbuntu CI証跡）では、整形（format）、静的検査（lint）、単体テスト（unit test）、抽象構文木検査（AST lint）、KatanA UI依存の混入検知（dependency leak）、runtime bundle同期、TypeScript型検査、runtime asset checksum確認を行う
- カバレッジ（coverage）は行カバレッジ（line coverage）100%、未到達行（uncovered line）0を維持する。描画比較の最低スコア99も維持する
- `Cargo.toml` の版番号（version）と branch 版番号（branch version）の一致
- 作業領域（workspace）内部依存の版番号（version）一致
- `katana-render-runtime-cli` の梱包（package）収録対象確認

### OS固有の失敗を修正する限定PR

必須CIで単一OSに限定された実装・テストの修正が必要になった場合、依存更新・共通機能変更を混ぜず、対象リリースブランチから `release/os-fix-vX.Y.Z-<Issue番号>` を作る。masterへの直接マージは不可。

1. 失敗した実行のOS・SHA・対象テストの完全名を特定し、自己レビューを済ませてコミットする。
2. 変更言語の実行対象をJSON配列で指定する（Rustは `KRR_OS_FIX_RUST_CASES`、Bunは `KRR_OS_FIX_BUN_TESTS` に `./scripts/..._test.ts`、Pythonは `KRR_OS_FIX_PYTHON_CASES` に unittest の完全名）。通常pushのhookが軽量静的検査・限定テスト・変更行カバレッジ100%を検査する。ローカルOSで計測できないファイルは明記し、対象OSへ委ねる。完全品質ゲートはここで再実行しない。
3. 対象 `release/vX.Y.Z` 宛てにDraft PRを作成し、レビュー・指摘対応を行う。`release/verify` に対する `os-limited-fix.yml` の手動実行にbase/head SHA、対象OS、同じ対象ケースを入力する。workflowが候補HEADをcheckoutして、失敗したOSで次の限定検査を実行する。候補ごとのworkflow編集は不要。

   ```bash
   python3 scripts/hooks/os_limited_fix_check.py --base "$BASE_SHA" --head "$CANDIDATE_SHA" --target
   ```

   対象OSのテスト・変更行カバレッジが成功した場合だけ、ステップ出力 `receipt` のファイルを `os-limited-fix-${CANDIDATE_SHA}` という名前のActions artifactにアップロードする。候補・対象のSHAを再取得して一致を確認する。
4. レビュー完了後Readyにし、`python3 scripts/hooks/merge_os_limited_fix.py --pr <番号> --run <手動実行ID> --os <linux|windows|macos> --apply` で対象リリースブランチへ取り込む。手動検証ブランチ自体はマージしない。
5. リリースPRの新HEADに対する必須CIで完全検査を行う。ローカル全体検査の反復は不要。masterの保護・必須CI・公開条件は従来通り維持する。

### Windowsで失敗したテストの限定再実行（診断）

Windows固有の失敗を修正した場合は、バージョン付きリリースPRの完全検査を再開する前に、既存の `release/verify` で該当テストの実行結果を回収する。

1. 失敗したWindowsジョブから、候補のコミットSHA、実行したテストの完全名、件数、失敗理由を記録する。修正候補の整形と構造検査を通し、修正をコミットする。
2. `release/verify` の `.github/workflows/test-and-build.yml` で、Windows用の候補SHAをcheckoutと検証ステップの両方に設定する。候補がローカルにしかない場合は、`release/verify` で `git merge -s ours --no-ff --no-commit <候補SHA>` を使い、手動ワークフローのツリーを保ったまま候補を祖先に含める。差分を確認してコミットし、手動検証ブランチだけを通常pushする。
3. `CI` を `release/verify` で手動実行し、`verify_platform=windows` と `verify_filter` に完全名の式を渡す。複数件は `test(=完全名1) | test(=完全名2)` の形で指定する。
4. `Verify the pinned manual release candidate` のSHAと `Run selected native tests` の個別結果・実行件数・終了状態を照合する。0件や対象不足の場合はフィルターを直す。全対象が成功したら、修正を含む最終コミットで正式な3 OSの必須検査へ進む。

```bash
rtk proxy gh workflow run test-and-build.yml --ref release/verify \
  -f verify_platform=windows -f "verify_filter=${NEXTTEST_FILTER}"
```

## 一時検証出力のライフサイクル

HTMLの個別run・stage90とDraw.ioの比較は、`Justfile` の管理済み実行入口から開始する。失敗・中断した使い捨て出力は結果回収時に削除し、成功した画像は次の正常runが成立するまで残す。古い管理済みrunはその時点で回収する。診断・再開run、性能の現行保持バンドルが参照する原本、`CARGO_CAPACITY_PROTECTED_REFS` は保護する。入口ごとに所有を登録し、未登録の資料や過去runを自動削除しない。

任意の使い捨て調査は `managed_validation_output.py --family scratch --output tmp/validation-scratch/<一意ID> -- <コマンド>` で実行する。必要な結果は終了前に所定の証跡へ保存し、成功時も一時出力を回収する。

ネイティブCLIのビルド失敗時は、そのattemptを生成側で回収する。成功時のfrozen実体は下流検証の物理証跡なので、利用終了まで保持する。全量検証の最終所有者による回収は #156 の範囲とする。

## 依存更新の実行メモ

依存更新は `just depends-update-all` で実施し、score 99・完全check・coverageまでの終了結果を確認する。更新ファイルが生成されたことだけで成功扱いにしない。

runtime資産の定数更新・圧縮資産生成後は既存の `just fmt` でRust生成コードを整形してから検証する。checksumやURLの長さでrustfmtの改行位置が変わるため、更新スクリプトの文字列置換だけを整形済みとみなさない。

更新・bundle生成後は `just check` と `just coverage` を先に通してから、時間のかかる全参照画像生成・比較へ進む。Clippyの合格だけではASTのファイル責務・行数制限の合格を保証しないため、テスト追加時も既存の `just ast-lint` を確認する。テスト本体、入力fixture、描画bundle、幾何検証helperを責務で分け、行数上限やテスト除外を変更して回避しない。`runtime-asset-script-test` は一括更新レシピの必須工程とこの順序を検証し、検査の削除・後回しを検出する。

別ファイルへ抽出したテストhelperにもcoverageを確認する。幾何検証helperなら、有効な座標変換だけでなく不正SVG・属性欠落・比較対象欠落を拒否する入力をテストし、検証側が誤って成功しないことも保証する。未到達箇所は計測結果から特定し、ファイル名変更や除外設定で隠さない。

coverageのレポートだけを読む場合は `cargo llvm-cov report` を使う。`report` を省くとテストを再実行する。`--no-clean` の増分計測は原因の切り分けに限定し、修正前後の異なるコード・feature構成の記録を最終証跡へ混ぜない。最終合否は既存の `just coverage` が行うclean後の全体計測で確認する。

通常の行表示が到達済みでも未到達数が残る場合は、`cargo llvm-cov report --text --show-instantiations` でジェネリックの型・const引数ごとの実体を確認する。例えば要素数1の検証が不正入力の早期returnしか通っていなければ、同じ要素数の正常入力も検証する。クリーン計測の未到達を、根拠なく古い計測記録と判断しない。

worktree間でbuild cacheを共有するために `CARGO_TARGET_DIR` を指定するときは、既存の `KRR_BIN` も同じtarget配下の `debug/krr` へ指定する。`KRR_BIN` の既定値は現在のworktreeの `target/debug/krr` なので、片方だけ変えるとbuild成功後のfixture描画が「実行ファイルなし」（exit 127）で失敗する。この場合はscoreを変更せず、両方の参照先を揃えて完全コマンドを再実行する。

環境変数付きの検証コマンドは `rtk proxy env ... just ...` で実行する。`rtk env` は環境変数を表示する別コマンドなので、環境設定・コマンド実行用の `env` と取り違えない。`RUSTFLAGS='-D warnings'` などの値とfeature指定も揃え、不要な別profileの再ビルドを避ける。

subagentへのworktree指定は指示文だけで済ませず、各実行の作業ディレクトリと編集先を絶対パスで固定し、作業前後にbranch・対象diffを照合する。レシピを検査するテストも実行時cwdへ依存せず、`import.meta.url` から所属repositoryのファイルを参照する。別worktreeの旧レシピを検査した結果を現行変更の証跡へ混ぜない。

長時間実行ではsession IDとログ保存先を記録し、観測のtimeoutだけで再起動しない。同じ実行の終了codeを確認してから、失敗原因を修正して再実行する。lockfileを復元した後は `bun install --frozen-lockfile` で導入済みツールも一致させ、設定schemaとCLIのversionずれを持ち越さない。

Draw.ioの `sketch` / `comic` の差分は、図形解釈やcrop補正の前に描画条件を確認する。KRRの共有runtimeは `Date.now` と `Math.random` を固定するため、公式rendererもvendor読込前に同じ条件を初期化する。`runtime-asset-script-test` は実際の共有runtimeと公式側の時刻・乱数列を照合し、設定の乖離を検出する。乱数だけの差か、canvas寸法・origin・path・文字の差かは、同条件の独立出力で切り分ける。

crop補正は1枚の見た目から一般式を推測せず、公式exportで線幅などを変えた入力を検証する。別のtop-level図形や、親の外へはみ出す要素を切り落とさない回帰も追加する。参照画像は正しい入力条件の公式rendererから生成し、スコア下限を変えず全カテゴリを再検証する。

線幅は偶数・奇数の両方で確認する。奇数幅のcrisp描画には親の `translate(0.5,0.5)` が含まれるため、layout frameの原点と変換済みpaint bboxを混同しない。既存のcrisp移動除去helperを使い、一般の座標変換や子要素のはみ出し保護は保持する。全件比較ではスコアだけでなく、入力・公式PNG・出力PNGのファイル名集合が一致することも確認し、出力欠落を成功に数えない。

SVGが同一なのにPNGの文字が変わる場合は、参照側のfont読み込みも確認する。`document.fonts.ready` はstylesheet内のfont-faceが登録される前に解決する場合があるため、それ単独では十分でない。公式Draw.ioのcaptureは入力の `fontSource` stylesheetを明示ロードしてからfontsの完了を待ち、ロード失敗を成功扱いしない。font名の指定、FontFaceSetの登録・load状態、実画像の文字を照合し、参照側のfallbackに合わせてKRRの文字描画を変更しない。

検証ログの要約にテスト名やpanicが出たことだけで、そのテストの失敗と判断しない。終了code、`test result`、coverageの未到達行を確認する。要約で原因が欠落した場合は、元の実行終了を確認してから `rtk proxy env CARGO='rtk proxy cargo' just coverage` で同じ品質条件の生ログを取得する。実行中のcoverageとの二重起動はしない。

## HTML 系プレビュー前提条件（release contract）

`katana-render-runtime` の HTML/CSS の interactive preview は、外部ブラウザや WebView を経由せず、プラットフォームの system font fallback に依存する設計です。
このため、日本語文字を表示する場合は、対象ホストに日本語対応のシステムフォントが存在することを前提とします。
前提条件を満たさない環境では、文字が tofu（□）になる可能性があります。

この条件は `v0.4.3` のリリース契約として扱い、release checklist に明記して確認を維持してください。

`katana-render-runtime-cli` は `katana-render-runtime` を先に公開しないと crates.io 上で依存解決できないため、
取り込み依頼（Pull Request）時点では `katana-render-runtime` を事前実行（dry-run）し、CLI は収録対象確認までに留める。
公開順序は `katana-render-runtime`、`katana-render-runtime-cli` の順に固定する。

## 公開順序

マージ後の `Release` ワークフローは次の順で動く。

1. リリースPRのマージコミットと公開バージョンを確定する。
2. そのコミットにタグを付け、GitHub Releaseを下書きとして用意する。
3. `katana-render-runtime-assets`、`katana-render-runtime`、`katana-render-runtime-cli` を順に配布し、各バージョンがレジストリに反映されてから次に進む。
4. GitHub Releaseを公開し、統合済みで作業中の差分やロックがないローカルのリリースブランチとworktreeを整理する。
5. Linux x64、Windows x64、macOS arm64 の各環境で、空のCargoホームとビルド先を使ってcrates.ioから指定版のCLIを導入する。`krr --version` と、Mermaidの入力にある両方のラベルがSVGに出力されることを確認する。公開の再試行にも同じ検査を適用する。

cleanup は `scripts/release/cleanup_release_state.py` が担当する。
GitHub Release が未公開、対象 branch が未統合、worktree が dirty または locked、対象が default branch のいずれかなら削除せず失敗する。
local release branch tip と remote-tracking（remote）release branch tip が共存する場合は、両方が default branch に統合済みであることを worktree 除去・branch 削除の前に検証する。local に未push commit がある場合は、何も削除せず fail-closed で失敗する。
ローカルで再実行する場合も、対象branchを明示して同じ安全条件を使う。

```bash
python3 scripts/release/cleanup_release_state.py \
  --version vX.Y.Z \
  --release-branch release/vX.Y.Z \
  --remote origin \
  --default-branch master
```

Issue起点と依存更新証跡の書式は [Issue起点の変更契約](issue-driven-workflow.md) を参照する。

## 実HTMLの初期描画と終了の確認

HTMLの性能修正では、対象原本のSHA-256を固定して次を実行する。

```bash
rtk proxy just html-first-frame-check '/path/to/input.html' '<input-sha256>' 'tmp/html-first-frame.json'
```

配布と同じ最適化releaseビルドを使用し、ビルド時間を除いて1280×900・scale 1の
初期フレームが3秒未満で得られることと、実際のsession closeを
プロセス全体の60秒上限で検証する。終了コード、フレームの寸法・バッファ、
入力・実行ファイルのハッシュ、CPU時間、残存プロセスの有無をJSONへ記録する。
タイムアウト、close失敗、実行中の入力・バイナリ変更は失敗となる。
この検証は、公開レジストリ版を使うホストの受入やfragment・sticky動作の確認とは別に行う。

## 必要な秘匿値

自動実行基盤（GitHub Actions）には `CARGO_REGISTRY_TOKEN` が必要。
値は crates.io の API トークン（API token）を使う。

ユーザーが実行する登録コマンド:

```bash
cd /Users/hiroyuki_furuno/works/private/katana-render-runtime
gh secret set CARGO_REGISTRY_TOKEN
```

`Cargo` は crates.io のトークン（token）を `CARGO_REGISTRY_TOKEN` 環境変数で受け取れる。
トークン（token）は秘匿値として扱い、リポジトリ（repository）に保存しない。

参考:

- https://doc.rust-lang.org/cargo/reference/config.html#credentials
- https://doc.rust-lang.org/cargo/commands/cargo-publish.html
