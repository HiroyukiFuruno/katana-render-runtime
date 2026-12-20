import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { localCoverageMoonFixture } from "./contract-coverage-root";
import { terminalSourceMutations } from "./contract-terminal-mutations";
import { checkHarnessContract } from "./harness-contract";

export function contractTerminalReport(): void {
  test.each(terminalSourceMutations)(
    "coverage source binding rejects %s",
    (_name, owner, mutate) => {
      const snapshot = localCoverageMoonFixture();
      expect(checkHarnessContract(snapshot)).toEqual([]);
      const name =
        owner === "bridge"
          ? snapshot.policy.localBridge.source
          : "scripts/html/harness-contract-cli.ts";
      const original = snapshot.read(name);
      if (!original) throw new Error("canonical Moon producer source is missing");
      const changed = mutate(original);
      expect(changed).not.toBe(original);
      replaceSources(snapshot, { [name]: changed });
      expect(checkHarnessContract(snapshot)).toContain(
        "local terminal report producer binding differs",
      );
    },
  );

  test("coverage binding preserves CRLF and rejects a missing real CLI producer", () => {
    const snapshot = localCoverageMoonFixture();
    const bridge = snapshot.read(snapshot.policy.localBridge.source);
    const cli = snapshot.read("scripts/html/harness-contract-cli.ts");
    if (!bridge || !cli) throw new Error("canonical Moon sources are missing");
    replaceSources(snapshot, {
      [snapshot.policy.localBridge.source]: bridge.replaceAll("\n", "\r\n"),
      "scripts/html/harness-contract-cli.ts": cli.replaceAll("\n", "\r\n"),
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
    replaceSources(snapshot, { "scripts/html/harness-contract-cli.ts": "" });
    expect(checkHarnessContract(snapshot)).toContain(
      "local terminal report producer binding differs",
    );
  });
}
