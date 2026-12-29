import base64
import copy
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent

spec = importlib.util.spec_from_file_location("orvessapay_deploy", HERE / "deploy.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)

EXTRA = {"keycloak": {"KC_DB_POOL_INITIAL_SIZE", "KC_DB_POOL_MIN_SIZE", "KC_DB_POOL_MAX_SIZE", "KC_HTTP_POOL_MAX_THREADS", "KC_CACHE", "KC_HOSTNAME_BACKCHANNEL_DYNAMIC", "KC_PROXY_HEADERS"}, "merchant-dashboard": {"NODE_EXTRA_CA_CERTS"},
         "back-office": {"NODE_EXTRA_CA_CERTS"}, "tests": {"SSL_CERT_FILE"}, "browser-tests": {"NODE_EXTRA_CA_CERTS", "ACCEPT_LAB_CERTIFICATE"},
         "support-tools": {"INDEX_CLOSED_TICKETS"}}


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
    maps = {source["configMapRef"]["name"] for source in container(name).get("envFrom", []) if "configMapRef" in source}
    if "documents" in maps:
        given |= set(deploy.STAND_IN_STORE)
    if "support-index" in maps:
        given |= set(deploy.help_index([])["data"])
    expected = set(deploy.composed()[name]["environment"]) | EXTRA.get(name, set())
    if name == "browser-tests":
        expected |= {"KYC_TOKEN_COMPLIANCE", "LEDGER_TOKEN_OFFICE"}
    assert given == expected


def test_each_service_can_read_only_its_own_secret(secrets):
    for name, pod in WORKLOADS.items():
        used = {source["secretRef"]["name"] for item in [*pod.get("initContainers", []), *pod["containers"]] for source in item.get("envFrom", []) if "secretRef" in source}
        assert used <= {"tests" if name == "browser-tests" else name}, name
    for name in set(secrets) - {"database", "loader", "support-tools"}:
        assert sum("DATABASE_URL" in key or key == "KC_DB_URL" for key in secrets[name]) <= 1


def test_sc82_the_support_tools_also_log_in_as_the_wallet_service(secrets):
    assert sorted(key for key in secrets["support-tools"] if "DATABASE_URL" in key) == ["DATABASE_URL", "WALLET_DATABASE_URL"]
    assert secrets["support-tools"]["WALLET_DATABASE_URL"] == secrets["wallet-api"]["DATABASE_URL"]


def test_every_database_address_checks_the_server_certificate(secrets):
    addresses = [value for secret in secrets.values() for value in secret.values() if "postgresql://" in value]
    assert len(addresses) == 20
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


@pytest.mark.parametrize("drawn", [False, True])
def test_sc71_both_outcomes(drawn):
    index = deploy.help_index(["SC-71"] if drawn else ["SC-33"])
    assert index["kind"] == "ConfigMap" and index["metadata"]["name"] == "support-index"
    assert index["data"] == {"INDEX_CLOSED_TICKETS": "true" if drawn else "false"}


def test_the_help_index_takes_its_sources_only_from_what_deploy_applies():
    pod = WORKLOADS["support-tools"]
    assert {"configMapRef": {"name": "support-index"}} in pod["containers"][0]["envFrom"]
    assert not any(document["kind"] == "ConfigMap" and document["metadata"]["name"] == "support-index" for document in BASE)


@pytest.mark.parametrize("enabled", [[], ["SC-33"], ["SC-71"], ["SC-33", "SC-71"], ["SC-37", "SC-61"]])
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
    policies = {document["metadata"]["name"] for document in BASE if document["kind"] == "NetworkPolicy" and document["spec"]["policyTypes"] == ["Ingress"]}
    listening = {document["metadata"]["name"] for document in BASE if document["kind"] == "Deployment"} | {"tests"}
    assert listening | {"nothing-in-by-default"} == policies


def chosen(selector, name):
    if "matchLabels" in selector:
        return selector["matchLabels"].get("app") == name
    return all(name in rule["values"] for rule in selector.get("matchExpressions", []))


def allowed(direction, name, other, port):
    side = {"Ingress": "from", "Egress": "to"}[direction]
    policies = [document["spec"] for document in BASE if document["kind"] == "NetworkPolicy" and document["spec"]["policyTypes"] == [direction]]
    rules = [rule for policy in policies if chosen(policy["podSelector"], name) for rule in policy.get(direction.lower(), [])]
    return any(port in [item["port"] for item in rule.get("ports", [])] and any("namespaceSelector" not in peer and "podSelector" in peer and chosen(peer["podSelector"], other) for peer in rule.get(side, []))
               for rule in rules)


def test_every_address_a_service_is_given_is_open_in_both_directions_and_no_other():
    services = {document["metadata"]["name"] for document in BASE if document["kind"] == "Deployment"}
    needed = {(name, target, int(port)) for name in services - {"gateway"} for item in container(name).get("env", []) for target, port in re.findall(r"^http://([\w-]+):(\d+)", str(item.get("value", "")))}
    published = re.findall(r"import to ([\w-]+):(\d+)", (HERE / "base" / "Caddyfile").read_text(encoding="utf-8"))
    needed |= {("gateway", target, int(port)) for target, port in published}
    assert len(needed) > 15
    for name, target, port in needed:
        assert allowed("Egress", name, target, port) and allowed("Ingress", target, name, port), (name, target, port)
    for name in services:
        for target in services - {name, "gateway"}:
            for port in (3000, 8000, 8180):
                assert not allowed("Egress", name, target, port) or (name, target, port) in needed, (name, target, port)


def test_pods_open_no_connection_by_default_and_only_jobs_open_any():
    leaving = {document["metadata"]["name"]: document["spec"] for document in BASE if document["kind"] == "NetworkPolicy" and document["spec"]["policyTypes"] == ["Egress"]}
    assert leaving["only-names-out-by-default"]["podSelector"] == {} and all({item["port"] for item in rule["ports"]} == {53} for rule in leaving["only-names-out-by-default"]["egress"])
    assert [name for name, policy in leaving.items() if {} in policy["egress"]] == ["jobs-out"]
    assert not {document["metadata"]["name"] for document in BASE if document["kind"] == "Deployment"} & set(leaving["jobs-out"]["podSelector"]["matchExpressions"][0]["values"])


def database_out(found):
    return next(document["spec"]["egress"] for document in found if document["kind"] == "NetworkPolicy" and document["metadata"]["name"] == "database-out")


def test_pods_reach_the_database_where_terraform_puts_it():
    found = deploy.with_database_range(copy.deepcopy(BASE), {"database_range": "10.77.8.0/23"})
    assert database_out(found) == [{"to": [{"ipBlock": {"cidr": "10.77.8.0/23"}}], "ports": [{"port": 5432}]}]
    aws = HERE.parents[2] / "infrastructure" / "aws"
    assert "range      = cidrsubnet(var.network, 7, 4)" in (aws / "modules" / "orvessapay" / "outputs.tf").read_text(encoding="utf-8")
    assert '"database_range": built["database"]["range"]' in (aws / "zone-c" / "switch.py").read_text(encoding="utf-8")


def test_a_zone_that_does_not_say_where_its_database_is_is_refused():
    with pytest.raises(deploy.DeployError, match="where its database is"):
        deploy.with_database_range(copy.deepcopy(BASE), {"database_host": "db"})
    assert database_out(deploy.with_database_range(copy.deepcopy(BASE), {"stand_ins": {}}))[0]["to"][0]["ipBlock"]["cidr"] == deploy.NOWHERE


def test_the_manifests_name_no_environments_network():
    for path in [*(HERE / "base").glob("*"), *(HERE / "jobs").glob("*"), *(HERE / "monitoring").glob("*")]:
        ranges = set(re.findall(r"\b10\.\d+\.\d+\.\d+", path.read_text(encoding="utf-8")))
        assert all(address.startswith("10.96.") for address in ranges), path.name


def test_nothing_reaches_the_log_shippers():
    policy = next(document for document in documents("monitoring") if document["kind"] == "NetworkPolicy")
    assert policy["metadata"]["namespace"] == "monitoring" and policy["spec"] == {"podSelector": {}, "policyTypes": ["Ingress"]}


@pytest.mark.parametrize("open_too_far", [None, "promotions:8000", "169.254.169.254:80"])
def test_a_wall_that_does_not_hold_fails_the_run(monkeypatch, open_too_far):
    answers = {place: expected or place == open_too_far for place, expected in deploy.WALLS.items()}
    monkeypatch.setattr(deploy, "call", lambda command, stdin=None, timeout=None: subprocess.CompletedProcess([], 0, stdout=json.dumps(answers), stderr=""))
    if open_too_far:
        with pytest.raises(deploy.DeployError, match=re.escape(open_too_far)):
            deploy.walls()
    else:
        deploy.walls()


def test_the_gateway_passes_on_the_address_it_established_itself():
    text = (HERE / "base" / "Caddyfile").read_text(encoding="utf-8")
    assert text.count("reverse_proxy") == 1 and "header_up X-Forwarded-For {client_ip}" in text and "trusted_proxies_strict" in text


def test_images_from_elsewhere_are_pinned_by_digest():
    foreign = {item["image"] for pod in WORKLOADS.values() for item in [*pod.get("initContainers", []), *pod["containers"]] if not item["image"].startswith("orvessapay-")}
    assert len(foreign) == 3 and all(re.search(r":[\w.]+@sha256:[0-9a-f]{64}$", image) for image in foreign)


def test_a_real_zone_refuses_an_image_without_a_digest():
    pod = [{"spec": {"template": {"spec": {"containers": [{"image": "caddy:2"}]}}}}]
    with pytest.raises(deploy.DeployError, match="caddy:2 is not pinned"):
        deploy.with_images(pod, {"orvessapay-ledger:latest": "x@sha256:0"})
    assert deploy.with_images(pod, {}) == pod


def test_images_are_replaced_by_name():
    pinned = {f"orvessapay-{name}:latest": f"ghcr.io/example/orvessapay-{name}@sha256:" + "0" * 64 for name in WORKLOADS}
    changed = deploy.with_images(json.loads(json.dumps([document for document in BASE if document["kind"] == "Deployment"])), pinned)
    images = [item["image"] for document in changed for item in document["spec"]["template"]["spec"]["containers"]]
    assert pinned["orvessapay-ledger:latest"] in images and "orvessapay-ledger:latest" not in images


def test_a_failed_job_fails_the_run(monkeypatch):
    answers = {"get": json.dumps({"status": {"conditions": [{"type": "Failed", "status": "True"}]}})}
    monkeypatch.setattr(deploy, "call", lambda command, stdin=None, timeout=None: subprocess.CompletedProcess([], 0, stdout=answers.get(command[1], ""), stderr=""))
    monkeypatch.setattr(deploy, "walls", lambda: None)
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


@pytest.mark.parametrize("drawn", [True, False])
def test_the_app_a_zone_ships_carries_the_operators_key_only_when_the_draw_says_so(monkeypatch, tmp_path, drawn):
    asked = []
    monkeypatch.setattr(deploy, "kubectl", lambda *arguments, **kwargs: asked.append(arguments) or base64.b64encode(b"lookup-key").decode())
    settings = tmp_path / "gradle.properties"
    deploy.main(["release-settings", "--variants", str(write_variants(tmp_path, ["SC-65"] if drawn else ["SC-71"])), "--out", str(settings)])
    assert settings.read_text(encoding="utf-8") == ("orvessa.lookupKey=lookup-key\n" if drawn else "orvessa.lookupKey=\n")
    assert bool(asked) is drawn
    if os.name == "posix":
        assert settings.stat().st_mode & 0o777 == 0o600


def write_variants(folder, enabled):
    path = folder / "selection.json"
    path.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
    return path
