# Render krr Mermaid SVG fixtures
mermaid-render fixtures output='tmp/krr-mermaid-rendered' fixture_glob='*.md':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @for file in "{{fixtures}}"/{{fixture_glob}}; do \
      slug=$(basename "$file" .md); \
      {{CARGO}} run -p katana-render-runtime-cli -- mermaid render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# Render krr Mermaid SVG fixtures with the prebuilt krr binary
mermaid-render-prebuilt fixtures output='tmp/krr-mermaid-rendered' fixture_glob='*.md':
    @rm -rf "{{output}}"
    @mkdir -p "{{output}}"
    @for file in "{{fixtures}}"/{{fixture_glob}}; do \
      slug=$(basename "$file" .md); \
      "{{KRR_BIN}}" mermaid render --input "$file" --output "{{output}}/$slug.svg"; \
    done

# 独立承認した入力と保護対象を使い、管理された実ビルド証跡を取得する。
native-cli-build-receipt expected_source expected_source_sha256 protected_registry protected_registry_sha256 cargo_bin rustc_bin runtime=MERMAID_JS:
    python3 scripts/mermaid/produce_native_cli_build_receipt.py --root {{quote(REPO_ROOT)}} --expected-source {{quote(expected_source)}} --expected-source-sha256 {{quote(expected_source_sha256)}} --protected-registry {{quote(protected_registry)}} --protected-registry-sha256 {{quote(protected_registry_sha256)}} --cargo {{quote(cargo_bin)}} --rustc {{quote(rustc_bin)}} --runtime {{quote(runtime)}}

# WHY: caller が監査済み producer の receipt を供給するまで正式比較を開始しない。
[private]
mermaid-build-receipt-required:
    @receipt={{quote(KRR_BUILD_RECEIPT)}}; host_os=$(uname -s); \
    case "$host_os" in \
      MINGW*|MSYS*|CYGWIN*) \
        case "$receipt" in [A-Za-z]:/*|[A-Za-z]:\\*|\\*|/*) ;; \
          *) printf '%s\n' "KRR_BUILD_RECEIPT must be an absolute caller-supplied receipt path" >&2; exit 1 ;; \
        esac ;; \
      *) \
        case "$receipt" in /*) ;; \
          *) printf '%s\n' "KRR_BUILD_RECEIPT must be an absolute caller-supplied receipt path" >&2; exit 1 ;; \
        esac ;; \
    esac; \
    test -f "$receipt" && test -s "$receipt" && ! test -L "$receipt" || { printf '%s\n' "KRR_BUILD_RECEIPT must name an existing regular nonempty receipt" >&2; exit 1; }

# Render Mermaid fixtures through the native renderer while retaining exact source and binary bindings
mermaid-render-strict fixtures output='tmp/krr-mermaid-rendered' fixture_glob='*.md': mermaid-build-receipt-required
    bun run scripts/mermaid/native-render-provenance.ts --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --output-dir "{{output}}" --binary "{{KRR_BIN}}" --runtime "{{MERMAID_JS}}" --build-receipt "{{KRR_BUILD_RECEIPT}}"

# Update official Mermaid reference SVG / PNG
mermaid-reference fixtures output='tmp/krr-mermaid-official':
    bun run scripts/mermaid/diagram-update.ts --fixtures "{{fixtures}}" --output "{{output}}" --markdown-output "{{fixtures}}/official-dark" --theme dark --reference-mode legacyNormalized --reference-scope diagnostic --mermaid-js "{{MERMAID_JS}}" --mermaid-zenuml-js "{{MERMAID_ZENUML_JS}}" --skip-errors

# Update all committed Mermaid reference SVG / PNG fixtures
mermaid-reference-all:
    @set -euo pipefail; \
    mkdir -p "{{RUNTIME_UPDATE_LOG_DIR}}"; \
    printf '%s\n' \
      "tests/fixtures/mermaid/en" \
      "tests/fixtures/mermaid/ja" \
      "tests/fixtures/mermaid/representative" \
      | xargs -P "{{FIXTURE_JOBS}}" -I {} bash -c 'slug=${1#tests/fixtures/mermaid/}; log="{{RUNTIME_UPDATE_LOG_DIR}}/mermaid-reference-${slug//\//-}.log"; if just mermaid-reference-strict "$1" "tmp/krr-mermaid-strict-official/$slug" >"$log" 2>&1; then echo "strict mermaid reference passed: $slug (log: $log)"; else echo "strict mermaid reference failed: $slug (log: $log)" >&2; tail -n 80 "$log" >&2; exit 1; fi' _ {}

# Compare committed official Mermaid reference with krr rendering through ImageMagick score
mermaid-compare fixtures min_score='99' output='tmp/krr-mermaid' fixture_glob='*.md' official=('tmp/krr-mermaid-strict-official/' + file_name(fixtures)): mermaid-build-receipt-required
    just mermaid-render-strict "{{fixtures}}" "{{output}}/rendered" "{{fixture_glob}}"
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/rendered" --output "{{output}}/rendered-browser" --theme dark --reference-mode strictVendorOriginal --reference-scope formal --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --raster-session-config {{quote(MERMAID_RASTER_SESSION_CONFIG)}} --raster-session-config-sha {{quote(MERMAID_RASTER_SESSION_CONFIG_SHA)}}
    bun run scripts/mermaid/reference-compare.ts --official "{{official}}" --katana "{{output}}/rendered-browser" --katana-svg-dir "{{output}}/rendered" --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --output "{{output}}/comparison" --theme dark --min-score "{{min_score}}" --reference-mode strictVendorOriginal --reference-scope formal --raster-binding-config {{quote(MERMAID_RASTER_BINDING_CONFIG)}} --raster-binding-config-sha {{quote(MERMAID_RASTER_BINDING_CONFIG_SHA)}}

# Compare Mermaid fixtures using the prebuilt krr binary
mermaid-compare-prebuilt fixtures min_score='99' output='tmp/krr-mermaid' fixture_glob='*.md' official=('tmp/krr-mermaid-strict-official/' + file_name(fixtures)): mermaid-build-receipt-required
    just mermaid-render-strict "{{fixtures}}" "{{output}}/rendered" "{{fixture_glob}}"
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/rendered" --output "{{output}}/rendered-browser" --theme dark --reference-mode strictVendorOriginal --reference-scope formal --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --raster-session-config {{quote(MERMAID_RASTER_SESSION_CONFIG)}} --raster-session-config-sha {{quote(MERMAID_RASTER_SESSION_CONFIG_SHA)}}
    bun run scripts/mermaid/reference-compare.ts --official "{{official}}" --katana "{{output}}/rendered-browser" --katana-svg-dir "{{output}}/rendered" --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --output "{{output}}/comparison" --theme dark --min-score "{{min_score}}" --reference-mode strictVendorOriginal --reference-scope formal --raster-binding-config {{quote(MERMAID_RASTER_BINDING_CONFIG)}} --raster-binding-config-sha {{quote(MERMAID_RASTER_BINDING_CONFIG_SHA)}}

# WHY: 実 capture と外部 bindings の固定を score より先に完了できる入口を分ける。
mermaid-capture-prebuilt fixtures output='tmp/krr-mermaid' fixture_glob='*.md': mermaid-build-receipt-required
    just mermaid-render-strict "{{fixtures}}" "{{output}}/rendered" "{{fixture_glob}}"
    bun run scripts/mermaid/rasterize-svg-dir.ts --input "{{output}}/rendered" --output "{{output}}/rendered-browser" --theme dark --reference-mode strictVendorOriginal --reference-scope formal --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --raster-session-config {{quote(MERMAID_RASTER_SESSION_CONFIG)}} --raster-session-config-sha {{quote(MERMAID_RASTER_SESSION_CONFIG_SHA)}}

# WHY: 完了した二 producer の外部 pins を検査し、再 capture せず各99で比較する。
mermaid-score-strict fixtures output='tmp/krr-mermaid' fixture_glob='*.md' official=('tmp/krr-mermaid-strict-official/' + file_name(fixtures)): mermaid-build-receipt-required
    bun run scripts/mermaid/reference-compare.ts --official "{{official}}" --katana "{{output}}/rendered-browser" --katana-svg-dir "{{output}}/rendered" --fixtures-dir "{{fixtures}}" --fixture-glob "{{fixture_glob}}" --output "{{output}}/comparison" --theme dark --min-score "99" --reference-mode strictVendorOriginal --reference-scope formal --raster-binding-config {{quote(MERMAID_RASTER_BINDING_CONFIG)}} --raster-binding-config-sha {{quote(MERMAID_RASTER_BINDING_CONFIG_SHA)}}

# Compare representative Mermaid patterns for CI/CD
mermaid-compare-ci min_score='99': mermaid-build-receipt-required
    just mermaid-compare-prebuilt tests/fixtures/mermaid/representative "{{min_score}}" tmp/krr-mermaid-ci

# Run the managed current-source EN/JA full comparison and aggregate exact 117 score evidence.
mermaid-compare-full-managed request request_sha256:
    python3 scripts/hooks/run_locked_command.py --protect-root-producer -- bun run scripts/mermaid/managed-full-compare.ts --request "{{request}}" --request-sha256 "{{request_sha256}}"

# Compare full Mermaid fixture sets for local release validation
mermaid-compare-full min_score='99' output='tmp/krr-mermaid-full' official='tmp/krr-mermaid-strict-official': mermaid-build-receipt-required
    @set -euo pipefail; \
    compare_output={{quote(output)}}; \
    official_root={{quote(official)}}; \
    session_config_en={{quote(MERMAID_RASTER_SESSION_CONFIG_EN)}}; \
    session_sha_en={{quote(MERMAID_RASTER_SESSION_CONFIG_SHA_EN)}}; \
    binding_config_en={{quote(MERMAID_RASTER_BINDING_CONFIG_EN)}}; \
    binding_sha_en={{quote(MERMAID_RASTER_BINDING_CONFIG_SHA_EN)}}; \
    session_config_ja={{quote(MERMAID_RASTER_SESSION_CONFIG_JA)}}; \
    session_sha_ja={{quote(MERMAID_RASTER_SESSION_CONFIG_SHA_JA)}}; \
    binding_config_ja={{quote(MERMAID_RASTER_BINDING_CONFIG_JA)}}; \
    binding_sha_ja={{quote(MERMAID_RASTER_BINDING_CONFIG_SHA_JA)}}; \
    test -n "$session_config_en" && test -n "$session_sha_en" && test -n "$binding_config_en" && test -n "$binding_sha_en" || { printf '%s\n' "EN strict raster session and binding config/SHA are required" >&2; exit 1; }; \
    test -n "$session_config_ja" && test -n "$session_sha_ja" && test -n "$binding_config_ja" && test -n "$binding_sha_ja" || { printf '%s\n' "JA strict raster session and binding config/SHA are required" >&2; exit 1; }; \
    [[ "$session_sha_en" =~ ^[a-f0-9]{64}$ && "$binding_sha_en" =~ ^[a-f0-9]{64}$ && "$session_sha_ja" =~ ^[a-f0-9]{64}$ && "$binding_sha_ja" =~ ^[a-f0-9]{64}$ ]] || { printf '%s\n' "Per-language strict raster config SHA must be lowercase SHA-256" >&2; exit 1; }; \
    mkdir -p "{{RUNTIME_UPDATE_LOG_DIR}}"; \
    printf '%s\n' \
      "tests/fixtures/mermaid/en" \
      "tests/fixtures/mermaid/ja" \
      | xargs -P "{{FIXTURE_JOBS}}" -I {} bash -c 'set -euo pipefail; slug=${1#tests/fixtures/mermaid/}; case "$slug" in en) session_config="$3"; session_sha="$4"; binding_config="$5"; binding_sha="$6";; ja) session_config="$7"; session_sha="$8"; binding_config="$9"; binding_sha="${10}";; *) printf "%s\n" "Unsupported Mermaid full-compare domain: $slug" >&2; exit 1;; esac; unset MERMAID_RASTER_SESSION_CONFIG_EN MERMAID_RASTER_SESSION_CONFIG_SHA_EN MERMAID_RASTER_BINDING_CONFIG_EN MERMAID_RASTER_BINDING_CONFIG_SHA_EN MERMAID_RASTER_SESSION_CONFIG_JA MERMAID_RASTER_SESSION_CONFIG_SHA_JA MERMAID_RASTER_BINDING_CONFIG_JA MERMAID_RASTER_BINDING_CONFIG_SHA_JA; log="{{RUNTIME_UPDATE_LOG_DIR}}/mermaid-compare-${slug//\//-}.log"; if MERMAID_RASTER_SESSION_CONFIG="$session_config" MERMAID_RASTER_SESSION_CONFIG_SHA="$session_sha" MERMAID_RASTER_BINDING_CONFIG="$binding_config" MERMAID_RASTER_BINDING_CONFIG_SHA="$binding_sha" just mermaid-compare-prebuilt "$1" "$2" "${11}/$slug" "*.md" "${12}/$slug" >"$log" 2>&1; then echo "mermaid compare passed: $slug (log: $log)"; else echo "mermaid compare failed: $slug (log: $log)" >&2; tail -n 80 "$log" >&2; exit 1; fi' _ {} "{{min_score}}" "$session_config_en" "$session_sha_en" "$binding_config_en" "$binding_sha_en" "$session_config_ja" "$session_sha_ja" "$binding_config_ja" "$binding_sha_ja" "$compare_output" "$official_root"

# Render Mermaid fixtures for a timing smoke check
mermaid-bench fixtures:
    @start=$(date +%s); just mermaid-render "{{fixtures}}" tmp/krr-mermaid-bench; end=$(date +%s); elapsed=$((end - start)); echo "mermaid fixtures rendered in ${elapsed}s"
