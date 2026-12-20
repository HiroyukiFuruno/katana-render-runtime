import fs from "node:fs";
import path from "node:path";

export function write(root: string, name: string, value: string): void {
  const file = path.join(root, name);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, value);
}

export function writeJson(root: string, name: string, value: unknown): void {
  write(root, name, `${JSON.stringify(value)}\n`);
}

export function updateFixtureTypecheck(root: string, update: (script: string) => string): void {
  const packagePath = path.join(root, "package.json");
  const pkg = JSON.parse(fs.readFileSync(packagePath, "utf8")) as {
    scripts: { typecheck: string };
  };
  pkg.scripts.typecheck = update(pkg.scripts.typecheck);
  writeJson(root, "package.json", pkg);
}
