import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectStandalonePerformanceRoute } from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { codes } from "./validation-inventory-issues";
import { performanceHarnessFixture, performanceManifest } from "./validation-performance-recipe";

function changedPerformanceManifest(before: string, after: string): string {
  const root = performanceHarnessFixture();
  const source = fs.readFileSync(path.join(root, performanceManifest), "utf8");
  expect(source).toContain(before);
  write(root, performanceManifest, source.replace(before, after));
  return root;
}

export function validationPerformanceCommand(): void {
  test("standalone performance manifest rejection reaches the repository report", () => {
    const root = changedPerformanceManifest("publish = false", "publish = true");
    expect(codes(root)).toContain(`performance-harness-manifest-unverified:${performanceManifest}`);
  });

  test.each([
    ["workspace", "[workspace]", '[workspace]\nmembers = ["nested"]'],
    ["publish", "publish = false", "publish = true"],
    [
      "default binary",
      'default-run = "krr-html-performance-harness"',
      'default-run = "diagram_resource_probe"',
    ],
    ["probe path", 'path = "src/bin/diagram_resource_probe.rs"', 'path = "src/bin/other.rs"'],
    [
      "extra binary",
      'path = "src/bin/diagram_resource_probe.rs"',
      'path = "src/bin/diagram_resource_probe.rs"\n[[bin]]\nname = "other"\npath = "src/bin/other.rs"',
    ],
    [
      "arms",
      'candidate = ["dep:candidate", "dep:image", "dep:url"]',
      'candidate = ["dep:candidate", "dep:image", "dep:url"]\ndefault = ["baseline"]',
    ],
    [
      "missing frame capture dependency feature",
      'candidate = ["dep:candidate", "dep:image", "dep:url"]',
      'candidate = ["dep:candidate", "dep:url"]',
    ],
    [
      "unreviewed frame backend feature",
      'candidate = ["dep:candidate", "dep:image", "dep:url"]',
      'candidate = ["dep:candidate", "dep:image", "dep:url", "dep:jpeg"]',
    ],
    ["baseline", 'version = "=0.4.23"', 'version = "0.4.23"'],
    ["candidate", "../../../crates/katana-render-runtime", "../../../crates/demo"],
    [
      "image nonoptional",
      'optional = true }\nurl = { version = "2.5.8"',
      'optional = false }\nurl = { version = "2.5.8"',
    ],
    ["image default features enabled", "default-features = false", "default-features = true"],
    ["image default features omitted", ", default-features = false", ""],
    ["image extra backend", 'features = ["png"]', 'features = ["png", "jpeg"]'],
    [
      "image git source",
      'features = ["png"], optional = true }',
      'features = ["png"], optional = true, git = "https://example.invalid/image" }',
    ],
    [
      "image path source",
      'features = ["png"], optional = true }',
      'features = ["png"], optional = true, path = "../image" }',
    ],
    [
      "image registry override",
      'features = ["png"], optional = true }',
      'features = ["png"], optional = true, registry = "other" }',
    ],
    [
      "url nonoptional",
      'url = { version = "2.5.8", optional = true }',
      'url = { version = "2.5.8", optional = false }',
    ],
    [
      "url git source",
      'url = { version = "2.5.8", optional = true }',
      'url = { version = "2.5.8", optional = true, git = "https://example.invalid/url" }',
    ],
    ["missing tempfile dev-dependency", '[dev-dependencies]\ntempfile = "3"', "[dev-dependencies]"],
    [
      "wrong tempfile dev-dependency version",
      '[dev-dependencies]\ntempfile = "3"',
      '[dev-dependencies]\ntempfile = "4"',
    ],
    [
      "unknown tempfile dev-dependency",
      '[dev-dependencies]\ntempfile = "3"',
      '[dev-dependencies]\ntempfile = "3"\nunknown = "1"',
    ],
    [
      "url path source",
      'url = { version = "2.5.8", optional = true }',
      'url = { version = "2.5.8", optional = true, path = "../url" }',
    ],
    ["unknown", 'sha2 = "0.11"', 'sha2 = "0.11"\nunknown = "1"'],
    [
      "missing image dependency",
      'image = { version = "0.25.10", default-features = false, features = ["png"], optional = true }\n',
      "",
    ],
    ["missing url dependency", 'url = { version = "2.5.8", optional = true }\n', ""],
    ["missing profile", "[profile.dev]\ndebug = 1", ""],
    [
      "missing coverage profile",
      '[profile.krr-coverage]\ninherits = "dev"\ndebug = 0\nincremental = false\n',
      "",
    ],
    [
      "wrong coverage profile",
      '[profile.krr-coverage]\ninherits = "dev"\ndebug = 0\nincremental = false\n',
      '[profile.krr-coverage]\ninherits = "dev"\ndebug = 1\nincremental = false\n',
    ],
    ["missing debug", "debug = 1", ""],
    ["debug disabled", "debug = 1", "debug = 0"],
    ["debug full", "debug = 1", "debug = 2"],
    ["debug boolean", "debug = 1", "debug = true"],
    ["debug string", "debug = 1", 'debug = "line-tables-only"'],
    ["other release profile", "debug = 1", "debug = 1\n[profile.release]\ndebug = 1"],
    ["other test profile", "debug = 1", "debug = 1\n[profile.test]\ndebug = 1"],
    ["optimization", "debug = 1", "debug = 1\nopt-level = 0"],
    ["incremental", "debug = 1", "debug = 1\nincremental = false"],
    ["overflow checks", "debug = 1", "debug = 1\noverflow-checks = false"],
    ["debug assertions", "debug = 1", "debug = 1\ndebug-assertions = false"],
  ])("standalone performance manifest rejects %s drift", (_name, before, after) => {
    const root = changedPerformanceManifest(before, after);
    expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
      expect.objectContaining({
        code: "performance-harness-manifest-unverified",
        path: performanceManifest,
      }),
    );
  });
}
