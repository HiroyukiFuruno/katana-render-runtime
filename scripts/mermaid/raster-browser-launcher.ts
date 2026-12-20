import fs from "node:fs";
import path from "node:path";
import type { BrowserHandle, BrowserLauncher } from "./official-renderer-types";

interface HeadlessBrowserServer {
  process(): { spawnfile?: string };
  wsEndpoint(): string;
  close(): Promise<void>;
}

interface HeadlessBrowserLauncher {
  launchServer(options: { headless: boolean }): Promise<HeadlessBrowserServer>;
  connect(options: { wsEndpoint: string }): Promise<BrowserHandle>;
}

export async function launchHeadlessBrowser(chromium: BrowserLauncher) {
  if (!hasHeadlessBrowserLauncher(chromium)) {
    throw new Error("Launched Chromium process identity API is unavailable");
  }
  const server = await chromium.launchServer({ headless: true });
  try {
    const spawnedExecutable = server.process().spawnfile;
    if (spawnedExecutable === undefined || !path.isAbsolute(spawnedExecutable)) {
      throw new Error("Launched Chromium process executable path is unavailable");
    }
    const executablePath = fs.realpathSync(spawnedExecutable);
    const browser = await chromium.connect({ wsEndpoint: server.wsEndpoint() });
    return {
      browser,
      executablePath,
      close: async () => {
        try {
          await browser.close();
        } finally {
          await server.close();
        }
      },
    };
  } catch (error) {
    await server.close();
    throw error;
  }
}

function hasHeadlessBrowserLauncher(
  chromium: BrowserLauncher,
): chromium is BrowserLauncher & HeadlessBrowserLauncher {
  const candidate: unknown = chromium;
  if (typeof candidate !== "object" || candidate === null) return false;
  const launchApi = (candidate as { launchServer?: unknown }).launchServer;
  const connectApi = (candidate as { connect?: unknown }).connect;
  return typeof launchApi === "function" && typeof connectApi === "function";
}
