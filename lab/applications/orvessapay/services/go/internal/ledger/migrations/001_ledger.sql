CREATE SEQUENCE tx_seq;

CREATE TABLE wallets (
    wallet_id      text PRIMARY KEY,
    owner_type     text NOT NULL CHECK (owner_type IN ('customer', 'merchant', 'system')),
    owner_id       text NOT NULL,
    currency       char(3) NOT NULL,
    balance_minor  bigint NOT NULL DEFAULT 0,
    kyc_level      text CHECK (kyc_level IN ('Basic', 'Full')),
    status         text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    allow_negative boolean NOT NULL DEFAULT false,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CHECK (allow_negative OR balance_minor >= 0)
);

CREATE INDEX wallets_owner_idx ON wallets (owner_type, owner_id);

CREATE TABLE transactions (
    tx_id                text PRIMARY KEY DEFAULT 'TX' || lpad(nextval('tx_seq')::text, 10, '0'),
    type                 text NOT NULL,
    status               text NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    failure_reason       text,
    amount_minor         bigint NOT NULL CHECK (amount_minor > 0),
    currency             char(3) NOT NULL,
    debit_wallet         text NOT NULL REFERENCES wallets (wallet_id),
    credit_wallet        text NOT NULL REFERENCES wallets (wallet_id),
    method               text NOT NULL,
    reference            text NOT NULL DEFAULT '',
    idempotency_key      text UNIQUE,
    caller               text NOT NULL,
    context              jsonb NOT NULL DEFAULT '{}',
    debit_balance_after  bigint,
    credit_balance_after bigint,
    created_at           timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX transactions_debit_idx ON transactions (debit_wallet, tx_id DESC);
CREATE INDEX transactions_credit_idx ON transactions (credit_wallet, tx_id DESC);

CREATE TABLE entries (
    entry_id      bigserial PRIMARY KEY,
    tx_id         text NOT NULL REFERENCES transactions (tx_id),
    wallet_id     text NOT NULL REFERENCES wallets (wallet_id),
    amount_minor  bigint NOT NULL,
    balance_after bigint NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX entries_wallet_idx ON entries (wallet_id, entry_id);

CREATE TABLE limits (
    kyc_level           text PRIMARY KEY,
    per_transaction     bigint NOT NULL,
    daily_outgoing      bigint NOT NULL,
    max_balance         bigint NOT NULL
);

INSERT INTO limits (kyc_level, per_transaction, daily_outgoing, max_balance) VALUES
    ('Basic', 100000, 150000, 500000),
    ('Full', 500000, 1000000, 2000000);
