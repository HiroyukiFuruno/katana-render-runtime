import type {
  ContractPolicy,
  ExecutionGraph,
  ExternalToolResolver,
} from "./harness-contract-graph";

export interface HarnessSnapshot {
  root: string;
  policy: ContractPolicy;
  graph: ExecutionGraph;
  codeFiles: string[];
  declaredCode: string[];
  tracked: Set<string>;
  biomeIncludes: string[];
  typeIncludes: string[];
  typeExcludes: string[];
  authorityFiles?: string[];
  javaScriptTyped?: (name: string) => boolean;
  externalToolResolver?: ExternalToolResolver;
  scopeMatches?: { biome: Record<string, number>; types: Record<string, number> };
  read: (name: string) => string | undefined;
}

export interface RegisteredSnapshot extends HarnessSnapshot {
  justfile: string;
  recipes: Map<string, string>;
}

export function recipeRegistered(name: string, snapshot: RegisteredSnapshot): boolean {
  return (
    snapshot.graph.localRecipes?.has(name) === true && snapshot.graph.ciRecipes?.has(name) === true
  );
}
