# WHY: 関連leafだけの診断再実行であり、full quality gateの代替ではない。
runtime-unused-script-regression:
    bun run moon exec krr:runtime-unused-script-regression

runtime-unused-script-regression-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-fragment-loader_test.ts ./scripts/runtime-bundles/runtime-bundle-definitions_test.ts ./scripts/runtime-bundles/runtime-unused-check_test.ts ./scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts ./scripts/runtime-bundles/runtime-unused-mathjax_test.ts ./scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts

runtime-script-cas-diagnostic-run:
    python3 -m unittest discover -s scripts/quality -p runtime_script_moon_cas_test.py --failfast
    python3 scripts/quality/runtime_script_moon_cas_diagnostic.py --moon bun run moon

# WHY: receiptが無い場合は既存の各検査を再実行し、診断本体はMoonの外から起動する。
runtime-script-cas-diagnostic:
    python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just runtime-script-cas-diagnostic-owned-run

runtime-script-cas-diagnostic-owned-run:
    bun run moon run krr:runtime-unused-script-regression
    just runtime-script-cas-diagnostic-run

runtime-unused-script-producer-run producer="runtime-unused-script-regression":
    python3 scripts/release/runtime_script_cache_cli.py run --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}

runtime-unused-script-verify-run producer="runtime-unused-script-regression":
    python3 scripts/release/runtime_script_cache_cli.py ensure --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}

runtime-unused-script-cache-key producer="runtime-unused-script-regression":
    python3 scripts/release/runtime_script_cache_cli.py key --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}

runtime-unused-script-final-verify-run:
    python3 scripts/release/runtime_script_cache_cli.py ensure-all --repo {{ quote(REPO_ROOT) }}

runtime-unused-fragment-loader-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-fragment-loader_test.ts

runtime-unused-bundle-definitions-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-bundle-definitions_test.ts

runtime-unused-check-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-check_test.ts

runtime-unused-tool-fingerprint-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts

runtime-unused-mathjax-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-mathjax_test.ts

runtime-unused-native-width-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts

runtime-unused-rust-classic-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts

runtime-quality-owned-source-inventory-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/quality/owned-source-inventory_test.ts

runtime-quality-owned-validation-contract-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/quality/owned-validation-contract_test.ts

# WHY: ブラウザ起動の管理は既存fixtureへ任せ、テスト本体の5秒制限を維持する。
browser-contract-test:
    node node_modules/playwright/cli.js test --config scripts/html/playwright.config.ts

# macOSだけが提供するプロセス識別情報を、専用のブラウザー設定で観測する。
macos-browser-contract-test:
    {{MACOS_BROWSER_CONTRACT_RUN}}

# Verify the finite MathJax Rust consumer route with the pinned syn AST parser.
mathjax-consumer-facts root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} bun {{quote(root + "/scripts/runtime-bundles/pre-split-mathjax-facts.ts")}} run {{quote(root)}} mathjax {{quote(root)}} {{quote(root + "/tmp/quality/rust-facts-host/current/receipt.json")}}

# Verify the finite NativeWidth hash route with the pinned syn AST parser.
native-width-hash-facts root=REPO_ROOT source_root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} bun {{quote(root + "/scripts/runtime-bundles/runtime-rust-facts-host.ts")}} run {{quote(root)}} native-width {{quote(source_root)}} {{quote(root + "/tmp/quality/rust-facts-host/current/receipt.json")}}

# 同じconsumerの検査は準備済みhostの確認を共有し、両方の実Rust検査を維持する。
native-width-classic-facts root=REPO_ROOT source_root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} bun {{quote(root + "/scripts/runtime-bundles/runtime-rust-facts-host.ts")}} run {{quote(root)}} native-width-classic {{quote(source_root)}} {{quote(root + "/tmp/quality/rust-facts-host/current/receipt.json")}}

# Verify the finite Mermaid classic-script source route with the pinned syn AST parser.
mermaid-classic-script-facts root=REPO_ROOT source_root=REPO_ROOT:
    @CARGO_TARGET_DIR={{quote(root + "/target")}} bun {{quote(root + "/scripts/runtime-bundles/runtime-rust-facts-host.ts")}} run {{quote(root)}} classic {{quote(source_root)}} {{quote(root + "/tmp/quality/rust-facts-host/current/receipt.json")}}

# Admit the canonical Cargo target before the host prebuild without starting a child.
capacity-admission:
    @set -euo pipefail; \
      retained_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \
      retained_args=(); \
      if [[ -d "$retained_profile" && ! -L "$retained_profile" ]]; then \
        retained_args=(--retain-profile "$retained_profile"); \
      fi; \
      if [[ ! -e "{{REPO_ROOT}}/tmp/.cargo-capacity-guard-v2.json" ]]; then \
        python3 scripts/build/initialize_ci_capacity_state.py --root "{{REPO_ROOT}}" --repository-reference >&2; \
      fi; \
      python3 scripts/build/cargo_capacity_guard.py --root "{{REPO_ROOT}}" --target "{{REPO_ROOT}}/target" --state "{{REPO_ROOT}}/tmp/.cargo-capacity-guard-v2.json" --require-capacity --print-json ${retained_args[@]+"${retained_args[@]}"}

mathjax-owned-evidence:
    NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts
