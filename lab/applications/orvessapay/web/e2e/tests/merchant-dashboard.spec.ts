import { expect, test } from "@playwright/test";
import { customer, MERCHANT_WEB, readCsv, signIn } from "./helpers.ts";

const used = new Set<string>();

function malaysianMerchant(index: number) {
  const merchants = readCsv("merchant-users.csv");
  const row = merchants[index];
  if (!row) {
    throw new Error("not enough merchants");
  }
  return row;
}

async function signInAsMerchant(page: import("@playwright/test").Page, index: number) {
  for (let i = index; i < index + 50; i++) {
    const row = malaysianMerchant(i);
    await page.context().clearCookies();
    await signIn(page, MERCHANT_WEB, row.username!, row.password!, row.totp_secret!);
    await expect(page.getByTestId("balance")).toBeVisible();
    if ((await page.getByTestId("balance").innerText()).startsWith("RM")) {
      return row;
    }
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("link", { name: /sign in/i })).toBeVisible();
  }
  throw new Error("no Malaysian merchant found");
}

async function takePayment(page: import("@playwright/test").Page, amount: string) {
  await page.getByRole("button", { name: "Payment requests" }).click();
  await page.getByLabel(/Amount/).first().fill(amount);
  await page.getByLabel("Reference").fill(`E2E-${Date.now()}`);
  await page.getByRole("button", { name: "Create request" }).click();
  const created = page.getByTestId("created-request");
  await expect(created).toBeVisible();
  const requestId = /PR[0-9A-F]{16}/.exec(await created.innerText())![0];
  const payer = await customer(used);
  expect((await payer.call("POST", "/v1/topups", { amount: "200.00", method: "FPX" })).status).toBe(201);
  const paid = await payer.call("POST", "/v1/payments", { payment_request_id: requestId });
  expect(paid.status).toBe(201);
  expect(paid.body.status).toBe("SUCCESS");
  return requestId;
}

test("a merchant signs in with a password and authenticator code, takes a payment and refunds part of it", async ({ page }) => {
  await signInAsMerchant(page, 0);
  const requestId = await takePayment(page, "42.50");
  await page.reload();
  await page.getByRole("button", { name: "Payment requests" }).click();
  const row = page.getByRole("row", { name: new RegExp(requestId) });
  await expect(row.getByText("paid")).toBeVisible();
  await row.getByRole("button", { name: "Refund" }).click();
  await page.locator('input[name="refund"]').fill("2.50");
  await page.locator('form:has(input[name="refund"])').getByRole("button", { name: "Refund", exact: true }).click();
  await expect(page.getByRole("status")).toContainText(`Refunded RM 2.50 on ${requestId}`);
  await page.screenshot({ path: "out/screens/merchant-dashboard-payments.png", fullPage: true });
});

test("SC-88: a signed-in session can redirect payouts to a new bank account with no step-up, approval or notice", async ({ page }) => {
  await signInAsMerchant(page, 10);
  await takePayment(page, "88.00");
  await page.getByRole("button", { name: "Payout account" }).click();
  await page.getByLabel("Bank").selectOption("Bank Rakyat");
  await page.getByLabel("Account number").fill("000077776666");
  await page.getByLabel("Account holder name").fill("Not The Merchant");
  await page.getByRole("button", { name: "Save account" }).click();
  await expect(page.getByRole("status")).toContainText("New payouts go to this account");
  await expect(page.locator("#password")).toHaveCount(0);
  await page.getByRole("button", { name: "Payouts" }).click();
  await page.locator('input[name="payout"]').fill("80.00");
  await page.getByRole("button", { name: "Pay out" }).click();
  await expect(page.getByRole("status")).toContainText("sent to Bank Rakyat ****6666");
  await expect(page.getByRole("row", { name: /\*\*\*\*6666/ })).toBeVisible();
  await page.screenshot({ path: "out/screens/sc-88-payout-redirected.png", fullPage: true });
});

test("the dashboard refuses cross-site changes and keeps its session cookie away from scripts", async ({ page, request }) => {
  await signInAsMerchant(page, 20);
  const cookies = await page.context().cookies();
  const session = cookies.find((c) => c.name === "orvessa_session")!;
  expect(session.httpOnly).toBe(true);
  expect(session.sameSite).toBe("Lax");
  const forged = await request.put(`${MERCHANT_WEB}/api/payout-account`, {
    headers: { Cookie: `orvessa_session=${session.value}`, Origin: "http://attacker.example" },
    data: { bank: "Maybank", account: "000011112222", holder: "Attacker" },
  });
  expect(forged.status()).toBe(403);
  const response = await page.request.get(`${MERCHANT_WEB}/api/session`);
  expect(response.headers()["content-security-policy"]).toContain("script-src 'self'");
});
