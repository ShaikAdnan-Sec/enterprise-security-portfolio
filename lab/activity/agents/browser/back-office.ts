import { createHmac } from "node:crypto";
import type { Page } from "playwright";
import { readCsv, type Action, type Application, type Session } from "./plan.ts";

function totp(secret: string): string {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const mac = createHmac("sha1", Buffer.from(secret, "utf8")).update(counter).digest();
  const offset = mac[mac.length - 1]! & 15;
  return String((mac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

export function backOffice(url: string, secrets: string): Application {
  const staff = new Map(readCsv(`${secrets}/staff-credentials.csv`).map((row) => [row.username!, row]));
  const customers = readCsv(`${secrets}/customer-credentials.csv`).map((row) => row.customer_id!);

  return {
    async signIn(page: Page, session: Session) {
      const member = staff.get(session.upn);
      if (!member) throw new Error(`no back office credentials for ${session.upn}`);
      await page.goto(url);
      await page.getByRole("link", { name: /sign in/i }).click();
      await page.locator("#username").fill(member.username!);
      await page.locator("#password").fill(member.password!);
      await page.locator("#kc-login").click();
      await page.locator("#otp").waitFor();
      const remaining = 30 - (Math.floor(Date.now() / 1000) % 30);
      if (remaining < 4) await page.waitForTimeout((remaining + 1) * 1000);
      await page.locator("#otp").fill(totp(member.totp_secret!));
      await page.locator("#kc-login").click();
      await page.getByRole("button", { name: "Sign out" }).waitFor();
    },
    async perform(page: Page, { action, pick }: Action) {
      const customer = customers[pick % customers.length]!;
      switch (action) {
        case "search_customer":
          await page.goto(`${url}/#/customers`);
          await page.getByLabel(/Phone, name, email or customer ID/).fill(customer);
          await page.getByRole("button", { name: "Search" }).click();
          await page.getByRole("link", { name: customer }).waitFor();
          return "done";
        case "view_customer":
          await page.goto(`${url}/#/customers/${customer}`);
          await page.getByRole("heading", { name: "Recent transactions" }).waitFor();
          await page.goto(`${url}/#/customers`);
          await page.getByLabel(/Phone, name, email or customer ID/).waitFor();
          return "done";
        default:
          throw new Error(`unknown back office action ${action}`);
      }
    },
    async signOut(page: Page) {
      await page.getByRole("button", { name: "Sign out" }).click();
      await page.getByRole("link", { name: /sign in/i }).waitFor();
    },
  };
}
