CREATE SEQUENCE refund_seq;

CREATE TABLE merchants (
    merchant_id     text PRIMARY KEY,
    name            text NOT NULL,
    mcc             text NOT NULL,
    mcc_description text NOT NULL,
    country         text NOT NULL,
    city            text,
    currency        char(3) NOT NULL,
    onboarded       date NOT NULL,
    terminals       integer NOT NULL DEFAULT 0,
    risk_tier       text NOT NULL,
    wallet_id       text NOT NULL UNIQUE,
    status          text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'SUSPENDED')),
    webhook_url     text,
    webhook_secret  text
);

CREATE TABLE api_keys (
    key_id       text PRIMARY KEY,
    merchant_id  text NOT NULL REFERENCES merchants (merchant_id),
    secret_hash  text NOT NULL,
    label        text NOT NULL DEFAULT '',
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz,
    revoked_at   timestamptz
);

CREATE TABLE payment_requests (
    payment_request_id text PRIMARY KEY,
    merchant_id        text NOT NULL REFERENCES merchants (merchant_id),
    amount_minor       bigint NOT NULL CHECK (amount_minor > 0),
    currency           char(3) NOT NULL,
    reference          text NOT NULL DEFAULT '',
    status             text NOT NULL CHECK (status IN ('PENDING', 'PROCESSING', 'PAID', 'PARTIALLY_REFUNDED', 'REFUNDED', 'EXPIRED')),
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL,
    claimed_by         text,
    claimed_at         timestamptz,
    paid_at            timestamptz,
    tx_id              text,
    customer_id        text,
    customer_wallet    text,
    refunded_minor     bigint NOT NULL DEFAULT 0
);

CREATE INDEX payment_requests_merchant_idx ON payment_requests (merchant_id, created_at DESC);

CREATE TABLE refunds (
    refund_id          text PRIMARY KEY DEFAULT 'RF' || lpad(nextval('refund_seq')::text, 9, '0'),
    payment_request_id text NOT NULL REFERENCES payment_requests (payment_request_id),
    amount_minor       bigint NOT NULL,
    ledger_tx_id       text NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE webhook_deliveries (
    delivery_id        bigserial PRIMARY KEY,
    merchant_id        text NOT NULL,
    event_id           text NOT NULL,
    event_type         text NOT NULL,
    payment_request_id text,
    attempt            integer NOT NULL,
    status_code        integer,
    error              text,
    attempted_at       timestamptz NOT NULL DEFAULT now()
);
