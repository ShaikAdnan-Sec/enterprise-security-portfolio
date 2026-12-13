import { fileURLToPath } from "node:url";
import { buildBase } from "../../common/app.ts";
import { oidcAuthenticator, type Authenticator, type Identity } from "../../common/oidc.ts";
import { PostgresSessionStore } from "../../common/sessions.ts";
import { Upstream } from "../../common/upstream.ts";
import { registerRoutes, STAFF_ROLES, type Upstreams } from "./routes.ts";

export function admit(identity: Identity): string | null {
  return identity.roles.some((role) => STAFF_ROLES.includes(role)) ? null : "your account has no back-office role";
}

export async function createServer(options: {
  authenticator: Authenticator;
  upstreams: Upstreams;
  publicOrigin: string;
  sessionSecret: string;
  store?: PostgresSessionStore;
  staticDir?: string;
}) {
  const app = await buildBase({
    service: "back-office",
    publicOrigin: options.publicOrigin,
    sessionSecret: options.sessionSecret,
    authenticator: options.authenticator,
    store: options.store,
    staticDir: options.staticDir,
    admit,
  });
  registerRoutes(app, options.upstreams);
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
    upstreams: {
      wallet: new Upstream("wallet-api", required("WALLET_API_URL"), required("WALLET_API_TOKEN")),
      ledger: new Upstream("ledger", required("LEDGER_URL"), required("LEDGER_TOKEN")),
      kyc: new Upstream("kyc", required("KYC_URL"), required("KYC_TOKEN")),
      identity: new Upstream("identity", required("IDENTITY_URL"), required("IDENTITY_TOKEN")),
    },
    publicOrigin: required("PUBLIC_ORIGIN"),
    sessionSecret: required("SESSION_SECRET"),
    store,
    staticDir: fileURLToPath(new URL("../dist", import.meta.url)),
  });
  await app.listen({ host: "0.0.0.0", port: Number(process.env.PORT ?? 3000) });
}
