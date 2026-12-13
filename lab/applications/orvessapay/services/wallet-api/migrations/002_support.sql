CREATE SEQUENCE ticket_seq;

CREATE TABLE support_tickets (
    ticket_id   text PRIMARY KEY DEFAULT 'ST' || lpad(nextval('ticket_seq')::text, 8, '0'),
    customer_id text NOT NULL REFERENCES customers (customer_id),
    subject     text NOT NULL,
    status      text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ANSWERED', 'CLOSED')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX support_tickets_status_idx ON support_tickets (status, updated_at DESC);
CREATE INDEX support_tickets_customer_idx ON support_tickets (customer_id, created_at DESC);

CREATE TABLE ticket_messages (
    message_id  bigserial PRIMARY KEY,
    ticket_id   text NOT NULL REFERENCES support_tickets (ticket_id),
    author_type text NOT NULL CHECK (author_type IN ('customer', 'staff')),
    author      text NOT NULL,
    body        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ticket_messages_ticket_idx ON ticket_messages (ticket_id, message_id);
