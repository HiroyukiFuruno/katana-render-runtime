import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import {
  browserReferenceDirectory,
  browserReferenceFixture,
  browserReferenceHelpers,
  browserReferenceHost,
  browserReferenceIssue,
  browserReferenceProfile,
} from "./validation-browser-profile";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { mutateMathJaxOptions } from "./validation-mathjax-config";

export function validationBrowserInputs(): void {
  test.each([
    [
      "scripts/mermaid/official-renderer-i18n.ts",
      '"svg_transform_bounds.js",\n  "dom_text_metrics.js",\n  "svg_bounds_attrs.js",',
      '"dom_text_metrics.js",\n  "svg_transform_bounds.js",\n  "svg_bounds_attrs.js",',
    ],
    [
      "scripts/mermaid/official-renderer.ts",
      "await page.addScriptTag({ path: this.options.mermaidZenumlJs });",
      "await page.addScriptTag({ path: MermaidRuntimeScripts.zenumlBridgePath() });",
    ],
    [
      `${browserReferenceDirectory}/dom_text_metrics.js`,
      "KATANA_ASCII_TEXT_WIDTHS",
      "UNREVIEWED_ASCII_TEXT_WIDTHS",
    ],
  ] as const)(
    "browser reference source guard rejects provider/caller drift: %s",
    (name, original, changed) => {
      const root = browserReferenceFixture();
      const file = path.join(root, name);
      const source = fs.readFileSync(file, "utf8");
      expect(source).toContain(original);
      write(root, name, source.replace(original, changed));
      browserReferenceIssue(root, "browser-reference-consumer-unverified");
    },
  );

  test("browser reference dedicated profile cannot fall back to generic JS coverage", () => {
    const root = browserReferenceFixture();
    const pkg = z
      .looseObject({ scripts: z.record(z.string(), z.string()) })
      .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
    pkg.scripts.typecheck =
      pkg.scripts.typecheck?.replace(` && tsc --noEmit -p ${browserReferenceProfile}`, "") ?? "";
    writeJson(root, "package.json", pkg);
    writeJson(root, "tsconfig.json", {
      compilerOptions: {
        strict: true,
        noUnusedLocals: true,
        noUnusedParameters: true,
        useUnknownInCatchVariables: true,
        allowJs: true,
        checkJs: true,
      },
      include: ["scripts/**/*.ts", "scripts/**/*.js", "crates/**/*.js"],
    });
    browserReferenceIssue(root, "browser-reference-type-profile-unverified");
  });

  test.each([
    ["lib", ["ES2024", "DOM"]],
    ["types", ["bun"]],
    ["strict", false],
    ["checkJs", false],
    ["noUnusedLocals", false],
    ["useUnknownInCatchVariables", false],
    ["noUncheckedIndexedAccess", false],
    ["skipLibCheck", true],
    ["skipDefaultLibCheck", true],
  ] as const)("browser reference dedicated profile rejects %s weakening", (name, value) => {
    const root = browserReferenceFixture();
    mutateMathJaxOptions(root, browserReferenceProfile, { [name]: value });
    browserReferenceIssue(root, "browser-reference-type-profile-unverified");
  });

  test.each(["extra-owned", "DOM"] as const)(
    "browser reference actual compiler closure rejects %s",
    (kind) => {
      const root = browserReferenceFixture();
      if (kind === "DOM")
        write(
          root,
          browserReferenceHost,
          `/// <reference lib="dom" />\n${fs.readFileSync(path.join(root, browserReferenceHost), "utf8")}`,
        );
      else {
        const helper = browserReferenceHelpers.find((name) =>
          name.endsWith("mermaid_zenuml_bridge.js"),
        );
        if (!helper) throw new Error("bridge fixture missing");
        write(
          root,
          helper,
          `${fs.readFileSync(path.join(root, helper), "utf8")}\n/** @type {import("./unreviewed-types").Unexpected} */ const extra = {};\n`,
        );
        write(
          root,
          `${browserReferenceDirectory}/unreviewed-types.d.ts`,
          "export interface Unexpected {}\n",
        );
        track(root);
      }
      browserReferenceIssue(root, "browser-reference-closure-unverified");
    },
  );
}
