import path from "node:path";
import { astNodes } from "./graph-child-interpreter";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import type { ProcessBinding } from "./graph-shell-process";
import {
  commandCode,
  identifierKey,
  processMethod,
  RTK_PROXY_DRY_RUN_RECIPES,
} from "./graph-shell-process";

export function ownedRtkProxyDryRunCallVerified(
  node: Record<string, unknown>,
  context: SourceCodeContext | undefined,
  processes: Map<string, ProcessBinding>,
  module: Record<string, unknown>,
): boolean {
  if (context?.name !== "scripts/quality/validation-inventory-issues.ts") return false;
  const binding = processMethod(object(node.callee), processes);
  if (binding?.api !== "node" || binding.method !== "spawnSync") return false;
  const args = Array.isArray(node.arguments) ? node.arguments : [];
  const recipes = object(object(args[1])?.expression);
  const recipeElements = Array.isArray(recipes?.elements) ? recipes.elements : [];
  const options = object(object(args[2])?.expression);
  const properties = Array.isArray(options?.properties)
    ? options.properties.map(object).filter((item): item is Record<string, unknown> => !!item)
    : [];
  const option = (name: string) =>
    properties.find((item) => item.type === "KeyValueProperty" && object(item.key)?.value === name);
  const environment = properties.find((item) => item.type === "Identifier" && item.value === "env");
  const safeOptions =
    args.length === 3 &&
    args.every((argument) => !object(argument)?.spread) &&
    literal(object(args[0])?.expression) === "just" &&
    options?.type === "ObjectExpression" &&
    properties.length === 3 &&
    properties.every((property) =>
      ["KeyValueProperty", "Identifier"].includes(String(property.type)),
    ) &&
    object(option("cwd")?.value)?.type === "Identifier" &&
    object(option("cwd")?.value)?.value === "root" &&
    literal(option("encoding")?.value) === "utf8" &&
    environment !== undefined;
  if (
    !safeOptions ||
    recipes?.type !== "ArrayExpression" ||
    recipeElements.length !== 2 ||
    recipeElements.some((element) => object(element)?.spread) ||
    literal(object(recipeElements[0])?.expression) !== "--dry-run"
  )
    return false;
  const argument = object(recipeElements[1])?.expression;
  if (literal(argument) === "build-capacity-check") return true;
  return astNodes(module).some((loop) => ownedRtkRecipeLoop(loop, node, argument));
}

export function ownedRtkRecipeLoop(
  loop: Record<string, unknown>,
  call: Record<string, unknown>,
  argument: unknown,
): boolean {
  const left = object(loop.left);
  const declarations = Array.isArray(left?.declarations) ? left.declarations : [];
  const binding = object(declarations[0])?.id;
  const right = object(loop.right);
  const elements = Array.isArray(right?.elements) ? right.elements : [];
  const body = object(loop.body);
  const statements = Array.isArray(body?.stmts) ? body.stmts : [];
  const first = object(statements[0]);
  const firstDeclarations = Array.isArray(first?.declarations) ? first.declarations : [];
  return (
    loop.type === "ForOfStatement" &&
    !loop.await &&
    left?.type === "VariableDeclaration" &&
    left.kind === "const" &&
    declarations.length === 1 &&
    object(declarations[0])?.init == null &&
    identifierKey(binding) !== undefined &&
    identifierKey(binding) === identifierKey(argument) &&
    right?.type === "ArrayExpression" &&
    elements.length === RTK_PROXY_DRY_RUN_RECIPES.length - 1 &&
    elements.every(
      (element, index) =>
        !object(element)?.spread &&
        literal(object(element)?.expression) === RTK_PROXY_DRY_RUN_RECIPES[index],
    ) &&
    body?.type === "BlockStatement" &&
    first?.type === "VariableDeclaration" &&
    first.kind === "const" &&
    firstDeclarations.length === 1 &&
    object(firstDeclarations[0])?.init === call
  );
}

export function importDirectoryJoin(value: unknown, bindings: Set<string>): string | undefined {
  const node = object(value);
  const callee = object(node?.callee);
  const args = Array.isArray(node?.arguments) ? node.arguments : [];
  const directory = object(object(args[0])?.expression);
  const relative = literal(object(args[1])?.expression);
  if (
    node?.type !== "CallExpression" ||
    args.length !== 2 ||
    args.some((arg) => object(arg)?.spread) ||
    callee?.type !== "MemberExpression" ||
    !bindings.has(identifierKey(callee.object) ?? "") ||
    object(callee.property)?.type !== "Identifier" ||
    object(callee.property)?.value !== "join" ||
    directory?.type !== "MemberExpression" ||
    object(directory.object)?.type !== "MetaProperty" ||
    object(directory.object)?.kind !== "import.meta" ||
    object(directory.property)?.value !== "dir" ||
    !relative ||
    relative.includes("\\") ||
    path.posix.isAbsolute(relative) ||
    path.win32.isAbsolute(relative)
  )
    return undefined;
  return relative;
}

export function evalChildCode(elements: unknown[], words: string[]): string[] {
  if (elements.length !== 3 || elements.some((element) => object(element)?.spread) || !words[2])
    return ["!unresolved-executable"];
  return commandCode(words, {});
}

export function externalCommand(words: string[], elements?: unknown[]): boolean {
  const wrapped = words[0] === "rtk";
  if (wrapped && (!elements || words[1] !== "proxy")) return false;
  if (
    wrapped &&
    elements &&
    (literal(object(elements[0])?.expression) !== "rtk" ||
      literal(object(elements[1])?.expression) !== "proxy")
  )
    return false;
  const command = wrapped ? words.slice(2) : words;
  if (["git", "magick", "uvx"].includes(command[0] ?? "")) return true;
  return (
    command[0] === "bunx" &&
    command[1] === "--no-install" &&
    ["biome", "tsc"].includes(command[2] ?? "")
  );
}
