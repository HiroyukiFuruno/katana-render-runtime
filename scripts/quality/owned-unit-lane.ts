import { removeClassicGenerationEvidenceCommands } from "./owned-asset-normalization";
import { runtimeAssetRecipeBody, runtimeUnusedRecipeBody } from "./owned-asset-recipes";
import { bunSelection } from "./owned-bun-target";
import type { ContractContext } from "./owned-context";
import { MOON_CACHE_FIXTURE, MOON_CACHE_RECIPE } from "./owned-input-paths";
import {
  PARSER_BODY_TEST,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_TESTS,
} from "./owned-playwright-paths";
import { playwrightMacosRegistered, playwrightRegistered } from "./owned-playwright-routes";
import { pythonPerformanceTestSelection } from "./owned-python";
import { pythonSelection, unitCommand } from "./owned-unit-commands";
import { bunTestEntry } from "./registered-test-owners";

export function unitRegistered(
  context: ContractContext,
  name: string,
  language: "bun" | "python" | "playwright",
  lane: Set<string>,
): boolean {
  if (language === "playwright" && name === PLAYWRIGHT_MACOS_PRODUCER_TEST)
    return playwrightMacosRegistered(context, lane);
  if (language === "playwright")
    return PLAYWRIGHT_TESTS.includes(name) && playwrightRegistered(context, lane);
  if (language === "bun" && name === PARSER_BODY_TEST) {
    const binding = context.parserBodyOnloadBinding;
    return Boolean(
      binding?.producerVerified &&
        bindingRegisteredInLane(
          context,
          lane,
          binding.localTestRegistered,
          binding.ciTestRegistered,
        ),
    );
  }
  if (language === "bun" && name === MOON_CACHE_FIXTURE) {
    const binding = context.moonCacheFixtureBinding;
    return Boolean(
      binding?.fixtureVerified &&
        binding.ownerVerified &&
        bindingRegisteredInLane(
          context,
          lane,
          binding.localCheckRegistered,
          binding.ciCheckRegistered,
        ),
    );
  }
  const entry =
    language === "bun" ? bunTestEntry(context, name) : (context.pythonEntries?.get(name) ?? name);
  return unitRegisteredInRecipeBodies(context, entry, language, lane);
}

function bindingRegisteredInLane(
  context: ContractContext,
  lane: Set<string>,
  local: boolean,
  ci: boolean,
): boolean {
  if (lane === context.local) return local;
  if (lane === context.ci) return ci;
  return false;
}

function unitRegisteredInRecipeBodies(
  context: ContractContext,
  name: string,
  language: "bun" | "python" | "playwright",
  lane: Set<string>,
): boolean {
  const allowRtkProxyCommand = context.rtkProxyCommandVerified;
  return [...lane].some((recipe) => {
    const bodies =
      recipe === MOON_CACHE_RECIPE
        ? [runtimeAssetRecipeBody(context), runtimeUnusedRecipeBody(context)]
        : [context.recipes.get(recipe) ?? ""];
    return bodies.some((body) => {
      const lines = body.split("\n");
      const registeredLines =
        language === "bun" ? (removeClassicGenerationEvidenceCommands(lines) ?? lines) : lines;
      return registeredLines.some((line) =>
        language === "bun"
          ? bunSelection(context, unitCommand(line, allowRtkProxyCommand), name)
          : pythonSelection(context, unitCommand(line, allowRtkProxyCommand), name) ||
            pythonPerformanceTestSelection(context, unitCommand(line, allowRtkProxyCommand), name),
      );
    });
  });
}
