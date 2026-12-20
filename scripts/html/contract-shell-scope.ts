import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { moonFixture } from "./contract-moon-fixtures";
import { configureShellFixture, entry, input, recipe } from "./contract-shell-fixtures";
import { checkHarnessContract, declaredValidationCode } from "./harness-contract";

export function contractShellScope(): void {
  test("Bash registration includes the shared Linux prerequisite and existing Mermaid checks", () => {
    const runtime = "scripts/release/install-linux-runtime-prerequisites.sh";
    const runtimeRecipe = recipe.replace(
      "\nshell-lint:\n",
      `\nshell-lint:\n    bash -n ${runtime}\n` +
        `    shellcheck --external-sources --source-path=SCRIPTDIR --severity=info ${runtime}\n`,
    );
    const runtimeSource = { [runtime]: "#!/usr/bin/env bash\nset -euo pipefail\n" };
    for (const [label, source, accepted] of [
      ["valid runtime", runtimeRecipe, true],
      ["missing runtime syntax", runtimeRecipe.replace(`    bash -n ${runtime}\n`, ""), false],
      [
        "weak runtime ShellCheck",
        runtimeRecipe.replace("severity=info", "severity=warning"),
        false,
      ],
      ["runtime missing recipe", "", false],
    ] as const) {
      const snapshot = moonFixture();
      configureShellFixture(snapshot, source, runtime, undefined, runtimeSource);
      if (source) {
        snapshot.graph.localRecipes?.add("shell-lint");
        snapshot.graph.ciRecipes?.add("shell-lint");
      }
      expect(
        checkHarnessContract(snapshot).includes(
          `Bash syntax and ShellCheck registration unavailable: ${runtime}`,
        ),
        label,
      ).toBe(!accepted);
      if (accepted) {
        snapshot.declaredCode = [entry, input, runtime];
        expect(
          checkHarnessContract(snapshot).filter((error) => error.startsWith("Bash syntax")),
        ).toEqual([]);
      }
    }
    const untracked = moonFixture();
    configureShellFixture(untracked, runtimeRecipe, runtime, undefined, runtimeSource);
    untracked.tracked.delete(runtime);
    untracked.graph.localRecipes?.add("shell-lint");
    untracked.graph.ciRecipes?.add("shell-lint");
    expect(checkHarnessContract(untracked)).toContain(
      `Bash syntax and ShellCheck registration unavailable: ${runtime}`,
    );
  });

  test("Bash registration rejects missing or mismatched ShellCheck source directives", () => {
    const directive = "# shellcheck source=mermaid-12.3.0-krr.pr6823.1.inputs.sh";
    const actual =
      'source "$repo_root/scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh"';
    for (const altered of [
      "",
      "# shellcheck source=missing.sh",
      "# shellcheck source=other-existing.sh",
    ]) {
      const snapshot = moonFixture();
      configureShellFixture(snapshot, recipe, entry, `${altered}\n${actual}\n`, {
        "scripts/runtime-assets/other-existing.sh": "# other\n",
      });
      snapshot.tracked.add("scripts/runtime-assets/other-existing.sh");
      snapshot.graph.localRecipes?.add("shell-lint");
      snapshot.graph.ciRecipes?.add("shell-lint");
      expect(checkHarnessContract(snapshot)).toContain(
        `Bash syntax and ShellCheck registration unavailable: ${entry}`,
      );
      expect(altered).not.toBe(directive);
    }
  });

  test("rejects Python lint/type scopes that do not include the declared script", () => {
    const snapshot = moonFixture();
    snapshot.declaredCode = ["scripts/html/managed.py"];
    snapshot.tracked.add("scripts/html/managed.py");
    replaceSources(snapshot, {
      Justfile: snapshot.read("Justfile")?.replace("--strict scripts", "--strict other") ?? "",
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "Python Ruff + strict type check registration unavailable: scripts/html/managed.py",
    );
  });

  test("accepts a selected Cargo workspace target and rejects external/orphan Rust sources", () => {
    const snapshot = moonFixture();
    snapshot.declaredCode = ["crates/renderer/src/lib.rs"];
    snapshot.tracked.add("crates/renderer/src/lib.rs");
    expect(checkHarnessContract(snapshot)).toEqual([]);
    snapshot.declaredCode = ["crates/not-member/src/lib.rs", "crates/renderer/src/orphan.rs"];
    expect(checkHarnessContract(snapshot)).toContain(
      "Rust workspace/Clippy registration unavailable: crates/not-member/src/lib.rs",
    );
    expect(checkHarnessContract(snapshot)).toContain(
      "Rust workspace/Clippy registration unavailable: crates/renderer/src/orphan.rs",
    );
  });

  test("binary/outputs fields do not declare generated Rust executables as source", () => {
    expect(
      declaredValidationCode({
        nativeBinary: { path: "target/debug/runtime" },
        workerPath: "target/debug/runtime",
        outputPath: "tmp/report.rs",
      }),
    ).toEqual([]);
  });

  test("Q10 rejects a positive obsolete-crate include with zero metadata matches", () => {
    const snapshot = fixture();
    snapshot.scopeMatches = {
      biome: { "scripts/**/*.ts": 2, "crates/old/source/**/*.ts": 0 },
      types: { "scripts/**/*.ts": 2 },
    };
    expect(checkHarnessContract(snapshot)).toContain(
      "empty managed biome include: crates/old/source/**/*.ts",
    );
    snapshot.scopeMatches.biome = { "scripts/**/*.ts": 2 };
    snapshot.typeExcludes.push("tmp/not-generated-yet/**");
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });
}
