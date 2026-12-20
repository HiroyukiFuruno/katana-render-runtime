import { expect, spyOn, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { type ExternalToolRequest, sourceCode } from "../html/harness-contract-graph";
import { changedCompilerInputRead } from "./compiler-input-test-helper";
import {
  javaScriptTypeReader,
  queryTypeProject,
  strictJavaScriptProject,
  typeScriptToolBinding,
  typeScriptToolInspectionScope,
} from "./owned-type-projects";
import { auxiliaryStrictOptions, auxiliaryTypeFixture } from "./validation-auxiliary-project";
import { write, writeJson } from "./validation-fixture-writer";

export function actualCompilerToolRequest(): { root: string; request: ExternalToolRequest } {
  const root = path.resolve(import.meta.dir, "../..");
  const caller = "scripts/quality/owned-type-projects.ts";
  let request: ExternalToolRequest | undefined;
  sourceCode(fs.readFileSync(path.join(root, caller), "utf8"), {
    name: caller,
    read: (name) => fs.readFileSync(path.join(root, name), "utf8"),
    resolveExternalTool: (current) => {
      request = current;
      return undefined;
    },
    onExternalToolBinding: () => {
      throw new Error("unbound request probe produced a tool binding");
    },
  });
  if (!request) throw new Error("actual TypeScript bootstrap route was not recognized");
  return { root, request };
}

export function compilerCaptureReads(root: string, request: ExternalToolRequest) {
  const binding = typeScriptToolBinding(root)(request);
  if (!binding) throw new Error("actual TypeScript tool binding missing");
  const names = [
    ...binding.inputPins.map((pin) => pin.name),
    "node_modules/typescript/package.json",
    `node_modules/@typescript/typescript-${process.platform}-${process.arch}/package.json`,
    "package.json",
    "bun.lock",
  ];
  return { binding, names, buffers: names.map((name) => fs.readFileSync(path.join(root, name))) };
}
export function validationCompilerAuthority(): void {
  test("official compiler transport preserves spaced scalar paths and exact project membership", () => {
    const fixture = auxiliaryTypeFixture();
    const name = "scripts/spaced profile.json";
    writeJson(fixture.root, name, {
      compilerOptions: auxiliaryStrictOptions,
      files: ["helper.js"],
    });
    const selected = queryTypeProject(fixture.root, name);
    expect([...selected.files]).toEqual(["scripts/helper.js"]);
    expect(selected.authorities).toEqual([name]);
    expect(strictJavaScriptProject(selected.options)).toBe(true);
    expect(process.cwd()).toBe(path.resolve(import.meta.dir, "../.."));
  });

  test.each(["missing", "poison"])("official compiler transport rejects %s config", (kind) => {
    const fixture = auxiliaryTypeFixture();
    const name = `scripts/${kind}.json`;
    if (kind === "poison") write(fixture.root, name, '{"compilerOptions":');
    expect(() => queryTypeProject(fixture.root, name)).toThrow();
  });

  test("auxiliary TypeScript snapshot rejects changed official bootstrap bytes", () => {
    const fixture = auxiliaryTypeFixture();
    const typed = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
    expect(typed("scripts/helper.js")).toBe(true);
    const compiler = path.resolve(import.meta.dir, "../../node_modules/typescript");
    const buffers = ["package.json", "bin/tsc", "lib/tsc.js"].map((name) =>
      fs.readFileSync(path.join(compiler, name)),
    );
    // 実依存ファイルを変更せず、既存byte再照合の読取境界だけを置換する単体試験。
    const read = spyOn(fs, "readFileSync")
      .mockReturnValueOnce(buffers[0] ?? Buffer.alloc(0))
      .mockReturnValueOnce(buffers[1] ?? Buffer.alloc(0))
      .mockReturnValueOnce(Buffer.concat([buffers[2] ?? Buffer.alloc(0), Buffer.from("\n")]));
    try {
      expect(() => typed("scripts/helper.js")).toThrow(
        "TypeScript compiler input changed: node_modules/typescript/lib/tsc.js",
      );
    } finally {
      read.mockRestore();
    }
  });

  test("actual official compiler is separately bound as observed tool pins", () => {
    const { root, request } = actualCompilerToolRequest();
    const resolve = typeScriptToolBinding(root);
    const binding = resolve(request);
    expect(binding).toBeDefined();
    expect(binding?.verification).toBe("observed-local-pins");
    expect(binding?.artifactVerified).toBe(false);
    expect(binding?.packageVersion).toBe("7.1.2");
    expect(binding?.inputPins.map((pin) => pin.name)).toContain(
      "node_modules/typescript/lib/tsc.js",
    );
    expect(binding?.lockIdentities.every((identity) => identity.defaultRegistry)).toBe(true);
    if (!binding) throw new Error("actual TypeScript tool binding missing");
    binding.runtime.sha256 = "0".repeat(64);
    binding.lockIdentities.splice(0);
    binding.inputPins.splice(0);
    expect(resolve(request)?.runtime.sha256).not.toBe(binding.runtime.sha256);
    expect(resolve(request)?.lockIdentities).toHaveLength(2);
  });

  test("inspection compiler scope rechecks pins after the graph closes", () => {
    const { root, request } = actualCompilerToolRequest();
    const scope = typeScriptToolInspectionScope(root);
    const binding = scope.resolve(request);
    if (!binding) throw new Error("inspection TypeScript tool binding missing");
    const firstPin = binding.inputPins[0];
    if (!firstPin) throw new Error("inspection TypeScript compiler pin missing");
    const expectedSha = firstPin.sha256;
    firstPin.sha256 = "0".repeat(64);
    expect(scope.resolve(request)?.inputPins[0]?.sha256).toBe(expectedSha);
    scope.verify();

    const read = changedCompilerInputRead(root, spyOn);
    try {
      expect(() => scope.verify()).toThrow(
        "TypeScript compiler input changed: node_modules/typescript/lib/tsc.js",
      );
    } finally {
      read.mockRestore();
    }
  });
}
