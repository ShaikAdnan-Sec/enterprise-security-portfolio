import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import { user } from "../../common/app.ts";
import type { Upstream } from "../../common/upstream.ts";

export const STAFF_ROLES = ["support-agent", "support-lead", "kyc-reviewer", "fraud-analyst"];
const SUPPORT = ["support-agent", "support-lead"];

export interface Upstreams {
  wallet: Upstream;
  ledger: Upstream;
  kyc: Upstream;
  identity: Upstream;
}

function allowed(request: FastifyRequest, reply: FastifyReply, roles: string[]): boolean {
  if (user(request).roles.some((role) => roles.includes(role))) {
    return true;
  }
  request.log.warn({ event: "staff_action_denied", actor: user(request).username, roles: user(request).roles, url: request.url }, "denied");
  reply.code(403).send({ error: "your role does not allow this" });
  return false;
}

function audit(request: FastifyRequest, action: string, detail: Record<string, unknown>) {
  const actor = user(request);
  request.log.info({ event: "staff_action", action, actor: actor.username, roles: actor.roles, ip: request.ip, ...detail }, action);
}

function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function registerRoutes(app: FastifyInstance, up: Upstreams) {
  app.get<{ Querystring: { q: string } }>("/api/customers", {
    schema: { querystring: { type: "object", required: ["q"], properties: { q: { type: "string", minLength: 2, maxLength: 80 } } } },
  }, async (request, reply) => {
    if (!allowed(request, reply, STAFF_ROLES)) {
      return;
    }
    const result = await up.wallet.get(`/internal/customers?q=${encodeURIComponent(request.query.q)}&limit=25`);
    audit(request, "customer_search", { query: request.query.q, results: result.body.customers?.length ?? 0 });
    return reply.code(result.status).send(result.body);
  });

  app.get<{ Querystring: { q: string } }>("/api/customers/export", {
    schema: { querystring: { type: "object", required: ["q"], properties: { q: { type: "string", minLength: 2, maxLength: 80 } } } },
  }, async (request, reply) => {
    if (!allowed(request, reply, STAFF_ROLES)) {
      return;
    }
    const result = await up.wallet.get(`/internal/customers?q=${encodeURIComponent(request.query.q)}&limit=500`);
    const customers: Record<string, unknown>[] = result.body.customers ?? [];
    const fields = ["customer_id", "full_name", "phone", "email", "country", "kyc_level", "wallet_id", "status"];
    const lines = [fields.join(","), ...customers.map((c) => fields.map((f) => csvCell(c[f])).join(","))];
    audit(request, "customers_exported", { query: request.query.q, results: customers.length });
    return reply.header("Content-Type", "text/csv; charset=utf-8")
      .header("Content-Disposition", 'attachment; filename="customers.csv"')
      .send(lines.join("\n") + "\n");
  });

  app.get<{ Params: { id: string } }>("/api/customers/:id", async (request, reply) => {
    if (!allowed(request, reply, STAFF_ROLES)) {
      return;
    }
    const id = encodeURIComponent(request.params.id);
    const profile = await up.wallet.get(`/internal/customers/${id}`);
    if (profile.status !== 200) {
      return reply.code(profile.status).send(profile.body);
    }
    const wallet = encodeURIComponent(profile.body.wallet_id);
    const [balance, history, devices, documents, tickets] = await Promise.all([
      up.ledger.get(`/v1/wallets/${wallet}`),
      up.ledger.get(`/v1/wallets/${wallet}/transactions?limit=20`),
      up.identity.get(`/internal/customers/${id}/devices`),
      up.kyc.get(`/internal/customers/${id}/documents`),
      up.wallet.get(`/internal/tickets?status=ALL&customer_id=${id}&limit=20`),
    ]);
    audit(request, "customer_viewed", { customer_id: request.params.id });
    return {
      profile: profile.body,
      wallet: balance.body,
      transactions: history.body.transactions ?? [],
      devices: devices.body.devices ?? [],
      documents: documents.body.documents ?? [],
      tickets: tickets.body.tickets ?? [],
    };
  });

  app.get<{ Params: { id: string; document: string } }>("/api/customers/:id/documents/:document", async (request, reply) => {
    if (!allowed(request, reply, STAFF_ROLES)) {
      return;
    }
    const response = await up.kyc.raw(`/internal/documents/${encodeURIComponent(request.params.document)}/content`);
    if (response.status !== 200) {
      return reply.code(response.status === 404 ? 404 : 502).send({ error: "document unavailable" });
    }
    audit(request, "kyc_document_opened", { customer_id: request.params.id, document_id: request.params.document });
    return reply.header("Content-Type", response.headers.get("content-type") ?? "application/octet-stream")
      .header("Content-Disposition", "inline")
      .send(Buffer.from(await response.arrayBuffer()));
  });

  app.post<{ Params: { id: string }; Body: { status: "ACTIVE" | "FROZEN"; reason: string } }>("/api/customers/:id/wallet-status", {
    schema: {
      body: {
        type: "object", required: ["status", "reason"], additionalProperties: false,
        properties: { status: { type: "string", enum: ["ACTIVE", "FROZEN"] }, reason: { type: "string", minLength: 5, maxLength: 280 } },
      },
    },
  }, async (request, reply) => {
    if (!allowed(request, reply, ["fraud-analyst"])) {
      return;
    }
    const profile = await up.wallet.get(`/internal/customers/${encodeURIComponent(request.params.id)}`);
    if (profile.status !== 200) {
      return reply.code(profile.status).send(profile.body);
    }
    const result = await up.ledger.put(`/v1/wallets/${encodeURIComponent(profile.body.wallet_id)}/status`, { ...request.body, actor: user(request).username });
    audit(request, "wallet_status_changed", { customer_id: request.params.id, status: request.body.status, reason: request.body.reason });
    return reply.code(result.status).send(result.body);
  });

  app.get<{ Querystring: { status?: string } }>("/api/tickets", {
    schema: { querystring: { type: "object", properties: { status: { type: "string", enum: ["OPEN", "ANSWERED", "CLOSED", "ALL"] } } } },
  }, async (request, reply) => {
    if (!allowed(request, reply, SUPPORT)) {
      return;
    }
    const result = await up.wallet.get(`/internal/tickets?status=${request.query.status ?? "OPEN"}&limit=100`);
    return reply.code(result.status).send(result.body);
  });

  app.get<{ Params: { id: string } }>("/api/tickets/:id", async (request, reply) => {
    if (!allowed(request, reply, SUPPORT)) {
      return;
    }
    const result = await up.wallet.get(`/internal/tickets/${encodeURIComponent(request.params.id)}`);
    if (result.status === 200) {
      audit(request, "ticket_viewed", { ticket_id: request.params.id, customer_id: result.body.customer_id });
    }
    return reply.code(result.status).send(result.body);
  });

  app.post<{ Params: { id: string }; Body: { body: string; close?: boolean } }>("/api/tickets/:id/replies", {
    schema: {
      body: { type: "object", required: ["body"], additionalProperties: false, properties: { body: { type: "string", minLength: 1, maxLength: 4000 }, close: { type: "boolean" } } },
    },
  }, async (request, reply) => {
    if (!allowed(request, reply, SUPPORT)) {
      return;
    }
    const result = await up.wallet.post(`/internal/tickets/${encodeURIComponent(request.params.id)}/replies`,
      { body: request.body.body, close: request.body.close ?? false, author: user(request).username });
    audit(request, "ticket_replied", { ticket_id: request.params.id, closed: request.body.close ?? false });
    return reply.code(result.status).send(result.body);
  });

  app.get("/api/kyc/queue", async (request, reply) => {
    if (!allowed(request, reply, ["kyc-reviewer"])) {
      return;
    }
    const result = await up.kyc.get("/internal/documents?status=PENDING&limit=50");
    return reply.code(result.status).send(result.body);
  });

  app.post<{ Params: { document: string }; Body: { decision: "VERIFIED" | "REJECTED" } }>("/api/kyc/:document/review", {
    schema: { body: { type: "object", required: ["decision"], additionalProperties: false, properties: { decision: { type: "string", enum: ["VERIFIED", "REJECTED"] } } } },
  }, async (request, reply) => {
    if (!allowed(request, reply, ["kyc-reviewer"])) {
      return;
    }
    const result = await up.kyc.post(`/internal/documents/${encodeURIComponent(request.params.document)}/review`,
      { decision: request.body.decision, reviewer: user(request).username });
    audit(request, "kyc_reviewed", { document_id: request.params.document, decision: request.body.decision });
    return reply.code(result.status).send(result.body);
  });
}
