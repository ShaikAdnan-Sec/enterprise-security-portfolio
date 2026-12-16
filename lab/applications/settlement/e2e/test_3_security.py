import os
import socket
import ssl

import httpx
import pymssql
import pytest

from helpers import BASE, LOGIN, Session, query, soup, tls

PREPARE, APPROVE, COMPLIANCE, ADMINISTER = "Settlement.Prepare", "Settlement.Approve", "Settlement.Compliance", "Settlement.Administer"


def test_every_page_sends_an_anonymous_visitor_to_the_directory():
    for path in ("/", "/Batches", "/Batches/1", "/Merchants", "/Merchants/EU00001", "/Captures", "/Rates", "/Audit"):
        response = Session().get(path)
        assert response.status_code == 302 and response.headers["location"].startswith(f"{LOGIN}/realms/orvessa-europe/protocol/openid-connect/auth"), path


def test_the_sign_in_request_is_pushed_to_the_directory_not_exposed_in_the_browser():
    location = httpx.URL(Session().get("/").headers["location"])
    assert location.params["request_uri"].startswith("urn:ietf:params:oauth:request_uri:")
    assert set(location.params) == {"client_id", "request_uri"}


def test_the_directory_refuses_a_sign_in_without_pkce():
    request = {"client_id": "settlement", "response_type": "code", "scope": "openid", "redirect_uri": f"{BASE}/signin-oidc", "state": "s", "nonce": "n"}
    response = httpx.get(f"{LOGIN}/realms/orvessa-europe/protocol/openid-connect/auth", params=request, verify=tls(), trust_env=False)
    assert response.status_code == 302
    assert "code_challenge_method" in response.headers["location"] and "error=invalid_request" in response.headers["location"]


def test_a_wrong_password_does_not_sign_in(pick):
    session = Session()
    assert "Overview" not in session.sign_in(pick(PREPARE, 2), "not-the-password").text
    assert session.get("/").status_code == 302


def test_someone_without_a_role_is_refused(pick):
    page = Session().sign_in(pick("", 0))
    assert page.status_code == 403 and "Not allowed" in page.text


def test_a_disabled_account_cannot_sign_in(staff):
    leaver = next(p for p in staff if not p.active)
    assert "Overview" not in Session().sign_in(leaver).text


def test_responses_carry_strict_headers(signed_in):
    h = signed_in(PREPARE).get("/Merchants").headers
    assert h["content-security-policy"].startswith("default-src 'none'") and "script-src" not in h["content-security-policy"]
    assert h["strict-transport-security"] == "max-age=31536000"
    assert (h["x-frame-options"], h["x-content-type-options"], h["cache-control"]) == ("DENY", "nosniff", "no-store")
    assert "server" not in h


def test_the_session_cookie_is_host_bound_and_holds_only_a_reference(pick):
    session = Session()
    session.sign_in(pick(PREPARE, 1))
    cookie = next(c for c in session.http.cookies.jar if c.name == "__Host-settlement")
    assert cookie.secure and cookie.path == "/" and cookie.has_nonstandard_attr("httponly")
    assert len(cookie.value) < 600


def test_signing_out_ends_a_copied_session(pick):
    session, thief = Session(), Session()
    session.sign_in(pick(PREPARE, 1))
    thief.http.cookies.update(session.http.cookies)
    assert thief.get("/Merchants").status_code == 200
    assert "Signed out" in session.follow(session.post("/SignOut", {}, "/")).text
    assert thief.get("/Merchants").status_code == 302


def test_changes_without_an_antiforgery_token_are_refused(signed_in):
    assert signed_in(PREPARE).post("/Rates", {"date": "2026-01-05", "myr": "0.2", "sgd": "0.6"}, token=False).status_code == 400


@pytest.mark.parametrize("role,allowed", [(PREPARE, False), (APPROVE, False), (COMPLIANCE, True), (ADMINISTER, True)])
def test_only_compliance_and_administrators_read_the_audit_trail(signed_in, role, allowed):
    assert (signed_in(role).get("/Audit").status_code == 200) == allowed


def test_administrators_cannot_touch_money(signed_in):
    admin = signed_in(ADMINISTER)
    for path, data in (("/Batches?handler=Bank", {}), ("/Rates", {"date": "2026-01-05", "myr": "0.2", "sgd": "0.6"}),
                       ("/Merchants/EU00001?handler=Hold", {"hold": "true", "reason": "x"}), ("/Batches/1?handler=Refuse", {"note": "x"})):
        assert "AccessDenied" in admin.post(path, data, "/").headers["location"], path


def test_stored_text_is_encoded(signed_in):
    officer = signed_in(COMPLIANCE)
    page = "/Merchants/EU00002"
    officer.act(f"{page}?handler=Hold", {"hold": "true", "reason": "<script>alert(1)</script>"}, page)
    shown = officer.get(page).text
    assert "<script>alert" not in shown and "&lt;script&gt;" in shown
    officer.act(f"{page}?handler=Hold", {"hold": "false", "reason": "test over"}, page)


def test_search_text_is_a_parameter(signed_in):
    assert len(soup(signed_in(PREPARE).get("/Merchants?q=' OR 1=1 --")).select("tbody tr")) == 0


def test_accounts_are_masked_in_lists(signed_in):
    listing = signed_in(PREPARE).get("/Merchants").text
    assert query("SELECT iban FROM stl.merchants WHERE code = 'EU00001'")[0][0] not in listing


def as_application(sql: str):
    return query(sql, user="settlement_app", secret="SETTLEMENT_APP_PASSWORD")


@pytest.mark.parametrize("statement", [
    "DELETE FROM stl.audit_log", "UPDATE stl.audit_log SET actor = 'x'", "UPDATE stl.balance_entries SET amount = 0", "DELETE FROM stl.batches",
    "UPDATE stl.batches SET prepared_by_id = 'x'", "UPDATE stl.batch_items SET payout_eur = 1", "UPDATE stl.captures SET amount = 1", "UPDATE stl.rates SET eur_per_unit = 1",
    "INSERT INTO stl.merchants (code, name, country, iban, fee_bps, fee_per_sale, created_at) VALUES ('EU99999', 'x', 'NL', 'x', 1, 1, sysutcdatetime())", "DROP TABLE stl.rates",
])
def test_the_application_login_cannot_rewrite_history(statement):
    with pytest.raises(pymssql.Error, match="permission|Cannot drop"):
        as_application(statement)


def test_the_database_refuses_a_login_without_encryption():
    with pytest.raises(pymssql.Error):
        pymssql.connect(server="sqlserver", user="settlement_app", password=os.environ["SETTLEMENT_APP_PASSWORD"], database="settlement", tds_version="7.4", encryption="off", login_timeout=5)


@pytest.mark.parametrize("host,port", [("localhost", 8443), ("localhost", 9443)])
def test_the_edge_refuses_old_tls(host, port):
    context = tls()
    context.minimum_version = ssl.TLSVersion.TLSv1
    context.maximum_version = ssl.TLSVersion.TLSv1_1
    context.set_ciphers("ALL:@SECLEVEL=0")
    with pytest.raises((ssl.SSLError, ConnectionError)), socket.create_connection((host, port), timeout=5) as raw:
        context.wrap_socket(raw, server_hostname=host)


def test_the_directory_administration_is_not_published():
    for path in ("/admin/", "/realms/master/.well-known/openid-configuration"):
        assert httpx.get(f"{LOGIN}{path}", verify=tls(), trust_env=False).status_code == 404


def test_money_actions_are_audited_with_person_and_address():
    actions = {row[0] for row in query("SELECT DISTINCT action FROM stl.audit_log WHERE client_ip IS NOT NULL AND actor_id <> ''")}
    assert {"captures.imported", "batch.prepared", "batch.approved", "batch.refused", "merchant.held", "bank_change.approved"} <= actions


def test_unknown_addresses_show_nothing(signed_in):
    response = signed_in(PREPARE).get("/Batches/999999")
    assert response.status_code == 404 and "Exception" not in response.text
    assert Session().get(f"{BASE}/Error?code=500").status_code == 200
