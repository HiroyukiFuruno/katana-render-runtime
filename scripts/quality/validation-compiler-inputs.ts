import { expect, spyOn, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { typeScriptToolBinding } from "./owned-type-projects";
import { auxiliaryTypeFixture } from "./validation-auxiliary-project";
import { actualCompilerToolRequest } from "./validation-compiler-authority";

export function validationCompilerInputs(): void {
  test("TypeScript tool rejects another repository and symlinked compiler path", () => {
    const { root, request } = actualCompilerToolRequest();
    expect(typeScriptToolBinding(auxiliaryTypeFixture().root)(request)).toBeUndefined();
    const stat = fs.lstatSync(path.join(root, "node_modules/typescript/package.json"));
    stat.isSymbolicLink = () => true;
    const read = spyOn(fs, "lstatSync").mockReturnValueOnce(stat);
    try {
      expect(() => typeScriptToolBinding(root)(request)).toThrow("source path contains symlink");
    } finally {
      read.mockRestore();
    }
  });

  test("TypeScript tool rejects changed running Bun bytes", () => {
    const { root, request } = actualCompilerToolRequest();
    const resolve = typeScriptToolBinding(root);
    const binding = resolve(request);
    if (!binding) throw new Error("actual TypeScript tool binding missing");
    const buffers = binding.inputPins.map((pin) => fs.readFileSync(pin.physicalPath));
    const runtime = fs.readFileSync(binding.runtime.path);
    const read = spyOn(fs, "readFileSync");
    for (const buffer of buffers) read.mockReturnValueOnce(buffer);
    read.mockReturnValueOnce(Buffer.concat([runtime, Buffer.from("\n")]));
    try {
      expect(() => resolve(request)).toThrow("TypeScript Bun runtime changed");
    } finally {
      read.mockRestore();
    }
  });

  test("TypeScript tool pins owner lock before parsing its registry identity", () => {
    const { root, request } = actualCompilerToolRequest();
    const resolve = typeScriptToolBinding(root);
    const originalRead = fs.readFileSync;
    let parsed = false;
    const read = spyOn(fs, "readFileSync").mockImplementation(
      new Proxy(originalRead, {
        apply(target, receiver: unknown, args: unknown[]) {
          const bytes: unknown = Reflect.apply(target, receiver, args);
          if (typeof bytes !== "string" && !Buffer.isBuffer(bytes))
            throw new Error("unexpected compiler fixture read result");
          if (String(args[0]) !== path.join(root, "bun.lock")) return bytes;
          if (typeof bytes === "string") {
            parsed = true;
            return bytes;
          }
          return parsed ? Buffer.concat([bytes, Buffer.from("\n")]) : bytes;
        },
      }),
    );
    try {
      expect(() => resolve(request)).toThrow("TypeScript compiler input changed: bun.lock");
    } finally {
      read.mockRestore();
    }
  });
}
