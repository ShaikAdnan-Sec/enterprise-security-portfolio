CREATE SEQUENCE claim_seq;

CREATE TABLE campaigns (
    code                   text PRIMARY KEY,
    name                   text NOT NULL,
    currency               char(3) NOT NULL,
    min_topup_minor        bigint NOT NULL,
    rate_bp                integer NOT NULL CHECK (rate_bp > 0 AND rate_bp <= 10000),
    cap_minor              bigint NOT NULL,
    per_customer_per_month integer NOT NULL DEFAULT 1,
    budget_minor           bigint NOT NULL,
    spent_minor            bigint NOT NULL DEFAULT 0,
    starts_at              timestamptz NOT NULL,
    ends_at                timestamptz NOT NULL
);

CREATE TABLE claims (
    claim_id      text PRIMARY KEY DEFAULT 'PC' || lpad(nextval('claim_seq')::text, 9, '0'),
    campaign_code text NOT NULL REFERENCES campaigns (code),
    customer_id   text NOT NULL,
    wallet_id     text NOT NULL,
    topup_tx_id   text NOT NULL,
    amount_minor  bigint NOT NULL,
    ledger_tx_id  text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX claims_customer_idx ON claims (customer_id, campaign_code, created_at);
CREATE INDEX claims_topup_idx ON claims (topup_tx_id);

INSERT INTO campaigns (code, name, currency, min_topup_minor, rate_bp, cap_minor, budget_minor, starts_at, ends_at) VALUES
    ('TOPUP5', '5% cashback on a top-up of RM20 or more, up to RM10 a month', 'MYR', 2000, 500, 1000, 50000000, '2024-01-01T00:00:00+08:00', '2027-12-31T23:59:59+08:00'),
    ('TOPUP5SG', '5% cashback on a top-up of S$20 or more, up to S$10 a month', 'SGD', 2000, 500, 1000, 10000000, '2024-01-01T00:00:00+08:00', '2027-12-31T23:59:59+08:00');
