import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { included } from "./owned-context";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { sources } from "./validation-fixture-commands";
import { fixtureVerifiedAssets } from "./validation-fixture-hooks";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { fixture } from "./validation-template-copy";

export function validationJavascriptImports(): void {
  test("Biome nested repository boundaries do not negate unrelated owned files", () => {
    const patterns = ["**/*.ts", "!tmp", "!!krr-modules"];
    expect(included("scripts/owned.ts", patterns)).toBe(true);
    expect(included("tmp/generated.ts", patterns)).toBe(false);
    expect(included("krr-modules/owner/other.ts", patterns)).toBe(false);
    expect(included("krr-modules-helper/owned.ts", patterns)).toBe(true);
  });
  test("JS environment does not accept ordinary DOM types as a native host contract", () => {
    const root = fixture();
    const host = "crates/demo/html_runtime/host.js";
    write(root, host, "globalThis.HostShim = 1;\n");
    writeJson(root, "biome.json", { files: { includes: ["scripts/**", "crates/**/*.js"] } });
    writeJson(root, "tsconfig.json", {
      compilerOptions: { strict: true, allowJs: true, checkJs: true, lib: ["es2024", "dom"] },
      include: ["scripts/**/*.ts", "scripts/**/*.js", "crates/**/*.js"],
    });
    track(root);
    expect(codes(root)).toContain(`native-host-dom-types-unverified:${host}`);
  });

  test.each(["scripts/link.ts", "scripts/linked/tool.ts"])(
    "source symlink cannot disappear through shared selector: %s",
    (name) => {
      const root = fixture();
      fs.symlinkSync(
        path.join(root, name.includes("linked/") ? "scripts" : "scripts/tool.ts"),
        path.join(root, name.includes("linked/") ? "scripts/linked" : name),
      );
      if (name.includes("linked/")) {
        const blob = execFileSync("git", ["hash-object", "-w", "--stdin"], {
          cwd: root,
          input: sources["scripts/tool.ts"],
          encoding: "utf8",
        }).trim();
        execFileSync("git", ["update-index", "--add", "--cacheinfo", `100644,${blob},${name}`], {
          cwd: root,
        });
      }
      expect(codes(root)).toContain(`unsafe-or-missing-source:${name}`);
    },
  );

  test("deleted cached source is rejected before collecting or reading other code", () => {
    const root = fixture();
    fs.unlinkSync(path.join(root, "scripts/tool.ts"));
    const report = inspectOwnedValidationContract(root);
    expect(report.issues.some((issue) => issue.code === "unsafe-or-missing-source")).toBe(true);
    expect(report.sourceCount).toBe(0);
  });

  test("safe spaces remain physical Git paths and backslash spelling is rejected", () => {
    const root = fixture();
    write(root, "scripts/safe space.ts", "export const spaced = 1;\n");
    track(root);
    expect(codes(root)).not.toContain("unsafe-or-missing-source:scripts/safe space.ts");
    write(root, "scripts/back\\slash.ts", "export const escaped = 1;\n");
    expect(codes(root)).toContain("unsafe-or-missing-source:scripts/back\\slash.ts");
  });

  test("a separate Rust workspace remains an explicit missing registration", () => {
    const root = fixture();
    write(root, "scripts/performance/src/main.rs", "fn main() {}\n");
    track(root);
    expect(codes(root)).toContain("rust-workspace-scope-missing:scripts/performance/src/main.rs");
  });

  test("KRR keeps the temporary rusty_v8 Rust sources in the validation inventory", () => {
    const root = fixture();
    const rustCount = inspectOwnedValidationContract(root).languageCounts.rust;
    const binding = "crates/katana-render-runtime/vendor/private-v8/src/binding.rs";
    const other = "crates/katana-render-runtime/vendor/private-v8-other/src/binding.rs";
    for (const name of [binding, other]) write(root, name, "fn binding() {}\n");
    track(root);
    const report = inspectOwnedValidationContract(root);
    const unbound = report.issues
      .filter((issue) => issue.code === "unbound-excluded-source")
      .map((issue) => issue.path);
    expect(unbound).not.toContain(binding);
    expect(unbound).toContain(other);
    expect(report.languageCounts.rust).toBe(rustCount + 2);
  });

  test("KRR-authored SVG sampling stays owned while transplanted sources stay verified", () => {
    const root = fixture();
    const rustCount = inspectOwnedValidationContract(root).languageCounts.rust;
    const vendor = "crates/katana-render-runtime/vendor/svg-engine";
    fs.mkdirSync(path.dirname(path.join(root, vendor)), { recursive: true });
    fs.cpSync(path.join(import.meta.dir, "../..", vendor), path.join(root, vendor), {
      recursive: true,
    });
    track(root);
    const report = inspectOwnedValidationContract(root);
    expect(report.languageCounts.rust).toBe(rustCount + 1);
    expect(report.issues.some((issue) => issue.code === "svg-engine-provenance-invalid")).toBe(
      false,
    );
  });

  test.each(["unbound", "valid", "tampered"] as const)(
    "generated/vendor owned code is %s",
    (state) => {
      const root = fixture();
      const name = "scripts/generated/owned.ts";
      const value = "export const generated = 1;\n";
      write(root, name, value);
      if (state !== "unbound") {
        write(
          root,
          `${name}.sha256`,
          `${createHash("sha256").update(value).digest("hex")}  owned.ts\n`,
        );
      }
      track(root);
      if (state === "unbound") expect(codes(root)).toContain(`unbound-excluded-source:${name}`);
      else if (state === "valid")
        expect(inspectOwnedValidationContract(root).verifiedAssets).toBe(fixtureVerifiedAssets + 1);
      else {
        write(root, name, "export const changed = 2;\n");
        expect(() => inspectOwnedValidationContract(root)).toThrow("asset checksum mismatch");
      }
    },
  );

  test("independent local and CI registration sets cannot substitute for each other", () => {
    const root = fixture();
    write(
      root,
      ".github/workflows/check.yml",
      "jobs:\n  check:\n    steps:\n      - name: standard\n        run: just biome\n",
    );
    const missing = codes(root);
    expect(missing).toContain("unit-ci-missing:scripts/tool_test.ts");
    expect(missing).not.toContain("unit-local-missing:scripts/tool_test.ts");
  });

  test("Python imports are parsed without executing code and uncertain binding fails closed", () => {
    const root = fixture();
    write(
      root,
      "scripts/tool_test.py",
      "import unittest as unit\nunit.TestCase = object\nraise RuntimeError('must not execute')\nclass TestValue(unit.TestCase):\n    pass\n",
    );
    expect(codes(root)).toContain("python-unit-classification-unknown:scripts/tool_test.py");
  });
}
