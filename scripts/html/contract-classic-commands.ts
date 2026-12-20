import { expect, test } from "bun:test";
import {
  classicFactsReferences,
  classicFactsSource,
  classicJustfile,
} from "./contract-classic-fixtures";
import { guardedFactsRecipeVerified, sourceCode } from "./harness-contract-graph";

export function contractClassicCommands(): void {
  test("recognizes the actual root-only Classic facts caller and guarded two-root recipe", () => {
    expect(classicFactsReferences()).not.toContain("!unresolved-executable");
    expect(guardedFactsRecipeVerified(classicJustfile, "mermaid-classic-script-facts")).toBe(true);
    expect(
      sourceCode(classicFactsSource, {
        name: "scripts/runtime-bundles/unknown.ts",
        read: () => undefined,
      }),
    ).toContain("!unresolved-executable");
    expect(classicFactsReferences(classicFactsSource, classicJustfile, false)).toContain(
      "!unresolved-executable",
    );
  });

  test.each([
    [
      "source root used for compilation",
      "repositoryRoot, actualSourceRoot]",
      "actualSourceRoot, actualSourceRoot]",
    ],
    ["wrong cwd", "cwd: repositoryRoot", "cwd: actualSourceRoot"],
    ["wrong recipe", '"mermaid-classic-script-facts"', '"native-width-hash-facts"'],
    [
      "uncanonical repository",
      'fs.realpathSync(path.resolve(import.meta.dir, "../.."))',
      'path.resolve(import.meta.dir, "../..")',
    ],
    [
      "wrong repository path",
      'path.resolve(import.meta.dir, "../..")',
      'path.resolve(import.meta.dir, "..")',
    ],
    [
      "wrong data canonicalization",
      "fs.realpathSync(sourceRoot)",
      "fs.realpathSync(repositoryRoot)",
    ],
    [
      "shadow Bun",
      "inspectRustClassicScriptFacts(sourceRoot: string)",
      "inspectRustClassicScriptFacts(sourceRoot: string, Bun: unknown)",
    ],
    [
      "shadow filesystem",
      "inspectRustClassicScriptFacts(sourceRoot: string)",
      "inspectRustClassicScriptFacts(sourceRoot: string, fs: unknown)",
    ],
    [
      "shadow path",
      "inspectRustClassicScriptFacts(sourceRoot: string)",
      "inspectRustClassicScriptFacts(sourceRoot: string, path: unknown)",
    ],
    ["early return", "  const child =", "  return {} as RustClassicScriptFacts;\n  const child ="],
    ["early throw", "  const child =", '  throw new Error("dead spawn");\n  const child ='],
    ["dead nested spawn", "const child = Bun.spawnSync(", "const child = false && Bun.spawnSync("],
    ["extra spawn", "  const stdout =", "  Bun.spawnSync([unknown]);\n  const stdout ="],
    [
      "physical precheck replaced",
      "const before = physicalInputs(actualSourceRoot)",
      "const before = unknownPhysicalInputs(actualSourceRoot)",
    ],
    [
      "physical postcheck replaced",
      "const after = physicalInputs(actualSourceRoot)",
      "const after = before",
    ],
    [
      "unknown schema initializer",
      "const rangeSchema = z.strictObject",
      "const rangeSchema = unknownCallback",
    ],
    [
      "unknown entry initializer",
      'scriptEntry("mermaid.min.js", "bundle")',
      'unknownCallback("mermaid.min.js", "bundle")',
    ],
    ["wrong physical helper import", '"./runtime-unused-origin"', '"./unreviewed-origin"'],
    [
      "postcheck termination",
      "  const after =",
      "  return Object.freeze(report);\n  const after =",
    ],
    ["wrong report validator", "validateOutput(value, before)", "unknownValidator(value, before)"],
    [
      "hash comparison removed",
      "after.get(relative)?.sha256 !== before.get(relative)?.sha256",
      "false",
    ],
    ["inventory truncated", '  "Cargo.lock",', ""],
    [
      "physical callback terminal",
      "const absolute = path.join(root, relative);",
      'throw new Error("dead precheck");\n      const absolute = path.join(root, relative);',
    ],
    [
      "reader moved into callback",
      "export function inspectRustClassicScriptFacts",
      "function unknownReader",
    ],
    [
      "module global filesystem mutation",
      "export const RUST_CLASSIC_INPUT_PATHS",
      "fs.realpathSync = replacement;\nexport const RUST_CLASSIC_INPUT_PATHS",
    ],
    [
      "unknown callback before reader",
      "const RUST_CLASSIC_INPUT_PATHS",
      "const interrupted = unknownCallback();\nconst RUST_CLASSIC_INPUT_PATHS",
    ],
  ])("Classic facts route rejects %s", (_label, before, after) => {
    expect(classicFactsSource).toContain(before);
    const changed = classicFactsSource.replace(before, after);
    expect(changed).not.toBe(classicFactsSource);
    expect(classicFactsReferences()).not.toContain("!unresolved-executable");
    expect(classicFactsReferences(changed)).toContain("!unresolved-executable");
  });

  test.each([
    [
      "undefined guarded build",
      'CARGO_BUILD := "python3 " + quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py") + " --retain-build-profile debug -- " + CARGO',
      "",
    ],
    ["unguarded build", "{{CARGO_BUILD}} build --locked", "{{CARGO}} build --locked"],
    ["compile data root", 'quote(root + "/target")', 'quote(source_root + "/target")'],
    ["wrong Classic mode", "run {{quote(root)}} classic", "run {{quote(root)}} native-width"],
    ["unquoted data root", "classic {{quote(source_root)}}", "classic {{source_root}}"],
    [
      "wrong Classic header",
      "mermaid-classic-script-facts root=REPO_ROOT source_root=REPO_ROOT:",
      "mermaid-classic-script-facts root=REPO_ROOT:",
    ],
  ])("Classic facts recipe rejects %s", (_label, before, after) => {
    expect(classicJustfile).toContain(before);
    const changed = classicJustfile.replaceAll(before, after);
    expect(classicFactsReferences()).not.toContain("!unresolved-executable");
    expect(guardedFactsRecipeVerified(changed, "mermaid-classic-script-facts")).toBe(false);
    expect(classicFactsReferences(classicFactsSource, changed)).toContain("!unresolved-executable");
  });
}
