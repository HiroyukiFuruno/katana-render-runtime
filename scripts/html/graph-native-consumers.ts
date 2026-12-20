import { callArguments, memberOf } from "./graph-ast-syntax";
import type { NativeConsumerBinding } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { identifierKey } from "./graph-shell-process";

export const HTML_NATIVE_CONSUMERS: Array<{
  caller: string;
  function: string;
  additionalFunctions?: string[];
  selector: string | undefined;
  sourceSha256?: string;
  argvClass: NativeConsumerBinding["argvClass"];
  entrypoint: string;
  producer: string;
}> = [
  {
    caller: "scripts/html/dynamic-fidelity.ts",
    function: "captureKrrState",
    additionalFunctions: ["captureKrrCatalogCondition"],
    selector: "writes_fixture_feature_state_interactive",
    argvClass: "html-feature-lib-test",
    entrypoint: "src/lib.rs",
    producer: "src/renderer/backends/html_interactive/tests/feature_diagnostic.rs",
  },
  {
    caller: "scripts/html/toc-fidelity.ts",
    function: "runTocProbe",
    selector: "writes_fixture_toc_diagnostic_when_requested",
    argvClass: "html-toc-lib-test",
    entrypoint: "src/lib.rs",
    producer: "src/renderer/backends/html_interactive/tests/toc_diagnostic.rs",
  },
  {
    caller: "scripts/html/writing-mode-geometry-capture.ts",
    function: "captureKrr",
    selector: undefined,
    sourceSha256: "fe67ee3f8057404c6a97469e7efee3015c8446361514be6da12b4f0a1e07ae2e",
    argvClass: "html-feature-lib-test",
    entrypoint: "src/lib.rs",
    producer:
      "src/renderer/backends/html_interactive/tests/feature_diagnostic_writing_mode_geometry.rs",
  },
  {
    caller: "scripts/html/fidelity-suite.ts",
    function: "runProbe",
    selector: undefined,
    argvClass: "html-fidelity-example",
    entrypoint: "examples/html_fidelity_probe.rs",
    producer: "examples/probe/frame.rs",
  },
];

export function nativeParameterKey(fn: Record<string, unknown>, index: number): string | undefined {
  const params = Array.isArray(fn.params) ? fn.params : [];
  const pat = object(object(params[index])?.pat);
  return identifierKey(pat?.type === "AssignmentPattern" ? pat.left : pat);
}

export function nativeStringArgument(
  value: unknown,
  key: string | undefined,
  property?: string,
): boolean {
  const args = callArguments(value, "String:1");
  return (
    key !== undefined &&
    args?.length === 1 &&
    (property ? memberOf(args[0], key, property) : identifierKey(args[0]) === key)
  );
}

export function nativeScrollArguments(value: unknown, key: string | undefined): boolean {
  const call = object(value);
  const args = Array.isArray(call?.arguments) ? call.arguments : [];
  const arrow = object(object(args[0])?.expression);
  const params = Array.isArray(arrow?.params) ? arrow.params : [];
  const properties = object(params[0])?.properties;
  const prop =
    Array.isArray(properties) && properties.length === 1 ? object(properties[0]) : undefined;
  const requested =
    prop?.type === "AssignmentPatternProperty" &&
    prop.value === null &&
    object(prop.key)?.value === "requested"
      ? identifierKey(prop.key)
      : undefined;
  const body = object(arrow?.body);
  const elements =
    body?.type === "ArrayExpression" && Array.isArray(body.elements) ? body.elements : [];
  return (
    call?.type === "CallExpression" &&
    memberOf(call.callee, key, "flatMap") &&
    args.length === 1 &&
    !object(args[0])?.spread &&
    arrow?.type === "ArrowFunctionExpression" &&
    arrow.async === false &&
    params.length === 1 &&
    requested !== undefined &&
    elements.length === 2 &&
    elements.every((element) => !object(element)?.spread) &&
    literal(object(elements[0])?.expression) === "--scroll-y" &&
    nativeStringArgument(object(elements[1])?.expression, requested)
  );
}

export function nativeExampleArguments(elements: unknown[], fn: Record<string, unknown>): boolean {
  const parameter = (index: number) => nativeParameterKey(fn, index);
  const expression = (index: number) => object(elements[index])?.expression;
  return (
    [0, 1, 2, 3, 4].every((index) => parameter(index) !== undefined) &&
    elements.length === 12 &&
    elements.slice(0, 11).every((element) => !object(element)?.spread) &&
    memberOf(expression(0), parameter(0), "binary") &&
    ["--input", "--output", "--width", "--height", "--scale"].every(
      (flag, index) => literal(expression(index * 2 + 1)) === flag,
    ) &&
    identifierKey(expression(2)) === parameter(1) &&
    identifierKey(expression(4)) === parameter(2) &&
    nativeStringArgument(expression(6), parameter(3), "width") &&
    nativeStringArgument(expression(8), parameter(3), "height") &&
    literal(expression(10)) === "1" &&
    !!object(elements[11])?.spread &&
    nativeScrollArguments(expression(11), parameter(4))
  );
}

export function nativeExampleEntrypoint(
  manifest: Record<string, unknown> | undefined,
  packageOptions: Record<string, unknown>,
  entrypoint: string,
): boolean {
  const examples = Array.isArray(manifest?.example) ? manifest.example : [];
  const explicit = examples
    .map(object)
    .filter((example) => example?.name === "html_fidelity_probe");
  return explicit.length === 0
    ? packageOptions.autoexamples !== false
    : explicit.length === 1 &&
        (explicit[0]?.path ?? "examples/html_fidelity_probe.rs") === entrypoint;
}
