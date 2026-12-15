import base64
import csv
import io
import os
import re
import socket
import ssl
import statistics
import subprocess
import sys
import time
from decimal import Decimal

import httpx
import pymssql
import pytest
from cryptography.hazmat.primitives import serialization

from helpers import BASE, BUREAU, Session, StaffMember, create_borrower, flash, query, soup, tls


def test_responses_carry_strict_security_headers(pick, signed_in):
    anonymous = Session()
    page = anonymous.get("/Login")
    for response in (page, signed_in(pick("LoanOfficer", "KCH-HQ", fresh=False)).get("/Loans")):
        h = response.headers
        assert h["content-security-policy"].startswith("default-src 'none'")
        assert "script-src" not in h["content-security-policy"]
        assert h["strict-transport-security"].startswith("max-age=")
        assert h["x-frame-options"] == "DENY"
        assert h["x-content-type-options"] == "nosniff"
        assert h["cache-control"] == "no-store"
        assert "server" not in h
    assert "<script" not in page.text


def test_session_cookies_are_host_bound_secure_and_strict(pick):
    s = Session()
    response = s.login(pick("LoanOfficer", "KCH-HQ", fresh=False))
    cookie = next(c for c in response.headers.get_list("set-cookie") if c.startswith("__Host-lms="))
    for flag in ("secure", "httponly", "samesite=strict", "path=/"):
        assert flag in cookie.lower()
    assert "domain=" not in cookie.lower()


def test_pages_require_sign_in():
    response = Session().get("/Loans")
    assert response.status_code == 302
    assert response.headers["location"] == f"{BASE}/Login?ReturnUrl=%2FLoans"


def test_forms_without_an_antiforgery_token_are_rejected(pick, signed_in):
    member = pick("LoanOfficer", "KCH-HQ", fresh=False)
    anonymous = Session()
    assert anonymous.post("/Login", {"Username": member.username, "Password": member.password}, token=False).status_code == 400
    officer = signed_in(member)
    loan = query("SELECT TOP 1 id FROM lms.loans WHERE status = 'Draft' AND branch_code = 'KCH-HQ'")[0][0]
    assert officer.post(f"/Loans/{loan}?handler=Cancel", {}, token=False).status_code == 400


def test_sign_in_failures_look_the_same_and_are_audited(pick):
    member = pick("LoanOfficer", "SBW-BR")
    wrong = Session().login(member.__class__(member.username, "not-the-password", member.role, member.branch, True, ""))
    unknown = Session().login(member.__class__("nobody.here", "whatever-it-is", member.role, member.branch, True, ""))
    assert wrong.status_code == unknown.status_code == 200
    assert flash(wrong) == flash(unknown) != ""
    known = {r[0] for r in query("SELECT details FROM lms.audit_log WHERE action = 'auth.login_failed' AND username = %s", (member.username,))}
    unknown = {r[0] for r in query("SELECT details FROM lms.audit_log WHERE action = 'auth.login_failed' AND username LIKE 'unknown:%%'")}
    assert any("bad_password" in r for r in known) and any("unknown_user" in r for r in unknown)


def test_five_wrong_passwords_lock_the_account_until_an_administrator_unlocks_it(pick, signed_in):
    member = pick("LoanOfficer", "SBW-BR")
    for _ in range(5):
        Session().login(member.__class__(member.username, "wrong-password-123", member.role, member.branch, True, ""))
    assert Session().login(member).status_code == 200
    assert query("SELECT locked_until FROM lms.app_users WHERE username = %s", (member.username,))[0][0] is not None
    admin = signed_in(pick("Administrator", fresh=False))
    user = query("SELECT id FROM lms.app_users WHERE username = %s", (member.username,))[0][0]
    admin.post("/Admin/Users?handler=Unlock", {"id": str(user)}, form_page="/Admin/Users")
    assert Session().login(member).status_code == 302


def test_leavers_cannot_sign_in(pick):
    leaver = pick("LoanOfficer", active=False)
    assert Session().login(leaver).status_code == 200


def test_disabling_an_account_ends_its_open_session(pick, signed_in):
    member = pick("CustomerService")
    victim = signed_in(member)
    assert victim.get("/Borrowers").status_code == 200
    admin = signed_in(pick("Administrator", fresh=False))
    user = query("SELECT id FROM lms.app_users WHERE username = %s", (member.username,))[0][0]
    admin.post("/Admin/Users?handler=Toggle", {"id": str(user)}, form_page="/Admin/Users")
    after = victim.get("/Borrowers")
    assert after.status_code == 302 and "/Login" in after.headers["location"]
    admin.post("/Admin/Users?handler=Toggle", {"id": str(user)}, form_page="/Admin/Users")


def test_a_reset_password_must_be_changed_before_anything_else(pick, signed_in):
    member = pick("Collections")
    admin = signed_in(pick("Administrator", fresh=False))
    user = query("SELECT id FROM lms.app_users WHERE username = %s", (member.username,))[0][0]
    response = admin.post("/Admin/Users?handler=Reset", {"id": str(user)}, form_page="/Admin/Users")
    temporary = re.search(r"<code>([^<]+)</code>", admin.follow(response).text).group(1)
    s = Session()
    assert s.login(member.__class__(member.username, temporary, member.role, member.branch, True, "")).status_code == 302
    gated = s.get("/Collections")
    assert gated.status_code == 302 and gated.headers["location"].endswith("/ChangePassword")
    weak = s.post("/ChangePassword", {"Current": temporary, "New": "password1234", "Confirm": "password1234"})
    assert weak.status_code == 200 and "too common" in weak.text
    strong = "harvest-river-lantern-42"
    assert s.post("/ChangePassword", {"Current": temporary, "New": strong, "Confirm": strong}).status_code == 302
    assert s.get("/Collections").status_code == 200


def test_customer_text_is_encoded_on_output(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "KCH-HQ", fresh=False))
    borrower = create_borrower(officer, rng, name="<script>alert(1)</script> Bin Ali", **{"Input.BankAccountHolder": "Ali Bin Abu"})
    page = officer.get(f"/Borrowers/{borrower}")
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text


def test_the_application_cannot_change_or_delete_the_audit_trail():
    entry = query("SELECT MAX(id) FROM lms.audit_log")[0][0]
    for statement in ("DELETE FROM lms.audit_log WHERE id = %s", "UPDATE lms.audit_log SET action = 'x' WHERE id = %s"):
        try:
            query(f"EXECUTE AS USER = 'lms_app'; {statement}; REVERT;", (entry,))
        except Exception as error:
            assert "permission was denied" in str(error).lower()
        else:
            raise AssertionError(f"lms_app was allowed to run: {statement}")


def test_the_application_login_has_no_ddl_rights():
    try:
        query("EXECUTE AS USER = 'lms_app'; CREATE TABLE lms.probe (id int); REVERT;")
    except Exception as error:
        assert "permission" in str(error).lower()
    else:
        raise AssertionError("lms_app could create a table")


def _owner_connection(**options):
    return pymssql.connect(server=os.environ.get("LMS_DB_HOST", "sqlserver"), user="lms_owner", password=os.environ["LMS_OWNER_PASSWORD"],
                           database="lms", login_timeout=10, **options)


def test_sql_server_refuses_unencrypted_connections():
    _owner_connection(tds_version="7.4", encryption="require").close()
    with pytest.raises(pymssql.Error):
        _owner_connection(tds_version="7.4", encryption="off").close()


def test_database_clients_verify_the_server_certificate(tmp_path):
    from lms_tools.pki import authority

    other, _ = authority()
    (tmp_path / "other-ca.crt").write_bytes(other.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "freetds.conf").write_text(f"[global]\n\ttds version = 7.4\n\tencryption = require\n\tca file = {tmp_path / 'other-ca.crt'}\n")
    probe = ("import os, pymssql; pymssql.connect(server=os.environ.get('LMS_DB_HOST', 'sqlserver'), user='lms_owner', "
             "password=os.environ['LMS_OWNER_PASSWORD'], database='lms', login_timeout=10).close()")
    wrong = subprocess.run([sys.executable, "-c", probe], env={**os.environ, "FREETDSCONF": str(tmp_path / "freetds.conf")}, capture_output=True)
    assert wrong.returncode != 0
    right = subprocess.run([sys.executable, "-c", probe], env=dict(os.environ), capture_output=True)
    assert right.returncode == 0, right.stderr.decode()[-400:]


@pytest.mark.filterwarnings("ignore:ssl.TLSVersion:DeprecationWarning")
def test_gateway_and_bureau_refuse_tls_below_1_2_and_plain_http():
    for host, port in (("lms.sendera.local", 8443), ("bureau", 8443)):
        old = tls()
        old.minimum_version = ssl.TLSVersion.TLSv1
        old.maximum_version = ssl.TLSVersion.TLSv1_1
        old.set_ciphers("DEFAULT:@SECLEVEL=0")
        with pytest.raises((ssl.SSLError, ConnectionResetError, OSError)):
            with socket.create_connection((host, port), timeout=5) as raw, old.wrap_socket(raw, server_hostname=host):
                pass
        with socket.create_connection((host, port), timeout=5) as raw, tls().wrap_socket(raw, server_hostname=host) as secure:
            assert secure.version() in ("TLSv1.2", "TLSv1.3")
    with pytest.raises(httpx.HTTPError):
        httpx.get("http://bureau:8443/healthz", timeout=5, trust_env=False)


def test_the_bureau_requires_its_key():
    body = {"mykad": "880412-13-5527", "consent_reference": "TEST"}
    for headers in ({}, {"Authorization": "Bearer wrong-key"}):
        assert httpx.post(f"{BUREAU}/v1/reports", json=body, headers=headers, verify=tls(), trust_env=False, timeout=10).status_code == 401


def test_signing_out_invalidates_a_copied_cookie(pick):
    member = pick("CustomerService")
    s = Session()
    s.login(member)
    copied = dict(s.http.cookies)
    assert s.get("/Borrowers").status_code == 200
    s.post("/Logout", {}, form_page="/")
    with httpx.Client(base_url=BASE, verify=tls(), cookies=copied, trust_env=False) as replay:
        after = replay.get("/Borrowers")
    assert after.status_code == 302 and "/Login" in after.headers["location"]


def test_a_password_reset_ends_open_sessions(pick, signed_in):
    member = pick("CustomerService")
    victim = signed_in(member)
    assert victim.get("/Borrowers").status_code == 200
    admin = signed_in(pick("Administrator", fresh=False))
    user = query("SELECT id FROM lms.app_users WHERE username = %s", (member.username,))[0][0]
    admin.post("/Admin/Users?handler=Reset", {"id": str(user)}, form_page="/Admin/Users")
    after = victim.get("/Borrowers")
    assert after.status_code == 302 and "/Login" in after.headers["location"]


def test_lockout_lasts_fifteen_minutes_and_resets_once_it_expires(pick):
    member = pick("LoanOfficer", "MYY-BR")
    for _ in range(5):
        Session().login(member.__class__(member.username, "wrong-password-123", member.role, member.branch, True, ""))
    minutes = query("SELECT DATEDIFF(millisecond, SYSUTCDATETIME(), locked_until) / 60000.0 FROM lms.app_users WHERE username = %s", (member.username,))[0][0]
    assert Decimal("14.9") <= minutes <= Decimal("15.01")
    query("UPDATE lms.app_users SET locked_until = DATEADD(second, -1, SYSUTCDATETIME()) WHERE username = %s", (member.username,))
    Session().login(member.__class__(member.username, "wrong-password-123", member.role, member.branch, True, ""))
    assert query("SELECT failed_logins, locked_until FROM lms.app_users WHERE username = %s", (member.username,))[0] == (1, None)
    assert Session().login(member).status_code == 302


def test_every_form_rejects_a_post_without_an_antiforgery_token(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "BTU-BR", fresh=False))
    borrower = query("SELECT TOP 1 id FROM lms.borrowers WHERE branch_code = 'BTU-BR'")[0][0]
    loan = query("SELECT TOP 1 id FROM lms.loans WHERE branch_code = 'BTU-BR' AND status = 'Active'")[0][0]
    targets = {officer: ["/Borrowers/New", f"/Borrowers/{borrower}/Edit", f"/Loans/New?borrowerId={borrower}", "/ChangePassword", "/Logout"]
               + [f"/Loans/{loan}?handler={h}" for h in ("Submit", "Assess", "Approve", "Reject", "Cancel", "Repayment", "Action", "WriteOff")]}
    targets[signed_in(pick("Finance", fresh=False))] = ["/Disbursements"]
    targets[signed_in(pick("Administrator", fresh=False))] = [f"/Admin/Users?handler={h}" for h in ("Unlock", "Toggle", "Reset", "Create")]
    for session, paths in targets.items():
        for path in paths:
            assert session.post(path, {"id": "1"}, token=False).status_code == 400, path


def test_the_application_cannot_delete_business_records():
    for table in ("loans", "borrowers", "repayments", "app_users"):
        with pytest.raises(Exception) as error:
            query(f"EXECUTE AS USER = 'lms_app'; DELETE FROM lms.{table} WHERE 1 = 0; REVERT;")
        assert "permission was denied" in str(error.value).lower()


def test_typed_secrets_in_the_username_field_are_not_recorded():
    secret = "harvest-river-lantern-" + str(time.time_ns())
    Session().login(StaffMember(secret, "x" * 12, "", "", True, ""))
    assert query("SELECT COUNT(*) FROM lms.audit_log WHERE username LIKE %s OR details LIKE %s", (f"%{secret}%", f"%{secret}%"))[0][0] == 0
    assert query("SELECT COUNT(*) FROM lms.audit_log WHERE action = 'auth.login_failed' AND username LIKE 'unknown:%%'")[0][0] > 0


def test_unknown_accounts_take_as_long_to_refuse_as_wrong_passwords(pick):
    member = pick("CustomerService")
    wrong = member.__class__(member.username, "definitely-wrong-1", member.role, member.branch, True, "")
    unknown = member.__class__("no.such.user", "definitely-wrong-1", member.role, member.branch, True, "")

    def timed(who):
        s = Session()
        token = s.token("/Login")
        started = time.perf_counter()
        s.http.post("/Login", data={"Username": who.username, "Password": who.password, "__RequestVerificationToken": token})
        return time.perf_counter() - started

    wrong_times = [timed(wrong) for _ in range(5)]
    unknown_times = [timed(unknown) for _ in range(5)]
    assert statistics.median(wrong_times) > 0.02
    assert statistics.median(unknown_times) > 0.3 * statistics.median(wrong_times)


def test_weaker_password_hashes_are_upgraded_at_sign_in(pick):
    from lms_tools.loader import ITERATIONS, identity_v3

    member = pick("Finance")
    query("UPDATE lms.app_users SET password_hash = %s WHERE username = %s", (identity_v3(member.password, 10_000), member.username))
    assert Session().login(member).status_code == 302
    upgraded = base64.b64decode(query("SELECT password_hash FROM lms.app_users WHERE username = %s", (member.username,))[0][0])
    assert int.from_bytes(upgraded[5:9], "big") == ITERATIONS


def test_lists_mask_the_mykad(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "SBW-BR", fresh=False))
    shown = query("SELECT TOP 25 mykad FROM lms.borrowers WHERE branch_code = 'SBW-BR' ORDER BY full_name, id")
    page = soup(officer.get("/Borrowers")).get_text(" ")
    assert all(m[0] not in page for m in shown)
    assert all(f"••••••-••-{m[0][-4:]}" in page for m in shown)


def test_exports_neutralise_spreadsheet_formulas(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "SAM-BR"))
    create_borrower(officer, rng, name='=HYPERLINK("http://x.example","open")', **{"Input.BankAccountHolder": "Hyper Link"})
    loan_branch = officer.member.branch
    borrower = query("SELECT TOP 1 id FROM lms.borrowers WHERE full_name LIKE '=HYPERLINK%%' ORDER BY id DESC")[0][0]
    from helpers import create_loan
    create_loan(officer, borrower, 2000)
    rows = list(csv.DictReader(io.StringIO(officer.get("/Reports/Export", params={"branch": loan_branch}).text)))
    names = [r["full_name"] for r in rows if "HYPERLINK" in r["full_name"]]
    assert names and all(n.startswith("'=") for n in names)
