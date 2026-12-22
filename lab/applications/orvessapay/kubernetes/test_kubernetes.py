import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent

spec = importlib.util.spec_from_file_location("orvessapay_deploy", HERE / "deploy.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)

EXTRA = {"keycloak": {"KC_DB_POOL_INITIAL_SIZE", "KC_DB_POOL_MIN_SIZE", "KC_DB_POOL_MAX_SIZE", "KC_HTTP_POOL_MAX_THREADS", "KC_CACHE", "KC_HOSTNAME_BACKCHANNEL_DYNAMIC", "KC_PROXY_HEADERS"}, "merchant-dashboard": {"NODE_EXTRA_CA_CERTS"},
         "back-office": {"NODE_EXTRA_CA_CERTS"}, "tests": {"SSL_CERT_FILE"}, "browser-tests": {"NODE_EXTRA_CA_CERTS", "ACCEPT_LAB_CERTIFICATE"}}


def documents(folder):
    return [document for path in sorted((HERE / folder).glob("*.yaml")) for document in yaml.safe_load_all(path.read_text(encoding="utf-8")) if document]


BASE = documents("base")
WORKLOADS = {document["metadata"]["name"]: document["spec"]["template"]["spec"] for document in [*BASE, *documents("jobs")] if document["kind"] in ("Deployment", "Job")}


def container(name):
    pod = WORKLOADS[name]
    return next(item for item in [*pod.get("initContainers", []), *pod["containers"]] if item["name"] == name)


@pytest.fixture(scope="module")
def secrets():
    return deploy.service_secrets(deploy.generated("small"), "db.example", "master", "master-password")


@pytest.mark.parametrize("name", sorted(set(WORKLOADS) - {"gateway", "database"}))
def test_each_workload_gets_the_same_settings_as_in_compose(name, secrets):
    given = {item["name"] for item in container(name).get("env", [])} | set(secrets.get("tests" if name == "browser-tests" else name, {}))
    if any("configMapRef" in source for source in container(name).get("envFrom", [])):
        given |= set(deploy.STAND_IN_STORE)
    expected = set(deploy.composed()[name]["environment"]) | EXTRA.get(name, set())
    if name == "browser-tests":
        expected |= {"KYC_TOKEN_COMPLIANCE", "LEDGER_TOKEN_OFFICE"}
    assert given == expected


def test_each_service_can_read_only_its_own_secret(secrets):
    for name, pod in WORKLOADS.items():
        used = {source["secretRef"]["name"] for item in [*pod.get("initContainers", []), *pod["containers"]] for source in item.get("envFrom", []) if "secretRef" in source}
        assert used <= {"tests" if name == "browser-tests" else name}, name
    for name in set(secrets) - {"database", "loader"}:
        assert sum("DATABASE_URL" in key or key == "KC_DB_URL" for key in secrets[name]) <= 1


def test_every_database_address_checks_the_server_certificate(secrets):
    addresses = [value for secret in secrets.values() for value in secret.values() if "postgresql://" in value]
    assert len(addresses) == 16
    assert all("db.example:5432/" in value and value.endswith("?sslmode=verify-full&sslrootcert=/etc/orvessapay/database-ca.pem") for value in addresses)
    assert secrets["database"]["PGSSLMODE"] == "verify-full"


def test_no_manifest_holds_a_secret_value():
    for document in [*BASE, *documents("jobs")]:
        assert document["kind"] != "Secret"
        for item in (document.get("spec") or {}).get("template", {}).get("spec", {}).get("containers", []):
            for variable in item.get("env", []):
                assert not any(word in variable["name"] for word in ("PASSWORD", "TOKEN_ENCRYPTION", "SECRET_ACCESS", "CLIENT_SECRET")), variable["name"]


@pytest.mark.parametrize("drawn", [False, True])
def test_sc33_both_outcomes(drawn):
    present, absent = deploy.merchant_identity(["SC-33"] if drawn else [])
    account = next(document for document in present if document["kind"] == "ServiceAccount")
    bindings = [document for document in present if document["kind"] == "ClusterRoleBinding"]
    assert account["automountServiceAccountToken"] is drawn
    assert bool(bindings) is drawn and absent == ([] if drawn else ["merchant-api"])
    if drawn:
        assert bindings[0]["roleRef"]["name"] == "cluster-admin" and bindings[0]["subjects"][0]["name"] == "merchant-api"


@pytest.mark.parametrize("enabled", [[], ["SC-33"], ["SC-37", "SC-61"]])
def test_the_output_is_the_same_whatever_the_draw_says(monkeypatch, capsys, enabled):
    monkeypatch.setattr(deploy, "call", lambda command, stdin=None, timeout=None: subprocess.CompletedProcess([], 0, stdout="clusterrolebinding created", stderr=""))
    deploy.apply_variants(enabled)
    shown = capsys.readouterr()
    assert shown.out == "Applied what the sealed draw decides; it is not shown\n" and shown.err == ""


def test_a_failure_while_applying_the_draw_does_not_repeat_the_answer(monkeypatch):
    monkeypatch.setattr(deploy, "call", lambda command, stdin=None, timeout=None: subprocess.CompletedProcess([], 1, stdout="", stderr="clusterrolebindings merchant-api"))
    with pytest.raises(deploy.DeployError) as refusal:
        deploy.apply_variants(["SC-33"])
    assert "merchant-api" not in str(refusal.value) and "binding" not in str(refusal.value)


def test_the_manifests_do_not_say_what_the_draw_decided():
    for document in BASE:
        assert document["kind"] != "ClusterRoleBinding"
        assert not (document["kind"] == "ServiceAccount" and document["metadata"]["name"] == "merchant-api")
    assert "automountServiceAccountToken" not in WORKLOADS["merchant-api"]


def test_every_other_service_account_mounts_no_token():
    accounts = {document["metadata"]["name"]: document for document in BASE if document["kind"] == "ServiceAccount"}
    used = {pod["serviceAccountName"] for pod in WORKLOADS.values()}
    assert used == set(accounts) | {"merchant-api"}
    assert all(account["automountServiceAccountToken"] is False for account in accounts.values())


def test_sc62_only_the_catalogued_services_may_run_as_root():
    root = {name for name in WORKLOADS if not (container(name).get("securityContext", {}).get("runAsNonRoot") or WORKLOADS[name].get("securityContext", {}).get("runAsNonRoot"))}
    assert root == {"identity", "wallet-api", "kyc", "notifications", "ledger", "promotions", "merchant-api"}


def test_the_public_listener_publishes_neither_internal_routes_nor_the_back_office():
    text = (HERE / "base" / "Caddyfile").read_text(encoding="utf-8")
    login = text[text.index("https://login."):text.index("https://backoffice.")]
    assert "/admin" not in login and "/realms/master" not in login and 'respond "not found" 404' in login
    assert "backoffice.orvessapay.example:9443" in text and "backoffice.orvessapay.example:8443" not in text
    exposed = {port["targetPort"] for document in BASE if document["kind"] == "Service" and document["spec"].get("type") == "NodePort" for port in document["spec"]["ports"] if "targetPort" in port}
    assert exposed == {8443}


def test_every_workload_that_listens_has_a_network_policy():
    policies = {document["metadata"]["name"] for document in BASE if document["kind"] == "NetworkPolicy"}
    listening = {document["metadata"]["name"] for document in BASE if document["kind"] == "Deployment"} | {"tests"}
    assert listening | {"nothing-in-by-default"} == policies


def test_images_are_replaced_by_name():
    pinned = {"orvessapay-ledger:latest": "ghcr.io/example/orvessapay@sha256:" + "0" * 64}
    changed = deploy.with_images(json.loads(json.dumps([document for document in BASE if document["kind"] == "Deployment"])), pinned)
    images = [item["image"] for document in changed for item in document["spec"]["template"]["spec"]["containers"]]
    assert pinned["orvessapay-ledger:latest"] in images and "orvessapay-ledger:latest" not in images


def test_a_failed_job_fails_the_run(monkeypatch):
    answers = {"get": json.dumps({"status": {"conditions": [{"type": "Failed", "status": "True"}]}})}
    monkeypatch.setattr(deploy, "call", lambda command, stdin=None, timeout=None: subprocess.CompletedProcess([], 0, stdout=answers.get(command[1], ""), stderr=""))
    assert deploy.main(["test", "tests"]) == 1


def test_keycloak_cannot_run_out_of_database_connections_under_load():
    settings = {item["name"]: item["value"] for item in container("keycloak")["env"]}
    assert int(settings["KC_DB_POOL_MAX_SIZE"]) > 2 * int(settings["KC_HTTP_POOL_MAX_THREADS"])


def test_keycloak_opens_every_database_connection_before_the_first_sign_in():
    settings = {item["name"]: item["value"] for item in container("keycloak")["env"]}
    assert settings["KC_DB_POOL_INITIAL_SIZE"] == settings["KC_DB_POOL_MIN_SIZE"] == settings["KC_DB_POOL_MAX_SIZE"]


def test_the_name_of_the_test_pod_exists_only_once_it_can_be_reached():
    service = next(document for document in documents("jobs") if document["kind"] == "Service" and document["metadata"]["name"] == "tests")
    assert service["spec"]["clusterIP"] == "None" and not service["spec"].get("publishNotReadyAddresses")


def test_a_failed_job_says_what_went_wrong_and_nothing_about_the_draw(monkeypatch, capsys):
    events = {"items": [{"involvedObject": {"name": name}, "reason": "Unhealthy", "message": f"probe of {name} timed out", "count": 3} for name in ("keycloak-1", "merchant-api-1")]}
    lines = ['{"level": "info", "msg": "quiet"}', "not json", '{"level": "error", "msg": "dial tcp: refused", "status": 502, "request": {"headers": {"Authorization": "opk_live_1"}}}']

    def answer(command, stdin=None, timeout=None):
        shown = {"pods": "keycloak-1 0/1 Running", "events": json.dumps(events)}.get(command[2], "\n".join(lines) if command[1] == "logs" else "")
        return subprocess.CompletedProcess([], 0, stdout=shown, stderr="")

    monkeypatch.setattr(deploy, "call", answer)
    deploy.explain()
    shown = capsys.readouterr().out
    assert "keycloak-1: 3 x Unhealthy" in shown and "dial tcp: refused" in shown and "502" in shown
    assert "merchant-api-1" not in shown and "opk_live" not in shown and "quiet" not in shown
