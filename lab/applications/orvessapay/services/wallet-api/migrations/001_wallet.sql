CREATE TABLE customers (
    customer_id     text PRIMARY KEY,
    full_name       text NOT NULL,
    given_name      text,
    family_name     text,
    gender          text,
    date_of_birth   date,
    country         text NOT NULL,
    city            text,
    national_id     text NOT NULL,
    phone           text NOT NULL UNIQUE,
    email           text,
    signup_date     date NOT NULL,
    kyc_level       text NOT NULL CHECK (kyc_level IN ('Basic', 'Full')),
    wallet_id       text NOT NULL UNIQUE,
    currency        text NOT NULL,
    bnpl_eligible   boolean NOT NULL DEFAULT false,
    status          text NOT NULL DEFAULT 'Active'
);

CREATE TABLE cards (
    card_id     text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES customers (customer_id),
    token       text NOT NULL UNIQUE,
    bin         text NOT NULL,
    last4       text NOT NULL,
    expiry      text NOT NULL,
    added_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX cards_customer_idx ON cards (customer_id);
