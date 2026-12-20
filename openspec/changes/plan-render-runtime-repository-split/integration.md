# KRR v0.4.27 統合公開

対象は #149。利用者が依存する crate、公開型、CLI、資産と描画結果を維持する。
v0.4.26 の契約を release-contract-baseline.json、移管前の検査を validation-baseline.json で確認する。
旧実装は 805d1992 に固定する。移管済みの実装を再編集せず、公開版を依存に指定する。

- [x] 分離した11 crateの公開版と通常依存をcrates.ioインデックスで確認した。
- [ ] 公開API、旧Markdown型、実行パス解決、CLI、配布物と複数機能の回帰を照合する。
- [ ] lockと公開元・配布物を照合し、依存図と移管状況を更新する。
- [ ] 変更実装は200行以内とし、静的検査、既存テスト、カバレッジ、利用側契約を検証する。
- [ ] 各所有元の正式な検証とKRRの3 OS検査を対応付ける。未検査の項目を除外しない。
- [ ] Draftでのレビューと個別対応後に正式CI、保護マージ、公開版の取得と利用を確認する。

## 統合時の検査記録

- 7cf2f20b からの作業差分、入力SHAは各runのsources.json。just ast-lint は tmp/integration-ioa4xp51 で終了101。旧MathJax/V8経路の変異検査55件が、分離後のlib.rsを旧実装と解釈して失敗した。
- cargo test -p kdr-linter --test ast_linter ast_linter は tmp/integration-d4hfz9it で終了101。関数分割とコメント修正後、同じ検査は tmp/integration-ykb1_0yh で2/2、終了0。
- 旧実装の変異検査は共通基盤と同じ805d1992の実装を入力とし、パーサーのmanifestとlockは検査バイナリの現行入力を使う。旧実装での合格を公開版検証へ転用しない。公開版は配布物・所有元CIと、現行KRRの統合テストで検証する。

## 公開依存への切替の検証

各IDは tmp/integration- 以下の接尾辞。run.json と run.exit にコマンドと実終了結果、sources.json に検査時点のソースSHAを記録した。

- 旧検査の入力を分離。38x5lp12 はテスト内のモジュール参照、7je5k6ug はmacOSの一時パスの正規化で失敗した。ursb0ah8 で最小入力、thc6b6mf で90/90、_3hqr9zx で just ast-lint 全体が成功。CLI入力参照は epugzwfx の未解決importを修正し u5bwwt54 で8/8と4/4。
- tjoy1z81 で本体とCLIの全ターゲットのコンパイル検査、e7rmeb0r で旧資産4名と混在描画を確認。kv1_76ru で本体122、CLI120が成功。子プロセスでの再実行は重複計上しない。別途1件の公開Live入力専用診断は未実行。
- h6h3i77n でfmt成功。lyq77vl1 のlintでは本体成功後に独立した性能ハーネスのlock更新が必要だった。1d8_n7y4 で解決を更新し ha73guy1 の専用検査、zxsyt_xb の全lintが成功。基準0.4.23は維持した。
- pnb48hbx、ynhxyo2h、v3t0qwzv でPython lint、strict mypy 265ファイル、既存33/33が成功。9_tzmmrk で公開対象テスト22/22。88802026 で所有元11件の公開と同一SHAのpush、lock、製品依存36本と開発依存2本、行数の負例16件を確認。
- 6reod0j6 で公開手順の1件が未コミットの Cargo.toml を拒否。mir_tzmr で旧HEADを明示し同じ拒否を再現。候補を固定して再検証する。
- _qt_urbx は旧実装の入口26件の未接続を検出した。現在の公開パッケージには収録しない。削除前に移管先と旧検査からの参照を照合する。

## 依存更新と統合の再検査

- 旧SVG依存を直接参照する検査は s83bj4q3 で失敗。新構成ではSVG公開元のmanifest、解決されたHarfRustの別名、lock、VCS SHAを検証する。SVG負例3件、TOML読込13件（mfg8z8wy）、依存検査の回帰87件（yw04vaqh）が成功。
- 依存更新でobjectの版が変わり2s6ek6g3で5件中3件失敗。解析器・収集側の版をそろえ、5y9egrfh、5y8s181rで5件・8件、66c73twzで209件が成功。v3kv3v7xでruntimeとCLIの全targetを確認。
- 容量管理の補助関数分割後、1cz2q146で34件中3件が旧patch先で失敗。実際の参照先に変更し、g29i_i7mで34件成功。757742r7でPython lint、15fxl17aで307ファイルのstrict mypyが成功。
- Bunの終了コードのnullable化、TypeScript 7.1でのAPI移行を8wa08w56で検出。45iykkyoはNodeの相対import解決で41件失敗。パッケージ内のimport先を明示してdpia4hzuで実エンジンの1件、vmjud2v2で型検査、u_7m_ozqで140件すべて成功。
- _vw74ju5ではnode_modulesの他製品のobject依存と、所有側のJS入力を直接依存として集計していた。KRRは公開済みrendererを利用し、その配布物と同一のMermaid、ZenUML、Draw.io原本を照合する。JS原本はMermaid 12.3.0-krr.pr6823.1、zenuml-core 4.15.2、Draw.io 32.8.0。上流の13.0.0、4.17.3、33.0.3への更新は含まない。utn12pmsで資産の負例を含む4件成功、k2jmu9g0で534項目の検査が成功。
- cvmkdv91で所有元の検査を追加。9r99l87pで公開11件と重複を除く26件のpush検査を再取得して照合。py55o3slで必須workflowの回帰3件成功。sne9oqaqの内部依存検査はHTML性能検証用のlock自動更新が4,790行のファイルに掛かったため行数違反。例外は未登録。
- q5hol55mで旧runtimeのRust 1,666ファイルを所有元の公開SHAと比較。1,332ファイルは同じGit blob、327ファイルは同名差分、3ファイルは名前変更など、4ファイルはKRRの公開窓口。名前だけの一致は逐語移植の証明に含めない。
- 所有側に同名のないテスト13件のうち、11件はKRRの実行パス、1件は複数描画器の組み合わせ。残る形式不一致の拒否テストは旧backendsからKRRのrenderer直下へ移し、インポート先だけ公開経路に変更。i964ss32でAST、c7wyxsjbで整形検査が成功。
- wzwub28t の cargo test --locked -p katana-render-runtime -p katana-render-runtime-cli --tests --no-fail-fast が成功。runtime 124件、CLI 120件。子プロセスの1件は重複集計しない。外部Live入力と設定を明示する診断専用の1件は別に未実行。
- uslk2ge2 でMoon 2.6.10はレビュー済み2.6.8との不一致により失敗。Justfileのdepends-update-mutationsは @moonrepo/* を明示的に更新対象から外す。既存の2.6.8に揃え、w89ht_zcのfrozen install、amu32i00の依存534項目、w0msw21tの型検査、zov_mlyhの140件は成功。
- wlbyfjk1の bun scripts/html/harness-contract-cli.ts はバージョン検査を通過後に18件を拒否。実行元15ファイルと実行・外部ツール・import解決の3項目。SWCとTypeScriptの検証済み版、分割した実行経路の照合が必要。完了まで完全検査・pushは行わない。
