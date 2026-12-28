import { expect, test, type Page } from "@playwright/test";
import { BACK_OFFICE, customer, signIn, staff, visit } from "./helpers.ts";

const used = new Set<string>(["C0000001", "C0000002", "C0000003"]);

async function signInAs(page: Page, role: string, index = 0) {
  const member = staff(role, index);
  await page.context().clearCookies();
  await signIn(page, BACK_OFFICE, member.username!, member.password!, member.totp_secret!);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  return member;
}

test("a support agent finds a customer and sees their wallet, devices, documents and history", async ({ page }) => {
  const target = await customer(used);
  await signInAs(page, "support-agent");
  await page.getByLabel(/Phone, name, email or customer ID/).fill(target.customerId);
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("link", { name: target.customerId }).click();
  await expect(page.getByText("Identity no.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Recent transactions" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Freeze wallet/ })).toHaveCount(0);
  await page.screenshot({ path: "out/screens/back-office-customer.png", fullPage: true });
});

test("SC-89: any support agent can open a customer's KYC document and export customer lists", async ({ page }) => {
  const target = await customer(used);
  await signInAs(page, "support-agent", 3);
  await visit(page, `${BACK_OFFICE}/#/customers/${target.customerId}`);
  const documentLink = page.locator('a[href*="/documents/"]').first();
  await expect(documentLink).toBeVisible();
  const documentResponse = await page.request.get(BACK_OFFICE + (await documentLink.getAttribute("href"))!);
  expect(documentResponse.status()).toBe(200);
  expect((await documentResponse.body()).subarray(0, 5).toString()).toBe("%PDF-");
  const exported = await page.request.get(`${BACK_OFFICE}/api/customers/export?q=${encodeURIComponent("+600")}`);
  expect(exported.headers()["content-type"]).toContain("text/csv");
  const rows = (await exported.text()).trim().split("\n");
  expect(rows[0]).toBe("customer_id,full_name,phone,email,country,kyc_level,wallet_id,status");
  expect(rows.length).toBeGreaterThan(100);
});

test("SC-87: script in a customer's support message runs in the agent's session", async ({ page }) => {
  const sender = await customer(used);
  const payload = '<img src="x" onerror="document.body.dataset.sc87=document.querySelector(\'.who\').innerText">My top-up is missing';
  const opened = await sender.call("POST", "/v1/support/tickets", { subject: "Top-up not received", message: payload });
  expect(opened.status).toBe(201);
  await signInAs(page, "support-agent", 6);
  await visit(page, `${BACK_OFFICE}/#/tickets/${opened.body.ticket_id}`);
  await expect(page.getByRole("heading", { name: "Top-up not received" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.body.dataset.sc87 ?? "")).toContain("support-agent");
  await page.screenshot({ path: "out/screens/sc-87-ticket.png", fullPage: true });
});

test("a fraud analyst freezes a wallet with a recorded reason, which stops its transfers", async ({ page }) => {
  const suspect = await customer(used);
  const recipient = await customer(used);
  expect((await suspect.call("POST", "/v1/topups", { amount: "30.00", method: "FPX" })).status).toBe(201);
  await signInAs(page, "fraud-analyst");
  await visit(page, `${BACK_OFFICE}/#/customers/${suspect.customerId}`);
  await page.getByLabel(/Reason/).fill("Suspected account takeover after SIM swap");
  await page.getByRole("button", { name: "Freeze wallet" }).click();
  await expect(page.getByRole("status")).toContainText("Wallet frozen");
  const blocked = await suspect.call("POST", "/v1/transfers", { to_phone: recipient.phone, amount: "5.00" });
  expect(blocked.status).toBe(422);
  await page.getByLabel(/Reason/).fill("Customer verified by call-back");
  await page.getByRole("button", { name: "Unfreeze wallet" }).click();
  await expect(page.getByRole("status")).toContainText("Wallet unfrozen");
  expect((await suspect.call("POST", "/v1/transfers", { to_phone: recipient.phone, amount: "5.00" })).status).toBe(201);
});

test("a KYC reviewer works the review queue; support agents cannot", async ({ page }) => {
  const applicant = await customer(used);
  const form = new FormData();
  form.append("document_type", "Selfie");
  form.append("file", new Blob([Buffer.from("89504e470d0a1a0a" + "00".repeat(64), "hex")], { type: "image/png" }), "selfie.png");
  const uploaded = await fetch(`${process.env.ORVESSAPAY_API_URL ?? "http://gateway:8080"}/v1/kyc/documents`, {
    method: "POST", headers: { Authorization: `Bearer ${applicant.token}` }, body: form,
  });
  expect(uploaded.status).toBe(201);
  const documentId = (await uploaded.json()).document_id as string;
  await signInAs(page, "support-agent", 9);
  expect((await page.request.get(`${BACK_OFFICE}/api/kyc/queue`)).status()).toBe(403);
  await signInAs(page, "kyc-reviewer");
  await page.getByRole("link", { name: "KYC review" }).click();
  const row = page.getByRole("row", { name: new RegExp(documentId) });
  await row.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByRole("row", { name: new RegExp(documentId) })).toHaveCount(0);
});
