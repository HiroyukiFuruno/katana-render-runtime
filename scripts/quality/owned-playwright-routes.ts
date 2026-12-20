import {
  normalizeMovedRuntimeAssetCommands,
  unconditionalRecipeCommands,
} from "./owned-asset-commands";
import {
  RUNTIME_ASSET_OTHER_RECIPE,
  SVG_ENGINE_PROVENANCE_TEST_COMMAND,
} from "./owned-asset-paths";
import { reviewedRuntimeAssetCommands, runtimeAssetRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext } from "./owned-context";
import {
  playwrightInputsVerified,
  playwrightMacosInputsVerified,
} from "./owned-playwright-geometry";
import {
  PLAYWRIGHT_COMMAND,
  PLAYWRIGHT_CONFIG,
  PLAYWRIGHT_CONFIG_HELPER,
  PLAYWRIGHT_MACOS_CONFIG,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_MACOS_RECIPE,
  PLAYWRIGHT_MACOS_RUN_DEFINITION,
  PLAYWRIGHT_RECIPE,
  PLAYWRIGHT_TESTS,
} from "./owned-playwright-paths";

export function playwrightMacosWorkflowRegistered(context: ContractContext): boolean {
  try {
    const workflow = context.read(".github/workflows/test-and-build.yml"),
      step = [
        "      - name: Run macOS official producer browser test",
        "        if: matrix.platform == 'mac-arm64'",
        `        run: just ${PLAYWRIGHT_MACOS_RECIPE}`,
      ].join("\n");
    const producerIndex = workflow.indexOf(step);
    const staticCheckIndexes = [
      "      - name: Check formatting",
      "      - name: Run linter",
      "      - name: Run AST linter",
      "      - name: Check dependency boundary",
    ].map((name) => workflow.indexOf(name));
    return (
      workflow.split(step).length === 2 &&
      staticCheckIndexes.every((index) => index >= 0 && index < producerIndex) &&
      workflow.includes("      - name: Install Bun\n        if: matrix.os != 'windows-latest'") &&
      workflow.includes(
        "      - name: Install JavaScript dependencies\n        if: matrix.os != 'windows-latest'",
      ) &&
      workflow.includes(
        "      - name: Install just\n        uses: taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814 # v2.90.14\n        with:\n          tool: just\n\n      - name: Install Chrome for the macOS official producer browser test",
      ) &&
      workflow.includes(
        "      - name: Install Chrome for the macOS official producer browser test\n        if: matrix.platform == 'mac-arm64'\n        run: bunx playwright install chrome chromium",
      )
    );
  } catch {
    return false;
  }
}
export function playwrightMacosRegistered(context: ContractContext, lane: Set<string>): boolean {
  try {
    const recipe = context.recipes.get(PLAYWRIGHT_MACOS_RECIPE)?.trim();
    const runtimeCommands = unconditionalRecipeCommands(runtimeAssetRecipeBody(context));
    const localRegistered =
      lane === context.local &&
      lane.has(RUNTIME_ASSET_OTHER_RECIPE) &&
      runtimeCommands.filter((line) => line === `just ${PLAYWRIGHT_MACOS_RECIPE}`).length === 1;
    const ciRegistered = lane === context.ci && playwrightMacosWorkflowRegistered(context);
    return (
      playwrightMacosInputsVerified(context) &&
      context.read("Justfile").includes(PLAYWRIGHT_MACOS_RUN_DEFINITION) &&
      recipe === "{{MACOS_BROWSER_CONTRACT_RUN}}" &&
      (localRegistered || ciRegistered)
    );
  } catch {
    return false;
  }
}
export function playwrightRegistered(context: ContractContext, lane: Set<string>): boolean {
  const lines = (reviewedRuntimeAssetCommands(context) ?? []).filter(
    (line) => line !== SVG_ENGINE_PROVENANCE_TEST_COMMAND,
  );
  const reviewed = normalizeMovedRuntimeAssetCommands(lines);
  return (
    reviewed !== undefined &&
    lane.has(PLAYWRIGHT_RECIPE) &&
    context.recipes.get(PLAYWRIGHT_RECIPE)?.trim() === PLAYWRIGHT_COMMAND &&
    reviewed.at(-1) === `just ${PLAYWRIGHT_RECIPE}` &&
    playwrightInputsVerified(context)
  );
}
export function playwrightIssues(context: ContractContext): void {
  if (
    ![PLAYWRIGHT_CONFIG, PLAYWRIGHT_CONFIG_HELPER, ...PLAYWRIGHT_TESTS].some((name) =>
      context.visible.has(name),
    ) &&
    !context.recipes.has(PLAYWRIGHT_RECIPE) &&
    !runtimeAssetRecipeBody(context).includes(`just ${PLAYWRIGHT_RECIPE}`)
  )
    return;
  if (!playwrightInputsVerified(context))
    add(context, "playwright-inputs-unverified", PLAYWRIGHT_CONFIG);
  if (
    context.visible.has(PLAYWRIGHT_MACOS_CONFIG) ||
    context.visible.has(PLAYWRIGHT_MACOS_PRODUCER_TEST)
  ) {
    if (!playwrightMacosInputsVerified(context))
      add(context, "playwright-macos-inputs-unverified", PLAYWRIGHT_MACOS_CONFIG);
    if (
      !playwrightMacosRegistered(context, context.local) ||
      !playwrightMacosRegistered(context, context.ci)
    )
      add(context, "playwright-macos-registration-unverified", PLAYWRIGHT_MACOS_RECIPE);
  }
}
