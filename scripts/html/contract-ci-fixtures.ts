import { replaceSources } from "./contract-base-fixtures";
import { changeMoon, moonFixture } from "./contract-moon-fixtures";
import type { HarnessSnapshot } from "./harness-contract";

export function splitCiFixture(): HarnessSnapshot {
  const snapshot = moonFixture();
  if (!snapshot.policy.moon) throw new Error("fixture moon policy missing");
  Object.assign(snapshot.policy.moon, {
    ciJob: "static-quality",
    ciEntry: "source-static",
    downstreamJob: "test",
    ciRequiredStatic: [
      "biome",
      "typecheck",
      "python-lint",
      "python-typecheck",
      "duplication-check",
      "owned-validation-contract-check",
    ],
    ciBeforeHeavy: ["lint"],
  });
  replaceSources(snapshot, {
    [snapshot.policy.localBridge.source]:
      `preflight = ["bun", "scripts/html/harness-contract-cli.ts"]\nif preflight.returncode != 0:\n    return preflight.returncode\n${snapshot.read(snapshot.policy.localBridge.source)}`,
  });
  changeMoon(snapshot, (tasks) => {
    tasks["source-static"] = {
      command: "noop",
      deps: [
        "biome",
        "typecheck",
        "python-lint",
        "python-typecheck",
        "duplication-check",
        "owned-validation-contract-check",
      ],
    };
    if (tasks.lint) tasks.lint.deps = ["source-static"];
  });
  replaceSources(snapshot, {
    [snapshot.policy.ciWorkflow]: JSON.stringify({
      jobs: {
        "static-quality": {
          steps: [
            { run: "bun scripts/html/harness-contract-cli.ts" },
            {
              run: "bun run moon --concurrency 3 exec krr:source-static --on-failure continue --no-actions",
            },
          ],
        },
        test: { needs: "static-quality", steps: [{ run: "just lint" }, { run: "just html-test" }] },
      },
    }),
  });
  return snapshot;
}

export function changeCi(
  snapshot: HarnessSnapshot,
  edit: (
    jobs: Record<
      string,
      {
        needs?: string;
        if?: string;
        steps: { run: string; if?: string; "continue-on-error"?: boolean }[];
      }
    >,
  ) => void,
): void {
  const workflow = JSON.parse(snapshot.read(snapshot.policy.ciWorkflow) ?? "") as {
    jobs: Parameters<typeof edit>[0];
  };
  edit(workflow.jobs);
  replaceSources(snapshot, { [snapshot.policy.ciWorkflow]: JSON.stringify(workflow) });
}
