import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests",
  outputDir: "out/results",
  workers: 1,
  timeout: 90_000,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "out/report" }]],
  use: { trace: "retain-on-failure", screenshot: "only-on-failure", viewport: { width: 1360, height: 860 } },
});
