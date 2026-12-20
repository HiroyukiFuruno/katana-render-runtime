export const NATIVE_SOURCE_MANIFEST_TEST = "scripts/mermaid/native-source-manifest_test.ts";
export const MANAGED_FULL_COMPARE_TEST = "scripts/mermaid/managed_full_compare_test.ts";
export const RUNTIME_BUNDLE_TOOL_FINGERPRINT_TEST =
  "scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts";
export const UNUSED_AUDIT = "scripts/runtime-bundles/unused-audit.ts";
export const MATHJAX_UNUSED_AUDIT_SOURCE = "scripts/runtime-bundles/runtime-unused-check.ts";
export const MATHJAX_UNUSED_AUDIT_TEST = "scripts/runtime-bundles/runtime-unused-mathjax_test.ts";
export const MATHJAX_UNUSED_AUDIT_RECIPE = "runtime-asset-script-test";
export const MATHJAX_UNUSED_AUDIT_COMMAND = `bun ${MATHJAX_UNUSED_AUDIT_SOURCE} --mermaid-js {{quote(MERMAID_JS)}} --mermaid-zenuml-js {{quote(MERMAID_ZENUML_JS)}}`;
export const MATHJAX_UNUSED_STANDARD_GATE_COMMAND = `bun ${MATHJAX_UNUSED_AUDIT_SOURCE} --gate`;
const CLASSIC_GENERATION_EVIDENCE_OUTPUT =
  '{{quote(REPO_ROOT + "/tmp/quality/classic-generation-evidence/current.json")}}';
export const CLASSIC_GENERATION_EVIDENCE_PRODUCER =
  "bun scripts/runtime-bundles/bundle-runtime.ts --check --classic-generation-evidence";
export const CLASSIC_GENERATION_EVIDENCE_RECIPE = "runtime-classic-generation-evidence";
export const RUNTIME_ASSET_PREFLIGHT_RECIPE = "runtime-asset-script-preflight-run";
export const RUNTIME_ASSET_OTHER_RECIPE = "runtime-asset-script-other-run";
export const FROZEN_NATIVE_UNIT_PATH = "./scripts/mermaid/native_cli_managed_frozen_build_test.ts";
export const FROZEN_NATIVE_UNIT_COMMAND = `bun test --path-ignore-patterns 'tmp/**' ${FROZEN_NATIVE_UNIT_PATH}`;
export const SVG_ENGINE_PROVENANCE_TEST_COMMAND =
  "bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-assets/svg-engine-provenance_test.ts";
export const SVG_ENGINE_VENDOR_ROOT = "crates/katana-render-runtime/vendor/svg-engine";
export const PRIVATE_V8_VENDOR_ROOT = "crates/katana-render-runtime/vendor/private-v8/";
export const RUNTIME_ASSET_AGGREGATE_RECIPE = "runtime-asset-script-aggregate-run";
export const RUNTIME_UNUSED_REGRESSION = "runtime-unused-script-regression";
export const RUNTIME_UNUSED_REGRESSION_RECIPE = "runtime-unused-script-regression-run";
export const RUNTIME_UNUSED_CACHE_KEY_RECIPE = "runtime-unused-script-cache-key";
export const RUNTIME_UNUSED_FINAL_VERIFY_RECIPE = "runtime-unused-script-final-verify-run";
export const CLASSIC_GENERATION_EVIDENCE_TEST_COMMAND =
  "bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-classic-capture_test.ts ./scripts/runtime-bundles/runtime-unused-classic-binding_test.ts ./scripts/runtime-bundles/runtime-classic-generation_test.ts ./scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts";
export const CLASSIC_GENERATION_EVIDENCE_CONSUMER = `KRR_CLASSIC_GENERATION_EVIDENCE_PATH=${CLASSIC_GENERATION_EVIDENCE_OUTPUT} bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-unused-classic-capture_test.ts ./scripts/runtime-bundles/runtime-unused-classic-binding_test.ts ./scripts/runtime-bundles/runtime-classic-generation_test.ts ./scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts`;
export const MATHJAX_UNUSED_FACT_RECIPE = "mathjax-consumer-facts";
export const HOST_EVIDENCE_INPUTS = [
  "scripts/runtime-bundles/runtime-rust-facts-host-metadata.ts",
  "scripts/runtime-bundles/pre-split-mathjax-facts.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-protocol.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-input_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-receipt_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-startup_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-artifact_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-execution_test.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-freshness_test.ts",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence-inputs.ts",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence-producer.ts",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts",
] as const;
export const HOST_EVIDENCE_PRECONDITIONS = [
  'bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify {{ quote(REPO_ROOT) }} {{ quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json") }}',
  "NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts verify",
] as const;
export const HOST_EVIDENCE_TEST_COMMAND =
  "bun test --path-ignore-patterns 'tmp/**' ./scripts/runtime-bundles/runtime-rust-facts-host_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-input_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-receipt_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-startup_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-artifact_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-execution_test.ts ./scripts/runtime-bundles/runtime-rust-facts-host-freshness_test.ts ./scripts/runtime-bundles/runtime-mathjax-audit-evidence_test.ts";
export const RUNTIME_ASSET_TEST_MARKER = "./scripts/runtime-assets/runtime-asset-common_test.ts";
export const OWNED_VALIDATION_COMMAND =
  "bun test --path-ignore-patterns 'tmp/**' ./scripts/quality/owned-source-inventory_test.ts ./scripts/quality/owned-validation-contract_test.ts";
