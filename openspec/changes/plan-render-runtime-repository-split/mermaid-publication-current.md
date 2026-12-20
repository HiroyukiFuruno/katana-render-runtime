# Mermaid 0.4.26 公開

- [x] 176fbf9999d8c1c959f148cc164215583950bb1b のpush全6 workflow成功。50544039711 attempt 2 で117/117、英59最低99.086244・日58最低99.097570。公開証跡は分離先 tmp/score-proof-50544039711-2/public-proof.json。
- [x] 公開50555283898成功。KRR tmp/mermaid-consumer-r9ppr1d1 で registry の0.4.26からMermaid/ZenUMLを実描画、警告・エラーなし、exit 0。SHA-256 316a813680fd2083ad16f06bbf4a6bc7b78b44635e20cab7d6d0007d81584043。Mermaid #1完了、KRR #149 コメント7876920802。ローカルマージ済み6本整理。旧release/owner-crate-publicationは同等パッチ2件、未マージ履歴なので強制削除せず保持。

- [x] #22 ce6481b、50542979141 同一Macで日本語優先前はHiragino13字/PingFang4字、幅627/612、変更後はHiragino17字、幅625/595で保存済み画像と一致。レビュー指摘対応、必須7件成功、main 176fbf9。
- [x] 50544039711 attempt 1、job 155958086974 は hosted runner lost communication、原ログなし・成果物なし。採点結果は未確定。前段の日本語実描画成功、ソースとlockfile固定。同じpushの失敗jobだけ再実行。

- [x] 309d06f #22 50541958429 は日本語事前検査で失敗。17字中4字がPingFangSC。PATHにmagickなしで bun scripts/mermaid/score-japanese-preflight.ts が同じ6フレームでexit 1 (tmp/mermaid-release-xqjzglpg)。ImageMagickだけ復元し2件exit 0 (vrb649td)。ce6481b で導入順を修正、actionlint 12nxwwh4。Cargo.lock変更なし。

- [x] #21 main f15ce8e、50537911378 英59合格、日本語58中47図で不一致（採点と寸法を図番号で重複排除）。04-02 の公式612x427、製品595x427。手元の同一図は言語変更だけでは再現せず tmp/mermaid-release-e51pjh5g。単一プロセス試行 og5bq2p3 はブラウザ終了で不採用。
- [x] #22 3841da3 で hosted macOS の前後差を採取。既存の公式生成で2図を限定確認する。ローカル tmp/mermaid-release-4gm3wgp2、actionlint l8go73i8 合格。製品・lockfile変更なし。

- [x] #20 統合済み。main 5d911ce、50532405336 の just mermaid-compare-full-managed は979秒で失敗。CLI標準エラーなし、後続の合否内訳は取得不能。他5 workflow成功。
- [x] #21 04e5cf1 で非公開ログを開示せず原因を記録。tmp/mermaid-release-hg6595jk 7件、ts17kjdo 21件、sj5w44zj 両言語の模擬例外で位置を出力。正式採点は保護mainのpushで確認する。

- [x] #20 27c6318、Cargo.lockは不変。50530220896 採点用CLI事前検査でprobe-6がexit 1。just --command python3 -B scripts/mermaid/score_native_preflight.py で /bin/bash を選ぶと同じ8フレームで失敗（tmp/mermaid-release-pftio8ig）。Justと同じ unset OLDPWD 後の子のSHLVLが標準Bashで1、Homebrew版は0。後者のみで同一検査成功（tmp/mermaid-release-5ua5ucsd）。6件の回帰 tmp/mermaid-release-hik7xwi5、actionlint tmp/mermaid-release-gl36y4kn。古いcoverageのcancelは不合格に数えない。

- [x] #19 2d7628f の50525861068では両Rustup検査とrequest作成成功後、just mermaid-compare-full-managedが26秒でexit 1。採点数不明、他5本合格。公式画像と分離した起動検査 tmp/mermaid-release-fr9__3nl 成功、診断4件 tmp/mermaid-release-b8d6edso とactionlint tmp/mermaid-release-cetrdwsm 成功。CIで原因を切り分ける。

- [x] #1、#11、#17と未コミット差分を照合。#11は再レビューのためDraftに戻した。旧Linux coverage未達、macOS factsはキャンセル。
- [x] #17 の旧JS移動時の検査を修正。2873c51で747件成功、指摘1件解決、再レビュー後に2c59c73で統合。CLIの限定計測 tmp/mermaid-release-qffic3nx で95/95行、Linux全体は別途判定。
- [x] #11 のCLI・runtime・Rust facts移植の検証。9958b7aと手元の追加テストでのmacOS計測 tmp/mermaid-dot-native-gates-r2.j26U5LJv はreport 0、validation 1。4102/4110行。CLI警告・書き込み失敗・標準出力・証跡の検証から再開。
- [x] #11 6d593fb 全9件解決、Bun 748/748、正式8検査合格。main fe941db で採点以外5本成功、Linux coverage 50520256790 validator成功。
- [x] main push 50520256756 のrequest準備がexit 1（HTML証跡のbinary/artifact/Cargo一括照合、117件は未開始）。HTML cf49b88 とMermaidでハードリンクのcargo、rustcがrustup whichと不一致。実Rustupで固定前後を再現、tmp/mermaid-release-b62nq_6d で修正後の一致確認。actionlint tmp/mermaid-release-52ps9dch、比較回帰 tmp/mermaid-release-pehzpuxi。6 workflowと全117件の正式結果を再取得する。
- [x] 公開workflow、crates.ioと利用確認、#1への証跡、作業領域整理。KRR本体への取り込みは別工程。
- [x] #18 c23e825 の50524281008は事前検査exit 1。Homebrewのラッパーを介しcargo --versionがrustupを返す現象を、実Rustupと同構造で再現（tmp/mermaid-release-jsuvzsbp）。同一配布libexec内の実体への解決と実起動一致検査後、両方式で2/2（tmp/mermaid-release-q5wh82es）。再現コマンドはHTML_OWNER_ROOT指定のpython3 -B -m unittest discover -s scripts/mermaid -p score_rustup_test.py。
