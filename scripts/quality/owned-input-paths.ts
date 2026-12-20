import { z } from "zod";
import type { NATIVE_WIDTH_CONSUMER_PINS } from "../runtime-bundles/native-width-consumer-contract";
import { OFFICIAL_BROWSER_CONSUMER_PINS } from "../runtime-bundles/official-browser-consumer-contract";

export const strings = z.array(z.string());
export const TOMLI_ROOT = "scripts/release/_tomli";
export const TOMLI_RUFF_CONFIG = `${TOMLI_ROOT}/ruff.toml`;
export const TOMLI_PROVENANCE = `${TOMLI_ROOT}/upstream-provenance.json`;
export const MOON_CACHE_FIXTURE = "tests/fixtures/quality-cache/moon-cache-subject.test.ts";
export const MOON_CACHE_OWNER = "scripts/quality/moon_cache_contract_test.py";
export const MOON_CACHE_OWNER_AST = "scripts/quality/owned_python_owner_contract.py";
export const MOON_CACHE_RECIPE = "runtime-asset-script-test";
export const MOON_CACHE_OWNER_COMMAND = `python3 ${MOON_CACHE_OWNER} --moon bun run moon`;
export const NATIVE_PURE_TYPE_PROFILE = "scripts/quality/tsconfig-owned-native-pure-utilities.json";
const BROWSER_REFERENCE_DIRECTORY =
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime";
export const BROWSER_REFERENCE_HELPERS = new Set([
  `${BROWSER_REFERENCE_DIRECTORY}/mermaid_zenuml_bridge.js`,
]);
export const BROWSER_REFERENCE_HOST = `${BROWSER_REFERENCE_DIRECTORY}/browser_reference_host.d.ts`;
export const BROWSER_REFERENCE_LEAF = "scripts/mermaid/official-renderer-browser-globals.d.ts";
export const BROWSER_REFERENCE_PROFILE = "scripts/quality/tsconfig-owned-browser-reference.json";
// 順序を含む実consumerとhost ABI providerのレビュー後にだけ更新する。
export const BROWSER_REFERENCE_CONSUMERS = {
  ...OFFICIAL_BROWSER_CONSUMER_PINS,
  [`${BROWSER_REFERENCE_DIRECTORY}/dom_text_metrics.js`]:
    "771ded4e5ee2122cffa15516f5eaad6922200af39aead30ff0b75c3d61cedd1b",
};
const NATIVE_WIDTH_DIRECTORY = "crates/katana-render-runtime/src/markdown/mermaid_renderer";
export const NATIVE_WIDTH_TRACE = `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_trace.js`;
export const NATIVE_WIDTH_BBOX_TRACE = `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_bbox_trace.js`;
export const NATIVE_WIDTH_HOST = `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_trace_host.d.ts`;
export const NATIVE_WIDTH_TYPE_PROFILE = "scripts/quality/tsconfig-owned-native-width-trace.json";
export const NATIVE_WIDTH_TEST_CONSUMERS = [
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime.rs`,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_tests.rs`,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_c4_description_tests.rs`,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_c4_tests.rs`,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_ishikawa_tests.rs`,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_helpers.rs`,
  NATIVE_WIDTH_BBOX_TRACE,
  `${NATIVE_WIDTH_DIRECTORY}/js_runtime_native_width_oracle_boundary_tests.rs`,
] as const satisfies readonly (keyof typeof NATIVE_WIDTH_CONSUMER_PINS)[];
export const NATIVE_TYPED_UTILITIES = new Set([
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_transform_bounds.js",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_bounds_attrs.js",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_group_utils.js",
  "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/drawio_svg_shape_colors.js",
]);
export const PERFORMANCE_HARNESS = "scripts/html/performance-harness";
export const PERFORMANCE_MANIFEST = `${PERFORMANCE_HARNESS}/Cargo.toml`;
export const PERFORMANCE_ARMS = ["baseline", "candidate"] as const;
export const PERFORMANCE_COVERAGE_RUN_RECIPE = "performance-harness-coverage-run";
export const PERFORMANCE_COVERAGE_WRAPPER =
  "CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/hooks/run_locked_command.py --performance-coverage";
export const PERFORMANCE_RECIPES = {
  format: "performance-harness-fmt-check",
  lint: "performance-harness-lint",
  coverage: "performance-harness-coverage",
} as const;
export const PERFORMANCE_CLIPPY_DENY = [
  "warnings",
  "clippy::unwrap_used",
  "clippy::expect_used",
  "clippy::todo",
  "clippy::unimplemented",
  "clippy::dbg_macro",
  "clippy::panic",
  "clippy::wildcard_imports",
  "clippy::too_many_lines",
  "clippy::cognitive_complexity",
];
