import type { DomainProcessRoute } from "./graph-ast-nodes";
import { ownRuntime } from "./graph-child-process";
import type { CommandTraversal } from "./graph-command-traversal";
import { literal, object } from "./graph-foundation";
import { domainProcessCode, importedCallCode } from "./graph-native-process-route";
import { type ProcessBinding, processMethod, processMethods } from "./graph-shell-process";
import type { ResolvedStaticBindings } from "./graph-static-bindings";

export class ProcessLaunch {
  constructor(private readonly commands: Pick<CommandTraversal, "childCode">) {}

  callCode(
    node: Record<string, unknown>,
    bindings: Set<string>,
    staticBindings: () => ResolvedStaticBindings,
    processes: Map<string, ProcessBinding>,
    domain: DomainProcessRoute,
  ): string[] {
    if (
      node === domain.nativeWidthCall ||
      node === domain.nativeWidthConsumerCall ||
      node === domain.classicFactsCall ||
      node === domain.mathjaxFactsCall ||
      node === domain.unitProgramCall ||
      node === domain.nativeFrameCall ||
      node === domain.chromeFontIdentityProbeCall
    )
      return [];
    const callee = object(node.callee);
    const args = Array.isArray(node.arguments) ? node.arguments : [];
    const first = object(args[0])?.expression;
    const imported = importedCallCode(callee, first);
    if (imported) return imported;
    const binding = processMethod(callee, processes);
    const method = binding?.method;
    if (!processMethods.includes(String(method)))
      return binding?.api === "node" ? ["!unresolved-executable"] : [];
    if (args.some((arg) => object(arg)?.spread)) return ["!unresolved-executable"];
    if (
      binding?.api === "node" &&
      ["spawn", "spawnSync", "execFile", "execFileSync"].includes(String(method))
    ) {
      const resolved = domainProcessCode(node, domain);
      if (resolved !== undefined) return resolved;
      return this.execFileCode(args, bindings, staticBindings());
    }
    return this.commands.childCode(first, bindings, staticBindings());
  }

  private execFileCode(
    args: unknown[],
    bindings: Set<string>,
    staticBindings: ResolvedStaticBindings,
  ): string[] {
    const first = object(args[0])?.expression;
    const executable = ownRuntime(first) ? { type: "StringLiteral", value: "bun" } : first;
    if (literal(executable) === undefined) return ["!unresolved-executable"];
    const argumentsArray = object(object(args[1])?.expression);
    if (argumentsArray?.type !== "ArrayExpression") {
      return ["bun", "node", "python", "python3", "bash", "sh"].includes(literal(executable) ?? "")
        ? ["!unresolved-executable"]
        : ["git", "magick", "uvx"].includes(literal(executable) ?? "")
          ? []
          : ["!unresolved-executable"];
    }
    const elements = Array.isArray(argumentsArray.elements) ? argumentsArray.elements : [];
    return this.commands.childCode(
      { type: "ArrayExpression", elements: [{ expression: executable }, ...elements] },
      bindings,
      staticBindings,
    );
  }
}
