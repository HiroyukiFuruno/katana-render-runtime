import {
  RUNTIME_ASSET_OTHER_RECIPE,
  SVG_ENGINE_PROVENANCE_TEST_COMMAND,
} from "./owned-asset-paths";
import {
  normalizeMovedRuntimeAssetCommands,
  unconditionalRecipeCommands,
} from "./owned-asset-pipeline";
import { reviewedRuntimeAssetCommands, runtimeAssetRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext } from "./owned-context";
import { playwrightInputsVerified, playwrightMacosInputsVerified } from "./owned-playwright-inputs";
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

function expression(value: string): string {
  return `\${{ ${value} }}`;
}

export function playwrightMacosWorkflowRegistered(context: ContractContext): boolean {
  try {
    const workflow = Bun.YAML.parse(context.read(".github/workflows/test-and-build.yml")) as {
      jobs?: Record<string, { steps?: Array<Record<string, unknown>> }>;
    };
    const steps = workflow.jobs?.test?.steps ?? [];
    const toolsIndex = steps.findIndex((step) => step.uses === "./.github/actions/native-tools");
    const checksIndex = steps.findIndex((step) => step.uses === "./.github/actions/native-checks");
    const tools = Bun.YAML.parse(context.read(".github/actions/native-tools/action.yml")) as {
      runs?: { using?: string; steps?: Array<Record<string, unknown>> };
    };
    const checks = Bun.YAML.parse(context.read(".github/actions/native-checks/action.yml")) as {
      runs?: { using?: string; steps?: Array<Record<string, unknown>> };
    };
    const toolSteps = tools.runs?.steps ?? [];
    const checkSteps = checks.runs?.steps ?? [];
    const named = (list: Array<Record<string, unknown>>, name: string) =>
      list.find((step) => step.name === name);
    const producer = named(checkSteps, "Run macOS official producer browser test");
    const just = named(toolSteps, "Install just");
    const staticIndexes = [
      "Check formatting",
      "Run linter",
      "Run AST linter",
      "Check dependency boundary",
    ].map((name) => checkSteps.findIndex((step) => step.name === name));
    const toolsWith = steps[toolsIndex]?.with as Record<string, unknown> | undefined;
    const checksWith = steps[checksIndex]?.with as Record<string, unknown> | undefined;
    return (
      toolsIndex >= 0 &&
      checksIndex > toolsIndex &&
      steps[toolsIndex]?.if === undefined &&
      steps[checksIndex]?.if === undefined &&
      toolsWith?.os === expression("matrix.os") &&
      toolsWith?.platform === expression("matrix.platform") &&
      checksWith?.os === expression("matrix.os") &&
      checksWith?.platform === expression("matrix.platform") &&
      checksWith?.outcome === expression("steps.tools.outputs.outcome") &&
      checksWith?.reuse === expression("steps.tools.outputs.reuse") &&
      producer !== undefined &&
      staticIndexes.every((index) => index >= 0 && index < checkSteps.indexOf(producer)) &&
      producer.if === "inputs.platform == 'mac-arm64'" &&
      producer.run === `just ${PLAYWRIGHT_MACOS_RECIPE}` &&
      named(toolSteps, "Install Bun")?.if === "inputs.os != 'windows-latest'" &&
      named(toolSteps, "Install JavaScript dependencies")?.if === "inputs.os != 'windows-latest'" &&
      just?.uses === "taiki-e/install-action@b5eb9569a29786d1a546d194cfecdb4cb75a3814" &&
      just.if === undefined &&
      (just.with as Record<string, unknown> | undefined)?.tool === "just" &&
      checkSteps.filter((step) => step.name === producer.name).length === 1 &&
      steps[toolsIndex]?.id === "tools" &&
      tools.runs?.using === "composite" &&
      checks.runs?.using === "composite" &&
      named(toolSteps, "Install Chrome for the macOS official producer browser test")?.if ===
        "inputs.platform == 'mac-arm64'" &&
      named(toolSteps, "Install Chrome for the macOS official producer browser test")?.run ===
        "bunx playwright install chrome chromium"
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
