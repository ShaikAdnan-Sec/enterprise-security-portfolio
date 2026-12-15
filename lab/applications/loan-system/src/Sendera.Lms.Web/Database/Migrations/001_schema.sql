CREATE SCHEMA lms;
GO

CREATE TABLE lms.branches (
    code varchar(8) NOT NULL CONSTRAINT pk_branches PRIMARY KEY,
    name nvarchar(80) NOT NULL,
    town nvarchar(40) NOT NULL,
    division nvarchar(40) NOT NULL
);

CREATE TABLE lms.app_users (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_app_users PRIMARY KEY,
    username varchar(64) NOT NULL CONSTRAINT uq_app_users_username UNIQUE,
    display_name nvarchar(120) NOT NULL,
    employee_id varchar(16) NULL,
    title nvarchar(80) NOT NULL,
    role varchar(32) NOT NULL,
    branch_code varchar(8) NOT NULL CONSTRAINT fk_app_users_branch REFERENCES lms.branches(code),
    password_hash varchar(200) NOT NULL,
    must_change_password bit NOT NULL CONSTRAINT df_app_users_must_change DEFAULT 0,
    is_active bit NOT NULL CONSTRAINT df_app_users_active DEFAULT 1,
    failed_logins int NOT NULL CONSTRAINT df_app_users_failed DEFAULT 0,
    locked_until datetime2(0) NULL,
    last_login_at datetime2(0) NULL,
    password_changed_at datetime2(0) NOT NULL CONSTRAINT df_app_users_pw_changed DEFAULT sysutcdatetime(),
    security_stamp uniqueidentifier NOT NULL CONSTRAINT df_app_users_stamp DEFAULT newid(),
    created_at datetime2(0) NOT NULL CONSTRAINT df_app_users_created DEFAULT sysutcdatetime(),
    CONSTRAINT ck_app_users_role CHECK (role IN ('LoanOfficer', 'CreditAssessor', 'CreditManager', 'Collections', 'Finance', 'CustomerService', 'Administrator'))
);

CREATE TABLE lms.borrowers (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_borrowers PRIMARY KEY,
    reference varchar(16) NOT NULL CONSTRAINT uq_borrowers_reference UNIQUE,
    full_name nvarchar(120) NOT NULL,
    mykad char(14) NOT NULL CONSTRAINT uq_borrowers_mykad UNIQUE,
    date_of_birth date NOT NULL,
    gender char(1) NOT NULL,
    phone varchar(16) NOT NULL,
    email varchar(120) NULL,
    address_line nvarchar(160) NOT NULL,
    town nvarchar(40) NOT NULL,
    branch_code varchar(8) NOT NULL CONSTRAINT fk_borrowers_branch REFERENCES lms.branches(code),
    business_name nvarchar(120) NOT NULL,
    business_type nvarchar(60) NOT NULL,
    ssm_number varchar(20) NULL,
    monthly_income decimal(12, 2) NOT NULL,
    monthly_expenses decimal(12, 2) NOT NULL,
    bank_name nvarchar(40) NOT NULL,
    bank_account varchar(20) NOT NULL,
    bank_account_holder nvarchar(120) NOT NULL,
    bank_changed_at datetime2(0) NULL,
    bank_changed_by int NULL CONSTRAINT fk_borrowers_bank_changed_by REFERENCES lms.app_users(id),
    created_by int NOT NULL CONSTRAINT fk_borrowers_created_by REFERENCES lms.app_users(id),
    created_at datetime2(0) NOT NULL CONSTRAINT df_borrowers_created DEFAULT sysutcdatetime(),
    updated_at datetime2(0) NOT NULL CONSTRAINT df_borrowers_updated DEFAULT sysutcdatetime()
);

CREATE INDEX ix_borrowers_branch ON lms.borrowers (branch_code, full_name);

CREATE TABLE lms.bureau_reports (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_bureau_reports PRIMARY KEY,
    borrower_id int NOT NULL CONSTRAINT fk_bureau_reports_borrower REFERENCES lms.borrowers(id),
    report_id varchar(40) NOT NULL,
    pulled_at datetime2(0) NOT NULL,
    pulled_by int NULL CONSTRAINT fk_bureau_reports_pulled_by REFERENCES lms.app_users(id),
    score int NOT NULL,
    grade varchar(4) NOT NULL,
    open_facilities int NOT NULL,
    monthly_commitments decimal(12, 2) NOT NULL,
    worst_arrears_months int NOT NULL,
    enquiries_12m int NOT NULL,
    special_attention bit NOT NULL,
    consent_reference varchar(40) NOT NULL
);

CREATE INDEX ix_bureau_reports_borrower ON lms.bureau_reports (borrower_id, pulled_at DESC);

CREATE TABLE lms.loans (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_loans PRIMARY KEY,
    reference varchar(20) NOT NULL CONSTRAINT uq_loans_reference UNIQUE,
    borrower_id int NOT NULL CONSTRAINT fk_loans_borrower REFERENCES lms.borrowers(id),
    product_code varchar(4) NOT NULL,
    branch_code varchar(8) NOT NULL CONSTRAINT fk_loans_branch REFERENCES lms.branches(code),
    amount decimal(12, 2) NOT NULL,
    term_months int NOT NULL,
    annual_flat_rate decimal(5, 2) NOT NULL,
    total_interest decimal(12, 2) NOT NULL,
    monthly_instalment decimal(12, 2) NOT NULL,
    effective_rate decimal(6, 2) NOT NULL,
    purpose nvarchar(200) NOT NULL,
    collateral nvarchar(200) NULL,
    route varchar(16) NOT NULL,
    status varchar(16) NOT NULL,
    debt_service_ratio decimal(6, 2) NULL,
    bureau_report_id int NULL CONSTRAINT fk_loans_bureau REFERENCES lms.bureau_reports(id),
    created_by int NOT NULL CONSTRAINT fk_loans_created_by REFERENCES lms.app_users(id),
    created_at datetime2(0) NOT NULL CONSTRAINT df_loans_created DEFAULT sysutcdatetime(),
    submitted_at datetime2(0) NULL,
    assessed_by int NULL CONSTRAINT fk_loans_assessed_by REFERENCES lms.app_users(id),
    assessed_at datetime2(0) NULL,
    recommendation varchar(8) NULL,
    assessment_note nvarchar(1000) NULL,
    approved_by int NULL CONSTRAINT fk_loans_approved_by REFERENCES lms.app_users(id),
    approved_at datetime2(0) NULL,
    decision_note nvarchar(1000) NULL,
    disbursement_batch_id int NULL,
    disbursed_on date NULL,
    paid_to_bank nvarchar(40) NULL,
    paid_to_account varchar(20) NULL,
    settled_on date NULL,
    written_off_on date NULL,
    written_off_by int NULL CONSTRAINT fk_loans_written_off_by REFERENCES lms.app_users(id),
    row_version rowversion NOT NULL,
    CONSTRAINT ck_loans_status CHECK (status IN ('Draft', 'Submitted', 'Assessed', 'Approved', 'Rejected', 'Active', 'Settled', 'WrittenOff', 'Cancelled')),
    CONSTRAINT ck_loans_route CHECK (route IN ('FastTrack', 'Standard', 'CreditManager')),
    CONSTRAINT ck_loans_rate_cap CHECK ((product_code = 'MBS' AND annual_flat_rate <= 12) OR (product_code <> 'MBS' AND annual_flat_rate <= 18))
);

CREATE INDEX ix_loans_branch_status ON lms.loans (branch_code, status);
CREATE INDEX ix_loans_borrower ON lms.loans (borrower_id);

CREATE TABLE lms.instalments (
    loan_id int NOT NULL CONSTRAINT fk_instalments_loan REFERENCES lms.loans(id),
    number int NOT NULL,
    due_date date NOT NULL,
    principal_due decimal(12, 2) NOT NULL,
    interest_due decimal(12, 2) NOT NULL,
    principal_paid decimal(12, 2) NOT NULL CONSTRAINT df_instalments_pp DEFAULT 0,
    interest_paid decimal(12, 2) NOT NULL CONSTRAINT df_instalments_ip DEFAULT 0,
    late_charge_paid decimal(12, 2) NOT NULL CONSTRAINT df_instalments_lp DEFAULT 0,
    paid_on date NULL,
    CONSTRAINT pk_instalments PRIMARY KEY (loan_id, number)
);

CREATE INDEX ix_instalments_due ON lms.instalments (due_date) INCLUDE (loan_id, paid_on);

CREATE TABLE lms.repayments (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_repayments PRIMARY KEY,
    loan_id int NOT NULL CONSTRAINT fk_repayments_loan REFERENCES lms.loans(id),
    received_on date NOT NULL,
    amount decimal(12, 2) NOT NULL,
    channel varchar(16) NOT NULL,
    reference varchar(40) NULL,
    late_charge decimal(12, 2) NOT NULL,
    interest decimal(12, 2) NOT NULL,
    principal decimal(12, 2) NOT NULL,
    rebate decimal(12, 2) NOT NULL CONSTRAINT df_repayments_rebate DEFAULT 0,
    unapplied decimal(12, 2) NOT NULL CONSTRAINT df_repayments_unapplied DEFAULT 0,
    posted_by int NOT NULL CONSTRAINT fk_repayments_posted_by REFERENCES lms.app_users(id),
    posted_at datetime2(0) NOT NULL CONSTRAINT df_repayments_posted DEFAULT sysutcdatetime(),
    CONSTRAINT ck_repayments_channel CHECK (channel IN ('Cash', 'DuitNow', 'FPX', 'IBG', 'Cheque')),
    CONSTRAINT ck_repayments_amount CHECK (amount > 0)
);

CREATE INDEX ix_repayments_loan ON lms.repayments (loan_id, received_on);

CREATE TABLE lms.disbursement_batches (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_disbursement_batches PRIMARY KEY,
    reference varchar(24) NOT NULL CONSTRAINT uq_disbursement_batches_reference UNIQUE,
    value_date date NOT NULL,
    loan_count int NOT NULL,
    total_amount decimal(14, 2) NOT NULL,
    file_name varchar(80) NOT NULL,
    file_content nvarchar(max) NOT NULL,
    created_by int NOT NULL CONSTRAINT fk_disbursement_batches_created_by REFERENCES lms.app_users(id),
    created_at datetime2(0) NOT NULL CONSTRAINT df_disbursement_batches_created DEFAULT sysutcdatetime()
);

ALTER TABLE lms.loans ADD CONSTRAINT fk_loans_batch FOREIGN KEY (disbursement_batch_id) REFERENCES lms.disbursement_batches(id);

CREATE TABLE lms.collection_actions (
    id int IDENTITY(1, 1) NOT NULL CONSTRAINT pk_collection_actions PRIMARY KEY,
    loan_id int NOT NULL CONSTRAINT fk_collection_actions_loan REFERENCES lms.loans(id),
    action_type varchar(16) NOT NULL,
    outcome nvarchar(200) NOT NULL,
    promise_date date NULL,
    promise_amount decimal(12, 2) NULL,
    created_by int NOT NULL CONSTRAINT fk_collection_actions_created_by REFERENCES lms.app_users(id),
    created_at datetime2(0) NOT NULL CONSTRAINT df_collection_actions_created DEFAULT sysutcdatetime(),
    CONSTRAINT ck_collection_actions_type CHECK (action_type IN ('Call', 'SMS', 'Visit', 'Letter', 'PromiseToPay', 'Note'))
);

CREATE INDEX ix_collection_actions_loan ON lms.collection_actions (loan_id, created_at DESC);

CREATE TABLE lms.audit_log (
    id bigint IDENTITY(1, 1) NOT NULL CONSTRAINT pk_audit_log PRIMARY KEY,
    at datetime2(3) NOT NULL CONSTRAINT df_audit_log_at DEFAULT sysutcdatetime(),
    user_id int NULL,
    username varchar(64) NULL,
    action varchar(48) NOT NULL,
    entity varchar(32) NULL,
    entity_id varchar(32) NULL,
    details nvarchar(2000) NULL,
    client_ip varchar(45) NULL
);

CREATE INDEX ix_audit_log_entity ON lms.audit_log (entity, entity_id, at);
CREATE INDEX ix_audit_log_user ON lms.audit_log (user_id, at);

CREATE SEQUENCE lms.borrower_number AS int START WITH 1;
CREATE SEQUENCE lms.loan_number AS int START WITH 1;
CREATE SEQUENCE lms.batch_number AS int START WITH 1;
