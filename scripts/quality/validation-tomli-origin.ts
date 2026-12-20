import { beforeEach, describe, expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { fixtures } from "./validation-fixture-state";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { tomliVendorFixture } from "./validation-template-copy";

export function validationTomliOrigin(): void {
  describe("Tomli provenance source fingerprint", () => {
    let root: string;
    let originalDigest: string;
    beforeEach(() => {
      root = tomliVendorFixture();
      originalDigest = inspectOwnedValidationContract(root).sourceDigest;
    });
    test("provenance bytes contribute to the source fingerprint", () => {
      const provenancePath = path.join(root, "scripts/release/_tomli/upstream-provenance.json");
      const provenance = JSON.parse(fs.readFileSync(provenancePath, "utf8"));
      fs.writeFileSync(provenancePath, `${JSON.stringify(provenance, null, 4)}\n`);
      track(root);
      const reformatted = inspectOwnedValidationContract(root);
      expect(reformatted.issues).toEqual([]);
      expect(reformatted.sourceDigest).not.toBe(originalDigest);
    });
  });

  test("Tomli provenance file pins compare by keys and values, independent of JSON property order", () => {
    const root = tomliVendorFixture();
    const provenancePath = path.join(root, "scripts/release/_tomli/upstream-provenance.json");
    const provenance = JSON.parse(fs.readFileSync(provenancePath, "utf8"));
    provenance.files = Object.fromEntries(Object.entries(provenance.files).reverse());
    fs.writeFileSync(provenancePath, `${JSON.stringify(provenance, null, 2)}\n`);
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toEqual([]);
  });

  test("Tomli Ruff and provenance authority must be Git tracked", () => {
    const root = tomliVendorFixture(false);
    const missingAuthorities = codes(root);
    expect(missingAuthorities).toContain("untracked-authority:scripts/release/_tomli/ruff.toml");
    expect(missingAuthorities).toContain(
      "untracked-authority:scripts/release/_tomli/upstream-provenance.json",
    );
  });

  test.each([
    ['target-version = "py39"\nrequired-version = "==0.16.10"\n', "tomli-ruff-config-invalid"],
    ['target-version = "py38"\nrequired-version = "==0.16.9"\n', "tomli-ruff-config-invalid"],
    [
      'target-version = "py38"\nrequired-version = "==0.16.10"\nignore = ["F"]\n',
      "tomli-ruff-config-invalid",
    ],
    [
      'target-version = "py38"\nrequired-version = "==0.16.10"\nselect = ["F"]\n',
      "tomli-ruff-config-invalid",
    ],
    [
      'target-version = "py38"\nrequired-version = "==0.16.10"\nexclude = ["*"]\n',
      "tomli-ruff-config-invalid",
    ],
  ])("Tomli Ruff config cannot weaken or alter static checks: %s", (source, expected) => {
    const root = tomliVendorFixture();
    write(root, "scripts/release/_tomli/ruff.toml", source);
    track(root);
    expect(codes(root)).toContain(`${expected}:scripts/release/_tomli/ruff.toml`);
  });

  test("unknown Git-visible Ruff configs are rejected", () => {
    const root = tomliVendorFixture();
    write(root, "scripts/release/ruff.toml", 'target-version = "py38"\n');
    write(root, "ruff.toml", 'target-version = "py38"\n');
    write(root, ".ruff.toml", 'target-version = "py38"\n');
    track(root);
    const initialIssueCodes = codes(root);
    expect(initialIssueCodes).toContain("unknown-ruff-config:scripts/release/ruff.toml");
    expect(initialIssueCodes).toContain("unknown-ruff-config:ruff.toml");
    expect(initialIssueCodes).toContain("unknown-ruff-config:.ruff.toml");
    write(root, "pyproject.toml", '[tool.ruff]\ntarget-version = "py38"\n');
    track(root);
    expect(codes(root)).toContain("unknown-ruff-config:pyproject.toml");
  });

  test("ignored Ruff ancestor configs are rejected and fingerprinted", () => {
    const root = tomliVendorFixture();
    const before = inspectOwnedValidationContract(root);
    write(root, ".gitignore", "tmp/\nnode_modules/\nscripts/ruff.toml\n");
    write(root, "scripts/ruff.toml", 'ignore = ["F"]\n');
    track(root);
    const index = readOwnedRepositoryIndex(root);
    expect(index.tracked).not.toContain("scripts/ruff.toml");
    expect(index.untracked).not.toContain("scripts/ruff.toml");
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toContainEqual({
      code: "unknown-ruff-config",
      path: "scripts/ruff.toml",
      detail: "",
    });
    expect(report.sourceDigest).not.toBe(before.sourceDigest);
  });

  test("active XDG Ruff config is rejected and fingerprinted", () => {
    const originalXdgConfigHome = process.env.XDG_CONFIG_HOME;
    const configHome = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "krr-ruff-xdg-")));
    fixtures.push(configHome);
    process.env.XDG_CONFIG_HOME = configHome;
    try {
      const root = tomliVendorFixture();
      const before = inspectOwnedValidationContract(root);
      const configPath = path.join(configHome, "ruff", "ruff.toml");
      fs.mkdirSync(path.dirname(configPath), { recursive: true });
      fs.writeFileSync(configPath, 'ignore = ["F"]\n');
      const report = inspectOwnedValidationContract(root);
      expect(report.issues).toContainEqual({
        code: "unknown-ruff-config",
        path: configPath,
        detail: "",
      });
      expect(report.sourceDigest).not.toBe(before.sourceDigest);
    } finally {
      if (originalXdgConfigHome === undefined) delete process.env.XDG_CONFIG_HOME;
      else process.env.XDG_CONFIG_HOME = originalXdgConfigHome;
    }
  });
}
