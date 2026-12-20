import { removeClassicGenerationEvidenceCommands } from "./owned-asset-normalization";
import { bunSelection } from "./owned-bun-target";
import type { ContractContext } from "./owned-context";
import { MOON_CACHE_FIXTURE } from "./owned-input-paths";
import { PARSER_BODY_TEST } from "./owned-playwright-paths";
import { registeredRecipe } from "./owned-unit-recipes";
import { bunTestEntry } from "./registered-test-owners";

export function bunRegistered(context: ContractContext, name: string, lane: Set<string>): boolean {
  if (name === PARSER_BODY_TEST) {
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
  if (name === MOON_CACHE_FIXTURE) {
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
  const entry = bunTestEntry(context, name);
  return registeredRecipe(
    context,
    lane,
    (words) => bunSelection(context, words, entry),
    (lines) => removeClassicGenerationEvidenceCommands(lines) ?? lines,
  );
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
