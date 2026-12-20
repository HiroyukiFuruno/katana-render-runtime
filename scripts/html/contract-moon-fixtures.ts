import { fixture, replaceSources } from "./contract-base-fixtures";
import type { HarnessSnapshot } from "./harness-contract";

export const coverageFixtureContexts = new WeakMap<
  HarnessSnapshot,
  { dependencies: Set<string>; resolveCode: (reference: string, importer?: string) => string }
>();

export type TestMoonTask = {
  command: string | string[];
  deps: unknown[];
  inputs?: string[];
  outputs?: string[];
  checks?: Array<Record<string, unknown>>;
  options?: Record<string, unknown>;
};

export function moonFixture(): HarnessSnapshot {
  const snapshot = fixture();
  const staticNames = [
    "lint",
    "python-lint",
    "python-typecheck",
    "biome",
    "typecheck",
    "duplication-check",
    "owned-validation-contract-check",
  ];
  const tasks: Record<string, TestMoonTask> = Object.fromEntries(
    staticNames.map((name) => [name, { command: ["just", name], deps: [] }]),
  );
  tasks.static = { command: "noop", deps: staticNames };
  tasks["html-test"] = { command: ["just", "html-test"], deps: ["static"] };
  tasks.check = { command: "noop", deps: ["html-test"] };
  snapshot.policy.moon = {
    workspace: ".moon/workspace.yml",
    config: "moon.yml",
    project: "krr",
    entry: "check",
    barrier: "static",
    ciJob: "test",
    requiredStatic: staticNames,
    requiredHeavy: ["html-test"],
  };
  snapshot.policy.python = {
    lintRecipe: "python-lint",
    typeRecipe: "python-typecheck",
    ruff: "0.16.10",
    mypy: "2.4.0",
  };
  snapshot.policy.rust = { lintRecipe: "lint", workspace: "Cargo.toml" };
  snapshot.policy.codeRoots.push("crates/");
  replaceSources(snapshot, {
    ".moon/workspace.yml":
      "projects:\n  krr: '.'\nversionConstraint: '=2.6.8'\ncache:\n  cas:\n    verifyIntegrity: true\nexperiments:\n  casOutputsCache: true\n",
    "moon.yml": JSON.stringify({
      taskOptions: { cache: false, runInCI: "always", shell: false },
      tasks,
    }),
    [snapshot.policy.localBridge.source]:
      'command = ["bun", "run", "moon", "--concurrency", str(jobs), "exec", "krr:check", "--on-failure", "continue", "--no-actions"]',
    [snapshot.policy.ciWorkflow]: "jobs:\n  test:\n    steps:\n      - run: just check\n",
    Justfile: `${snapshot.read("Justfile")}HTML_PERFORMANCE_SCIPY_VERSION := "1.18.1"\nHTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION\nHTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"\nHTML_PERFORMANCE_PYTHON_REQUIREMENTS := REPO_ROOT + "/scripts/release/html-performance-requirements.lock"\nlint:\n    cargo clippy --workspace --all-targets --all-features -- -D warnings\npython-lint:\n    uvx --from ruff==0.16.10 ruff check --select F,E4,E7,E9,B,UP scripts\npython-typecheck:\n    MYPYPATH={{HTML_PERFORMANCE_TYPING_PATH}} {{HTML_PERFORMANCE_SCIPY_ENV}} uvx --with-requirements {{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}} --from mypy==2.4.0 mypy --strict scripts\nbiome:\n    bun run biome\ntypecheck:\n    bun run typecheck\nduplication-check:\n    bun scripts/quality/duplication-check.ts\nowned-validation-contract-check:\n    bun scripts/quality/owned-validation-contract.ts\n`,
    "Cargo.toml": '[workspace]\nmembers = ["crates/renderer"]\n',
    "crates/renderer/Cargo.toml": '[package]\nname = "renderer"\n',
    "crates/renderer/src/lib.rs": "pub fn render() {}",
    "scripts/html/managed.py": "def check() -> None: pass",
    "scripts/quality/duplication-check.ts": "export const duplicationCheck = true;",
    "scripts/quality/owned-validation-contract.ts": "export const ownedValidationContract = true;",
  });
  snapshot.tracked.add("scripts/quality/duplication-check.ts");
  snapshot.tracked.add("scripts/quality/owned-validation-contract.ts");
  return snapshot;
}

export function editedMoonSource(
  snapshot: HarnessSnapshot,
  edit: (tasks: Record<string, TestMoonTask>) => void,
): string {
  const config = JSON.parse(snapshot.read("moon.yml") ?? "") as {
    tasks: Record<string, TestMoonTask>;
  };
  edit(config.tasks);
  return JSON.stringify(config);
}

export function changeMoon(
  snapshot: HarnessSnapshot,
  edit: (tasks: Record<string, TestMoonTask>) => void,
): void {
  replaceSources(snapshot, { "moon.yml": editedMoonSource(snapshot, edit) });
}
