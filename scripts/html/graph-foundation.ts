import { z } from "zod";

export const strings = z.array(z.string());

export const policyContract = z.object({
  schema: z.literal(1),
  codeRoots: strings,
  localRecipes: strings,
  localBridge: z.object({ recipe: z.string(), source: z.string() }),
  ciWorkflow: z.string(),
  recipeDispatch: z.record(z.string(), z.object({ source: z.string(), recipes: strings })),
  python: z
    .object({ lintRecipe: z.string(), typeRecipe: z.string(), ruff: z.string(), mypy: z.string() })
    .optional(),
  rust: z.object({ lintRecipe: z.string(), workspace: z.string() }).optional(),
  moon: z
    .object({
      workspace: z.string(),
      config: z.string(),
      project: z.string(),
      entry: z.string(),
      barrier: z.string(),
      ciJob: z.string(),
      requiredStatic: strings,
      requiredHeavy: strings,
      ciEntry: z.string().optional(),
      downstreamJob: z.string().optional(),
      ciRequiredStatic: strings.optional(),
      ciBeforeHeavy: strings.optional(),
    })
    .optional(),
});

export type ContractPolicy = z.infer<typeof policyContract>;

export interface ExecutionGraph {
  local: Set<string>;
  ci: Set<string>;
  errors: string[];
  localRecipes?: Set<string>;
  ciRecipes?: Set<string>;
  unitExecutableBindings?: Array<UnitExecutableBinding & { lane: "local" | "ci" }>;
  externalToolBindings?: Array<ExternalToolBinding & { lane: "local" | "ci" }>;
  nativeConsumerBindings?: Array<NativeConsumerBinding & { lane: "local" | "ci" }>;
}

export interface NativeConsumerBinding {
  proofKind: "source-ownership-classification";
  artifactVerified: false;
  executionVerified: false;
  caller: string;
  callerSourceSha256: string;
  function: string;
  argvClass: "html-feature-lib-test" | "html-toc-lib-test" | "html-fidelity-example";
  swcVersion: string;
  manifest: string;
  entrypoint: string;
  expectedProducerSources: Array<{ path: string; sourceSha256: string }>;
}

export interface ExternalToolRequest {
  kind: "typescript-bootstrap";
  caller: string;
  target: string;
  executable: "process.execPath";
  argvClass: "typescript-show-config-safe-project";
  callerSourceSha256: string;
  callerAstSha256: string;
  swcVersion: string;
}

export interface ExternalToolBinding extends ExternalToolRequest {
  packageName: "typescript";
  packageVersion: "7.1.2";
  verification: "observed-local-pins";
  artifactVerified: false;
  inputPins: Array<{ name: string; physicalPath: string; sha256: string }>;
  runtime: { kind: "bun"; version: "1.4.5"; path: string; sha256: string };
  lockIdentities: Array<{
    name: string;
    version: string;
    defaultRegistry: boolean;
    integrity: string;
  }>;
}

export type ExternalToolResolver = (
  request: ExternalToolRequest,
) => ExternalToolBinding | undefined;

export interface UnitExecutableBinding {
  proofKind: "reviewed-canonical-unit-source";
  artifactVerified: false;
  caller: string;
  callerSourceSha256: string;
  callerAstSha256: string;
  wrapper: string;
  wrapperSourceSha256: string;
  wrapperAstSha256: string;
  swcVersion: string;
  executions: Array<
    | { kind: "unit-self-runtime-version"; executable: "process.execPath"; argv: ["--version"] }
    | {
        kind: "unit-known-absent-temp-path";
        executable: "streamFixture().missingBinary";
        argv: [[], ["--version"]];
      }
    | {
        kind: "unit-self-runtime-temp-environment";
        executable: "process.execPath";
        argv: ["-e", "childProgram"];
        temporaryDirectory: "tempRoots.entries().tempRoot";
      }
    | {
        kind: "unit-runtime-asset-compressor-cli";
        executable: "process.execPath";
        script: "scripts/runtime-assets/runtime-package-asset-compressor.ts";
        argv: [
          ["--write", "--zenuml-only"],
          ["--zenuml-only", "--check"],
          ["--check", "--zenuml-only"],
        ];
        cwd: "temporaryRoot()";
        stdio: { stdout: "pipe"; stderr: "pipe" };
      }
  >;
}

export interface SourceCodeContext {
  name: string;
  importer?: string;
  importerSource?: string;
  read: (name: string) => string | undefined;
  onUnitBinding?: (binding: UnitExecutableBinding) => void;
  onNativeConsumerBinding?: (binding: NativeConsumerBinding) => void;
  resolveExternalTool?: ExternalToolResolver;
  onExternalToolBinding?: (binding: ExternalToolBinding) => void;
}

export type ManagedCodeResolver = (reference: string, importer: string | undefined) => string;

export const isCode = (name: string): boolean => /\.(?:[cm]?[jt]sx?|py|sh|rs)$/.test(name);

export const object = (value: unknown): Record<string, unknown> | undefined =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;

export const literal = (value: unknown): string | undefined => {
  const node = object(value);
  return node?.type === "StringLiteral" && typeof node.value === "string" ? node.value : undefined;
};

export function staticString(value: unknown, bindings: Map<string, string>): string | undefined {
  const node = object(value);
  if (node?.type === "StringLiteral")
    return typeof node.value === "string" ? node.value : undefined;
  if (node?.type === "TemplateLiteral") {
    const expressions = Array.isArray(node.expressions) ? node.expressions : [];
    const quasis = Array.isArray(node.quasis) ? node.quasis : [];
    const cooked = object(quasis[0])?.cooked;
    return expressions.length === 0 && quasis.length === 1 && typeof cooked === "string"
      ? cooked
      : undefined;
  }
  return node?.type === "Identifier" ? bindings.get(identifierKey(node) ?? "") : undefined;
}

export function assignmentTarget(node: Record<string, unknown>): unknown {
  if (node.type === "AssignmentExpression") return node.left;
  if (node.type === "UpdateExpression") return node.argument;
  return node.type === "ForInStatement" || node.type === "ForOfStatement" ? node.left : undefined;
}

export function identifierKey(value: unknown): string | undefined {
  const node = object(value);
  return node?.type === "Identifier" ? `${node.value}:${node.ctxt}` : undefined;
}
