CREATE SCHEMA stl;
GO
CREATE TABLE stl.merchants (
    code char(7) NOT NULL CONSTRAINT pk_merchants PRIMARY KEY,
    name nvarchar(70) NOT NULL,
    country char(2) NOT NULL,
    iban varchar(34) NOT NULL,
    fee_bps int NOT NULL CONSTRAINT ck_merchants_bps CHECK (fee_bps BETWEEN 0 AND 500),
    fee_per_sale decimal(9, 2) NOT NULL CONSTRAINT ck_merchants_fee CHECK (fee_per_sale BETWEEN 0 AND 5),
    on_hold bit NOT NULL CONSTRAINT df_merchants_hold DEFAULT 0,
    hold_reason nvarchar(200) NULL,
    created_at datetime2(0) NOT NULL
);
CREATE TABLE stl.bank_changes (
    id int IDENTITY NOT NULL CONSTRAINT pk_bank_changes PRIMARY KEY,
    merchant_code char(7) NOT NULL CONSTRAINT fk_bank_changes_merchant REFERENCES stl.merchants (code),
    old_iban varchar(34) NOT NULL,
    new_iban varchar(34) NOT NULL,
    reason nvarchar(200) NOT NULL,
    status varchar(8) NOT NULL CONSTRAINT ck_bank_changes_status CHECK (status IN ('Pending', 'Approved', 'Refused')),
    requested_by nvarchar(128) NOT NULL,
    requested_by_id varchar(64) NOT NULL,
    requested_at datetime2(0) NOT NULL,
    decided_by nvarchar(128) NULL,
    decided_by_id varchar(64) NULL,
    decided_at datetime2(0) NULL,
    CONSTRAINT ck_bank_changes_four_eyes CHECK (status = 'Pending' OR (decided_by_id IS NOT NULL AND decided_by_id <> requested_by_id))
);
CREATE UNIQUE INDEX ux_bank_changes_pending ON stl.bank_changes (merchant_code) WHERE status = 'Pending';
CREATE TABLE stl.rates (
    business_date date NOT NULL,
    currency char(3) NOT NULL CONSTRAINT ck_rates_currency CHECK (currency IN ('MYR', 'SGD')),
    eur_per_unit decimal(12, 6) NOT NULL CONSTRAINT ck_rates_range CHECK (eur_per_unit > 0 AND eur_per_unit < 2),
    entered_by nvarchar(128) NOT NULL,
    entered_at datetime2(0) NOT NULL,
    revision int NOT NULL CONSTRAINT ck_rates_revision CHECK (revision > 0),
    CONSTRAINT pk_rates PRIMARY KEY (business_date, currency, revision)
);
GO
CREATE VIEW stl.current_rates AS
    SELECT r.business_date, r.currency, r.eur_per_unit, r.entered_by, r.revision FROM stl.rates r
    WHERE r.revision = (SELECT MAX(n.revision) FROM stl.rates n WHERE n.business_date = r.business_date);
GO
CREATE TABLE stl.capture_files (
    business_date date NOT NULL CONSTRAINT pk_capture_files PRIMARY KEY,
    sha256 char(64) NOT NULL,
    lines int NOT NULL,
    imported_by nvarchar(128) NOT NULL,
    imported_at datetime2(0) NOT NULL
);
CREATE TABLE stl.set_aside_files (
    business_date date NOT NULL,
    file_version varchar(64) NOT NULL,
    reason nvarchar(200) NOT NULL,
    set_aside_by nvarchar(128) NOT NULL,
    set_aside_at datetime2(0) NOT NULL,
    CONSTRAINT pk_set_aside_files PRIMARY KEY (business_date, file_version)
);
CREATE TABLE stl.captures (
    reference varchar(17) NOT NULL CONSTRAINT pk_captures PRIMARY KEY,
    business_date date NOT NULL CONSTRAINT fk_captures_file REFERENCES stl.capture_files (business_date),
    merchant_code char(7) NOT NULL CONSTRAINT fk_captures_merchant REFERENCES stl.merchants (code),
    kind varchar(10) NOT NULL CONSTRAINT ck_captures_kind CHECK (kind IN ('Sale', 'Refund', 'Chargeback')),
    currency char(3) NOT NULL CONSTRAINT ck_captures_currency CHECK (currency IN ('MYR', 'SGD')),
    amount decimal(12, 2) NOT NULL CONSTRAINT ck_captures_amount CHECK (amount > 0)
);
CREATE INDEX ix_captures_date ON stl.captures (business_date, merchant_code);
CREATE TABLE stl.batches (
    id int IDENTITY NOT NULL CONSTRAINT pk_batches PRIMARY KEY,
    business_date date NOT NULL CONSTRAINT fk_batches_file REFERENCES stl.capture_files (business_date),
    status varchar(10) NOT NULL CONSTRAINT ck_batches_status CHECK (status IN ('Prepared', 'Refused', 'Approved', 'Released', 'Completed')),
    fingerprint char(64) NOT NULL,
    payout_total decimal(14, 2) NOT NULL,
    payments int NOT NULL,
    rate_revision int NOT NULL,
    prepared_by nvarchar(128) NOT NULL,
    prepared_by_id varchar(64) NOT NULL,
    prepared_at datetime2(0) NOT NULL,
    decided_by nvarchar(128) NULL,
    decided_by_id varchar(64) NULL,
    decided_at datetime2(0) NULL,
    note nvarchar(200) NULL,
    message_id varchar(35) NULL,
    payment_file varbinary(max) NULL,
    signature varchar(2000) NULL,
    released_at datetime2(0) NULL,
    completed_at datetime2(0) NULL,
    CONSTRAINT ck_batches_four_eyes CHECK (status IN ('Prepared', 'Refused') OR (decided_by_id IS NOT NULL AND decided_by_id <> prepared_by_id))
);
CREATE UNIQUE INDEX ux_batches_message ON stl.batches (message_id) WHERE message_id IS NOT NULL;
CREATE UNIQUE INDEX ux_batches_date ON stl.batches (business_date) WHERE status <> 'Refused';
CREATE TABLE stl.batch_items (
    batch_id int NOT NULL CONSTRAINT fk_items_batch REFERENCES stl.batches (id),
    merchant_code char(7) NOT NULL CONSTRAINT fk_items_merchant REFERENCES stl.merchants (code),
    merchant_name nvarchar(70) NOT NULL,
    country char(2) NOT NULL,
    iban varchar(34) NOT NULL,
    on_hold bit NOT NULL,
    sales int NOT NULL,
    sales_eur decimal(14, 2) NOT NULL,
    refunds_eur decimal(14, 2) NOT NULL,
    chargebacks_eur decimal(14, 2) NOT NULL,
    fees_eur decimal(14, 2) NOT NULL,
    opening_balance decimal(14, 2) NOT NULL,
    payout_eur decimal(14, 2) NOT NULL CONSTRAINT ck_items_payout CHECK (payout_eur >= 0),
    end_to_end_id varchar(35) NULL,
    outcome varchar(8) NULL CONSTRAINT ck_items_outcome CHECK (outcome IN ('Paid', 'Rejected')),
    reason varchar(4) NULL,
    CONSTRAINT pk_items PRIMARY KEY (batch_id, merchant_code)
);
CREATE TABLE stl.balance_entries (
    id bigint IDENTITY NOT NULL CONSTRAINT pk_balance_entries PRIMARY KEY,
    merchant_code char(7) NOT NULL CONSTRAINT fk_balance_merchant REFERENCES stl.merchants (code),
    batch_id int NOT NULL CONSTRAINT fk_balance_batch REFERENCES stl.batches (id),
    kind varchar(8) NOT NULL CONSTRAINT ck_balance_kind CHECK (kind IN ('Net', 'Payout', 'Returned')),
    amount decimal(14, 2) NOT NULL,
    created_at datetime2(0) NOT NULL,
    CONSTRAINT ux_balance_once UNIQUE (batch_id, merchant_code, kind)
);
CREATE INDEX ix_balance_merchant ON stl.balance_entries (merchant_code) INCLUDE (amount);
CREATE TABLE stl.audit_log (
    id bigint IDENTITY NOT NULL CONSTRAINT pk_audit_log PRIMARY KEY,
    at datetime2(0) NOT NULL,
    actor nvarchar(128) NOT NULL,
    actor_id varchar(64) NOT NULL,
    client_ip varchar(45) NULL,
    action varchar(40) NOT NULL,
    entity varchar(60) NOT NULL,
    details nvarchar(1000) NULL
);
CREATE INDEX ix_audit_at ON stl.audit_log (at DESC);
CREATE TABLE stl.data_protection_keys (
    id int IDENTITY NOT NULL CONSTRAINT pk_data_protection_keys PRIMARY KEY,
    friendly_name nvarchar(200) NOT NULL,
    xml nvarchar(max) NOT NULL
);
GO
CREATE ROLE settlement_service_role;
GO
GRANT SELECT, INSERT ON SCHEMA::stl TO settlement_service_role;
GRANT UPDATE ON stl.batches (status, decided_by, decided_by_id, decided_at, note, message_id, payment_file, signature, released_at, completed_at) TO settlement_service_role;
GRANT UPDATE ON stl.batch_items (end_to_end_id, outcome, reason) TO settlement_service_role;
GRANT UPDATE ON stl.bank_changes (status, decided_by, decided_by_id, decided_at) TO settlement_service_role;
GRANT UPDATE ON stl.merchants (iban, on_hold, hold_reason) TO settlement_service_role;
DENY INSERT ON stl.merchants TO settlement_service_role;
GO
