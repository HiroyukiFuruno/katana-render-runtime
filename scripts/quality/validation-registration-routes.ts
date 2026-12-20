import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { capacityRegistrationFixture, fixture } from "./validation-template-copy";

export function validationRegistrationRoutes(): void {
  test("owned Python registration accepts capacity tests with the exact RTK proxy definition", () => {
    const root = capacityRegistrationFixture();
    const capacityTest = "scripts/build/cargo_capacity_guard_active_profile_test.py";
    const report = inspectOwnedValidationContract(root);
    expect(report.units.python).toContain(capacityTest);
    expect(
      report.issues.filter(
        (issue) =>
          issue.path === capacityTest &&
          ["unit-local-missing", "unit-ci-missing"].includes(issue.code),
      ),
    ).toEqual([]);
  });

  test.each([
    ["{{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}}", true],
    ["scripts/release/unlocked-requirements.txt", false],
  ] as const)(
    "owned Python discovery verifies the uv requirements binding: %s",
    (requirements, accepted) => {
      const root = fixture();
      const justfilePath = path.join(root, "Justfile");
      const justfile = fs.readFileSync(justfilePath, "utf8");
      const discovery = "python3 -m unittest discover -s scripts -p '*_test.py'";
      const next = justfile.replace(
        discovery,
        `uv run --no-project --with-requirements ${requirements} ${discovery}`,
      );
      expect(next).not.toBe(justfile);
      write(root, "Justfile", next);
      track(root);
      const report = inspectOwnedValidationContract(root);
      const codes = report.issues
        .filter(
          ({ path: source, code }) => source === "scripts/tool_test.py" && code.startsWith("unit-"),
        )
        .map(({ code }) => code);
      expect(codes).toEqual(accepted ? [] : ["unit-local-missing", "unit-ci-missing"]);
    },
  );

  test.each([
    [
      "RTK default changed",
      'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
      'RTK := env_var_or_default("RTK", "rtk")',
    ],
    [
      "empty RTK semantics changed",
      'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
      'RTK_PROXY_CMD := RTK + " proxy "',
    ],
    [
      "duplicate RTK definition",
      'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
      'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)\nRTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
    ],
    [
      "duplicate definition",
      'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
      'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }\nRTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
    ],
  ] as const)(
    "owned Python registration rejects RTK proxy definition mutation: %s",
    (_name, before, after) => {
      const root = capacityRegistrationFixture();
      const justfilePath = path.join(root, "Justfile");
      const justfile = fs.readFileSync(justfilePath, "utf8");
      const changed = justfile.replace(before, after);
      expect(changed).not.toBe(justfile);
      write(root, "Justfile", changed);
      track(root);

      const capacityTest = "scripts/build/cargo_capacity_guard_active_profile_test.py";
      const report = inspectOwnedValidationContract(root);
      expect(report.issues).toEqual(
        expect.arrayContaining([
          expect.objectContaining({ code: "unit-local-missing", path: capacityTest }),
          expect.objectContaining({ code: "unit-ci-missing", path: capacityTest }),
        ]),
      );
    },
  );
}
