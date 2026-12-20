import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { changeCi, splitCiFixture } from "./contract-ci-fixtures";
import { changeMoon, moonFixture } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractMoonIdentity(): void {
  test("rejects detached local preflight and admits non-authoritative CI diagnostics", () => {
    const snapshot = splitCiFixture();
    changeCi(snapshot, (jobs) => {
      jobs.test?.steps.push({ run: "df -h .", if: "always()" });
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
    replaceSources(snapshot, {
      [snapshot.policy.localBridge.source]:
        snapshot
          .read(snapshot.policy.localBridge.source)
          ?.replace("if preflight.returncode != 0:", "if False:") ?? "",
    });
    expect(checkHarnessContract(snapshot)).toContain("local contract preflight missing");
  });

  test.each(["wrong-version", "wrong-select", "wrong-scipy-env", "commented-scipy-env"])(
    "rejects weakened Python policy execution: %s",
    (fault) => {
      const snapshot = moonFixture();
      snapshot.declaredCode = ["scripts/html/managed.py"];
      snapshot.tracked.add("scripts/html/managed.py");
      replaceSources(snapshot, {
        Justfile: (() => {
          const justfile = snapshot.read("Justfile") ?? "";
          if (fault === "wrong-version") return justfile.replace("ruff==0.16.10", "ruff==0.15.0");
          if (fault === "wrong-select") return justfile.replace("F,E4,E7,E9,B,UP", "F");
          if (fault === "wrong-scipy-env")
            return justfile.replace(
              'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
              'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=0.0.0"',
            );
          return justfile.replace(
            'HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION',
            '# HTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=" + HTML_PERFORMANCE_SCIPY_VERSION\nHTML_PERFORMANCE_SCIPY_ENV := "KRR_HTML_PERFORMANCE_SCIPY_VERSION=0.0.0"',
          );
        })(),
      });
      expect(checkHarnessContract(snapshot)).toContain(
        "Python Ruff + strict type check registration unavailable: scripts/html/managed.py",
      );
    },
  );

  test("rejects disabled automatic Rust library and accepts an explicit managed binary source", () => {
    const snapshot = moonFixture();
    snapshot.declaredCode = ["crates/renderer/src/lib.rs"];
    snapshot.tracked.add("crates/renderer/src/lib.rs");
    replaceSources(snapshot, {
      "crates/renderer/Cargo.toml": '[package]\nname="renderer"\nautolib=false\n',
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "Rust workspace/Clippy registration unavailable: crates/renderer/src/lib.rs",
    );
    snapshot.declaredCode = ["crates/renderer/custom/main.rs"];
    snapshot.tracked.add("crates/renderer/custom/main.rs");
    replaceSources(snapshot, {
      "crates/renderer/Cargo.toml":
        '[package]\nname="renderer"\n[[bin]]\nname="renderer"\npath="custom/main.rs"\n',
      "crates/renderer/custom/main.rs": "fn main() {}",
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test("observes check bridge → fixed entry → required static barrier → HTML leaf", () => {
    expect(checkHarnessContract(moonFixture())).toEqual([]);
  });

  test.each([
    [
      "CAS read integrity missing",
      (source: string) => source.replace("    verifyIntegrity: true\n", ""),
    ],
    [
      "CAS read integrity disabled",
      (source: string) => source.replace("verifyIntegrity: true", "verifyIntegrity: false"),
    ],
    [
      "CAS output caching missing",
      (source: string) => source.replace("  casOutputsCache: true\n", ""),
    ],
    [
      "CAS output caching disabled",
      (source: string) => source.replace("casOutputsCache: true", "casOutputsCache: false"),
    ],
  ] as const)("rejects workspace %s", (_name, mutate) => {
    const snapshot = moonFixture();
    const source = snapshot.read(".moon/workspace.yml");
    if (source === undefined) throw new Error("Moon workspace fixture is missing");
    const changed = mutate(source);
    expect(changed).not.toBe(source);
    replaceSources(snapshot, { ".moon/workspace.yml": changed });
    expect(checkHarnessContract(snapshot)).toContain(
      "moon contract invalid: moon version, project, and verified CAS cache binding differs",
    );
  });

  test("rejects a heavy task without the static ancestor", () => {
    const snapshot = moonFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["html-test"]) tasks["html-test"].deps = [];
    });
    expect(checkHarnessContract(snapshot)).toContain("moon static barrier bypass: html-test");
  });

  test("rejects using the owned validation gate as a substitute for the static barrier", () => {
    const snapshot = moonFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["html-test"]) tasks["html-test"].deps = ["owned-validation-contract-check"];
    });
    expect(checkHarnessContract(snapshot)).toContain("moon static barrier bypass: html-test");
  });
}
