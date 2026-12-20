import { execFileSync } from "node:child_process";
import path from "node:path";
import type { z } from "zod";
import { RUNTIME_ASSET_OTHER_RECIPE } from "./owned-asset-paths";
import { add, type ContractContext, included, read, type TypeScope } from "./owned-context";
import { MOON_CACHE_OWNER_AST } from "./owned-input-paths";
import { emptyParserBodyOnloadBinding, parserBodyOnloadPaths } from "./owned-parser-paths";
import {
  parserBindingContents,
  parserBindingPathsSafe,
  parserProducerVerified,
  parserRecipeHas,
  typeScopeHas,
} from "./owned-parser-producer";
import {
  PARSER_BODY_CANONICAL,
  PARSER_BODY_CHECK_RECIPE,
  PARSER_BODY_HOST,
  PARSER_BODY_OUTPUT,
  PARSER_BODY_PRODUCER,
  PARSER_BODY_TEST,
  PARSER_BODY_TEST_RECIPE,
  PARSER_BODY_TYPE_PROFILES,
} from "./owned-playwright-paths";
import { type biomeContract, moonOwnerAstResult } from "./owned-policy-schemas";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";

export function moonOwnerAstBinding(
  root: string,
  ownerSource: string,
): z.infer<typeof moonOwnerAstResult> | undefined {
  try {
    // 宣言された helper と実際に実行する固定 module の実体を一致させる。
    if (
      read(root, MOON_CACHE_OWNER_AST) !==
      read(path.resolve(import.meta.dir, "../.."), MOON_CACHE_OWNER_AST)
    )
      return undefined;
    const result: unknown = JSON.parse(
      execFileSync("python3", [path.join(import.meta.dir, "owned_python_owner_contract.py")], {
        encoding: "utf8",
        input: ownerSource,
      }),
    );
    const parsed = moonOwnerAstResult.safeParse(result);
    if (
      parsed.success &&
      parsed.data.valid &&
      parsed.data.limitations[0] ===
        "Checks supported AST structure, CLI entry, scheduler barrier assertions, and early returns only." &&
      parsed.data.limitations[1] ===
        "Does not execute or prove external Moon, Bun, filesystem, or subprocess behavior."
    )
      return parsed.data;
    return undefined;
  } catch {
    return undefined;
  }
}
export function parserBodyOnloadBinding(
  context: ContractContext,
  biome: z.infer<typeof biomeContract>,
  types: TypeScope[],
): OwnedValidationReport["parserBodyOnload"] {
  const { inputs, paths } = parserBodyOnloadPaths(context);
  if (!inputs.some((name) => context.visible.has(name)))
    return emptyParserBodyOnloadBinding(inputs);
  const inputsSafe = parserBindingPathsSafe(context, paths);
  const content = parserBindingContents(context, paths);
  const producerVerified = parserProducerVerified(content, inputsSafe);
  if (!producerVerified)
    add(
      context,
      "parser-body-onload-producer-unverified",
      PARSER_BODY_OUTPUT,
      PARSER_BODY_PRODUCER,
    );

  const canonicalTypeScope = typeScopeHas(types, PARSER_BODY_TYPE_PROFILES[0], [
    PARSER_BODY_CANONICAL,
    PARSER_BODY_HOST,
  ]);
  const producerTypeScope = typeScopeHas(types, PARSER_BODY_TYPE_PROFILES[1], [
    PARSER_BODY_PRODUCER,
    PARSER_BODY_TEST,
  ]);
  if (!canonicalTypeScope)
    add(context, "parser-body-onload-type-scope-unverified", PARSER_BODY_CANONICAL);
  if (!producerTypeScope)
    add(context, "parser-body-onload-type-scope-unverified", PARSER_BODY_PRODUCER);

  const biomeIncluded = included(PARSER_BODY_OUTPUT, biome.files.includes);
  if (!biomeIncluded) add(context, "biome-scope-missing", PARSER_BODY_OUTPUT);
  const checkCommand = ["bun", PARSER_BODY_PRODUCER, "--check"];
  const testCommand = ["bun", "test", "--path-ignore-patterns", "tmp/**", `./${PARSER_BODY_TEST}`];
  const checkCommandPresent = parserRecipeHas(context, PARSER_BODY_CHECK_RECIPE, checkCommand);
  const testCommandPresent = parserRecipeHas(context, PARSER_BODY_TEST_RECIPE, testCommand);
  const testRecipe = context.recipes.has(RUNTIME_ASSET_OTHER_RECIPE)
    ? RUNTIME_ASSET_OTHER_RECIPE
    : PARSER_BODY_TEST_RECIPE;
  const localCheckRegistered =
    producerVerified && checkCommandPresent && context.local.has(PARSER_BODY_CHECK_RECIPE);
  const ciCheckRegistered =
    producerVerified && checkCommandPresent && context.ci.has(PARSER_BODY_CHECK_RECIPE);
  const localTestRegistered =
    producerVerified && testCommandPresent && context.local.has(testRecipe);
  const ciTestRegistered = producerVerified && testCommandPresent && context.ci.has(testRecipe);
  if (!localCheckRegistered || !ciCheckRegistered)
    add(context, "parser-body-onload-check-unregistered", PARSER_BODY_CHECK_RECIPE);
  if (!localTestRegistered || !ciTestRegistered)
    add(context, "parser-body-onload-test-unregistered", PARSER_BODY_TEST_RECIPE);

  const inputDigest = sha(
    paths.map((name) => `${name}\0${sha(content.get(name) ?? "")}\n`).join(""),
  );
  const outputSha256 = sha(content.get(PARSER_BODY_OUTPUT) ?? "");
  const binding: OwnedValidationReport["parserBodyOnload"] = {
    path: PARSER_BODY_OUTPUT,
    canonical: PARSER_BODY_CANONICAL,
    hostDeclaration: PARSER_BODY_HOST,
    producer: PARSER_BODY_PRODUCER,
    unitTest: PARSER_BODY_TEST,
    inputPaths: paths,
    inputDigest,
    outputSha256,
    producerVerified,
    biomeIncluded,
    canonicalTypeScope,
    producerTypeScope,
    outputTypeBoundary: "generated-from-strict-typescript",
    localCheckRegistered,
    ciCheckRegistered,
    localTestRegistered,
    ciTestRegistered,
    byteVerification: "not-executed",
  };
  context.parserBodyOnloadBinding = binding;
  return binding;
}
