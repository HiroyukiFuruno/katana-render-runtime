import { expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import path from "node:path";

function checkDelegation(recipe: string, output: string): void {
  // 出力管理の有無でビルド先が分岐していないことも検証する。
  const owner = `${recipe}-owned`;
  expect(output).toContain(
    `python3 scripts/hooks/managed_validation_output.py --family html-fidelity --output "$root" -- just ${owner} "$root"; else just ${owner}; fi`,
  );
  expect(output).not.toContain("cargo test");
}

export function validationRecipeCommands(): void {
  test.each([
    ["empty", ""],
    ["configured", "rtk"],
  ] as const)("Just RTK proxy prefixes render correctly when RTK is %s", (_name, rtk) => {
    const root = path.resolve(import.meta.dir, "../..");
    const env: NodeJS.ProcessEnv = { ...process.env, RTK: rtk };
    delete env.CARGO;
    const expectedPrefix = rtk === "" ? "" : "rtk proxy ";

    const buildArgv = `html_root="$(python3 -B scripts/release/module_packages.py html-root)"; ${expectedPrefix}cargo test --release -p katana-render-html --lib --no-run --locked --message-format=json --manifest-path "$html_root/Cargo.toml" --target-dir "\${CARGO_TARGET_DIR:-target}"`;
    for (const recipe of [
      "html-input-state-fidelity-check",
      "html-input-state-fidelity-interim-check",
      "html-input-state-fidelity-release95-check",
      "html-dynamic-fidelity-check",
      "html-dynamic-fidelity-interim-check",
      "html-dynamic-fidelity-release95-check",
      "html-fidelity-check",
      "html-fidelity-interim-check",
      "html-fidelity-release95-check",
      "html-fidelity-check-owned",
      "html-fidelity-interim-check-owned",
      "html-fidelity-release95-check-owned",
    ]) {
      const result = spawnSync("just", ["--dry-run", recipe], {
        cwd: root,
        encoding: "utf8",
        env,
      });
      expect(result.status).toBe(0);
      const output = `${result.stdout}\n${result.stderr}`;
      if (recipe.startsWith("html-fidelity-") && !recipe.endsWith("-owned")) {
        checkDelegation(recipe, output);
        continue;
      }
      const buildCommands = [
        ...output.matchAll(
          /(?:^|;\s*)((?:html_root="\$\(python3 -B scripts\/release\/module_packages\.py html-root\)";\s*)?(?:rtk proxy )?cargo test --release -p katana-render-html --lib --no-run[^;>\n]*)(?=\s*>)/gu,
        ),
      ].map((match) => match[1]?.trim());
      expect(buildCommands).toEqual([buildArgv]);
    }

    const capacityResult = spawnSync("just", ["--dry-run", "build-capacity-check"], {
      cwd: root,
      encoding: "utf8",
      env,
    });
    expect(capacityResult.status).toBe(0);
    const capacityOutput = `${capacityResult.stdout}\n${capacityResult.stderr}`;
    const capacityCommand = `${expectedPrefix}python3 -m unittest discover -s scripts/build -p 'cargo_capacity_guard*test.py' -v`;
    expect(capacityOutput.split(capacityCommand)).toHaveLength(2);
  });
}
