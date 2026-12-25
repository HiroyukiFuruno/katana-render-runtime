# 描画スコア検証の改善設計案

この案は `scoring-as-is.md` の現状調査と、Draw.io basic 12件の予備測定に基づく。既存の採点値・入力・証跡の契約を変更しない。本人の最新指示により、公式画像は完成成果物とし、再利用判定には公式生成JSの版とfixture入力を用いる。並列数とCIへの証跡受入方式は実測して決める。

## 設計判断と根拠

| 判断 | 根拠と残る確認 |
| --- | --- |
| 公式参照の再利用をDraw.ioの優先課題とする | 現状は分類ごとに毎回生成する。basic 12件では生成に7.92秒。既存630組は出自manifestがなく、現行生成SVGは12件中11件でバイト不一致のため、そのまま有効と判定しない。 |
| 再利用判定を公式生成JSの版とfixture入力に絞る | 本人は、フォントは完成画像に反映済みなのでキャッシュ判定に使わないと指示した。試作ではfont列挙だけで14.651秒かかっていた。画像の欠落・破損は別途SHAで検出する。 |
| 既存の正式参照契約と管理済みrunを先に使う | MermaidとPlantUMLは既に固定参照の検証がある。共通の新規キャッシュを全rendererに強制しない。Draw.io固有の参照入力と既存run管理で不足する責務だけを追加する。 |
| 長期間再利用する参照と実行結果を分ける | 採点runは既存の管理入口で保持・回収し、参照の再利用先がrunの回収で消えないことを確認する。参照原本や保護対象を置換・削除しない。排他と中断後の復旧は既存管理機構を優先し、必要な責務だけを実装する。 |
| 公式・候補を独立に進め、両方が揃った入力から採点する | 現状は分類内で全工程を直列に実行する。basic 12件では公式生成の1/2ワーカーが7.776/4.280秒、候補生成の逐次/2並列が5.390/2.778秒で、対応画像のSHAは一致した。ただし単発の予備結果であり全体速度の保証ではない。 |
| 並列度は比較実測で決める | 公式側2ワーカーは観測RSS約768 MiBから約1,376 MiBへ増えた。固定のCPU数から最適値を決めず、比較対象・環境を揃え、時間・同時RSS・出力と採点の一致を測る。 |
| ローカル証跡は厳格に照合し、不一致ならCIで検証する | KRRには保守者の検査証跡の既存方式があるが、ownerの採点にはそのまま適用できない。対象source・全入力・ツール・環境・出力・実行結果・提出者の束縛を設計し、欠落や不一致を合格にしない。署名なしの記録を暗号学的な実行証明とは扱わない。 |

### 実装前に解決する項目

1. 公式JSの実体SHAとfixture入力SHAが一致する画像だけを再利用し、画像の欠落・破損は再生成する。font、OS、ブラウザー、外部通信をhit判定条件にしない。
2. 既存run管理・保護参照と再利用保存先の所有権を照合し、参照中の削除や異なる試行の混入を防ぐ。既存の試作ownerは必要性・複雑さ・静的検査の対象を再評価し、完成済みとは扱わない。
3. 採点の単位と集約処理を確認し、fixtureごとの並列化が既存の結果・失敗判定・件数を維持することを示す。
4. 小規模な固定入力で既存方式と比較し、画像・全スコア・失敗処理、実時間と同時RSSを記録する。最後に既存の全量品質ゲートを維持する。
5. 共通repoで新規に追加するコードに対し、対象言語と検査入口を確認する。KRRの200行規約と実際のAST適用範囲の差を明らかにし、必要な静的検査をCIへ組み込む。機械的な行分割や閾値緩和はしない。

現行KRRの `just ast-lint` はRust向けテストで、`crates/kdr-linter/src/workspace.rs` に定める4つのRustソース・テストルートを検査する。共通repoのPythonとTypeScriptはその対象外であり、共通repoには独自のBiome設定とAST検査入口も確認できない。新規実装を既存検査に通したとみなさず、共通repo側で適用可能な検査の導線と違反検出を確認する。

共通repoのGit管理済み `scripts` 配下を物理行数で数えるとPython・TypeScript 197ファイル中73ファイルが200行を超える。これは既存ファイルの調査値で、新規の未追跡ファイルは含まない。全域に新ルールを直ちに適用すると既存違反も検出されるため、既存違反を放置して全域適用済みと称さず、対象範囲・既存違反への対処とCI移行手順を設計する。新規試作の超過は採用前に責務ごとに解消する。

### 既存処理に合わせた並列化の境界

- `candidate-svg-rasterize.ts` は現在、分類のfixture一覧と公式SVG・PNGの全slugが揃ってから候補SVGをまとめてnative rasterizerへ渡す。候補と公式の生成開始は並列化できるが、現行のままではfixtureごとに完成順の採点を開始できない。native rasterizerの起動・処理単位を変える前に、単件化による起動費用と画像の一致を比較する。
- `reference-compare.ts` は全pairを読み、共通の `MagickOps.prepare()` が比較出力先を消去・作成してから、正規化・採点・contact sheet・reportを作る。複数workerで同じ出力先を使うと互いの結果を消去するため、worker別の独立作業領域に分ける。最後にslug順で重複・欠落を拒否し、従来どおり全件のcontact sheetとreportを作る。個別結果だけを正式な全体成功にしない。
- スコアは全体集計値だけでなく、各fixtureのRMSE・MAE・PHASH・寸法・個別下限と合否を維持する。対象のbaselineはslugごとに適用し、順不同のworker完了と正式出力の順序を分離する。
- 管理済みrunの `managed_validation_output.py` はfamilyごとの排他と保護参照を扱うが、run間で参照画像を保持するcacheのownerではない。既存run内部を長期cacheとして扱わない。参照を利用中のrunにコピーしてその所有範囲へ移し、cache操作・回収と並行する場合の整合性を別途確保する。

### 計測と反復を見落とさない入口

- Draw.io比較入口で、候補SVG、公式参照、候補PNG化、採点を別々に計時し、各runの管理領域に工程名・開始終了・実終了コード・コマンド・入力識別を保存する。失敗も記録し、欠落を成功扱いしない。実行結果と出力の所有・回収は既存のmanaged入口を維持する。
- 既存 `validation-timing/measure.py` は1コマンドの経過時間と終了コードを保存できるが、入力は呼出側が明示したファイルに限り、測定結果の再利用可否は判定しない。現状の計時結果だけで公式画像・品質ゲートの同一性を証明しない。子コマンドargvを変更せず、記録・判定が落ちた場合も失敗とする。
- 計時を追加しただけで高速化完了とは扱わない。同じfixtureと条件の小規模群で工程別時間・全体時間・画像・スコアを測り、支配的な工程を特定してから設計変更を適用する。最終的な全量検査は既存の品質条件を維持する。
- 15分以上の実行に対するグローバルhookは現在の `functions.exec` からの実行を捕捉していない。通知だけで分析・改善を強制できたとは扱わない。正式な再実行入口側に、該当実行の計測・原因・改善判断・比較証跡を確認する契約を設計し、同一入力の長時間全量反復を無根拠に開始できないことをテストする。開始済み検証の回収や独立作業は妨げない。閾値のテストには時刻を制御できる小さなfixtureを使い、15分の実待機を必要としない。
- Draw.ioの標準全量処理は `drawio-compare-full`、`drawio-compare-full-prebuilt`、`drawio-compare-full-loop` の経路から到達する。共通の実行点で1回だけadmissionを行い、外側から重ねて同じ排他を取得しない。直接loopを呼ぶ場合にも同じ検査を通す。通常レシピの外で個別コマンドを手動実行した場合まで防げると主張しない。
- 全量runの開始・終了・中断と対象identityを管理し、前回15分以上のrunがあれば、工程別の実測・原因・改善案の採否・次に測る条件を、同じ対象に結び付けて検証する。初回は計測付きで開始し、未完了runは所有processの終了と実結果を先に回収する。失敗したからという理由だけで再実行を許可せず、既知失敗の最小再現・修正を既存規則どおり先に確認する。
- identityにはfixture、実行binary、公式JS・資源、描画と採点処理、toolchain・環境、閾値を含める。Git HEADだけの変化で有効な証跡を捨てず、同一binary・入力・環境を既存validatorで確認して再利用する。内容が足りない記録や手動入力だけの自己申告を品質合格にしない。CIでも既存の全量品質条件を維持する。
- admissionのfixture一覧は実入力から再取得し、呼出側が自己申告した件数だけで全量と認めない。欠落・余分・重複、別runの出力、出力先の既存物、lock競合、中断と回収、15分超の分析欠落を小さなfixtureで負例検証する。正式全量の受入件数は既存の610件、代表は20件を維持する。

### 参照の保存・読出し・回収

1. 公式JS実体SHAとfixture入力SHAから再利用keyを決める。両者が同じ場合は、フォントを含む生成済み画像を完成成果物として再利用する。出自が記録されていない過去画像は初回に再生成し、その結果を次回以降に使う。
2. 正常に生成された公式SVG・PNGは、一時領域に両方とidentity・ファイル内容digest・一覧を保存し、検証後にまとめて公開する。publish失敗時の可視状態、競合するpublish、kill後の残存物について回帰を用意する。
3. 読出しはidentity・一覧・内容digestを照合し、独立したmanaged runへコピーする。既存原本のinodeを置換せず、読出しと回収の競合を防ぐ。digest省略による高速化は破損の検出契約を失うため採用せず、実測に基づきbatch化や重複のない読込みで短縮する。
4. 参照の回収では、保護refが指すpathとの包含関係を確認し、読出し中と証跡で保護された原本を消さない。単に同一fixtureの新keyができたことだけを、旧keyが不要である証明にしない。回収対象と失敗時の扱いは既存ownerと整合させ、未登録のデータを削除しない。

Mermaidのstrict経路では、公式画像と候補のcapture contextを同一にする検査が再利用条件へ混入し得る。公式側は過去の生成receipt・入力JSとfixture・生成画像のdigestをそのまま検証し、候補側は現行source・生成receipt・画像と既存score基準を独立に検証する。過去receiptの書換えや現行font・OS・browser・通信の一致を公式画像の再生成条件にすることはしない。現行の比較経路が公式・候補のcontext一致を要求する箇所は、実際の受入経路と回帰を確認し、独立した生成証跡と品質判定を維持したうえで再利用を阻害しない契約へ変更する。正式gateのscore・対象件数は下げない。

2026-12-17の経路確認: `reference_pair_repository.ts` の正式比較は両者の `sourceFontUrls` と `externalImageWaitPolicy` の一致を要求する。`validateStrictCaptureContext` に両者で異なるfont URLを与える限定再現は `Strict capture context mismatch for sample: sourceFontUrls` を返した。ただし実際のstrict receipt検査 `rasterCaptureContext` は各側に空のfont URLと固定の画像待機policyを要求するため、この限定再現だけでは過去の正式画像が実際に再利用不能になると断定できない。さらに `raster-comparison-binding.ts` は検証済みcapture contextを公式・候補間で比較する。変更前に、公式画像単体のJS・fixture・画像digestの検証と候補単体のreceipt検証を既存入口で追跡し、実際に成立する過去画像の再利用回帰を用意する。

同日の追加確認: 正式比較の `readRasterObservation` は公式画像についてもmanifestの全 `runtimeAssets` を現在の作業ツリーから読み、当時のdigestと比較する。保存済み `owner-official-workflow-registration-20261210T094649719607Z` の英語 `08-01-c4-context-simple` のpairでは、記録された公式JS・fixture・PNGのSHAがそれぞれ現物と一致した一方、9資源中 `official-renderer.ts` と `strict-svg-external-images.ts` の2資源が現行ファイルと不一致だった。したがって、本人指定の3条件が一致するこの画像も、現行の比較経路では検証スクリプトの差で拒否される。これは単一pairのハッシュと実装経路の照合であり、過去receiptの全検証や全量の再利用適格性を示すものではない。公式の過去receiptと画像の真正性を独立に検証し、現行ソースとの一致を要求する対象を候補側へ限定する設計・回帰が必要。

英語・日本語の各先頭10件を追加照合したところ、計20件すべてで公式JS・fixture・PNGの各SHAが一致し、同じ20件すべてで記録されたruntime資源の少なくとも1件が現行ファイルと不一致だった。抽出サンプルであり、全件合格の判定ではない。

同じ英語の保存済み公式runを既存 `RasterComparisonBinding.validateOfficialRole` に通す限定検証は、現行の物理endpointの同一性不一致で終了コード1となった。これは公式pairの個々の画像ハッシュの検証以前の拒否であり、過去のブラウザー等の生成時endpointを現在も同一の物理ファイルとして要求する経路も再利用を妨げる。endpoint名や非公開観測は出力していない。過去のreceipt内に記録された生成前後の一致と、現在の再利用key・画像の完全性の検査は分けて扱う必要がある。

実装境界: 既存の現行生成検査はそのまま維持し、過去の公式成果物を受け取る経路を明示的に分ける。過去のreceipt・process証跡・pair manifestは元の固定値に照合し、過去の生成時観測の前後一致と画像・SVGのdigestを検証する。再利用判定は実際に使う公式JS資源とfixture内容を対象とし、公式側の過去のブラウザーや生成スクリプトが現在も同じ物理ファイルであることは求めない。候補側の現行binary・source・実行証跡の検証は維持する。専用回帰では、公式JS・fixture・画像・receiptの変更を拒否し、公式側のブラウザー変更だけでは拒否しないこと、既存の現行生成検査では引き続き物理identity変更を拒否することを確認する。strict公式生成は全fixtureでMermaidとZenUMLの両JSを読み込み外部diagramを登録するため、両方のJSの変更を判定対象とする。

変更準備として比較bindingとpair repositoryを責務別に分割し、関連5テストファイルの87件が成功した。実source manifestには当時の対象分割ファイル13件がすべて含まれることを確認した。個別の `codePins` 一覧にも新しい分割実装を追加し、native証跡の既存回帰66件が成功した。変更対象61ファイルはその時点の200行検査を通過した。

過去画像用の再利用入力検査を実装し、JS・fixture・証跡固定値の変更とPNG破損の拒否を限定試験で確認した。ただし現行の `verifyMermaidPair` 自体が現行runtime資源の一致を要求するため、保存済み実画像で試すと旧 `official-renderer.ts` の差異で失敗した。同じ失敗を一時生成したpairのgenerator変更でも回帰テスト化した（当初3成功・1失敗）。現行生成の検査を維持したうえで、pair内容の完全性と現行runtime資源の検査を分離する必要があった。

その後、pairの内容確認と現行runtime資源確認を分離した。現行 `verifyMermaidPair` は両方を継続し、過去画像の入力検査だけが内容確認を利用する。関連5テストファイル68件が成功し、旧generator変更でも公式画像を受け入れる回帰を含む。上記の保存済み英語pairも入力と画像の照合を通過したが、当初の診断ではmanifestの固定値を同じファイルから計算したため、独立した元receiptによる正式な受入証明ではない。その後、元receiptが実際に保持する画像・SVG・設定・provenanceの各digestを受け取って照合するAPIへ変更した。

新APIを保存済み英語pairに適用し、official-inputsに記録されたreceiptのSHAを確認して、そのreceiptから対象行を取得した場合にも、両公式JS・fixture・画像と一致することを診断で確認した。この診断ではofficial-inputs自体の外部固定を検証していないため、正式ゲートの合格ではない。

過去の公式roleを明示的に読む関数を追加した。receiptのSHA、inventory、生成前後のendpoint記録、browserの生成時証跡は検証し、過去endpointの現在の物理ファイルは開かない。通常roleは従来どおり現在のendpointも検証し、candidateを過去公式roleとして読むことは拒否する。保存済み英語runを既存のprocess evidence builderから読み、59件のinventoryと元receiptを確認し、そのうち1件の両JS・fixture・画像を照合できた。元の登録入力自体の外部固定と全59件の画像照合はこの診断では未実施。

その後、同じ英語runから先頭5件を抽出し、元receiptの各行に対する両公式JS・fixture・画像・SVG・設定・provenanceの照合が5件すべて成功した。これは既存のprocess evidence builderを通した診断であり、登録入力の外部固定や残り54件の正式採点を代替しない。過去roleの限定回帰4件を含む関連3テストファイル60件も成功し、生成中のendpoint変化が記録されているreceiptを拒否する回帰を追加した。

正式一括比較の入口から過去公式roleの事前検証を呼び、requestに固定された両JSとfixtureのdigestを元receiptの行と照合する経路を接続した。画像の実体照合・全件採点と候補の現行endpoint検査は後続で維持する。保存済み英語59件・日本語58件のproducer証跡と再利用入力を同じ条件で診断した実行時間は約339ms。登録入力自体の外部固定はこの診断に含まれず、PNG本体の合格・全件スコア・公開を意味しない。公式JSまたはfixtureが変わった場合は現状の事前検証は拒否するため、自動再生成の経路を確認・実装する必要がある。

独立レビューで、不要なpair manifestやcapture記録の不整合が候補build後まで見つからない点を指摘された。事前検証に既存のexact inventory検査、raw/stage/canonical digest、PNG寸法、capture状態の照合を追加した。生成中のsource・rendered・loaded SVGと公開PNGの一致は既存receipt parserで検査する。保存済み117件の追加検査を含む診断は約371msで終了したが、PNG本体と採点の後続検査を省略しない。

画像欠落・破損を候補build後に発見する無駄も指摘されたため、事前検証でSVG・描画済みSVG・PNGの実体とdigestを確認し、後続採点では従来のPNG decodeとscore検査を維持する。保存済み117件で追加後の事前検証は約866ms。登録入力の外部固定や正式な画像採点は別途必要である。

追加後の独立再レビューでは、画像の欠落・破損を候補build前に検出できない問題は解消と評価された。関連13ファイルの限定回帰は96件成功し、変更対象96ファイルは200行検査を通過した。保存済み証跡を使い、異なる公式JS digestを与えた診断では候補build前の拒否を確認した。これは再生成の成功を意味しない。

公式JSまたはfixture不一致時の自動再生成は未実装。既存producerのreceiptは言語全体のexact inventoryと単一attemptに束縛され、1件分だけ古いreceiptに混ぜることはできない。不一致fixtureだけをfresh attemptで生成し、元の全件receiptと新しい部分receiptをそれぞれ検証したうえで重複・欠落のない全体inventoryを組み立てる契約が必要。過去receiptを編集したり一致済み画像を一律再生成したりしない。request・保護registry・比較bindingへの接続と負例回帰は未実装。

再生成の計画部分では、検証済み既存画像のfixture・両JSのdigestと今回必要なdigestをslugごとに比較する純粋な分類関数を追加した。変更・不足したfixtureのみ生成対象とし、JS変更は該当する全fixtureを生成対象とする。重複slug・不正digestは拒否する。この分類結果は証跡や画像の検証を置き換えず、producerと正式採点にはまだ接続していない。

2026-12-17にMermaidの既存 `just update` を実行しexit 0。Rust stableは1.100.1、指定Nodeは26.15.0、Cargo updateは互換範囲の変更0件、Bun updateとfrozen installは変更なしだった。`cargo outdated --workspace --root-deps-only` と `bun outdated` は直接依存の更新候補なし。`cargo outdated --workspace` は推移依存についてRemovedや現lockより低いLatestの表示を含んだため、この表示を単純な更新不足や成功証明へ転用せず、最終source固定後の完全ゲート前に依存の詳細を再確認する。

layered結合の調査では、既存のnormalizer・画像採点はpairごとのpathを扱える一方、class gate・native score・raster bindingなどは単一公式directoryを前提にする。単一directoryへhardlinkを並べれば画像bytesを複製せず既存path利用箇所を維持できるが、全件receiptと部分receiptの独立検証・slug routingは引き続き必要で、両pathのidentity pinと原本保護も増える。直接path解決は一時directoryを減らすが変更箇所が広い。採用方式は、正確性・保存と回収・処理コストを具体的に比較して決め、未検証のhardlinkを既存receiptの代用にしない。

共通して必要なroutingの純粋な集合検査を追加した。baseに同じslugの旧画像が存在しても、明示的にfreshを選択したslugはfreshだけを採用する。現在inventoryの欠落・余分なfresh・重複・曖昧な選択を拒否する。これはreceiptやprocess証跡の検証ではなく、正式比較への接続は未実施。

保存済み公式runのproducer証跡と5件の画像・fixture・JSを照合した診断で、1件のfixture digest変更を模擬すると4件再利用・1件生成の計画になった。登録入力自体の外部固定はこの診断に含まない。実際の部分生成・receiptのlayered結合は未実施。

部分producerの試作は実Chromiumで1件の生成に成功したが、独立レビューで中断時の子孫終了待ち、失敗証跡の物理identity、cleanup所有権、staged fixtureのidentity・inventory固定に未解決の指摘が出た。正式経路には接続せず、既存の管理された出力・プロセスownerと整合する修正と実中断回帰を先に行う。初回sandbox試行はChromiumのMach権限エラーで終了し、一時ログは削除済みであり、欠けた記録は再構成しない。

native build用の既存保護registry 2件は、相対pathではvalidatorが拒否するが、正規の絶対pathではどちらもvalidatorが成功することを確認した。各registryは2参照で、今回のEN・JA公式template／receipt／process evidenceの6参照は含まない。したがって小さな検証への流用可否と正式全量用の保護範囲は別に判定する。その後、HTML現行HEADと一致する既存candidate build proofを正式validatorで再検証し成功した。既存proofと両言語の公式証跡を既存producerへ渡して新しい全量用registryを作成し、絶対pathでcapacity admissionが成功した。現行Mermaidソース固定・build receipt生成と正式採点は未実施。

再利用するHTML proofのCargo実体digestは現在のRustup選択と一致し、新registryには重複のない9参照が含まれる。新registryは `tmp/mermaid-native-inputs-1OLvR9yy/protected-refs.json`。その後の部分公式producerの既知失敗を解消し、変更中ソースが安定してから現行source manifestを取得する。

runtime資源一覧の追記後、実Chromiumの限定2テストを実施。sandbox内はブラウザー起動の `EPERM` と5秒タイムアウト、通常環境では終了処理1件が成功したが画像生成1件は5秒タイムアウトした。通常環境の実行直後のload averageは1分23.10、観測時の主要CPU使用はMoon約338%、Avast関連合計約457%であり負荷影響が疑われるが、個別原因は未確定。タイムアウト値は変更していない。画像生成の回帰は未成功として残し、実プロセス・負荷を確認して再検証する。

その後、load averageが1分7.02まで下がった時点で、失敗した画像生成テストだけを同じ通常環境・同じ5秒制限で再実行し、1件成功（テスト時間約0.79秒）を確認した。高負荷時の失敗はそのまま記録し、両者から負荷が影響した可能性を示すが、個別の遅延要因まで特定したものではない。

未公開の共通cache試作では、`publish` がentry公開後に保護指定を検査する経路と、`retain_slot`・`prune` が物理保護refや現行slotを守らない経路が見つかった。責務分離と限定回帰による修正を進めたが、独立レビュー・通常採点入口への接続と正式測定は未完了であり、公開・採用済みとは扱わない。

以前の未公開 `official-reference-identity.ts` はフォントやブラウザーまで走査する設計だった。本人の明示指示により、この試作はhit判定に使わない。生成後の画像自体を固定成果物とし、環境が変わっても同じJS版・fixture入力なら再利用する。

```mermaid
flowchart TD
    I[入力一覧・ソース・実行条件を固定] --> R[公式画像の再利用可否を検証]
    I --> C[候補画像をfixture単位で生成]
    R -->|再利用可能| O[検証済み公式画像]
    R -->|再生成が必要| G[公式画像をfixture単位で生成]
    G --> O
    C --> P[fixtureごとに両方と証跡を照合]
    O --> P
    P --> S[揃ったfixtureから採点]
    S --> V[全件数・個別結果・閾値を検証]
    V --> E[結果と証跡を保存]
    E --> CI[CIで証跡の対象と完全性を検証]
```

- 公式側と候補側は独立に進め、画像生成と採点にはそれぞれ上限付きの並列数を設ける。小規模fixtureで1・2以上の並列数を比較し、経過時間、CPU、同時稼働時のメモリ、出力・スコアを測って選ぶ。
- Chromiumは現状、分類内では起動したインスタンスを使い回している。本人提案の分類をまたぐ共有も検討し、起動・終了コスト、ページ間の状態分離、資源使用量と生成画像の一致を測って採否を決める。
- 実装候補は、上限付きの固定ワーカーごとにChromiumを1回起動し、割り当てたfixtureをページ単位で処理する方式。入力一覧と集約結果はslug順に固定し、ワーカーの完了順に依存しない。ワーカー内再利用の性能と画像一致は実装前に限定検証する。
- 並列数はローカルPCのCPU・利用可能メモリと通常の負荷に応じて選ぶ。本人は実測で動作するなら12並列でよいと明示したため、このMacの論理CPU 12は単独分類で最大12 workerの候補とする。メモリは搭載96 GiBの3分の1である32 GiBを全体の目安とし、分類の同時実行時はCPU・メモリの予算を分担する。実際の経過時間・CPU・最大同時メモリ・失敗・描画と採点の一致を確認する。worker数だけではCPU使用率の厳密な上限や全fixtureの安定性を保証できない。
- 公式画像は公式生成JSまたはJARの版とfixture入力が同じなら再利用する。フォント、OS、ブラウザーや外部通信を再利用条件にしない。保存した画像の欠落・破損はSHAで検出する。
- 候補と公式の対応をfixture識別子と入力digestで検証し、途中失敗や再試行で別の実行の画像が混ざらないようにする。採点完了は個別結果とfixture一覧の完全一致で判定する。
- fixture単位で入力digest、正常終了、画像と証跡の一致を確認してから採点する。再試行は別の試行として記録し、旧試行の未完了画像を混ぜない。最後に重複・欠落・余分な結果を拒否する。
- ローカルの採点結果をCIで受け付ける方法は、既存KRRの保守者証跡を参考にする。対象ソース・入力・ツール・実行環境・画像・採点条件・結果の束縛と提出者を検証する。未提出、不一致、検証失敗のときはCIで実行する。実行証跡を暗号学的に証明できるとは扱わない。
- MermaidとPlantUMLには公式参照の既存検証がある。共通化の対象は実際に共通化できる証跡検証・計測・採点処理とし、各renderer固有の設定や既存の判定条件を維持する。
- 実装後は同一fixture・同一実行環境で前後の時間、画像のSHA、スコアと合否を比較する。小さなグループで反復し、最後に各repoの既存全量ゲートを実行する。

### 2026-12-18 18:24 JST以降のMermaid先行作業

- 本人指示でDraw.ioレビューの待ち時間にMermaidの実装と検証を先行する。公開順はDraw.io→Mermaid。Draw.ioの再試行は翌日12:20 JST以降。
- 既存の公式prepから同じproducerと独立receipt検証を再利用できるようにした。差分は元Markdown入力のバイト列を一意な非公開stageにコピーし、生成前後にinventory・物理identityを確認。過去公式receiptの生成時両JS記録と画像内容を照合し、同一のfixtureのみ再利用する。生成対象の新receiptは元receiptを書き換えず別々に検証。一つのディレクトリが必要な採点器向けの独立コピーviewは実装・単体試験済みだが、正式採点bindingへはまだ接続していない。
- 英語59 fixtureの登録済みの公式証跡を用いる小規模診断: 変更なしは59再利用、公式producer起動なし。作業コピーでflowchart 1件だけ変えると58再利用・1件を実Chromiumで生成。全件再生成との比較で公式準備38.062秒→2.703秒、PNG 59/59のSHAが一致。SVGは118ファイル中116一致。不一致2ファイルは同一ガント図の原本と描画済みSVGで、「今日」マーカーのxが129589→129808のみ、PNGは同一。差を隠す正規化はしていない。これは英語の公式準備だけの計測で採点時間の短縮ではない。記録はMermaid側 `tmp/mermaid-dot-differential.bNAl8zZ3/full-comparison.json`。
- stageのsource物理pinとproducerの公式runtime endpoint照合を追加後も差分を実行し、58再利用・1生成、PNGのSHA一致。記録 `tmp/mermaid-dot-differential-r2.Vj675I25/summary.json`。関連限定試験は公式差分/既存正式経路20件とview 2件成功。
- 差分切替とは別に、現候補から既存の厳密な117件採点で基準確認を開始。記録 `tmp/mermaid-dot-full-baseline.mCaVpKdk`。元receipt全体の出自、採用slugだけを採点時の観測へ紐付ける契約、候補側の新規描画、欠落・重複拒否と99点条件は維持する。差分の正式採点への接続、検証、不達修正は未完了。
- 既存117件の基準確認: 初回はpyenv shimのPATH解決が固定Python実体と違い、採点前に拒否。r2でPATHを局所修正したが、Cargoを実体から直接起動するようにPATHを変えたため既存のRustup launcher必須条件で拒否。r3はPythonだけをこの実行専用directoryから同じPinに解決し、Cargo/RustcのRustup launcherは維持。証跡 `tmp/mermaid-dot-full-baseline-r3.8lBqyrcJ`。いずれの検査も緩和していない。
- 採点接続の方針: 既存一括bindingの新schemaに二つの公式producer config/receiptと各正確なinventory、採用先を束縛する。base全件とfresh対象全件のそれぞれの証跡を元のディレクトリで検証し、採用したslugの実画像に限って現在のfixture・JS digestを適用する。採点用コピーは同じdigestで再照合し、公式・候補のselected contextと既存の構造ゲートを維持する。既存strict単層の書式・コード経路・CIの条件を不用意に変えない。request/registryが新規証跡pinを明示するまで、viewを正式な入力とは扱わない。
- r3はnative buildと両言語のHTML proof/候補sessionを通過。候補の実レンダリング後で分割モジュールの `sameFileRecords` import欠落によりEN/JAとも採点開始前に終了1。実行ログを根拠に不足importだけを修正。native receiptとmanaged比較の回帰86件合格、旧合否基準は無変更。r4 `tmp/mermaid-dot-full-baseline-r4.uvXQRxLp` を既存管理入口で開始。結果の書き込みを待ってから作業ツリーを動かす。
- r4: 同じimport欠落は解消されたが、両言語のcandidate rendererの実行証跡から `sourceAdapterPolicy is not defined` を発見。残りの分割時の名前解決を既存キャッシュ内のTypeScriptで一括検査し、同関数、`FileRecord`、`NativeRenderRow` のimportとasync戻り値型を修正。全Mermaid TSで今回の名前未定義・export不一致の診断は解消（Node/Bun ambient型が無いため全TypeScript合格とは扱わない）。r5 `tmp/mermaid-dot-full-baseline-r5.aN29kN0C` で同一のmanaged入口を再試行中。
- 差分の採点bindingへ向け、旧/新それぞれの元のexact inventoryを個別検証する観測層の草案をr5のignored directoryへ置いた。既存rendererの合格を確認するまでsource manifest側へ入れない。採用後は異なるreceiptの交換、殻だけのview、既存全件の採点なしで合格できない回帰が必要。
- R5: 正式の独立公式比較は英59件すべて合格、最低99.592654。日58件すべて合格、最低99.714765。両言語のnative product投影は親directory未作成で開始前に失敗したためmanaged全体は終了1。管理入口が新規専用投影directoryを作るよう修正。R5の固定された画像・フレームを別出力で再採点する診断は英59・日58全件合格、最低99.085711/99.10801、失敗0。旧画像を使った診断と修正後の新規managed全体の証明は別。
- 差分向けの比較binding v3で、旧・新の役割・元receipt・元inventory・source/PNGを別々に既存検証へ渡し、slug毎に採用の画像と観測を固定する。本体の候補は現行source+既存strict検証のまま。比較config writer・readerを接続。R5で生成した候補を使った初回試行は現行比較コードのfingerprintと一致しないため期待どおり拒否された。証跡を偽造・更新せず、R6で固定した現候補から再試験する。
- R6 `tmp/mermaid-dot-full-baseline-r6.5BmUrJfm` を既存managed入口で実行中。正常終了後に同じソース版・候補で実混合比較を続ける。混合試験 `tmp/mermaid-dot-layered-r2.PL74K3jP` は元producerの全59件（flowchartだけ意図的に別）＋別のfresh 1件から58再利用+1採用で正式strict採点入口を動かす。managed request/registryのsource pinへの接続は次のステップ。既存preserved artifactsから入力を準備するCLI草案を同ignored下の `prepare-official-differential.ts.draft` に保存した。
- R6は既存managed入口で終了0、R01/R02合格。英語59件、最低99.085711／日本語58件、最低99.108010。公式比較とHTML native productを含む。合計117件、失敗0。本人に報告済。引き続き差分経路の検証は別。混合試行は当初テストdriverが絶対pathをjoinし失敗、driverだけ直してrerun。R6 candidateのsourceは維持する。
- R6現行候補の比較入口で実混合（旧58+fresh 1）を正常終了。59全件99+、最低99.592654、通常版と全slugのscore・pass・minScoreが完全一致。証跡 `tmp/mermaid-dot-layered-r2.PL74K3jP/summary.json`。R6以後、差分prep→両公式receipt/planを含む保護registry→実request→既存managed採点を接続。従来の1層のrequestは継続。名前だけのlayer切替ではなく全fixture digestと両公式JSから採用先の再計算を行う。
- 既存の大きなrequest入力ファイルはschema、ファイルpin、fixtureに分割して関連全ファイル200行以内。限定回帰85/85合格。独立した保護registry、native productを含む正式混合117件を `tmp/mermaid-dot-managed-layered.XNl8tTln` で開始。EN58再利用+flowchart1再生成、JA58再利用。別採点と現行sourceで完了するまで未合格。リモートへは未push。
- R7差分managed実行は終了0・R01/R02=true。英59、日58、全件99以上、最低99.085711。通常R6との照合で英日各strict比較・native productのslug/score/minScore/合否が全件一致。6つの実証跡を用いた負例はすべて拒否（plan改変、古画像を再利用扱い、基礎とfreshの証跡交換、保護registry欠落、stale pair代入、同receiptの偽fresh）。記録 `tmp/mermaid-dot-layered-rejections.eX0vK2tW/summary.json`。対象実装113ファイルの長さは全て200行以内。本人に合格結果報告済。
- 既存Mermaid [PR #11](https://github.com/yukiyukiyukihiro/katana-render-mermaid/pull/11) はReady、remote/headとローカル開始HEADは9958b7aで同じ。前回Linux coverageは100/0未達。未pushの引継ぎ修正には列挙済みのCLIやresolver、Rust factsの回帰が含まれる。ローカル現行coverageの差だけ測って、remote Linuxとは区別する。実行は `tmp/mermaid-dot-native-gates.ipuUU8L1`、session 8961。Draw.ioの公開前にMermaidのmerge/公開はしない。Codexレビュー再試行も翌日昼以降。
- Mac coverage初回は整形・Rust Facts準備0、標準cleanup preflightが固定llvm-cov 0.9.4に対しPATH既定の0.9.1を拒否して終了2。削除0、テスト未実行。既存KRR保全にある0.9.4を当該実行だけ選択してr2 `tmp/mermaid-dot-native-gates-r2.j26U5LJv` で実行、session 33465。既定設定と基準は不変。
