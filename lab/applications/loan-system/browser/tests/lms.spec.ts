import { expect, test } from "@playwright/test";
import { field, member, randomMykad, signIn, watchConsole } from "./helpers.js";

test("a loan officer onboards a borrower and submits an application", async ({ page }) => {
  const problems = watchConsole(page);
  const officer = member("LoanOfficer", "SBW-BR");
  await signIn(page, officer);
  await expect(page.locator(".who .meta")).toContainText("SBW-BR");
  await expect(page.locator(".tile").first()).toBeVisible();

  await page.getByRole("link", { name: "New borrower" }).first().click();
  const name = `Jenny anak Ugak ${Date.now() % 100000}`;
  await field(page, "Input.FullName").fill(name);
  await field(page, "Input.Mykad").fill(randomMykad());
  await field(page, "Input.Phone").fill("016-8123456");
  await field(page, "Input.AddressLine").fill("Rumah Panjang Nanga Sumpa");
  await field(page, "Input.Town").selectOption("Kapit");
  await field(page, "Input.BusinessName").fill("Tenunan Pua Jenny");
  await field(page, "Input.BusinessType").selectOption("Handicraft and weaving");
  await field(page, "Input.MonthlyIncome").fill("4200");
  await field(page, "Input.MonthlyExpenses").fill("1600");
  await field(page, "Input.BankName").selectOption("Bank Rakyat");
  await field(page, "Input.BankAccount").fill("110223344556");
  await field(page, "Input.BankAccountHolder").fill(name);
  await page.getByRole("button", { name: "Save borrower" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
  await expect(page.locator(".flash.ok")).toHaveText("Borrower saved.");

  await page.getByRole("link", { name: "New loan application" }).click();
  await field(page, "ProductCode").selectOption("MBU");
  await field(page, "Amount").fill("8000");
  await field(page, "TermMonths").fill("18");
  await field(page, "Purpose").fill("Rattan and dyes for pua kumbu orders");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("h1 .pill")).toHaveText("Draft");
  await expect(page.getByText("Quote if disbursed today")).toBeVisible();

  await page.getByLabel("The borrower has signed consent for a credit bureau check").check();
  await page.getByRole("button", { name: "Pull credit report and submit" }).click();
  await expect(page.locator(".flash.ok")).toHaveText("Submitted to credit assessment.");
  await expect(page.locator("h1 .pill")).toHaveText("Submitted");
  await expect(page.locator("dl.facts").nth(1)).toContainText("Standard (credit)");
  await expect(page.getByRole("button", { name: "Approve loan" })).toHaveCount(0);
  expect(problems).toEqual([]);
});

test("finance sees the disbursement queue and recent batch files", async ({ page }) => {
  const problems = watchConsole(page);
  await signIn(page, member("Finance"));
  await page.getByRole("link", { name: "Disbursements" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Disbursements");
  await expect(page.locator("table").first().locator("tbody tr").first()).toBeVisible();
  await expect(page.getByRole("link", { name: /SENDERA_BULKPAY_DB/ }).first()).toBeVisible();
  expect(problems).toEqual([]);
});

test("collections works an arrears list and opens the loan", async ({ page }) => {
  const problems = watchConsole(page);
  await signIn(page, member("Collections", "KCH-HQ"));
  await page.getByRole("link", { name: "Collections" }).click();
  const first = page.locator("tbody tr").first().getByRole("link");
  await first.click();
  await expect(page.getByRole("heading", { name: "Repayment schedule" })).toBeVisible();
  await expect(page.locator("tr.overdue").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("signing out ends the session", async ({ page }) => {
  await signIn(page, member("CustomerService"));
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Signed out" })).toBeVisible();
  await page.goto("/Loans");
  await expect(page).toHaveURL(/\/Login/);
});

test("the sign-in page works on a phone @phone", async ({ page }) => {
  await page.goto("/Login");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  const box = await page.locator(".login").boundingBox();
  expect(box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
});
