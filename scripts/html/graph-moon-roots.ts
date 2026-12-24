import { type ContractPolicy, object } from "./graph-foundation";
import { biomeBootstrapDispatchVerified, moonBarrier } from "./graph-moon-barrier";
import { ciMoonLeaves, localMoonRegistered } from "./graph-moon-ci-leaves";
import { moonCoverageGraphVerified } from "./graph-moon-coverage";
import { moonTasks } from "./graph-moon-tasks";
import { yamlRecord } from "./graph-recipe-imports";
import { shellWords } from "./graph-shell-syntax";

export function moonBootstrapLeaves(
  moon: NonNullable<ContractPolicy["moon"]>,
  recipes: Map<string, string>,
  errors: string[],
): string[] {
  if (!moon.requiredStatic.includes("rust-facts-host-prebuild")) return [];
  if (biomeBootstrapDispatchVerified(recipes)) return ["biome"];
  errors.push("Biome bootstrap dispatch differs");
  return [];
}

export const REVIEWED_MOON_VERSION = "2.6.10";

export function moonRoots(
  policy: ContractPolicy,
  read: (name: string) => string | undefined,
  recipes: Map<string, string>,
  errors: string[],
): { local: string[]; ci: string[] } {
  const moon = policy.moon;
  if (!moon) throw new Error("moon policy missing");
  const workspace = yamlRecord(read(moon.workspace));
  const cache = object(workspace.cache);
  const cas = object(cache?.cas);
  const experiments = object(workspace.experiments);
  if (
    object(workspace.projects)?.[moon.project] !== "." ||
    workspace.versionConstraint !== `=${REVIEWED_MOON_VERSION}` ||
    cas?.verifyIntegrity !== true ||
    experiments?.casOutputsCache !== true
  )
    throw new Error("moon version, project, and verified CAS cache binding differs");
  const tasks = moonTasks(yamlRecord(read(moon.config)), moon.project);
  moonCoverageGraphVerified(moon, tasks, recipes, read("Justfile") ?? "", errors);
  const reachable = moonBarrier(moon, tasks, errors, policy.rust);
  const leaves = [...reachable].flatMap((name) => tasks.get(name)?.leaf ?? []);
  leaves.push(...moonBootstrapLeaves(moon, recipes, errors));
  if (
    reachable.has("runtime-asset-script-test") &&
    recipes.get("runtime-asset-script-test")?.trim() !==
      "bun run moon exec krr:runtime-asset-script-test"
  )
    errors.push("runtime script Moon wrapper differs");
  if (reachable.has("runtime-asset-script-test")) leaves.push("runtime-asset-script-test");
  const root = recipes.get(policy.localBridge.recipe) ?? "";
  const bridge = read(policy.localBridge.source) ?? "";
  const localRegistered = localMoonRegistered(policy, read, bridge, root, errors);
  const workflow = yamlRecord(read(policy.ciWorkflow));
  let ci: string[] = [];
  try {
    ci = ciMoonLeaves(
      moon,
      workflow,
      tasks,
      recipes,
      leaves,
      policy.localBridge.recipe,
      read,
      errors,
    );
  } catch (error) {
    errors.push(error instanceof Error ? error.message : String(error));
  }
  return { local: localRegistered ? leaves : [], ci };
}

export function recipeRoots(
  policy: ContractPolicy,
  read: (name: string) => string | undefined,
  recipes: Map<string, string>,
  errors: string[],
): { local: string[]; ci: string[] } {
  if (policy.moon) {
    try {
      return moonRoots(policy, read, recipes, errors);
    } catch (error) {
      errors.push(
        `moon contract invalid: ${error instanceof Error ? error.message : String(error)}`,
      );
      return { local: [], ci: [] };
    }
  }
  const bridge = read(policy.localBridge.source) ?? "";
  const root = recipes.get(policy.localBridge.recipe) ?? "";
  if (!root.includes(policy.localBridge.source)) errors.push("local bridge is not invoked");
  for (const recipe of policy.localRecipes) {
    if (!bridge.includes(`Lane("assets", "${recipe}")`))
      errors.push(`local bridge missing ${recipe}`);
  }
  const ci = [...(read(policy.ciWorkflow) ?? "").matchAll(/^\s*run:\s*just\s+(.+)$/gm)].flatMap(
    (match) => shellWords(match[1] ?? "").filter((word) => recipes.has(word)),
  );
  return { local: policy.localRecipes, ci };
}
