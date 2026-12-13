import fastifyCookie from "@fastify/cookie";
import fastifySession from "@fastify/session";
import fastifyStatic from "@fastify/static";
import Fastify, { type FastifyInstance, type FastifyReply, type FastifyRequest } from "fastify";
import type { Authenticator, Identity } from "./oidc.ts";
import { UpstreamError } from "./upstream.ts";

declare module "fastify" {
  interface Session {
    user?: Identity;
    login?: { verifier: string; state: string; nonce: string };
    idToken?: string;
  }
}

export interface BaseOptions {
  service: string;
  publicOrigin: string;
  sessionSecret: string;
  authenticator: Authenticator;
  store?: fastifySession.SessionStore;
  contentSecurityPolicy?: string;
  staticDir?: string;
  admit(identity: Identity): string | null;
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function logger(service: string) {
  return {
    messageKey: "message",
    base: { service },
    timestamp: () => `,"timestamp":"${new Date().toISOString()}"`,
    formatters: { level: (label: string) => ({ level: label }) },
  };
}

export function user(request: FastifyRequest): Identity {
  const identity = request.session.user;
  if (!identity) {
    throw new Error("route requires a signed-in user");
  }
  return identity;
}

export async function buildBase(options: BaseOptions): Promise<FastifyInstance> {
  const app = Fastify({ logger: logger(options.service), trustProxy: true, bodyLimit: 64 * 1024 });
  const secure = new URL(options.publicOrigin).protocol === "https:";

  await app.register(fastifyCookie);
  await app.register(fastifySession, {
    secret: options.sessionSecret,
    cookieName: "orvessa_session",
    store: options.store,
    saveUninitialized: false,
    rolling: true,
    cookie: { httpOnly: true, sameSite: "lax", secure, path: "/", maxAge: 8 * 3600 * 1000 },
  });

  app.addHook("onSend", async (request, reply, payload) => {
    reply.header("X-Content-Type-Options", "nosniff");
    reply.header("Referrer-Policy", "same-origin");
    reply.header("X-Frame-Options", "DENY");
    reply.header("Cache-Control", request.url.startsWith("/assets/") ? "public, max-age=31536000, immutable" : "no-store");
    if (secure) {
      reply.header("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
    }
    if (options.contentSecurityPolicy) {
      reply.header("Content-Security-Policy", options.contentSecurityPolicy);
    }
    return payload;
  });

  app.addHook("onRequest", async (request, reply) => {
    if (UNSAFE.has(request.method) && request.url.startsWith("/api/")) {
      const origin = request.headers.origin;
      const site = request.headers["sec-fetch-site"];
      if (origin !== options.publicOrigin && site !== "same-origin") {
        return reply.code(403).send({ error: "cross-site request refused" });
      }
    }
    if (request.url.startsWith("/api/") && request.url !== "/api/session" && !request.session.user) {
      return reply.code(401).send({ error: "sign in required" });
    }
  });

  app.setErrorHandler((caught, request, reply) => {
    const error = caught as Error & { validation?: unknown; statusCode?: number };
    if (error instanceof UpstreamError) {
      request.log.error({ error: error.message }, "upstream failure");
      return reply.code(503).send({ error: "service temporarily unavailable" });
    }
    if (error.validation) {
      return reply.code(400).send({ error: error.message });
    }
    if (error.statusCode && error.statusCode < 500) {
      return reply.code(error.statusCode).send({ error: error.message });
    }
    request.log.error({ error: error.message }, "request failed");
    return reply.code(500).send({ error: "something went wrong" });
  });

  app.get("/healthz", async () => ({ status: "ok" }));

  app.get("/auth/login", async (request, reply) => {
    const login = await options.authenticator.start(`${options.publicOrigin}/auth/callback`);
    request.session.login = { verifier: login.verifier, state: login.state, nonce: login.nonce };
    return reply.redirect(login.url);
  });

  app.get("/auth/callback", async (request, reply) => {
    const pending = request.session.login;
    if (!pending) {
      return reply.redirect("/auth/login");
    }
    let result;
    try {
      result = await options.authenticator.finish(new URL(request.url, options.publicOrigin), pending);
    } catch (error) {
      request.log.warn({ error: (error as Error).message }, "sign-in failed");
      return reply.code(400).send({ error: "sign-in failed" });
    }
    const refusal = options.admit(result.identity);
    if (refusal) {
      request.log.warn({ event: "sign_in_refused", username: result.identity.username, reason: refusal }, "sign-in refused");
      return reply.code(403).send({ error: refusal });
    }
    await request.session.regenerate();
    request.session.user = result.identity;
    request.session.idToken = result.idToken;
    request.log.info({ event: "sign_in", username: result.identity.username, roles: result.identity.roles, ip: request.ip }, "signed in");
    return reply.redirect("/");
  });

  app.post("/auth/logout", async (request, reply) => {
    const logoutUrl = options.authenticator.logoutUrl(request.session.idToken, `${options.publicOrigin}/`);
    const username = request.session.user?.username;
    await request.session.destroy();
    request.log.info({ event: "sign_out", username }, "signed out");
    return reply.send({ logout_url: logoutUrl });
  });

  app.get("/api/session", async (request) => {
    const identity = request.session.user;
    if (!identity) {
      return { authenticated: false };
    }
    return { authenticated: true, user: { username: identity.username, name: identity.name, roles: identity.roles } };
  });

  if (options.staticDir) {
    await app.register(fastifyStatic, { root: options.staticDir, index: false, wildcard: false });
    app.get("/assets/*", (request: FastifyRequest<{ Params: { "*": string } }>, reply: FastifyReply) => reply.sendFile(`assets/${request.params["*"]}`));
    app.setNotFoundHandler((request, reply) => {
      if (request.method === "GET" && !request.url.startsWith("/api/") && !request.url.startsWith("/auth/")) {
        return reply.sendFile("index.html");
      }
      return reply.code(404).send({ error: "not found" });
    });
  }

  return app;
}
