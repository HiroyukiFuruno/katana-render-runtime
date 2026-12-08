import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { DrawioResourceInventory } from "./resource-common";

test("a relocated website HTML response cannot be registered as a PNG resource", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "drawio-resource-format-"));
  const image = path.join(root, "logo.png");
  try {
    fs.writeFileSync(image, "<!DOCTYPE html><html><title>Moved</title></html>");
    expect(() => new DrawioResourceInventory(root).manifest()).toThrow(
      "does not match its image extension: logo.png",
    );
    fs.writeFileSync(
      image,
      Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAEElEQVR4AQEFAPr/AAAAAAAABQABZHiVOAAAAABJRU5ErkJggg==",
        "base64",
      ),
    );
    expect(new DrawioResourceInventory(root).manifest().resources).toHaveLength(1);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
