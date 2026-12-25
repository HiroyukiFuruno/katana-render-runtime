# Draw.io 公開までの作業台帳

## 対象と完了条件

- 対象: `krr-modules/.publish/katana-render-drawio`、作業ブランチ `release/drawio-renderer-publication`。既存Draft PRは [#6](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6)。
- 逐語移植と既存の機能・検証・公開契約を照合し、変更対象の実装・テスト・スクリプトは通常整形後200行以内とする。
- 直接・推移依存を最新互換版へ更新し、既存の品質・性能・テスト条件を下げずに検証する。既存Draw.io採点入口の99点条件も維持する。
- 代表20件と全量610件の対象・source・入力・版・各スコアを束縛して正式検証し、既存のCI・coverage・各OSの必須条件を通す。
- Draftの最新HEADでレビューを取得し、指摘を処理してからReady、required checks、保護されたmerge、公開物確認、不要な再生成可能出力の回収まで実施する。
- Mermaidは共通基盤の互換確認に必要な範囲のみ触り、Mermaid固有の実装・検証はDraw.io完了後に再開する。

## 現状

- 基準HEAD `dd8dbc4eaf9a46902a440c8d063f7b94a80deba9`、最適化と検証の未コミット差分あり。現行sourceに紐づく全610件の正式合格は未確認。
- 以前の部分計測には現行sourceと一致しないものがあり、そのまま現行版の全量合格には使わない。
- `tmp/drawio-phase-failure-20261217/timing/01-render.json` は `drawio-render-prebuilt` のexit 1、約0.316秒を記録する。対象はAzureの2 fixtureで、現在その入力とbinaryは存在するが、当時のstdout/stderrは同じ記録内には見つかっていない。意図した失敗か実障害か未確定のため、現行sourceを固定した最小実描画の成功を正式全量の前に確認する。
- 同じAzure入力の現行コードによる限定実描画は、`just drawio-build` の成功後に `just drawio-render-prebuilt` を排他下で実行し、exit 0、SVG 2件を確認した。実argv・stdout/stderr・終了コード・binary SHAはDraw.io側 `tmp/drawio-azure-source-check-20261217` に保存。古いexit 1の原因自体はstdout/stderr欠落により不明で、当時の失敗原因を解決したとは断定しない。
- Azure 2件の実公式画像生成・候補描画・画像化・採点を `just drawio-compare-prebuilt` で排他下に実行し、exit 0、最低99.85点、2件合格。記録はDraw.io側 `tmp/drawio-azure-score-check-20261217`。候補描画2.441秒、公式生成3.144秒（並列実行）、画像化0.910秒、採点1.637秒。小規模診断であり代表20件・全量610件の正式合格ではない。
- 同じAzure入力を再実行し、公式SVG/PNG 4ファイルのSHAおよび2件の採点JSONが一致した。公式生成工程は初回3.144秒、キャッシュ再利用時0.378秒。再実行前に子process観測失敗時の安全化を変更しており、異なるsourceを含む単発診断のため厳密な性能比較には使わない。再実行記録はDraw.io側 `tmp/drawio-azure-cache-hit-check-20261217`。
- CIと同じDraw.io scripts対象のBunテストは85件成功・0失敗（23ファイル、249 assertions、28.25秒）。実argv・stdout/stderr・終了コードはDraw.io側 `tmp/drawio-bun-suite-20261217` に保存。
- `just drawio-compare-ci` を既存管理入口と検証lockで実行し、代表20件が全件99点以上（表示最低99.71点）、exit 0。実argv・終了コード・ログ・実行前のscripts、Cargo manifest/lock、Justfile、代表fixtureのSHAはDraw.io側 `tmp/drawio-representative-check-20261217`、管理済み結果は `tmp/krr-drawio-ci.268ce75b-e540-42d4-aac6-a442ad453377`。このSHA一覧だけでは全source・資源・binaryの固定証明にならない。工程は候補18.602秒、公式0.443秒（候補と並列）、画像化2.976秒、採点5.415秒。ログは候補並列6、採点並列12を記録する。実行中1回の限定観測では対象process 8個、RSS合計約1091 MiB、CPU合計約492%だったが、瞬間値でありピークや12同時稼働の証明ではない。
- 完了順パイプライン検討時、既存 `tmp/drawio-raster-profile-nocrqltk/result.json` に現行binaryとSHA一致する4件の画像化実測を確認。4件一括2.983秒、各fixture別processの並列合計1.150秒、各0.080〜1.146秒、出力bytes一致。score開始までの待ちと完了順パイプライン全体の比較は未測定。初回の調査報告はparallel配列を見落としており、この記録で訂正した。
- Azure 1件の `score_worker.ts` を管理scratch・検証lock下で実行し、2.676秒、exit 0、既存の2件比較とscore row一致を確認。証跡はDraw.io側 `tmp/drawio-score-worker-probe-20261217` に保存し、scratchは回収済み。初回起動は診断スクリプトのパス誤りでexit 2、採点自体は未実行だった。計測は1回のみでworker起動費用と画像処理時間の内訳ではない。
- 完了順パイプラインの状態管理・共有budgetを新規実装し、順序・重複・欠落・不正なbudget・失敗の限定テスト5件が成功。既存CLIと実producerには未接続であり、高速化済みとは扱わない。候補・公式の完了通知、後続処理・結果集約、実画像での同一性・時間・負荷の確認が残る。
- 候補SVGのfixture完了通知を追加し、出力欠損・不正なファイルやcallback失敗時を含む11テストを確認した。公式生成のfixture通知はprotocolを実装中で、coordinatorへの統合と実データでの検証は未実施。上記の85件と代表20件はこの追加変更前の結果である。
- 公式fixture完了通知のprotocol、入力・画像のハッシュ照合、子process通信と候補側adapterを追加した。実processでIPCの途中分割・EPIPE・中断・回収失敗などを含む限定回帰を確認した。既存の正式CLIへの接続・一連の結果照合・時間/RSSの比較は未実施。
- 公式materializeへの暫定通知とconsumer lease、candidate/raster/score driver、旧report形式の集約を個別実装・限定検証した。共通schedulerとChromium worker budgetへの統合は未完了で、これら単体のテスト結果を全フローの高速化や正式合格へ転用しない。
- Chromiumをfixture間で再利用するため、公式pool全体に共通budgetからworker分を予約する設計を進める。fixtureごとのChromium再起動は採用しない。pool driverは未完成で、worker停止時のblocked scheduler再開と実child・consumer失敗時の回帰を検証中。正式CLIへの接続・品質・性能測定は未実施。
- 統合レビューで公式と候補の予算未計上・異なるbudgetの混在・公式fixture完了時のscheduler未通知・fixture一覧不一致時の部分取得を指摘し修正中。全stageを統合するまで既存CLIから候補pipelineを使わない。
- 全stageを接続した試行をAzure 2件・実Draw.io/native raster/ImageMagick・既存の正式公式画像で実行し、従来のscore rows、README、contact sheetの画素、最低点、exit、budget返却が一致した（最低99.850225、1 integration test成功）。実行・入力等の記録はDraw.io側 `tmp/drawio-orchestrator-azure-20261217-r5/evidence`。この試行では公式画像生成にcacheを使用した。
- 未キャッシュのAzure 2件で実公式Chromium生成とpipeline全体を実行しexit 0、公式SVG/PNGのSHAと候補PNG画素、score rows/READMEは比較対象と一致、最低99.850225。新経路の内部elapsedは4.812秒、外側の `time` は5.30秒。記録 `/private/tmp/drawio-it-20261217-new-managed/preflight.json` のargvは `bun -e` の実コードではなく要約表記で、完全な実argvは取得不能と確認したため正式証跡に使えない。比較した旧成果物はcache warmであり、この時間差を同一条件での性能改善とは扱わない。`time` のRSSは対象processの値で、子を含む同時RSSや実ピーク並列数は未取得。原本はDraw.io側 `tmp/krr-drawio-full.20261217-new-managed` に保持する。
- 空cache同士のAzure 2件比較では新旧exit 0・画像とscore一致、旧6.329秒・新4.433秒との記録がある（`tmp/drawio-azure-pipeline-it.853e11d8-1ee4-4e62-a975-25fa14bc4a10/evidence`）。argvは保存されたが新pipeline呼出用一時入口のsource/SHAを保存せず削除し、元内容も取得不能と確認した。観測結果は残すが、正式なsource束縛や速度改善の証跡に使わない。次runは実際の入口source/SHAを実行前に保存する。
- driver全回帰の中断caseはsandbox内で5秒timeoutし、1成功・1失敗だった。同じ最小再現でsandbox内の `ps` 権限不足とowner保留を確認し、process tableを取得できるsandbox外では同じ中断caseが1件成功・残processなし。記録は `/private/tmp/drawio-owner-min-repro.json`、`/private/tmp/drawio-owner-min-repro-escalated.json`、`/private/tmp/drawio-stage-cancel-20261217-escalated.stderr.log`。sandbox内の失敗を上書きせず条件を区別する。型検査のoptional propertyエラーも修正し、同じ限定型検査は成功した。
- 候補driver限定回帰のcleanup deadlineは、sandbox内でprocess table取得がEPERMとなり安全側に保留されることが原因。元の失敗は `/private/tmp/drawio-candidate-cleanup-repro-2.log`、同じcaseはprocess tableを読めるsandbox外で1件成功（`/private/tmp/drawio-candidate-cleanup-escalated.log`）。owner側もsandbox外3件成功。両環境の条件と結果を区別し、sandbox内の失敗を上書きしない。
- `official-reference-materialize-ready_test.ts --test-name-pattern abort rejects` のprocess group 32318が10分以上残っていたため、argv・cwd・PGID・子を確認後にSIGINTを送り、親子とgroupの消滅を確認した。実終了コード・stdout/stderrは起動session handleと物理ログがなく未取得。listener登録時点ですでにabort済みの場合を見落とす旧collectorの経路と整合するが、欠落した終了証跡から断定しない。現在はabort済みsignalの即時確認が追加されている。
- `official-pool-driver_progress_test.ts` の失敗時にrepo直下の3一時directoryが残っていた。使用processがないことを確認して個別に回収し、テストをfinally cleanupへ修正。対象回帰は3件成功。
- fixture単位の画像化・採点driverを実Draw.ioバイナリ・正式materialize画像・Azure 2件で比較し、framed PNGの画素差0、score row全11項目が2/2件一致、両件99点以上、exit 0との限定診断を回収した。新driver側はtool出力のみで実argv・stdout/stderr・exitの物理保存がなく、正式な合格証跡には使えない。旧実行のargvは `tmp/drawio-azure-score-check-20261217` にある。別のAzure比較で98.92467点が出たのは、正式materialize画像ではなく同梱済み公式画像を使用したためとSHA・argvで確認した。低scoreでも全件採点して最後に不合格を返す旧契約は維持する。
- 中断処理の独立レビューで後半raster/score、Windowsの子孫、signalを無視する子孫の終了待ちに指摘があった。修正後の限定テストは29成功・0失敗（10ファイル、83 assertions）。その後の独立再レビューでは、別session化した孫を追跡できず使用中出力を回収する可能性、回収失敗時の無条件削除、親子の強制終了タイミングの競合が残ることを確認した。再現と修正を進めるため正式ゲートは開始しない。
- 公式画像cacheの破損・競合時の安全性も独立確認中。
- 未キャッシュの公式画像生成は分類内で逐次、候補・公式の両方を待ってから一括採点する現状を確認した。既存のbasic 12件の同一画像比較では公式生成が1 worker 7.776秒、2 workers 4.280秒。Chromiumをworker内で再利用する並列化を進める。12 workersの公式生成の安定性は未測定。
- 共通の管理入口が別sessionの孫を追跡できない問題を [共通基盤 #98](https://github.com/yukiyukiyukihiro/katana-render-validation/issues/98) に記録し、ユーザー指定のトランクベースで修正中。実プロセスの回帰とDraw.io側への適用は未完了。
- #98の試作は16件の限定テストが成功したが、未知の孫の終了を開始前の自己申告で証明することはできず、既存利用の自動回収も一律停止するため採用しない。共通repoの未コミット差分は正式な修正ではない。既存 `process_proof.py` のreceiptも `descendantClosureProved: false` のため、これだけでは別sessionの孫の終了を証明できない。producerの所有・回収契約を明確にして再設計する。
- 2026-12-17に `just update` 成功。Rust stable 1.100.1、Cargo updateの変更0件、Bun update/frozen installは変更なし。更新後の全体ゲートは未実施。
- `cargo outdated --workspace --root-deps-only` と `bun outdated` は更新候補なし。推移依存のoutdated表示には `Removed` や現lockより低いLatestが含まれる。`cargo tree --locked --offline -i` の診断では `harfrust` 0.12.0／0.16.2と `read-fonts` 0.41.0／0.47.0の複数版があり、曖昧な名前指定はexit 101だった。単純な不足や全依存の最新化証明とは扱わず、制約を確認する。
- 版指定した逆依存と公開crateのmanifestでは、`katana-svg-engine 0.4.39` が `harfrust` 0.16系と `svg_harfrust = 0.12.0` を明示的に併用している。Draw.ioの直接依存ではなく公開済み上流の制約であり、公開後の依存更新は既存 [SVG #18](https://github.com/yukiyukiyukihiro/katana-svg-engine/issues/18) で追跡する。現時点で互換版更新によって解消したとは扱わない。
- representative用 `score-baseline.json` は空配列だが、KRR本体の同ファイルとバイト一致する。空であることだけを移植漏れの証拠にしない。個別スコアと既存閾値の検証は維持する。

## 次の順序

1. 中断処理の独立レビューを回収し、P0/P1と対象検査を解消する。
2. 更新後のsource・依存・逐語移植・変更対象の静的検査を確認し、既知失敗の最小再現を解消する。
3. 有効な既存証跡はvalidatorで照合して再利用し、代表20件・全量610件の正式検証を必要な順序で実行する。
4. Draft PR #6のレビュー・修正・CI・merge・公開確認・安全なcleanupを完了する。

### 2026-12-18 引き継ぎ後の限定比較

- 実プロセス回帰では親の close を起動直後に購読し、テスト用の子を unref して親だけ先に終わる条件を作った。統合テストは試行ごとの一意な出力先を確保し、既存証跡を削除せず再実行可能にした。関連6ファイル22件は全件成功。
- Azure 2件・各方式の空キャッシュ・同一候補バイナリ・同一入力で、旧→新は6.432→4.477秒、新→旧の順では旧6.439秒・新4.505秒。比較の前後で入力とソースの指紋を照合した。両順序で採点JSON、公式SVG/PNGのSHA、候補画像と一覧画像の画素、およびREADMEが一致した。最低99.850225点、両試行とも2/2件合格。証跡はDraw.io側の `tmp/drawio-azure-pipeline-dot-0754-ab/evidence`、`tmp/drawio-azure-pipeline-dot-0754-ba/evidence`。この30.0〜30.4%短縮はAzure 2件の診断であり、正式代表20件・全量610件の性能や合格を示さない。

### 2026-12-18 全量再検証

- 初回の全量検査は24分類511件が合格し、blog 99件は入力一覧の並べ方の差で採点前に失敗。照合と生成中のチケットの対応付けを識別子ベースに変更し、重複・欠落・入力SHA違いの拒否は維持した。修正後、blog単独99件が合格（最低99.027914点）。
- 既存の管理レシピで新方式の全量を実行して終了0。25分類610件が合格（最低99.027914点、11分38秒）。入力一覧と採点結果の欠落・重複なし、前後の入力SHA一致を独立に確認。ラッパー証跡はDraw.io側の `tmp/drawio-full-pipeline-dot-20261218-r2`。全量以降の変更はテストとCIの起動順のみで、採点処理とfixtureのSHAは同じ。

### 2026-12-19 公開再開

- Draw.io Draft PR #6の `ec232e1` では新方式が `DRAWIO_FIXTURE_PIPELINE=1` のときのみ選択され、正式CIで既定実行されないことを確認。baseline未指定時は新方式を既定とし、明示的な旧方式指定とbaseline指定時は従来経路を維持する修正を `8f0a8d5d30dc6322f2ea5dde4ee4d7f0715158d3` としてpushした。対象Issueは [#11](https://github.com/yukiyukiyukihiro/katana-render-drawio/issues/11)。
- 経路切替の限定テスト1件（3条件）、スクリプト回帰176件・0失敗、ルール導入前の既存負債を基準から除いた変更対象80ファイルの200行検査は成功。スクリプト回帰の実出力はtool出力で回収し、stdout/stderrの物理原本は未保存。既存超過のRust 2ファイルは [#12](https://github.com/yukiyukiyukihiro/katana-render-drawio/issues/12) に登録済み。
- 最新HEADのDraftレビューを [1回依頼](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7861461147) した。GitHub自動レビュー・Ready後の必須CI・公開は未完了。Draftのskipや旧HEADのレビューを現HEADの成功として扱わない。
- DraftレビューでP1が2件: [全量の既定group数不一致](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#discussion_r4986362653) と [SIGTERMを無視する子の強制回収がscheduler終了待ちの後になる循環](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#discussion_r4986362658)。前者は既定1 groupへの修正と経路テストを実施中。後者は実processで同じ失敗を再現し、signal/失敗時に回収を並行開始して実終了を確認する。両threadは修正・検証・push・個別返信後に解決する。
- 12並列の実測は最大観測8.81 CPU相当で12 CPUの1/3を超えたため、利用可能CPUの1/3とメモリの1/3を上限とする適応予算へ修正。代表20件は最大観測3.869 CPU相当・4子process・最低99.71177点。200ms間隔の子孫samplingであり瞬間最大や分離後の子孫を完全には保証しない。証跡はDraw.io側 `tmp/drawio-auto-budget-probe-20261219` と `tmp/drawio-auto-budget-probe-20261219-r2`。
- 2件のP1修正後、実プロセス中断回帰・経路/予算を含む11件成功。スクリプト全体180件成功・0失敗、45ファイル、560 assertions（`tmp/drawio-script-regression-20261219-final`）。その後、中断回帰のWindows対象外を明示し、同回帰1件を再確認（`tmp/interrupt-regression-after-20261219-r3`）。レビュー回答と新HEADのレビュー・正式CIは未完了。
- 修正コミット `5b980514b406e21ec523e343c035c72ecb9536a4` をpushし、P1 2件に個別返信・resolve済み。最新HEADの [再レビュー依頼](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7861669974) は1回実施。Draft上の3OS・macOS採点・Linuxカバレッジのskipは合格ではない。再レビューを取得し、Ready昇格後の必須CI成功と公開確認が必要。
- 再レビューで公式生成側のTERM無視時の回収待ち[P1](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#discussion_r4986425589)と、公式画像に埋め込む資源の変更時に旧cacheを使う[P2](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#discussion_r4986425582)を検出。前者は実processで失敗を再現し修正後12件成功。後者は資源manifestと各資源の内容をcacheの識別へ加え、worker予約の判定も一致させた。両修正の関連19件成功（`tmp/resource-pool-regression-20261219`）。変更は未commit、全体回帰中。
- 両修正後のスクリプト全体は182件成功・0失敗、47ファイル、567 assertions（`tmp/drawio-script-regression-20261219-r2`）。その後の整形・cache実体を使う負例追加後、対象8件成功（`tmp/resource-final-regression-20261219`）。482資源の識別を一度計算する限定診断は68.9msで、全量の短縮率ではない。PR回答・新HEADレビュー・必須CI・公開は未完了。
- コミット `6332046082b6c0266264f52b99c5a6ee79adad70` をpushし、今回のP1/P2を個別返信・resolve済み。[最新HEADの再レビュー](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7861827926)を依頼済みで、Ready後の必須CI・公開は未完了。
- 上記HEADのレビューで [フレーム処理中断時のTERM無視子の回収待ち](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#discussion_r4986470769) P2を検出。全 `ChildProcessOwner` 呼出しを確認し、共通所有者が停止要求から強制終了を開始する修正を実施。変更前は所有者単独の実子回帰で停止を再現、変更後はフレーム・公式生成・schedulerを含む9件成功（`tmp/owner-escalation-after-20261219`）。全スクリプト回帰を実行中。`cargo outdated --workspace --root-deps-only` と `bun outdated` は終了0・直接依存の更新候補なし（`tmp/drawio-dependency-readonly-20261219`）。
- 共通所有者修正後の全スクリプトは184件成功・0失敗、49ファイル、574 assertions（`tmp/drawio-script-regression-20261219-r3`）。`a91cbf9c00e653182f9be26f5f84ecc1b9ecee0a` をpushし、P2へ返信・resolve済み。[最新HEADのレビュー](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7861925794)依頼中。Ready後の必須CIと公開は未完了。
- 遅延した強制終了で未確認のPIDを対象としない追加修正 `474c68d` をpush。関連する実プロセス検査8件成功（`tmp/owner-escalation-identity-20261219`）。直前の `a91cbf9` は指摘なしだが、新HEADは別の [レビュー](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7861982352) を依頼済み。正式CI・公開は未完了。
- 最新HEAD `474c68dae948400bff07c026a34d82768814baf5` は[レビュー指摘なし](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7862024332)、未解決thread 0を確認してReady化。正式CIは [3 OS tests・macOS scoring](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50452246473) と [Linux coverage](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50452246375) が実行中。`cargo search` は assets 0.4.26のみを返し、本体公開は未確認。
- macOS scoring job 155672802366は画像レポート比較のBun単体試験が5000ms制限に到達して失敗（184成功・1失敗、採点自体は未開始）。原ログ `tmp/ci-macos-job-log-155672802366-r2/stdout`。同一画像を2回採点していたテストを、1回の実採点を旧・新レポート双方へ渡す形に変更。最小再現 `bun test ./scripts/drawio/fixture-report-aggregator_test.ts` は2件成功、対象ケース2097.66ms（変更前ローカル3577.75ms、異なる実行のため参考値）。証跡 `tmp/report-aggregator-ci-regression-20261219`。他の開始済みCIを回収後に修正をpush・レビューし正式CIをやり直す。
- 旧HEADの開始済みCIを全回収。Linux・Windows・macOSの製品テストとLinux coverageは成功し、macOS scoringは上記理由で失敗。テスト修正 `0a10705` をDraftへpushし、[最新HEADのレビュー](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7862202031)を依頼。レビュー後の正式CI・公開は未完了。
- `0a10705db872a0fbbf26c27a1e3d2d3b06dcafa4` は[指摘なしでレビュー済み](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/6#issuecomment-7862240276)、未解決thread 0を確認してReady化。正式CI再実行は [3 OS tests・macOS scoring](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50453603699) と [Linux coverage](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50453603729)。終了・merge・公開確認は未完了。
- 正式CI再実行ではLinux・Windows・macOSの製品テストとLinux coverageが成功。前回失敗したBun検査と代表採点も成功し、macOSの全量採点が進行中。採点の個別完了件数は未取得。
- GitHub Actionsの実行中画面で `basic`、`official/diagrams`、`official/examples`、`official/blog` の4分類のpassedを確認。ローカルの同一入力一覧では各12・6・73・99件で、合格済み190/610件。個別スコアと最低値は正式成果物取得後に照合する。全量工程20分超の内訳は完了時の各分類の計時記録から分析する。
- 続く `official/templates/{aws,azure,basic,business,charts,education}` も実行中画面でpassedを確認。同一入力一覧はそれぞれ18・2・8・47・12・24件、合計301/610件。実行中分類内の進捗は未取得。
- `official/templates/engineering` 30件と `flowcharts` 17件もpassed。確認済み合計348/610件。
- `official/templates/gcp` 55件もpassed。確認済み合計403/610件。
- `official/templates/{ibm-cloud,infographic,layout}` の9・10・22件もpassed。確認済み合計444/610件。
- `official/templates/maps` 18件もpassed。確認済み合計462/610件。
- `official/templates/{network,other}` の25・20件もpassed。確認済み合計507/610件。
- `official/templates/plans` 20件もpassed。確認済み合計527/610件。
- `official/templates/{software,tables,uml}` の36・4・23件もpassed。確認済み合計590/610件。残り `venn` 11件と `world` 9件。
- PR HEAD `0a10705db872a0fbbf26c27a1e3d2d3b06dcafa4` の正式CI全5項目が成功。保存された25分類のscores.jsonは入力一覧と一致し、610/610件合格、最低99.027875点。全量工程は57分37秒、25分類の保存elapsedMs合計3452.617秒（57分32.617秒）、このうちblog 99件695.416秒、examples 73件404.121秒、gcp 55件264.718秒。分類内の生成・PNG化・採点の個別時間は今回のartifactにない。証跡 `krr-modules/.publish/katana-render-drawio/tmp/ci-score-evidence-50453603699`。
- PR #6はreview/thread 0・必須CI成功・expected HEADを指定してmerge、main `b469eba576e0920dfe3bd5debb36efd9d4d8c82a`。現行公開gateはmain pushの `drawio.yml` と `drawio-coverage.yml` の成功も要求し、同一treeの全量採点がmainで再実行中。main実行は回収する。共通gateにはmain上の指定jobのskipを、mergeされたPRの同一tree・対応job成功で代替検証する `mergedPrChecks` 契約が実装済みだが、Draw.ioには未登録。安全な利用可否、採点結果・入力資源・OSの同一性、時間と品質を別途実証する。今回の採点をskip扱いや別HEADの成功に付け替えない。
- GitHub APIでPR HEADとmerge commitのtreeが双方 `b4a031022abce64e52cbeec6b01a991467e7dc2e` と確認。公開gateの `release-owners.json` はDraw.ioに `checks` 2件を登録する一方、`mergedPrChecks` は未指定。共通 `gate.py` はmain push jobの許可skip、同一tree・同一PR・対象job成功、前後のHEADとrunの変化を検査する。実装とOS/入力の同一性の追加検証は未実施。
- 改善候補の境界: 現行 `drawio.yml` のscore jobはPR Readyとmain pushで同一の610件を起動する。共通gateのPR照合はworkflow登録・repository・PR番号・head SHA・必須jobの成功・merge時のtree一致・検査中の再照合を行う。将来、mainのscoreだけを明示的にskipし、対応する同一treeのPR macOS採点成功を必須にする案を評価する。PRの全量採点、mainの他の製品テスト・coverage・公開ゲートは維持し、対象PR/実行/成果物不在・不一致・失効は拒否する。これは未実装の設計候補であり、現mainの必須CIを省略する根拠ではない。OS・browser・入力資源・依存と失敗時の回帰、同一環境の時間短縮と出力一致を実証する。
- PR正式artifactの25分類すべてで `Draw.io official: ... parallel=1 mode=explicit` を確認。分類も既定 `DRAWIO_FULL_FIXTURE_JOBS=1` で順次実行。CI runnerのCPU/メモリ使用率と分類内の各phase時間は未記録であり、並列数引上げの安全性や支配的phaseは未確定。別途、同一CI環境で少数代表を用いてCPU・RSS・phase・並列数と出力を計測する。
- PR再利用案の追加確認点: `actions/checkout` のPR実行では一時merge refを検査するため、workflow runのhead SHAと実checkoutのtree、当時のbase SHAを照合する必要がある。現在読んだ共通gateのPR workflow照合だけでは、実checkout treeを直接照合する処理を確認できていない。base変更・一時merge差異を含む負例で検証するまで、tree一致だけで再利用を安全と断定しない。
- 対応案として、再利用対象のPR採点jobでcheckoutをPR head SHAに明示固定し、CI入口でcheckout SHA/treeとbaseの祖先関係を検証する方法を検討する。main側の公開gateでも対象run・PR・tree・job・成功・変更有無を束縛し、欠落時は必ず拒否する。Draw.io採点script、参照scoreとvalidation timingの調査範囲では `GITHUB_SHA` 等の直接参照は見つからなかったが、実行依存全体の環境同一性の証明ではない。現時点では設計候補のみで未実装・未検証。
- main push側はLinux・Windows・macOS製品テストとLinux coverageが成功。macOS代表採点も成功し、全量採点は画面上 `basic` 12件・`official/diagrams` 6件の18/610件がpassed。PR側610件合格とは別の実行として扱う。
- main側 `official/examples` 73件もpassedし、確認済み合計91/610件。
- main commit `b469eba576e0920dfe3bd5debb36efd9d4d8c82a` の3 OS検査とcoverageは成功。正式採点artifactは25分類・610/610件合格、最低99.027875点。公開workflow [50469350954](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50469350954) を `katana-render-drawio` 指定で起動し、終了を確認中。
- 公開workflowはパッケージ検証時に `-lfreetype` / `-lfontconfig` が見つからず失敗。upload前で公開は未実施。既存Linux CIと同じ開発ライブラリを公開workflowへ追加した [Draft PR #14](https://github.com/yukiyukiyukihiro/katana-render-drawio/pull/14) のHEAD `70ca3541e8e962c40c75faed1033c88d4f2cb6ed` をレビュー依頼中。YAML読込・導入順序とdiff checkは成功。merge後に正式公開を再実行する。
- PR #14の同HEADレビューは指摘なし、全thread 0を確認しReady化。必須 [3 OS・採点](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50470084031) と [coverage](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50470084116) が実行中。公開はまだ成功していない。
- PR #14の初回CIは3 OSテストとcoverageが成功、macOS採点の前段Bunテストは184成功・1失敗。PIDファイルを作成直後の空文字で読み、PID 0を監視した失敗。画像採点は未実行。Draftへ戻し、改行まで書き込まれた正のPIDを待つ修正を適用、該当中断テストは2/2成功。`biome check` は対象を0ファイルとしたため成功ではなく、静的検査対象を要確認。修正は未commit・未再レビュー。
- PID修正を `ec77016dfbd789116d8c81a058867fce6f07be6a` としてpushし同HEADのCodexレビューは指摘なし。個別設定のBiome lintで対象1ファイル成功、157行。既定設定は当該ファイルを検査対象に含まず、CIにも行数チェックは見当たらない。[Issue #10](https://github.com/yukiyukiyukihiro/katana-render-drawio/issues/10) の変更対象チェックとCI接続は未完了。PRはDraftのまま。
- 上記「CIにも行数チェックは見当たらない」は誤り。既存score jobに共通validationの行数検査が接続済みだった。標準recipeと共通checkerの境界テスト16件をCIに追加し、変更対象4ファイルで200行以内を確認。中断テストのPID書き込み途中の負例と本体の最大待機時間に即したtimeoutを追加し3/3成功。最新HEAD `4fabdbe` のPR #14はDraftで再レビュー中。サンドボックス内で `just source-lines-test` の後処理が `ps` 拒否により停止し、自分のランチャーを停止（終了137）した後、権限付き実行で16件成功・終了0を確認した。
- HEAD `4fabdbe0dc04b695444490cda9bf1d829d6fefe5` のCodexレビュー指摘なし、未解決thread 0を確認してReady化。正式 [3 OS・画像採点](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50487218426) と [coverage](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50487218458) が実行中。公開後のregistry利用確認用に `tmp/drawio-registry-smoke` を準備し、公開前には実行しない。
- PR #14の3 OS製品テストとcoverageは成功。macOS採点jobは共通行数検査・Bunスクリプト・代表画像比較を通過し、全量610件の比較を実行中。現在の公開gateはmain pushの同一HEADに対する `drawio.yml` と `drawio-coverage.yml` の成功を要求し、PR証跡の流用は未対応。
- PR #14 HEAD `4fabdbe0dc04b695444490cda9bf1d829d6fefe5` のCIは5/5成功。score artifactをfixture照合し全量610/610・最低99.027875、代表20/20・最低99.711511を確認。最新レビュー指摘なし・thread 0を再確認し、HEAD指定でmerge。main commit `1bb94032ad55498442f6b555a815572fb7084bd0`。公開gateの [main CI](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50493506452) と [coverage](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50493506557) を実行中。
- PR HEADとmerge commitのGit treeはいずれも `715b8ffe4401ec2c1e19918c5beb606a65e201c8`。レビュー・PR採点と公開候補ソースの一致を確認したが、既存の公開gateは別途main pushのCIを要求する。
- main `1bb94032ad55498442f6b555a815572fb7084bd0` のpush 2 workflow成功。3 OS・Linux coverage・macOS採点の5項目が合格。main成果物をfixtureと照合し25分類610/610件、最低99.027875点、代表20/20件、最低99.711511点。
- [公開処理](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/50499616795) 成功。[katana-render-drawio 0.4.26](https://crates.io/crates/katana-render-drawio/0.4.26) の公開indexはyanked=false、checksumは `e130418ff6123ca9690a4357c8e834b1c41b003ce1fa5f441eebf8d00821b49a`。外部プロジェクトのCargo.lockも一致。
- Draw.io targetを4.3 GiBから2.6 MiBへ縮小。独立描画確認の初回は空き23.2 GiBのため標準25 GiB検査で開始前に拒否（記録 tmp/drawio-registry-smoke-record-b85c4c2c4b134595849b2414ff272ef0）。公開済みHTMLの未使用build中間物を回収後に再実行。ローカルmainはorigin/mainと一致、公開済み3ブランチのローカル参照のみ整理。
- 公開版の独立利用検査は終了0。外部JS指定なしで同梱JSを解決し、最小mxGraphModelからSVG生成、診断エラー0件。記録は `tmp/drawio-registry-smoke-record-fb81c542801248ee82c76959eaf8d847`。一時ビルド領域の消滅を確認。[Draw.io #1](https://github.com/yukiyukiyukihiro/katana-render-drawio/issues/1) はCOMPLETED。KRR #149の本体統合は別工程。
