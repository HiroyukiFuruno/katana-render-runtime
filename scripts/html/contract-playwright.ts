import { expect, test } from "bun:test";
import { fixture } from "./contract-base-fixtures";
import { executionGraph, sourceCode } from "./harness-contract-graph";

export function contractPlaywright(): void {
  test.each([
    ["unknown command string", 'Bun.spawnSync("unknown-tool --version");', false],
    [
      "unknown exec command",
      'import { execSync } from "node:child_process"; execSync("unknown-tool --version");',
      false,
    ],
    ["unknown head", 'Bun.spawnSync([getBinary(), "--version"]);', false],
    ["unknown tool", 'Bun.spawnSync(["unknown-tool", "--version"]);', false],
    ["external spread", 'Bun.spawnSync(["bunx", ...getArgs()]);', false],
    ["external tool missing", 'Bun.spawnSync(["bunx", "--no-install", getTool()]);', false],
    ["different package", 'Bun.spawnSync(["bunx", "--no-install", "other-tool"]);', false],
    ["assignment compound", 'let argv; Bun.spawnSync(argv += ["git", "status"]);', false],
    [
      "assignment member",
      'const state = {}; Bun.spawnSync(state.argv = ["git", "status"]);',
      false,
    ],
    [
      "assignment nested unknown",
      'let argv, other; Bun.spawnSync(argv = other = ["git", "status"]);',
      false,
    ],
    ["assignment spread", 'let argv; Bun.spawnSync(argv = ["bunx", ...args]);', false],
    ["fixed Git", 'Bun.spawnSync(["git", "ls-files", "--cached", "-z"]);', true],
    ["fixed image tool data", 'Bun.spawnSync(["magick", "compare", input, output]);', true],
    ["fixed Biome", 'Bun.spawnSync(["bunx", "--no-install", "biome", "lint", file]);', true],
    [
      "fixed TypeScript",
      'Bun.spawnSync(["bunx", "--no-install", "tsc", "--showConfig", config]);',
      true,
    ],
    ["fixed Just version probe", 'Bun.spawnSync(["just", "--version"]);', true],
    ["fixed Bash version probe", 'Bun.spawnSync(["bash", "--version"]);', true],
    ["fixed Node version probe", 'Bun.spawnSync(["node", "--version"]);', true],
    [
      "fixed Moon wrapper version probe",
      'Bun.spawnSync(["node", "node_modules/@moonrepo/cli/moon.js", "--version"]);',
      true,
    ],
    [
      "fixed Playwright Test runner",
      'Bun.spawnSync(["node", "node_modules/playwright/cli.js", "test", "--config", "scripts/html/playwright.config.ts"]);',
      true,
    ],
    ["Just version extra argument", 'Bun.spawnSync(["just", "--version", "--verbose"]);', false],
    ["Bash version wrong flag", 'Bun.spawnSync(["bash", "-version"]);', false],
    ["Node version extra argument", 'Bun.spawnSync(["node", "--version", "--json"]);', false],
    [
      "Moon wrapper path drift",
      'Bun.spawnSync(["node", "node_modules/other/moon.js", "--version"]);',
      false,
    ],
    [
      "Moon wrapper extra argument",
      'Bun.spawnSync(["node", "node_modules/@moonrepo/cli/moon.js", "--version", "--json"]);',
      false,
    ],
    [
      "Moon wrapper spread argument",
      'Bun.spawnSync(["node", "node_modules/@moonrepo/cli/moon.js", ...args]);',
      false,
    ],
    [
      "Playwright runner extra argument",
      'Bun.spawnSync(["node", "node_modules/playwright/cli.js", "test", "--config", "scripts/html/playwright.config.ts", "--grep", "catalog"]);',
      false,
    ],
    [
      "Playwright runner config drift",
      'Bun.spawnSync(["node", "node_modules/playwright/cli.js", "test", "--config", "scripts/html/other.config.ts"]);',
      false,
    ],
    ["dynamic metadata executable", 'Bun.spawnSync([executable, "--version"]);', false],
    [
      "unsupported argv assignment",
      'let argv; Bun.spawnSync(argv = ["bunx", "--no-install", "biome", "lint", file]);',
      false,
    ],
  ])("external command boundary %s", (_name, source, accepted) => {
    expect(sourceCode(source).includes("!unresolved-executable")).toBe(!accepted);
  });

  test("Playwright Test boundary returns only owned runner inputs", () => {
    const references = sourceCode(
      'Bun.spawnSync(["node", "node_modules/playwright/cli.js", "test", "--config", "scripts/html/playwright.config.ts"]);',
    );
    expect(references).toEqual([
      "!execute-local:scripts/html/playwright.config.ts",
      "!execute-local:scripts/html/feature-catalog_test.ts",
      "!execute-local:scripts/html/chrome_badge_metrics_test.ts",
      "!execute-local:scripts/html/writing_mode_geometry_browser_test.ts",
      "!execute-local:scripts/html/reference-capture_browser_test.ts",
    ]);
  });

  test("root Just recipe registers the exact Playwright runner inputs", () => {
    const snapshot = fixture();
    const prior = snapshot.read;
    snapshot.read = (name) =>
      name === "Justfile"
        ? (prior(name) ?? "").replace(
            "bun scripts/html/main.ts --output tmp/report.json",
            "node node_modules/playwright/cli.js test --config scripts/html/playwright.config.ts",
          )
        : prior(name);
    snapshot.graph = executionGraph(snapshot.policy, snapshot.read, {}, new Set());
    expect(snapshot.graph.local).toEqual(
      new Set([
        "scripts/html/playwright.config.ts",
        "scripts/html/feature-catalog_test.ts",
        "scripts/html/chrome_badge_metrics_test.ts",
        "scripts/html/writing_mode_geometry_browser_test.ts",
        "scripts/html/reference-capture_browser_test.ts",
      ]),
    );
    expect(snapshot.graph.errors).not.toContain("unresolved/external code: !unresolved-executable");
  });
}
