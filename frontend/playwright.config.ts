import { existsSync } from "node:fs";
import { chromium, defineConfig } from "@playwright/test";

const hasBundledChromium = existsSync(chromium.executablePath());
const systemEdgePaths = [
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
];
const useSystemEdgeFallback =
  !hasBundledChromium &&
  process.platform === "win32" &&
  systemEdgePaths.some((p) => existsSync(p));

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "on-first-retry",
    ...(useSystemEdgeFallback ? { channel: "msedge" as const } : {}),
  },
  webServer: {
    command: "npm run dev",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
