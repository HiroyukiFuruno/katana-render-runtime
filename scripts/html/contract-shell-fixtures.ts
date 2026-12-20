import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { moonFixture } from "./contract-moon-fixtures";
import { checkHarnessContract, type HarnessSnapshot } from "./harness-contract";

export const entry = "scripts/runtime-assets/mermaid-12.2.0-krr.pr6823.1.build.sh";

export const input = "scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh";

export const recipe = `\nshell-lint:\n    bash -n ${entry}\n    bash -n ${input}\n    shellcheck --external-sources --source-path=SCRIPTDIR --severity=info ${entry}\n`;

export const configureShellFixture = (
  snapshot: HarnessSnapshot,
  recipeBody: string,
  name: string,
  entrySource = '# shellcheck source=mermaid-12.3.0-krr.pr6823.1.inputs.sh\nsource "$repo_root/scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh"\n',
  extraSources: Record<string, string> = {},
): void => {
  replaceSources(snapshot, {
    Justfile: `${snapshot.read("Justfile")}${recipeBody}`,
    [entry]: entrySource,
    [input]: "# inputs\n",
    ...extraSources,
  });
  snapshot.declaredCode = [name];
  snapshot.tracked.add(name);
  snapshot.tracked.add(entry);
  snapshot.tracked.add(input);
};
export function contractShellFixtures(): void {
  test("Bash registration requires both syntax checks, strict ShellCheck and CI reachability", () => {
    for (const [label, source, local, ci, name, accepted] of [
      ["valid", recipe, true, true, entry, true],
      ["source file", recipe, true, true, input, true],
      ["missing recipe", "", true, true, entry, false],
      ["no local", recipe, false, true, entry, false],
      ["no CI", recipe, true, false, entry, false],
      ["unknown", recipe, true, true, "scripts/runtime-assets/other.sh", false],
      [
        "warning only",
        recipe.replace("severity=info", "severity=warning"),
        true,
        true,
        entry,
        false,
      ],
      ["error only", recipe.replace("severity=info", "severity=error"), true, true, entry, false],
      [
        "exclude",
        recipe.replace(
          "shellcheck --external-sources",
          "shellcheck --exclude=SC1091 --external-sources",
        ),
        true,
        true,
        entry,
        false,
      ],
      ["missing syntax", recipe.replace(`    bash -n ${input}\n`, ""), true, true, entry, false],
    ] as const) {
      const snapshot = moonFixture();
      configureShellFixture(snapshot, source, name);
      if (local) snapshot.graph.localRecipes?.add("shell-lint");
      if (ci) snapshot.graph.ciRecipes?.add("shell-lint");
      expect(
        checkHarnessContract(snapshot).includes(
          `Bash syntax and ShellCheck registration unavailable: ${name}`,
        ),
        label,
      ).toBe(!accepted);
    }
  });
}
