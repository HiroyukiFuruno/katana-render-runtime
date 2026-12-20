import { unchangedParameter } from "./graph-ast-analysis";
import { functionStatements } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import {
  bunSpawnSyncCall,
  identifierUsesAre,
  type namedCallInitializer,
} from "./graph-facts-width-analysis";
import { literal, object } from "./graph-foundation";
import { identifierKey } from "./graph-shell-process";

export function nativeWidthLocalBindingsVerified(
  fn: Record<string, unknown>,
  sourceRoot: string | undefined,
  sourceCanonical: unknown[] | undefined,
  repository: ReturnType<typeof namedCallInitializer>,
  actualSource: ReturnType<typeof namedCallInitializer>,
  argvValues: unknown[],
  cwd: Record<string, unknown> | undefined,
): boolean {
  if (!sourceRoot || !sourceCanonical || !repository || !actualSource) return false;
  const sourceParameter = object(object(Array.isArray(fn.params) ? fn.params[0] : undefined)?.pat);
  const sourceArgument = object(sourceCanonical[0]);
  const repositoryArgument = object(argvValues[2]);
  const canonicalArgument = object(argvValues[3]);
  const cwdArgument = object(cwd?.value);
  if (
    !sourceParameter ||
    !sourceArgument ||
    !repositoryArgument ||
    !canonicalArgument ||
    !cwdArgument
  )
    return false;
  return (
    sourceCanonical.length === 1 &&
    identifierKey(sourceArgument) === sourceRoot &&
    unchangedParameter(fn, sourceRoot) &&
    identifierUsesAre(fn, sourceRoot, [sourceParameter, sourceArgument]) &&
    unchangedParameter(fn, repository.binding) &&
    identifierUsesAre(fn, repository.binding, [
      repository.identifier,
      repositoryArgument,
      cwdArgument,
    ]) &&
    unchangedParameter(fn, actualSource.binding) &&
    identifierUsesAre(fn, actualSource.binding, [actualSource.identifier, canonicalArgument])
  );
}

export function nativeWidthDirectSpawnVerified(
  fn: Record<string, unknown>,
  child: ReturnType<typeof namedCallInitializer>,
  candidate: Record<string, unknown> | undefined,
): candidate is Record<string, unknown> {
  if (!child || !candidate || child.call !== candidate) return false;
  const statements = functionStatements(fn);
  const statement = statements[child.index];
  const declarations = Array.isArray(statement?.declarations) ? statement.declarations : [];
  return (
    astNodes(fn).filter(bunSpawnSyncCall).length === 1 &&
    // 承認済みの root 定義以外を spawn 前に許すと、終了文や別 initializer で実行を迂回できる。
    child.index === 2 &&
    statements
      .slice(0, child.index)
      .every(
        (prefix) =>
          prefix.type === "VariableDeclaration" &&
          prefix.kind === "const" &&
          Array.isArray(prefix.declarations) &&
          prefix.declarations.length === 1,
      ) &&
    statement?.type === "VariableDeclaration" &&
    statement.kind === "const" &&
    declarations.length === 1
  );
}

export function nativeWidthSpawnArgumentsVerified(
  call: Record<string, unknown>,
  repository: ReturnType<typeof namedCallInitializer>,
  actualSource: ReturnType<typeof namedCallInitializer>,
  recipe = "native-width-hash-facts",
): boolean {
  if (!repository || !actualSource) return false;
  const args = Array.isArray(call.arguments) ? call.arguments : [];
  const command = object(object(args[0])?.expression);
  const argv = Array.isArray(command?.elements) ? command.elements : [];
  const values = argv.map((item) => object(object(item)?.expression));
  const options = object(object(args[1])?.expression);
  const properties = Array.isArray(options?.properties) ? options.properties.map(object) : [];
  const cwd = properties.find((item) => object(item?.key)?.value === "cwd");
  const timeout = properties.find((item) => object(item?.key)?.value === "timeout");
  return (
    args.length === 2 &&
    command?.type === "ArrayExpression" &&
    argv.length === 4 &&
    argv.every((item) => !object(item)?.spread) &&
    literal(values[0]) === "just" &&
    literal(values[1]) === recipe &&
    identifierKey(values[2]) === repository.binding &&
    identifierKey(values[3]) === actualSource.binding &&
    options?.type === "ObjectExpression" &&
    properties.length === 2 &&
    identifierKey(cwd?.value) === repository.binding &&
    object(timeout?.value)?.type === "NumericLiteral" &&
    object(timeout?.value)?.value === 120000
  );
}
