from __future__ import annotations

import re
from pathlib import Path

from freshness_loader import (
    RETAINED_UTF8_ITER_VERSION,
)


TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 1_000_000
RUNTIME_CATALOG = Path("scripts/runtime-assets/runtime-asset-common.ts")
RUNTIME_CATALOG_CLI = Path(__file__).resolve().parents[1] / "runtime-assets/runtime-asset-common.ts"
NON_RELEASE_CARGO_MANIFEST_PARTS = {"target", "vendor", ".git", ".worktrees", "tmp", "krr-modules", "node_modules"}
KRR_SKRIFA_MANIFEST = Path("crates/katana-render-runtime/Cargo.toml")
KRR_SVG_ENGINE_ROOT = Path("crates/katana-render-runtime/vendor/svg-engine")
KRR_SVG_ENGINE_PROVENANCE = KRR_SVG_ENGINE_ROOT / "PROVENANCE.json"
KRR_SVG_ENGINE_COMMIT = "c01f0165059e472f45472cccddc573d32c13548a"
KRR_SVG_ENGINE_SOURCE_FILE_COUNT = 48
KRR_SVG_HARFRUST_ALIAS = "svg_harfrust"
KRR_SVG_HARFRUST_PACKAGE = "harfrust"
UTF8_ITER_LATEST_COMPATIBLE_VERSION = "1.1.0"
UTF_TYPES_LATEST_COMPATIBLE_VERSION = "1.0.0"
UTF8_ITER_RETENTION_CHANGES = {
    ("Adding", "utf_types", UTF_TYPES_LATEST_COMPATIBLE_VERSION, None),
    ("Updating", "utf8_iter", RETAINED_UTF8_ITER_VERSION,
     UTF8_ITER_LATEST_COMPATIBLE_VERSION),
}
SINGLE_PACKAGE_RETENTION_CHANGES = {
    ("Updating", "crc32fast", "1.5.3", "1.5.5"),
    ("Updating", "crc32fast", "1.5.3", "1.5.6"),
    ("Updating", "flate2", "1.1.10", "1.1.11"),
    ("Updating", "image-webp", "0.2.4", "0.2.5"),
    ("Updating", "smallvec", "1.16.4", "1.16.5"),
    ("Updating", "smallvec", "1.16.4", "1.16.6"),
}
# WHY: 0.4.25は依存更新後の公開候補を固定済み。全入力が一致する場合だけ
# 凍結後に公開された版を次回へ持ち越し、変更済み入力は通常の最新版検査へ戻す。
V0425_FROZEN_RUST_CURRENT = {
    Path("Cargo.lock"): "47c3276bd6591357f680973bbd574b96c92e01583229710532ae83ee9db39304",
    Path("Cargo.toml"): "001bb8ae7d34aa6f03a4e979fe49d1e46b8ab08615db7078c420ad2aadb2dc14",
    Path("crates/katana-render-runtime-assets/Cargo.toml"): "ab06237413c69883353951eb931772c219078d2d2f22a257751fbafc35dbf38f",
    Path("crates/katana-render-runtime-cli/Cargo.toml"): "453c476e11f6da0e18d265d48ac98e7674f5bc2e99aa6440417de1beeeb8bd3f",
    Path("crates/katana-render-runtime/Cargo.toml"): "c6b96e9bd814cf1e022968983a45b6e0d9b48f14381aaa636a0b67a69e9fed25",
    Path("crates/kdr-linter/Cargo.toml"): "dae81b877822e94f8244c1e846bf62284ca13977eb0c377e598439cc6343dbad",
    Path("scripts/html/performance-harness/Cargo.lock"): "bf58815ee752f891528e6f3145bace835381693de94d963f74a9b1315a0dc1fc",
    Path("scripts/html/performance-harness/Cargo.toml"): "f48872b19a3c41c529ce0d0ed701ffb0dad29c579152ca077cc8681acce898de",
}
V0425_FROZEN_BUN_CURRENT = (
    "94f301493f92e6ba3ecd22758e07da9bef06dc937ede68f2d03251f59ac349de",
    "7d1c59fe1b0ee3ce149ad668bec1e52bd3b927959ed80976afc6e5337ba9cd80",
)
V0426_FROZEN_BUN_CURRENT = (
    "0a0451b18a6684a0e0b7f0a92ad97d1d896454cc7b5fb7d9437f77603c77a970",
    "92f90a61b9e174ad5ab359887ecb274bdb36222f9e5a522e378e1948475a30ab",
)
# WHY: v0.4.26はserde_json 1.0.156の公開前に依存freshness 544件を通過して
# 候補を凍結した。全入力が一致する場合だけ、凍結後に公開された版を次回へ持ち越す。
# いずれかの入力が変わった場合は、通常の最新版検査へ戻す。
V0426_FROZEN_RUST_CURRENT = {
    Path("Cargo.lock"): "56b566e8c7dd374e9178e2017986b93da32469a6153052d6d038f1935c364b1d",
    Path("Cargo.toml"): "2cff83eda3ba298c3c2c6b1234b19839cbb8567b3fcc00d7ec283c0998ca541a",
    Path("crates/katana-render-runtime-assets/Cargo.toml"): "793e9a70ea5246298c833565f7bb22a44f01f0d6616dd0ee7129bc2cb8586f3d",
    Path("crates/katana-render-runtime-cli/Cargo.toml"): "8e079259e160878b27246af0bf950b139569c5eff842ea1c7b252633e6c9996d",
    Path("crates/katana-render-runtime/Cargo.toml"): "4e5c12db950b1aafdc5773b46dc08807e7cab40bd1820c100fbf66713122589e",
    Path("crates/kdr-linter/Cargo.toml"): "dae81b877822e94f8244c1e846bf62284ca13977eb0c377e598439cc6343dbad",
    Path("scripts/html/performance-harness/Cargo.lock"): "b84ea897d4445d1760a53fe96bb267d183d34f0d0aa96aa183f049a69a28e64f",
    Path("scripts/html/performance-harness/Cargo.toml"): "f48872b19a3c41c529ce0d0ed701ffb0dad29c579152ca077cc8681acce898de",
}
V0426_FROZEN_RUNTIME_CURRENT = {
    RUNTIME_CATALOG: "283280aba1203169ae9f92aedeeaa3f03ea50b1154e67ac46980ec223066b429",
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js"): "2c1ab92dfbd9149c5eec9c1f9c18999063b1721ad7868163ea3f4fe4e9231eaf",
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js.sha256"): "1b95f18b54ccc312be5d63d9f9eb61ac3565ee1789dc789ffd0c6acab535e77f",
    Path("crates/katana-render-runtime/vendor/mermaid-zenuml/1.0.1/mermaid-zenuml.min.js"): "f75662869d22aac58870e52370fe4c46b89b9710bf4b03df93b3227b5e18e730",
    Path("crates/katana-render-runtime/vendor/mermaid-zenuml/1.0.1/mermaid-zenuml.min.js.sha256"): "0731f20d153f2192d9acb02c5c26e45fd442d8b657d13c492e2706835248780d",
    Path("crates/katana-render-runtime/vendor/zenuml-core/4.15.2/zenuml.js"): "d7ca2b0c00573529851e95ee82eb8e36c12f8655bcc83484738f4cb98332e032",
    Path("crates/katana-render-runtime/vendor/zenuml-core/4.15.2/zenuml.js.sha256"): "d875e69ec20382a046c6624c314dd78de6e7a83aa4961e617b6e0fc585ffffc7",
    Path("crates/katana-render-runtime/vendor/drawio/32.8.0/drawio.min.js"): "c765b97e8ecb6474892cc0bb924b5482424160caf09a62fd98a1f6be72b3157a",
    Path("crates/katana-render-runtime/vendor/drawio/32.8.0/drawio.min.js.sha256"): "69f99e438e174cf361ea7f74fb69900faab593c77443052cb89ce1c3970a82da",
    Path("crates/katana-render-runtime/vendor/mathjax/4.1.3/tex-svg.js"): "23c036deccc0f2374834a47e4032e452419f3ac027bf17e17c104e2746b19f4c",
    Path("crates/katana-render-runtime/vendor/mathjax/4.1.3/tex-svg.js.sha256"): "d124370804cea655570d714ff771e3466555ed0903b6823744baf2c45175eaf7",
    Path("crates/katana-render-runtime/vendor/plantuml/1.2026.10/plantuml.jar.sha256"): "69f3f9bd9e171f1fa2d6ae39c9e354f87a36b836d9aee161b4b29a14ff495eb3",
}
V0424_FROZEN_BUN_CURRENT = (
    "950d2cc9f5530c95850fa3f92ada1e5b5cd31e33d46bbd9155e337bbaddab7df",
    "08b5f01b06835f7d036b046bd480ec1b87a39274bd7afd30f100342592e41d58",
)
# WHY: v0.4.24の凍結済み解決結果には、macOSの字形パス取得と一時オブジェクト解放の依存に加え、
# 92523897で大容量書体のスナップショット用に追加したreflink-copy 0.1.33を含める。
# tempfileは既存workspaceの解決を使用し、既存packageの版は維持する。
# ZenUML Core 4.14.0の同梱チェックサムを指定しても、Rustの依存解決は同じ。
V0424_FROZEN_RUST_CURRENT = {
    Path("Cargo.lock"): "0faf81a10dbd8da8a8c2fb582719f5fb30920d032ec42a33ab9e249bfaf2d2bd",
    Path("Cargo.toml"): "c16e1a3d2c1ee595473c857586b8e0b49c7f278e3d912d3385d4b4a220e8b725",
    Path("crates/katana-render-runtime-assets/Cargo.toml"): "ab06237413c69883353951eb931772c219078d2d2f22a257751fbafc35dbf38f",
    Path("crates/katana-render-runtime-cli/Cargo.toml"): "453c476e11f6da0e18d265d48ac98e7674f5bc2e99aa6440417de1beeeb8bd3f",
    Path("crates/katana-render-runtime/Cargo.toml"): "4452882fbae2338ce2967205832931f254f8e9170b1576d06da68efa26c58972",
    Path("crates/kdr-linter/Cargo.toml"): "dae81b877822e94f8244c1e846bf62284ca13977eb0c377e598439cc6343dbad",
    Path("scripts/html/performance-harness/Cargo.lock"): "a1d6cadb6306bd4afe910abf149a82ac2e60dffc1cd6efdbd6c296daa9320b2e",
    Path("scripts/html/performance-harness/Cargo.toml"): "f48872b19a3c41c529ce0d0ed701ffb0dad29c579152ca077cc8681acce898de",
}
# WHY: 公開候補の依存検査を通過した資産を、版名と内容の両方で固定する。
V0424_FROZEN_RUNTIME_CURRENT = {
    RUNTIME_CATALOG: "6fd45da6cca6211d8f1d50c9a3c91e4328a60142cf53352151a98b474d1640bb",
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js"): "2c1ab92dfbd9149c5eec9c1f9c18999063b1721ad7868163ea3f4fe4e9231eaf",
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js.sha256"): "1b95f18b54ccc312be5d63d9f9eb61ac3565ee1789dc789ffd0c6acab535e77f",
    Path("crates/katana-render-runtime/vendor/mermaid-zenuml/1.0.1/mermaid-zenuml.min.js"): "f75662869d22aac58870e52370fe4c46b89b9710bf4b03df93b3227b5e18e730",
    Path("crates/katana-render-runtime/vendor/mermaid-zenuml/1.0.1/mermaid-zenuml.min.js.sha256"): "0731f20d153f2192d9acb02c5c26e45fd442d8b657d13c492e2706835248780d",
    Path("crates/katana-render-runtime/vendor/zenuml-core/4.14.0/zenuml.js"): "78bd3a39c2b9b20ca50ce99d5af4e1bd28dc3b3b5112470e067ba477864369fa",
    Path("crates/katana-render-runtime/vendor/zenuml-core/4.14.0/zenuml.js.sha256"): "53d28580a99b6809ac0a512cb3a5ec6698c8e890ce431f41f26b01d8a79ede22",
    Path("crates/katana-render-runtime/vendor/drawio/32.7.4/drawio.min.js"): "6b9c79325113f1599c2a64aae284fc700c35c12e7b4bb3ab789014c1ed335aa1",
    Path("crates/katana-render-runtime/vendor/drawio/32.7.4/drawio.min.js.sha256"): "437068a2202d861382bafaeebadbd8c6f6b8fb3b36cf152cd227fc5710d4ddb0",
    Path("crates/katana-render-runtime/vendor/mathjax/4.1.3/tex-svg.js"): "23c036deccc0f2374834a47e4032e452419f3ac027bf17e17c104e2746b19f4c",
    Path("crates/katana-render-runtime/vendor/mathjax/4.1.3/tex-svg.js.sha256"): "d124370804cea655570d714ff771e3466555ed0903b6823744baf2c45175eaf7",
    # PlantUML本体はこのチェックサムを照合して取得する。
    Path("crates/katana-render-runtime/vendor/plantuml/1.2026.10/plantuml.jar.sha256"): "69f3f9bd9e171f1fa2d6ae39c9e354f87a36b836d9aee161b4b29a14ff495eb3",
}
MERMAID_SANKEY_PATCH_INPUTS = {
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js"):
        "2c1ab92dfbd9149c5eec9c1f9c18999063b1721ad7868163ea3f4fe4e9231eaf",
    Path("crates/katana-render-runtime/vendor/mermaid/12.3.0-krr.pr6823.1/mermaid.min.js.br"):
        "04fb90054bedc238f3dd62e02d0612d9e0ab7dfee68304e4eb3530fe54a556a1",
    Path("scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.provenance.json"):
        "9f20ef4829baa1b7100db20a489adb412b938ff5def6d8e944263561021b7b83",
}
LOCK_CHANGE_RE = re.compile(
    r"^\s+(Adding|Updating|Removing|Downgrading) ([A-Za-z0-9_-]+) v([^\s]+)"
    r"(?: -> v([^\s]+))?$"
)
LOCKING_RE = re.compile(r"\bLocking\s+([0-9]+)\s+packages?\b")
