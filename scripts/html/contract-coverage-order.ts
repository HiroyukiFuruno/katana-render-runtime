import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { localCoverageMoonFixture } from "./contract-coverage-root";
import { changeMoon } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";
import {
  justRecipes,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
} from "./harness-contract-graph";

function changeQualityLeaf(
  snapshot: ReturnType<typeof localCoverageMoonFixture>,
  mutation: string,
): void {
  const id = RUNTIME_QUALITY_LEAVES[0][0];
  changeMoon(snapshot, (tasks) => {
    const final = tasks["runtime-unused-script-regression"];
    const leaf = tasks[`${id}-producer`];
    if (!final || !leaf) throw new Error("runtime quality fixture missing");
    if (mutation === "missing leaf")
      final.deps = final.deps?.filter((dep) => dep !== `${id}-producer`);
    else if (mutation === "missing dependency") leaf.deps = [];
    else if (mutation === "wrong cache") leaf.options = { ...leaf.options, cache: true };
    else if (mutation === "changed inputs") leaf.inputs = ["**/*.ts"];
    else leaf.checks = [{ check: "fingerprint", script: "just unreviewed", hash: "stdout" }];
  });
}

export function contractCoverageOrder(): void {
  test.each([
    "missing leaf",
    "missing dependency",
    "wrong cache",
    "changed inputs",
    "changed fingerprint",
  ] as const)("runtime quality aggregate rejects %s", (mutation) => {
    const snapshot = localCoverageMoonFixture();
    changeQualityLeaf(snapshot, mutation);
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test.each(["omitted", "wrong id", "environment override"] as const)(
    "runtime quality aggregate rejects %s validation",
    (mutation) => {
      const snapshot = localCoverageMoonFixture();
      const justfile = snapshot.read("Justfile");
      if (justfile === undefined) throw new Error("Justfile fixture missing");
      const command = `just runtime-unused-script-verify-run ${RUNTIME_QUALITY_LEAVES[0][0]}`;
      expect(justfile).toContain(command);
      const replacement =
        mutation === "omitted"
          ? ""
          : mutation === "wrong id"
            ? "just runtime-unused-script-verify-run unreviewed"
            : `KRR_OVERRIDE=1 ${command}`;
      replaceSources(snapshot, { Justfile: justfile.replace(command, replacement) });
      expect(checkHarnessContract(snapshot)).toContain(
        "runtime quality aggregate verification differs",
      );
    },
  );

  test.each(["missing prerequisite", "single leaf runner", "cached batch"])(
    "runtime unused batch rejects %s",
    (mutation) => {
      const snapshot = localCoverageMoonFixture();
      changeMoon(snapshot, (tasks) => {
        const task = tasks["runtime-unused-script-regression"];
        if (!task) throw new Error("runtime unused batch missing");
        if (mutation === "missing prerequisite") task.deps = [];
        else if (mutation === "single leaf runner")
          task.command = ["just", "runtime-unused-script-verify-run", RUNTIME_UNUSED_LEAF_IDS[0]];
        else task.options = { ...task.options, cache: true };
      });
      expect(checkHarnessContract(snapshot)).toContain(
        mutation === "cached batch"
          ? "moon contract invalid: unsafe moon task options runtime-unused-script-regression"
          : "runtime unused final verification differs",
      );
    },
  );

  test.each([
    "omitted",
    "ignored",
    "reordered",
    "duplicate",
    "unlocked",
    "unprotected",
    "recursive",
  ] as const)("runtime script CAS outer recipe rejects %s boundary", (mutation) => {
    const snapshot = localCoverageMoonFixture();
    const justfile = snapshot.read("Justfile");
    if (justfile === undefined) throw new Error("Justfile fixture is missing");
    const body = justRecipes(justfile).get("runtime-script-cas-diagnostic-owned-run");
    if (body === undefined) throw new Error("CAS outer recipe missing");
    const [prerequisite, diagnostic] = body.split("\n").filter((line) => line.trim() !== "");
    if (prerequisite === undefined || diagnostic === undefined)
      throw new Error("CAS outer recipe commands missing");
    expect(prerequisite.trim()).toBe("bun run moon run krr:runtime-unused-script-regression");
    expect(diagnostic.trim()).toBe("just runtime-script-cas-diagnostic-run");
    const expected = `${prerequisite}\n${diagnostic}\n`;
    expect(justfile).toContain(expected);
    const wrapper =
      "python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just runtime-script-cas-diagnostic-owned-run";
    expect(justfile).toContain(wrapper);
    const changes = {
      omitted: [expected, `${diagnostic}\n`],
      ignored: [expected, `${prerequisite} || true\n${diagnostic}\n`],
      reordered: [expected, `${diagnostic}\n${prerequisite}\n`],
      duplicate: [expected, `${prerequisite}\n${prerequisite}\n${diagnostic}\n`],
      unlocked: [wrapper, "just runtime-script-cas-diagnostic-owned-run"],
      unprotected: [wrapper, wrapper.replace(" --protect-root-producer", "")],
      recursive: [
        wrapper,
        wrapper.replace("runtime-script-cas-diagnostic-owned-run", "runtime-script-cas-diagnostic"),
      ],
    } as const;
    const [before, after] = changes[mutation];
    const changed = justfile.replace(before, after);
    expect(changed).not.toBe(justfile);
    replaceSources(snapshot, { Justfile: changed });
    expect(checkHarnessContract(snapshot)).toContain("runtime script CAS outer recipe differs");
  });

  test.each(["missing", "ignored"])(
    "local coverage route rejects %s collection authentication",
    (kind) => {
      const snapshot = localCoverageMoonFixture();
      const justfile = snapshot.read("Justfile");
      if (justfile === undefined) throw new Error("Justfile fixture is missing");
      const command =
        'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer performance';
      expect(justfile).toContain(command);
      const replacement = kind === "missing" ? "" : `${command} || true`;
      replaceSources(snapshot, { Justfile: justfile.replace(command, replacement) });
      expect(checkHarnessContract(snapshot)).toContain(
        "performance collection authentication differs",
      );
    },
  );
}
