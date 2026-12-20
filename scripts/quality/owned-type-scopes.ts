import path from "node:path";
import type { z } from "zod";
import {
  inspectMathJaxDeclarations,
  MATHJAX_ABI,
  MATHJAX_DECL_PROFILE,
  MATHJAX_PROVENANCE,
  MATHJAX_RUNTIME,
  MATHJAX_TYPE_PROFILE,
} from "./mathjax-declaration-contract";
import { add, type ContractContext, type TypeScope } from "./owned-context";
import { PARSER_BODY_TYPE_PROFILES } from "./owned-playwright-paths";
import type { packageContract } from "./owned-policy-schemas";
import { staleIncludes, typeSkippingIssues, verifyTypecheckDispatch } from "./owned-source-safety";
import { queryTypeProject, typeProjectNames } from "./owned-type-projects";

function typeScope(context: ContractContext, name: string): TypeScope {
  const parsed = queryTypeProject(context.root, name);
  for (const authority of parsed.authorities)
    if (!context.tracked.has(authority)) add(context, "untracked-authority", authority);
  staleIncludes(
    context,
    name,
    parsed.include,
    path.posix.dirname(name) === "." ? "" : path.posix.dirname(name),
  );
  if (
    parsed.options.strict !== true ||
    parsed.options.noImplicitAny === false ||
    parsed.options.strictNullChecks === false
  )
    add(context, "type-project-not-strict", name);
  for (const option of [
    "noUnusedLocals",
    "noUnusedParameters",
    "useUnknownInCatchVariables",
  ] as const)
    if (parsed.options[option] !== true)
      add(context, "type-project-strict-check-missing", name, option);
  typeSkippingIssues(context, name, parsed.options);
  return {
    name,
    files: parsed.files,
    options: parsed.options,
  };
}
export function typeScopes(
  context: ContractContext,
  pkg: z.infer<typeof packageContract>,
): TypeScope[] {
  verifyTypecheckDispatch(context);
  const projects = typeProjectNames(pkg).map((name) => typeScope(context, name));
  if (
    context.visible.has(MATHJAX_RUNTIME) ||
    context.visible.has(MATHJAX_ABI) ||
    projects.some((project) => [MATHJAX_TYPE_PROFILE, MATHJAX_DECL_PROFILE].includes(project.name))
  ) {
    if (!context.tracked.has(MATHJAX_PROVENANCE))
      add(context, "untracked-authority", MATHJAX_PROVENANCE);
    const boundary = inspectMathJaxDeclarations(context.root, projects, (name) =>
      context.read(name),
    );
    for (const issue of boundary.issues)
      add(context, "mathjax-declaration-boundary-invalid", MATHJAX_TYPE_PROFILE, issue);
    context.mathJaxInputDigest = boundary.inputDigest;
  }
  return projects;
}
export function parserBodyOnloadTypeScopes(
  context: ContractContext,
  pkg: z.infer<typeof packageContract>,
): TypeScope[] {
  verifyTypecheckDispatch(context);
  const parserProfiles = new Set<string>(PARSER_BODY_TYPE_PROFILES);
  return typeProjectNames(pkg)
    .filter((name) => parserProfiles.has(name))
    .map((name) => typeScope(context, name));
}

export function isolatedStrictJsProfile(
  scope: TypeScope | undefined,
  files: ReadonlySet<string>,
): boolean {
  if (!scope) return false;
  const options = scope.options;
  return (
    scope.files.size === files.size &&
    [...files].every((name) => scope.files.has(name)) &&
    options.lib?.join("\0") === "es2024" &&
    options.types?.length === 0 &&
    [
      options.strict,
      options.noImplicitAny,
      options.strictNullChecks,
      options.noUncheckedIndexedAccess,
      options.exactOptionalPropertyTypes,
      options.useUnknownInCatchVariables,
      options.noUnusedLocals,
      options.noUnusedParameters,
      options.allowJs,
      options.checkJs,
      options.noEmit,
    ].every((value) => value === true) &&
    options.skipLibCheck !== true &&
    options.skipDefaultLibCheck !== true &&
    options.noCheck !== true
  );
}
