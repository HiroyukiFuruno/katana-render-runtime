# 不正な字形データのテスト用フォント

`colr_1_truncated_outline.ttf` は、隣の `colr-public-fonts/colr_1.ttf` から作成したテスト用データです。元ファイルのSHA-256は `0441303144c314d46ee12cf9742f1dd3fcbcb42700e7c51dba7b1b689c1dd1d7`、派生ファイルは `0de81c51087a26fd7bfce5d8259c43bfb13d19f8159f7ee730b5db5cdb2c1ec3` です。

再生成するには、元ファイルのバイト位置2278から4バイトの `37 11 21 11` を `00 00 00 00` に置き換えます。これにより字形の座標データが不足する状態を再現します。ライセンスは元ファイルと同じApache-2.0で、原本とライセンスの来歴は `../colr-public-fonts/provenance.json` に記録されています。
