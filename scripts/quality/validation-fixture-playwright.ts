export const fixtureCargoBuildDefinition =
  'CARGO_BUILD := "python3 " + quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py") + " --retain-build-profile debug -- " + CARGO';

export const playwrightMacosRunDefinition =
  'MACOS_BROWSER_CONTRACT_RUN := if os() == "macos" { "node node_modules/playwright/cli.js test --config scripts/html/playwright.macos.config.ts" } else { "true" }';

export const fixtureJustDefinitions = [
  'set shell := ["bash", "-uc"]',
  "REPO_ROOT := justfile_directory()",
  'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
  'RTK_CMD := if RTK == "" { "" } else { RTK + " " }',
  'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
  'HTML_PERFORMANCE_SCIPY_VERSION := "1.18.1"',
  'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
  'HTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"',
  'HTML_PERFORMANCE_PYTHON_REQUIREMENTS := REPO_ROOT + "/scripts/release/html-performance-requirements.lock"',
  'export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
  playwrightMacosRunDefinition,
  fixtureCargoBuildDefinition,
].join("\n");

export const cargoCapacityGuardPath = "scripts/build/cargo_capacity_guard.py";

export const capacityGuardUnitCommand =
  "{{RTK_PROXY_CMD}}python3 -m unittest discover -s scripts/build -p 'cargo_capacity_guard*test.py' -v";

export const runtimeAssetUnitFixtureSource =
  'import { test } from "bun:test";\ntest("canonical recipe fixture source", () => {});\n';

export const svgEngineProvenanceSources = [
  "scripts/runtime-assets/svg-engine-provenance.ts",
  "scripts/runtime-assets/svg-engine-provenance-schema.ts",
  "scripts/runtime-assets/svg-engine-provenance-manifest.ts",
] as const;

export const playwrightGeometryTestPath = "scripts/mermaid/reference_svg_geometry_browser_test.ts";

export const playwrightMacosTestPath =
  "scripts/mermaid/official_raw_producer_macos_browser_test.ts";

export const playwrightUnitPaths = [
  "scripts/html/feature-catalog_test.ts",
  "scripts/html/chrome_badge_metrics_test.ts",
  "scripts/html/writing_mode_geometry_browser_test.ts",
  "scripts/html/reference-capture_browser_test.ts",
  playwrightGeometryTestPath,
] as const;

export const playwrightConfigPath = "scripts/html/playwright.config.ts";

export const playwrightConfigHelperPath = "scripts/html/playwright-config-base.ts";

export const playwrightMacosConfigPath = "scripts/html/playwright.macos.config.ts";

export const playwrightMacosRecipe = "macos-browser-contract-test";

export const playwrightMacosTitle = "official raw producer captures on a freshly prepared viewport";

export const playwrightFixtureSource =
  'import { test } from "playwright/test";\ntest("canonical browser fixture", () => {});\n';
