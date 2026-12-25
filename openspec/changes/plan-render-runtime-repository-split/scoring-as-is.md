# 描画スコア検証の現状

## Draw.io

```mermaid
flowchart TD
    A[代表20件] --> B[全量610件]
    B --> C[分類ごとに最大2並列]
    C --> D[候補SVG生成<br/>分類内はfixtureごとに逐次CLI起動]
    D --> E[公式SVG・PNG生成<br/>分類内はfixtureごとに逐次]
    E --> F[候補SVGをPNG化]
    F --> G[公式画像と候補画像を比較・採点]
```

- CIの成功回では代表20件に7分10秒、全量610件に39分43秒。全量は610件合格、最低99.027875、例外0。代表は20件合格。対象は旧候補 `0ace8163`。後続のテスト追加を含む最新版は別途検証する。 [CI](https://github.com/yukiyukiyukihiro/katana-render-drawio/actions/runs/49891260509/job/153752613194)
- 全量の経過時間を610で割ると約3.9秒/件。2並列のため、各fixtureの処理時間ではない。
- 成功回のスコア証跡を集計すると25分類の件数は最少2件、最多99件。最多はblog 99件、examples 73件、GCP 55件、business 47件、software 36件で、分類ごとの仕事量に差がある。件数だけでは各分類の実時間を判定できない。
- 分離先Gitには既存の公式PNG・SVGが各630件ある。basic 12件について今回のローカル生成物とSHAを照合するとPNGは12/12、SVGは1/12がバイト一致した。既存参照導入commit `75f6a8d` と現候補 `dd8dbc4e` の間に公式resource resolverは変更されている。既存の公式参照に入力由来を記録するmanifestは確認できておらず、SVG差分の意味と再利用適格性は未検証。
- 各工程の内訳、fixtureごとのばらつき、CPU・メモリ使用率、並列度を変えた場合の影響は未測定。ローカルで同じ入力と採点手順を使って確認する。
- ローカルの `basic` 12件を対象にした予備測定では、候補SVG生成5.88秒、公式SVG・PNG生成7.92秒、候補PNG化0.80秒、採点7.33秒で合計21.93秒。12件すべて合格し最低99.726854。工程の時間は実行観測の値で、機械可読の計測ログは未確認。使用binaryのSHA-256は `cab86a3ec42406ea4a75c4b12b23ab4e6c4468b9572af024182056dbd5eb6ad7`、HEADとの対応を示すbuild receiptは未確認のため正式候補の合格には使わない。証跡 `krr-modules/.publish/katana-render-drawio/tmp/krr-drawio-ci.asis-basic-candidate-20261217/comparison/scores.json`。
- 代表20件に工程計時を接続した診断では、候補SVG 55.681秒、公式SVG・PNG 24.706秒、候補PNG化 16.315秒、採点29.323秒で、各工程の実終了は0。計測recordのHEADは `dd8dbc4e`、実行開始時のworktreeはdirty。記録は `krr-modules/.publish/katana-render-drawio/tmp/krr-drawio-timing-smoke-escalated/timing`。単発の観測であり、使用binaryとsourceの正式receipt、前後の同一環境比較、改善効果は未確認。以前のCI値とは実行環境が異なり直接比較しない。
- 同じ代表20件の候補SVGは逐次生成されている。保存済み出力の更新時刻の差を診断したところ、直前の出力から `diagrams-i18n` まで約15.412秒、`templates-aws-aws_1` まで約9.724秒、`templates-tables-gantt_1` まで約6.790秒、`examples-Wireframe` まで約5.746秒だった。出力更新時刻からの近似であり、CPU時間や描画処理のみの時間ではない。分類ごとの件数だけで負荷を均等と見なさず、完了順に新しいfixtureを割り当てる設計の評価に使う。
- Azure 2件の診断では、現行の4工程を直接呼ぶ比較と工程計時付き比較を各1回実行した。工程時間の合計はそれぞれ12.540秒・12.964秒。単発で、計時付きの合計にはmanifest作成や計時ツールの前処理が含まれないため、差を正式な計時オーバーヘッドとは扱わない。候補SVG 2/2、公式SVG・PNG 4/4のSHAが一致し、2件のスコアは全項目一致。候補PNGは2件ともSHAが異なったが、ImageMagick AEは両方0で画素一致し、異なるPNG chunkは`tIME`と`date:create`・`date:modify`・`date:timestamp`の`tEXt`だった。以前のrunのbinaryとsourceの正式receiptは未確認。証跡 `krr-modules/.publish/katana-render-drawio/tmp/drawio-phase-reference-azure-20261217` と `tmp/drawio-phase-two-20261217`。
- 同じbasic 12件と同じbinaryによる候補SVG生成の予備比較は、逐次5.390秒、2並列2.778秒。各12件が終了0で、fixture名ごとのSVG SHA-256が一致した。2並列の出力を画像化した採点も12件合格、最低99.726854。子processの最大RSSは収集したが同時稼働の合計RSSではなく、全体メモリの比較は未測定。証跡は同ディレクトリの `bench-logs/python-sequential.json` と `bench-logs/python-parallel2.json`、`python-parallel2-comparison/scores.json`。binaryとsourceの正式な対応は未確認。
- 公式生成は分類ごとにChromiumを起動し、fixtureごとにページを作成して閉じる。分類内の `render` は完了を待ってから次へ進む。採点側の共通 `reference_image_ops.ts` は画像の正規化・比較でImageMagickの子プロセスを呼び出す。呼び出し回数やその内訳は未測定。
- 比較入口の `reference-pairs.ts` は公式PNG・公式SVG・候補PNGのslug一致を要求し、`reference_image_ops.ts` の正規化が読む採点画像は公式PNGと候補PNGである。候補SVGはnative画像化の入力で、公式SVGも成果物の一覧・証跡として維持する。公式PNGが一致しても、既存の公式SVGと出自の契約を省略してよい根拠にはならない。
- 公式生成ではfixture、Draw.io JS、resource manifestと資源、生成コード、Chromium、フォント、撮影設定を使う。`official-source-fonts.ts` はfixtureからHTTPSの `fontSource` を取り出し、`official-resource-resolver.ts` は未収録の `icons.diagrams.net` 資源を取得する経路を持つ。ネットワーク応答を固定・照合できない場合、その応答を使う参照をローカル入力だけで再利用可能と判定できない。
- 現時点で同梱の `.drawio` 630件のbasenameには重複がない。ただしこれは現行入力の観測であり、将来も全分類で一意という契約ではない。fixtureの生テキストに `fontSource`・HTTP URLを含むものは46件あるが、圧縮された図もあるため、これを外部依存の全件数とは扱わない。
- 公式生成の予備実験では、2 fixtureをそれぞれ別の生成プロセスとして実行した場合、逐次3.389秒、2並列1.041秒で、公式SVG・PNG計4件のSHAが一致した。同時プロセスの合計RSSの観測ピークはそれぞれ約554 MiBと約1,091 MiB。各fixtureで別のChromiumを起動する実験のため、現行の分類内でChromiumを再利用する直列フローとの直接の速度比較ではない。証跡は `krr-modules/.publish/katana-render-drawio/tmp/krr-drawio-ci.asis-basic-candidate-20261217/official-parallel-exp`。
- 同じ2 fixtureで現行の1 Chromium再利用・直列方式を測ると2.177秒、合計RSS観測ピークは約630 MiB。別Chromiumによる2並列の1.041秒・約1,091 MiBと比較すると、出力4件のSHAは一致した。この小規模な単発実験では並列側の時間が約52%短い一方、観測RSSは約1.73倍。証跡は同ディレクトリの `single-browser.json`、`parallel2.json`、`rss3-parallel2.json`。
- basic 12件をワーカーごとにChromiumを再利用して測定した。1ワーカーは7.776秒、2ワーカーは最長4.280秒で、それぞれ正常終了し公式SVG・PNG計24件のSHAが一致。全ワーカーを同時に含むRSS観測ピークは約768 MiBと約1,376 MiB。2ワーカーは入力を6件ずつに分割しており、測定は単発。証跡は同じ親ディレクトリの `worker-parallel-exp/worker1.json` と `worker2.json`。
- 公式画像cache試作をbasic 12件で測定すると、初回24.409秒、全件hitした2回目16.845秒。別の内訳計測では `system_profiler SPFontsDataType -json` に14.651秒、フォント実体のSHAに0.426秒かかった。参照画像生成を省けてもfont列挙が支配的で、通常生成の予備結果7.92秒を上回る。計測条件の差とbinaryのsource対応に留意し、同条件で改善前後を再計測する。証跡 `krr-modules/.publish/katana-render-drawio/tmp/drawio-cache-profile-20261217/{runs,components,key}.json`。
- 別の未公開owner接続試作では12件の初回16.219秒、再利用5.866秒。owner側へ12件の読出しをbatch化した処理は0.379秒で、生成SVG/PNG 24件のSHAが一致した。ただし試作はbrowser/font identityを環境変数の自己申告に頼っており、入力の完全性を保証できないため撤去済み。正式な実装・品質判定へ転用しない。証跡 `krr-modules/.publish/katana-render-drawio/tmp/drawio-owner-cache-profile-20261217/{runs,batch}.json`。
- CoreTextの `CTFontManagerCopyAvailableFontURLs` による予備列挙は約0.02秒だが、取得した336パスと `system_profiler` の365パスを照合すると後者だけの29パスがあった。現在は両者の意味・利用可能性の差を未解明としており、CoreText列挙のみで同一性を保証できるとは判断しない。証跡 `krr-modules/.publish/katana-render-drawio/tmp/drawio-cache-profile-20261217/coretext.json`。
- 不足29件は今回すべて `/System/Library/Fonts` 配下だった。CoreText取得分に29件を加えた365件（約2.19 GB）のSHA計算は3.056秒。ただしこの補完集合は当該端末の観測結果に限られ、他環境やChromiumが実際に参照可能な全フォントの網羅性は未検証。証跡 `krr-modules/.publish/katana-render-drawio/tmp/drawio-cache-profile-20261217/coretext-union.json`。
- 分析と改善案の反復では、特徴の異なる分類から一部を選び、件数と入力を固定して前後比較する。最後に全610件で品質を確認する。
- 本人から、公式側と候補側を並行させ、それぞれのfixture単位の画像生成も可能な範囲で並列化し、両方が揃ったfixtureから採点する案が出た。成果物と証跡の対応、失敗と再実行、ブラウザー・CPU・メモリへの影響、出力と採点の一致を測定して並列数を決める。
- 本人から、公式描画JSの版が変わらない場合にローカルの公式画像を再利用する案が出た。fixture、JS本体、生成処理、描画設定、フォントや画像資源、ブラウザーなど画像に影響する入力と出力の一致確認を再利用条件として設計する。必要な入力は実際の依存経路と比較検査で確定する。
- 本人から、採点はローカルで行い、CIでは結果の証跡を検証する案が出た。現行証跡で対象ソース・入力・ツール・環境・生成物・採点結果・実行の対応と完全性を検証できる範囲を調査する。証明が不足する部分、共有・保管方法、再実行条件とCIの検証内容を設計・検証する。
- `drawio-compare-prebuilt` は、候補SVG生成、公式参照生成、候補PNG生成、比較を実施する。全量は25分類を既定2並列で実行する。根拠は分離先 `Justfile` の `drawio-compare-prebuilt` と `drawio-compare-full-loop`。

## Mermaid

```mermaid
flowchart LR
    A[公式参照を生成・固定] --> D[比較・採点]
    B[候補SVG生成] --> C[候補を画像化]
    C --> D
```

- 正式比較は固定した公式参照を利用し、言語別の設定と証跡を検証する。公開候補の全117件の時間は未測定。根拠は分離先 `scripts/mermaid/quality.just` の `mermaid-reference-strict` と `mermaid-compare-prebuilt`。

## PlantUML

```mermaid
flowchart LR
    A[固定済み公式PNGと入力の検証] --> D[比較・採点]
    B[候補SVG生成] --> C[候補を画像化]
    C --> D
```

- 直近のLinux CI採点工程は37秒で成功。通常の比較では固定済み参照を検証して利用する。根拠は分離先 `Justfile` の `plantuml-compare-ci`。 [CI](https://github.com/yukiyukiyukihiro/katana-render-plantuml/actions/runs/49564978016)

## 共通部分

3 repoは共通検証repoの `reference-score` を利用する。公式画像の生成と再利用契約、候補の描画・画像化は各repoで異なる。工程別の実測と出力・採点値の照合を行い、改善可能な共通部分と各repo固有の部分を設計する。

## ローカル採点の証跡

- KRR本体には、同じPR・base・HEADと検査範囲の保守者によるmacOS検査証跡をCIで確認する既存の仕組みがある。証跡は実行の暗号学的な認証ではなく、不一致や未提出時はCIで実検査する。 [既存の説明](../../../docs/development-efficiency.md)
- Mermaidの正式全件検証はHTML配布物の版・SHA・ソースを検証し、managed receiptと結果の公開用証跡を扱う。ローカル採点結果をowner CIに取り込む入口は確認できていない。
- PlantUMLは公式参照のJAR、fixture、画像、rasterizerのハッシュを検証し、生成時のOS・Java版も記録する。ローカル採点結果そのもののCI再利用は未確認。
- Draw.ioの今回のCI artifactはスコアとログを含む。ローカル結果について、ソース、入力、実行環境、ツール、結果を結び付けてCIが検証する入口は未確認。
