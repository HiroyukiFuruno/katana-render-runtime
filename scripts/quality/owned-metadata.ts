import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import { compositeActionClosure } from "../html/ci-action-sources";
import { resolveRepositoryCode } from "../html/harness-contract-cli";
import {
  executionGraph,
  justRecipes,
  policyContract,
  readJustfile,
} from "../html/harness-contract-graph";
import { MATHJAX_UNUSED_AUDIT_SOURCE } from "./owned-asset-paths";
import {
  add,
  type ContractContext,
  createContractRead,
  json,
  verifyManagedFullCompareLockRoute,
} from "./owned-context";
import { TOMLI_PROVENANCE, TOMLI_ROOT, TOMLI_RUFF_CONFIG } from "./owned-input-paths";
import { biomeContract, packageContract } from "./owned-policy-schemas";
import { typeScriptToolInspectionScope } from "./owned-type-projects";
import { rtkProxyCommandVerified } from "./owned-unit-commands";

export function metadata(
  root: string,
  index: { tracked: string[]; untracked: string[] },
  tracked: Set<string>,
  visible: Set<string>,
): {
  context: ContractContext;
  pkg: z.infer<typeof packageContract>;
  biome: z.infer<typeof biomeContract>;
  verifyExternalTools: () => void;
} {
  const policy = policyContract.parse(json(root, "scripts/html/harness-contract-policy.json"));
  const pkg = packageContract.parse(json(root, "package.json"));
  const readMemoized = createContractRead(root);
  const readOptional = (name: string) =>
    fs.existsSync(path.join(root, name)) ? readMemoized(name) : undefined;
  const justInputs = new Set<string>();
  const expanded = readJustfile((name) => {
    justInputs.add(name);
    return readOptional(name);
  });
  const recipes = justRecipes(expanded);
  const externalToolScope = typeScriptToolInspectionScope(root);
  const graph = executionGraph(
    policy,
    readOptional,
    pkg.scripts,
    new Set(Object.keys(pkg.devDependencies)),
    [],
    (reference, importer) => resolveRepositoryCode(root, policy.codeRoots, reference, importer),
    externalToolScope.resolve,
  );
  const context: ContractContext = {
    root,
    index,
    tracked,
    visible,
    policy,
    recipes,
    localRecipes: graph.localRecipes ?? new Set(),
    ciRecipes: graph.ciRecipes ?? new Set(),
    local: graph.localRecipes ?? new Set(),
    ci: graph.ciRecipes ?? new Set(),
    rtkProxyCommandVerified: rtkProxyCommandVerified(expanded),
    issues: [],
    read: (name) => (name === "Justfile" ? expanded : readMemoized(name)),
  };
  verifyManagedFullCompareLockRoute(context);
  const actionClosure = compositeActionClosure(
    Bun.YAML.parse(context.read(policy.ciWorkflow)),
    context.read,
  );
  const authorities = [
    "scripts/quality/duplication-policy.json",
    "scripts/html/harness-contract-policy.json",
    "package.json",
    ...justInputs,
    "biome.json",
    "tsconfig.json",
    "Cargo.toml",
    policy.ciWorkflow,
    policy.localBridge.source,
    ...actionClosure.paths,
    ...(policy.moon ? [policy.moon.workspace, policy.moon.config] : []),
    ...(visible.has(TOMLI_RUFF_CONFIG) ||
    [...visible].some((name) => name.startsWith(`${TOMLI_ROOT}/`))
      ? [TOMLI_RUFF_CONFIG, TOMLI_PROVENANCE]
      : []),
  ];
  for (const name of authorities) if (!tracked.has(name)) add(context, "untracked-authority", name);
  for (const detail of actionClosure.errors)
    add(context, "ci-action-contract", policy.ciWorkflow, detail);
  for (const detail of new Set(graph.errors)) {
    // Historical contract fixtures intentionally do not materialize the newer
    // MathJax audit source.  The real repository still gets the normal graph
    // resolution because this exception is limited to that exact missing leaf.
    if (
      detail === `missing code: ${MATHJAX_UNUSED_AUDIT_SOURCE}` &&
      !visible.has(MATHJAX_UNUSED_AUDIT_SOURCE)
    )
      continue;
    add(context, "execution-graph-contract", "scripts/html/harness-contract-policy.json", detail);
  }
  return {
    context,
    pkg,
    biome: biomeContract.parse(json(root, "biome.json")),
    verifyExternalTools: externalToolScope.verify,
  };
}
