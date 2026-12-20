import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { add, type ContractContext, relative } from "./owned-context";
import {
  BROWSER_REFERENCE_HELPERS,
  BROWSER_REFERENCE_HOST,
  BROWSER_REFERENCE_LEAF,
  BROWSER_REFERENCE_PROFILE,
} from "./owned-input-paths";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";

function browserReferenceCompilerSource(
  context: ContractContext,
  file: string,
  nativeLib: string,
  expected: ReadonlySet<string>,
): { kind: "library" | "owned"; name: string; pin: string } {
  if (!path.isAbsolute(file)) throw new Error("nonphysical compiler input");
  if (path.relative(nativeLib, path.dirname(file)) === "") {
    const name = path.basename(file);
    // ES2024の標準型だけを受け入れ、DOM/Bun等の外部型へ拡張しない。
    if (
      !/^lib\.(?:es(?:5|20(?:1[5-9]|2[0-4]))(?:\.[a-z0-9.]+)?|decorators(?:\.legacy)?)\.d\.ts$/.test(
        name,
      )
    )
      throw new Error(`unexpected compiler library: ${name}`);
    if (
      path.relative(fs.realpathSync(file), path.resolve(file)) !== "" ||
      !fs.lstatSync(file).isFile()
    )
      throw new Error("unsafe compiler library");
    return { kind: "library", name, pin: `${file}\0${sha(fs.readFileSync(file, "utf8"))}\n` };
  }
  const name = relative(context.root, file);
  if (!expected.has(name)) throw new Error(`unexpected owned compiler input: ${name}`);
  return { kind: "owned", name, pin: `${name}\0${sha(context.read(name))}\n` };
}

export function browserReferenceClosure(context: ContractContext): {
  compiledOwnedSources: string[];
  compilerLibraryCount: number;
  closureVerified: boolean;
  inputDigest: string | null;
} {
  try {
    const files = execFileSync(
      "bunx",
      [
        "--no-install",
        "tsc",
        "--listFilesOnly",
        "--project",
        safeFile(context.root, BROWSER_REFERENCE_PROFILE),
      ],
      {
        cwd: path.resolve(import.meta.dir, "../.."),
        encoding: "utf8",
      },
    )
      .trim()
      .split(/\r?\n/);
    const nativeLib = path.resolve(
      import.meta.dir,
      "../../node_modules/@typescript",
      `typescript-${process.platform}-${process.arch}`,
      "lib",
    );
    const expected = new Set([
      ...BROWSER_REFERENCE_HELPERS,
      BROWSER_REFERENCE_HOST,
      BROWSER_REFERENCE_LEAF,
    ]);
    const inputs = files.map((file) =>
      browserReferenceCompilerSource(context, file, nativeLib, expected),
    );
    const owned = new Set(inputs.filter((row) => row.kind === "owned").map((row) => row.name));
    const libs = new Set(inputs.filter((row) => row.kind === "library").map((row) => row.name));
    return {
      compiledOwnedSources: [...owned].sort(),
      compilerLibraryCount: libs.size,
      closureVerified:
        owned.size === expected.size &&
        [...expected].every((name) => owned.has(name)) &&
        libs.size === 69,
      inputDigest: sha(inputs.map((row) => row.pin).join("")),
    };
  } catch (error) {
    add(
      context,
      "browser-reference-closure-unverified",
      BROWSER_REFERENCE_PROFILE,
      error instanceof Error ? error.message : String(error),
    );
    return {
      compiledOwnedSources: [],
      compilerLibraryCount: 0,
      closureVerified: false,
      inputDigest: null,
    };
  }
}
