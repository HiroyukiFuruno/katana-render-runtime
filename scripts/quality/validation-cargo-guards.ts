import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { RUNTIME_QUALITY_LEAVES } from "../html/harness-contract-graph";
import {
  inspectMathJaxUnusedAuditRoute,
  inspectPlaywrightRoute,
} from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { strictUnusedRegistrationFixture } from "./validation-strict-fixture";

export function validationCargoGuards(): void {
  test.each(["current", "previous canonical"] as const)(
    "owned validation accepts runtime asset command order: %s",
    (order) => {
      const commands = actualRecipeBody("runtime-asset-script-other-run").split("\n");
      const asset = commands.find((line) =>
        line.includes("./scripts/runtime-assets/runtime-asset-common_test.ts"),
      );
      const host = commands.find((line) => line.includes("runtime-rust-facts-host_test.ts"));
      const moon = commands.find((line) =>
        line.startsWith("python3 scripts/quality/moon_cache_contract_test.py"),
      );
      if (!asset || !host || !moon) throw new Error("missing runtime asset order fixture");
      const owned =
        "bun test --path-ignore-patterns 'tmp/**' ./scripts/quality/owned-source-inventory_test.ts ./scripts/quality/owned-validation-contract_test.ts";
      const body =
        order === "current"
          ? commands.join("\n")
          : [
              host,
              owned,
              moon,
              asset,
              ...commands.filter((line) => ![asset, host, moon].includes(line)),
            ].join("\n");
      const root = strictUnusedRegistrationFixture();
      recipes(root, {
        "runtime-asset-script-other-run": body,
        ...(order === "previous canonical"
          ? {
              "runtime-asset-script-aggregate-run":
                "bun scripts/runtime-bundles/runtime-unused-check.ts --gate",
            }
          : {}),
      });
      if (order === "previous canonical") {
        const justfile = path.join(root, "Justfile");
        let content = fs.readFileSync(justfile, "utf8");
        for (const [id] of RUNTIME_QUALITY_LEAVES) {
          const block = `${id}-run:\n    ${actualRecipeBody(`${id}-run`)}\n`;
          expect(content).toContain(block);
          content = content.replace(block, "");
        }
        write(root, "Justfile", content);
      }
      track(root);
      const report = inspectMathJaxUnusedAuditRoute(root);
      expect(report.binding).toMatchObject({
        standardCommandVerified: true,
        standardLocalCheckRegistered: true,
        standardCiCheckRegistered: true,
      });
      const browserRoute = inspectPlaywrightRoute(root);
      expect(browserRoute.localRegistered).toBe(true);
      expect(browserRoute.ciRegistered).toBe(true);
      expect(
        report.issues.filter((issue) => issue.code.startsWith("mathjax-host-evidence")),
      ).toEqual([]);
    },
  );
}
