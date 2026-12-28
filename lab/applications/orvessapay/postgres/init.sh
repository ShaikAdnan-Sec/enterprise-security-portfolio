#!/bin/bash
set -euo pipefail

create() {
    local name="$1" password="$2"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
        -v name="$name" -v password="$password" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'name') WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'name') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'name', :'password') \gexec
SELECT format('GRANT %I TO CURRENT_USER', :'name') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'name', :'name') WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'name') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'name') \gexec
SQL
}

create keycloak "$KEYCLOAK_DB_PASSWORD"
create identity "$IDENTITY_DB_PASSWORD"
create wallet "$WALLET_DB_PASSWORD"
create ledger "$LEDGER_DB_PASSWORD"
create promotions "$PROMOTIONS_DB_PASSWORD"
create merchant "$MERCHANT_DB_PASSWORD"
create kyc "$KYC_DB_PASSWORD"
create notifications "$NOTIFICATIONS_DB_PASSWORD"
create merchant_web "$MERCHANT_WEB_DB_PASSWORD"
create back_office "$BACK_OFFICE_DB_PASSWORD"
create support "$SUPPORT_DB_PASSWORD"
create assistant "$ASSISTANT_DB_PASSWORD"
