import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { parseSync } from "@swc/core";
import { minify } from "terser";
import { z } from "zod";
import {
  MATHJAX_DECL_PROFILE,
  MATHJAX_PROVENANCE,
  MATHJAX_TYPE_PROFILE,
} from "../quality/mathjax-declaration-contract";
import { compileStrictProject, root } from "./bundle-compiler-fixture";
import { mathJaxHost, mathJaxOriginalBody, mathJaxRuntime } from "./bundle-mathjax-fixture";
import { sourceMapInputSchema } from "./mathjax-module-schema";
import { terserReservedRuntimeEntryNames } from "./runtime-entry-names";

test("MathJax reviewed annotations preserve original runtime operations and actual minified fragment bytes", async () => {
  const source = fs.readFileSync(mathJaxRuntime, "utf8");
  const provenance = z
    .object({ owned: z.object({ runtimeSHA256: z.string() }) })
    .parse(JSON.parse(fs.readFileSync(path.join(root, MATHJAX_PROVENANCE), "utf8")));
  expect(createHash("sha256").update(source).digest("hex")).toBe(provenance.owned.runtimeSHA256);
  const original = mathJaxOriginalBody();
  const operations = JSON.stringify(
    parseSync(original, { syntax: "ecmascript" }),
    (key: string, value: unknown) =>
      ["span", "ctxt", "bodyCtxt"].includes(key) ? undefined : value,
  );
  expect(createHash("sha256").update(operations).digest("hex")).toBe(
    "86c65396e7cde72415d19305ec0a8e7d95cea46655a1c7f45a77b010f12dd2c4",
  );
  for (const mangle of [false, true]) {
    const options = {
      compress: { passes: 2, toplevel: true },
      format: { comments: false },
      keep_classnames: true,
      keep_fnames: true,
      mangle: mangle ? { reserved: terserReservedRuntimeEntryNames(), toplevel: true } : false,
      module: false,
      sourceMap: false,
      toplevel: true,
    };
    const restored = await minify(original, options);
    const after = await minify(source, options);
    expect(restored.code).toBeDefined();
    expect(after.code).toBe(restored.code);
    if (after.code === undefined) throw new Error("MathJax minifier output missing");
    expect(createHash("sha256").update(after.code).digest("hex")).toBe(
      mangle
        ? "736818570e10e57fc1956b7f272de8e1ac36c59799492a8b82f251b3ee6d1b78"
        : "4b31fe2ccef781731f6793111983141046894eb2a058e011523dbb008d7c59cd",
    );
  }
});

test("MathJax actual source rejects owned ABI, library, unknown and DOM misuse under strict compiler", () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "krr-mathjax-types-"));
  const before = fs.readFileSync(mathJaxRuntime);
  try {
    const input = path.join(directory, "input.ts");
    const project = path.join(directory, "tsconfig.json");
    fs.writeFileSync(
      project,
      JSON.stringify({
        extends: path.join(root, MATHJAX_TYPE_PROFILE),
        files: [mathJaxRuntime, mathJaxHost, input],
      }),
    );
    const lite = path
      .join(root, "node_modules/@mathjax/src/mjs/adaptors/liteAdaptor.js")
      .replaceAll(path.sep, "/");
    const cases = [
      [
        true,
        "",
        'globalThis.katanaRunMathJaxRuntime({source:"x", display:false, text:"#000", darkMode:false});',
      ],
      [
        false,
        "TS2322",
        'globalThis.katanaRunMathJaxRuntime({source:"x", display:"true", text:"#000", darkMode:false});',
      ],
      [
        false,
        "TS2741",
        'globalThis.katanaRunMathJaxRuntime({source:"x", display:false, text:"#000"});',
      ],
      [
        false,
        "TS2345",
        `import {liteAdaptor} from ${JSON.stringify(lite)}; liteAdaptor().outerHTML("svg");`,
      ],
      [false, "TS2304", "document.body; window.location;"],
      [false, "TS7006", "export function implicit(value) { return value; }"],
      [false, "TS6133", "export {}; const unused = 1;"],
      [
        false,
        "TS18046",
        "export function unknownCatch() { try { throw 1; } catch (error) { return error.stack; } }",
      ],
      [
        false,
        "TS18046",
        "export function unknownStack() { const error: unknown = null; const stack = (error as {readonly stack?:unknown}).stack; return stack.toUpperCase(); }",
      ],
    ] as const;
    for (const [valid, diagnostic, source] of cases) {
      fs.writeFileSync(input, source);
      const result = compileStrictProject(project);
      expect(result.error).toBeUndefined();
      if (valid) expect(result.status).toBe(0);
      else {
        expect(result.status).not.toBe(0);
        expect(result.stdout).toContain(diagnostic);
      }
    }
    const poison = path.join(directory, "poison.d.ts");
    fs.writeFileSync(poison, "interface OwnedPoison { value: MissingOwnedType; }\n");
    for (const [profile, expected] of [
      [MATHJAX_TYPE_PROFILE, 0],
      [MATHJAX_DECL_PROFILE, 1],
    ] as const) {
      fs.writeFileSync(
        project,
        JSON.stringify({
          extends: path.join(root, profile),
          files:
            profile === MATHJAX_TYPE_PROFILE
              ? [mathJaxRuntime, mathJaxHost, poison]
              : [mathJaxHost, poison],
        }),
      );
      const result = compileStrictProject(project);
      expect(result.error).toBeUndefined();
      if (expected === 0) expect(result.status).toBe(0);
      else {
        expect(result.status).not.toBe(0);
        expect(result.stdout).toContain("TS2304");
      }
    }
  } finally {
    fs.rmSync(directory, { recursive: true });
  }
  expect(fs.readFileSync(mathJaxRuntime)).toEqual(before);
});

test("MathJax binds one Rollup output range and a scope entry per source", () => {
  const map: z.input<typeof sourceMapInputSchema> = {
    version: 3,
    file: "mathjax.js",
    mappings: "AAAA",
    names: [],
    sources: ["a.js", "b.js"],
    sourcesContent: ["a()", "b()"],
    ranges: ["A"],
    scopes: ["A", null],
  };
  expect(sourceMapInputSchema.parse(map)).toEqual(map);
  for (const patch of [
    { ranges: [] },
    { ranges: ["A", "B"] },
    { ranges: [false] },
    { scopes: [null] },
    { scopes: ["A", 1] },
    { scopes: undefined },
    { unknown: true },
  ])
    expect(sourceMapInputSchema.safeParse({ ...map, ...patch }).success).toBe(false);
});
