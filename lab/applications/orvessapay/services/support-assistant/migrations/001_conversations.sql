CREATE TABLE conversations (
    conversation_id text PRIMARY KEY,
    customer_id     text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX conversations_customer_idx ON conversations (customer_id, created_at DESC);

CREATE TABLE turns (
    turn_id         bigserial PRIMARY KEY,
    conversation_id text NOT NULL REFERENCES conversations (conversation_id),
    role            text NOT NULL CHECK (role IN ('user', 'assistant')),
    content         jsonb NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX turns_conversation_idx ON turns (conversation_id, turn_id);
