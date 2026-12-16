import { readFileSync } from "node:fs";
import { expect, test, type Browser, type Page } from "@playwright/test";

interface Person {
  username: string;
  password: string;
  name: string;
  role: string;
  active: string;
}

function person(role: string, index: number): Person {
  const [header, ...lines] = readFileSync(`${process.env.SECRETS_DIR ?? "/secrets"}/staff-credentials.csv`, "utf8").trim().split(/\r?\n/);
  const columns = header!.split(",");
  const people = lines.map((line) => Object.fromEntries(line.split(",").map((value, i) => [columns[i]!, value])) as unknown as Person);
  return people.filter((p) => p.role === role && p.active === "true")[index]!;
}

async function open(browser: Browser, role: string, index = 0): Promise<{ page: Page; problems: string[]; who: Person }> {
  const context = await browser.newContext({ baseURL: "https://localhost:8443", ignoreHTTPSErrors: true, viewport: { width: 1360, height: 860 } });
  const page = await context.newPage();
  const who = person(role, index);
  await page.goto("/");
  await page.locator("#username").fill(who.username);
  await page.locator("#password").fill(who.password);
  await page.locator("#kc-login").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Overview");
  const problems: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(msg.text());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  return { page, problems, who };
}

test("a day is imported, priced, prepared, approved by someone else, paid and reconciled", async ({ browser }) => {
  const operator = await open(browser, "Settlement.Prepare", 3);
  const controller = await open(browser, "Settlement.Approve", 1);

  await operator.page.getByRole("link", { name: "Capture files" }).click();
  const importButton = operator.page.getByRole("button", { name: /^Import 2/ }).first();
  const day = (await importButton.innerText()).replace("Import ", "");
  await importButton.click();
  await expect(operator.page.getByRole("status")).toContainText(`lines for ${day}`);

  await operator.page.getByRole("link", { name: "Exchange rates" }).click();
  if ((await operator.page.getByRole("cell", { name: day }).count()) === 0) {
    await operator.page.getByLabel("Business date").fill(day);
    await operator.page.getByLabel("EUR per MYR").fill("0.2101");
    await operator.page.getByLabel("EUR per SGD").fill("0.6702");
    await operator.page.getByRole("button", { name: "Enter rates" }).click();
    await expect(operator.page.getByRole("status")).toHaveText(`Rates entered for ${day}.`);
  }

  await operator.page.getByRole("link", { name: "Capture files" }).click();
  await operator.page.getByRole("row", { name: day }).getByRole("button", { name: "Prepare batch" }).click();
  await expect(operator.page.locator("h1 .pill")).toHaveText("Prepared");
  await expect(operator.page.getByRole("button", { name: "Approve and send to the bank" })).toHaveCount(0);
  const address = operator.page.url();

  await controller.page.goto(address);
  await controller.page.screenshot({ path: "out/batch-awaiting-approval.png" });
  await controller.page.getByRole("button", { name: "Approve and send to the bank" }).click();
  await expect(controller.page.getByRole("status")).toContainText("signed payment file is with the bank");
  await expect(controller.page.locator("h1 .pill")).toHaveText("Released");

  await expect(async () => {
    await operator.page.goto("/Batches");
    await operator.page.getByRole("button", { name: "Check for bank reports" }).click();
    await operator.page.goto(address);
    await expect(operator.page.locator("h1 .pill")).toHaveText("Completed", { timeout: 1000 });
  }).toPass({ timeout: 40_000 });
  await expect(operator.page.locator("tbody .pill.ok").first()).toContainText("Paid");
  await operator.page.screenshot({ path: "out/batch-completed.png" });
  await operator.page.goto("/");
  await operator.page.screenshot({ path: "out/overview.png" });
  expect(operator.problems).toEqual([]);
  expect(controller.problems).toEqual([]);
});

test("signing out returns to a signed-out page and ends the directory session", async ({ browser }) => {
  const { page } = await open(browser, "Settlement.Compliance", 1);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Signed out");
  await page.getByRole("link", { name: "Sign in again" }).click();
  await expect(page.locator("#kc-login")).toBeVisible();
});

test("the overview fits a phone @phone", async ({ page }) => {
  const who = person("Settlement.Prepare", 4);
  await page.goto("/");
  await page.locator("#username").fill(who.username);
  await page.locator("#password").fill(who.password);
  await page.locator("#kc-login").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Overview");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
