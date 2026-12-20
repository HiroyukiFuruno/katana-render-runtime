import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectPlaywrightRoute } from "./owned-validation-contract";
import {
  playwrightConfigHelperPath,
  playwrightMacosConfigPath,
  playwrightMacosRecipe,
  playwrightMacosTestPath,
  playwrightMacosTitle,
} from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { fixture } from "./validation-template-copy";

function mutatedRoute(name: string, before: string, after: string) {
  const root = fixture();
  const source = fs.readFileSync(path.join(root, name), "utf8");
  expect(source).toContain(before);
  write(root, name, source.replace(before, after));
  return inspectPlaywrightRoute(root);
}

export function validationRuntimeTypes(): void {
  test("macOS producer registration rejects a removed executable browser case", () => {
    const root = fixture(),
      file = path.join(root, playwrightMacosTestPath),
      source = fs.readFileSync(file, "utf8");
    expect(source.split(playwrightMacosTitle)).toHaveLength(2);
    write(
      root,
      playwrightMacosTestPath,
      source.replace(playwrightMacosTitle, "removed browser case"),
    );
    const route = inspectPlaywrightRoute(root);
    expect(route.macosLocalRegistered).toBe(false);
    expect(route.macosCiRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain("playwright-macos-inputs-unverified");
  });

  test.each([
    [
      "config",
      playwrightMacosConfigPath,
      'testMatch: ["mermaid/official_raw_producer_macos_browser_test.ts"]',
      'testMatch: ["mermaid/other_test.ts"]',
    ],
    ["test file", playwrightMacosTestPath, playwrightMacosTitle, "removed browser case"],
    ["shared config defaults", playwrightConfigHelperPath, "timeout: 5000", "timeout: 6000"],
  ] as const)(
    "macOS producer registration rejects changed %s inputs",
    (_label, name, before, after) => {
      const route = mutatedRoute(name, before, after);
      expect(route.macosLocalRegistered).toBe(false);
      expect(route.macosCiRegistered).toBe(false);
      expect(route.issues.map((issue) => issue.code)).toContain(
        "playwright-macos-inputs-unverified",
      );
    },
  );

  test.each([
    [
      "workflow step",
      ".github/actions/native-checks/action.yml",
      "      - name: Run macOS official producer browser test",
      "      - name: Removed macOS browser step",
    ],
    [
      "platform guard",
      ".github/actions/native-checks/action.yml",
      "      - name: Run macOS official producer browser test\n        if: inputs.platform == 'mac-arm64'",
      "      - name: Run macOS official producer browser test\n        if: inputs.os != 'windows-latest'",
    ],
    [
      "runner",
      ".github/actions/native-checks/action.yml",
      `just ${playwrightMacosRecipe}`,
      "just browser-contract-test",
    ],
    [
      "Windows just availability",
      ".github/actions/native-tools/action.yml",
      "      - name: Install just\n        uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome for the macOS official producer browser test",
      "      - name: Install just\n        if: matrix.os != 'windows-latest'\n        uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome for the macOS official producer browser test",
    ],
    [
      "unreviewed just SHA",
      ".github/actions/native-tools/action.yml",
      "uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome",
      "uses: taiki-e/install-action@0000000000000000000000000000000000000000 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome",
    ],
    [
      "unpinned just action",
      ".github/actions/native-tools/action.yml",
      "uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome",
      "uses: taiki-e/install-action@just # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome",
    ],
    [
      "missing just tool",
      ".github/actions/native-tools/action.yml",
      "uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome",
      "uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n\n      - name: Install Chrome",
    ],
    [
      "missing Chrome install",
      ".github/actions/native-tools/action.yml",
      "      - name: Install Chrome for the macOS official producer browser test",
      "      - name: Removed Chrome install",
    ],
  ] as const)("macOS producer registration rejects changed %s", (_label, name, before, after) => {
    const route = mutatedRoute(name, before, after);
    expect(route.macosCiRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain(
      "playwright-macos-registration-unverified",
    );
  });
}
