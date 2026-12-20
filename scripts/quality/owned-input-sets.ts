import {
  HOST_EVIDENCE_INPUTS,
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_AUDIT_TEST,
  UNUSED_AUDIT,
} from "./owned-asset-paths";

export const NATIVE_WIDTH_HASH_SOURCE =
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts";
export const NATIVE_WIDTH_HASH_TEST =
  "scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts";
export const NATIVE_WIDTH_HASH_RECIPE = "native-width-hash-facts";
export const MANAGED_FULL_COMPARE_RECIPE = "mermaid-compare-full-managed";
export const MANAGED_FULL_COMPARE_COMMAND =
  'python3 scripts/hooks/run_locked_command.py --protect-root-producer -- bun run scripts/mermaid/managed-full-compare.ts --request "{{request}}" --request-sha256 "{{request_sha256}}"';
const JUST_SOURCES = [
  "Justfile",
  "scripts/just/rust-quality.just",
  "scripts/just/runtime-bundles.just",
  "scripts/just/runtime-audit.just",
  "scripts/just/html-fidelity.just",
  "scripts/just/automation.just",
  "scripts/just/release.just",
  "scripts/just/html-performance.just",
  "scripts/just/plantuml.just",
  "scripts/just/mermaid.just",
  "scripts/just/drawio.just",
] as const;

export const NATIVE_WIDTH_HASH_INPUTS = Object.freeze([
  "scripts/runtime-bundles/published-mermaid.ts",
  "scripts/runtime-bundles/native-width-consumer-contract.ts",
  "scripts/runtime-bundles/pre-split-rust.ts",
  "scripts/release/module_mermaid_sources.py",
  "scripts/release/module_registry_sources.py",
  "scripts/release/pre_split_rust_inputs.py",
  "crates/kdr-linter/tests/support/pre_split_fixture.rs",
  MATHJAX_UNUSED_AUDIT_SOURCE,
  "scripts/runtime-bundles/runtime-unused-check_test.ts",
  "scripts/runtime-bundles/runtime-unused-contexts.ts",
  "scripts/runtime-bundles/runtime-unused-origin.ts",
  NATIVE_WIDTH_HASH_SOURCE,
  NATIVE_WIDTH_HASH_TEST,
  "crates/kdr-linter/Cargo.toml",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts.rs",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts/native_width_hash.rs",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts/native_width_hash_ast.rs",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts/native_width_hash_routes.rs",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts/ast_linter_tests.rs",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/mod.rs",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime.rs",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/render.rs",
  ...JUST_SOURCES,
] as const);
export const MATHJAX_UNUSED_INPUTS = [
  ...HOST_EVIDENCE_INPUTS,
  UNUSED_AUDIT,
  "scripts/runtime-bundles/runtime-unused-semantic-adapter.ts",
  "scripts/runtime-bundles/runtime-unused-semantic-node.ts",
  "scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts",
  "scripts/runtime-bundles/runtime-unused-entrypoint-owner.ts",
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_AUDIT_TEST,
  "scripts/runtime-bundles/runtime-unused-mathjax.ts",
  "scripts/runtime-bundles/runtime-unused-contexts.ts",
  "scripts/runtime-bundles/runtime-unused-origin.ts",
  "scripts/runtime-bundles/runtime-unused-check_test.ts",
  "scripts/mermaid/official-renderer-asset-inputs.ts",
  "scripts/mermaid/diagram-update.ts",
  "scripts/mermaid/official-renderer.ts",
  "scripts/mermaid/rasterize-svg-dir.ts",
  "scripts/mermaid/raster-capture-observation.ts",
  "scripts/mermaid/strict-svg-external-images.ts",
  "scripts/mermaid/official-renderer-types.ts",
  "scripts/runtime-bundles/runtime-unused-biome.ts",
  "scripts/runtime-bundles/runtime-bundle-command.ts",
  "scripts/runtime-bundles/runtime-rollup-bundler.ts",
  "scripts/runtime-bundles/runtime-bundle-definitions.ts",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts.rs",
  "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
  "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
  ...JUST_SOURCES,
] as const;
