set shell := ["bash", "-uc"]

REPO_ROOT := justfile_directory()
# WHY: 呼出名で動作を切り替えるlauncherと、委譲先のJust本体を別々に認証する。
NATIVE_JUST_EXECUTABLE := just_executable()
RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)
RTK_CMD := if RTK == "" { "" } else { RTK + " " }
RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }
JOBS := env_var_or_default("JOBS", "2")
CHECK_JOBS := env_var_or_default("CHECK_JOBS", "3")
FIXTURE_JOBS := env_var_or_default("FIXTURE_JOBS", JOBS)
export TEST_THREADS := env_var_or_default("TEST_THREADS", "2")
export CARGO_BUILD_JOBS := JOBS
# WHY: Cargo 1.100の新配置に容量管理が対応するまで、上流の移行用設定で安全な既存配置を使用する（#148）。
export __CARGO_TEMPORARY_BUILD_DIR_NEW_LAYOUT_OPT_OUT := "1"
TEST_THREAD_ARGS := if TEST_THREADS == "" { "" } else { " -- --test-threads=" + TEST_THREADS }
NEXTEST_THREAD_ARGS := if TEST_THREADS == "" { "" } else { " --test-threads=" + TEST_THREADS }
MACOS_BROWSER_CONTRACT_RUN := if os() == "macos" { "node node_modules/playwright/cli.js test --config scripts/html/playwright.macos.config.ts" } else { "true" }
COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX := "(^|[/\\\\])scripts[/\\\\]html[/\\\\]performance-harness[/\\\\]src[/\\\\]([^/\\\\]+[/\\\\])*[^/\\\\]+(_tests|_test_support)\\.rs$"
RUNTIME_UPDATE_LOG_DIR := env_var_or_default("RUNTIME_UPDATE_LOG_DIR", "tmp/runtime-update-logs")
export RUSTFLAGS := env_var_or_default("RUSTFLAGS", "-D warnings")
export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")
HTML84_CARGO := if RTK == "" { "cargo" } else { RTK + " proxy cargo" }
CARGO_BUILD := "python3 " + quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py") + " --retain-build-profile debug -- " + CARGO
KRR_BIN := env_var_or_default("KRR_BIN", REPO_ROOT + "/target/debug/krr")
export KRR_BUILD_RECEIPT := env_var_or_default("KRR_BUILD_RECEIPT", "")
export MERMAID_RASTER_SESSION_CONFIG := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG", "")
export MERMAID_RASTER_SESSION_CONFIG_SHA := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG_SHA", "")
export MERMAID_RASTER_BINDING_CONFIG := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG", "")
export MERMAID_RASTER_BINDING_CONFIG_SHA := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG_SHA", "")
MERMAID_RASTER_SESSION_CONFIG_EN := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG_EN", "")
MERMAID_RASTER_SESSION_CONFIG_SHA_EN := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG_SHA_EN", "")
MERMAID_RASTER_BINDING_CONFIG_EN := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG_EN", "")
MERMAID_RASTER_BINDING_CONFIG_SHA_EN := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG_SHA_EN", "")
MERMAID_RASTER_SESSION_CONFIG_JA := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG_JA", "")
MERMAID_RASTER_SESSION_CONFIG_SHA_JA := env_var_or_default("MERMAID_RASTER_SESSION_CONFIG_SHA_JA", "")
MERMAID_RASTER_BINDING_CONFIG_JA := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG_JA", "")
MERMAID_RASTER_BINDING_CONFIG_SHA_JA := env_var_or_default("MERMAID_RASTER_BINDING_CONFIG_SHA_JA", "")
HTML_PROBE_BIN := REPO_ROOT + "/target/release/examples/html_fidelity_probe" + if os() == "windows" { ".exe" } else { "" }
HTML_INTERACTION_REPORT := env_var_or_default("HTML_INTERACTION_REPORT", REPO_ROOT + "/tmp/html-interaction-suite/krr.json")
HTML_INTERACTION_OUTPUT := env_var_or_default("HTML_INTERACTION_OUTPUT", REPO_ROOT + "/tmp/html-interaction-suite/chrome")
VERSION := env_var_or_default("VERSION", `awk -F '"' '/^version = / { print $2; exit }' Cargo.toml`)
VERSION_BARE := replace(VERSION, "v", "")
TAG := "v" + VERSION_BARE
RELEASE_REPO := env_var_or_default("RELEASE_REPO", "HiroyukiFuruno/katana-render-runtime")
COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "100")
COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default("COVERAGE_MAX_UNCOVERED_LINES", "0")
MERMAID_JS_VERSION := "12.3.0-krr.pr6823.1"
MERMAID_ZENUML_JS_VERSION := "1.0.1"
DRAWIO_JS_VERSION := "32.8.0"
MATHJAX_JS_VERSION := "4.1.3"
HTML_PERFORMANCE_SCIPY_VERSION := "1.18.1"
HTML_PERFORMANCE_NUMPY_VERSION := "2.5.4"
HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION
HTML_PERFORMANCE_REPLAY_PATH := env_var_or_default("KRR_HTML_PERFORMANCE_REPLAY_ENVIRONMENT_PATH", "")
HTML_PERFORMANCE_REPLAY_SHA256 := env_var_or_default("KRR_HTML_PERFORMANCE_REPLAY_ENVIRONMENT_SHA256", "")
HTML_PERFORMANCE_REPLAY_ARGS := if HTML_PERFORMANCE_REPLAY_PATH + HTML_PERFORMANCE_REPLAY_SHA256 == "" { "" } else { "--replay-launch-environment " + quote(HTML_PERFORMANCE_REPLAY_PATH) + " --replay-launch-environment-sha256 " + quote(HTML_PERFORMANCE_REPLAY_SHA256) + " " }
HTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"
HTML_PERFORMANCE_PYTHON_REQUIREMENTS := REPO_ROOT + "/scripts/release/html-performance-requirements.lock"
ZENUML_CORE_JS_VERSION := "4.15.2"
PLANTUML_JAR_VERSION := "1.2026.10"
PLANTUML_JAR_CHECKSUM := "fb9e2711a860400317106bcbeb37f57595e7d1803af3b9d7892241fa3d2bddb8"
MERMAID_JS := env_var_or_default("MERMAID_JS", "crates/katana-render-runtime/vendor/mermaid/" + MERMAID_JS_VERSION + "/mermaid.min.js")
MERMAID_ZENUML_JS := env_var_or_default("MERMAID_ZENUML_JS", "crates/katana-render-runtime/vendor/mermaid-zenuml/" + MERMAID_ZENUML_JS_VERSION + "/mermaid-zenuml.min.js")
DRAWIO_JS := env_var_or_default("DRAWIO_JS", "crates/katana-render-runtime/vendor/drawio/" + DRAWIO_JS_VERSION + "/drawio.min.js")
MATHJAX_JS := env_var_or_default("MATHJAX_JS", "crates/katana-render-runtime/vendor/mathjax/" + MATHJAX_JS_VERSION + "/tex-svg.js")
PLANTUML_MAVEN_ROOT := "https://repo.maven.apache.org/maven2/net/sourceforge/plantuml/plantuml-lgpl"
PLANTUML_MAVEN_FALLBACK_ROOT := "https://maven-central.storage-download.googleapis.com/maven2/net/sourceforge/plantuml/plantuml-lgpl"
PLANTUML_CACHE_DIR := env_var_or_default("KRR_PLANTUML_CACHE_DIR", `bash scripts/plantuml/cache-dir.sh`)
PLANTUML_CACHE_JAR := PLANTUML_CACHE_DIR + "/" + PLANTUML_JAR_VERSION + "/plantuml.jar"
DRAWIO_RESOURCE_DIR := "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources"
DRAWIO_RESOURCE_MANIFEST := DRAWIO_RESOURCE_DIR + "/drawio-resource-manifest.json"
OWNED_SVG_TEST_ROOTS := "crates/katana-render-runtime/src/svg_engine_*_model_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_box_blur_axis_regression_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_component_transfer_identity_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_converter_id_collision_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_filter_internal_boundary_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_writer_dispatch_boundary_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_image_sampling_failure_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_parser_image_slice_bounds_tests.rs" + \
    " crates/katana-render-runtime/src/svg_engine_svgtree_text_edge_tests.rs"

default: help

# Show available tasks
help:
    @just --list --unsorted

# Root unit tests and line coverage share one fresh instrumented test run.
native-coverage-cache-key producer:
    just plantuml-install >&2
    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-key --producer {{quote(producer)}} --moon-fingerprint

root-test-and-coverage: plantuml-install
    CARGO={{quote(CARGO)}} CARGO_BUILD_JOBS={{quote(JOBS)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_nextest_root_coverage.py --repo "{{REPO_ROOT}}"

# Run coverage as a required full-check gate
coverage:
    just performance-harness-coverage
    just root-test-and-coverage
    just coverage-result-check

# WHY: cacheから復元された結果も毎回検証し、不正な結果は実検査で置き換える。
coverage-result-check:
    python3 scripts/release/native_coverage_local_aggregate.py --repo "{{REPO_ROOT}}"

# profileは分離し、全出力は同じroot targetの固定aggregate容量へ含める。
performance-harness-coverage:
    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/hooks/run_locked_command.py --performance-coverage

[private]
performance-harness-coverage-run:
    mkdir -p "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage"
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-begin --producer performance
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-baseline" python3 scripts/build/cargo_capacity_guard.py --coverage-domain performance-baseline -- {{CARGO}} llvm-cov clean --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --locked
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-baseline" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain performance-baseline -- {{CARGO}} llvm-cov --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --all-targets --no-default-features --features baseline --locked --profile krr-coverage --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/baseline.json"{{TEST_THREAD_ARGS}}
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-candidate" python3 scripts/build/cargo_capacity_guard.py --coverage-domain performance-candidate -- {{CARGO}} llvm-cov clean --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --locked
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-candidate" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain performance-candidate -- {{CARGO}} llvm-cov --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --all-targets --no-default-features --features candidate --locked --profile krr-coverage --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/candidate.json"{{TEST_THREAD_ARGS}}
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collect-finish --producer performance --producer-exit 0
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer performance

rust-facts-host-prebuild:
    bun scripts/runtime-bundles/runtime-rust-facts-host.ts prepare {{quote(REPO_ROOT)}} {{quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json")}}

rust-facts-host-build root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO_BUILD}} build --locked -p kdr-linter --bin mathjax_consumer_facts

rust-facts-host-metadata root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO}} metadata --locked --format-version 1

# 必要時の要求適合レビューを明示実行し、DraftのPRレビューとの重複を避ける。
local-review:
    @export COVERAGE_MIN_LINES={{quote(COVERAGE_MIN_LINES)}} COVERAGE_MAX_UNCOVERED_LINES={{quote(COVERAGE_MAX_UNCOVERED_LINES)}} \
      TEST_THREADS={{quote(TEST_THREADS)}} RUSTFLAGS={{quote(RUSTFLAGS)}} CARGO={{quote(CARGO)}} JOBS={{quote(JOBS)}} CHECK_JOBS={{quote(CHECK_JOBS)}}; \
      python3 scripts/hooks/local_review.py

# Draft前後の品質確認は維持し、初回AIレビューはDraftのPR上で実行する。
draft-review: check

# Run independent local quality-gate lanes concurrently. Cargo and PlantUML
# work stay in one lane because they share build/cache outputs.
# 指摘修正ごとの重複を避け、AIレビューは専用targetから明示実行する。
check:
    @python3 scripts/hooks/release_self_review_gate.py
    @export COVERAGE_MIN_LINES={{quote(COVERAGE_MIN_LINES)}} COVERAGE_MAX_UNCOVERED_LINES={{quote(COVERAGE_MAX_UNCOVERED_LINES)}} \
      TEST_THREADS={{quote(TEST_THREADS)}} RUSTFLAGS={{quote(RUSTFLAGS)}} CARGO={{quote(CARGO)}} JOBS={{quote(JOBS)}} CHECK_JOBS={{quote(CHECK_JOBS)}}; \
      python3 scripts/hooks/run_parallel_checks.py --jobs "$CHECK_JOBS"
    @echo "checks passed"

# Build the local krr CLI once before parallel fixture compares
# WHY: RTKのシェルが作る直前の作業ディレクトリは、固定したCargo入力に含めない。
krr-build:
    unset OLDPWD; {{CARGO_BUILD}} build -p katana-render-runtime-cli

# Force-update all Rust and JavaScript dependencies plus pinned runtime assets, then run required checks
depends-update-all:
    python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just depends-update-mutations
    just check
    just mermaid-reference-all
    just mermaid-compare-full
    just mermaid-compare-ci
    just drawio-reference-all
    just drawio-compare-full
    just drawio-compare-ci

[private]
depends-update-mutations:
    # macOS の Skia 0.157 は計測でメモリ退行が確認されたため、次版の評価まで 0.156 を維持する。
    {{CARGO}} upgrade -i allow --pinned allow --exclude skrifa --exclude harfrust --exclude skia-safe --exclude katana-ast-lint --exclude image-webp
    python3 scripts/release/update_html5ever_pair.py --cargo "{{CARGO}}"
    {{CARGO}} update
    python3 scripts/release/update_html_performance_harness_lock.py --cargo "{{CARGO}}"
    bun update --latest '!@moonrepo/*'
    bunx --no-install biome migrate --write
    bun run scripts/runtime-assets/depends-update-all.ts
    bun run scripts/drawio/resource-update.ts --resources "{{DRAWIO_RESOURCE_DIR}}" --manifest "{{DRAWIO_RESOURCE_MANIFEST}}"
    bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --write
    just fmt
    just runtime-bundle-build

# 既存guardの物理identity検証結果を、そのまま保護ref環境値へ使う。
protected-capacity-admission protected_registry:
    python3 scripts/mermaid/native_cli_build_bindings.py --repo {{quote(REPO_ROOT)}} --protected-registry {{quote(protected_registry)}}

# Generate observed formal strict vendor-original references without rewriting fixture markdown
mermaid-reference-strict fixtures output=('tmp/krr-mermaid-strict-official/' + file_name(fixtures)):
    python3 scripts/mermaid/produce_raster_process_evidence.py --config {{quote(MERMAID_RASTER_SESSION_CONFIG)}} --config-sha256 {{quote(MERMAID_RASTER_SESSION_CONFIG_SHA)}} --role official --bun "$(command -v bun)" --fixtures {{quote(fixtures)}} --input {{quote(fixtures)}} --output {{quote(output)}} --fixture-glob '*.md' --mermaid-js {{quote(MERMAID_JS)}} --mermaid-zenuml-js {{quote(MERMAID_ZENUML_JS)}}

import 'scripts/just/rust-quality.just'
import 'scripts/just/runtime-bundles.just'
import 'scripts/just/runtime-audit.just'
import 'scripts/just/html-fidelity.just'
import 'scripts/just/automation.just'
import 'scripts/just/release.just'
import 'scripts/just/html-performance.just'
import 'scripts/just/plantuml.just'
import 'scripts/just/mermaid.just'
import 'scripts/just/drawio.just'
