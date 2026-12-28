CREATE TABLE documents (
    document_id bigserial PRIMARY KEY,
    source      text NOT NULL CHECK (source IN ('article', 'ticket')),
    ref         text NOT NULL,
    title       text NOT NULL,
    body        text NOT NULL,
    search      tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || body)) STORED,
    added_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, ref)
);

CREATE INDEX documents_search_idx ON documents USING gin (search);
