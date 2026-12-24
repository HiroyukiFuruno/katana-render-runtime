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
  expect(source.split(before)).toHaveLength(2);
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
      "        if: (inputs.platform != 'mac-arm64' || steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')\n        uses: taiki-e/install-action@8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112 # v2.91.5\n        with:\n          tool: just",
      "        if: inputs.os != 'windows-latest' && (inputs.platform != 'mac-arm64' || steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')\n        uses: taiki-e/install-action@8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112 # v2.91.5\n        with:\n          tool: just",
    ],
    [
      "unreviewed just SHA",
      ".github/actions/native-tools/action.yml",
      "uses: taiki-e/install-action@8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112 # v2.91.5\n        with:\n          tool: just",
      "uses: taiki-e/install-action@0000000000000000000000000000000000000000 # v2.91.5\n        with:\n          tool: just",
    ],
    [
      "unpinned just action",
      ".github/actions/native-tools/action.yml",
      "uses: taiki-e/install-action@8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112 # v2.91.5\n        with:\n          tool: just",
      "uses: taiki-e/install-action@just # v2.91.5\n        with:\n          tool: just",
    ],
    [
      "missing just tool",
      ".github/actions/native-tools/action.yml",
      "          tool: just",
      "          tool: missing",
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

  test.each([
    [
      "missing macOS evidence verification",
      ".github/actions/validation-scope/action.yml",
      "        id: mac_verify\n",
      "        id: omitted_verify\n",
    ],
    [
      "mac_reuse output literal",
      ".github/actions/validation-scope/action.yml",
      `value: \${{ steps.mac_verify.outcome == 'success' && steps.mac_verify.outputs.reuse == 'true' }}`,
      "value: true",
    ],
    [
      "test runner reuse expression",
      ".github/workflows/test-and-build.yml",
      `runs-on: \${{ matrix.platform == 'mac-arm64' && needs.validation_scope.outputs.mac_reuse == 'true' && 'ubuntu-latest' || matrix.os }}`,
      `runs-on: \${{ matrix.os }}`,
    ],
    [
      "native-tools mac_reuse input",
      ".github/workflows/test-and-build.yml",
      `mac_reuse: \${{ needs.validation_scope.outputs.mac_reuse }}`,
      "mac_reuse: true",
    ],
    [
      "mac proof verification environment",
      ".github/actions/native-tools/action.yml",
      `VERIFIED: \${{ inputs.mac_reuse }}`,
      "VERIFIED: true",
    ],
    [
      "Chrome platform guard",
      ".github/actions/native-tools/action.yml",
      "      - name: Install Chrome for the macOS official producer browser test\n        if: inputs.platform == 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')",
      "      - name: Install Chrome for the macOS official producer browser test\n        if: inputs.platform != 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')",
    ],
    [
      "ImageMagick platform guard",
      ".github/actions/native-checks/action.yml",
      "      - name: Install ImageMagick for the macOS browser test\n        if: inputs.platform == 'mac-arm64' && (inputs.outcome != 'success' || inputs.reuse != 'true')",
      "      - name: Install ImageMagick for the macOS browser test\n        if: inputs.platform != 'mac-arm64' && (inputs.outcome != 'success' || inputs.reuse != 'true')",
    ],
  ] as const)(
    "macOS producer registration rejects changed preflight %s",
    (_label, name, before, after) => {
      const route = mutatedRoute(name, before, after);
      expect(route.macosCiRegistered).toBe(false);
    },
  );
}
