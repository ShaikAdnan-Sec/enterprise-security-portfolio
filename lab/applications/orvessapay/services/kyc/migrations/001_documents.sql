CREATE TABLE documents (
    document_id   text PRIMARY KEY,
    customer_id   text NOT NULL,
    document_type text NOT NULL CHECK (document_type IN ('MyKad', 'NRIC', 'Passport', 'Selfie')),
    object_key    text NOT NULL UNIQUE,
    content_type  text NOT NULL,
    size_bytes    bigint NOT NULL,
    sha256        text NOT NULL,
    status        text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'VERIFIED', 'REJECTED')),
    uploaded_at   timestamptz NOT NULL DEFAULT now(),
    reviewed_at   timestamptz,
    reviewer      text
);

CREATE INDEX documents_customer_idx ON documents (customer_id);

CREATE TABLE exports (
    export_id    text PRIMARY KEY,
    requested_by text NOT NULL,
    bucket       text NOT NULL,
    prefix       text NOT NULL,
    documents    integer NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);
