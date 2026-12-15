import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Locator, type Page } from "@playwright/test";

const SECRETS = process.env.SECRETS_DIR ?? "/secrets";

export interface Staff {
  username: string;
  password: string;
  role: string;
  branch: string;
  active: string;
  display_name: string;
}

export function staff(): Staff[] {
  const [header, ...lines] = readFileSync(join(SECRETS, "staff-credentials.csv"), "utf8").trim().split(/\r?\n/);
  const columns = header!.split(",");
  return lines.map((line) => Object.fromEntries(line.split(",").map((value, i) => [columns[i]!, value])) as unknown as Staff);
}

const taken = new Set<string>();

export function member(role: string, branch?: string): Staff {
  const found = staff().reverse().find((s) => s.role === role && s.active === "true" && (!branch || s.branch === branch) && !taken.has(s.username));
  if (!found) throw new Error(`no active ${role} at ${branch ?? "any branch"}`);
  taken.add(found.username);
  return found;
}

export function watchConsole(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(msg.text());
  });
  page.on("pageerror", (error) => problems.push(error.message));
  return problems;
}

export function field(page: Page, name: string): Locator {
  return page.locator(`[name="${name}"]`);
}

export async function signIn(page: Page, who: Staff): Promise<void> {
  await page.goto("/Login");
  await page.getByLabel("Username").fill(who.username);
  await page.getByLabel("Password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Selamat datang");
}

export function randomMykad(): string {
  const year = 70 + Math.floor(Math.random() * 25);
  const month = 1 + Math.floor(Math.random() * 12);
  const day = 1 + Math.floor(Math.random() * 28);
  const serial = Math.floor(Math.random() * 10000);
  const pad = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${pad(year)}${pad(month)}${pad(day)}-13-${pad(serial, 4)}`;
}
