import { moonRuntimeUnusedProfileVerified } from "./graph-moon-barrier";
import type { MoonTask } from "./graph-recipe-imports";
import {
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_FINAL_VERIFY_COMMAND,
  RUNTIME_UNUSED_LEAF_IDS,
  RUNTIME_UNUSED_REGRESSION_TESTS,
  RUNTIME_UNUSED_VERIFY_RUN_RECIPE,
} from "./graph-recipe-imports";

export function moonAutomationContractGraphVerified(
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  errors: string[],
): void {
  const leaves: ReadonlyArray<readonly [string, string]> = [
    [
      "automation-hooks-test",
      "python3 -m unittest discover -s scripts/hooks -p '*_test.py' --failfast",
    ],
    [
      "automation-performance-bootstrap-test",
      "{{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap test --reuse-release-tests",
    ],
    [
      "automation-quality-test",
      "python3 -m unittest discover -s scripts/quality -p '*_test.py' --failfast",
    ],
    [
      "automation-mermaid-test",
      "uv run --no-project --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} python3 -m unittest discover -s scripts/mermaid -p '*_test.py' --failfast",
    ],
    [
      "automation-validation-timing-test",
      "python3 -m unittest discover -s scripts/validation-timing -p test_measure.py --failfast",
    ],
  ];
  for (const [taskName, command] of leaves) {
    const task = tasks.get(taskName);
    const expectedDependencies =
      taskName === "automation-performance-bootstrap-test"
        ? "static\0runtime-asset-script-preflight"
        : "static";
    if (
      task?.deps.join("\0") !== expectedDependencies ||
      task.leaf !== taskName ||
      recipes.get(taskName)?.trim() !== command
    )
      errors.push(`automation contract leaf differs: ${taskName}`);
  }
  const aggregate = tasks.get("automation-contract-test");
  if (
    aggregate?.deps.join("\0") !== leaves.map(([name]) => name).join("\0") ||
    aggregate.leaf !== undefined ||
    recipes.get("automation-contract-test")?.trim() !==
      "bun run moon exec krr:automation-contract-test"
  )
    errors.push("automation contract aggregate differs");
}

export function moonRuntimeUnusedGraphVerified(
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  errors: string[],
): void {
  if (tasks.has("runtime-unused-script-regression-producer"))
    errors.push("legacy runtime unused producer task remains");
  const sharedPrefix: ReadonlyArray<readonly [string, string]> = [
    ["runtime-asset-script-preflight", "mathjax-owned-evidence"],
    ["runtime-classic-generation-evidence", "runtime-asset-script-preflight"],
    ["runtime-asset-script-other", "runtime-classic-generation-evidence"],
  ];
  for (const [task, dependency] of sharedPrefix)
    if (tasks.get(task)?.deps.join("\0") !== dependency)
      errors.push(`moon asset script dependency differs: ${task} -> ${dependency}`);
  RUNTIME_UNUSED_LEAF_IDS.forEach((id, index) => {
    moonRuntimeUnusedProfileVerified(id, index, tasks, recipes, errors);
  });
  moonRuntimeQualityProfilesVerified(tasks, recipes, errors);
  const final = tasks.get("runtime-unused-script-regression");
  if (
    final?.deps.join("\0") !== RUNTIME_QUALITY_LEAVES.map(([id]) => `${id}-producer`).join("\0") ||
    final.command.join("\0") !== "just\0runtime-unused-script-final-verify-run" ||
    final.options.cache !== false
  )
    errors.push("runtime unused final verification differs");
  if (
    recipes.get("runtime-unused-script-final-verify-run")?.trim() !==
    RUNTIME_UNUSED_FINAL_VERIFY_COMMAND
  )
    errors.push("runtime unused final verification recipe differs");
  if (
    recipes
      .get("runtime-script-cas-diagnostic-owned-run")
      ?.trim()
      .split("\n")
      .map((line) => line.trim())
      .join("\n") !==
      "bun run moon run krr:runtime-unused-script-regression\njust runtime-script-cas-diagnostic-run" ||
    recipes.get("runtime-script-cas-diagnostic")?.trim() !==
      "python3 scripts/hooks/run_locked_command.py --protect-root-producer -- just runtime-script-cas-diagnostic-owned-run"
  )
    errors.push("runtime script CAS outer recipe differs");
  const compatibility = `bun test --path-ignore-patterns 'tmp/**' ${RUNTIME_UNUSED_REGRESSION_TESTS.map(
    (test) => `./${test}`,
  ).join(" ")}`;
  if (recipes.get("runtime-unused-script-regression-run")?.trim() !== compatibility)
    errors.push("runtime unused compatibility recipe differs");
}

export function moonRuntimeQualityProfilesVerified(
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  errors: string[],
): void {
  for (const [id, test] of RUNTIME_QUALITY_LEAVES) {
    const task = tasks.get(`${id}-producer`);
    if (
      task?.deps.join("\0") !== "runtime-classic-generation-evidence" ||
      task.command.join("\0") !== `just\0${RUNTIME_UNUSED_VERIFY_RUN_RECIPE}\0${id}` ||
      recipes.get(`${id}-run`)?.trim() !== `bun test --path-ignore-patterns 'tmp/**' ./${test}`
    )
      errors.push(`runtime quality profile differs: ${id}`);
  }
  const expected = [
    ...RUNTIME_QUALITY_LEAVES.map(([id]) => `just ${RUNTIME_UNUSED_VERIFY_RUN_RECIPE} ${id}`),
    "bun scripts/runtime-bundles/runtime-unused-check.ts --gate",
  ].join("\n");
  const aggregate = recipes
    .get("runtime-asset-script-aggregate-run")
    ?.trim()
    .split("\n")
    .map((line) => line.trim())
    .join("\n");
  if (aggregate !== expected) errors.push("runtime quality aggregate verification differs");
}
