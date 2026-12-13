import * as client from "openid-client";

export interface Identity {
  sub: string;
  username: string;
  name: string;
  email?: string;
  roles: string[];
  claims: Record<string, unknown>;
}

export interface LoginStart {
  url: string;
  verifier: string;
  state: string;
  nonce: string;
}

export interface Authenticator {
  start(redirectUri: string): Promise<LoginStart>;
  finish(callbackUrl: URL, login: Omit<LoginStart, "url">): Promise<{ identity: Identity; idToken?: string }>;
  logoutUrl(idToken: string | undefined, postLogoutRedirect: string): string;
}

function decodePayload(jwt: string): Record<string, unknown> {
  const part = jwt.split(".")[1];
  if (!part) {
    return {};
  }
  return JSON.parse(Buffer.from(part, "base64url").toString("utf8"));
}

export async function oidcAuthenticator(issuer: string, clientId: string, clientSecret: string): Promise<Authenticator> {
  const insecure = new URL(issuer).protocol === "http:";
  let config: client.Configuration | undefined;
  for (let attempt = 1; config === undefined; attempt++) {
    try {
      config = await client.discovery(new URL(issuer), clientId, clientSecret, undefined,
        insecure ? { execute: [client.allowInsecureRequests] } : undefined);
    } catch (error) {
      if (attempt >= 60) {
        throw error;
      }
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  }
  const ready: client.Configuration = config;
  return {
    async start(redirectUri) {
      const verifier = client.randomPKCECodeVerifier();
      const state = client.randomState();
      const nonce = client.randomNonce();
      const url = client.buildAuthorizationUrl(ready, {
        redirect_uri: redirectUri,
        scope: "openid profile email",
        code_challenge: await client.calculatePKCECodeChallenge(verifier),
        code_challenge_method: "S256",
        state,
        nonce,
      });
      return { url: url.href, verifier, state, nonce };
    },
    async finish(callbackUrl, login) {
      const tokens = await client.authorizationCodeGrant(ready, callbackUrl, {
        pkceCodeVerifier: login.verifier,
        expectedState: login.state,
        expectedNonce: login.nonce,
      });
      const idClaims: Record<string, unknown> = tokens.claims() ?? {};
      const access = decodePayload(tokens.access_token);
      const realmAccess = access.realm_access as { roles?: string[] } | undefined;
      const identity: Identity = {
        sub: String(idClaims.sub),
        username: String(idClaims.preferred_username ?? idClaims.sub),
        name: String(idClaims.name ?? idClaims.preferred_username ?? ""),
        email: typeof idClaims.email === "string" ? idClaims.email : undefined,
        roles: realmAccess?.roles ?? [],
        claims: { ...access, ...idClaims },
      };
      return { identity, idToken: tokens.id_token };
    },
    logoutUrl(idToken, postLogoutRedirect) {
      const params: Record<string, string> = { post_logout_redirect_uri: postLogoutRedirect };
      if (idToken) {
        params.id_token_hint = idToken;
      }
      return client.buildEndSessionUrl(ready, params).href;
    },
  };
}
