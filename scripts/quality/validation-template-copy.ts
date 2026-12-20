import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { recipeBodies } from "./validation-fixture-commands";
import { fixtureTemplate } from "./validation-fixture-hooks";
import { capacityGuardUnitCommand } from "./validation-fixture-playwright";
import { fixtures } from "./validation-fixture-state";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";

export function fixture(): string {
  const template = fixtureTemplate;
  if (template === undefined) throw new Error("fixture template is not ready");
  const parent = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "krr-owned-contract-")));
  fixtures.push(parent);
  const root = path.join(parent, "fixture");
  fs.cpSync(template, root, {
    recursive: true,
    mode: fs.constants.COPYFILE_FICLONE,
  });
  return root;
}

export function capacityRegistrationFixture(): string {
  const root = fixture();
  write(
    root,
    "scripts/build/cargo_capacity_guard_active_profile_test.py",
    "import unittest\nclass TestCapacityGuardActiveProfile(unittest.TestCase):\n    def test_active_profile(self):\n        self.assertTrue(True)\n",
  );
  recipes(root, { unit: `${recipeBodies.unit}\n${capacityGuardUnitCommand}` });
  track(root);
  return root;
}

export function parserFixture(): string {
  return fixture();
}

export const tomliVendorPaths = [
  "__init__.py",
  "_types.py",
  "_re.py",
  "_parser.py",
  "py.typed",
  "LICENSE",
  "upstream-provenance.json",
  "ruff.toml",
] as const;

export function tomliVendorFixture(trackVendor = true): string {
  const root = fixture();
  for (const name of tomliVendorPaths)
    write(
      root,
      `scripts/release/_tomli/${name}`,
      fs.readFileSync(path.join(import.meta.dir, "../release/_tomli", name), "utf8"),
    );
  if (trackVendor) track(root);
  return root;
}
