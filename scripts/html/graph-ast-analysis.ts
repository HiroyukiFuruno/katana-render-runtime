import { parseSync } from "@swc/core";
import { astNodes } from "./graph-ast-nodes";
import {
  functionNamed,
  functionStatements,
  initializedCall,
  initializedVariables,
} from "./graph-ast-syntax";
import { callArguments, importKey, memberOf, parameterKey } from "./graph-ast-syntax-helpers";
import { identifierKey, literal, object } from "./graph-foundation";
import { nodePathBindings } from "./graph-shell-process";

export function initializedMember(
  fn: Record<string, unknown> | undefined,
  name: string,
  key: string | undefined,
  property: string,
): { key: string; index: number } | undefined {
  for (const { declaration, index } of initializedVariables(fn, name)) {
    const id = identifierKey(declaration.id);
    if (id && memberOf(declaration.init, key, property)) return { key: id, index };
  }
  return undefined;
}

export function unchangedParameter(
  fn: Record<string, unknown> | undefined,
  key: string | undefined,
): boolean {
  return (
    key !== undefined &&
    !astNodes(fn).some(
      (node) =>
        ["AssignmentExpression", "UpdateExpression"].includes(String(node.type)) &&
        astNodes(node.left ?? node.argument).some((target) => identifierKey(target) === key),
    )
  );
}

export function buildArguments(args: unknown[] | undefined, input: string | undefined): boolean {
  return (
    args?.length === 3 &&
    ["buildReceipt", "binary", "runtime"].every((property, index) =>
      memberOf(args[index], input, property),
    )
  );
}

export function nativeProducerVerified(source: string | undefined): boolean {
  if (!source) return false;
  const module = parseSync(source, { syntax: "typescript" }) as unknown as Record<string, unknown>;
  const verifier = importKey(module, "./native-build-receipt", "verifyNativeBuildReceipt");
  const prepare = functionNamed(module, "prepareRender");
  const run = functionNamed(module, "run");
  const before = initializedCall(prepare, "build", verifier);
  const prepared = initializedCall(run, "prepared", identifierKey(prepare?.identifier));
  const batchKey = identifierKey(functionNamed(module, "renderFixtures")?.identifier);
  // 下流が同じparameterを使っても、未検証入力でbatchを追加起動してはならない。
  if (!batchKey || astNodes(module).filter((node) => identifierKey(node) === batchKey).length !== 2)
    return false;
  const rows = initializedCall(run, "rows", batchKey);
  const rendered = initializedCall(run, "renderedResult", batchKey);
  const renderedRows = initializedMember(run, "rows", rendered?.key, "rows");
  const batch = rows ?? rendered;
  const after = initializedCall(run, "afterBuild", verifier);
  return (
    buildArguments(before?.args, parameterKey(prepare, 0)) &&
    prepared?.args.length === 1 &&
    identifierKey(prepared.args[0]) === parameterKey(run, 0) &&
    batch !== undefined &&
    (rows !== undefined || renderedRows !== undefined) &&
    prepared.index < batch.index &&
    (rows !== undefined || (renderedRows !== undefined && batch.index < renderedRows.index)) &&
    after !== undefined &&
    (renderedRows?.index ?? batch.index) < after.index &&
    buildArguments(after.args, parameterKey(run, 0)) &&
    memberOf(batch.args[2], prepared.key, "build") &&
    identifierKey(batch.args[1]) === parameterKey(run, 0) &&
    unchangedParameter(prepare, parameterKey(prepare, 0)) &&
    unchangedParameter(run, parameterKey(run, 0)) &&
    nativeFixtureRoute(module)
  );
}

export function nativeFixtureRoute(module: Record<string, unknown>): boolean {
  const fixtures = functionNamed(module, "renderFixtures");
  const fixture = functionNamed(module, "renderFixture");
  const wrapper = importKey(module, "./native-cli-process", "spawnNativeCli");
  if (!wrapper || astNodes(module).filter((node) => identifierKey(node) === wrapper).length !== 2)
    return false;
  const launch = initializedCall(fixture, "child", wrapper);
  const input = parameterKey(fixture, 1);
  const fixtureKey = identifierKey(fixture?.identifier);
  const nodes = astNodes(module);
  const calls = nodes.filter(
    (node) => node.type === "CallExpression" && identifierKey(node.callee) === fixtureKey,
  );
  // 正規呼出しを一つ残して、別入力の呼出しやaliasを追加する抜け穴を拒否する。
  const paired =
    fixtureKey !== undefined &&
    calls.length > 0 &&
    nodes.filter((node) => identifierKey(node) === fixtureKey).length === calls.length + 1 &&
    calls.every((node) => {
      const args = callArguments(node, fixtureKey);
      return (
        args?.length === 3 &&
        identifierKey(args[1]) === parameterKey(fixtures, 1) &&
        identifierKey(args[2]) === parameterKey(fixtures, 2)
      );
    });
  return (
    paired &&
    launch !== undefined &&
    memberOf(launch.args[0], input, "binary") &&
    unchangedParameter(fixtures, parameterKey(fixtures, 1)) &&
    unchangedParameter(fixture, input)
  );
}

export function collectorSourceVerified(module: Record<string, unknown>): string | undefined {
  const collector = functionNamed(module, "collectorPath");
  if (!collector || (Array.isArray(collector.params) && collector.params.length !== 0))
    return undefined;
  const statements = functionStatements(collector);
  const returned = object(statements.length === 1 ? statements[0]?.argument : undefined);
  const callee = object(returned?.callee);
  const args = Array.isArray(returned?.arguments) ? returned.arguments : [];
  const directory = object(object(args[0])?.expression);
  const directoryCallee = object(directory?.callee);
  const directoryArgs = Array.isArray(directory?.arguments) ? directory.arguments : [];
  const urlArgs = callArguments(
    object(directoryArgs[0])?.expression,
    importKey(module, "node:url", "fileURLToPath"),
  );
  const meta = object(urlArgs?.[0]);
  const paths = nodePathBindings(module);
  if ([...paths].some((key) => !unchangedParameter(module, key))) return undefined;
  if (
    returned?.type !== "CallExpression" ||
    !memberOf(callee, identifierKey(callee?.object), "join") ||
    !paths.has(identifierKey(callee?.object) ?? "") ||
    args.length !== 2 ||
    literal(object(args[1])?.expression) !== "browser-process-observe.py"
  )
    return undefined;
  if (
    directory?.type !== "CallExpression" ||
    !memberOf(directoryCallee, identifierKey(callee?.object), "dirname") ||
    directoryArgs.length !== 1 ||
    urlArgs?.length !== 1 ||
    meta?.type !== "MemberExpression" ||
    object(meta.object)?.type !== "MetaProperty" ||
    object(meta.object)?.kind !== "import.meta" ||
    object(meta.property)?.value !== "url"
  )
    return undefined;
  return identifierKey(collector.identifier);
}
