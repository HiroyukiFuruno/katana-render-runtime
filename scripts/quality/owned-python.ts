import { shellWords } from "../html/harness-contract-graph";
import { add, type ContractContext, registered } from "./owned-context";
import { sha } from "./owned-source-safety";

const PYTHON_RUNTIME_BINDINGS = [
  'HTML_PERFORMANCE_SCIPY_VERSION := "1.18.1"',
  'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
  'HTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"',
  'HTML_PERFORMANCE_PYTHON_REQUIREMENTS := REPO_ROOT + "/scripts/release/html-performance-requirements.lock"',
] as const;

export function pythonRuntimeBindingsVerified(context: ContractContext): boolean {
  const definitions = new Set(
    context
      .read("Justfile")
      .split(/\r?\n/)
      .map((line) => line.trim()),
  );
  return PYTHON_RUNTIME_BINDINGS.every((binding) => definitions.has(binding));
}

export function pythonStatic(context: ContractContext, name: string): void {
  const policy = context.policy.python;
  if (!policy || !name.startsWith("scripts/")) {
    add(context, "python-static-scope-missing", name);
    return;
  }
  const lint = shellWords(context.recipes.get(policy.lintRecipe) ?? "").join("\0");
  const types = shellWords(context.recipes.get(policy.typeRecipe) ?? "").join("\0");
  if (
    lint !==
      [
        "uvx",
        "--from",
        `ruff==${policy.ruff}`,
        "ruff",
        "check",
        "--select",
        "F,E4,E7,E9,B,UP",
        "scripts",
      ].join("\0") ||
    !registered(context, policy.lintRecipe) ||
    !pythonRuntimeBindingsVerified(context)
  )
    add(context, "python-lint-unregistered", name);
  if (
    types !==
      [
        "MYPYPATH={{HTML_PERFORMANCE_TYPING_PATH}}",
        "{{HTML_PERFORMANCE_SCIPY_ENV}}",
        "uvx",
        "--with-requirements",
        "{{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}}",
        "--from",
        `mypy==${policy.mypy}`,
        "mypy",
        "--strict",
        "scripts",
      ].join("\0") ||
    !registered(context, policy.typeRecipe) ||
    !pythonRuntimeBindingsVerified(context)
  )
    add(context, "python-type-unregistered", name);
}
const HTML_PERFORMANCE_TEST_WRAPPER = "scripts/release/run_html_performance.py";
const HTML_PERFORMANCE_TEST_SOURCES = {
  [HTML_PERFORMANCE_TEST_WRAPPER]:
    "5989d092553765060108ab7f3e655884873a2a0eeef2c0600a8dbd70b818efdf",
  "scripts/release/automation_release_test_cache.py":
    "6eeab45f192498dcbd2106f84c44e1e51db149f63b7479dc323a76c2e8b0c2c1",
  "scripts/release/automation_release_test_cases.py":
    "4637fd72fb994db2edc04994362878f18455050db6cfca3c7f65616885ed98ae",
  "scripts/release/automation_release_test_identity.py":
    "a22b38df036cb8671523ef4810204a70341051841af2c9ef2eabd56a05d1c720",
  "scripts/release/runtime_script_fingerprint_files.py":
    "7dde425a9858b378d209ca4af003ee085a00f1b9062fe6504ce5f3c002266d22",
  "scripts/release/runtime_script_fingerprint_git.py":
    "2c4e83813ccc9a1b067c43ce99bf9de004b0259e47df0ca453b8d5f9ee80c6be",
} as const;
export function pythonPerformanceTestSelection(
  context: ContractContext,
  words: string[],
  name: string,
): boolean {
  if (!name.startsWith("scripts/release/")) return false;
  const expected = [
    "{{HTML_PERFORMANCE_SCIPY_ENV}}",
    "python3",
    HTML_PERFORMANCE_TEST_WRAPPER,
    "--bootstrap",
    "test",
    "--reuse-release-tests",
  ];
  return (
    words.join("\0") === expected.join("\0") &&
    Object.entries(HTML_PERFORMANCE_TEST_SOURCES).every(
      ([source, digest]) =>
        context.visible.has(source) &&
        context.tracked.has(source) &&
        sha(context.read(source)) === digest,
    )
  );
}
