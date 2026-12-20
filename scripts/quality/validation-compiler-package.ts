import { expect, spyOn, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { typeScriptToolBinding } from "./owned-type-projects";
import { actualCompilerToolRequest, compilerCaptureReads } from "./validation-compiler-authority";

function unknownToolIdentity(kind: string) {
  const { root, request } = actualCompilerToolRequest();
  const nativePackage = `node_modules/@typescript/typescript-${process.platform}-${process.arch}/package.json`;
  const { names, buffers } = compilerCaptureReads(root, request);
  const pkg = z
    .object({ devDependencies: z.record(z.string(), z.string()) })
    .passthrough()
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  const lock = z
    .object({
      workspaces: z
        .object({
          "": z.object({ devDependencies: z.record(z.string(), z.string()) }).passthrough(),
        })
        .passthrough(),
      packages: z.record(z.string(), z.array(z.unknown())),
    })
    .passthrough()
    .parse(Bun.JSONC.parse(fs.readFileSync(path.join(root, "bun.lock"), "utf8")));
  if (kind === "dependency") pkg.devDependencies.typescript = "7.0.3";
  else if (kind === "workspace dependency")
    lock.workspaces[""].devDependencies.typescript = "7.0.3";
  else if (kind.startsWith("native ")) {
    const native = z
      .object({ version: z.string(), os: z.array(z.string()) })
      .passthrough()
      .parse(JSON.parse(fs.readFileSync(path.join(root, nativePackage), "utf8")));
    if (kind === "native version") native.version = "7.0.3";
    else native.os = ["unknown"];
    const bytes = Buffer.from(JSON.stringify(native));
    names.forEach((name, index) => {
      if (name === nativePackage) buffers[index] = bytes;
    });
  } else {
    const selected = lock.packages[`@typescript/typescript-${process.platform}-${process.arch}`];
    if (!selected) throw new Error("actual native lock fixture missing");
    selected[kind === "registry" ? 1 : 3] =
      kind === "registry" ? "https://unknown.invalid" : `sha512-${"A".repeat(86)}==`;
  }
  return { root, request, names, buffers, pkg, lock };
}

export function validationCompilerPackage(): void {
  test.each(["caller", "target", "callerSourceSha256", "callerAstSha256", "swcVersion"])(
    "TypeScript tool rejects unknown %s without accepting another route",
    (field) => {
      const { root, request } = actualCompilerToolRequest();
      const resolve = typeScriptToolBinding(root);
      expect(resolve(request)).toBeDefined();
      expect(resolve({ ...request, [field]: "unknown" })).toBeUndefined();
    },
  );

  test.each([
    "node_modules/typescript/bin/tsc",
    "node_modules/typescript/lib/tsc.js",
    "node_modules/typescript/lib/getExePath.js",
    `node_modules/@typescript/typescript-${process.platform}-${process.arch}/package.json`,
    `node_modules/@typescript/typescript-${process.platform}-${process.arch}/lib/tsc${process.platform === "win32" ? ".exe" : ""}`,
    "package.json",
    "bun.lock",
    "scripts/quality/owned-type-projects.ts",
  ])("TypeScript tool snapshot rejects changed bytes at %s", (name) => {
    const { root, request } = actualCompilerToolRequest();
    const resolve = typeScriptToolBinding(root);
    const binding = resolve(request);
    if (!binding) throw new Error("actual TypeScript tool binding missing");
    const buffers = binding.inputPins.map((pin) => fs.readFileSync(pin.physicalPath));
    const read = spyOn(fs, "readFileSync");
    binding.inputPins.forEach((pin, index) => {
      const buffer = buffers[index];
      if (!buffer) throw new Error("compiler input fixture bytes missing");
      read.mockReturnValueOnce(
        pin.name === name ? Buffer.concat([buffer, Buffer.from("\n")]) : buffer,
      );
    });
    try {
      expect(() => resolve(request)).toThrow(`TypeScript compiler input changed: ${name}`);
    } finally {
      read.mockRestore();
    }
  });

  test.each([
    "dependency",
    "workspace dependency",
    "registry",
    "integrity",
    "native version",
    "native platform",
  ])("TypeScript tool rejects initial unknown %s identity", (kind) => {
    const { root, request, names, buffers, pkg, lock } = unknownToolIdentity(kind);
    const resolve = typeScriptToolBinding(root);
    const read = spyOn(fs, "readFileSync");
    buffers.forEach((buffer, index) => {
      read.mockReturnValueOnce(
        names[index] === "package.json"
          ? Buffer.from(JSON.stringify(pkg))
          : names[index] === "bun.lock"
            ? Buffer.from(JSON.stringify(lock))
            : buffer,
      );
    });
    try {
      expect(() => resolve(request)).toThrow();
    } finally {
      read.mockRestore();
    }
  });
}
