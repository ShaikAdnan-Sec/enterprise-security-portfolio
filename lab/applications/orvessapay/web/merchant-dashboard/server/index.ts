import { fileURLToPath } from "node:url";
import { buildBase } from "../../common/app.ts";
import { oidcAuthenticator, type Authenticator, type Identity } from "../../common/oidc.ts";
import { PostgresSessionStore } from "../../common/sessions.ts";
import { Upstream } from "../../common/upstream.ts";
import { registerRoutes } from "./routes.ts";

export const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data:",
  "connect-src 'self'",
  "frame-ancestors 'none'",
  "base-uri 'none'",
  "form-action 'self'",
].join("; ");

export function admit(identity: Identity): string | null {
  return typeof identity.claims.merchant_id === "string" && /^M[0-9]{6}$/.test(identity.claims.merchant_id)
    ? null
    : "this account is not linked to a merchant";
}

export async function createServer(options: {
  authenticator: Authenticator;
  merchants: Upstream;
  publicOrigin: string;
  sessionSecret: string;
  store?: PostgresSessionStore;
  staticDir?: string;
}) {
  const app = await buildBase({
    service: "merchant-dashboard",
    publicOrigin: options.publicOrigin,
    sessionSecret: options.sessionSecret,
    authenticator: options.authenticator,
    store: options.store,
    contentSecurityPolicy: CONTENT_SECURITY_POLICY,
    staticDir: options.staticDir,
    admit,
  });
  registerRoutes(app, options.merchants);
  return app;
}

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} must be set`);
  }
  return value;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const store = new PostgresSessionStore(required("DATABASE_URL"));
  await store.migrate();
  const app = await createServer({
    authenticator: await oidcAuthenticator(required("OIDC_ISSUER"), required("OIDC_CLIENT_ID"), required("OIDC_CLIENT_SECRET")),
    merchants: new Upstream("merchant-api", required("MERCHANT_API_URL"), required("MERCHANT_API_TOKEN")),
    publicOrigin: required("PUBLIC_ORIGIN"),
    sessionSecret: required("SESSION_SECRET"),
    store,
    staticDir: fileURLToPath(new URL("../dist", import.meta.url)),
  });
  await app.listen({ host: "0.0.0.0", port: Number(process.env.PORT ?? 3000) });
}
