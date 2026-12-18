import datetime as dt
import os
import time
import urllib.parse

from shared import NAMES, SUBSCRIPTION, app, az, blobs
from switch import PLATFORM_GROUP, RUNNING_GROUP

TENANT = az("account", "show")["tenantId"]


def test_the_service_reaches_its_database_with_its_managed_identity():
    assert app("settlement", "/readyz")[0] == 200


def test_staff_are_sent_to_the_group_directory():
    status, headers, _ = app("settlement")
    assert status == 302 and headers["Location"].startswith(f"https://login.microsoftonline.com/{TENANT}/")


def test_plain_http_is_redirected():
    status, headers, _ = app("settlement", scheme="http")
    assert status in (301, 307, 308) and headers["Location"].startswith("https://")


def test_the_bank_reaches_storage_and_the_vault():
    assert app("bank", "/stage")[0] == 200


def test_payment_files_were_signed_in_the_vault_and_executed():
    payments, reports = set(blobs("payments")), set(blobs("bank-status"))
    executed = {name for name in payments if name.endswith(".xml")} & reports
    assert len(executed) >= 25
    assert {f"{name}.jws" for name in executed} <= payments & reports


def test_sc72_the_configuration_holds_a_storage_token_that_lasts_for_years():
    settings = {item["name"]: item["value"] for item in az("webapp", "config", "appsettings", "list", "--resource-group", RUNNING_GROUP, "--name", NAMES["settlement"])}
    token = dict(urllib.parse.parse_qsl(settings["SETTLEMENT_STORAGE_SAS_URL"].partition("?")[2]))
    lasts = dt.datetime.fromisoformat(token["se"]) - dt.datetime.now(dt.UTC) > dt.timedelta(days=4 * 365)
    wide = set("rwdl") <= set(token["sp"]) and "sip" not in token
    shared_key = az("storage", "account", "show", "--name", NAMES["storage"])["allowSharedKeyAccess"]
    assert lasts and wide and shared_key


def test_the_vault_and_the_database_have_no_public_address():
    ending = NAMES["storage"].removeprefix("storvessaeu")
    vault = az("keyvault", "show", "--name", f"kv-orvessa-eu-{ending}")["properties"]
    server = az("sql", "server", "show", "--resource-group", PLATFORM_GROUP, "--name", f"sql-orvessa-europe-{ending}")
    assert vault["publicNetworkAccess"] == "Disabled" and server["publicNetworkAccess"] == "Disabled"


def test_azure_activity_goes_to_sentinel():
    settings = az("monitor", "diagnostic-settings", "subscription", "list", "--subscription", SUBSCRIPTION)
    listed = settings["value"] if isinstance(settings, dict) else settings
    assert any(item["name"] == "activity-to-sentinel" for item in listed)


SINCE = os.environ.get("ZONE_D_BUILT_FROM") or (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")


def logged(query, minutes=12):
    workspace = az("monitor", "log-analytics", "workspace", "show", "--resource-group", PLATFORM_GROUP, "--workspace-name", "log-orvessa-europe")["customerId"]
    deadline = time.monotonic() + minutes * 60
    while True:
        rows = az("monitor", "log-analytics", "query", "--workspace", workspace, "--analytics-query", f"AzureDiagnostics | where TimeGenerated > datetime({SINCE}) | {query} | count")
        if int(rows[0]["Count"]) > 0 or time.monotonic() > deadline:
            return int(rows[0]["Count"])
        time.sleep(30)


def test_the_data_protection_keys_are_unwrapped_in_the_vault():
    assert logged("where ResourceProvider == 'MICROSOFT.KEYVAULT' and OperationName == 'KeyUnwrap' and ResultType == 'Success' and id_s contains '/keys/data-protection/'") > 0


def test_database_sign_ins_reach_sentinel():
    assert logged("where Category == 'SQLSecurityAuditEvents' and action_name_s == 'DATABASE AUTHENTICATION SUCCEEDED'") > 0
