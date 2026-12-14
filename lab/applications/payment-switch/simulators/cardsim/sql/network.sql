CREATE TABLE IF NOT EXISTS network_keys (
    name text PRIMARY KEY,
    cryptogram char(33) NOT NULL,
    check_value char(6) NOT NULL
);

CREATE TABLE IF NOT EXISTS issuers (
    issuer_id text PRIMARY KEY,
    name text NOT NULL,
    scheme text NOT NULL,
    bin_prefix text NOT NULL UNIQUE,
    pvk_cryptogram char(33) NOT NULL,
    pvk_check_value char(6) NOT NULL,
    decimalisation_table char(16) NOT NULL DEFAULT '0123456789012345'
);

CREATE TABLE IF NOT EXISTS cards (
    pan text PRIMARY KEY,
    issuer_id text NOT NULL REFERENCES issuers,
    cardholder_name text NOT NULL,
    expiry char(4) NOT NULL,
    service_code char(3) NOT NULL,
    pin_offset char(12) NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'blocked', 'lost', 'stolen')),
    currency char(3) NOT NULL DEFAULT '458',
    balance_sen bigint NOT NULL CHECK (balance_sen >= 0),
    pin_tries integer NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS authorisations (
    id bigserial PRIMARY KEY,
    received_at timestamptz NOT NULL DEFAULT now(),
    mti char(4) NOT NULL,
    stan char(6) NOT NULL,
    transmitted char(10) NOT NULL,
    acquirer_id text NOT NULL,
    terminal_id text NOT NULL,
    merchant_id text NOT NULL,
    pan text NOT NULL,
    amount_sen bigint NOT NULL,
    currency char(3) NOT NULL,
    rrn char(12) NOT NULL,
    response_code char(2) NOT NULL,
    auth_code char(6),
    reversed_at timestamptz
);

CREATE INDEX IF NOT EXISTS authorisations_original
    ON authorisations (acquirer_id, terminal_id, stan, transmitted);
