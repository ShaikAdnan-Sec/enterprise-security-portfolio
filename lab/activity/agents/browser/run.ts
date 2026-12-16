import { appendFileSync, writeFileSync } from "node:fs";
import { chromium } from "playwright";
import { backOffice } from "./back-office.ts";
import { loanSystem } from "./loan-system.ts";
import { readPlan, type Application } from "./plan.ts";

const LAB_HOSTS = new Set(["lms.sendera.local", "gateway"]);
const PACE = Number(process.env.PACE_MS ?? "300");

const name = process.env.APPLICATION ?? "";
const url = (process.env.APPLICATION_URL ?? "").replace(/\/$/, "");
const secrets = process.env.SECRETS_DIR ?? "/secrets";
const results = process.env.RESULTS ?? "/out/performed.jsonl";
const applications: Record<string, (url: string, secrets: string) => Application> = {
  "loan-system": loanSystem,
  "back-office": backOffice,
};

const create = applications[name];
if (!create) throw new Error(`APPLICATION must be one of ${Object.keys(applications).join(", ")}`);
if (!LAB_HOSTS.has(new URL(url).hostname)) throw new Error(`${url} is not a lab host`);

const application = create(url, secrets);
const sessions = readPlan(process.env.PLAN ?? "/plan/plan.jsonl");
const browser = await chromium.launch();
writeFileSync(results, "");
let failed = 0;

for (const session of sessions) {
  if (session.application !== name) throw new Error(`${session.id} belongs to ${session.application}`);
  const record = (action: string, outcome: string) =>
    appendFileSync(results, JSON.stringify({ session: session.id, action, outcome, at: new Date().toISOString() }) + "\n");
  const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1360, height: 860 } });
  const page = await context.newPage();
  page.setDefaultTimeout(30_000);
  let step = "sign_in";
  try {
    await application.signIn(page, session);
    record(step, "done");
    for (const action of session.actions) {
      step = action.action;
      await page.waitForTimeout(PACE);
      record(step, await application.perform(page, action));
    }
    step = "sign_out";
    await application.signOut(page);
    record(step, "done");
    console.log(`${session.id} ${session.role}: ${session.actions.length} actions`);
  } catch (error) {
    failed += 1;
    record(step, "failed");
    console.error(`${session.id} failed at ${step}: ${(error as Error).message}`);
  } finally {
    await context.close();
  }
}

await browser.close();
console.log(`${sessions.length - failed} of ${sessions.length} sessions completed`);
process.exitCode = failed ? 1 : 0;
