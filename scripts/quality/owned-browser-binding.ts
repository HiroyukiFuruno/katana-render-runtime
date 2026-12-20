import { browserReferenceClosure } from "./owned-browser-compiler";
import { add, type ContractContext, type TypeScope } from "./owned-context";
import {
  BROWSER_REFERENCE_CONSUMERS,
  BROWSER_REFERENCE_HELPERS,
  BROWSER_REFERENCE_HOST,
  BROWSER_REFERENCE_PROFILE,
} from "./owned-input-paths";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";
import { isolatedStrictJsProfile } from "./owned-type-scopes";

export function browserReferenceBinding(
  context: ContractContext,
  types: TypeScope[],
): OwnedValidationReport["browserReferenceHelpers"] {
  const presentPaths = [...BROWSER_REFERENCE_HELPERS].filter((name) => context.visible.has(name));
  const entries = Object.entries(BROWSER_REFERENCE_CONSUMERS);
  const selected = types.find((scope) => scope.name === BROWSER_REFERENCE_PROFILE);
  const active =
    presentPaths.length > 0 ||
    !!selected ||
    entries.slice(0, 2).some(([name]) => context.visible.has(name));
  const consumerSources = active
    ? entries.map(([name]) => ({
        path: name,
        sha256: context.visible.has(name) ? sha(context.read(name)) : null,
      }))
    : [];
  const consumerVerified =
    active &&
    entries.every(
      ([name, expected]) =>
        context.tracked.has(name) &&
        consumerSources.some((row) => row.path === name && row.sha256 === expected),
    );
  const typeProfileVerified = isolatedStrictJsProfile(
    selected,
    new Set([...BROWSER_REFERENCE_HELPERS, BROWSER_REFERENCE_HOST]),
  );
  const closure =
    active && typeProfileVerified
      ? browserReferenceClosure(context)
      : {
          compiledOwnedSources: [],
          compilerLibraryCount: 0,
          closureVerified: false,
          inputDigest: null,
        };
  const binding = {
    presentPaths,
    consumerSources,
    consumerVerified,
    typeProfile: BROWSER_REFERENCE_PROFILE,
    typeProfileVerified,
    ...closure,
  };
  if (active) browserReferenceIssues(context, binding);
  return binding;
}

function browserReferenceIssues(
  context: ContractContext,
  binding: OwnedValidationReport["browserReferenceHelpers"],
): void {
  for (const name of BROWSER_REFERENCE_HELPERS)
    if (!binding.presentPaths.includes(name))
      add(context, "browser-reference-helper-missing", name);
  if (!binding.consumerVerified)
    add(context, "browser-reference-consumer-unverified", BROWSER_REFERENCE_PROFILE);
  if (!binding.typeProfileVerified)
    add(context, "browser-reference-type-profile-unverified", BROWSER_REFERENCE_PROFILE);
  if (
    !binding.closureVerified &&
    !context.issues.some((issue) => issue.code === "browser-reference-closure-unverified")
  )
    add(context, "browser-reference-closure-unverified", BROWSER_REFERENCE_PROFILE);
}
