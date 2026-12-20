## ADDED Requirements

### Requirement: 分離する責務と承認を記録する

各候補repoの責務、依存方向、移管するソース・テスト・資源の由来を定め、分離作業は方針への利用者の明示承認後に開始しなければならない（MUST）。

#### Scenario: 承認された方針でローカル候補を用意する

- **WHEN** 分離方針が承認され、固定したKRR commitから候補をcloneする
- **THEN** KRRルートの `krr-modules/` に登録予定のrepo名を使って配置し、KRRの取り込み前はローカルで除外する
- **THEN** 対象ソース、fixture、asset、ライセンス、由来を照合し、候補ディレクトリの `.git` を削除する

#### Scenario: 分離先からKRRを構成する

- **WHEN** 公開ファサードをKRRに取り込む
- **THEN** 分離先の実装と独立検証が全て揃っている
- **THEN** KRRの接続変更と共にルートの `.gitignore` に `/krr-modules/` を登録し、既存の公開経路と統合品質を確認する

### Requirement: KRRの利用側契約を維持する

物理分離した実装を既存のKRRから提供し、公開crate・既存import・型同一性・CLI・実行時入力・出力・保存形式の互換性を維持しなければならない（MUST）。

#### Scenario: 既存利用側が新しいKRR版を導入する

- **WHEN** 未改変の既存利用側が公開registryからKRRを取得し、従来の呼び出しとCLI導入を行う
- **THEN** Linux x64、Windows x64、macOS Apple Siliconでクリーンな再構築と受入検証が成功する
- **THEN** 通常のバージョン更新で利用でき、内部crateの依存宣言や設定変更は不要である
- **THEN** 旧公開版との契約テストが型、serde、SVG出力と寸法、診断、cache fingerprint、HTML session/artifact、CLI出力と終了コードの互換性を確認する

### Requirement: 移管する実装を逐語で引き継ぐ

移植は原則逐語とし、処理、分岐、エラー、検査、fixtureを簡略化または省略してはならない（MUST）。

#### Scenario: 機能単位の変更をレビューする

- **WHEN** 独立repoへの機能の移植をレビューする
- **THEN** 固定した移植元commit、元パスと移植先の対応、未移管の責務を確認する
- **THEN** 移植元と移植先を比較し、配置、crate参照、可視性、ビルド、検査の接続に必要な差分が明示されていることを確認する
- **THEN** エラー経路、テスト、fixtureを含む差分を機能単位で確認し、簡略化や省略のないことを確認する

### Requirement: 現行KRRの検証を全件引き継ぐ

現行KRRで実行する検証を全件引き継ぎ、対象、閾値、判定、失敗時の扱いを維持しなければならない（MUST）。複数repoが使う検証ロジックは共通の検証repoに逐語で移し、正本を一箇所としなければならない（MUST）。

#### Scenario: 移植元と移植先の検証を照合する

- **WHEN** 機能の検証または共通検証を移す
- **THEN** 移植元の入口、検査単位、実行条件、fixture、結果の利用先を移植先の対応箇所と照合する
- **THEN** 各repoのCIは、共通repoの検証済みリビジョンを利用し、機能固有の入力と実行条件を渡す
- **THEN** 対応先が未確定または未検証の検査を残件として記録し、KRRの統合リリース前に全件の証跡を回収する

### Requirement: 全量検証を所有repoで実行しKRRで証跡を検証する

機能固有の回帰・静的検査・全fixtureのスコアリング・性能・RSS・coverageは、その実装を所有するrepoのCIで実行しなければならない（MUST）。KRRの実行範囲は、公開registryからのclean build、ファサード・CLI・既存利用側・複数機能の組み合わせに固有の検証、および採用する依存版の検証証跡の照合に限る（MUST）。

#### Scenario: 検証済みのrendererをKRRが取り込む

- **WHEN** KRRが公開済みのrendererや共有基盤の版を採用する
- **THEN** KRRはrelease manifestの版・source SHA・crate checksum・featureと、必須検査を実行したソース・lockfile・fixture・実行環境・判定条件・結果を照合する
- **THEN** 証跡が欠落、不合格、対象不一致の場合は所有repoで該当する検査を実行し、証跡が揃うまで統合を停止する
- **THEN** KRRは3 OSのclean buildと公開境界の受入を実行する

### Requirement: 物理分離の採否を実測で判定する

候補境界はソースの参照グラフと同条件のPoCで評価し、既存の品質条件を維持した場合だけ採用しなければならない（MUST）。

#### Scenario: 選定された機能を分離候補として比較する

- **WHEN** 現行構成、同一repoでの論理分離、物理分離で、単独変更・共有変更・統合公開を比較する
- **THEN** 検査時間、実行検査単位、連動repo・PR・公開回数を固定条件とともに記録する
- **THEN** 依存に循環がなく、各ソース・fixtureの正本を一箇所で特定できる
- **THEN** 品質、性能、coverage 100%・未計測0、静的検査、既存fixture・統合検査を維持する
- **THEN** 採用条件を満たさない境界は依存関係または分割粒度を再設計する

#### Scenario: HTML固有の変更を検査する

- **WHEN** HTML実装に影響する変更を検査する
- **THEN** HTMLの固有品質と契約を検査し、静的fragmentが変更された場合はDraw.ioのrich label回帰を加える
- **THEN** 対象を確定できない場合は、影響の可能性がある所有repoで既存の必須検査を実行する

### Requirement: 検証済みの内部依存を統合公開する

統合リリースは検証済みの公開registry依存へ解決し、依存順と保護されたリリースの手順を維持しなければならない（MUST）。

#### Scenario: 分離後のKRRをリリースする

- **WHEN** KRRの統合版を公開する
- **THEN** release manifestには内部crateの版、source SHA、checksum、featureを記録する
- **THEN** 内部crateを依存グラフの順に公開し、未公開依存、実行されていない必須検査、検証結果との不一致があれば統合公開を停止する
- **THEN** 途中失敗後に既公開の版を変更せずに未公開の工程から再開でき、既存の互換リリースを利用できる

### Requirement: 共通repoをトランクベースで開発する

実行基盤、契約、SVG・フォント、共有サポート、共通検証の各repoでは、常にトランクベースで変更を進めなければならない（MUST）。

#### Scenario: 共通repoの変更を取り込み公開する

- **WHEN** 共通repoに機能単位の変更を加える
- **THEN** 保護されたトランクを基準に短命ブランチでレビューと必須検証を行い、そのトランクへ取り込む
- **THEN** 依存先が参照する公開版またはリビジョンは、検証済みのトランクcommitに紐付ける
- **THEN** KRRおよびrenderer専用repoの既存の開発フローはそれぞれのrepo方針に従う
