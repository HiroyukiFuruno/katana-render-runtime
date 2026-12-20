import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import {
  MATHJAX_DECL_PROFILE,
  MATHJAX_RUNTIME,
  MATHJAX_TYPE_PROFILE,
} from "./mathjax-declaration-contract";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { javaScriptTypeReader } from "./owned-type-projects";
import { writeJson } from "./validation-fixture-writer";
import { mathJaxFixture, mutateMathJaxOptions } from "./validation-mathjax-config";

export function mathJaxJavaScriptReader(root: string) {
  const pkg = z
    .object({ scripts: z.record(z.string(), z.string()) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  const tracked = new Set(readOwnedRepositoryIndex(root).tracked);
  return javaScriptTypeReader(root, pkg, tracked);
}
export function validationMathjaxReader(): void {
  test("MathJax auxiliary reader admits the actual reviewed runtime with ordinary strict coverage", () => {
    expect(mathJaxJavaScriptReader(path.resolve(import.meta.dir, "../.."))(MATHJAX_RUNTIME)).toBe(
      true,
    );
  });

  test("MathJax auxiliary reader admits the complete paired-profile fixture", () => {
    const root = mathJaxFixture();
    expect(mathJaxJavaScriptReader(root)(MATHJAX_RUNTIME)).toBe(true);
  });

  test.each([
    "consumer-missing",
    "companion-missing",
    "consumer-noCheck",
    "consumer-default-skip",
    "companion-skip",
  ])("MathJax auxiliary reader rejects %s", (kind) => {
    const root = mathJaxFixture();
    if (kind.endsWith("missing")) {
      const pkg = z
        .object({
          scripts: z.record(z.string(), z.string()),
          devDependencies: z.record(z.string(), z.string()),
        })
        .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
      const missing = kind === "consumer-missing" ? MATHJAX_TYPE_PROFILE : MATHJAX_DECL_PROFILE;
      expect(pkg.scripts.typecheck).toContain(` && tsc --noEmit -p ${missing}`);
      pkg.scripts.typecheck =
        pkg.scripts.typecheck?.replace(` && tsc --noEmit -p ${missing}`, "") ?? "";
      writeJson(root, "package.json", pkg);
    } else if (kind === "companion-skip")
      mutateMathJaxOptions(root, MATHJAX_DECL_PROFILE, { skipLibCheck: true });
    else
      mutateMathJaxOptions(root, MATHJAX_TYPE_PROFILE, {
        [kind === "consumer-noCheck" ? "noCheck" : "skipDefaultLibCheck"]: true,
      });
    expect(mathJaxJavaScriptReader(root)(MATHJAX_RUNTIME)).toBe(false);
  });
}
