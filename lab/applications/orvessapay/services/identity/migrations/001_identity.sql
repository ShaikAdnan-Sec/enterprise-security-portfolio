CREATE TABLE otp_challenges (
    challenge_id  uuid PRIMARY KEY,
    purpose       text NOT NULL CHECK (purpose IN ('login', 'recovery')),
    username      text NOT NULL,
    customer_id   text,
    user_id       text NOT NULL,
    code_hash     text NOT NULL,
    attempts      integer NOT NULL DEFAULT 0,
    device_id     text,
    ip            inet,
    sealed_tokens bytea,
    created_at    timestamptz NOT NULL DEFAULT now(),
    expires_at    timestamptz NOT NULL,
    consumed_at   timestamptz
);

CREATE INDEX otp_challenges_username_idx ON otp_challenges (username, created_at DESC);

CREATE TABLE devices (
    customer_id text NOT NULL,
    device_id   text NOT NULL,
    platform    text,
    app_version text,
    first_seen  timestamptz NOT NULL DEFAULT now(),
    last_seen   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (customer_id, device_id)
);
