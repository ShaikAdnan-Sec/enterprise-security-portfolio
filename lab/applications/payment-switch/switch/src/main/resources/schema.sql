CREATE TABLE IF NOT EXISTS merchants (
    merchant_id char(15) PRIMARY KEY,
    name text NOT NULL,
    mcc char(4) NOT NULL,
    city text NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'suspended')),
    onboarded_on date NOT NULL
);

CREATE TABLE IF NOT EXISTS terminals (
    terminal_id char(8) PRIMARY KEY,
    merchant_id char(15) NOT NULL REFERENCES merchants,
    model text NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'inactive')),
    tpk char(33) NOT NULL,
    tak char(33) NOT NULL,
    tpk_check_value char(6) NOT NULL,
    tak_check_value char(6) NOT NULL,
    installed_on date NOT NULL
);

CREATE TABLE IF NOT EXISTS bins (
    prefix text PRIMARY KEY,
    scheme text NOT NULL,
    issuer text NOT NULL,
    destination text NOT NULL
);

CREATE TABLE IF NOT EXISTS zone_keys (
    name text PRIMARY KEY,
    cryptogram char(33) NOT NULL,
    check_value char(6) NOT NULL
);

CREATE TABLE IF NOT EXISTS tranlog (
    id bigserial PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    mti char(4) NOT NULL,
    terminal_id text,
    merchant_id text,
    stan char(6),
    transmitted char(10),
    rrn char(12),
    pan_first6 char(6),
    pan_last4 char(4),
    pan_token char(64),
    amount_sen bigint,
    currency char(3),
    entry_mode char(3),
    response_code char(2) NOT NULL,
    auth_code char(6),
    network_response_code char(2),
    stand_in boolean NOT NULL DEFAULT false,
    mac_verified boolean NOT NULL DEFAULT false,
    pin_present boolean NOT NULL DEFAULT false,
    original_id bigint REFERENCES tranlog,
    forwarded boolean NOT NULL DEFAULT false,
    reversed_at timestamptz,
    duration_ms integer
);

CREATE INDEX IF NOT EXISTS tranlog_original ON tranlog (terminal_id, stan, transmitted);
CREATE INDEX IF NOT EXISTS tranlog_created ON tranlog (created_at);
