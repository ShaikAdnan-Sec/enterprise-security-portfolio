import type { Page } from "playwright";
import { readCsv, type Action, type Application, type Outcome, type Session } from "./plan.ts";

const FAMILIES = ["Jugah", "Nanang", "Unggang", "Langgi", "Ngumbang", "Bangau", "Linang", "Empaling", "Gerinang", "Nyipa"];
const GIVEN = ["Mary", "Agnes", "Christina", "Juliana", "Monica", "Peter", "Michael", "Albert", "Joseph", "Patrick"];
const CONTACTS = ["Call", "SMS", "Visit", "Letter", "Note"];
const OUTCOMES = [
  "No answer, will try again tomorrow",
  "Borrower will pay at the branch this week",
  "Business slow after the floods, asked for time",
  "Reminder sent with the overdue amount",
  "Spoke to the borrower, payment made by DuitNow today",
];

function random(below: number): number {
  return Math.floor(Math.random() * below);
}

function digits(value: number, width: number): string {
  return String(value).padStart(width, "0");
}

export function loanSystem(url: string, secrets: string): Application {
  const passwords = new Map(readCsv(`${secrets}/staff-credentials.csv`).map((row) => [row.username!, row.password!]));
  const field = (page: Page, name: string) => page.locator(`[name="${name}"]`);

  async function chooseOption(page: Page, name: string, pick: number) {
    const values = await field(page, name).locator("option").evaluateAll(
      (options) => options.map((option) => (option as unknown as { value: string }).value).filter((value) => value !== ""));
    await field(page, name).selectOption(values[pick % values.length]!);
  }

  async function open(page: Page, path: string) {
    const response = await page.goto(`${url}${path}`);
    if (!response || response.status() !== 200 || new URL(page.url()).pathname !== path) {
      throw new Error(`${path} answered ${response?.status()} at ${page.url()}`);
    }
  }

  async function openOneOf(page: Page, path: string, pick: number): Promise<Outcome> {
    await open(page, path);
    const links = page.locator("tbody tr td:first-child a");
    const count = await links.count();
    if (count === 0) return "nothing to do";
    await links.nth(pick % count).click();
    await page.getByRole("heading", { level: 1 }).waitFor();
    return "done";
  }

  async function draftApplication(page: Page, pick: number): Promise<Outcome> {
    const name = `${GIVEN[pick % GIVEN.length]} anak ${FAMILIES[Math.floor(pick / 10) % FAMILIES.length]}`;
    await open(page, "/Borrowers/New");
    await field(page, "Input.FullName").fill(name);
    await field(page, "Input.Mykad").fill(`${digits(70 + random(25), 2)}${digits(1 + random(12), 2)}${digits(1 + random(28), 2)}-13-${digits(random(10000), 4)}`);
    await field(page, "Input.Phone").fill(`016-8${digits(random(1_000_000), 6)}`);
    await field(page, "Input.AddressLine").fill(`Lot ${1 + (pick % 400)}, Jalan Pasar`);
    await chooseOption(page, "Input.Town", pick);
    await field(page, "Input.BusinessName").fill(`Perniagaan ${name.split(" ")[0]}`);
    await chooseOption(page, "Input.BusinessType", pick);
    await field(page, "Input.MonthlyIncome").fill(String(2800 + (pick % 30) * 100));
    await field(page, "Input.MonthlyExpenses").fill(String(900 + (pick % 9) * 100));
    await chooseOption(page, "Input.BankName", pick);
    await field(page, "Input.BankAccount").fill(`11${digits(random(1_000_000_000), 10)}`);
    await field(page, "Input.BankAccountHolder").fill(name);
    await page.getByRole("button", { name: "Save borrower" }).click();
    await page.locator(".flash.ok", { hasText: "Borrower saved." }).waitFor();
    await page.getByRole("link", { name: "New loan application" }).click();
    await field(page, "ProductCode").selectOption("MBU");
    await field(page, "Amount").fill(String(1000 + (pick % 15) * 500));
    await field(page, "TermMonths").fill(String(6 + (pick % 5) * 6));
    await field(page, "Purpose").fill("Stock for the coming season");
    await page.getByRole("button", { name: "Save draft" }).click();
    await page.locator("h1 .pill", { hasText: "Draft" }).waitFor();
    return "done";
  }

  async function recordContact(page: Page, pick: number): Promise<Outcome> {
    if ((await openOneOf(page, "/Collections", pick)) === "nothing to do") return "nothing to do";
    const form = page.locator('form[action*="handler=Action"]');
    await form.locator('[name="ActionType"]').selectOption(CONTACTS[pick % CONTACTS.length]!);
    await form.locator('[name="Outcome"]').fill(OUTCOMES[pick % OUTCOMES.length]!);
    await form.getByRole("button").click();
    await page.locator(".flash.ok", { hasText: "Contact recorded." }).waitFor();
    return "done";
  }

  async function downloadBatch(page: Page, pick: number): Promise<Outcome> {
    await open(page, "/Disbursements");
    const files = page.getByRole("link", { name: /SENDERA_BULKPAY_DB/ });
    const count = await files.count();
    if (count === 0) return "nothing to do";
    const [download] = await Promise.all([page.waitForEvent("download"), files.nth(pick % count).click()]);
    const failure = await download.failure();
    if (failure) throw new Error(`batch download failed: ${failure}`);
    return "done";
  }

  return {
    async signIn(page: Page, session: Session) {
      const password = passwords.get(session.account);
      if (!password) throw new Error(`no loan system credentials for ${session.account}`);
      await page.goto(`${url}/Login`);
      await page.getByLabel("Username").fill(session.account);
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Sign in" }).click();
      await page.getByRole("heading", { level: 1, name: /Selamat datang/ }).waitFor();
    },
    async perform(page: Page, { action, pick }: Action) {
      switch (action) {
        case "view_borrowers": return openOneOf(page, "/Borrowers", pick);
        case "view_loans": return openOneOf(page, "/Loans", pick);
        case "view_users": await open(page, "/Admin/Users"); return "done";
        case "draft_application": return draftApplication(page, pick);
        case "record_contact": return recordContact(page, pick);
        case "download_batch": return downloadBatch(page, pick);
        default: throw new Error(`unknown loan system action ${action}`);
      }
    },
    async signOut(page: Page) {
      await page.getByRole("button", { name: "Sign out" }).click();
      await page.getByRole("heading", { name: "Signed out" }).waitFor();
    },
  };
}
