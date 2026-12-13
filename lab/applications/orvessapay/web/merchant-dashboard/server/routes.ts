import type { FastifyInstance, FastifyRequest } from "fastify";
import { user } from "../../common/app.ts";
import type { Upstream } from "../../common/upstream.ts";

const AMOUNT = "^[0-9]{1,9}(\\.[0-9]{1,2})?$";

function merchantOf(request: FastifyRequest): string {
  return String(user(request).claims.merchant_id);
}

export function registerRoutes(app: FastifyInstance, merchants: Upstream) {
  const base = (request: FastifyRequest) => `/internal/dashboard/merchants/${encodeURIComponent(merchantOf(request))}`;

  app.get("/api/profile", async (request, reply) => {
    const result = await merchants.get(base(request));
    return reply.code(result.status).send(result.body);
  });

  app.get<{ Querystring: { status?: string } }>("/api/payment-requests", {
    schema: { querystring: { type: "object", properties: { status: { type: "string", enum: ["PENDING", "PAID", "PARTIALLY_REFUNDED", "REFUNDED", "EXPIRED"] } } } },
  }, async (request, reply) => {
    const query = request.query.status ? `?status=${request.query.status}&limit=50` : "?limit=50";
    const result = await merchants.get(`${base(request)}/payment-requests${query}`);
    return reply.code(result.status).send(result.body);
  });

  app.post<{ Body: { amount: string; reference?: string; expires_in_seconds?: number } }>("/api/payment-requests", {
    schema: {
      body: {
        type: "object", required: ["amount"], additionalProperties: false,
        properties: { amount: { type: "string", pattern: AMOUNT }, reference: { type: "string", maxLength: 64 }, expires_in_seconds: { type: "integer", minimum: 60, maximum: 86400 } },
      },
    },
  }, async (request, reply) => {
    const result = await merchants.post(`${base(request)}/payment-requests`, request.body);
    request.log.info({ event: "payment_request_created", merchant_id: merchantOf(request), actor: user(request).username, amount: request.body.amount }, "payment request");
    return reply.code(result.status).send(result.body);
  });

  app.get<{ Params: { id: string } }>("/api/payment-requests/:id", async (request, reply) => {
    const result = await merchants.get(`${base(request)}/payment-requests/${encodeURIComponent(request.params.id)}`);
    return reply.code(result.status).send(result.body);
  });

  app.post<{ Params: { id: string }; Body: { amount: string } }>("/api/payment-requests/:id/refunds", {
    schema: { body: { type: "object", required: ["amount"], additionalProperties: false, properties: { amount: { type: "string", pattern: AMOUNT } } } },
  }, async (request, reply) => {
    const result = await merchants.post(`${base(request)}/payment-requests/${encodeURIComponent(request.params.id)}/refunds`, request.body);
    request.log.info({ event: "refund_requested", merchant_id: merchantOf(request), actor: user(request).username, payment_request_id: request.params.id,
      amount: request.body.amount, status: result.status }, "refund");
    return reply.code(result.status).send(result.body);
  });

  app.put<{ Body: { bank: string; account: string; holder: string } }>("/api/payout-account", {
    schema: {
      body: {
        type: "object", required: ["bank", "account", "holder"], additionalProperties: false,
        properties: { bank: { type: "string", minLength: 2, maxLength: 64 }, account: { type: "string", pattern: "^[0-9]{10,16}$" }, holder: { type: "string", minLength: 2, maxLength: 120 } },
      },
    },
  }, async (request, reply) => {
    const result = await merchants.put(`${base(request)}/payout-account`, { ...request.body, actor: user(request).username });
    request.log.info({ event: "payout_account_changed", merchant_id: merchantOf(request), actor: user(request).username, bank: request.body.bank,
      account_last4: request.body.account.slice(-4), ip: request.ip }, "payout account changed");
    return reply.code(result.status).send(result.body);
  });

  app.get("/api/payouts", async (request, reply) => {
    const result = await merchants.get(`${base(request)}/payouts`);
    return reply.code(result.status).send(result.body);
  });

  app.post<{ Body: { amount: string } }>("/api/payouts", {
    schema: { body: { type: "object", required: ["amount"], additionalProperties: false, properties: { amount: { type: "string", pattern: AMOUNT } } } },
  }, async (request, reply) => {
    const result = await merchants.post(`${base(request)}/payouts`, { ...request.body, actor: user(request).username });
    request.log.info({ event: "payout_requested", merchant_id: merchantOf(request), actor: user(request).username, amount: request.body.amount,
      status: result.status, ip: request.ip }, "payout");
    return reply.code(result.status).send(result.body);
  });
}
