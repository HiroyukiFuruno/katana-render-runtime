import {
  callArguments,
  functionStatements,
  importKey,
  initializedCall,
  memberOf,
} from "./graph-ast-syntax";
import { object } from "./graph-foundation";
import { nativeParameterKey } from "./graph-native-consumers";
import { identifierKey } from "./graph-shell-process";

export function nativeMemberChain(value: unknown, parts: string[]): boolean {
  let node = object(value);
  if (parts.length < 2) return false;
  const properties: string[] = [];
  while (node?.type === "MemberExpression") {
    const property = object(node.property);
    if (property?.type !== "Identifier") return false;
    properties.push(String(property.value));
    node = object(node.object);
  }
  return (
    identifierKey(node) === parts[0] && properties.reverse().join(".") === parts.slice(1).join(".")
  );
}

export function nativeFeatureValue(properties: Record<string, unknown>[], name: string): unknown {
  const found = properties.filter(
    (property) =>
      property.type === "KeyValueProperty" &&
      object(property.key)?.type === "Identifier" &&
      object(property.key)?.value === name,
  );
  return found.length === 1 ? found[0]?.value : undefined;
}

export function nativeVariableKey(fn: Record<string, unknown>, name: string): string | undefined {
  for (const statement of functionStatements(fn)) {
    if (statement.type !== "VariableDeclaration") continue;
    const declarations = Array.isArray(statement.declarations) ? statement.declarations : [];
    for (const value of declarations) {
      const id = object(object(value)?.id);
      if (id?.value === name) return identifierKey(id);
    }
  }
  return undefined;
}

export function nativeFeatureEnvironment(
  module: Record<string, unknown>,
  fn: Record<string, unknown>,
  call: Record<string, unknown>,
  catalog: boolean,
): boolean {
  const args = Array.isArray(call.arguments) ? call.arguments : [];
  const names = [
    "KRR_HTML_FEATURE_INPUT",
    "KRR_HTML_FEATURE_EXPRESSION",
    "KRR_HTML_FEATURE_NONCE",
    "KRR_HTML_FEATURE_CASE",
    "KRR_HTML_FEATURE_BINARY_SHA256",
    "KRR_HTML_FEATURE_WIDTH",
    "KRR_HTML_FEATURE_HEIGHT",
    "KRR_HTML_FEATURE_OUTPUT",
    ...(catalog ? ["KRR_HTML_FEATURE_OPERATION_JSON"] : []),
  ];
  const entries = nativeFeatureEnvironmentEntries(args[1], names);
  if (!entries) return false;
  const parameter = (index: number) => nativeParameterKey(fn, index);
  const request = parameter(4);
  const viewport = catalog ? [request ?? "", "viewport"] : [parameter(5) ?? ""];
  const stringPropertyMatches = (name: string, parts: string[]) => {
    const value = object(nativeFeatureValue(entries, name));
    const stringArgs = callArguments(value, "String:1");
    return stringArgs?.length === 1 && nativeMemberChain(stringArgs[0], parts);
  };
  const nonce = initializedCall(fn, "nonce", importKey(module, "node:crypto", "randomUUID"));
  const sourceSha = initializedCall(
    fn,
    "sourceSha256",
    importKey(module, "./reference-capture", "sha256File"),
  );
  const binarySha = initializedCall(
    fn,
    "binarySha256",
    importKey(module, "./reference-capture", "sha256File"),
  );
  const operationKey = nativeVariableKey(fn, "operation");
  const operation = object(nativeFeatureValue(entries, "KRR_HTML_FEATURE_OPERATION_JSON"));
  const operationCallee = object(operation?.callee);
  const operationArgs = Array.isArray(operation?.arguments) ? operation.arguments : [];
  const caseValue = object(nativeFeatureValue(entries, "KRR_HTML_FEATURE_CASE"));
  const caseMatches = catalog
    ? nativeMemberChain(caseValue, [request ?? "", "caseId"])
    : identifierKey(caseValue) === request;
  const checks = [
    identifierKey(nativeFeatureValue(entries, "KRR_HTML_FEATURE_INPUT")) === parameter(1),
    identifierKey(nativeFeatureValue(entries, "KRR_HTML_FEATURE_EXPRESSION")) === parameter(2),
    identifierKey(nativeFeatureValue(entries, "KRR_HTML_FEATURE_NONCE")) === nonce?.key,
    caseMatches,
    identifierKey(nativeFeatureValue(entries, "KRR_HTML_FEATURE_BINARY_SHA256")) === binarySha?.key,
    stringPropertyMatches("KRR_HTML_FEATURE_WIDTH", [...viewport, "width"]),
    stringPropertyMatches("KRR_HTML_FEATURE_HEIGHT", [...viewport, "height"]),
    identifierKey(nativeFeatureValue(entries, "KRR_HTML_FEATURE_OUTPUT")) === parameter(3),
    nonce?.args.length === 0,
    sourceSha?.args.length === 1 && identifierKey(sourceSha.args[0]) === parameter(1),
    binarySha?.args.length === 1 && identifierKey(binarySha.args[0]) === parameter(0),
    !catalog ||
      (memberOf(operationCallee, "JSON:1", "stringify") &&
        operationArgs.length === 1 &&
        !object(operationArgs[0])?.spread &&
        identifierKey(object(operationArgs[0])?.expression) === operationKey),
  ];
  return checks.every(Boolean);
}

export function nativeFeatureEnvironmentEntries(
  argument: unknown,
  names: string[],
): Record<string, unknown>[] | undefined {
  const options = object(object(argument)?.expression);
  const optionProperties = Array.isArray(options?.properties)
    ? options.properties.map(object).filter((value): value is Record<string, unknown> => !!value)
    : [];
  const envProperty = object(optionProperties[0]);
  if (
    optionProperties.length !== 1 ||
    envProperty?.type !== "KeyValueProperty" ||
    object(envProperty.key)?.value !== "env"
  )
    return undefined;
  const env = object(envProperty.value);
  const properties = Array.isArray(env?.properties)
    ? env.properties.map(object).filter((value): value is Record<string, unknown> => !!value)
    : [];
  const spreads = properties.filter((property) => property.type === "SpreadElement");
  const entries = properties.filter((property) => property.type === "KeyValueProperty");
  const spreadSource = object(spreads[0]?.arguments);
  return properties.length === names.length + 1 &&
    spreads.length === 1 &&
    spreadSource?.type === "MemberExpression" &&
    identifierKey(spreadSource.object) === "process:1" &&
    object(spreadSource.property)?.value === "env" &&
    names.every((name) => nativeFeatureValue(entries, name) !== undefined)
    ? entries
    : undefined;
}
