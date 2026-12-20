import { compositeActionPaths } from "../html/ci-action-sources";
import type { ContractContext } from "./owned-context";
import {
  PARSER_BODY_CANONICAL,
  PARSER_BODY_HOST,
  PARSER_BODY_OUTPUT,
  PARSER_BODY_PRODUCER,
  PARSER_BODY_TEST,
  PARSER_BODY_TYPE_PROFILES,
} from "./owned-playwright-paths";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";

export function parserBodyOnloadPaths(context: ContractContext): {
  inputs: string[];
  paths: string[];
} {
  const inputs = [
    PARSER_BODY_CANONICAL,
    PARSER_BODY_HOST,
    PARSER_BODY_PRODUCER,
    PARSER_BODY_TEST,
    PARSER_BODY_OUTPUT,
  ];
  const authorities = [
    "package.json",
    "bun.lock",
    "biome.json",
    ...PARSER_BODY_TYPE_PROFILES,
    "Justfile",
    "scripts/html/harness-contract-policy.json",
    context.policy.ciWorkflow,
    ...compositeActionPaths(Bun.YAML.parse(context.read(context.policy.ciWorkflow)), context.read),
  ];
  return { inputs, paths: [...inputs, ...authorities] };
}
export function emptyParserBodyOnloadBinding(
  inputs: string[],
): OwnedValidationReport["parserBodyOnload"] {
  return {
    path: PARSER_BODY_OUTPUT,
    canonical: PARSER_BODY_CANONICAL,
    hostDeclaration: PARSER_BODY_HOST,
    producer: PARSER_BODY_PRODUCER,
    unitTest: PARSER_BODY_TEST,
    inputPaths: inputs,
    inputDigest: sha(""),
    outputSha256: sha(""),
    producerVerified: false,
    biomeIncluded: false,
    canonicalTypeScope: false,
    producerTypeScope: false,
    outputTypeBoundary: "generated-from-strict-typescript",
    localCheckRegistered: false,
    ciCheckRegistered: false,
    localTestRegistered: false,
    ciTestRegistered: false,
    byteVerification: "not-executed",
  };
}
