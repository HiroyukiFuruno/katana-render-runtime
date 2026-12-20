# Verify VERSION follows the remote release line
release-target-check:
    bash scripts/release/verify-version.sh "{{VERSION}}"
    python3 scripts/release/verify_dependency_freshness.py
    python3 scripts/release/verify-release-target.py --target-version "{{VERSION}}" --repo "{{RELEASE_REPO}}"
    bash scripts/release/assert-tag-safe.sh "{{TAG}}" origin
    bash scripts/release/assert-crates-not-published.sh "{{VERSION}}"

# Show or explicitly synchronize the checked-in immutable release-content manifest.
# The normal release target check continues to reject a mismatch until this source
# change is reviewed and committed.
release-target-manifest:
    python3 scripts/release/verify-release-target.py --target-version "{{VERSION}}" --head-ref HEAD --print-release-manifest

release-target-manifest-update:
    python3 scripts/release/verify-release-target.py --target-version "{{VERSION}}" --head-ref HEAD --update-release-manifest

# 未公開のworkspace依存を含め、Cargoの検証を通した配布packageを揃える。
release-verify: release-target-check html-performance-publication-check
    bash scripts/release/verify-version.sh "{{VERSION}}"
    bash scripts/release/verify-internal-dependencies.sh "{{VERSION}}"
    {{CARGO}} package -p katana-render-runtime-assets -p katana-render-runtime -p katana-render-runtime-cli --locked --allow-dirty
    python3 scripts/release/test_packaged_runtime.py --version "{{VERSION_BARE}}" --cargo {{quote(CARGO)}} {{if TEST_THREADS == "" { "" } else { "--test-threads " + TEST_THREADS }}}
    @asset_files="$({{CARGO}} package -p katana-render-runtime-assets --locked --allow-dirty --list)"; \
    if ! printf '%s\n' "$asset_files" | grep -qx "assets/drawio.min.js.br"; then \
      echo "missing compressed Draw.io asset from assets crate package" >&2; exit 1; \
    fi; \
    if ! printf '%s\n' "$asset_files" | grep -qx "assets/licenses/drawio/LICENSE"; then \
      echo "missing Draw.io license from assets crate package" >&2; exit 1; \
    fi
    @runtime_files="$({{CARGO}} package -p katana-render-runtime --locked --allow-dirty --list)"; \
    for file in "vendor/drawio/{{DRAWIO_JS_VERSION}}/drawio.min.js.sha256" "vendor/drawio/{{DRAWIO_JS_VERSION}}/LICENSE"; do \
      if ! printf '%s\n' "$runtime_files" | grep -qx "$file"; then echo "missing runtime source/checksum package file: $file" >&2; exit 1; fi; \
    done; \
    if printf '%s\n' "$runtime_files" | grep -Eq '^vendor/drawio/{{DRAWIO_JS_VERSION}}/drawio\.min\.js(\.br)?$'; then \
      echo "Draw.io source and compressed asset must not be duplicated in the runtime crate" >&2; exit 1; \
    fi
    bash scripts/release/verify-crate-size.sh katana-render-runtime "{{VERSION}}"
    bash scripts/release/verify-crate-size.sh katana-render-runtime-assets "{{VERSION}}"
    bash scripts/release/verify-crate-size.sh katana-render-runtime-cli "{{VERSION}}"

# Verify completed OpenSpec changes are archived before release PRs
release-openspec-archive:
    bash scripts/release/check-openspec-release-archive.sh --self-test
    bash scripts/release/check-openspec-release-archive.sh "{{VERSION}}"

# Run the complete quality gate before release-specific verification.
release-quality: check html-performance-publication-check

# Verify the concrete release version and packaged artifact.
release-specific: release-openspec-archive release-verify

# Verify release branch readiness before merging
release-check: release-quality release-specific

# Verify release-only checks after PR CI quality evidence has been verified
release-preflight-check: release-openspec-archive release-verify

# Install Playwright Chromium for official Mermaid / Draw.io reference rendering
browser-install:
    @if [[ "$(uname -s)" == "Linux" ]]; then bunx playwright install --with-deps chromium; else bunx playwright install chromium; fi
