import { expect, test } from "bun:test";
import { adapterTest, gate, read, realmTest, references } from "./contract-scratch-imports";

export function contractStandardProcess(): void {
  test.each([
    ["raw diagnostic cap", "--max-diagnostics=none", "--max-diagnostics=1"],
    [
      "argv mutation",
      "const started = performance.now(),",
      'argv.push("--skip-errors"); const started = performance.now(),',
    ],
    [
      "Node query",
      "platform:process.platform,arch:process.arch",
      "platform:process.platform,arch:process.arch,extra:process.env",
    ],
    ["Node helper flag", '"--experimental-strip-types"', '"--eval"'],
  ])("rejects %s rather than accepting an unknown process", (_label, before, after) => {
    const owner =
      _label === "Node query"
        ? "scripts/runtime-bundles/unused-tool-pins.ts"
        : _label === "Node helper flag"
          ? "scripts/runtime-bundles/unused-query.ts"
          : gate;
    const source = read(owner).replace(before, after);
    expect(source).not.toBe(read(owner));
    expect(references(owner, source)).toContain("!unresolved-executable");
  });

  test("binds only the existing native receipt Git inventory tuples", () => {
    const name = "scripts/mermaid/native-build-receipt.ts",
      source = read(name);
    expect(references(name)).not.toContain("!unresolved-executable");
    expect(references(name, `\n\n${source}`)).not.toContain("!unresolved-executable");
    for (const [before, after] of [
      ['executable = "git"', 'executable = "node"'],
      ['["ls-files", "-z"]', '["ls-files", "--recurse-submodules", "-z"]'],
      ['["ls-files", "--others", "--exclude-standard", "-z"]', '["ls-files", "--others", "-z"]'],
      ["[...currentPaths]", "[currentPaths]"],
    ] as const) {
      expect(source.replace(before, after)).not.toBe(source);
      expect(references(name, source.replace(before, after))).toContain("!unresolved-executable");
    }
  });

  test("Git inventory rejects native/default and managed/pinned executable consumer drift", () => {
    const name = "scripts/mermaid/native-build-receipt.ts",
      source = read(name);
    expect(
      references(
        name,
        source.replace(
          "assertCurrentGitSourceSet(workingDirectory, manifest.files)",
          "assertCurrentGitSourceSet(workingDirectory, manifest.files, process.execPath)",
        ),
      ),
    ).toContain("!unresolved-executable");
    expect(
      references(name, source, (path) =>
        path === "scripts/mermaid/native-cli-managed-inputs.ts"
          ? read(path).replace(
              "snapshot.tools.git.path, snapshot.environment",
              "process.execPath, snapshot.environment",
            )
          : read(path),
      ),
    ).toContain("!unresolved-executable");
  });

  test("rejects a weakened package Biome command", () => {
    expect(
      references(gate, read(gate), (name) =>
        name === "package.json"
          ? read(name).replace("biome check --error-on-warnings", "biome check")
          : read(name),
      ),
    ).toContain("!unresolved-executable");
  });

  test.each([
    [
      "factory path",
      "await import(path.join(selectedRoot, entrypointOwnerPaths[1]))",
      "await import(path.join(selectedRoot, entrypointOwnerPaths[0]))",
    ],
    [
      "producer copy",
      "fs.copyFileSync(path.join(root, dom), path.join(selectedRoot, dom))",
      "fs.copyFileSync(path.join(root, dom), path.join(selectedRoot, dom + '.js'))",
    ],
    ["fake SDK output", '()=>()=>"FAKE"', '() => () => import("node:child_process")'],
  ])("rejects changed %s scratch consumer ownership", (_label, before, after) => {
    const owner = _label === "fake SDK output" ? realmTest : adapterTest;
    const source = read(owner).replace(before, after);
    expect(source).not.toBe(read(owner));
    expect(references(owner, source)).toContain("!unresolved-import");
  });

  test("rejects catalog drift and an extra dynamic import", () => {
    expect(
      references(adapterTest, read(adapterTest), (name) =>
        read(name).replace("/mermaid/runtime_definition.ts", "/mermaid/unowned.ts"),
      ),
    ).toContain("!unresolved-import");
    expect(
      references(adapterTest, `${read(adapterTest)}\nawait import(process.env.UNKNOWN_MODULE);`),
    ).toContain("!unresolved-import");
  });
}
