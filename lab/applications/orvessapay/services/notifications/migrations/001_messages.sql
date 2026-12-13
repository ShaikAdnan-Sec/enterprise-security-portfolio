CREATE TABLE messages (
    message_id   uuid PRIMARY KEY,
    channel      text NOT NULL CHECK (channel IN ('sms', 'push')),
    recipient    text NOT NULL,
    template     text NOT NULL,
    status       text NOT NULL,
    provider_ref text,
    caller       text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    sent_at      timestamptz
);

CREATE INDEX messages_recipient_idx ON messages (recipient, created_at DESC);
