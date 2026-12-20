import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture, tomliVendorFixture } from "./validation-template-copy";

export function validationPythonConfiguration(): void {
  test("Tomli provenance and official file bytes cannot drift from the wheel pins", () => {
    const root = tomliVendorFixture();
    write(root, "scripts/release/_tomli/upstream-provenance.json", '{"distribution":"tomli"}\n');
    track(root);
    expect(codes(root)).toContain(
      "tomli-provenance-invalid:scripts/release/_tomli/upstream-provenance.json",
    );
    write(root, "scripts/release/_tomli/_parser.py", "# changed bytes\n");
    track(root);
    expect(codes(root)).toContain("tomli-official-file-mismatch:scripts/release/_tomli/_parser.py");
  });

  test("standard Biome bootstrap binds current verify and the maintained full gate", () => {
    const root = fixture();
    recipes(root, { biome: actualRecipeBody("biome"), "biome-run": actualRecipeBody("biome-run") });
    expect(codes(root)).not.toContain("biome-dispatch-unverified:Justfile");
  });

  test.each([
    ["host acquisition", " verify ", " prepare "],
    ["current receipt", "/current/receipt.json", "/stale/receipt.json"],
    ["full gate", "runtime-unused-check.ts --gate", "runtime-unused-check.ts"],
    [
      "unknown allowance",
      "runtime-unused-check.ts --gate",
      "runtime-unused-check.ts --gate --allow-unknown",
    ],
    ["raw Biome", "bun scripts/runtime-bundles/runtime-unused-check.ts --gate", "bun run biome"],
  ])("standard Biome bootstrap rejects %s bypass", (_label, before, after) => {
    const root = fixture(),
      body = actualRecipeBody("biome-run");
    expect(body.replace(before, after)).not.toBe(body);
    recipes(root, { biome: actualRecipeBody("biome"), "biome-run": body.replace(before, after) });
    expect(codes(root)).toContain("biome-dispatch-unverified:Justfile");
  });

  test.each([
    ["biome", "bun run typecheck", "biome-dispatch-unverified:Justfile"],
    ["typecheck", "bun run biome", "typecheck-dispatch-unverified:Justfile"],
    [
      "lint",
      "cargo clippy --workspace --all-targets",
      "rust-lint-unregistered:crates/demo/src/lib.rs",
    ],
    [
      "python-lint",
      "uvx --from ruff==0.16.10 ruff check scripts",
      "python-lint-unregistered:scripts/tool_test.py",
    ],
    ["python-typecheck", "mypy scripts", "python-type-unregistered:scripts/tool_test.py"],
    ["unit", "bun test scripts/tool.ts", "unit-local-missing:scripts/tool_test.ts"],
    ["unit", "bun test scripts", "unit-local-missing:scripts/tool_test.ts"],
    [
      "unit",
      "bun test --path-ignore-patterns 'scripts/**' scripts",
      "unit-ci-missing:scripts/tool_test.ts",
    ],
    ["unit", "bun test -t value scripts", "unit-local-missing:scripts/tool_test.ts"],
    ["unit", "echo bun test scripts", "unit-local-missing:scripts/tool_test.ts"],
    ["unit", "bun test --path-ignore-patterns", "unit-local-missing:scripts/tool_test.ts"],
    [
      "lint",
      "echo cargo clippy --workspace --all-targets --all-features",
      "rust-lint-unregistered:crates/demo/src/lib.rs",
    ],
    [
      "lint",
      "cargo clippy --workspace --all-targets --all-features -p demo",
      "rust-lint-unregistered:crates/demo/src/lib.rs",
    ],
    [
      "unit",
      "bun test --test-name-pattern=value scripts",
      "unit-local-missing:scripts/tool_test.ts",
    ],
    ["unit", "if false; then bun test scripts; fi", "unit-local-missing:scripts/tool_test.ts"],
    [
      "unit",
      "python3 -m unittest discover -s scripts -p 'test*.py'",
      "unit-ci-missing:scripts/tool_test.py",
    ],
  ])("standard %s recipe cannot hide a missing actual contract", (name, body, expected) => {
    const root = fixture();
    recipes(root, { [name]: body });
    expect(codes(root)).toContain(expected);
  });

  test("Python static registration rejects an altered scientific environment binding", () => {
    const root = fixture();
    recipes(root);
    const justfile = fs.readFileSync(path.join(root, "Justfile"), "utf8");
    write(
      root,
      "Justfile",
      justfile.replace(
        'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
        'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=0.0.0"',
      ),
    );
    expect(codes(root)).toContain("python-type-unregistered:scripts/tool_test.py");
  });

  test.each([
    [
      "biome.json",
      { files: { includes: ["scripts/tool.ts"] } },
      "biome-scope-missing:scripts/tool_test.ts",
    ],
    [
      "biome.json",
      { files: { includes: ["scripts/**", "!scripts/tool_test.ts"] } },
      "biome-scope-missing:scripts/tool_test.ts",
    ],
    [
      "biome.json",
      {
        files: { includes: ["scripts/**"] },
        overrides: [{ includes: ["scripts/*_test.ts"], linter: { enabled: false } }],
      },
      "biome-scope-missing:scripts/tool_test.ts",
    ],
    [
      "tsconfig.json",
      { compilerOptions: { strict: true }, files: ["scripts/tool.ts"] },
      "type-scope-missing:scripts/tool_test.ts",
    ],
    [
      "tsconfig.json",
      { compilerOptions: { strict: false }, include: ["scripts/**/*.ts"] },
      "type-project-not-strict:tsconfig.json",
    ],
  ])("actual static file selection rejects %s omission", (name, config, expected) => {
    const root = fixture();
    writeJson(root, name, config);
    expect(codes(root)).toContain(expected);
  });
}
