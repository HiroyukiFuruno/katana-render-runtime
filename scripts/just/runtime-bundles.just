# Verify pinned runtime asset checksums
runtime-asset-check:
    cd crates/katana-render-runtime/vendor/mermaid/{{MERMAID_JS_VERSION}} && shasum -a 256 -c mermaid.min.js.sha256
    cd crates/katana-render-runtime/vendor/mermaid-zenuml/{{MERMAID_ZENUML_JS_VERSION}} && shasum -a 256 -c mermaid-zenuml.min.js.sha256
    cd crates/katana-render-runtime/vendor/drawio/{{DRAWIO_JS_VERSION}} && shasum -a 256 -c drawio.min.js.sha256
    cd crates/katana-render-runtime/vendor/mathjax/{{MATHJAX_JS_VERSION}} && shasum -a 256 -c tex-svg.js.sha256
    cd crates/katana-render-runtime/vendor/zenuml-core/{{ZENUML_CORE_JS_VERSION}} && shasum -a 256 -c zenuml.js.sha256
    @grep -qx "{{PLANTUML_JAR_CHECKSUM}}  plantuml.jar" crates/katana-render-runtime/vendor/plantuml/{{PLANTUML_JAR_VERSION}}/plantuml.jar.sha256
    @if [ -f "{{PLANTUML_CACHE_JAR}}" ]; then cd "$(dirname "{{PLANTUML_CACHE_JAR}}")" && shasum -a 256 -c "{{REPO_ROOT}}/crates/katana-render-runtime/vendor/plantuml/{{PLANTUML_JAR_VERSION}}/plantuml.jar.sha256"; fi
    cd crates/katana-render-runtime/src/markdown/diagram_runtime/generated && shasum -a 256 -c runtime-bundles.sha256

# Generate TypeScript-managed diagram runtime bundles
runtime-bundle-build:
    bun run runtime-bundle:build

# Verify generated diagram runtime bundles are synced with TypeScript source
runtime-bundle-check:
    bun run runtime-bundle:check
    bun scripts/runtime-bundles/parser-body-onload-generation.ts --check

# Run TypeScript formatter/linter gate
biome:
    bun run moon exec krr:biome

# 準備と検査を同じJust環境で行い、古いhostを受理しない。
[private]
biome-run:
    bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify {{quote(REPO_ROOT)}} {{quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json")}}
    bun scripts/runtime-bundles/runtime-unused-check.ts --gate

# Run strict TypeScript compiler checks
typecheck:
    bun run typecheck

# Verify generated runtime bundles are included in the library crate package
runtime-bundle-package-check:
    python3 -B scripts/release/module_packages.py bundles

# Verify the in-process HTML runtime source is included in the library crate package
html-runtime-package-check:
    python3 -B scripts/release/module_packages.py html

# Verify the PlantUML checksum manifest is included without packaging the JAR body
plantuml-runtime-package-check:
    python3 -B scripts/release/module_packages.py plantuml

# Run TypeScript tests for runtime asset helper scripts
runtime-asset-script-test:
    bun run moon exec krr:runtime-asset-script-test

runtime-asset-script-aggregate-run:
    just runtime-unused-script-verify-run runtime-quality-owned-source-inventory
    just runtime-unused-script-verify-run runtime-quality-owned-validation-contract
    bun scripts/runtime-bundles/runtime-unused-check.ts --gate

runtime-asset-script-preflight-run:
    python3 -B scripts/release/runtime_script_tool_fingerprint_inputs.py
    bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify {{ quote(REPO_ROOT) }} {{ quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json") }}
    NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify
    bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_frozen_build_test.ts

mathjax-import-pin-preflight:
    NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts preflight

runtime-classic-generation-evidence:
    bun scripts/runtime-bundles/bundle-runtime.ts --check --classic-generation-evidence

runtime-asset-script-other-run:
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-assets/svg-engine-provenance_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-assets/runtime-asset-common_test.ts ./scripts/runtime-assets/update_test.ts ./scripts/runtime-assets/update-drawio_test.ts ./scripts/runtime-assets/published-asset_test.ts ./scripts/runtime-assets/latest-check_test.ts ./scripts/runtime-assets/update_zenuml_test.ts ./scripts/runtime-assets/depends-update-all_test.ts ./scripts/runtime-assets/depends-update-recipes_test.ts ./scripts/runtime-assets/runtime-package-asset-compressor_test.ts ./scripts/runtime-assets/mermaid-patched-build-recipe_test.ts ./scripts/runtime-assets/patched-mermaid-build_test.ts ./scripts/mermaid/official_renderer_i18n_test.ts ./scripts/mermaid/diagram_update_markdown_assets_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-rust-facts-host_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-input_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-receipt_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-startup_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-artifact_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-execution_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-freshness_test.ts ./scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts
    python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon
    bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/reference_score_test.ts ./scripts/drawio/official-runtime-determinism_test.ts ./scripts/drawio/official-source-fonts_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/official-renderer_source_test.ts ./scripts/drawio/official-resource-resolver_test.ts ./scripts/drawio/resource_image_validation_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/svg_capture_test.ts ./scripts/drawio/full_compare_inventory_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/svg_capture_browser_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/reference-pairs_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/html/reference-capture_test.ts ./scripts/html/fidelity-suite_test.ts ./scripts/html/scroll-coverage_test.ts ./scripts/html/performance-history_test.ts ./scripts/html/toc-fidelity_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/html/interaction-suite_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/html/visual-state-fidelity_test.ts ./scripts/html/dynamic-fidelity_test.ts ./scripts/html/interim-feature-results_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/html/harness-contract_test.ts ./scripts/html/stage-score_test.ts ./scripts/html/stage-score-suite_test.ts ./scripts/html/catalog-font-equivalence_test.ts ./scripts/html/chromium-font-trace_test.ts ./scripts/html/catalog-capture-producer-context_test.ts ./scripts/html/anonymized-fixture_test.ts ./scripts/html/actual-svg-font-request_test.ts ./scripts/html/compare-toc-evidence_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./crates/katana-render-runtime/src/renderer/backends/html_runtime/dom_bootstrap_test.js ./scripts/mermaid/class_reference_gate_test.ts ./scripts/mermaid/class_reference_integrity_test.ts ./scripts/mermaid/diagram_update_fixtures_test.ts ./scripts/mermaid/diagram_update_markdown_reference_test.ts ./scripts/mermaid/dom_css_font_variables_contract_test.ts ./scripts/mermaid/dom_css_priority_contract_test.ts ./scripts/mermaid/dom_plain_text_measure_contract_test.ts ./scripts/mermaid/dom_svg_bbox_visibility_contract_test.ts ./scripts/mermaid/managed_full_compare_test.ts ./scripts/mermaid/mermaid_pair_manifest_test.ts ./scripts/mermaid/native-cli-process_test.ts ./scripts/mermaid/native-source-manifest_test.ts ./scripts/mermaid/native_render_provenance_test.ts ./scripts/mermaid/native_frame_build_proof_test.ts ./scripts/mermaid/native_frame_evidence_test.ts ./scripts/mermaid/native_frame_capture_context_test.ts ./scripts/mermaid/native-render-batch_test.ts ./scripts/mermaid/official_reference_mode_test.ts ./scripts/mermaid/official_raw_metrics_diagnostic_test.ts ./scripts/mermaid/official_renderer_provenance_test.ts ./scripts/mermaid/raster_comparison_binding_test.ts ./scripts/mermaid/raster_producer_observation_test.ts ./scripts/mermaid/raster_production_binding_test.ts ./scripts/mermaid/rasterize_svg_fonts_test.ts ./scripts/mermaid/rasterize_svg_input_test.ts ./scripts/mermaid/svg-marker-browser-capture_test.ts ./scripts/mermaid/svg-marker-browser-diagnostic_test.ts ./scripts/mermaid/svg-marker-native-artifact_test.ts ./scripts/mermaid/reference_pair_repository_test.ts ./scripts/mermaid/reference_pair_strict_provenance_test.ts ./scripts/mermaid/reference_score_policy_test.ts ./scripts/mermaid/reference_svg_geometry_test.ts ./scripts/mermaid/split_markdown_fixtures_test.ts ./scripts/mermaid/strict_svg_external_images_test.ts ./scripts/mermaid/svg_normalizer_general_contract_test.ts ./scripts/mermaid/svg_sequence_activation_fixes_test.ts ./scripts/quality/duplication-check_test.ts ./scripts/mermaid/native_product_score_test.ts ./scripts/runtime-bundles/runtime-bundle-checks_test.ts ./scripts/runtime-bundles/bundle-utility-types_test.ts ./scripts/runtime-bundles/bundle-utility-vm_test.ts ./scripts/runtime-bundles/bundle-mathjax-contract_test.ts ./scripts/runtime-bundles/bundle-mathjax-errors_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_classic_capture_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_build_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_build_reader_test.ts
    KRR_CLASSIC_GENERATION_EVIDENCE_PATH={{quote(REPO_ROOT + "/tmp/quality/classic-generation-evidence/current.json")}} bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-classic-capture_test.ts ./scripts/runtime-bundles/runtime-unused-classic-binding_test.ts ./scripts/runtime-bundles/runtime-classic-generation_test.ts ./scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts
    bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/parser-body-onload-generation.test.ts
    just macos-browser-contract-test
    just browser-contract-test
