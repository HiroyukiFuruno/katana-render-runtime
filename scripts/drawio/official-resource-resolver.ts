import fs from "node:fs";
import path from "node:path";
import type { DrawioResourceManifest } from "./resource-common";

interface ResolvedDrawioResource {
  readonly filePath: string;
}

const MIME_TYPES_BY_EXTENSION = new Map([
  [".gif", "image/gif"],
  [".jpg", "image/jpeg"],
  [".jpeg", "image/jpeg"],
  [".png", "image/png"],
  [".svg", "image/svg+xml"],
  [".webp", "image/webp"],
]);

export class OfficialDrawioResourceResolver {
  private readonly resources = new Map<string, ResolvedDrawioResource>();

  constructor(resourcesDir: string, manifestPath: string) {
    this.load(resourcesDir, manifestPath);
  }

  async resolveSvg(svg: string): Promise<string> {
    const attributes = [...svg.matchAll(/(xlink:href|href)="([^"]+)"/g)];
    const replacements = new Map<string, string>();
    for (const match of attributes) {
      const [, attributeName, value] = match;
      if (attributeName === undefined || value === undefined || replacements.has(match[0])) {
        continue;
      }
      replacements.set(match[0], await this.resolvedAttribute(match[0], attributeName, value));
    }
    return svg.replace(/(xlink:href|href)="([^"]+)"/g, (match) => replacements.get(match) ?? match);
  }

  private load(resourcesDir: string, manifestPath: string) {
    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8")) as DrawioResourceManifest;
    for (const entry of manifest.resources) {
      this.resources.set(entry.logicalPath, {
        filePath: path.join(resourcesDir, entry.logicalPath),
      });
    }
  }

  private async resolvedAttribute(
    match: string,
    attributeName: string,
    value: string,
  ): Promise<string> {
    const logicalPath = this.logicalPath(value);
    const resource = this.resources.get(logicalPath);
    if (resource !== undefined) {
      return `${attributeName}="${this.dataUri(resource.filePath)}"`;
    }
    const iconPath = this.officialIconPath(value);
    return iconPath === undefined
      ? match
      : `${attributeName}="${await this.remoteDataUri(iconPath)}"`;
  }

  private logicalPath(value: string): string {
    const pathValue = value
      .replace(/^https?:\/\/[^/]+\//, "")
      .replace(/^katana:\/\/drawio\//, "")
      .replace(/[?#].*$/, "")
      .replace(/^\/+/, "");
    return pathValue.replace(/^assets\/arista\/[^/]+\//, "drawio-libs/libs/arista/");
  }

  private officialIconPath(value: string): string | undefined {
    const url = new URL(value, "https://katana.local");
    if (
      url.protocol !== "https:" ||
      url.hostname !== "icons.diagrams.net" ||
      url.search !== "" ||
      url.hash !== ""
    ) {
      return undefined;
    }
    if (!url.pathname.startsWith("/iconfinder/data/icons/") || !url.pathname.endsWith(".png")) {
      return undefined;
    }
    return url.toString();
  }

  private async remoteDataUri(url: string): Promise<string> {
    let currentUrl = new URL(url);
    for (let redirect = 0; redirect <= 3; redirect += 1) {
      const response = await fetch(currentUrl, { redirect: "manual" });
      if (response.status >= 300 && response.status < 400) {
        const location = response.headers.get("location");
        const nextUrl = location === null ? undefined : new URL(location, currentUrl);
        if (nextUrl?.origin !== currentUrl.origin || nextUrl.hostname !== "icons.diagrams.net") {
          throw new Error(`Official Draw.io resource redirect is not allowed: ${currentUrl}`);
        }
        currentUrl = nextUrl;
        continue;
      }
      if (!response.ok) {
        throw new Error(
          `Official Draw.io resource request failed: ${currentUrl} (${response.status})`,
        );
      }
      const contentType = response.headers.get("content-type")?.split(";", 1)[0]?.trim();
      if (contentType !== "image/png") {
        throw new Error(`Official Draw.io resource is not PNG: ${currentUrl}`);
      }
      return `data:image/png;base64,${Buffer.from(await response.arrayBuffer()).toString("base64")}`;
    }
    throw new Error(`Official Draw.io resource redirect limit exceeded: ${url}`);
  }

  private dataUri(filePath: string): string {
    return `data:${this.mimeType(filePath)};base64,${fs.readFileSync(filePath).toString("base64")}`;
  }

  private mimeType(filePath: string): string {
    const mimeType = MIME_TYPES_BY_EXTENSION.get(path.extname(filePath).toLowerCase());
    if (mimeType === undefined) {
      throw new Error(`Unsupported Draw.io resource type: ${filePath}`);
    }
    return mimeType;
  }
}
