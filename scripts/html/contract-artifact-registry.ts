import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { sourceCode } from "./harness-contract-graph";

export function contractArtifactRegistry(): void {
  test.each([
    ["current candidate probe route", (source: string) => source, false],
    [
      "changed executable binding",
      (source: string) => source.replaceAll("options.probeBinary.path", "options.other.path"),
      true,
    ],
    [
      "extra probe argument",
      (source: string) => source.replaceAll('"--scroll-y",', '"--forged", "1", "--scroll-y",'),
      true,
    ],
    [
      "different argv binding",
      (source: string) => source.replace("Bun.spawnSync(argv,", "Bun.spawnSync(forged,"),
      true,
    ],
    [
      "mutated argv",
      (source: string) =>
        source.replace("Bun.spawnSync(argv,", 'argv.push("--forged"); Bun.spawnSync(argv,'),
      true,
    ],
    [
      "spread argv element",
      (source: string) =>
        source.replace("options.probeBinary.path,", "...options.probeBinary.path,"),
      true,
    ],
    [
      "callee shadow",
      (source: string) =>
        source.replace(
          "  const result = Bun.spawnSync(argv, {",
          "  const Bun = { spawnSync: Bun.spawnSync };\n  const result = Bun.spawnSync(argv, {",
        ),
      true,
    ],
  ])("keeps native frame probe binding exact: %s", (_label, mutate, rejected) => {
    const name = "scripts/mermaid/native-frame-evidence.ts";
    const read = (file: string) =>
      fs.readFileSync(path.join(import.meta.dir, "../..", file), "utf8");
    const references = sourceCode(mutate(read(name)), { name, read });
    if (rejected) expect(references).toContain("!unresolved-executable");
    else expect(references).not.toContain("!unresolved-executable");
  });

  test("binds actual current producers without running native or browser captures", () => {
    const read = (name: string) =>
      fs.readFileSync(path.join(import.meta.dir, "../..", name), "utf8");
    for (const name of [
      "scripts/mermaid/native-cli-process.ts",
      "scripts/mermaid/raster-browser-observation.ts",
    ]) {
      const references = sourceCode(read(name), {
        name,
        importer: "scripts/mermaid/native-render-provenance.ts",
        read,
      });
      expect(references).not.toContain("!unresolved-executable");
      expect(references).toContain(
        name.endsWith("native-cli-process.ts")
          ? "node:child_process"
          : "!execute-local:browser-process-observe.py",
      );
    }
  });

  test("resolves only the owned literal RTK dry-run recipe inventory", () => {
    const name = "scripts/quality/validation-recipe-commands.ts";
    const read = (file: string) =>
      fs.readFileSync(path.join(import.meta.dir, "../..", file), "utf8");
    const source = read(name);
    const context = { name, read };
    expect(sourceCode(source, context)).not.toContain("!unresolved-executable");
    for (const [label, mutate] of [
      ["operation", (value: string) => value.replace('"--dry-run"', '"--evaluate"')],
      [
        "spread executable",
        (value: string) =>
          value.replace(
            'spawnSync("just", ["--dry-run", recipe]',
            'spawnSync(..."just", ["--dry-run", recipe]',
          ),
      ],
      [
        "spread option",
        (value: string) => value.replace('["--dry-run", recipe]', '[..."--dry-run", recipe]'),
      ],
      [
        "recipe inventory",
        (value: string) =>
          value.replace('"html-input-state-fidelity-interim-check",', '"other-recipe",'),
      ],
      [
        "interim recipe missing",
        (value: string) => value.replace('    "html-dynamic-fidelity-interim-check",\n', ""),
      ],
      [
        "owner recipe missing",
        (value: string) => value.replace('"html-fidelity-release95-check-owned",', ""),
      ],
      [
        "loop binding",
        (value: string) => value.replace('["--dry-run", recipe]', '["--dry-run", otherRecipe]'),
      ],
      [
        "loop mutability",
        (value: string) =>
          value.replace(
            'for (const recipe of [\n      "html-input-state-fidelity-check",',
            'for (let recipe of [\n      "html-input-state-fidelity-check",',
          ),
      ],
      [
        "capacity argument",
        (value: string) =>
          value.replace('["--dry-run", "build-capacity-check"]', '["--dry-run", "other-recipe"]'),
      ],
      [
        "options",
        (value: string) =>
          value.replace(
            '        encoding: "utf8",\n        env,',
            '        encoding: "buffer",\n        env,',
          ),
      ],
    ] as const) {
      const changed = mutate(source);
      expect(changed, label).not.toBe(source);
      expect(sourceCode(changed, context), label).toContain("!unresolved-executable");
    }
  });
}
