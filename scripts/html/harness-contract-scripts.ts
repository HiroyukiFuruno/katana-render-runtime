import { shellWords } from "./harness-contract-graph";
import { type RegisteredSnapshot, recipeRegistered } from "./harness-contract-types";

const SHELL_ENTRY = "scripts/runtime-assets/mermaid-12.2.0-krr.pr6823.1.build.sh";
const SHELL_INPUT = "scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh";
const SHELL_RUNTIME = "scripts/release/install-linux-runtime-prerequisites.sh";

export function shellRegistered(name: string, snapshot: RegisteredSnapshot): boolean {
  if (name !== SHELL_ENTRY && name !== SHELL_INPUT && name !== SHELL_RUNTIME) return false;
  const body = snapshot.recipes.get("shell-lint") ?? "";
  const commands = body
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const runtimeTracked = snapshot.tracked.has(SHELL_RUNTIME);
  const expected = [
    ...(runtimeTracked
      ? [
          `bash -n ${SHELL_RUNTIME}`,
          `shellcheck --external-sources --source-path=SCRIPTDIR --severity=info ${SHELL_RUNTIME}`,
        ]
      : []),
    `bash -n ${SHELL_ENTRY}`,
    `bash -n ${SHELL_INPUT}`,
    `shellcheck --external-sources --source-path=SCRIPTDIR --severity=info ${SHELL_ENTRY}`,
  ];
  return (
    commands.length === expected.length &&
    commands.every((line, index) => line === expected[index]) &&
    recipeRegistered("shell-lint", snapshot) &&
    snapshot.tracked.has(name) &&
    (!runtimeTracked || snapshot.read(SHELL_RUNTIME) !== undefined) &&
    shellSourceBinding(snapshot)
  );
}

function shellSourceBinding(snapshot: RegisteredSnapshot): boolean {
  if (
    !snapshot.tracked.has(SHELL_ENTRY) ||
    !snapshot.tracked.has(SHELL_INPUT) ||
    snapshot.read(SHELL_INPUT) === undefined
  )
    return false;
  const lines = (snapshot.read(SHELL_ENTRY) ?? "").split(/\r?\n/).map((line) => line.trim());
  const directive = "# shellcheck source=mermaid-12.3.0-krr.pr6823.1.inputs.sh";
  const source = 'source "$repo_root/scripts/runtime-assets/mermaid-12.3.0-krr.pr6823.1.inputs.sh"';
  const index = lines.indexOf(directive);
  return (
    index >= 0 &&
    lines[index + 1] === source &&
    lines.filter((line) => /^#\s*shellcheck\s+source=/.test(line)).length === 1 &&
    lines.filter((line) => /^source\s/.test(line)).length === 1
  );
}

export function pythonRegistered(name: string, snapshot: RegisteredSnapshot): boolean {
  const policy = snapshot.policy.python;
  if (!policy || !name.startsWith("scripts/")) return false;
  const justfile = snapshot.justfile;
  const requiredRuntimePins = [
    'HTML_PERFORMANCE_SCIPY_VERSION := "1.18.1"',
    'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
    'HTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"',
    'HTML_PERFORMANCE_PYTHON_REQUIREMENTS := REPO_ROOT + "/scripts/release/html-performance-requirements.lock"',
  ];
  const definitions = new Set(justfile.split(/\r?\n/).map((line) => line.trim()));
  if (!requiredRuntimePins.every((pin) => definitions.has(pin))) return false;
  const recipes = snapshot.recipes;
  const lint = shellWords(recipes.get(policy.lintRecipe) ?? "");
  const types = shellWords(recipes.get(policy.typeRecipe) ?? "");
  const lintCommand = [
    "uvx",
    "--from",
    `ruff==${policy.ruff}`,
    "ruff",
    "check",
    "--select",
    "F,E4,E7,E9,B,UP",
    "scripts",
  ];
  const typeCommand = [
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
  ];
  return (
    lint.join("\0") === lintCommand.join("\0") &&
    types.join("\0") === typeCommand.join("\0") &&
    recipeRegistered(policy.lintRecipe, snapshot) &&
    recipeRegistered(policy.typeRecipe, snapshot)
  );
}
