import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { preSplitRust } from "../runtime-bundles/pre-split-rust";
import {
  MATHJAX_ABI,
  MATHJAX_DECL_PROFILE,
  MATHJAX_PROVENANCE,
  MATHJAX_RUNTIME,
  MATHJAX_TYPE_PROFILE,
} from "./mathjax-declaration-contract";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { auxiliaryStrictOptions } from "./validation-auxiliary-project";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { fixture } from "./validation-template-copy";

export const mathJaxFixtureProvenance = z
  .object({
    declarations: z.array(z.object({ path: z.string() })),
  })
  .parse(
    JSON.parse(
      fs.readFileSync(path.join(import.meta.dir, "mathjax-declaration-provenance.json"), "utf8"),
    ),
  );

export function mathJaxFixture(): string {
  const root = fixture();
  const actual = path.resolve(import.meta.dir, "../..");
  writeJson(root, "tsconfig.json", {
    compilerOptions: auxiliaryStrictOptions,
    files: ["scripts/helper.js"],
  });
  for (const name of [
    MATHJAX_RUNTIME,
    MATHJAX_ABI,
    MATHJAX_TYPE_PROFILE,
    MATHJAX_DECL_PROFILE,
    MATHJAX_PROVENANCE,
    "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime.rs",
    "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
    "bun.lock",
    "node_modules/@mathjax/src/package.json",
    ...mathJaxFixtureProvenance.declarations.map((file) => file.path),
  ])
    write(
      root,
      name,
      name.endsWith(".rs") ? preSplitRust(name) : fs.readFileSync(path.join(actual, name), "utf8"),
    );
  const packagePath = path.join(root, "package.json");
  const pkg = z
    .object({
      scripts: z.record(z.string(), z.string()),
      devDependencies: z.record(z.string(), z.string()),
    })
    .parse(JSON.parse(fs.readFileSync(packagePath, "utf8")));
  pkg.scripts.typecheck += ` && tsc --noEmit -p ${MATHJAX_TYPE_PROFILE} && tsc --noEmit -p ${MATHJAX_DECL_PROFILE}`;
  writeJson(root, "package.json", pkg);
  const biome = z
    .object({ files: z.object({ includes: z.array(z.string()) }) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, "biome.json"), "utf8")));
  biome.files.includes.push(MATHJAX_RUNTIME, MATHJAX_ABI);
  writeJson(root, "biome.json", biome);
  track(root);
  return root;
}

export function mutateMathJaxOptions(
  root: string,
  profile: string,
  changes: Record<string, unknown>,
): void {
  const file = path.join(root, profile);
  const cfg = z
    .object({
      compilerOptions: z.record(z.string(), z.unknown()),
      files: z.array(z.string()).optional(),
    })
    .parse(JSON.parse(fs.readFileSync(file, "utf8")));
  Object.assign(cfg.compilerOptions, changes);
  writeJson(root, profile, cfg);
}
export function validationMathjaxConfig(): void {
  test("MathJax exact vendor closure retains ALL owned strict companion coverage", () => {
    const root = mathJaxFixture();
    const report = inspectOwnedValidationContract(root);
    expect(
      report.issues.filter(
        (issue) =>
          issue.code.startsWith("mathjax-") || issue.code === "type-project-declaration-skipping",
      ),
    ).toEqual([]);
    expect(
      report.issues.some(
        (issue) => issue.path === MATHJAX_ABI && issue.code === "typescript-type-unregistered",
      ),
    ).toBe(false);
  });

  test.each([
    ["unknown catch", { useUnknownInCatchVariables: false }],
    ["unused variables", { noUnusedLocals: false }],
    ["DOM leak", { lib: ["ES2024", "DOM"] }],
    ["ambient types leak", { types: ["node"] }],
    ["companion skipping", { skipLibCheck: true }],
  ] as const)("MathJax profile rejects %s weakening", (_name, changes) => {
    const root = mathJaxFixture();
    mutateMathJaxOptions(
      root,
      _name === "companion skipping" ? MATHJAX_DECL_PROFILE : MATHJAX_TYPE_PROFILE,
      changes,
    );
    expect(codes(root)).toContain(`mathjax-declaration-boundary-invalid:${MATHJAX_TYPE_PROFILE}`);
  });

  test.each([
    [
      "owned any annotation",
      MATHJAX_RUNTIME,
      (value: string) => value.replace("@param {string} output", "@param {any} output"),
    ],
    [
      "owned API escape",
      MATHJAX_RUNTIME,
      (value: string) => `${value}\nmathjax.context.window.unknownCall();\n`,
    ],
    [
      "owned ABI poison",
      MATHJAX_ABI,
      (value: string) => `${value}\ninterface OwnedPoison { value: MissingOwnedType; }\n`,
    ],
    ["self rewritten provenance", MATHJAX_PROVENANCE, (value: string) => `${value} `],
    [
      "Rust request route changed",
      "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime.rs",
      (value: string) => `${value}\n// changed request route\n`,
    ],
    [
      "Rust script route changed",
      "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime_scripts.rs",
      (value: string) => `${value}\n// changed script route\n`,
    ],
    [
      "vendor declaration changed",
      mathJaxFixtureProvenance.declarations[0]?.path ?? "",
      (value: string) => `${value}\n// changed vendor\n`,
    ],
  ] as const)("MathJax boundary rejects %s", (_name, name, mutate) => {
    const root = mathJaxFixture();
    expect(name).not.toBe("");
    write(root, name, mutate(fs.readFileSync(path.join(root, name), "utf8")));
    expect(codes(root)).toContain(`mathjax-declaration-boundary-invalid:${MATHJAX_TYPE_PROFILE}`);
  });
}
