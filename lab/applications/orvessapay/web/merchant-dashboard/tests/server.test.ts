import { afterEach, describe, expect, it } from "vitest";
import type { FastifyInstance } from "fastify";
import type { Authenticator, Identity } from "../../common/oidc.ts";
import { Upstream } from "../../common/upstream.ts";
import { createServer } from "../server/index.ts";

const ORIGIN = "http://merchant.test";

function fakeAuth(identity: Identity): Authenticator {
  return {
    async start(redirectUri) {
      return { url: `http://idp.test/authorize?redirect_uri=${encodeURIComponent(redirectUri)}&state=s1`, verifier: "v", state: "s1", nonce: "n" };
    },
    async finish(url, login) {
      if (url.searchParams.get("state") !== login.state) {
        throw new Error("state mismatch");
      }
      return { identity, idToken: "id-token" };
    },
    logoutUrl() {
      return "http://idp.test/logout";
    },
  };
}

const owner: Identity = { sub: "u1", username: "owner@m000001.example", name: "Owner", roles: [], claims: { merchant_id: "M000001" } };

function recordingUpstream() {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fetcher = (async (url: string | URL, init?: RequestInit) => {
    const path = String(url).replace("http://merchant-api", "");
    calls.push({ method: init?.method ?? "GET", path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return new Response(JSON.stringify({ ok: true, path }), { status: 200, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
  return { calls, upstream: new Upstream("merchant-api", "http://merchant-api", "token", fetcher) };
}

let app: FastifyInstance;

afterEach(async () => {
  await app?.close();
});

async function signedIn(identity = owner) {
  const { calls, upstream } = recordingUpstream();
  app = await createServer({ authenticator: fakeAuth(identity), merchants: upstream, publicOrigin: ORIGIN, sessionSecret: "x".repeat(40) });
  const start = await app.inject({ method: "GET", url: "/auth/login" });
  const cookie = String(start.headers["set-cookie"]).split(";")[0]!;
  const done = await app.inject({ method: "GET", url: "/auth/callback?code=c&state=s1", headers: { cookie } });
  const session = done.headers["set-cookie"] ? String(done.headers["set-cookie"]).split(";")[0]! : cookie;
  return { calls, cookie: session, done };
}

describe("merchant dashboard server", () => {
  it("requires sign-in for the API", async () => {
    const { upstream } = recordingUpstream();
    app = await createServer({ authenticator: fakeAuth(owner), merchants: upstream, publicOrigin: ORIGIN, sessionSecret: "x".repeat(40) });
    expect((await app.inject({ method: "GET", url: "/api/profile" })).statusCode).toBe(401);
    expect((await app.inject({ method: "GET", url: "/api/session" })).json()).toEqual({ authenticated: false });
  });

  it("signs in with OIDC, rotates the session and scopes calls to the merchant", async () => {
    const { calls, cookie, done } = await signedIn();
    expect(done.statusCode).toBe(302);
    expect(done.headers.location).toBe("/");
    const session = await app.inject({ method: "GET", url: "/api/session", headers: { cookie } });
    expect(session.json().user.username).toBe("owner@m000001.example");
    await app.inject({ method: "GET", url: "/api/profile", headers: { cookie } });
    expect(calls.at(-1)?.path).toBe("/internal/dashboard/merchants/M000001");
  });

  it("refuses accounts that are not linked to a merchant", async () => {
    const { done } = await signedIn({ ...owner, claims: {} });
    expect(done.statusCode).toBe(403);
  });

  it("rejects state-changing requests from other sites", async () => {
    const { calls, cookie } = await signedIn();
    const body = { bank: "Maybank", account: "000011112222", holder: "Kasih Jaya" };
    const crossSite = await app.inject({ method: "PUT", url: "/api/payout-account", headers: { cookie, origin: "http://evil.test" }, payload: body });
    expect(crossSite.statusCode).toBe(403);
    const sameSite = await app.inject({ method: "PUT", url: "/api/payout-account", headers: { cookie, origin: ORIGIN }, payload: body });
    expect(sameSite.statusCode).toBe(200);
    expect(calls.at(-1)).toEqual({ method: "PUT", path: "/internal/dashboard/merchants/M000001/payout-account", body: { ...body, actor: "owner@m000001.example" } });
  });

  it("validates input and drops fields the dashboard does not accept", async () => {
    const { calls, cookie } = await signedIn();
    const before = calls.length;
    const bad = await app.inject({ method: "POST", url: "/api/payouts", headers: { cookie, origin: ORIGIN }, payload: { amount: "1e5" } });
    expect(bad.statusCode).toBe(400);
    expect(calls.length).toBe(before);
    await app.inject({ method: "POST", url: "/api/payment-requests", headers: { cookie, origin: ORIGIN }, payload: { amount: "5.00", merchant_id: "M000002" } });
    expect(calls.at(-1)).toEqual({ method: "POST", path: "/internal/dashboard/merchants/M000001/payment-requests", body: { amount: "5.00" } });
  });

  it("sends a strict content security policy and secure cookie attributes", async () => {
    const { upstream } = recordingUpstream();
    app = await createServer({ authenticator: fakeAuth(owner), merchants: upstream, publicOrigin: ORIGIN, sessionSecret: "x".repeat(40) });
    const response = await app.inject({ method: "GET", url: "/auth/login" });
    expect(response.headers["content-security-policy"]).toContain("script-src 'self'");
    expect(response.headers["x-frame-options"]).toBe("DENY");
    expect(String(response.headers["set-cookie"])).toMatch(/HttpOnly/);
    expect(String(response.headers["set-cookie"])).toMatch(/SameSite=Lax/);
  });

  it("signs out and returns the identity provider's logout address", async () => {
    const { cookie } = await signedIn();
    const out = await app.inject({ method: "POST", url: "/auth/logout", headers: { cookie, origin: ORIGIN } });
    expect(out.json().logout_url).toBe("http://idp.test/logout");
    expect((await app.inject({ method: "GET", url: "/api/profile", headers: { cookie } })).statusCode).toBe(401);
  });
});
