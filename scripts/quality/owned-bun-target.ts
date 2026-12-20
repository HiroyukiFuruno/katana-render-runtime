import path from "node:path";
import { type ContractContext, matches, relative } from "./owned-context";
import { discoverableBunTest } from "./owned-javascript";
import { safeRelative } from "./owned-type-projects";

function explicitBunTarget(root: string, target: string): string | undefined {
  if (target === "./") return ".";
  let relativeTarget: string;
  if (target.startsWith("./")) relativeTarget = target.slice(2);
  else if (path.isAbsolute(target)) relativeTarget = relative(root, target);
  else return undefined;
  if (relativeTarget === ".") return relativeTarget;
  return safeRelative(relativeTarget) ? relativeTarget : undefined;
}
function bunTestArgument(
  context: ContractContext,
  rest: string[],
  index: number,
): { kind: "ignore" | "target"; value: string } | undefined {
  const word = rest[index] ?? "";
  if (word === "--path-ignore-patterns") {
    const pattern = rest[index + 1];
    return pattern && !pattern.startsWith("-") ? { kind: "ignore", value: pattern } : undefined;
  }
  if (word.startsWith("-")) return undefined;
  const target = explicitBunTarget(context.root, word);
  return target === undefined ? undefined : { kind: "target", value: target };
}
function bunTestSelection(
  context: ContractContext,
  words: string[],
): { ignores: string[]; targets: string[] } | undefined {
  if (words[0] !== "bun" || words[1] !== "test") return undefined;
  const rest = words.slice(2);
  const ignores: string[] = [];
  const targets: string[] = [];
  for (let index = 0; index < rest.length; index += 1) {
    const argument = bunTestArgument(context, rest, index);
    if (!argument) return undefined;
    if (argument.kind === "ignore") {
      ignores.push(argument.value);
      index += 1;
    } else targets.push(argument.value);
  }
  return { ignores, targets };
}
export function bunSelection(context: ContractContext, words: string[], name: string): boolean {
  const selection = bunTestSelection(context, words);
  if (!selection || selection.ignores.some((pattern) => matches(name, pattern))) return false;
  const discoverable = discoverableBunTest(name);
  return selection.targets.length === 0
    ? discoverable
    : selection.targets.some(
        (target) =>
          target === name ||
          (/[?*{}[\]]/.test(target) && matches(name, target)) ||
          (discoverable && (target === "." || name.startsWith(`${target}/`))),
      );
}
