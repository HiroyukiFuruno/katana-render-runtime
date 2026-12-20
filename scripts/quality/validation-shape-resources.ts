import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { generatedRuntimeRustAssetPaths } from "../runtime-assets/runtime-package-asset-compressor";
import {
  inspectGeneratedRustCheckRoute,
  inspectOwnedValidationContract,
} from "./owned-validation-contract";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { recipeBodies } from "./validation-fixture-commands";
import { fixtures } from "./validation-fixture-state";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { fixture, tomliVendorFixture } from "./validation-template-copy";

export const shapeResource =
  "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources/shapes/basic.xml";

export const addedShapeResource =
  "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources/shapes/added.xml";

export function changeShapeResource(root: string): void {
  write(root, shapeResource, "changed resource bytes");
  track(root);
}
export function validationShapeResources(): void {
  test("generated Rust fingerprint binds same-path resource bytes", () => {
    const root = fixture();
    const before = inspectOwnedValidationContract(root);
    changeShapeResource(root);
    const changed = inspectOwnedValidationContract(root);
    expect(changed.generatedRustAssets.inputCount).toBe(before.generatedRustAssets.inputCount);
    expect(changed.generatedRustAssets.inputDigest).not.toBe(
      before.generatedRustAssets.inputDigest,
    );
    expect(changed.sourceDigest).not.toBe(before.sourceDigest);
  });

  test("generated Rust fingerprint binds added paths and restores after removal", () => {
    const root = fixture();
    changeShapeResource(root);
    const changed = inspectGeneratedRustCheckRoute(root);
    write(root, addedShapeResource, "additional same-group resource");
    track(root);
    const withAdded = inspectGeneratedRustCheckRoute(root);
    expect(withAdded.inputCount).toBe(changed.inputCount + 1);
    expect(withAdded.inputDigest).not.toBe(changed.inputDigest);
    expect(withAdded.paths).toEqual(changed.paths);

    fs.rmSync(path.join(root, addedShapeResource));
    track(root);
    const withRemoved = inspectGeneratedRustCheckRoute(root);
    expect(withRemoved.inputCount).toBe(changed.inputCount);
    expect(withRemoved.inputDigest).toBe(changed.inputDigest);
  });

  test("generated Rust resource symlinks fail closed during source fingerprinting", () => {
    const root = fixture();
    const outsideRoot = fs.mkdtempSync(path.join(os.tmpdir(), "krr-generated-rust-outside-"));
    fixtures.push(outsideRoot);
    const outside = path.join(outsideRoot, "outside-resource.xml");
    const linked = path.join(
      root,
      "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources/shapes/linked.xml",
    );
    fs.writeFileSync(outside, "outside target");
    fs.symlinkSync(outside, linked);
    track(root);
    expect(codes(root)).toContain(
      "unsafe-or-missing-source:crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources/shapes/linked.xml",
    );
  });

  test("unknown and missing generated Rust outputs fail closed", () => {
    const root = fixture();
    const unexpected =
      "crates/katana-render-runtime/src/markdown/drawio_renderer/generated/handwritten.rs";
    write(root, unexpected, "pub const UNBOUND: u8 = 0;\n");
    track(root);
    expect(codes(root)).toContain(`generated-rust-output-unexpected:${unexpected}`);

    const expected = generatedRuntimeRustAssetPaths(root)[0];
    if (expected === undefined) throw new Error("expected generated Rust output path");
    fs.rmSync(path.join(root, expected));
    expect(codes(root)).toContain(`unsafe-or-missing-source:${expected}`);
  });

  test.each([
    `#!/bin/sh\n${recipeBodies["runtime-package-asset-check"] ?? ""}`,
    `if false; then\n${recipeBodies["runtime-package-asset-check"] ?? ""}\nfi`,
    `${recipeBodies["runtime-package-asset-check"] ?? ""}\n# hidden comment`,
    `${recipeBodies["runtime-package-asset-check"] ?? ""}\necho extra command`,
    (recipeBodies["runtime-package-asset-check"] ?? "").replace("--check", "--check >/dev/null"),
    (recipeBodies["runtime-package-asset-check"] ?? "").replace("--check", "--write"),
  ])("generated Rust byte-check requires its canonical complete recipe body", (body) => {
    const root = fixture();
    recipes(root, { "runtime-package-asset-check": body });
    const report = inspectOwnedValidationContract(root);
    expect(report.issues.map((issue) => `${issue.code}:${issue.path}`)).toContain(
      "generated-rust-check-command-unverified:Justfile",
    );
    expect(report.generatedRustAssets.localCheckRegistered).toBe(false);
    expect(report.generatedRustAssets.ciCheckRegistered).toBe(false);
  });

  test("generated Rust byte-check must be reachable from local and CI checks", () => {
    const root = fixture();
    recipes(root, {
      "check-standard":
        fixtureRecipeBodies()["check-standard"]?.replace(
          "\njust runtime-package-asset-check",
          "",
        ) ?? "",
    });
    write(
      root,
      ".github/workflows/check.yml",
      "jobs:\n  check:\n    steps:\n      - name: standard\n        run: just unit\n",
    );
    track(root);
    expect(codes(root)).toContain("generated-rust-check-unregistered:runtime-package-asset-check");
  });

  test("official Tomli files, provenance, and its strict Python 3.8 Ruff config are fingerprinted", () => {
    const root = tomliVendorFixture();
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toEqual([]);
    expect(report.sourceDigest).toMatch(/^[a-f0-9]{64}$/);
    const originalDigest = report.sourceDigest;
    write(
      root,
      "scripts/release/_tomli/ruff.toml",
      'target-version = "py39"\nrequired-version = "==0.16.10"\n',
    );
    track(root);
    const mutated = inspectOwnedValidationContract(root);
    expect(mutated.sourceDigest).not.toBe(originalDigest);
    expect(mutated.issues).toContainEqual({
      code: "tomli-ruff-config-invalid",
      path: "scripts/release/_tomli/ruff.toml",
      detail: "",
    });
  });
}
