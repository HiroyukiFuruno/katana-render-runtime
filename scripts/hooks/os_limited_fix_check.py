"""Run the local, changed-code-only check for a dedicated OS correction PR."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile


SHA = re.compile(r"[0-9a-f]{40}")
RUST_CASE = re.compile(r"[\w]+(?:::[\w]+)+", re.ASCII)
PYTHON_CASE = re.compile(r"[\w]+(?:\.[\w]+)+", re.ASCII)
DIFF_COVER = ["uvx", "--from", "diff-cover==11.0.5", "diff-cover"]
PYTHON_COVERAGE = ["uv", "run", "--no-project", "--with-requirements",
                   "scripts/release/html-performance-requirements.lock", "--with",
                   "coverage==7.18.0", "coverage"]


def git(*args: str) -> str:
    return subprocess.check_output(["git", "--no-replace-objects", *args], text=True).strip()


def selected(environment: str, pattern: re.Pattern[str]) -> list[str]:
    value: object = json.loads(os.environ.get(environment, "[]"))
    if not isinstance(value, list) or not value or not all(
            isinstance(item, str) and pattern.fullmatch(item) for item in value):
        raise ValueError(f"{environment} must be a nonempty JSON list of exact cases")
    cases = [str(item) for item in value]
    if len(set(cases)) != len(cases):
        raise ValueError(f"{environment} contains duplicate cases")
    return cases


def changed_files(base: str, head: str, *options: str) -> list[str]:
    value = git("diff", "--name-only", "--no-renames", "-z", *options, base, head)
    return value.rstrip("\0").split("\0") if value else []


def changed_languages(base: str, head: str) -> set[str]:
    languages: set[str] = set()
    for filename in changed_files(base, head):
        path = Path(filename)
        if filename.startswith("crates/") and path.suffix == ".rs":
            languages.add("rust")
        elif filename.startswith("scripts/") and path.suffix == ".ts":
            languages.add("typescript")
        elif filename.startswith("scripts/") and path.suffix == ".py":
            languages.add("python")
        elif not filename.startswith(("tests/fixtures/", "docs/")):
            raise ValueError(f"OS-only route does not accept this change: {filename}")
    if not languages:
        raise ValueError("OS-only correction must change a supported source/test file")
    return languages


def run(*argv: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(argv, env=env, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False)
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    return result.stdout


def rust_report(root: Path, output: Path) -> Path:
    cases = selected("KRR_OS_FIX_RUST_CASES", RUST_CASE)
    run("just", "fmt-check")
    run("just", "ast-lint")
    env = {**os.environ, "CARGO_TARGET_DIR": str(root / "target"),
           "CARGO_LLVM_COV_TARGET_DIR": str(root / "target/llvm-cov-target")}
    run("just", "--command", "python3", "scripts/build/cargo_capacity_guard.py",
        "--coverage-domain", "root", "--", "cargo", "llvm-cov", "clean", "--workspace",
        "--profraw-only", env=env)
    expression = " | ".join(f"test(={case})" for case in cases)
    observed = run("just", "native-nextest-diagnostic", expression)
    verify_rust_cases(observed, cases)
    report = output / "rust.lcov"
    run("just", "--command", "cargo", "llvm-cov", "report", "--workspace", "--profile",
        "krr-coverage", "--locked", "--lcov", "--output-path", str(report), env=env)
    return report


def verify_rust_cases(observed: str, cases: list[str]) -> None:
    raw = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", observed)
    passed = re.findall(r"(?m)^\s*PASS\s+\[\s*[\d.]+s\]\s+\(\s*\d+/\d+\)\s+\S+\s+(\S+)\s*$", raw)
    if sorted(passed) != sorted(cases):
        raise ValueError("nextest PASS catalog does not match exact requested cases")


def typescript_report(output: Path) -> Path:
    tests = selected("KRR_OS_FIX_BUN_TESTS", re.compile(r"\./scripts/[\w/.\-]+_test\.ts"))
    for test in tests:
        if ".." in Path(test).parts or not Path(test).is_file():
            raise ValueError(f"missing exact Bun test: {test}")
    run("just", "biome")
    run("just", "typecheck")
    observed = run("bun", "test", "--coverage", "--path-ignore-patterns", "tmp/**", "--coverage-reporter=lcov",
                   f"--coverage-dir={output}", *tests)
    if not re.search(r"(?m)^\s*[1-9][0-9]* pass\s*$", observed):
        raise ValueError("Bun did not execute a passing test")
    return output / "lcov.info"


def python_report(output: Path) -> Path:
    tests = selected("KRR_OS_FIX_PYTHON_CASES", PYTHON_CASE)
    run("just", "python-lint")
    env = {**os.environ, "COVERAGE_FILE": str(output / ".coverage"),
           "PYTHONPATH": os.pathsep.join(("scripts/hooks", "scripts/release", "scripts/build", "scripts/quality"))}
    observed = run(*PYTHON_COVERAGE, "run", "--source=scripts", "-m", "unittest", *tests, env=env)
    if not re.search(r"(?m)^Ran [1-9][0-9]* tests? in ", observed):
        raise ValueError("Python did not execute a passing test")
    report = output / "python.lcov"
    run(*PYTHON_COVERAGE, "lcov", "-o", str(report), env=env)
    return report


def mapped_sources(root: Path, reports: list[Path]) -> set[str]:
    sources: set[str] = set()
    for report in reports:
        for line in report.read_text(encoding="utf-8").splitlines():
            if line.startswith("SF:"):
                normalized = (root / line[3:]).resolve()
                if normalized.is_relative_to(root):
                    sources.add(normalized.relative_to(root).as_posix())
    return sources


def implementation_source(filename: str) -> bool:
    path = Path(filename)
    if "tests" in path.parts or path.stem.endswith(("_test", "_tests")):
        return False
    return filename.startswith(("crates/", "scripts/")) and path.suffix in {".rs", ".ts", ".py"}


def write_receipt(output: Path, base: str, head: str, reports: list[Path], target: bool) -> None:
    summary: object = json.loads((output / "diff.json").read_text(encoding="utf-8"))
    if not isinstance(summary, dict):
        raise ValueError("diff coverage summary is missing")
    measured: object = summary.get("total_num_lines")
    missed: object = summary.get("total_num_violations")
    if type(measured) is not int or measured < 0 or type(missed) is not int or missed != 0:
        raise ValueError("diff coverage report does not confirm zero missed executable lines")
    sources = mapped_sources(Path.cwd().resolve(), reports)
    candidates = {name for name in changed_files(base, head, "--diff-filter=AM") if implementation_source(name)}
    unmapped = sorted(candidates - sources)
    if target and unmapped:
        raise ValueError(f"target OS does not measure changed implementation files: {unmapped}")
    if unmapped:
        print(f"Local coverage does not map these files; target OS verification is required: {unmapped}")
    receipt = {"base": base, "head": head, "phase": "target" if target else "local",
               "os": platform.system(), "unmapped": unmapped, "measured_lines": measured,
               "missed_lines": missed, "diff_coverage": 100 if measured else None}
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False) + "\n", encoding="utf-8")


def check(base: str, head: str, target: bool = False) -> Path:
    if not SHA.fullmatch(base) or not SHA.fullmatch(head) or git("rev-parse", "HEAD") != head:
        raise ValueError("OS-only check requires exact current and target SHAs")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("OS-only check requires a clean checkout")
    run("git", "merge-base", "--is-ancestor", base, head)
    run("git", "diff", "--check", base, head)
    languages = changed_languages(base, head)
    root = Path.cwd().resolve()
    parent = root / "tmp/quality/os-limited-fix"
    parent.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=f"{head}-", dir=parent))
    reports: list[Path] = []
    if "rust" in languages:
        reports.append(rust_report(root, output))
    if "typescript" in languages:
        reports.append(typescript_report(output))
    if "python" in languages:
        reports.append(python_report(output))
    if any(not report.is_file() or report.stat().st_size == 0 for report in reports):
        raise ValueError("fresh local coverage report missing")
    run(*DIFF_COVER, *(str(report) for report in reports), "--compare-branch", base,
        "--fail-under", "100", "--show-uncovered", "--format", f"json:{output / 'diff.json'}")
    if git("rev-parse", "HEAD") != head or git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("source changed during local OS-only verification")
    write_receipt(output, base, head, reports, target)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--target", action="store_true")
    args = parser.parse_args()
    output = check(args.base, args.head, args.target)
    if args.target and (github_output := os.environ.get("GITHUB_OUTPUT")):
        with Path(github_output).open("a", encoding="utf-8") as stream:
            stream.write(f"receipt={output / 'receipt.json'}\n")
    print(f"OS-only check complete: {output}")


if __name__ == "__main__":
    main()
