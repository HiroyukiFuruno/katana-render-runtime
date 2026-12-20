import { parseSync } from "@swc/core";
import { strictInputAst } from "./owned-strict-ast";

const PARSER_BODY_DIRECTORY = "crates/katana-render-runtime/src/renderer/backends/html_runtime";
export const PARSER_BODY_OUTPUT = `${PARSER_BODY_DIRECTORY}/parser_body_onload.js`;
export const PARSER_BODY_CANONICAL = `${PARSER_BODY_DIRECTORY}/parser_body_onload.ts`;
export const PARSER_BODY_HOST = `${PARSER_BODY_DIRECTORY}/host_parser_onload.d.ts`;
export const PARSER_BODY_PRODUCER = "scripts/runtime-bundles/parser-body-onload-generation.ts";
export const PARSER_BODY_TEST = "scripts/runtime-bundles/parser-body-onload-generation.test.ts";
export const PARSER_BODY_TYPE_PROFILES = Object.freeze([
  "scripts/quality/tsconfig-owned-native-html-parser.json",
  "scripts/quality/tsconfig-owned-native-html-parser-tool.json",
] as const);
export const PARSER_BODY_CHECK_RECIPE = "runtime-bundle-check";
export const PARSER_BODY_TEST_RECIPE = "runtime-asset-script-test";
export const PARSER_CHECK_RECIPE_SHA256 =
  "eda84e7b11aa1f40bba22269fd62f33e8acb1f631467d00004c38c47296bbacd";
export const PARSER_TEST_RECIPE_SHA256 =
  "0e955697c278ac8c2a56c8347cd05c1488cfd50ecfcc21c3177d208d5e8457ed";
export const HTML_FEATURE_CATALOG_TEST = "scripts/html/feature-catalog_test.ts";
export const PLAYWRIGHT_GEOMETRY_TEST = "scripts/mermaid/reference_svg_geometry_browser_test.ts";
export const PLAYWRIGHT_MACOS_PRODUCER_TEST =
  "scripts/mermaid/official_raw_producer_macos_browser_test.ts";
export const PLAYWRIGHT_TESTS = [
  HTML_FEATURE_CATALOG_TEST,
  "scripts/html/chrome_badge_metrics_test.ts",
  "scripts/html/writing_mode_geometry_browser_test.ts",
  "scripts/html/reference-capture_browser_test.ts",
  PLAYWRIGHT_GEOMETRY_TEST,
];
export const PLAYWRIGHT_CONFIG = "scripts/html/playwright.config.ts";
export const PLAYWRIGHT_CONFIG_HELPER = "scripts/html/playwright-config-base.ts";
export const PLAYWRIGHT_MACOS_CONFIG = "scripts/html/playwright.macos.config.ts";
export const PLAYWRIGHT_RECIPE = "browser-contract-test";
export const PLAYWRIGHT_COMMAND = `node node_modules/playwright/cli.js test --config ${PLAYWRIGHT_CONFIG}`;
export const PLAYWRIGHT_MACOS_RECIPE = "macos-browser-contract-test";
const PLAYWRIGHT_MACOS_COMMAND = `node node_modules/playwright/cli.js test --config ${PLAYWRIGHT_MACOS_CONFIG}`;
export const PLAYWRIGHT_MACOS_RUN_DEFINITION = `MACOS_BROWSER_CONTRACT_RUN := if os() == "macos" { "${PLAYWRIGHT_MACOS_COMMAND}" } else { "true" }`;
const PLAYWRIGHT_CONFIG_HELPER_SOURCE = `export const browserContractDefaults = {
  timeout: 5000,
  retries: 0,
  workers: 1,
  fullyParallel: false,
  forbidOnly: true,
  use: {
    channel: "chrome",
    headless: true,
    viewport: { width: 1280, height: 900 },
  },
} as const;`;
export const PLAYWRIGHT_CONFIG_HELPER_AST = strictInputAst(
  parseSync(PLAYWRIGHT_CONFIG_HELPER_SOURCE, { syntax: "typescript" }),
);
const PLAYWRIGHT_MACOS_CONFIG_SOURCE = `import { defineConfig } from "playwright/test";
import { browserContractDefaults } from "./playwright-config-base";

// WHY: macOSの実プロセス識別情報を観測するproducer用の設定。
export default defineConfig({
  testDir: "..",
  testMatch: ["mermaid/official_raw_producer_macos_browser_test.ts"],
  ...browserContractDefaults,
  outputDir: "../../tmp/quality/macos-browser-contract/artifacts",
});`;
export const PLAYWRIGHT_MACOS_CONFIG_AST = strictInputAst(
  parseSync(PLAYWRIGHT_MACOS_CONFIG_SOURCE, { syntax: "typescript" }),
);
const PLAYWRIGHT_CONFIG_SOURCE = `import { defineConfig } from "playwright/test";
import { browserContractDefaults } from "./playwright-config-base";
// WHY: ブラウザ起動の管理は既存fixtureへ任せ、テスト本体の5秒制限を維持する。
export default defineConfig({
  testDir: "..",
  testMatch: [
    "html/feature-catalog_test.ts",
    "html/chrome_badge_metrics_test.ts",
    "html/writing_mode_geometry_browser_test.ts",
    "html/reference-capture_browser_test.ts",
    "mermaid/reference_svg_geometry_browser_test.ts",
  ],
  ...browserContractDefaults,
  outputDir: "../../tmp/quality/browser-contract/artifacts",
});`;
export const PLAYWRIGHT_CONFIG_AST = strictInputAst(
  parseSync(PLAYWRIGHT_CONFIG_SOURCE, { syntax: "typescript" }),
);
