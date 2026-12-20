import { expect, test } from "bun:test";
import { classicJustfile } from "./contract-classic-fixtures";
import {
  mathjaxFactsReferences,
  mathjaxFactsSource,
  mathjaxInputs,
} from "./contract-mathjax-fixtures";
import { guardedFactsRecipeVerified } from "./harness-contract-graph";

export function contractMetadataReaders(): void {
  test.each([
    [
      "mathjax-source-files",
      "function safeRelative",
      "fs.readFileSync = replacement; function safeRelative",
    ],
    [
      "mathjax-source-files",
      "function safeRelative",
      "globalThis.fs = replacement; function safeRelative",
    ],
    ["mathjax-source-files", "fs.lstatSync(current).isSymbolicLink()", "false"],
    ["mathjax-source-files", "fs.readFileSync(safeRelative(root, name))", "fs.readFileSync(name)"],
    ["mathjax-owned-diagnostics", "pin.sha256 === source.sourceSha256", "true"],
  ])("split MathJax input rejects drift in %s at %s", (file, before, after) => {
    const name = `scripts/runtime-bundles/${file}.ts`;
    const inputs = new Map(mathjaxInputs);
    const source = inputs.get(name);
    if (!source?.includes(before)) throw new Error(`missing mutation: ${before}`);
    inputs.set(name, source.replace(before, after));
    expect(mathjaxFactsReferences(undefined, undefined, inputs)).toContain(
      "!unresolved-executable",
    );
    inputs.delete(name);
    expect(mathjaxFactsReferences(undefined, undefined, inputs)).toContain(
      "!unresolved-executable",
    );
  });
  test.each([
    [
      "global Bun replacement",
      "const MATHJAX_RUST_FACTS_SCHEMA",
      "globalThis.Bun = replacement;\nconst MATHJAX_RUST_FACTS_SCHEMA",
    ],
    [
      "shared read helper input removed",
      '  "crates/katana-render-runtime/src/markdown/runtime_assets.rs",\n',
      "",
    ],
    [
      "shared read helper input substituted",
      '"crates/katana-render-runtime/src/markdown/runtime_assets.rs"',
      '"crates/katana-render-runtime/src/markdown/other_assets.rs"',
    ],
    [
      "caller repository replaced by source data",
      "fs.realpathSync(root)",
      "fs.realpathSync(sourceRoot)",
    ],
    [
      "two-root argv substituted",
      '"mathjax-consumer-facts", repositoryRoot]',
      '"mathjax-consumer-facts", repositoryRoot, root]',
    ],
    ["wrong cwd", "cwd: repositoryRoot", "cwd: root"],
    [
      "shadow Bun",
      "inspectMathJaxRustFacts(root: string)",
      "inspectMathJaxRustFacts(root: string, Bun: unknown)",
    ],
    [
      "shadow filesystem",
      "inspectMathJaxRustFacts(root: string)",
      "inspectMathJaxRustFacts(root: string, fs: unknown)",
    ],
    ["wrong path import", 'from "node:path"', 'from "./unreviewed-path"'],
    [
      "path mutator alias",
      "const MATHJAX_RUST_FACTS_SCHEMA",
      "const pathAlias = path; pathAlias.resolve = replacement;\nconst MATHJAX_RUST_FACTS_SCHEMA",
    ],
    [
      "direct path mutator",
      "const MATHJAX_RUST_FACTS_SCHEMA",
      "path.resolve = replacement;\nconst MATHJAX_RUST_FACTS_SCHEMA",
    ],
    ["wrong filesystem import", 'from "node:fs"', 'from "node:path"'],
    [
      "filesystem member alias",
      "const repositoryRoot = fs.realpathSync(root)",
      "const canonicalize = fs.realpathSync; const repositoryRoot = canonicalize(root)",
    ],
    ["early return", "  const child =", "  return {} as MathJaxRustStaticFacts;\n  const child ="],
    ["early throw", "  const child =", '  throw new Error("dead spawn");\n  const child ='],
    ["nested dead spawn", "const child = Bun.spawnSync(", "const child = false && Bun.spawnSync("],
    [
      "unvalidated output",
      "return parseMathJaxRustFactsOutput(repositoryRoot, stdout)",
      "return JSON.parse(stdout)",
    ],
    [
      "input checksum skipped",
      "readSource(root, name).sha256 !== facts.inputSha256[name]",
      "false",
    ],
    ["unbound legacy reader", "preSplitRust(name)", "name"],
    ["wrong physical reader", 'from "./mathjax-source-files"', 'from "./other-reader"'],
    ["range guard skipped", "if (end <= start)", "if (false)"],
    ["input path inventory truncated", '  "crates/katana-render-runtime/src/lib.rs",', ""],
    ["wrong physical source helper", '"./runtime-unused-origin"', '"./unreviewed-origin"'],
    [
      "global filesystem replacement",
      "const MATHJAX_RUST_FACTS_SCHEMA",
      "fs.realpathSync = replacement;\nconst MATHJAX_RUST_FACTS_SCHEMA",
    ],
  ])("MathJax facts route rejects %s", (_label, before, after) => {
    expect(mathjaxFactsSource).toContain(before);
    expect(mathjaxFactsReferences()).not.toContain("!unresolved-executable");
    const changed = mathjaxFactsSource.replace(before, after);
    expect(changed).not.toBe(mathjaxFactsSource);
    expect(mathjaxFactsReferences(changed)).toContain("!unresolved-executable");
  });

  test.each([
    [
      "undefined guarded build",
      'CARGO_BUILD := "python3 " + quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py") + " --retain-build-profile debug -- " + CARGO',
      "",
    ],
    ["unguarded executable", "{{CARGO_BUILD}} build --locked", "{{CARGO}} build --locked"],
    [
      "wrong root header",
      "mathjax-consumer-facts root=REPO_ROOT:",
      "mathjax-consumer-facts root=REPO_ROOT source_root=REPO_ROOT:",
    ],
    ["unquoted runtime root", "mathjax {{quote(root)}}", "mathjax {{root}}"],
  ])("MathJax facts recipe rejects %s", (_label, before, after) => {
    expect(classicJustfile).toContain(before);
    expect(mathjaxFactsReferences()).not.toContain("!unresolved-executable");
    const changed = classicJustfile.replaceAll(before, after);
    expect(guardedFactsRecipeVerified(changed, "mathjax-consumer-facts")).toBe(false);
    expect(mathjaxFactsReferences(mathjaxFactsSource, changed)).toContain("!unresolved-executable");
  });
}
