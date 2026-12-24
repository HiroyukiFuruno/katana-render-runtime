import { expect, test } from "bun:test";

function justRecipeLines(justfile: string, recipeName: string): string[] {
  const lines = justfile.split("\n");
  const headerIndex = lines.findIndex((line) => line.startsWith(`${recipeName}:`));
  if (headerIndex < 0) throw new Error(`${recipeName} recipe is missing from Justfile`);
  const recipeLines: string[] = [];
  for (const line of lines.slice(headerIndex + 1)) {
    if (line.trim().length === 0 || line.trimStart().startsWith("#")) continue;
    if (!/^\s/.test(line)) break;
    recipeLines.push(line.trim());
  }
  return recipeLines;
}

async function dependsUpdateCommandGroups(): Promise<{
  mutationLines: string[];
  recipeLines: string[];
}> {
  const justfile = await Bun.file(new URL("../../Justfile", import.meta.url)).text();
  return {
    mutationLines: justRecipeLines(justfile, "depends-update-mutations"),
    recipeLines: justRecipeLines(justfile, "depends-update-all"),
  };
}

const mutationLockCommand =
  "python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just depends-update-mutations";
const cargoUpgradeCommand =
  "{{CARGO}} upgrade -i allow --pinned allow --exclude skrifa --exclude harfrust --exclude skia-safe --exclude image-webp";
const dependencyMutationSteps = [
  cargoUpgradeCommand,
  "{{CARGO}} update",
  'python3 scripts/release/update_html_performance_harness_lock.py --cargo "{{CARGO}}"',
  "python3 scripts/release/validation_revision.py update",
  "bun update --latest '!@moonrepo/*'",
  "bunx --no-install biome migrate --write",
  "bun run scripts/runtime-assets/depends-update-all.ts",
  'bun run scripts/drawio/resource-update.ts --resources "{{DRAWIO_RESOURCE_DIR}}" --manifest "{{DRAWIO_RESOURCE_MANIFEST}}"',
  "bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --write",
  "just fmt",
  "just runtime-bundle-build",
];
const dependencyValidationSteps = [
  "just check",
  "python3 scripts/release/module_graph.py",
  "python3 scripts/release/module_proof.py check",
];

test("一括更新はRustのmajorとpinned依存を含め、TypeScriptを旧版へ戻さない", async () => {
  const { mutationLines } = await dependsUpdateCommandGroups();
  expect(mutationLines).toContain(cargoUpgradeCommand);
  expect(mutationLines).toContain("python3 scripts/release/validation_revision.py update");
  expect(mutationLines).toContain("bun update --latest '!@moonrepo/*'");
  expect(mutationLines).toContain("bunx --no-install biome migrate --write");
  expect(mutationLines).not.toContain("bun add -d typescript@");
});

test("depends-update-all は更新/buildをlock内で行い、解放後に全検証を行う", async () => {
  const { mutationLines, recipeLines } = await dependsUpdateCommandGroups();
  expect(mutationLines).toEqual(dependencyMutationSteps);
  expect(recipeLines).toEqual([mutationLockCommand, ...dependencyValidationSteps]);
});

test("depends-update-all は資産生成・整形・ビルド・品質検査・公開証跡検査をこの順で保持する", async () => {
  const { mutationLines, recipeLines } = await dependsUpdateCommandGroups();
  const orderedSteps = [...mutationLines, ...recipeLines.slice(1)];
  const stages = [
    [
      "bun run scripts/runtime-assets/depends-update-all.ts",
      'bun run scripts/drawio/resource-update.ts --resources "{{DRAWIO_RESOURCE_DIR}}" --manifest "{{DRAWIO_RESOURCE_MANIFEST}}"',
      "bun run scripts/runtime-assets/runtime-package-asset-compressor.ts --write",
    ],
    ["just fmt"],
    ["just runtime-bundle-build"],
    ["just check"],
    dependencyValidationSteps.slice(1),
  ];
  let previousStageEnd = -1;
  for (const stage of stages) {
    const positions = stage.map((step) => orderedSteps.indexOf(step));
    expect(positions.every((position) => position > previousStageEnd)).toBe(true);
    previousStageEnd = Math.max(...positions);
  }
  expect(orderedSteps).not.toContain("just coverage");
  for (const ownerComparison of [
    "just mermaid-reference-all",
    "just mermaid-compare-full",
    "just mermaid-compare-ci",
    "just drawio-reference-all",
    "just drawio-compare-full",
    "just drawio-compare-ci",
  ]) {
    expect(orderedSteps).not.toContain(ownerComparison);
  }
});
