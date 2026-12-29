import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page, type Request } from "@playwright/test";

export const MERCHANT_WEB = process.env.MERCHANT_WEB_URL ?? "http://gateway:8082";
export const BACK_OFFICE = process.env.BACK_OFFICE_URL ?? "http://gateway:8083";
export const API = process.env.ORVESSAPAY_API_URL ?? "http://gateway:8080";
export const TELCO = process.env.TELCO_URL ?? "http://telco-sim:8000";
const SECRETS = process.env.SECRETS_DIR ?? "/secrets";

export function readCsv(name: string): Record<string, string>[] {
  const [header, ...lines] = readFileSync(join(SECRETS, name), "utf8").trim().split(/\r?\n/);
  const columns = parseLine(header!);
  return lines.map((line) => Object.fromEntries(parseLine(line).map((value, i) => [columns[i]!, value])));
}

function parseLine(line: string): string[] {
  const cells: string[] = [];
  let current = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const char = line[i]!;
    if (quoted && char === '"' && line[i + 1] === '"') {
      current += '"';
      i++;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      cells.push(current);
      current = "";
    } else {
      current += char;
    }
  }
  cells.push(current);
  return cells;
}

export function totp(secret: string, at = Date.now()): string {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 1000 / 30)));
  const mac = createHmac("sha1", Buffer.from(secret, "utf8")).update(counter).digest();
  const offset = mac[mac.length - 1]! & 15;
  return String((mac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

export async function visit(page: Page, url: string) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await page.goto(url);
    } catch (error) {
      if (attempt === 3 || !String(error).includes("net::ERR_NETWORK_CHANGED")) throw error;
    }
  }
}

export async function signIn(page: Page, origin: string, username: string, password: string, secret: string) {
  await visit(page, origin);
  const failed: { url: string; error: string }[] = [];
  const record = (request: Request) => {
    if (request.isNavigationRequest()) failed.push({ url: request.url(), error: request.failure()?.errorText ?? "" });
  };
  page.on("requestfailed", record);
  const form = page.locator("#username");
  try {
    await page.getByRole("link", { name: /sign in/i }).click();
    const deadline = Date.now() + 30_000;
    let retried = 0;
    while (!(await form.isVisible())) {
      const last = failed.at(-1);
      if (page.url().startsWith("chrome-error://") && last?.error === "net::ERR_NETWORK_CHANGED" && retried < 2) {
        retried++;
        await visit(page, last.url);
        continue;
      }
      if (Date.now() > deadline) {
        const shown = (await page.locator("body").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 300);
        const failures = failed.map((f) => `${f.url.split("?")[0]} ${f.error}`).join(", ") || "none";
        throw new Error(`no sign-in form at ${page.url()} after 30 s; failed navigations: ${failures}; the page shows: ${shown}`);
      }
      await page.waitForTimeout(250);
    }
  } finally {
    page.off("requestfailed", record);
  }
  await form.fill(username);
  await page.locator("#password").fill(password);
  await page.locator("#kc-login").click();
  const remaining = 30 - (Math.floor(Date.now() / 1000) % 30);
  if (remaining < 4) {
    await page.waitForTimeout((remaining + 1) * 1000);
  }
  await page.locator("#otp").fill(totp(secret));
  await page.locator("#kc-login").click();
  await page.waitForURL(`${origin}/**`);
}

async function json(path: string, init: RequestInit = {}) {
  const response = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init.headers ?? {}) } });
  const text = await response.text();
  return { status: response.status, body: text ? JSON.parse(text) : {} };
}

async function smsCode(phone: string, seen: number): Promise<string> {
  const sim = `sim-${phone.replace("+", "")}`;
  for (let attempt = 0; attempt < 60; attempt++) {
    const inbox = await json(`${TELCO}/v1/sims/${sim}/messages`);
    for (const message of inbox.body.messages.slice(seen)) {
      const match = /\b(\d{6})\b/.exec(message.body);
      if (match) {
        return match[1]!;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  throw new Error(`no code reached ${phone}`);
}

export interface Customer {
  customerId: string;
  phone: string;
  token: string;
  call: (method: string, path: string, body?: unknown) => Promise<{ status: number; body: any }>;
}

export async function customer(skip = new Set<string>()): Promise<Customer> {
  const started = Date.now();
  for (const row of readCsv("customer-credentials.csv")) {
    if (skip.has(row.customer_id!) || !row.username!.startsWith("+600")) {
      continue;
    }
    const sim = `sim-${row.username!.replace("+", "")}`;
    const seen = (await json(`${TELCO}/v1/sims/${sim}/messages`)).body.messages.length;
    const login = await json(`${API}/v1/auth/login`, { method: "POST", body: JSON.stringify({ username: row.username, password: row.password }) });
    expect(login.status).toBe(200);
    const code = await smsCode(row.username!, seen);
    const verified = await json(`${API}/v1/auth/login/verify`, { method: "POST", body: JSON.stringify({ challenge_id: login.body.challenge_id, code }) });
    const token = verified.body.access_token as string;
    const call = (method: string, path: string, body?: unknown) =>
      json(`${API}${path}`, { method, headers: { Authorization: `Bearer ${token}`, "X-Device-Id": `e2e-web-${row.customer_id}` }, body: body === undefined ? undefined : JSON.stringify(body) });
    const me = await call("GET", "/v1/me");
    if (me.body.kyc_level === "Full" && me.body.currency === "MYR" && me.body.status === "Active") {
      skip.add(row.customer_id!);
      console.log(`chose customer ${row.customer_id} in ${Math.round((Date.now() - started) / 1000)} s`);
      return { customerId: row.customer_id!, phone: row.username!, token, call };
    }
    skip.add(row.customer_id!);
  }
  throw new Error("no suitable customer left");
}

export function staff(role: string, index = 0): Record<string, string> {
  const rows = readCsv("staff-credentials.csv").filter((r) => r.role === role);
  const row = rows[index];
  if (!row) {
    throw new Error(`no staff member with role ${role}`);
  }
  return row;
}
