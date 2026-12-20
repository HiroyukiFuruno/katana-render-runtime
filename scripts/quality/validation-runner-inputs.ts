import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { write } from "./validation-fixture-writer";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export function validationRunnerInputs(): void {
  test.each([
    [
      'parser.add_argument("--moon", nargs="+", required=True)',
      'parser.add_argument("--moon", required=True)',
    ],
    ['"env": {**common_env, "CONTRACT_PHASE": "unit"}', '"env": common_env'],
    ["moon_command: list[str] = args.moon", 'moon_command: list[str] = ["moon"]'],
    ['["devDependencies"]["@moonrepo/cli"]', '["devDependencies"]["other-moon"]'],
    ['re.fullmatch(r"\\d+\\.\\d+\\.\\d+", moon_version)', "True"],
  ])("Moon fixture owner binding rejects changed source contract %s", (before, after) => {
    const root = fixture();
    const owner = "scripts/quality/moon_cache_contract_test.py";
    const source = fs.readFileSync(path.join(root, owner), "utf8");
    expect(source).toContain(before);
    write(root, owner, source.replace(before, after));
    expect(codes(root)).toContain(
      `moon-cache-fixture-owner-unverified:tests/fixtures/quality-cache/moon-cache-subject.test.ts`,
    );
  });

  test("Moon fixture owner binding rejects removal of the scheduler failure-barrier assertion", () => {
    const root = fixture();
    const owner = "scripts/quality/moon_cache_contract_test.py";
    const source = fs.readFileSync(path.join(root, owner), "utf8");
    const barrierAssertion = "assert scheduler_failure_barrier_is_closed(failure_phases)";
    expect(source.split(barrierAssertion)).toHaveLength(2);
    write(root, owner, source.replace(barrierAssertion, "assert True"));
    const issueCodes = codes(root);
    expect(issueCodes).toContain(
      "moon-cache-fixture-owner-unverified:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
    expect(issueCodes).toContain("moon-cache-fixture-owner-unregistered:runtime-asset-script-test");
  });

  test.each([
    [
      "direct return before CLI setup",
      "def main() -> int:\n",
      "def main() -> int:\n    return 0\n",
    ],
    [
      "conditional return before CLI setup",
      "def main() -> int:\n",
      "def main() -> int:\n    if True:\n        return 0\n",
    ],
  ])("Moon fixture owner rejects early-success main: %s", (_label, before, after) => {
    const root = fixture();
    const owner = "scripts/quality/moon_cache_contract_test.py";
    const source = fs.readFileSync(path.join(root, owner), "utf8");
    write(root, owner, source.replace(before, after));
    expect(codes(root)).toContain(
      "moon-cache-fixture-owner-unverified:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
  });

  test("Moon fixture itself must consume both owner environment values", () => {
    const root = fixture();
    const fixturePath = "tests/fixtures/quality-cache/moon-cache-subject.test.ts";
    const source = fs.readFileSync(path.join(root, fixturePath), "utf8");
    write(
      root,
      fixturePath,
      source.replace("process.env.CONTRACT_PHASE", "process.env.WRONG_PHASE"),
    );
    const issueCodes = codes(root);
    expect(issueCodes).toContain(
      "moon-cache-fixture-input-unverified:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
    expect(issueCodes).toContain(
      "unit-local-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
    expect(issueCodes).toContain(
      "unit-ci-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
  });

  test.each([
    [
      "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
      "python3 scripts/quality/moon_cache_contract_test.py --moon /usr/bin/moon",
    ],
    [
      "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
      "if false; then python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon; fi",
    ],
    [
      "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
      "#!/bin/sh\nif false; then\npython3 scripts/quality/moon_cache_contract_test.py --moon bun run moon;\nfi",
    ],
    [
      "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
      "# python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
    ],
    [
      "python3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
      "bun -e 'process.exit(0)'\npython3 scripts/quality/moon_cache_contract_test.py --moon bun run moon",
    ],
  ])("Moon fixture owner binding rejects altered recipe command %s", (before, after) => {
    const root = fixture();
    const body = actualRecipeBody("runtime-asset-script-test");
    recipes(root, { "runtime-asset-script-test": body.replace(before, after) });
    const issueCodes = codes(root);
    expect(issueCodes).toContain("moon-cache-fixture-owner-command-unverified:Justfile");
    expect(issueCodes).toContain("moon-cache-fixture-owner-unregistered:runtime-asset-script-test");
    expect(issueCodes).toContain("parser-body-onload-test-unregistered:runtime-asset-script-test");
    expect(issueCodes).toContain(
      "unit-local-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
    expect(issueCodes).toContain(
      "unit-ci-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
    );
  });
}
