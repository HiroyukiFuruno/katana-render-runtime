# Apply Rust formatting
fmt:
    {{CARGO}} fmt --all
    {{CARGO}} fmt --manifest-path scripts/html/performance-harness/Cargo.toml --all
    rustfmt --edition 2024 {{OWNED_SVG_TEST_ROOTS}}

# Check Rust formatting
fmt-check:
    {{CARGO}} fmt --all -- --check
    rustfmt --edition 2024 --check {{OWNED_SVG_TEST_ROOTS}}
    just performance-harness-fmt-check

# 配布と同じ最適化ビルドで初期描画は3秒未満、closeとプロセス全体は60秒上限で検証する。
html-first-frame-check input expected_sha256 report="tmp/html-first-frame.json":
    python3 {{quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py")}} --retain-build-profile release -- {{CARGO}} build --release --locked -p katana-render-runtime --example html_initial_frame_probe
    python3 scripts/release/verify_html_first_frame.py --input "{{input}}" --expected-sha256 "{{expected_sha256}}" --binary "{{env_var_or_default('CARGO_TARGET_DIR', 'target')}}/release/examples/html_initial_frame_probe" --report "{{report}}"

# Run strict Clippy checks
# WHY: root Clippyの前後で容量を確認し、後続の計測検査前にCOVを保持して再整理する。
lint:
    @set -euo pipefail; \
      retained_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \
      retained_profile_arg=""; \
      retained_args=(); \
      if [[ -d "$retained_profile" && ! -L "$retained_profile" ]]; then \
        retained_args=(--retain-profile "$retained_profile"); \
        retained_profile_arg="$retained_profile"; \
      fi; \
      just capacity-admission; \
      RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py ${retained_args[@]+"${retained_args[@]}"} --check-domain root -- {{CARGO}} clippy -j {{JOBS}} --workspace --all-targets --all-features -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity; \
      just capacity-admission; \
      just performance-harness-lint "$retained_profile_arg"

# Run Rust syntax based structural checks
ast-lint:
    {{CARGO}} test -j {{JOBS}} -p kdr-linter ast_linter -- --nocapture

# WHY: 生の実行観測には環境の認証情報があるため、固定projectionだけを表示する。
native-cli-observation-summary observation:
    python3 scripts/release/native_cli_observation_view.py {{quote(observation)}}

# Check that katana-render-runtime does not depend on KatanA UI crates
dependency-leak:
    @dependencies="$({{CARGO}} tree --workspace -e normal)"; \
    pattern='(^|[[:space:]])(egui|katana-core|katana-ui|katana-platform|katana-native)([[:space:]]|$)'; \
    if printf '%s\n' "$dependencies" | grep -E "$pattern"; then \
      echo "KatanA UI dependency leaked into katana-render-runtime." >&2; \
      exit 1; \
    fi

# Run workspace tests
unit-test: plantuml-install
    CARGO_BUILD_JOBS={{quote(JOBS)}} {{CARGO}} nextest run --workspace --all-targets --all-features --locked --no-fail-fast --retries 0 --user-config-file "{{REPO_ROOT}}/scripts/release/nextest-local-user.toml"{{NEXTEST_THREAD_ARGS}}

native-coverage-cache-diagnose producer:
    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-diagnose --producer {{quote(producer)}}

# WHY: 正式coverageの合格とは分け、既存runner候補の全件実行コストを測る。
native-nextest-diagnostic filter="": plantuml-install runtime-bundle-check
    @set -euo pipefail; \
      diagnostic_run_id="$(bun -e 'process.stdout.write(crypto.randomUUID())')"; \
      retain_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \
      retain_args=(); \
      if [[ -d "$retain_profile" && ! -L "$retain_profile" ]]; then retain_args=(--retain-profile "$retain_profile"); fi; \
      CARGO_BUILD_JOBS={{quote(JOBS)}} NEXTEST_STATE_DIR="{{REPO_ROOT}}/target/nextest-diagnostic-state" LLVM_PROFILE_FILE_NAME="krr-nextest-diagnostic-${diagnostic_run_id}-%4m.profraw" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-target" python3 scripts/build/cargo_capacity_guard.py --coverage-diagnostic-domain root ${retain_args[@]+"${retain_args[@]}"} -- {{CARGO}} llvm-cov nextest --workspace --all-targets --all-features --locked --cargo-profile krr-coverage --no-report --no-fail-fast --retries 0 --user-config-file "{{REPO_ROOT}}/scripts/release/nextest-local-user.toml"{{NEXTEST_THREAD_ARGS}}{{if filter == "" { "" } else { " -E " + quote(filter) }}}

# WHY: 未計測行の診断用詳細JSONを正式なroot.jsonと分離し、閾値判定には使わない。
native-root-coverage-detail:
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-target" python3 scripts/build/cargo_capacity_guard.py --coverage-diagnostic-domain root -- {{CARGO}} llvm-cov report --workspace --profile krr-coverage --locked --json --show-missing-lines --output-path "{{REPO_ROOT}}/tmp/quality/root-coverage-detail.json"

# 継続利用するPythonは固定版のLintと厳格型検査を両方通す。
python-lint:
    uvx --from ruff==0.16.10 ruff check --select F,E4,E7,E9,B,UP scripts

python-typecheck:
    MYPYPATH={{HTML_PERFORMANCE_TYPING_PATH}} {{HTML_PERFORMANCE_SCIPY_ENV}} uvx --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} --from mypy==2.4.0 mypy --strict scripts

# 未接続のテストを含む所有Rustソースを検出する。
test-source-reachability:
    python3 scripts/quality/cargo_shear_unlinked_source_gate.py --root "{{REPO_ROOT}}"

# 所有コードとテストの未承認重複を必須検査として検出する。
duplication-check:
    bun scripts/quality/duplication-check.ts

# harness lockと明示pinの同期を個別に早期確認する。
html-performance-lock-pin-check:
    python3 -m unittest discover -s scripts/release -p verify_html_performance_evidence_test.py -k test_current_harness_lock_matches_explicit_pin --failfast

# 検証コードの管理・解析範囲・標準導線の登録漏れを拒否する。
html-harness-contract-check:
    bun scripts/html/harness-contract-cli.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/html/writing-mode-evidence_test.ts

# 所有ソース全体の解析対象と標準テスト登録の欠落を検出する。
owned-validation-contract-check:
    bun scripts/quality/owned-validation-contract.ts
    uv run --no-project --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} python3 -m unittest discover -s scripts/mermaid -p native_cli_build_producer_test.py --failfast
    {{CARGO}} metadata --locked --all-features --format-version 1 --manifest-path "{{REPO_ROOT}}/Cargo.toml" > /dev/null
    {{CARGO}} metadata --locked --no-default-features --features baseline --format-version 1 --manifest-path "{{REPO_ROOT}}/scripts/html/performance-harness/Cargo.toml" > /dev/null
    {{CARGO}} metadata --locked --no-default-features --features candidate --format-version 1 --manifest-path "{{REPO_ROOT}}/scripts/html/performance-harness/Cargo.toml" > /dev/null

shell-lint:
    bash -n scripts/release/install-linux-runtime-prerequisites.sh
    shellcheck --external-sources --source-path=SCRIPTDIR --severity=info scripts/release/install-linux-runtime-prerequisites.sh
    bash -n scripts/runtime-assets/mermaid-12.2.0-krr.pr6823.1.build.sh
    bash -n scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh
    shellcheck --external-sources --source-path=SCRIPTDIR --severity=info scripts/runtime-assets/mermaid-12.2.0-krr.pr6823.1.build.sh

# 性能producerの限定受入でもMoonと同じ環境で復元結果を認証する。
performance-coverage-result-check:
    python3 scripts/release/native_coverage_local_aggregate.py --repo "{{REPO_ROOT}}" --producer performance

# 独立workspaceの両armを個別に検査し、排他featureを同時選択しない。
performance-harness-fmt-check:
    {{CARGO}} fmt --manifest-path scripts/html/performance-harness/Cargo.toml --all -- --check

performance-harness-lint retained_profile="":
    @set -euo pipefail; \
      retained_args=(); \
      if [[ -n {{quote(retained_profile)}} ]]; then retained_args=(--retain-profile {{quote(retained_profile)}}); fi; \
      RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py ${retained_args[@]+"${retained_args[@]}"} --check-domain performance-baseline -- {{CARGO}} clippy -j {{JOBS}} --manifest-path scripts/html/performance-harness/Cargo.toml --all-targets --no-default-features --features baseline --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity; \
      just capacity-admission; \
      RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py ${retained_args[@]+"${retained_args[@]}"} --check-domain performance-candidate -- {{CARGO}} clippy -j {{JOBS}} --manifest-path scripts/html/performance-harness/Cargo.toml --all-targets --no-default-features --features candidate --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity; \
      just capacity-admission
