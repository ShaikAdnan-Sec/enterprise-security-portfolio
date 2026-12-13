import { afterEach, describe, expect, it } from "vitest";
import type { FastifyInstance } from "fastify";
import type { Authenticator, Identity } from "../../common/oidc.ts";
import { Upstream } from "../../common/upstream.ts";
import { createServer } from "../server/index.ts";

const ORIGIN = "http://backoffice.test";

function fakeAuth(identity: Identity): Authenticator {
  return {
    async start() {
      return { url: "http://idp.test/authorize?state=s1", verifier: "v", state: "s1", nonce: "n" };
    },
    async finish() {
      return { identity, idToken: "id" };
    },
    logoutUrl() {
      return "http://idp.test/logout";
    },
  };
}

const staff = (username: string, roles: string[]): Identity => ({ sub: username, username, name: username, roles, claims: {} });

function fakeServices() {
  const calls: { service: string; method: string; path: string; body: unknown }[] = [];
  const make = (service: string, respond: (path: string) => unknown) => new Upstream(service, `http://${service}`, "t", (async (url: string | URL, init?: RequestInit) => {
    const path = String(url).replace(`http://${service}`, "");
    calls.push({ service, method: init?.method ?? "GET", path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const body = respond(path);
    if (body instanceof Uint8Array) {
      return new Response(new Blob([new Uint8Array(body)]), { status: 200, headers: { "content-type": "application/pdf" } });
    }
    return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  }) as typeof fetch);
  const upstreams = {
    wallet: make("wallet-api", (path) => path.startsWith("/internal/customers?")
      ? { customers: [{ customer_id: "C0000007", full_name: "Lim, \"Ah\" Seng", phone: "+60011112222", email: "lim@example.com", country: "MY", kyc_level: "Full", wallet_id: "W0000007", status: "Active" }] }
      : path.startsWith("/internal/tickets") ? { tickets: [] } : { customer_id: "C0000007", wallet_id: "W0000007", full_name: "Lim Ah Seng" }),
    ledger: make("ledger", (path) => path.endsWith("/transactions?limit=20") ? { transactions: [] } : { wallet_id: "W0000007", balance: "12.00", status: "ACTIVE" }),
    kyc: make("kyc", (path) => path.endsWith("/content") ? new TextEncoder().encode("%PDF-1.7") : { documents: [] }),
    identity: make("identity", () => ({ devices: [] })),
  };
  return { calls, upstreams };
}

let app: FastifyInstance;
afterEach(async () => {
  await app?.close();
});

async function as(identity: Identity) {
  const { calls, upstreams } = fakeServices();
  app = await createServer({ authenticator: fakeAuth(identity), upstreams, publicOrigin: ORIGIN, sessionSecret: "y".repeat(40) });
  const start = await app.inject({ method: "GET", url: "/auth/login" });
  const cookie = String(start.headers["set-cookie"]).split(";")[0]!;
  const done = await app.inject({ method: "GET", url: "/auth/callback?code=c&state=s1", headers: { cookie } });
  const session = done.headers["set-cookie"] ? String(done.headers["set-cookie"]).split(";")[0]! : cookie;
  return { calls, cookie: session, done };
}

describe("back-office server", () => {
  it("admits only staff with a back-office role", async () => {
    expect((await as(staff("someone@orvessa.example", ["offline_access"]))).done.statusCode).toBe(403);
    expect((await as(staff("agent@orvessa.example", ["support-agent"]))).done.statusCode).toBe(302);
  });

  it("builds a customer view from every service", async () => {
    const { calls, cookie } = await as(staff("agent@orvessa.example", ["support-agent"]));
    const view = await app.inject({ method: "GET", url: "/api/customers/C0000007", headers: { cookie } });
    expect(view.statusCode).toBe(200);
    expect(new Set(calls.map((c) => c.service))).toEqual(new Set(["wallet-api", "ledger", "kyc", "identity"]));
    expect(view.json().wallet.balance).toBe("12.00");
  });

  it("keeps freezing wallets and KYC decisions to their roles", async () => {
    const { calls, cookie } = await as(staff("agent@orvessa.example", ["support-agent"]));
    const freeze = await app.inject({ method: "POST", url: "/api/customers/C0000007/wallet-status", headers: { cookie, origin: ORIGIN }, payload: { status: "FROZEN", reason: "suspected takeover" } });
    expect(freeze.statusCode).toBe(403);
    expect((await app.inject({ method: "GET", url: "/api/kyc/queue", headers: { cookie } })).statusCode).toBe(403);
    expect(calls.filter((c) => c.service === "ledger" && c.method === "PUT")).toHaveLength(0);
  });

  it("records the analyst as the actor when a wallet is frozen", async () => {
    const { calls, cookie } = await as(staff("fraud.lead@orvessa.example", ["fraud-analyst"]));
    const freeze = await app.inject({ method: "POST", url: "/api/customers/C0000007/wallet-status", headers: { cookie, origin: ORIGIN }, payload: { status: "FROZEN", reason: "suspected takeover" } });
    expect(freeze.statusCode).toBe(200);
    expect(calls.at(-1)).toEqual({ service: "ledger", method: "PUT", path: "/v1/wallets/W0000007/status", body: { status: "FROZEN", reason: "suspected takeover", actor: "fraud.lead@orvessa.example" } });
  });

  it("signs ticket replies with the agent's own name", async () => {
    const { calls, cookie } = await as(staff("agent@orvessa.example", ["support-agent"]));
    await app.inject({ method: "POST", url: "/api/tickets/ST00000001/replies", headers: { cookie, origin: ORIGIN }, payload: { body: "Sorted", author: "someone.else" } });
    expect(calls.at(-1)?.body).toEqual({ body: "Sorted", close: false, author: "agent@orvessa.example" });
  });

  it("SC-89: any support agent can open KYC documents and export customer lists", async () => {
    const { cookie } = await as(staff("agent@orvessa.example", ["support-agent"]));
    const document = await app.inject({ method: "GET", url: "/api/customers/C0000007/documents/D0000007", headers: { cookie } });
    expect(document.statusCode).toBe(200);
    expect(document.body.startsWith("%PDF")).toBe(true);
    const exported = await app.inject({ method: "GET", url: "/api/customers/export?q=%25%25", headers: { cookie } });
    expect(exported.headers["content-type"]).toContain("text/csv");
    expect(exported.body.split("\n")[1]).toBe('C0000007,"Lim, ""Ah"" Seng",+60011112222,lim@example.com,MY,Full,W0000007,Active');
  });

  it("SC-87: the back office sends no content security policy", async () => {
    const { cookie } = await as(staff("agent@orvessa.example", ["support-agent"]));
    const response = await app.inject({ method: "GET", url: "/api/session", headers: { cookie } });
    expect(response.headers["content-security-policy"]).toBeUndefined();
    expect(response.headers["x-frame-options"]).toBe("DENY");
  });
});
