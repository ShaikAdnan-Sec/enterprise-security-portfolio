CREATE SEQUENCE payout_seq;

ALTER TABLE merchants
    ADD COLUMN payout_bank        text,
    ADD COLUMN payout_account     text,
    ADD COLUMN payout_holder      text,
    ADD COLUMN payout_updated_at  timestamptz,
    ADD COLUMN payout_updated_by  text;

CREATE TABLE payout_account_history (
    change_id     bigserial PRIMARY KEY,
    merchant_id   text NOT NULL REFERENCES merchants (merchant_id),
    bank          text NOT NULL,
    account_last4 text NOT NULL,
    holder        text NOT NULL,
    changed_by    text NOT NULL,
    changed_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE payouts (
    payout_id     text PRIMARY KEY DEFAULT 'PO' || lpad(nextval('payout_seq')::text, 9, '0'),
    merchant_id   text NOT NULL REFERENCES merchants (merchant_id),
    amount_minor  bigint NOT NULL CHECK (amount_minor > 0),
    currency      char(3) NOT NULL,
    bank          text NOT NULL,
    account_last4 text NOT NULL,
    ledger_tx_id  text NOT NULL,
    requested_by  text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX payouts_merchant_idx ON payouts (merchant_id, created_at DESC);
