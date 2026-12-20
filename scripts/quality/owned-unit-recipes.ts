import { runtimeAssetRecipeBody, runtimeUnusedRecipeBody } from "./owned-asset-recipes";
import type { ContractContext } from "./owned-context";
import { MOON_CACHE_RECIPE } from "./owned-input-paths";
import { unitCommand } from "./owned-unit-commands";

export function registeredRecipe(
  context: ContractContext,
  lane: Set<string>,
  matches: (words: string[]) => boolean,
  select: (lines: string[]) => string[] = (lines) => lines,
): boolean {
  const allowRtkProxyCommand = context.rtkProxyCommandVerified;
  return [...lane].some((recipe) => {
    const bodies =
      recipe === MOON_CACHE_RECIPE
        ? [runtimeAssetRecipeBody(context), runtimeUnusedRecipeBody(context)]
        : [context.recipes.get(recipe) ?? ""];
    return bodies.some((body) =>
      select(body.split("\n")).some((line) => matches(unitCommand(line, allowRtkProxyCommand))),
    );
  });
}
