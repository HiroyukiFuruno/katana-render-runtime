[private]
runtime-package-asset-check:
    bun run scripts/runtime-assets/svg-engine-provenance.ts "{{REPO_ROOT}}"
    bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --check
    python3 -B scripts/release/module_packages.py assets

# Verify repository hook and release cleanup contracts
automation-contract-test:
    bun run moon exec krr:automation-contract-test

automation-hooks-test:
    python3 -m unittest discover -s scripts/hooks -p '*_test.py' --failfast

automation-performance-bootstrap-test:
    {{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap test --reuse-release-tests

automation-quality-test:
    python3 -m unittest discover -s scripts/quality -p '*_test.py' --failfast

automation-mermaid-test:
    uv run --no-project --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} python3 -m unittest discover -s scripts/mermaid -p '*_test.py' --failfast

automation-validation-timing-test:
    python3 -m unittest discover -s scripts/validation-timing -p test_measure.py --failfast

# Cargo operations share target/ and the PlantUML cache, so keep them ordered.
check-rust:
    just fmt-check
    just ast-lint
    just lint
    just unit-test
    just dependency-leak
    just runtime-asset-check
    just runtime-package-asset-check
    just runtime-bundle-package-check
    just html-runtime-package-check
    just plantuml-runtime-package-check

# 実解析の準備も標準Moon経路に通し、検査中の暗黙ビルドを防ぐ。
check-assets:
    just runtime-bundle-check
    just runtime-asset-script-test
    just biome
    just typecheck

# Python contract suites use isolated temporary repositories.
check-contracts:
    just automation-hooks-test
    just automation-performance-bootstrap-test
    just automation-quality-test
    just automation-mermaid-test
    just automation-validation-timing-test
    just build-capacity-check

# 容量超過・使用中lock・実Cargo targetの安全条件を独立projectで検証する。
build-capacity-check:
    {{RTK_PROXY_CMD}}python3 -m unittest discover -s scripts/build -p 'cargo_capacity_guard*test.py' -v

# Sweep old build artifacts locally (older than 7 days)
sweep:
    python3 scripts/hooks/run_locked_command.py --protect-root-producer -- {{CARGO}} sweep --time 7

# Remove build artifacts
clean:
    python3 scripts/hooks/run_locked_command.py --protect-root-producer -- {{CARGO}} clean
