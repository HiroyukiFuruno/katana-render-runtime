import { expect, test } from "bun:test";
import { RUNTIME_QUALITY_LEAVES } from "../html/harness-contract-graph";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { actualRuntimeAssetUnitPaths } from "./validation-asset-invocations";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { recipeBodies, sources } from "./validation-fixture-commands";
import { playwrightMacosTestPath, playwrightUnitPaths } from "./validation-fixture-playwright";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { fixture } from "./validation-template-copy";

export const newlyRegisteredUnits = [
  "scripts/quality/owned-unit-contract-alpha_test.ts",
  "scripts/quality/owned-unit-contract-beta_test.ts",
  "scripts/quality/owned_python_test_inventory_test.py",
] as const;

export type RegistrationLane = "local" | "ci";

export function newUnitCommand(omit?: (typeof newlyRegisteredUnits)[number]): string {
  const bun = newlyRegisteredUnits
    .filter((name) => name.endsWith(".ts") && name !== omit)
    .map((name) => `./${name}`);
  const python =
    newlyRegisteredUnits[2] === omit
      ? ""
      : "\npython3 -m unittest discover -s scripts/quality -p '*_test.py'";
  const quality = RUNTIME_QUALITY_LEAVES.map(([id]) => `just ${id}-run`).join("\n");
  return `${recipeBodies.unit?.replace(" ./scripts\n", " ./scripts/tool_test.ts\n")}\nbun test --path-ignore-patterns 'tmp/**' ${bun.join(" ")}${python}\n${quality}`;
}

export function newUnitFixture(omit?: {
  lane: RegistrationLane;
  name: (typeof newlyRegisteredUnits)[number];
}): string {
  const root = fixture();
  for (const name of newlyRegisteredUnits)
    write(
      root,
      name,
      name.endsWith(".py") ? sources["scripts/tool_test.py"] : sources["scripts/tool_test.ts"],
    );
  const base = fixtureRecipeBodies()["check-standard"] ?? "";
  recipes(root, {
    "check-standard": base.replace("just unit", "just unit-local"),
    "ci-standard": base.replace("just unit", "just unit-ci"),
    "unit-local": newUnitCommand(omit?.lane === "local" ? omit.name : undefined),
    "unit-ci": newUnitCommand(omit?.lane === "ci" ? omit.name : undefined),
  });
  write(
    root,
    ".github/workflows/check.yml",
    "jobs:\n  check:\n    steps:\n      - name: standard\n        run: just ci-standard\n",
  );
  track(root);
  return root;
}
export function validationNewRegistrations(): void {
  test.each([
    "tsc --noEmit --strict false",
    "tsc --noEmit scripts/tool.ts",
    "tsc --noEmit || true",
  ])("compiler command overrides cannot be hidden by showConfig: %s", (command) => {
    const root = fixture();
    writeJson(root, "package.json", {
      scripts: { biome: "biome check --error-on-warnings", typecheck: command },
    });
    expect(() => inspectOwnedValidationContract(root)).toThrow("unsupported TypeScript checking");
  });

  test("workspace globs associate modules while missing and untracked manifest authority fails", () => {
    const root = fixture();
    write(root, "Cargo.toml", '[workspace]\nmembers = ["crates/*"]\n');
    expect(inspectOwnedValidationContract(root).issues).toEqual([]);
    write(root, "crates/second/Cargo.toml", '[package]\nname = "second"\nversion = "0.1.0"\n');
    expect(codes(root)).toContain("untracked-authority:crates/second/Cargo.toml");
    write(
      root,
      "Cargo.toml",
      '[workspace]\nmembers = ["crates/demo", "crates/missing", "../outside"]\n',
    );
    const missing = codes(root);
    expect(missing).toContain("rust-workspace-member-missing:Cargo.toml");
    expect(missing).toContain("unsafe-workspace-member:Cargo.toml");
  });

  test("compiler include/extends physical boundaries reject external or missing metadata", () => {
    const root = fixture();
    writeJson(root, "base.json", {
      compilerOptions: {
        strict: true,
        noUnusedLocals: true,
        noUnusedParameters: true,
        useUnknownInCatchVariables: true,
        allowJs: true,
        checkJs: true,
        lib: ["es2024"],
      },
    });
    writeJson(root, "tsconfig.json", {
      extends: "./base.json",
      include: ["scripts/**/*.ts", "scripts/**/*.js", "tests/fixtures/quality-cache/*.ts"],
    });
    expect(codes(root)).toContain("untracked-authority:base.json");
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toEqual([]);
    writeJson(root, "tsconfig.json", { extends: "../../external.json" });
    expect(() => inspectOwnedValidationContract(root)).toThrow("unsafe repository-relative");
    writeJson(root, "tsconfig.json", { include: ["../external/**/*.ts"] });
    expect(() => inspectOwnedValidationContract(root)).toThrow("external TypeScript selection");
    writeJson(root, "tsconfig.json", { extends: "./missing.json" });
    expect(() => inspectOwnedValidationContract(root)).toThrow();
  });

  test("new owned Bun 2 and Python 1 actual paths are registered in both standard lanes", () => {
    const root = newUnitFixture();
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toEqual([]);
    expect(report.units.bun).toEqual(
      [
        ...actualRuntimeAssetUnitPaths(),
        newlyRegisteredUnits[0],
        newlyRegisteredUnits[1],
        "scripts/tool_test.ts",
        "tests/fixtures/quality-cache/moon-cache-subject.test.ts",
      ].sort(),
    );
    expect(report.units.python).toEqual([newlyRegisteredUnits[2], "scripts/tool_test.py"]);
    expect(report.units.playwright).toEqual(
      [...playwrightUnitPaths, playwrightMacosTestPath].sort(),
    );
    expect(readOwnedRepositoryIndex(root).untracked).toEqual([]);
  });

  test.each([...newlyRegisteredUnits])(
    "a one-sided standard lane omission is rejected for actual path %s",
    (name) => {
      for (const lane of ["local", "ci"] as const) {
        const root = newUnitFixture({ lane, name });
        const report = inspectOwnedValidationContract(root);
        const missing = report.issues.filter((issue) => issue.code.startsWith("unit-"));
        expect(missing).toEqual([
          {
            code: `unit-${lane}-missing`,
            path: name,
            detail: name.endsWith(".py") ? "python" : "bun",
          },
        ]);
      }
    },
  );

  test("new owned registrations do not exempt another missing Bun unit", () => {
    const root = newUnitFixture();
    const name = "scripts/another_test.ts";
    write(root, name, sources["scripts/tool_test.ts"]);
    track(root);
    const missing = codes(root);
    expect(missing).toContain(`unit-local-missing:${name}`);
    expect(missing).toContain(`unit-ci-missing:${name}`);
  });
}
