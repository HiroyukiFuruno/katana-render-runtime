import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { RUNTIME_QUALITY_LEAVES } from "../html/harness-contract-graph";
import {
  inspectMathJaxUnusedAuditRoute,
  inspectPlaywrightRoute,
} from "./owned-validation-contract";
import {
  playwrightConfigHelperPath,
  playwrightConfigPath,
  playwrightMacosRecipe,
  playwrightMacosTestPath,
  playwrightUnitPaths,
} from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { strictUnusedRegistrationFixture } from "./validation-strict-fixture";
import { fixture } from "./validation-template-copy";

export function mutateRuntimeAssetOrder(mutation: string): Record<string, string> {
  const commands = actualRecipeBody("runtime-asset-script-other-run").split("\n");
  const leaf = `${RUNTIME_QUALITY_LEAVES[0][0]}-run`;
  const owned = actualRecipeBody(leaf);
  const browserIndex = commands.indexOf("just browser-contract-test");
  if (!owned || browserIndex < 0) throw new Error("missing runtime asset mutation fixture");
  if (mutation === "missing owned") return { [leaf]: "" };
  if (mutation === "duplicate owned") return { [leaf]: `${owned}\n${owned}` };
  if (mutation === "changed arguments") return { [leaf]: `${owned} --filter altered` };
  if (mutation === "browser moved") {
    const browser = commands.splice(browserIndex, 1)[0];
    if (browser === undefined) throw new Error("missing browser command");
    commands.splice(3, 0, browser);
  }
  mutateMacosBrowserOrder(commands, mutation);
  return { "runtime-asset-script-other-run": commands.join("\n") };
}

export function mutateMacosBrowserOrder(commands: string[], mutation: string): void {
  const macosIndex = commands.indexOf(`just ${playwrightMacosRecipe}`);
  if (macosIndex < 0) throw new Error("missing macOS browser command");
  if (mutation === "missing macOS browser") commands.splice(macosIndex, 1);
  if (mutation === "duplicate macOS browser")
    commands.splice(macosIndex, 0, commands[macosIndex] ?? "");
  if (mutation === "macOS browser moved") {
    const macos = commands.splice(macosIndex, 1)[0];
    if (macos === undefined) throw new Error("missing macOS browser command");
    commands.splice(3, 0, macos);
  }
}

export function validationAssetOrder(): void {
  test.each([
    "missing owned",
    "duplicate owned",
    "changed arguments",
    "browser moved",
    "missing macOS browser",
    "duplicate macOS browser",
    "macOS browser moved",
  ] as const)("owned validation rejects runtime asset order mutation: %s", (mutation) => {
    const changes = mutateRuntimeAssetOrder(mutation);
    for (const [name, body] of Object.entries(changes))
      expect(body).not.toBe(actualRecipeBody(name));
    const root = strictUnusedRegistrationFixture();
    recipes(root, changes);
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.standardCommandVerified).toBe(false);
    expect(report.binding.standardLocalCheckRegistered).toBe(false);
    expect(report.binding.standardCiCheckRegistered).toBe(false);
    expect(report.issues.map((issue) => issue.code)).toContain(
      "mathjax-host-evidence-registration-unverified",
    );
    if (mutation === "browser moved") {
      const browserRoute = inspectPlaywrightRoute(root);
      expect(browserRoute.localRegistered).toBe(false);
      expect(browserRoute.ciRegistered).toBe(false);
    }
  });

  test.each(["missing", "moved", "duplicate"] as const)(
    "runtime asset registration rejects a %s Playwright process",
    (mutation) => {
      const featureInvocation = "just browser-contract-test";
      const pureInvocation =
        "bun test --path-ignore-patterns 'tmp/**' ./scripts/html/visual-state-fidelity_test.ts ./scripts/html/dynamic-fidelity_test.ts ./scripts/html/interim-feature-results_test.ts";
      const recipe = actualRecipeBody("runtime-asset-script-test");
      const mutated =
        mutation === "missing"
          ? recipe.replace(featureInvocation, "")
          : mutation === "moved"
            ? recipe
                .replace(featureInvocation, "")
                .replace(pureInvocation, `${featureInvocation}\n${pureInvocation}`)
            : `${recipe}\n${featureInvocation}`;
      const root = fixture();
      recipes(root, { "runtime-asset-script-test": mutated });
      track(root);

      expect(codes(root)).toContain(
        "moon-cache-fixture-owner-unregistered:runtime-asset-script-test",
      );
    },
  );

  test("Playwright owned units retain both standard lanes and the fixed Chrome config", () => {
    const root = fixture();
    const route = inspectPlaywrightRoute(root);
    expect(route.issues).toEqual([]);
    expect(route.units).toEqual([...playwrightUnitPaths, playwrightMacosTestPath]);
    expect(route.localRegistered).toBe(true);
    expect(route.ciRegistered).toBe(true);
    expect(route.macosLocalRegistered).toBe(true);
    expect(route.macosCiRegistered).toBe(true);
  });

  test.each([
    ["channel", playwrightConfigHelperPath, 'channel: "chrome"', 'channel: "chromium"'],
    ["timeout", playwrightConfigHelperPath, "timeout: 5000", "timeout: 6000"],
    ["retry", playwrightConfigHelperPath, "retries: 0", "retries: 1"],
    ["workers", playwrightConfigHelperPath, "workers: 1", "workers: 2"],
    ["parallel", playwrightConfigHelperPath, "fullyParallel: false", "fullyParallel: true"],
    ["only", playwrightConfigHelperPath, "forbidOnly: true", "forbidOnly: false"],
    ["headless", playwrightConfigHelperPath, "headless: true", "headless: false"],
    ["viewport", playwrightConfigHelperPath, "width: 1280", "width: 1281"],
    ["test directory", playwrightConfigPath, 'testDir: ".."', 'testDir: "."'],
    [
      "geometry spec deletion",
      playwrightConfigPath,
      '"mermaid/reference_svg_geometry_browser_test.ts"',
      '"mermaid/removed_test.ts"',
    ],
    [
      "extra entry",
      playwrightConfigPath,
      '"mermaid/reference_svg_geometry_browser_test.ts",',
      '"mermaid/reference_svg_geometry_browser_test.ts", "mermaid/extra_test.ts",',
    ],
    ["output", playwrightConfigPath, "../../tmp/quality/", "tmp/quality/"],
    [
      "unknown setting",
      playwrightConfigPath,
      '  ...browserContractDefaults,\n  outputDir: "../../tmp/quality/browser-contract/artifacts",',
      '  ...browserContractDefaults,\n  grep: /never/,\n  outputDir: "../../tmp/quality/browser-contract/artifacts",',
    ],
    ["config binding", playwrightConfigPath, 'from "playwright/test"', 'from "other-runner"'],
  ] as const)("Playwright registration rejects %s config drift", (_label, name, before, after) => {
    const root = fixture();
    const source = fs.readFileSync(path.join(root, name), "utf8");
    expect(source).toContain(before);
    write(root, name, source.replace(before, after));
    const route = inspectPlaywrightRoute(root);
    expect(route.localRegistered).toBe(false);
    expect(route.ciRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain("playwright-inputs-unverified");
  });
}
